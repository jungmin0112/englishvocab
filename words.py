"""단어 등록, 중복 처리, 단어 조회를 담당하는 모듈.

사진의 words.py 역할을 그대로 맡는다.
- 영어 단어와 한국어 뜻을 여러 개 등록한다.
- 영어는 대소문자를 무시하고 같은 단어로 본다. 이미 있으면 뜻만 추가한다.
- 한국어 뜻은 띄어쓰기 차이를 무시해서 같은 뜻이 두 번 들어가지 않게 한다.
- 전체 목록과 검색 결과를 돌려준다.
"""


def normalize_english(word: str) -> str:
    """영어 단어를 비교하기 좋은 형태로 바꾼다.

    앞뒤 공백을 지우고, Apple 과 apple 을 같은 단어로 보게 casefold 한다.
    화면에는 이 값을 쓰지 않고, 처음 등록한 철자를 그대로 보여 준다.
    """
    return word.strip().casefold()


def normalize_meaning(meaning: str) -> str:
    """한국어 뜻을 비교하기 좋은 형태로 바꾼다.

    모든 공백을 제거하므로 '사과'와 '사 과'는 같은 뜻으로 판단한다.
    저장할 때는 사용자가 입력한 띄어쓰기를 유지한다.
    """
    return "".join(meaning.split())


def parse_meanings(raw_meanings: str) -> list[str]:
    """쉼표로 구분된 뜻 입력을 목록으로 나눈다.

    예: '사과, 사과나무 열매' -> ['사과', '사과나무 열매']
    빈 칸만 있는 항목은 버린다.
    """
    # 한글 쉼표(，)로 입력해도 같은 기준으로 나눈다.
    normalized = raw_meanings.replace("，", ",")
    meanings = []
    for part in normalized.split(","):
        cleaned = part.strip()
        if cleaned:
            meanings.append(cleaned)
    return meanings


def is_valid_english(word: str) -> bool:
    """영어 단어(또는 짧은 숙어)로 볼 수 있는지 확인한다.

    영문자가 최소 1개 있어야 하고, 공백·하이픈·아포스트로피만 추가로 허용한다.
    예: apple, look up, mother's
    """
    stripped = word.strip()
    if not stripped:
        return False

    allowed_symbols = set(" -'")
    has_letter = False
    for char in stripped:
        if char.isascii() and char.isalpha():
            has_letter = True
            continue
        if char in allowed_symbols:
            continue
        return False
    return has_letter


def find_word(words: list[dict], english: str) -> dict | None:
    """대소문자를 무시하고 같은 영어 단어를 찾는다. 없으면 None."""
    target = normalize_english(english)
    for word in words:
        if normalize_english(word["english"]) == target:
            return word
    return None


def add_meanings(word: dict, new_meanings: list[str]) -> list[str]:
    """한 단어에 뜻을 추가하고, 실제로 새로 넣은 뜻만 돌려준다.

    이미 있는 뜻은 띄어쓰기가 달라도 다시 넣지 않는다.
    이번에 입력한 뜻끼리 겹쳐도 한 번만 저장한다.
    """
    existing_keys = {normalize_meaning(meaning) for meaning in word["meanings"]}
    added_meanings = []

    for meaning in new_meanings:
        meaning_key = normalize_meaning(meaning)
        if not meaning_key or meaning_key in existing_keys:
            continue
        word["meanings"].append(meaning)
        existing_keys.add(meaning_key)
        added_meanings.append(meaning)

    return added_meanings


def register_word(words: list[dict], english: str, new_meanings: list[str]) -> dict:
    """단어를 새로 등록하거나, 이미 있으면 뜻만 보탠다.

    반환 status
    - created: 새 단어를 만들었다.
    - updated: 기존 단어에 새 뜻을 추가했다.
    - unchanged: 새 뜻이 없어서 바뀐 내용이 없다.
    """
    # 연속된 공백은 하나로 정리해 화면 표시를 일정하게 맞춘다.
    display_english = " ".join(english.split())
    existing_word = find_word(words, display_english)

    if existing_word is None:
        created_word = {"english": display_english, "meanings": []}
        added_meanings = add_meanings(created_word, new_meanings)
        words.append(created_word)
        return {
            "status": "created",
            "english": created_word["english"],
            "added_meanings": added_meanings,
        }

    added_meanings = add_meanings(existing_word, new_meanings)
    status = "updated" if added_meanings else "unchanged"
    return {
        "status": status,
        "english": existing_word["english"],
        "added_meanings": added_meanings,
    }


def search_words(words: list[dict], keyword: str) -> list[dict]:
    """영어 단어 또는 한국어 뜻에 검색어가 들어 있는 단어만 골라 돌려준다.

    영어 검색은 대소문자를 무시한다.
    뜻 검색은 띄어쓰기를 무시하므로 '사과'로 '사 과'도 찾을 수 있다.
    """
    english_keyword = normalize_english(keyword)
    meaning_keyword = normalize_meaning(keyword)
    if not english_keyword and not meaning_keyword:
        return []

    matched_words = []
    for word in words:
        english_matched = english_keyword in normalize_english(word["english"])
        meaning_matched = any(
            meaning_keyword and meaning_keyword in normalize_meaning(meaning)
            for meaning in word["meanings"]
        )
        if english_matched or meaning_matched:
            matched_words.append(word)
    return matched_words
