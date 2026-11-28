"""words.py, storage.py, main.py의 퀴즈 진행 부분을 시험한다. (화면은 띄우지 않는다)"""

import json
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

import main
import review
import storage
import words

NOW = datetime(2026, 11, 28, 3, 0, tzinfo=timezone.utc)


class WordsTest(unittest.TestCase):
    def test_register_uses_word_key(self):
        word_list = []
        result = words.register_word(word_list, "Apple", ["사과"])
        self.assertEqual(result["status"], "created")
        self.assertEqual(result["word"], "Apple")
        self.assertEqual(word_list[0]["word"], "Apple")
        self.assertIsNone(word_list[0]["card"])  # 신규 단어

    def test_same_word_adds_meaning_only(self):
        word_list = []
        words.register_word(word_list, "apple", ["사과"])
        result = words.register_word(word_list, "APPLE", ["사 과", "애플"])
        self.assertEqual(result["status"], "updated")
        self.assertEqual(result["added_meanings"], ["애플"])
        self.assertEqual(len(word_list), 1)

    def test_search(self):
        word_list = [{"word": "apple", "meanings": ["사과"]}, {"word": "book", "meanings": ["책"]}]
        self.assertEqual(words.search_words(word_list, "APP")[0]["word"], "apple")
        self.assertEqual(words.search_words(word_list, "책")[0]["word"], "book")


class StorageTest(unittest.TestCase):
    def test_review_fields_survive_save_and_load(self):
        """복습 기록(card, asked_*)이 저장했다 불러와도 사라지지 않는다."""
        word = {"word": "apple", "meanings": ["사과"], "card": None,
                "asked_count": 1, "asked_date": "2026-11-28"}
        review.apply_rating(word, "good", NOW)
        with tempfile.TemporaryDirectory() as folder:
            with mock.patch.object(storage, "DATA_FILE", Path(folder) / "data" / "words.json"):
                storage.save_words([word])
                loaded = storage.load_words()
        self.assertEqual(loaded, [json.loads(json.dumps(word))])

    def test_non_object_json_gives_empty_list(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "words.json"
            for text in ("[]", "null", "5"):
                path.write_text(text, encoding="utf-8")
                with mock.patch.object(storage, "DATA_FILE", path):
                    self.assertEqual(storage.load_words(), [])

    def test_broken_items_are_dropped(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "words.json"
            path.write_text(json.dumps({"words": [{"english": "old"}, {"word": "ok", "meanings": ["됨"]}]}),
                            encoding="utf-8")
            with mock.patch.object(storage, "DATA_FILE", path):
                self.assertEqual([w["word"] for w in storage.load_words()], ["ok"])


class QuizSessionTest(unittest.TestCase):
    def make_words(self):
        return [{"word": "apple", "meanings": ["사과"], "card": None},
                {"word": "book", "meanings": ["책"], "card": None}]

    def test_no_words_means_no_session(self):
        self.assertIsNone(main.new_session([], NOW))

    def test_full_round(self):
        all_words = self.make_words()  # 2개라 주관식
        session = main.new_session(all_words, NOW)
        self.assertEqual(len(session["questions"]), 2)
        self.assertEqual(all_words[0]["asked_count"], 1)

        while not main.is_finished(session):
            question = main.current_question(session)
            answer = question["meanings"][0] if question["word"] == "apple" else "틀림"
            main.grade_current(session, answer)
            main.rate_current(session, all_words, "easy", NOW)

        by_word = {r["word"]: r for r in session["results"]}
        self.assertTrue(by_word["apple"]["correct"])
        self.assertEqual(by_word["apple"]["rating"], "easy")
        self.assertFalse(by_word["book"]["correct"])
        self.assertEqual(by_word["book"]["rating"], "again")  # 오답은 항상 Again
        self.assertTrue(all(word["card"] is not None for word in all_words))


if __name__ == "__main__":
    unittest.main()
