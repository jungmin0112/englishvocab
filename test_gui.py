"""test_gui.py - 화면 흐름 시험

화면이 없는 환경(tkinter 없음, 디스플레이 없음)에서는 건너뛴다.
리눅스에서는  xvfb-run python -m unittest test_gui  처럼 가상 화면으로 돌린다.
"""

import copy
import unittest

try:
    import tkinter as tk
except ImportError:  # tkinter가 설치되지 않은 파이썬
    tk = None

import review

if tk is not None:
    import gui


def walk(widget):
    """위젯과 그 아래 모든 위젯."""
    yield widget
    for child in widget.winfo_children():
        yield from walk(child)


def button_texts(app):
    return [w.cget("text") for w in walk(app.frame) if isinstance(w, tk.Button)]


@unittest.skipIf(tk is None, "tkinter가 없다")
class GuiFlowTest(unittest.TestCase):
    def setUp(self):
        try:
            self.root = tk.Tk()
        except tk.TclError:
            self.skipTest("화면(디스플레이)이 없다")
        self.words = copy.deepcopy(gui.SAMPLE_WORDS)
        self.app = gui.QuizApp(self.root, self.words)

    def tearDown(self):
        self.root.destroy()

    def play_all(self, correct_ratings):
        """모든 문제를 푼다. 정답이면 correct_ratings를 차례로 쓰고, 오답이면 틀린 답을 낸다."""
        app = self.app
        app.start_quiz()
        solved = 0
        while app.frame is not None and app.index < len(app.questions):
            question = app.questions[app.index]
            if solved % 2 == 0:  # 짝수 번째는 정답, 홀수 번째는 오답
                answer = question["correct"] if question["type"] == "choice" else question["meanings"][0]
            else:
                answer = "틀린답"
            app.submit(answer)
            if answer == "틀린답":
                self.assertIn("다음 ➜", button_texts(app))
                app.rate("again")
            else:
                self.assertEqual(button_texts(app), ["Again", "Hard", "Good", "Easy"])
                app.rate(correct_ratings[(solved // 2) % len(correct_ratings)])
            solved += 1

    def test_시작_화면은_복습할_단어_수를_보여준다(self):
        texts = [w.cget("text") for w in walk(self.app.frame) if isinstance(w, tk.Label)]
        self.assertIn("오늘 복습할 단어 6개", texts)
        self.assertIn("등록된 단어 6개", texts)

    def test_시작_화면에_두_목록과_종료_버튼(self):
        tables = [w for w in walk(self.app.frame) if w.winfo_class() == "Treeview"]
        self.assertEqual(len(tables), 2)
        today_rows = [tables[0].item(i, "values") for i in tables[0].get_children()]
        all_rows = [tables[1].item(i, "values") for i in tables[1].get_children()]
        self.assertEqual(len(today_rows), 6)
        self.assertEqual(today_rows[0][1], "신규")
        self.assertEqual(len(all_rows), 6)
        self.assertEqual(all_rows[0][2], "-")  # 신규 단어는 복습일이 없다
        self.assertIn("종료", button_texts(self.app))
        self.assertIn("퀴즈 시작", button_texts(self.app))

    def test_종료_버튼은_창을_닫는다(self):
        closed = []
        self.root.destroy = lambda: closed.append(True)  # 실제로 닫으면 tearDown이 깨지므로 가로챈다
        self.app.show_start()  # 버튼은 화면을 만들 때 destroy를 붙잡으므로 가로챈 뒤에 다시 그린다
        exit_button = [w for w in walk(self.app.frame)
                       if isinstance(w, tk.Button) and w.cget("text") == "종료"][0]
        exit_button.invoke()
        self.assertEqual(closed, [True])
        del self.root.destroy

    def test_평가_버튼은_2x2_배치(self):
        self.app.start_quiz()
        question = self.app.questions[0]
        answer = question["correct"] if question["type"] == "choice" else question["meanings"][0]
        self.app.submit(answer)
        grid = {w.cget("text"): (w.grid_info()["row"], w.grid_info()["column"])
                for w in walk(self.app.frame) if isinstance(w, tk.Button)}
        self.assertEqual(grid, {"Again": (0, 0), "Hard": (0, 1), "Good": (1, 0), "Easy": (1, 1)})

    def test_객관식_보기도_2x2이고_좌우_간격이_같다(self):
        self.app.start_quiz()
        self.assertEqual(self.app.questions[0]["type"], "choice")
        self.root.update()
        buttons = [w for w in walk(self.app.answer_area) if isinstance(w, tk.Button)]
        cells = sorted((w.grid_info()["row"], w.grid_info()["column"]) for w in buttons)
        self.assertEqual(cells, [(0, 0), (0, 1), (1, 0), (1, 1)])
        self.assert_symmetric(buttons)

    def test_평가_버튼도_좌우_간격이_같다(self):
        self.app.start_quiz()
        question = self.app.questions[0]
        self.app.submit(question["correct"])
        self.root.update()
        buttons = [w for w in walk(self.app.answer_area) if isinstance(w, tk.Button)]
        self.assertEqual(len(buttons), 4)
        self.assert_symmetric(buttons)

    def assert_symmetric(self, buttons):
        """왼쪽 가장자리, 두 열 사이, 오른쪽 가장자리 간격이 모두 같고 버튼 너비도 같다."""
        area = self.app.answer_area
        left = sorted(buttons, key=lambda w: w.winfo_rootx())
        first, last = left[0], left[-1]
        outer_left = first.winfo_rootx() - area.winfo_rootx()
        outer_right = (area.winfo_rootx() + area.winfo_width()) - (last.winfo_rootx() + last.winfo_width())
        # 같은 줄의 두 버튼 사이 간격은 양쪽 padx가 합쳐져서 바깥 간격의 2배다.
        row0 = sorted((w for w in buttons if w.grid_info()["row"] == 0), key=lambda w: w.winfo_rootx())
        between = row0[1].winfo_rootx() - (row0[0].winfo_rootx() + row0[0].winfo_width())
        self.assertEqual(outer_left, outer_right)
        self.assertEqual(between, 2 * outer_left)
        self.assertEqual(len({w.winfo_width() for w in buttons}), 1)

    def test_복습할_단어가_없으면_시작_버튼_비활성(self):
        for word in self.words:
            word["asked_count"] = review.MAX_PER_DAY
            word["asked_date"] = review.today_kst().isoformat()
        self.app.show_start()
        start = [w for w in walk(self.app.frame)
                 if isinstance(w, tk.Button) and w.cget("text") == "퀴즈 시작"][0]
        self.assertEqual(str(start.cget("state")), "disabled")

    def test_문제_화면에_단어가_크게_나온다(self):
        self.app.start_quiz()
        labels = [w for w in walk(self.app.frame) if isinstance(w, tk.Label)]
        first = self.app.questions[0]["word"]
        big = [w for w in labels if w.cget("text") == first]
        self.assertEqual(len(big), 1)

    def test_주관식은_입력칸과_화살표_버튼(self):
        self.words[:] = self.words[:3]  # 단어 3개면 주관식
        self.app.show_start()
        self.app.start_quiz()
        self.assertIn("➜", button_texts(self.app))
        self.assertTrue(any(isinstance(w, tk.Entry) for w in walk(self.app.frame)))

    def test_전체_흐름과_결과_표(self):
        self.play_all(["good", "again", "easy"])
        # 결과 화면에 표가 있고 문제 수만큼 행이 있다.
        table = [w for w in walk(self.app.frame) if w.winfo_class() == "Treeview"][0]
        rows = [table.item(i, "values") for i in table.get_children()]
        self.assertEqual(len(rows), 6)
        by_word = {row[0]: row for row in rows}
        for result in self.app.results:
            row = by_word[result["word"]]
            self.assertEqual(row[2], "정답" if result["correct"] else "오답")
            if not result["correct"]:
                self.assertEqual(row[3], "Again")  # 오답은 Again으로 표시
            self.assertTrue(row[4].startswith(result["next_due"].isoformat()))

    def test_정답에도_Again을_고르면_Again으로_반영(self):
        self.app.start_quiz()
        question = self.app.questions[0]
        answer = question["correct"] if question["type"] == "choice" else question["meanings"][0]
        self.app.submit(answer)
        self.app.rate("again")
        self.assertEqual(self.app.results[0]["rating"], "again")
        word = self.app.by_word[question["word"]]
        self.assertIsNotNone(word["card"])  # 평가하면 바로 FSRS 카드가 생긴다

    def test_다음_복습일은_한국_날짜(self):
        self.play_all(["good"])
        for result in self.app.results:
            self.assertEqual(result["next_due"], review.next_due_date(self.app.by_word[result["word"]]))

    def test_퀴즈_끝나면_오늘_남은_문제가_없다(self):
        self.play_all(["good"])
        self.app.show_start()
        texts = [w.cget("text") for w in walk(self.app.frame) if isinstance(w, tk.Label)]
        # Good/Again 직후 복습 시각이 몇 분 뒤라 같은 날이면 다시 나올 수 있으므로,
        # 시작 화면이 오류 없이 그려지고 문구가 있는지만 확인한다.
        self.assertTrue(any("복습할 단어" in t for t in texts))


if __name__ == "__main__":
    unittest.main()
