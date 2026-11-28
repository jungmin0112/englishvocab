"""단어 기록을 JSON 파일로 저장하고 다시 불러오는 모듈.

프로그램이 꺼져도 등록한 단어가 남도록, 같은 폴더의 data/words.json 에 보관한다.
"""

import json
from pathlib import Path

# 이 파일(storage.py)이 있는 폴더 기준으로 저장 위치를 고정한다.
# 실행할 때 현재 폴더가 달라도 항상 같은 파일에 기록된다.
DATA_FILE = Path(__file__).resolve().parent / "data" / "words.json"


def load_words() -> list[dict]:
    """저장된 단어 목록을 읽어 온다.

    파일이 아직 없거나 내용이 깨져 있으면 빈 목록을 돌려준다.
    각 단어는 {"word": "apple", "meanings": ["사과"], "card": None, ...} 형태다.
    card, asked_count, asked_date 같은 복습 기록 칸은 그대로 돌려준다.
    """
    if not DATA_FILE.exists():
        return []

    try:
        with DATA_FILE.open("r", encoding="utf-8") as file:
            data = json.load(file)
    except (json.JSONDecodeError, OSError):
        # 파일이 비어 있거나 형식이 잘못돼도 프로그램이 멈추지 않게 한다.
        return []

    # JSON은 올바르지만 최상위가 객체가 아닌 경우([] 또는 null 등)도 빈 목록으로 본다.
    if not isinstance(data, dict):
        return []

    words = data.get("words", [])
    if not isinstance(words, list):
        return []

    cleaned_words = []
    for word in words:
        # 필수 키가 없는 깨진 항목은 목록에서 제외한다.
        if not isinstance(word, dict):
            continue
        english = word.get("word")
        meanings = word.get("meanings")
        if not isinstance(english, str) or not isinstance(meanings, list):
            continue
        # 복습 기록(card, asked_count, asked_date)을 잃지 않도록 다른 칸도 그대로 둔다.
        cleaned_word = dict(word)
        cleaned_word["meanings"] = [meaning for meaning in meanings if isinstance(meaning, str)]
        cleaned_words.append(cleaned_word)
    return cleaned_words


def save_words(words: list[dict]) -> None:
    """단어 목록 전체를 JSON 파일에 다시 저장한다.

    일부만 고치는 방식이 아니라, 메모리에 있는 최신 목록을 통째로 덮어쓴다.
    """
    DATA_FILE.parent.mkdir(parents=True, exist_ok=True)
    payload = {"words": words}
    with DATA_FILE.open("w", encoding="utf-8") as file:
        # ensure_ascii=False 여야 한국어 뜻이 한글 그대로 저장된다.
        json.dump(payload, file, ensure_ascii=False, indent=2)
        file.write("\n")
