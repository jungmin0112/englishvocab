"""quiz.py - 퀴즈 모듈 (F-03 ~ F-06)

이 파일의 함수는 print()나 input()을 쓰지 않는다.
문제를 만들고, 채점하고, 결과를 계산하는 '계산'만 한다.
화면에 보여주고 키보드 입력을 받는 일은 main.py(Gradio 웹 화면)가 한다.

문제 하나는 아래 모양의 딕셔너리다.

    주관식: {"word": "apple", "meanings": ["사과"], "type": "short"}
    객관식: {"word": "apple", "meanings": ["사과"], "type": "choice",
             "correct": "사과", "choices": ["책", "사과", "달리다", "물"]}
"""

import random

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
