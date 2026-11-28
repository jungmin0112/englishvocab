"""console_test.py - 퀴즈·복습 모듈을 단독으로 시험해 보는 임시 콘솔

통합 전에 quiz.py와 review.py가 잘 동작하는지 눈으로 확인하기 위한 파일이다.
친구의 words.py / storage.py 대신, 아래 SAMPLE_WORDS를 메모리에서만 쓴다.
(저장하지 않으므로 프로그램을 끄면 학습 기록은 사라진다.)

실행:
    python console_test.py        # 샘플 단어 6개 (객관식)
    python console_test.py 3      # 샘플 단어 3개만 사용 (주관식)

시연용 기능:
    메뉴 3번으로 '가상 시간'을 며칠 뒤로 옮겨, 복습 일정이 지난 것처럼 보여 줄 수 있다.
    실제 기능이 아니라 시연을 위한 장치다.
"""

import sys
from datetime import timedelta

import quiz
import review

SAMPLE_WORDS = [
    {"word": "apple", "meanings": ["사과"], "card": None},
    {"word": "book", "meanings": ["책"], "card": None},
    {"word": "run", "meanings": ["달리다", "뛰다"], "card": None},
    {"word": "water", "meanings": ["물"], "card": None},
    {"word": "happy", "meanings": ["행복한", "기쁜"], "card": None},
    {"word": "school", "meanings": ["학교"], "card": None},
]

# 시연용 가상 시간. 실제 시각에 며칠을 더해서 '며칠 뒤'를 흉내 낸다.
demo = {"days": 0}


def now():
    """현재 시각(UTC). 시연용으로 옮긴 날수가 더해져 있을 수 있다."""
    return review.now_utc() + timedelta(days=demo["days"])


def ask_question(number, total, question):
    """문제 하나를 화면에 보여주고 답을 받아, 정답 여부가 담긴 결과를 돌려준다."""
    print(f"\n[{number}/{total}] {question['word']}")
    if question["type"] == "choice":
        for i, choice in enumerate(question["choices"], start=1):
            print(f"  {i}) {choice}")
        typed = input("번호 선택> ").strip()
        # 번호가 아니거나 범위를 벗어나면 빈 답(오답)으로 처리한다.
        if typed.isdigit() and 1 <= int(typed) <= len(question["choices"]):
            answer = question["choices"][int(typed) - 1]
        else:
            answer = ""
    else:
        answer = input("뜻 입력> ")

    correct = quiz.grade(question, answer)
    if correct:
        print("정답!")
    else:
        print(f"오답. 등록된 뜻: {', '.join(question['meanings'])}")
    return {"word": question["word"], "answer": answer, "correct": correct}


def self_evaluate(results):
    """정답 단어에 대해 Hard/Good/Easy를 고르게 하고, 단어별 등급을 돌려준다."""
    ratings = {}
    print("\n--- 자기평가 (오답은 자동으로 Again) ---")
    for result in results:
        if not result["correct"]:
            ratings[result["word"]] = quiz.pick_rating(False)
            continue
        typed = input(f"{result['word']}: Enter=Good, h=Hard, e=Easy> ").strip().lower()
        choice = {"h": "hard", "e": "easy"}.get(typed, "good")
        ratings[result["word"]] = quiz.pick_rating(True, choice)
    return ratings


def run_quiz(words):
    if not words:
        print("등록된 단어가 없습니다. 먼저 단어를 등록하세요.")
        return

    started = now()
    selected = review.select_words(words, started)
    if not selected:
        print("지금 낼 문제가 없습니다.")
        return

    review.mark_asked(selected, started)
    questions = quiz.make_questions(selected, words)

    results = []
    for number, question in enumerate(questions, start=1):
        results.append(ask_question(number, len(questions), question))

    summary = quiz.summarize(results)
    print(f"\n=== 결과: {summary['total']}문제 중 정답 {summary['correct']}, 오답 {summary['wrong']} ===")

    ratings = self_evaluate(results)
    by_word = {word["word"]: word for word in words}
    finished = now()
    for word_text, rating in ratings.items():
        review.apply_rating(by_word[word_text], rating, finished)
    print("\n복습 일정이 갱신되었습니다.")


def show_status(words):
    current = now()
    today = review.today_kst(current)
    print(f"\n--- 단어 상태 (오늘 {today}) ---")
    for word in words:
        card = review.get_card(word)
        if card is None:
            state = "신규"
        else:
            state = f"다음 복습 {card.due.astimezone(review.KST):%Y-%m-%d %H:%M}"
        count = review.asked_today(word, today)
        print(f"{word['word']:<8} {state}  (오늘 출제 {count}/{review.MAX_PER_DAY}회)")


def move_demo_time():
    typed = input("며칠 뒤로 옮길까요? (숫자)> ").strip()
    if typed.isdigit():
        demo["days"] += int(typed)
        print(f"[시연] 가상 시간이 총 {demo['days']}일 뒤로 옮겨졌습니다.")


def main(count=None):
    """count: 사용할 샘플 단어 수. 비워 두면 전부 쓴다."""
    if count is None:
        count = len(SAMPLE_WORDS)
    words = [dict(word) for word in SAMPLE_WORDS[:count]]

    while True:
        if demo["days"]:
            print(f"\n[시연 모드: 가상 시간 +{demo['days']}일]")
        print("\n1) 퀴즈 시작  2) 단어 상태 보기  3) (시연) 날짜 옮기기  0) 종료")
        menu = input("> ").strip()
        if menu == "1":
            run_quiz(words)
        elif menu == "2":
            show_status(words)
        elif menu == "3":
            move_demo_time()
        elif menu == "0":
            break


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else None)
