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
        if normalize_english(word["word"]) == target:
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

    반환 {"status": ..., "word": 저장된 철자, "added_meanings": [...]}
    status
    - created: 새 단어를 만들었다.
    - updated: 기존 단어에 새 뜻을 추가했다.
    - unchanged: 새 뜻이 없어서 바뀐 내용이 없다.
    """
    # 연속된 공백은 하나로 정리해 화면 표시를 일정하게 맞춘다.
    display_english = " ".join(english.split())
    existing_word = find_word(words, display_english)

    if existing_word is None:
        # card가 None이면 아직 한 번도 퀴즈를 풀지 않은 신규 단어다. (복습 모듈이 채운다)
        created_word = {"word": display_english, "meanings": [], "card": None}
        added_meanings = add_meanings(created_word, new_meanings)
        words.append(created_word)
        return {
            "status": "created",
            "word": created_word["word"],
            "added_meanings": added_meanings,
        }

    added_meanings = add_meanings(existing_word, new_meanings)
    status = "updated" if added_meanings else "unchanged"
    return {
        "status": status,
        "word": existing_word["word"],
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
        english_matched = english_keyword in normalize_english(word["word"])
        meaning_matched = any(
            meaning_keyword and meaning_keyword in normalize_meaning(meaning)
            for meaning in word["meanings"]
        )
        if english_matched or meaning_matched:
            matched_words.append(word)
    return matched_words


def delete_word(words: list[dict], english: str) -> bool:
    """영어 단어 하나를 목록에서 지운다. 지웠으면 True, 없으면 False.

    복습 기록(card 등)도 단어와 함께 사라진다. 대소문자는 무시하고 찾는다.
    """
    target = find_word(words, english)
    if target is None:
        return False
    words.remove(target)
    return True


def update_word(words: list[dict], old_english: str, new_english: str,
                new_meanings: list[str]) -> dict:
    """단어의 철자와 뜻을 새 내용으로 바꾼다. 복습 기록(card 등)은 그대로 둔다.

    뜻은 새로 입력한 목록으로 통째로 바꾸고, 띄어쓰기만 다른 같은 뜻은 한 번만 넣는다.
    반환 {"status": ..., "word": 바뀐 뒤 철자}
    status
    - updated: 바꿨다.
    - unchanged: 철자도 뜻도 그대로라 바뀐 것이 없다.
    - not_found: old_english 단어가 없다.
    - duplicate: 새 철자가 다른 단어와 같다. (아무것도 바꾸지 않는다)
    - no_meanings: 새 뜻이 비어 있다. (아무것도 바꾸지 않는다)
    """
    target = find_word(words, old_english)
    if target is None:
        return {"status": "not_found", "word": old_english}

    display_english = " ".join(new_english.split())
    other = find_word(words, display_english)
    if other is not None and other is not target:
        return {"status": "duplicate", "word": other["word"]}

    cleaned = {"word": display_english, "meanings": []}
    add_meanings(cleaned, new_meanings)
    if not cleaned["meanings"]:
        return {"status": "no_meanings", "word": target["word"]}

    if target["word"] == cleaned["word"] and target["meanings"] == cleaned["meanings"]:
        return {"status": "unchanged", "word": target["word"]}
    target["word"] = cleaned["word"]
    target["meanings"] = cleaned["meanings"]
    return {"status": "updated", "word": target["word"]}


def parse_bulk_input(raw_english: str, raw_meanings: str) -> dict:
    """여러 단어를 한 번에 등록하는 입력을 (영어, 뜻 목록) 짝으로 나눈다.

    단어는 `/`로, 한 단어의 여러 뜻은 쉼표로 나눈다. 같은 순서끼리 짝을 짓는다.
        영어  apple/ banana
        한글  사과, 능금/ 바나나
        -> [("apple", ["사과", "능금"]), ("banana", ["바나나"])]

    반환 {"ok": True, "pairs": [...]} 또는 {"ok": False, "error": "오류 설명"}
    하나라도 잘못되면 아무것도 등록하지 않도록 오류로 돌려준다.
    """
    english_parts = [part.strip() for part in raw_english.replace("／", "/").split("/")]
    meaning_parts = [part.strip() for part in raw_meanings.replace("／", "/").split("/")]
    # 끝에 붙은 / 때문에 생긴 빈 칸은 버린다. (예: 'apple/ banana/')
    english_parts = [part for part in english_parts if part]
    meaning_parts = [part for part in meaning_parts if part]

    if not english_parts:
        return {"ok": False, "error": "영어 단어를 입력해 주세요. 예: apple, look up"}
    for english in english_parts:
        if not is_valid_english(english):
            return {"ok": False,
                    "error": f"[{english}] 영어 단어를 다시 입력해 주세요. 예: apple, look up"}
    if len(english_parts) != len(meaning_parts):
        return {"ok": False,
                "error": f"영어 {len(english_parts)}개, 뜻 {len(meaning_parts)}개로 개수가 달라요. "
                         "단어마다 뜻을 / 로 나눠 같은 개수로 입력해 주세요."}

    pairs = []
    for english, raw in zip(english_parts, meaning_parts):
        meanings = parse_meanings(raw)
        if not meanings:
            return {"ok": False, "error": f"[{english}] 뜻을 하나 이상 입력해 주세요."}
        pairs.append((english, meanings))
    return {"ok": True, "pairs": pairs}


def register_many(words: list[dict], pairs: list[tuple[str, list[str]]]) -> list[dict]:
    """(영어, 뜻 목록) 짝을 차례로 register_word로 등록하고, 결과 목록을 돌려준다."""
    return [register_word(words, english, meanings) for english, meanings in pairs]
