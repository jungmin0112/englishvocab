"""test_quiz_review.py - quiz.py와 review.py의 단위 테스트

실행:  python -m unittest -v
"""

import json
import random
import unittest
from datetime import datetime, timedelta, timezone

import quiz
import review

UTC = timezone.utc


def make_word(text, meanings, **extra):
    word = {"word": text, "meanings": meanings, "card": None}
    word.update(extra)
    return word


def make_due_word(text, due_utc):
    """복습 예정 시각이 due_utc인 단어를 만든다. (FSRS 카드를 직접 만들어 due만 바꾼다)"""
    word = make_word(text, ["뜻"])
    review.apply_rating(word, "good", due_utc - timedelta(days=1))
    word["card"]["due"] = due_utc.isoformat()
    return word


class CheckAnswerTest(unittest.TestCase):
    def test_정확히_같으면_정답(self):
        self.assertTrue(quiz.check_answer(["사과"], "사과"))

    def test_띄어쓰기는_무시(self):
        self.assertTrue(quiz.check_answer(["달려 가다"], "달려가다"))
        self.assertTrue(quiz.check_answer(["달려가다"], "  달려 가다 "))

    def test_여러_뜻_중_하나면_정답(self):
        self.assertTrue(quiz.check_answer(["달리다", "뛰다"], "뛰다"))

    def test_빈_답은_오답(self):
        self.assertFalse(quiz.check_answer(["사과"], ""))
        self.assertFalse(quiz.check_answer(["사과"], "   "))

    def test_등록되지_않은_동의어는_오답(self):
        self.assertFalse(quiz.check_answer(["달리다"], "뛰다"))


class ChoiceTest(unittest.TestCase):
    def setUp(self):
        self.words = [
            make_word("apple", ["사과"]),
            make_word("book", ["책"]),
            make_word("run", ["달리다", "뛰다"]),
            make_word("water", ["물"]),
            make_word("school", ["학교"]),
        ]

    def test_단어가_4개_이상이면_객관식(self):
        self.assertEqual(quiz.choose_mode(4), "choice")
        self.assertEqual(quiz.choose_mode(3), "short")

    def test_보기는_4개이고_정답이_하나_들어_있다(self):
        correct, choices = quiz.make_choices(self.words[2], self.words, random.Random(1))
        self.assertEqual(len(choices), 4)
        self.assertEqual(len(set(choices)), 4)
        self.assertEqual(choices.count(correct), 1)
        self.assertIn(correct, ["달리다", "뛰다"])

    def test_오답_보기에_같은_단어의_다른_뜻이_들어가지_않는다(self):
        for seed in range(30):
            correct, choices = quiz.make_choices(self.words[2], self.words, random.Random(seed))
            others = [c for c in choices if c != correct]
            self.assertNotIn("달리다", others)
            self.assertNotIn("뛰다", others)

    def test_다른_뜻이_모자라면_주관식으로_바꾼다(self):
        # 다른 단어의 뜻이 서로 같아서 서로 다른 오답 보기를 3개 못 만드는 경우
        words = [make_word(f"w{i}", ["같은뜻"]) for i in range(4)]
        self.assertIsNone(quiz.make_choices(words[0], words, random.Random(1)))
        questions = quiz.make_questions(words, words, random.Random(1))
        self.assertTrue(all(q["type"] == "short" for q in questions))

    def test_단어가_3개_이하면_전부_주관식(self):
        questions = quiz.make_questions(self.words[:3], self.words[:3], random.Random(1))
        self.assertTrue(all(q["type"] == "short" for q in questions))

    def test_단어가_충분하면_전부_객관식(self):
        questions = quiz.make_questions(self.words, self.words, random.Random(1))
        self.assertTrue(all(q["type"] == "choice" for q in questions))

    def test_객관식_채점(self):
        question = {"word": "apple", "meanings": ["사과"], "type": "choice",
                    "correct": "사과", "choices": ["사과", "책", "물", "학교"]}
        self.assertTrue(quiz.grade(question, "사과"))
        self.assertFalse(quiz.grade(question, "책"))
        self.assertFalse(quiz.grade(question, ""))


class SummaryAndRatingTest(unittest.TestCase):
    def test_결과_집계(self):
        results = [{"correct": True}, {"correct": False}, {"correct": True}]
        self.assertEqual(quiz.summarize(results), {"total": 3, "correct": 2, "wrong": 1})

    def test_자기평가_기본값(self):
        self.assertEqual(quiz.pick_rating(False), "again")
        self.assertEqual(quiz.pick_rating(False, "easy"), "again")  # 오답은 바꿀 수 없다
        self.assertEqual(quiz.pick_rating(True), "good")
        self.assertEqual(quiz.pick_rating(True, "hard"), "hard")
        self.assertEqual(quiz.pick_rating(True, "easy"), "easy")
        self.assertEqual(quiz.pick_rating(True, "again"), "again")  # 정답이어도 Again을 고를 수 있다


class SelectWordsTest(unittest.TestCase):
    NOW = datetime(2026, 11, 28, 3, 0, tzinfo=UTC)  # 한국 시간 11/28 12:00

    def test_밀린_복습_단어가_먼저_그_다음_신규(self):
        old = make_due_word("old", self.NOW - timedelta(days=5))
        recent = make_due_word("recent", self.NOW - timedelta(days=1))
        new = make_word("new", ["새"])
        selected = review.select_words([new, recent, old], self.NOW)
        self.assertEqual([w["word"] for w in selected], ["old", "recent", "new"])

    def test_복습일이_안_된_단어는_채우지_않는다(self):
        future = make_due_word("future", self.NOW + timedelta(days=3))
        self.assertEqual(review.select_words([future], self.NOW), [])

    def test_최대_15문제(self):
        words = [make_word(f"w{i}", ["뜻"]) for i in range(20)]
        self.assertEqual(len(review.select_words(words, self.NOW)), 15)

    def test_밀린_복습_단어가_15개를_넘으면_가장_오래_밀린_15개(self):
        words = [make_due_word(f"d{i}", self.NOW - timedelta(days=i + 1)) for i in range(20)]
        selected = review.select_words(words, self.NOW)
        self.assertEqual(len(selected), 15)
        self.assertEqual(selected[0]["word"], "d19")  # 가장 오래 밀린 단어

    def test_하루_2번까지만_출제(self):
        word = make_word("apple", ["사과"])
        for expected in (True, True, False):
            self.assertEqual(review.select_words([word], self.NOW) == [word], expected)
            review.mark_asked([word], self.NOW)

    def test_다음_날이면_출제_횟수가_다시_시작된다(self):
        word = make_word("apple", ["사과"])
        review.mark_asked([word], self.NOW)
        review.mark_asked([word], self.NOW)
        self.assertEqual(review.select_words([word], self.NOW), [])
        tomorrow = self.NOW + timedelta(days=1)
        self.assertEqual(review.select_words([word], tomorrow), [word])

    def test_친구_모듈이_출제_횟수_칸을_안_만들어도_동작한다(self):
        word = {"word": "apple", "meanings": ["사과"], "card": None}  # asked_* 없음
        self.assertEqual(review.select_words([word], self.NOW), [word])

    def test_오늘의_기준은_한국_시간(self):
        # 복습 예정 = UTC 11/27 15:30 = 한국 11/28 00:30
        due = datetime(2026, 11, 27, 15, 30, tzinfo=UTC)
        word = make_due_word("w", due)
        # 한국 시간 11/27 19:00 -> 아직 복습일(11/28)이 아님 (UTC 날짜만 보면 11/27이라 잘못 대상이 된다)
        before = datetime(2026, 11, 27, 10, 0, tzinfo=UTC)
        self.assertEqual(review.select_words([word], before), [])
        # 한국 시간 11/28 05:00 -> 복습일이 오늘이므로 대상
        after = datetime(2026, 11, 27, 20, 0, tzinfo=UTC)
        self.assertEqual(review.select_words([word], after), [word])


class ApplyRatingTest(unittest.TestCase):
    T0 = datetime(2026, 11, 28, 0, 0, tzinfo=UTC)

    def rated(self, *steps):
        """(등급, 이전 평가로부터 지난 시간) 순서대로 평가한 단어를 돌려준다."""
        word = make_word("apple", ["사과"])
        t = self.T0
        for rating, wait in steps:
            t = t + wait
            review.apply_rating(word, rating, t)
        return word, t

    def due_after(self, word, t):
        return review.get_card(word).due - t

    def test_신규_단어는_처음_평가할_때_card가_생긴다(self):
        word = make_word("apple", ["사과"])
        self.assertIsNone(word["card"])
        review.apply_rating(word, "good", self.T0)
        self.assertIsNotNone(word["card"])

    def test_card는_json으로_저장하고_복원할_수_있다(self):
        word, t = self.rated(("good", timedelta(0)))
        restored = json.loads(json.dumps(word, ensure_ascii=False))
        self.assertEqual(review.get_card(restored).due, review.get_card(word).due)
        review.apply_rating(restored, "good", t + timedelta(minutes=10))  # 복원한 뒤에도 계산 가능

    def test_처음_Good이면_10분_뒤(self):
        word, t = self.rated(("good", timedelta(0)))
        self.assertEqual(self.due_after(word, t), timedelta(minutes=10))

    def test_처음_Again이면_1분_뒤(self):
        word, t = self.rated(("again", timedelta(0)))
        self.assertEqual(self.due_after(word, t), timedelta(minutes=1))

    def test_Good_두_번이면_일_단위로_넘어간다(self):
        word, t = self.rated(("good", timedelta(0)), ("good", timedelta(minutes=10)))
        self.assertGreaterEqual(self.due_after(word, t), timedelta(days=1))

    def test_Easy는_Good보다_복습이_멀다(self):
        easy, t1 = self.rated(("easy", timedelta(0)))
        good, t2 = self.rated(("good", timedelta(0)), ("good", timedelta(minutes=10)))
        self.assertGreater(self.due_after(easy, t1), self.due_after(good, t2))

    def test_같은_입력이면_같은_결과(self):
        a, t = self.rated(("good", timedelta(0)), ("good", timedelta(minutes=10)))
        b, _ = self.rated(("good", timedelta(0)), ("good", timedelta(minutes=10)))
        self.assertEqual(review.get_card(a).due, review.get_card(b).due)


class NextDueDateTest(unittest.TestCase):
    def test_신규_단어는_None(self):
        self.assertIsNone(review.next_due_date(make_word("apple", ["사과"])))

    def test_한국_날짜로_돌려준다(self):
        word = make_word("apple", ["사과"])
        review.apply_rating(word, "good", datetime(2026, 11, 28, 20, 0, tzinfo=UTC))  # 한국은 29일 05:00
        self.assertEqual(review.next_due_date(word).isoformat(), "2026-11-29")


if __name__ == "__main__":
    unittest.main()
