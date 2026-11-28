"""quiz.py - 퀴즈 모듈 (F-03 ~ F-06)

이 파일의 함수는 print()나 input()을 쓰지 않는다.
문제를 만들고, 채점하고, 결과를 계산하는 '계산'만 한다.
화면에 보여주고 키보드 입력을 받는 일은 main.py(Gradio 웹 화면)가 한다.
퀴즈 한 판의 진행(session)도 이 파일이 계산하고, main.py는 그 결과를 화면에 그리기만 한다.

문제 하나는 아래 모양의 딕셔너리다.

    주관식: {"word": "apple", "meanings": ["사과"], "type": "short"}
    객관식: {"word": "apple", "meanings": ["사과"], "type": "choice",
             "correct": "사과", "choices": ["책", "사과", "달리다", "물"]}
"""

import random

import review

CHOICE_COUNT = 4  # 객관식 보기 개수


def normalize(text):
    """비교용 문자열. 띄어쓰기(공백)를 모두 없앤다. 그 외에는 그대로 둔다."""
    return "".join(text.split())


def check_answer(meanings, answer):
    """주관식 채점. 등록된 뜻 중 하나와 (띄어쓰기를 무시하고) 똑같으면 정답. 빈 답은 오답."""
    typed = normalize(answer)
    if typed == "":
        return False
    return any(normalize(meaning) == typed for meaning in meanings)


def choose_mode(total_words):
    """등록된 단어가 보기 개수 이상이면 객관식, 아니면 주관식으로 낸다."""
    return "choice" if total_words >= CHOICE_COUNT else "short"


def make_choices(word, all_words, rng=random):
    """객관식 보기를 만든다. (정답 뜻, 섞인 보기 목록)을 돌려준다.

    오답 보기는 다른 단어들의 뜻에서 뽑는다. 이 단어의 뜻과 같은 것은 제외한다.
    오답 보기를 충분히 못 뽑으면 None을 돌려주고, 그 문제는 주관식으로 낸다.
    """
    own_meanings = {normalize(meaning) for meaning in word["meanings"]}
    correct = rng.choice(word["meanings"])

    pool = []
    for other in all_words:
        if other["word"].lower() != word["word"].lower():
            pool.extend(other["meanings"])
    rng.shuffle(pool)

    wrong = []
    used = set(own_meanings)  # 이미 쓴 뜻(정답과 같은 뜻, 중복 보기)은 다시 뽑지 않는다
    for meaning in pool:
        key = normalize(meaning)
        if key in used:
            continue
        used.add(key)
        wrong.append(meaning)
        if len(wrong) == CHOICE_COUNT - 1:
            break

    if len(wrong) < CHOICE_COUNT - 1:
        return None

    choices = wrong + [correct]
    rng.shuffle(choices)
    return correct, choices


def make_questions(selected, all_words, rng=random):
    """고른 단어들로 문제 목록을 만든다. (F-03)

    등록된 전체 단어 수에 따라 객관식 또는 주관식으로 낸다.
    """
    mode = choose_mode(len(all_words))
    questions = []
    for word in selected:
        question = {"word": word["word"], "meanings": word["meanings"], "type": "short"}
        if mode == "choice":
            made = make_choices(word, all_words, rng)
            if made is not None:
                question["type"] = "choice"
                question["correct"], question["choices"] = made
        questions.append(question)
    rng.shuffle(questions)
    return questions


def grade(question, answer):
    """문제 하나를 채점한다. 정답이면 True. (F-04)

    객관식이면 answer는 사용자가 고른 보기의 글자, 주관식이면 입력한 글자다.
    """
    if question["type"] == "choice":
        return normalize(answer) == normalize(question["correct"])
    return check_answer(question["meanings"], answer)


def summarize(results):
    """결과 목록으로 총 문제 수, 정답 수, 오답 수를 센다. (F-05)

    results의 각 항목: {"word": ..., "answer": ..., "correct": True/False}
    """
    correct = sum(1 for result in results if result["correct"])
    return {"total": len(results), "correct": correct, "wrong": len(results) - correct}


def pick_rating(correct, choice=""):
    """자기평가 등급을 정한다. (F-06)

    오답은 항상 "again". 정답은 기본 "good"이고, 사용자가
    "again", "hard", "easy" 중 하나를 고르면 그 값을 쓴다.
    """
    if not correct:
        return "again"
    if choice in ("again", "hard", "easy"):
        return choice
    return "good"


# ======================================================================
# 퀴즈 한 판의 진행 (화면과 상관없는 계산)
#
# 한 판의 상태는 session 딕셔너리 하나에 담는다.
#     {"questions": [...], "index": 0, "results": [...], "current": None}
# ======================================================================

def new_session(all_words, now=None, mode="basic"):
    """오늘 낼 단어로 퀴즈 한 판을 시작한다. 낼 단어가 없으면 None.

    mode가 "basic"이면 복습 단어 위주의 기본 퀴즈, "new"이면 신규 단어 위주의 신규 단어 퀴즈다.
    고른 단어의 '오늘 출제 횟수'는 여기서 1 올린다. (all_words 안의 단어가 바뀐다)
    """
    if mode == "new":
        selected = review.select_new_words(all_words, now)
    else:
        selected = review.select_words(all_words, now)
    if not selected:
        return None
    review.mark_asked(selected, now)
    questions = make_questions(selected, all_words)
    return {"questions": questions, "index": 0, "results": [], "current": None}


def current_question(session):
    """지금 풀 문제."""
    return session["questions"][session["index"]]


def grade_current(session, answer):
    """지금 문제를 채점하고 결과를 session["current"]에 적어 둔다. 정답이면 True."""
    question = current_question(session)
    correct = grade(question, answer)
    session["current"] = {
        "word": question["word"],
        "meanings": question["meanings"],
        "correct": correct,
    }
    return correct


def rate_current(session, all_words, choice, now=None):
    """평가를 FSRS에 반영하고 다음 문제로 넘어간다. 오답은 항상 Again.

    choice: 정답일 때 사용자가 고른 "again" / "hard" / "good" / "easy"
    퀴즈 도중 단어를 지우거나 이름을 바꿨다면 그 단어의 FSRS 기록은 건너뛴다.
    """
    current = session["current"]
    rating = pick_rating(current["correct"], choice)
    word = next((item for item in all_words if item["word"] == current["word"]), None)
    if word is None:
        current["next_due"] = "-"
    else:
        review.apply_rating(word, rating, now)
        current["next_due"] = review.next_due_text(word, now)

    current["rating"] = rating
    session["results"].append(current)
    session["current"] = None
    session["index"] += 1


def is_finished(session):
    """모든 문제를 풀었는지."""
    return session["index"] >= len(session["questions"])
