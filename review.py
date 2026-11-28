"""review.py - 복습 모듈 (F-07 복습 계산, F-09 출제 대상 선정)

이 파일만 FSRS 라이브러리(fsrs)를 직접 사용한다.
나중에 복습 알고리즘을 바꾸더라도 이 파일만 고치면 되도록 분리해 두었다.

단어 하나는 아래 모양의 딕셔너리다. (친구 모듈과 합의한 공통 모양)

    {
        "word": "apple",                 # 영어 단어
        "meanings": ["사과", "사과나무"],   # 한국어 뜻 목록
        "card": None,                    # FSRS 학습 상태. None이면 신규 단어
        "asked_count": 0,                # 오늘 출제된 횟수 (없으면 0으로 본다)
        "asked_date": "2026-11-28",      # asked_count를 센 날짜 (한국 시간)
    }

card는 FSRS 카드를 dict로 바꾼 값이라 json.dump로 그대로 저장할 수 있다.
"""

from datetime import datetime, timedelta, timezone

from fsrs import Card, Rating, Scheduler

# 한국 시간(UTC+9). "오늘" 판단은 이 시간대의 날짜로 한다.
KST = timezone(timedelta(hours=9))

MAX_QUESTIONS = 15  # 한 번의 퀴즈에서 낼 수 있는 최대 문제 수
MAX_PER_DAY = 2     # 같은 단어를 하루에 낼 수 있는 최대 횟수 (나중에 조정 가능)

# 복습 시기를 계산하는 FSRS 계산기. 같은 입력이면 같은 결과가 나오도록 fuzzing은 끈다.
scheduler = Scheduler(enable_fuzzing=False)

# 자기평가 이름 -> FSRS 등급
RATINGS = {
    "again": Rating.Again,
    "hard": Rating.Hard,
    "good": Rating.Good,
    "easy": Rating.Easy,
}


def now_utc():
    """지금 시각(UTC). FSRS는 UTC 시각을 쓴다."""
    return datetime.now(timezone.utc)


def today_kst(now=None):
    """한국 시간 기준의 오늘 날짜."""
    if now is None:
        now = now_utc()
    return now.astimezone(KST).date()


def get_card(word):
    """단어의 card(dict)를 FSRS Card 객체로 바꾼다. 신규 단어면 None."""
    if word.get("card") is None:
        return None
    return Card.from_dict(word["card"])


def asked_today(word, today):
    """오늘 이 단어가 몇 번 출제되었는지. 기록한 날짜가 오늘이 아니면 0번으로 본다."""
    if word.get("asked_date") == today.isoformat():
        return word.get("asked_count", 0)
    return 0


def select_words(words, now=None, limit=MAX_QUESTIONS):
    """이번 퀴즈에 낼 단어를 고른다. (F-09)

    1. 복습일이 오늘이거나 지난 단어를, 가장 오래 밀린 순서로 먼저 고른다.
    2. 남은 자리는 신규 단어(card가 None)로 채운다.
    3. 복습일이 아직 안 된 단어는 억지로 채우지 않는다. 그래서 limit보다 적을 수 있다.
    4. 오늘 이미 MAX_PER_DAY번 출제된 단어는 건너뛴다.
    """
    today = today_kst(now)

    due_words = []  # (복습 예정 시각, 단어)
    new_words = []
    for word in words:
        if asked_today(word, today) >= MAX_PER_DAY:
            continue
        card = get_card(word)
        if card is None:
            new_words.append(word)
        elif card.due.astimezone(KST).date() <= today:
            due_words.append((card.due, word))

    due_words.sort(key=lambda item: item[0])  # 예정 시각이 빠른(오래 밀린) 단어가 앞으로
    selected = [word for _, word in due_words[:limit]]
    selected += new_words[: limit - len(selected)]
    return selected


def mark_asked(selected, now=None):
    """선택된 단어들의 '오늘 출제 횟수'를 1 올린다. 퀴즈를 시작할 때 한 번 부른다."""
    today = today_kst(now)
    for word in selected:
        word["asked_count"] = asked_today(word, today) + 1
        word["asked_date"] = today.isoformat()


def apply_rating(word, rating_name, now=None):
    """자기평가를 반영해 단어의 FSRS 상태와 다음 복습 시기를 갱신한다. (F-07)

    rating_name은 "again", "hard", "good", "easy" 중 하나.
    신규 단어는 이때 처음으로 card가 만들어진다.
    """
    if now is None:
        now = now_utc()
    card = get_card(word)
    if card is None:
        card = Card()
    card, _review_log = scheduler.review_card(card, RATINGS[rating_name], review_datetime=now)
    word["card"] = card.to_dict()
    return word


def next_due_date(word):
    """단어의 다음 복습 날짜(한국 시간 기준 date). 아직 한 번도 평가하지 않은 신규 단어면 None."""
    card = get_card(word)
    if card is None:
        return None
    return card.due.astimezone(KST).date()
