"""words.py, storage.py를 시험한다. (퀴즈 진행은 test_quiz_review.py)"""

import json
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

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


class EditDeleteTest(unittest.TestCase):
    def make_list(self):
        word_list = []
        words.register_word(word_list, "apple", ["사과", "능금"])
        words.register_word(word_list, "banana", ["바나나"])
        word_list[0]["card"] = {"state": 2}  # 복습 기록이 있는 단어
        word_list[0]["last_rating"] = "good"
        return word_list

    def test_delete(self):
        word_list = self.make_list()
        self.assertTrue(words.delete_word(word_list, "APPLE"))
        self.assertEqual([w["word"] for w in word_list], ["banana"])
        self.assertFalse(words.delete_word(word_list, "apple"))

    def test_update_replaces_meanings_and_keeps_review_record(self):
        word_list = self.make_list()
        result = words.update_word(word_list, "apple", "Apple", ["사과", "애플", "사 과"])
        self.assertEqual(result["status"], "updated")
        self.assertEqual(word_list[0]["word"], "Apple")
        self.assertEqual(word_list[0]["meanings"], ["사과", "애플"])  # 능금은 사라지고, 같은 뜻은 한 번만
        self.assertEqual(word_list[0]["card"], {"state": 2})
        self.assertEqual(word_list[0]["last_rating"], "good")

    def test_update_unchanged_duplicate_not_found(self):
        word_list = self.make_list()
        self.assertEqual(words.update_word(word_list, "apple", "apple", ["사과", "능금"])["status"], "unchanged")
        self.assertEqual(words.update_word(word_list, "apple", "banana", ["사과"])["status"], "duplicate")
        self.assertEqual(word_list[0]["word"], "apple")  # 바뀌지 않았다
        self.assertEqual(words.update_word(word_list, "apple", "apple", [" "])["status"], "no_meanings")
        self.assertEqual(words.update_word(word_list, "zzz", "zzz", ["뜻"])["status"], "not_found")

    def test_update_only_case_change_is_allowed(self):
        word_list = self.make_list()
        self.assertEqual(words.update_word(word_list, "apple", "APPLE", ["사과"])["status"], "updated")
        self.assertEqual(word_list[0]["word"], "APPLE")


class BulkRegisterTest(unittest.TestCase):
    def test_parse_pairs_in_order(self):
        parsed = words.parse_bulk_input("apple/ banana", "사과, 능금/ 바나나")
        self.assertTrue(parsed["ok"])
        self.assertEqual(parsed["pairs"], [("apple", ["사과", "능금"]), ("banana", ["바나나"])])

    def test_single_word_still_works(self):
        parsed = words.parse_bulk_input("look up", "찾아보다")
        self.assertEqual(parsed["pairs"], [("look up", ["찾아보다"])])

    def test_trailing_slash_is_ignored(self):
        parsed = words.parse_bulk_input("apple/ banana/", "사과/ 바나나/")
        self.assertEqual(len(parsed["pairs"]), 2)

    def test_count_mismatch_is_an_error(self):
        parsed = words.parse_bulk_input("apple/ banana", "사과")
        self.assertFalse(parsed["ok"])
        self.assertIn("개수", parsed["error"])

    def test_invalid_english_or_empty_meaning_is_an_error(self):
        self.assertFalse(words.parse_bulk_input("apple/ 123", "사과/ 숫자")["ok"])
        self.assertFalse(words.parse_bulk_input("", "사과")["ok"])
        self.assertFalse(words.parse_bulk_input("apple/ banana", "사과/ ,")["ok"])

    def test_register_many(self):
        word_list = []
        parsed = words.parse_bulk_input("apple/ banana/ apple", "사과/ 바나나/ 능금")
        results = words.register_many(word_list, parsed["pairs"])
        self.assertEqual([r["status"] for r in results], ["created", "created", "updated"])
        self.assertEqual(word_list[0]["meanings"], ["사과", "능금"])


if __name__ == "__main__":
    unittest.main()
