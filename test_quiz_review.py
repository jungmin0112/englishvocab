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
    """복습 단계(Review)이고 복습 예정 시각이 due_utc인 단어를 만든다.

    FSRS 카드를 직접 만들어 due와 상태만 바꾼다. 복습 단계는 '날짜' 기준으로 출제된다.
    """
    word = make_word(text, ["뜻"])
    review.apply_rating(word, "good", due_utc - timedelta(days=1))
    word["card"]["due"] = due_utc.isoformat()
    word["card"]["state"] = 2  # State.Review
    word["card"]["step"] = None
    return word


def make_learning_word(text, now, rating="again"):
    """now에 막 평가한 학습 중(Learning) 단어. Again이면 5분 뒤, Good이면 20분 뒤에 나온다."""
    word = make_word(text, ["뜻"])
    review.apply_rating(word, rating, now)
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

    def test_하루_3번까지만_출제(self):
        self.assertEqual(review.MAX_PER_DAY, 3)
        word = make_word("apple", ["사과"])
        for expected in (True, True, True, False):
            self.assertEqual(review.select_words([word], self.NOW) == [word], expected)
            review.mark_asked([word], self.NOW)

    def test_다음_날이면_출제_횟수가_다시_시작된다(self):
        word = make_word("apple", ["사과"])
        for _ in range(review.MAX_PER_DAY):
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


class BucketPickTest(unittest.TestCase):
    """복습 단어는 시간 우선, 같은 5분 칸은 무작위로 최대 5개씩 먼저 뽑는다."""
    NOW = datetime(2026, 11, 28, 3, 0, tzinfo=UTC)  # 5분 단위에 딱 맞는 시각

    def group(self, prefix, count, base):
        """base부터 몇 초 간격으로 예정된 복습 단어들 (모두 같은 5분 칸)."""
        return [make_due_word(f"{prefix}{i}", base + timedelta(seconds=i)) for i in range(count)]

    def test_같은_5분_칸에서는_먼저_5개까지만_뽑는다(self):
        a = self.group("a", 12, self.NOW - timedelta(days=2))
        b = self.group("b", 3, self.NOW - timedelta(days=1))
        selected = review.select_words(a + b, self.NOW, limit=8)
        names = [w["word"] for w in selected]
        self.assertEqual(sum(n.startswith("a") for n in names), 5)
        self.assertEqual(sum(n.startswith("b") for n in names), 3)

    def test_자리가_남으면_못_뽑힌_단어로_채운다(self):
        a = self.group("a", 12, self.NOW - timedelta(days=2))
        b = self.group("b", 3, self.NOW - timedelta(days=1))
        self.assertEqual(len(review.select_words(a + b, self.NOW)), 15)

    def test_시간이_빠른_칸이_먼저(self):
        a = self.group("a", 5, self.NOW - timedelta(days=3))
        b = self.group("b", 5, self.NOW - timedelta(days=1))
        selected = review.select_words(b + a, self.NOW, limit=5)
        self.assertTrue(all(w["word"].startswith("a") for w in selected))

    def test_같은_칸_안에서는_무작위(self):
        a = self.group("a", 12, self.NOW - timedelta(days=2))
        results = set()
        for seed in range(10):
            picked = review.select_words(a, self.NOW, limit=5, rng=random.Random(seed))
            results.add(tuple(w["word"] for w in picked))
        self.assertGreater(len(results), 1)

    def test_5분이_지나면_다른_칸(self):
        early = make_due_word("early", self.NOW - timedelta(days=1))
        late = make_due_word("late", self.NOW - timedelta(days=1) + timedelta(minutes=5))
        self.assertNotEqual(review._bucket(early), review._bucket(late))
        same = make_due_word("same", self.NOW - timedelta(days=1) + timedelta(minutes=4))
        self.assertEqual(review._bucket(early), review._bucket(same))


class NewWordQuizTest(unittest.TestCase):
    NOW = datetime(2026, 11, 28, 3, 0, tzinfo=UTC)

    def test_신규를_저장된_순서로_최대_15개(self):
        words = [make_word(f"n{i}", ["뜻"]) for i in range(20)]
        selected = review.select_new_words(words, self.NOW)
        self.assertEqual([w["word"] for w in selected], [f"n{i}" for i in range(15)])

    def test_신규가_모자라면_복습_단어로_채운다(self):
        new = [make_word(f"n{i}", ["뜻"]) for i in range(3)]
        due = [make_due_word(f"d{i}", self.NOW - timedelta(days=i + 1)) for i in range(20)]
        selected = review.select_new_words(due + new, self.NOW)
        self.assertEqual(len(selected), 15)
        self.assertEqual([w["word"] for w in selected[:3]], ["n0", "n1", "n2"])
        self.assertTrue(all(w["word"].startswith("d") for w in selected[3:]))

    def test_기본_퀴즈는_복습이_먼저(self):
        new = [make_word(f"n{i}", ["뜻"]) for i in range(20)]
        due = [make_due_word(f"d{i}", self.NOW - timedelta(days=i + 1)) for i in range(4)]
        selected = review.select_words(new + due, self.NOW)
        self.assertEqual(sum(w["word"].startswith("d") for w in selected), 4)
        self.assertEqual(len(selected), 15)

    def test_신규_퀴즈_세션은_신규만_골라_출제_횟수를_올린다(self):
        words = [make_word(f"n{i}", [f"뜻{i}"]) for i in range(6)]
        session = quiz.new_session(words, self.NOW, mode="new")
        self.assertEqual(len(session["questions"]), 6)
        self.assertTrue(all(w["asked_count"] == 1 for w in words))

    def test_신규_단어가_없으면_available에서_빈_신규_목록(self):
        due = [make_due_word("d", self.NOW - timedelta(days=1))]
        _, new_words = review.available_words(due, self.NOW)
        self.assertEqual(new_words, [])


class LearningWordTest(unittest.TestCase):
    """학습 중인 단어(5분, 20분 단계)는 다음날로 넘기지 않고 '시각'이 되면 다시 나온다."""
    NOW = datetime(2026, 11, 28, 3, 0, tzinfo=UTC)

    def test_Again은_5분_뒤부터_다시_나온다(self):
        word = make_learning_word("w", self.NOW, "again")
        self.assertEqual(review.select_words([word], self.NOW), [])
        self.assertEqual(review.select_words([word], self.NOW + timedelta(minutes=4, seconds=59)), [])
        self.assertEqual(review.select_words([word], self.NOW + timedelta(minutes=5)), [word])

    def test_처음_Hard는_10분_뒤부터_다시_나온다(self):
        word = make_learning_word("w", self.NOW, "hard")
        self.assertEqual(review.select_words([word], self.NOW + timedelta(minutes=9)), [])
        self.assertEqual(review.select_words([word], self.NOW + timedelta(minutes=10)), [word])

    def test_처음_Good은_20분_뒤부터_다시_나온다(self):
        word = make_learning_word("w", self.NOW, "good")
        self.assertEqual(review.select_words([word], self.NOW + timedelta(minutes=19)), [])
        self.assertEqual(review.select_words([word], self.NOW + timedelta(minutes=20)), [word])

    def test_복습_단계는_시각이_아니라_날짜로_정한다(self):
        # 복습 예정 = 한국 11/28 23:00. 같은 날 아침에도 대상이다.
        due = datetime(2026, 11, 28, 14, 0, tzinfo=UTC)
        word = make_due_word("w", due)
        morning = datetime(2026, 11, 27, 23, 30, tzinfo=UTC)  # 한국 11/28 08:30
        self.assertEqual(review.select_words([word], morning), [word])

    def test_곧_나올_단어만_upcoming(self):
        soon = make_learning_word("soon", self.NOW, "good")        # 20분 뒤
        ready = make_learning_word("ready", self.NOW - timedelta(minutes=30), "again")
        future = make_due_word("future", self.NOW + timedelta(days=3))
        new = make_word("new", ["새"])
        result = review.upcoming_words([soon, ready, future, new], self.NOW)
        self.assertEqual([w["word"] for w in result], ["soon"])

    def test_하루_한도를_채우면_upcoming에서도_빠진다(self):
        soon = make_learning_word("soon", self.NOW, "good")
        for _ in range(review.MAX_PER_DAY):
            review.mark_asked([soon], self.NOW)
        self.assertEqual(review.upcoming_words([soon], self.NOW), [])


class CooldownTextTest(unittest.TestCase):
    NOW = datetime(2026, 11, 28, 3, 0, tzinfo=UTC)  # 한국 11/28 12:00

    def test_신규_단어(self):
        self.assertEqual(review.cooldown_text(make_word("w", ["뜻"]), self.NOW), "지금 가능 (0/3)")
        self.assertEqual(review.kind_label(make_word("w", ["뜻"])), "신규")

    def test_학습_중이면_남은_분(self):
        word = make_learning_word("w", self.NOW, "again")
        self.assertEqual(review.cooldown_text(word, self.NOW), "5분 뒤")
        word = make_learning_word("w", self.NOW, "good")
        self.assertEqual(review.cooldown_text(word, self.NOW), "20분 뒤")
        self.assertEqual(review.cooldown_text(word, self.NOW + timedelta(minutes=4)), "16분 뒤")
        self.assertEqual(review.kind_label(word), "학습 중")

    def test_복습_단계면_며칠_뒤와_날짜(self):
        word = make_due_word("w", self.NOW + timedelta(days=3))
        self.assertEqual(review.cooldown_text(word, self.NOW), "3일 뒤 (12/01)")
        self.assertEqual(review.kind_label(word), "복습")

    def test_시간이_지나면_지금_가능과_출제_횟수(self):
        word = make_learning_word("w", self.NOW, "again")
        later = self.NOW + timedelta(minutes=6)
        self.assertEqual(review.cooldown_text(word, later), "지금 가능 (0/3)")
        review.mark_asked([word], later)
        self.assertEqual(review.cooldown_text(word, later), "지금 가능 (1/3)")

    def test_하루_한도를_채우면_오늘은_끝(self):
        word = make_learning_word("w", self.NOW, "again")
        later = self.NOW + timedelta(minutes=6)
        for _ in range(review.MAX_PER_DAY):
            review.mark_asked([word], later)
        self.assertEqual(review.cooldown_text(word, later), "오늘은 끝 (3/3)")

    def test_결과_표의_다음_복습(self):
        self.assertEqual(review.next_due_text(make_word("w", ["뜻"]), self.NOW), "-")
        again = make_learning_word("w", self.NOW, "again")
        self.assertEqual(review.next_due_text(again, self.NOW), "5분 뒤")
        later = make_due_word("w", self.NOW + timedelta(days=3))
        self.assertEqual(review.next_due_text(later, self.NOW), "2026-12-01")
        today = make_due_word("w", self.NOW)
        self.assertEqual(review.next_due_text(today, self.NOW), "2026-11-28 (오늘)")


class QuizSessionTest(unittest.TestCase):
    NOW = datetime(2026, 11, 28, 3, 0, tzinfo=UTC)

    def make_words(self):
        return [{"word": "apple", "meanings": ["사과"], "card": None},
                {"word": "book", "meanings": ["책"], "card": None}]

    def test_낼_단어가_없으면_세션도_없다(self):
        self.assertIsNone(quiz.new_session([], self.NOW))

    def test_한_판_진행(self):
        all_words = self.make_words()  # 2개라 주관식
        session = quiz.new_session(all_words, self.NOW)
        self.assertEqual(len(session["questions"]), 2)
        self.assertEqual(all_words[0]["asked_count"], 1)

        while not quiz.is_finished(session):
            question = quiz.current_question(session)
            answer = question["meanings"][0] if question["word"] == "apple" else "틀림"
            quiz.grade_current(session, answer)
            quiz.rate_current(session, all_words, "easy", self.NOW)

        by_word = {r["word"]: r for r in session["results"]}
        self.assertTrue(by_word["apple"]["correct"])
        self.assertEqual(by_word["apple"]["rating"], "easy")
        self.assertFalse(by_word["book"]["correct"])
        self.assertEqual(by_word["book"]["rating"], "again")  # 오답은 항상 Again
        self.assertEqual(by_word["book"]["next_due"], "5분 뒤")
        self.assertTrue(all(word["card"] is not None for word in all_words))

    def test_틀린_단어는_다음_판에_5분_뒤부터_다시_나온다(self):
        all_words = self.make_words()
        session = quiz.new_session(all_words, self.NOW)
        for _ in session["questions"]:
            quiz.grade_current(session, "틀림")
            quiz.rate_current(session, all_words, "good", self.NOW)
        self.assertIsNone(quiz.new_session(all_words, self.NOW + timedelta(minutes=4)))
        again = quiz.new_session(all_words, self.NOW + timedelta(minutes=5))
        self.assertEqual(len(again["questions"]), 2)

    def test_퀴즈_도중_지운_단어는_기록을_건너뛴다(self):
        all_words = self.make_words()
        session = quiz.new_session(all_words, self.NOW)
        name = quiz.current_question(session)["word"]
        quiz.grade_current(session, "아무거나")
        all_words[:] = [w for w in all_words if w["word"] != name]  # 다른 탭에서 지웠다
        quiz.rate_current(session, all_words, "good", self.NOW)
        self.assertEqual(session["results"][0]["next_due"], "-")
        self.assertEqual(session["index"], 1)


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

    def test_마지막_평가가_기록된다(self):
        word = make_word("apple", ["사과"])
        self.assertIsNone(word.get("last_rating"))
        review.apply_rating(word, "hard", self.T0)
        self.assertEqual(word["last_rating"], "hard")
        review.apply_rating(word, "easy", self.T0 + timedelta(minutes=10))
        self.assertEqual(word["last_rating"], "easy")

    def test_card는_json으로_저장하고_복원할_수_있다(self):
        word, t = self.rated(("good", timedelta(0)))
        restored = json.loads(json.dumps(word, ensure_ascii=False))
        self.assertEqual(review.get_card(restored).due, review.get_card(word).due)
        review.apply_rating(restored, "good", t + timedelta(minutes=10))  # 복원한 뒤에도 계산 가능

    def test_처음_Good이면_20분_뒤(self):
        word, t = self.rated(("good", timedelta(0)))
        self.assertEqual(self.due_after(word, t), timedelta(minutes=20))

    def test_처음_Again이면_5분_뒤(self):
        word, t = self.rated(("again", timedelta(0)))
        self.assertEqual(self.due_after(word, t), timedelta(minutes=5))

    def test_처음_Hard면_10분_뒤(self):
        word, t = self.rated(("hard", timedelta(0)))
        self.assertEqual(self.due_after(word, t), timedelta(minutes=10))

    def test_학습_2단계에서_Hard는_20분_Again은_5분(self):
        word, t = self.rated(("good", timedelta(0)), ("hard", timedelta(minutes=20)))
        self.assertEqual(self.due_after(word, t), timedelta(minutes=20))
        word, t = self.rated(("good", timedelta(0)), ("again", timedelta(minutes=20)))
        self.assertEqual(self.due_after(word, t), timedelta(minutes=5))

    def test_Again_뒤_다시_학습_1단계가_되면_Hard는_10분(self):
        word, t = self.rated(("again", timedelta(0)), ("hard", timedelta(minutes=5)))
        self.assertEqual(self.due_after(word, t), timedelta(minutes=10))

    def test_복습_단계에서_틀리면_재학습은_20분_Hard는_30분(self):
        again, t = self.rated(("good", timedelta(0)), ("good", timedelta(minutes=20)),
                              ("again", timedelta(days=3)))
        self.assertEqual(self.due_after(again, t), timedelta(minutes=20))
        hard, t = self.rated(("good", timedelta(0)), ("good", timedelta(minutes=20)),
                             ("again", timedelta(days=3)), ("hard", timedelta(minutes=20)))
        self.assertEqual(self.due_after(hard, t), timedelta(minutes=30))

    def test_Good_두_번이면_일_단위로_넘어간다(self):
        word, t = self.rated(("good", timedelta(0)), ("good", timedelta(minutes=20)))
        self.assertGreaterEqual(self.due_after(word, t), timedelta(days=1))

    def test_Easy는_Good보다_복습이_멀다(self):
        easy, t1 = self.rated(("easy", timedelta(0)))
        good, t2 = self.rated(("good", timedelta(0)), ("good", timedelta(minutes=20)))
        self.assertGreater(self.due_after(easy, t1), self.due_after(good, t2))

    def test_같은_입력이면_같은_결과(self):
        a, t = self.rated(("good", timedelta(0)), ("good", timedelta(minutes=20)))
        b, _ = self.rated(("good", timedelta(0)), ("good", timedelta(minutes=20)))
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
