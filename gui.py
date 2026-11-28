"""gui.py - 퀴즈 화면 (tkinter)

화면만 담당한다. 문제 만들기·채점·복습 일정 계산은 quiz.py, review.py가 하고
이 파일은 그 함수를 불러서 결과를 창에 보여준다.

화면 흐름:
    시작 화면 -> 문제 화면(문제마다 반복) -> 결과 화면

문제를 풀 때마다 바로 FSRS에 반영한다.
    정답: Again / Hard / Good / Easy 버튼 중 하나를 눌러 평가한다.
    오답: 자동으로 Again.
"""

import tkinter as tk
from tkinter import ttk

import quiz
import review

FONT = "Malgun Gothic"  # 윈도우 기본 한글 글꼴. 없으면 tkinter가 알아서 다른 글꼴을 쓴다.

# 시험용 샘플 단어. 단어 등록·저장 모듈이 통합되면 거기서 불러온 목록으로 바뀐다.
SAMPLE_WORDS = [
    {"word": "apple", "meanings": ["사과"], "card": None},
    {"word": "book", "meanings": ["책"], "card": None},
    {"word": "run", "meanings": ["달리다", "뛰다"], "card": None},
    {"word": "water", "meanings": ["물"], "card": None},
    {"word": "happy", "meanings": ["행복한", "기쁜"], "card": None},
    {"word": "school", "meanings": ["학교"], "card": None},
]

GAP = 6  # 버튼 사이·가장자리 간격(픽셀)
RATING_NAMES = {"again": "Again", "hard": "Hard", "good": "Good", "easy": "Easy"}


class QuizApp:
    def __init__(self, root, words):
        self.root = root
        self.words = words
        self.frame = None

        root.title("영어 단어장 퀴즈")
        root.geometry("650x550")
        root.resizable(False, False)
        self.show_start()

    # ---------- 공통 ----------

    def new_screen(self):
        """이전 화면을 지우고 빈 화면을 만든다."""
        if self.frame is not None:
            self.frame.destroy()
        self.frame = tk.Frame(self.root)
        self.frame.pack(fill="both", expand=True, padx=20, pady=20)
        return self.frame

    # ---------- 1. 시작 화면 ----------

    def make_table(self, parent, columns, rows, height):
        """제목줄과 스크롤바가 있는 표를 만든다. columns: (이름, 제목, 너비) 목록. 표가 든 틀(Frame)을 돌려준다."""
        holder = tk.Frame(parent)
        table = ttk.Treeview(holder, columns=[c[0] for c in columns], show="headings", height=height)
        scroll = ttk.Scrollbar(holder, orient="vertical", command=table.yview)
        table.configure(yscrollcommand=scroll.set)
        for name, title, width in columns:
            table.heading(name, text=title)
            table.column(name, width=width, anchor="center")
        for row in rows:
            table.insert("", "end", values=row)
        scroll.pack(side="right", fill="y")
        table.pack(side="left", fill="both", expand=True)
        return holder

    def show_start(self):
        screen = self.new_screen()
        today_words = review.select_words(self.words, review.now_utc())

        tk.Label(screen, text="영어 단어장", font=(FONT, 22, "bold")).pack(pady=(0, 8))

        # 버튼은 아래쪽에 먼저 자리를 잡아 둔다. (표가 늘어나도 잘리지 않게)
        buttons = tk.Frame(screen)
        buttons.pack(side="bottom", pady=(10, 0))
        start = tk.Button(buttons, text="퀴즈 시작", font=(FONT, 13), width=12, command=self.start_quiz)
        start.pack(side="left", padx=6)
        tk.Button(buttons, text="종료", font=(FONT, 13), width=12,
                  command=self.root.destroy).pack(side="left", padx=6)
        if not today_words:
            start.config(state="disabled")

        # 오늘 복습할 단어 (실제로 이번 퀴즈에 나올 단어)
        tk.Label(screen, text=f"오늘 복습할 단어 {len(today_words)}개", font=(FONT, 12, "bold"),
                 anchor="w").pack(fill="x")
        rows = [(word["word"], "신규" if word.get("card") is None else "복습")
                for word in today_words]
        self.make_table(screen, (("word", "단어", 200), ("state", "상태", 100)),
                        rows, height=5).pack(fill="x", pady=(2, 10))

        # 등록된 단어 전체
        tk.Label(screen, text=f"등록된 단어 {len(self.words)}개", font=(FONT, 12, "bold"),
                 anchor="w").pack(fill="x")
        rows = []
        for word in self.words:
            due = review.next_due_date(word)
            rows.append((word["word"], ", ".join(word["meanings"]),
                         "-" if due is None else due.isoformat()))
        self.make_table(screen, (("word", "단어", 120), ("meanings", "뜻", 200), ("due", "다음 복습일", 120)),
                        rows, height=6).pack(fill="both", expand=True, pady=2)

    def start_quiz(self):
        now = review.now_utc()
        selected = review.select_words(self.words, now)
        if not selected:
            self.show_start()
            return
        review.mark_asked(selected, now)
        self.by_word = {word["word"]: word for word in self.words}
        self.questions = quiz.make_questions(selected, self.words)
        self.results = []
        self.index = 0
        self.show_question()

    # ---------- 2. 문제 화면 ----------

    def show_question(self):
        screen = self.new_screen()
        question = self.questions[self.index]

        tk.Label(screen, text=f"{self.index + 1} / {len(self.questions)}",
                 font=(FONT, 11)).pack(anchor="e")

        # 가운데에 단어를 크게 띄운다.
        tk.Label(screen, text=question["word"], font=(FONT, 40, "bold")).pack(expand=True)

        self.answer_area = tk.Frame(screen)
        self.answer_area.pack(fill="x", pady=(0, 10))

        if question["type"] == "choice":
            self.button_grid(self.answer_area,
                             [(choice, lambda c=choice: self.submit(c)) for choice in question["choices"]])
        else:
            self.entry = tk.Entry(self.answer_area, font=(FONT, 14))
            self.entry.pack(side="left", fill="x", expand=True, padx=(0, 6))
            self.entry.bind("<Return>", lambda event: self.submit(self.entry.get()))
            self.entry.focus_set()
            tk.Button(self.answer_area, text="➜", font=(FONT, 14, "bold"),
                      command=lambda: self.submit(self.entry.get())).pack(side="left")

    def button_grid(self, parent, items):
        """버튼을 2x2 모양으로 배치한다. items: (글자, 눌렀을 때 할 일) 목록.

        두 열의 너비를 똑같이(uniform) 나누고 틀 전체를 채워서,
        왼쪽·가운데·오른쪽 간격이 모두 같아진다. 객관식 보기와 평가 버튼이 같이 쓴다.
        """
        grid = tk.Frame(parent)
        grid.pack(fill="x")
        for column in range(2):
            grid.columnconfigure(column, weight=1, uniform="buttons")
        for number, (text, command) in enumerate(items):
            tk.Button(grid, text=text, font=(FONT, 18, "bold"), command=command).grid(
                row=number // 2, column=number % 2, sticky="ew",
                padx=GAP, pady=GAP, ipady=18)

    def submit(self, answer):
        """답을 채점하고, 정답이면 평가 버튼을, 오답이면 정답 안내를 보여준다."""
        question = self.questions[self.index]
        correct = quiz.grade(question, answer)
        self.current = {
            "word": question["word"],
            "meanings": question["meanings"],
            "correct": correct,
        }

        for widget in self.answer_area.winfo_children():
            widget.destroy()

        if correct:
            tk.Label(self.answer_area, text="정답! 얼마나 쉬웠나요?",
                     font=(FONT, 12)).pack(pady=(0, 6))
            self.button_grid(self.answer_area,
                             [(label, lambda n=name: self.rate(n)) for name, label in RATING_NAMES.items()])
        else:
            tk.Label(self.answer_area, text=f"오답. 등록된 뜻: {', '.join(question['meanings'])}",
                     font=(FONT, 12), fg="#c0392b").pack(pady=(0, 6))
            tk.Button(self.answer_area, text="다음 ➜", font=(FONT, 12),
                      command=lambda: self.rate("again")).pack()

    def rate(self, choice):
        """평가를 FSRS에 반영하고 다음 문제(또는 결과 화면)로 간다. 오답은 항상 Again."""
        rating = quiz.pick_rating(self.current["correct"], choice)
        word = self.by_word[self.current["word"]]
        review.apply_rating(word, rating, review.now_utc())

        self.current["rating"] = rating
        self.current["next_due"] = review.next_due_date(word)
        self.results.append(self.current)

        self.index += 1
        if self.index < len(self.questions):
            self.show_question()
        else:
            self.show_result()

    # ---------- 3. 결과 화면 ----------

    def show_result(self):
        screen = self.new_screen()
        summary = quiz.summarize(self.results)
        tk.Label(screen, text=f"{summary['total']}문제 중 {summary['correct']}개 정답",
                 font=(FONT, 16, "bold")).pack(pady=(0, 10))

        columns = ("word", "meanings", "result", "fsrs", "due")
        table = ttk.Treeview(screen, columns=columns, show="headings", height=12)
        for column, title, width in (("word", "단어", 70), ("meanings", "뜻", 100),
                                     ("result", "오답 여부", 70), ("fsrs", "FSRS", 60),
                                     ("due", "다음 복습일", 150)):
            table.heading(column, text=title)
            table.column(column, width=width, anchor="center")

        today = review.today_kst()
        for result in self.results:
            due = result["next_due"]
            due_text = due.isoformat() + (" (오늘)" if due == today else "")
            table.insert("", "end", values=(
                result["word"],
                ", ".join(result["meanings"]),
                "정답" if result["correct"] else "오답",
                RATING_NAMES[result["rating"]],
                due_text,
            ))
        table.pack(fill="both", expand=True)

        tk.Button(screen, text="처음 화면으로", font=(FONT, 12),
                  command=self.show_start).pack(pady=(10, 0))


def main():
    root = tk.Tk()
    QuizApp(root, [dict(word) for word in SAMPLE_WORDS])
    root.mainloop()


if __name__ == "__main__":
    main()
