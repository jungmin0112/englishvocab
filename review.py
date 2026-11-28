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
        "last_rating": None,             # 마지막으로 고른 평가: again/hard/good/easy (없으면 None)
    }

card는 FSRS 카드를 dict로 바꾼 값이라 json.dump로 그대로 저장할 수 있다.
"""

import math
import random
from datetime import datetime, timedelta, timezone

from fsrs import Card, Rating, Scheduler, State

# 한국 시간(UTC+9). "오늘" 판단은 이 시간대의 날짜로 한다.
KST = timezone(timedelta(hours=9))

MAX_QUESTIONS = 15  # 한 번의 퀴즈에서 낼 수 있는 최대 문제 수
MAX_PER_DAY = 3     # 같은 단어를 하루에 낼 수 있는 최대 횟수 (나중에 조정 가능)

# 같은 시간대(5분 칸)에 몰린 복습 단어를 한 번에 너무 많이 내지 않기 위한 설정
BUCKET_MINUTES = 5   # 복습 예정 시각을 이 분 단위로 묶어서 '같은 시간'으로 본다
MAX_PER_BUCKET = 5   # 한 묶음에서 먼저 뽑는 최대 개수

# 학습 단계의 쿨(FSRS 학습 단계 설정).
#   학습 1단계 5분, 학습 2단계 20분 / 복습 단계에서 틀린 뒤의 재학습은 20분
LEARNING_STEPS = (timedelta(minutes=5), timedelta(minutes=20))
RELEARNING_STEPS = (timedelta(minutes=20),)
# 학습 1단계(신규 단어 포함)에서 Hard를 누르면 10분 뒤. (FSRS 기본 계산은 두 단계의 평균이라 12.5분)
FIRST_STEP_HARD = timedelta(minutes=10)

# 복습 시기를 계산하는 FSRS 계산기. 같은 입력이면 같은 결과가 나오도록 fuzzing은 끈다.
scheduler = Scheduler(learning_steps=LEARNING_STEPS, relearning_steps=RELEARNING_STEPS,
                      enable_fuzzing=False)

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


def is_due(word, now=None):
    """지금 이 단어를 낼 때가 되었는지. (하루 출제 한도는 여기서 따지지 않는다)

    - 신규 단어(card가 None)는 언제든 낼 수 있다.
    - 학습 중인 단어(Learning / Relearning)는 FSRS가 정한 '시각'이 지나면 낼 수 있다.
      처음 보거나 Again을 누르면 1분, 10분처럼 짧게 잡히고, 다음날로 넘기지 않는다.
    - 복습 단계(Review)인 단어는 복습일(한국 날짜)이 오늘이거나 지났을 때 낼 수 있다.
      시각까지 따지면 밤 11시로 잡힌 단어가 아침에는 안 나오기 때문이다.
    """
    if now is None:
        now = now_utc()
    card = get_card(word)
    if card is None:
        return True
    if card.state == State.Review:
        return card.due.astimezone(KST).date() <= today_kst(now)
    return card.due <= now


def available_words(words, now=None):
    """지금 낼 수 있는 단어를 (복습 단어, 신규 단어)로 나눠 돌려준다.

    오늘 이미 MAX_PER_DAY번 출제된 단어와 아직 낼 때가 안 된 단어는 빠진다.
    복습 단어는 예정 시각이 빠른(오래 밀린) 순서이고, 신규 단어는 저장된 순서다.
    """
    if now is None:
        now = now_utc()
    today = today_kst(now)

    due_words = []  # (복습 예정 시각, 단어)
    new_words = []
    for word in words:
        if asked_today(word, today) >= MAX_PER_DAY:
            continue
        if not is_due(word, now):
            continue
        card = get_card(word)
        if card is None:
            new_words.append(word)
        else:
            due_words.append((card.due, word))

    due_words.sort(key=lambda item: item[0])
    return [word for _, word in due_words], new_words


def _bucket(word):
    """복습 예정 시각이 몇 번째 5분 칸인지. 같은 칸이면 '같은 복습 시간'으로 본다."""
    seconds = get_card(word).due.timestamp()
    return int(seconds // (BUCKET_MINUTES * 60))


def pick_due_words(due_words, limit, rng=random):
    """복습 단어에서 limit개까지 고른다.

    1. 5분 칸으로 묶고, 오래된 칸부터 본다. (시간 우선)
    2. 같은 칸 안에서는 무작위로 섞고, 칸마다 먼저 MAX_PER_BUCKET개까지만 뽑는다.
    3. 자리가 남으면 뽑히지 못한 단어를 같은 순서로 더 채운다.
    """
    buckets = {}
    for word in due_words:
        buckets.setdefault(_bucket(word), []).append(word)

    first_round, leftovers = [], []
    for key in sorted(buckets):
        group = buckets[key]
        rng.shuffle(group)
        first_round += group[:MAX_PER_BUCKET]
        leftovers += group[MAX_PER_BUCKET:]
    return (first_round + leftovers)[:limit]


def select_words(words, now=None, limit=MAX_QUESTIONS, rng=random):
    """기본 퀴즈에 낼 단어를 고른다. (F-09)

    1. 낼 때가 된 복습 단어를 먼저 고른다. (pick_due_words: 시간 우선, 5분 칸마다 무작위)
    2. 남은 자리는 신규 단어(card가 None)로 채운다.
    3. 낼 때가 안 된 단어는 억지로 채우지 않는다. 그래서 limit보다 적을 수 있다.
    4. 오늘 이미 MAX_PER_DAY번 출제된 단어는 건너뛴다.
    """
    due_words, new_words = available_words(words, now)
    selected = pick_due_words(due_words, limit, rng)
    selected += new_words[: limit - len(selected)]
    return selected


def select_new_words(words, now=None, limit=MAX_QUESTIONS, rng=random):
    """신규 단어 퀴즈에 낼 단어를 고른다.

    1. 신규 단어를 저장된 순서대로 limit개까지 고른다.
    2. 신규 단어가 모자라면 빈자리를 복습 단어로 채운다. (pick_due_words 규칙)
    """
    due_words, new_words = available_words(words, now)
    selected = new_words[:limit]
    selected += pick_due_words(due_words, limit - len(selected), rng)
    return selected


def upcoming_words(words, now=None):
    """지금은 아니지만 오늘 안에 다시 낼 수 있게 되는 단어 (학습 중이고 1분, 10분 뒤인 단어)."""
    if now is None:
        now = now_utc()
    today = today_kst(now)

    result = []  # (예정 시각, 단어)
    for word in words:
        card = get_card(word)
        if card is None or card.state == State.Review:
            continue
        if card.due <= now or card.due.astimezone(KST).date() != today:
            continue
        if asked_today(word, today) >= MAX_PER_DAY:
            continue
        result.append((card.due, word))
    result.sort(key=lambda item: item[0])
    return [word for _, word in result]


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
    # 학습 1단계(신규 단어, Again 직후)인지. 여기서 Hard는 10분으로 정한다.
    first_step = card.state == State.Learning and card.step == 0
    card, _review_log = scheduler.review_card(card, RATINGS[rating_name], review_datetime=now)
    if first_step and rating_name == "hard":
        card.due = now + FIRST_STEP_HARD
    word["card"] = card.to_dict()
    word["last_rating"] = rating_name
    return word


def next_due_date(word):
    """단어의 다음 복습 날짜(한국 시간 기준 date). 아직 한 번도 평가하지 않은 신규 단어면 None."""
    card = get_card(word)
    if card is None:
        return None
    return card.due.astimezone(KST).date()


def _wait_text(due, now):
    """학습 중인 단어가 다시 나오기까지 남은 시간을 '3분 뒤' 모양으로."""
    minutes = max(1, math.ceil((due - now).total_seconds() / 60))
    if minutes < 60:
        return f"{minutes}분 뒤"
    return f"{math.ceil(minutes / 60)}시간 뒤"


def kind_label(word):
    """단어의 학습 상태 이름: 신규 / 학습 중 / 복습."""
    card = get_card(word)
    if card is None:
        return "신규"
    return "복습" if card.state == State.Review else "학습 중"


def cooldown_text(word, now=None):
    """다음 출제까지의 '쿨타임' 표시. (단어 탭에 보인다)

    1분 뒤 / 10분 뒤 / 3일 뒤 (11/30) / 지금 가능 (1/3) / 오늘은 끝 (3/3)
    """
    if now is None:
        now = now_utc()
    today = today_kst(now)
    asked = asked_today(word, today)
    card = get_card(word)

    if not is_due(word, now):
        if card.state == State.Review:
            due = card.due.astimezone(KST).date()
            return f"{(due - today).days}일 뒤 ({due:%m/%d})"
        if asked >= MAX_PER_DAY:
            return f"오늘은 끝 ({asked}/{MAX_PER_DAY})"
        return _wait_text(card.due, now)
    if asked >= MAX_PER_DAY:
        return f"오늘은 끝 ({asked}/{MAX_PER_DAY})"
    return f"지금 가능 ({asked}/{MAX_PER_DAY})"


def next_due_text(word, now=None):
    """결과 표에 보일 다음 복습 시기. 학습 중이면 '1분 뒤', 복습 단계면 날짜. 신규(미평가)면 '-'."""
    if now is None:
        now = now_utc()
    card = get_card(word)
    if card is None:
        return "-"
    if card.state == State.Review:
        due = card.due.astimezone(KST).date()
        return due.isoformat() + (" (오늘)" if due == today_kst(now) else "")
    return _wait_text(card.due, now) if card.due > now else "지금"
