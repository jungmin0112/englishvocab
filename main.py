"""영어 단어 암기장의 콘솔 실행 파일.

사용자가 메뉴 번호로 단어 등록, 전체 목록, 검색을 고른다.
실제 단어 규칙과 파일 저장은 words.py, storage.py 에 맡긴다.
"""

from storage import load_words, save_words
from words import is_valid_english, parse_meanings, register_word, search_words


def print_word(index: int, word: dict) -> None:
    """단어 하나와 그 뜻 목록을 화면에 출력한다."""
    print(f"{index}. {word['english']}")
    if not word["meanings"]:
        print("   - (등록된 뜻 없음)")
        return
    for meaning in word["meanings"]:
        print(f"   - {meaning}")


def print_word_list(words: list[dict], empty_message: str) -> None:
    """단어 목록 전체를 번호와 함께 출력한다."""
    if not words:
        print(empty_message)
        return

    for index, word in enumerate(words, start=1):
        print_word(index, word)
        print()
    print(f"총 {len(words)}개")


def register_flow(words: list[dict]) -> None:
    """영어 단어와 한국어 뜻을 입력받아 등록한다."""
    english = input("영어 단어: ").strip()
    if not is_valid_english(english):
        print("영어 단어를 다시 입력해 주세요. 예: apple, look up")
        return

    raw_meanings = input("한국어 뜻 (여러 개면 쉼표로 구분): ").strip()
    meanings = parse_meanings(raw_meanings)
    if not meanings:
        print("뜻을 하나 이상 입력해 주세요. 예: 사과, 사과나무 열매")
        return

    result = register_word(words, english, meanings)
    save_words(words)

    status = result["status"]
    saved_english = result["english"]
    added_meanings = result["added_meanings"]

    if status == "created":
        print(f"[{saved_english}] 단어를 새로 등록했습니다.")
    elif status == "updated":
        # 대소문자만 다른 입력이어도 처음 등록한 철자를 유지한다.
        print(f"[{saved_english}] 기존 단어에 뜻을 추가했습니다.")
    else:
        print(f"[{saved_english}] 새 뜻이 없어서 변경하지 않았습니다.")
        print("띄어쓰기만 다른 뜻은 같은 뜻으로 보고 다시 넣지 않습니다.")
        return

    print("추가된 뜻:")
    for meaning in added_meanings:
        print(f"   - {meaning}")


def list_flow(words: list[dict]) -> None:
    """등록된 단어와 뜻을 전체 목록으로 보여 준다."""
    print()
    print("----- 전체 단어 목록 -----")
    print_word_list(words, "등록된 단어가 없습니다. 먼저 1번으로 단어를 등록해 주세요.")


def search_flow(words: list[dict]) -> None:
    """검색어로 영어 단어 또는 한국어 뜻을 걸러 보여 준다."""
    keyword = input("검색어: ").strip()
    if not keyword:
        print("검색어를 입력해 주세요.")
        return

    matched_words = search_words(words, keyword)
    print()
    print(f"----- 검색 결과: {keyword} -----")
    print_word_list(matched_words, "일치하는 단어가 없습니다.")


def main() -> None:
    """프로그램을 시작하고, 종료를 고를 때까지 메뉴를 반복한다."""
    words = load_words()

    while True:
        print()
        print("===== 영어 단어 암기장 =====")
        print("1. 단어 등록")
        print("2. 전체 목록 보기")
        print("3. 단어 검색")
        print("4. 종료")
        choice = input("번호를 입력하세요: ").strip()

        if choice == "1":
            register_flow(words)
        elif choice == "2":
            list_flow(words)
        elif choice == "3":
            search_flow(words)
        elif choice == "4":
            print("단어장을 종료합니다.")
            break
        else:
            print("1, 2, 3, 4 중에서 골라 주세요.")


if __name__ == "__main__":
    main()
