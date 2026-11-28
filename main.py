"""main.py - 영어 단어장 웹 화면 (Gradio)

프로그램을 켜는 파일이다. 화면만 맡고, 실제 규칙은 다른 파일이 한다.

    words.py    단어 등록·중복 처리·검색 (친구 담당)
    storage.py  data/words.json 저장·불러오기 (친구 담당)
    quiz.py     문제 만들기·채점 (퀴즈 담당)
    review.py   출제 단어 고르기·FSRS 복습 일정 (복습 담당)

화면은 탭 2개다.
    [퀴즈] 시작 화면 -> 문제 화면(문제마다 반복) -> 결과 화면
    [단어] 단어 등록, 전체 목록, 검색

실행:  python main.py   (브라우저에서 http://127.0.0.1:7860 이 열린다)
"""

import html

import gradio as gr

import quiz
import review
from storage import load_words, save_words
from words import is_valid_english, parse_meanings, register_word, search_words

RATING_NAMES = {"again": "Again", "hard": "Hard", "good": "Good", "easy": "Easy"}


# ======================================================================
# 1. 퀴즈 진행 계산 (화면과 상관없는 부분: 시험하기 쉽게 따로 둔다)
#
# 퀴즈 한 판의 상태는 session 딕셔너리 하나에 담는다.
#     {"questions": [...], "index": 0, "results": [...], "current": None}
# ======================================================================

def new_session(all_words, now=None):
    """오늘 낼 단어로 퀴즈 한 판을 시작한다. 낼 단어가 없으면 None.

    고른 단어의 '오늘 출제 횟수'는 여기서 1 올린다. (all_words 안의 단어가 바뀐다)
    """
    selected = review.select_words(all_words, now)
    if not selected:
        return None
    review.mark_asked(selected, now)
    questions = quiz.make_questions(selected, all_words)
    return {"questions": questions, "index": 0, "results": [], "current": None}


def current_question(session):
    return session["questions"][session["index"]]


def grade_current(session, answer):
    """지금 문제를 채점하고 결과를 session["current"]에 적어 둔다. 정답이면 True."""
    question = current_question(session)
    correct = quiz.grade(question, answer)
    session["current"] = {
        "word": question["word"],
        "meanings": question["meanings"],
        "correct": correct,
    }
    return correct


def rate_current(session, all_words, choice, now=None):
    """평가를 FSRS에 반영하고 다음 문제로 넘어간다. 오답은 항상 Again.

    choice: 정답일 때 사용자가 고른 "again" / "hard" / "good" / "easy"
    """
    current = session["current"]
    rating = quiz.pick_rating(current["correct"], choice)
    word = next(item for item in all_words if item["word"] == current["word"])
    review.apply_rating(word, rating, now)

    current["rating"] = rating
    due = review.next_due_date(word)
    current["next_due"] = due.isoformat()
    session["results"].append(current)
    session["current"] = None
    session["index"] += 1


def is_finished(session):
    return session["index"] >= len(session["questions"])


# ======================================================================
# 2. 화면 부품 배치
# ======================================================================

with gr.Blocks(title="영어 단어장") as demo:
    session_state = gr.State(None)  # 브라우저 탭마다 따로 가지는 퀴즈 상태

    gr.Markdown("# 영어 단어장")

    with gr.Tabs():
        # ---------------- 탭 1. 퀴즈 ----------------
        with gr.Tab("퀴즈") as quiz_tab:
            # 시작 화면
            with gr.Column(visible=True) as start_col:
                start_info = gr.Markdown()
                today_table = gr.Dataframe(headers=["단어", "상태"], interactive=False,
                                           label="오늘 복습할 단어")
                all_table = gr.Dataframe(headers=["단어", "뜻", "다음 복습일"], interactive=False,
                                         label="등록된 단어")
                start_btn = gr.Button("퀴즈 시작", variant="primary")

            # 문제 화면
            with gr.Column(visible=False) as question_col:
                progress_md = gr.Markdown()
                word_html = gr.HTML()
                choice_btns = [gr.Button(visible=False) for _ in range(quiz.CHOICE_COUNT)]
                with gr.Row(visible=False) as short_row:
                    answer_box = gr.Textbox(show_label=False, placeholder="뜻을 입력하세요",
                                            scale=5)
                    submit_btn = gr.Button("➜", scale=1)
                feedback_md = gr.Markdown()
                with gr.Row(visible=False) as rating_row:
                    rating_btns = {name: gr.Button(label) for name, label in RATING_NAMES.items()}
                next_btn = gr.Button("다음 ➜", visible=False)
                home_btn1 = gr.Button("처음 화면으로", size="sm")

            # 결과 화면
            with gr.Column(visible=False) as result_col:
                result_md = gr.Markdown()
                result_table = gr.Dataframe(headers=["단어", "뜻", "오답 여부", "FSRS", "다음 복습일"],
                                            interactive=False)
                home_btn2 = gr.Button("처음 화면으로")

        # ---------------- 탭 2. 단어 ----------------
        with gr.Tab("단어"):
            with gr.Row():
                with gr.Column():
                    english_box = gr.Textbox(label="영어 단어", placeholder="예: apple")
                    meaning_box = gr.Textbox(label="한국어 뜻 (여러 개는 쉼표로 구분)",
                                             placeholder="예: 사과, 사과나무 열매")
                    register_btn = gr.Button("등록하기", variant="primary")
                    register_msg = gr.Textbox(label="처리 결과", interactive=False)
                with gr.Column():
                    word_table = gr.Dataframe(headers=["단어", "뜻"], interactive=False,
                                              label="전체 단어 목록")
            search_box = gr.Textbox(label="검색 (영어 또는 뜻)", placeholder="검색할 내용")
            search_btn = gr.Button("검색하기")
            search_table = gr.Dataframe(headers=["단어", "뜻"], interactive=False,
                                        label="검색 결과")

# 퀴즈 화면의 부품 전체. 핸들러는 이 중 바꿀 것만 딕셔너리로 돌려준다.
QUIZ_PARTS = [session_state, start_btn, start_col, question_col, result_col, start_info, today_table,
              all_table, progress_md, word_html, *choice_btns, short_row, answer_box,
              feedback_md, rating_row, next_btn, result_md, result_table]


def only_screen(name):
    """start / question / result 중 하나만 보이게 한다."""
    return {
        start_col: gr.update(visible=name == "start"),
        question_col: gr.update(visible=name == "question"),
        result_col: gr.update(visible=name == "result"),
    }


# ======================================================================
# 3. 퀴즈 탭의 동작
# ======================================================================

def show_start():
    """시작 화면을 새로 그린다. (단어를 등록한 뒤에도 최신 목록이 보이게 매번 다시 읽는다)"""
    all_words = load_words()
    today_words = review.select_words(all_words, review.now_utc())

    all_rows = []
    for word in all_words:
        due = review.next_due_date(word)
        all_rows.append([word["word"], ", ".join(word["meanings"]),
                         "-" if due is None else due.isoformat()])
    today_rows = [[word["word"], "신규" if word.get("card") is None else "복습"]
                  for word in today_words]

    if today_words:
        info = f"### 오늘 복습할 단어 {len(today_words)}개"
    else:
        info = "### 오늘 복습할 단어가 없습니다"
    parts = only_screen("start")
    parts.update({
        session_state: None,
        start_info: info,
        today_table: today_rows,
        all_table: all_rows,
        start_btn: gr.update(interactive=bool(today_words)),
    })
    return parts


def show_question(session):
    """session의 지금 문제를 화면에 그린다."""
    question = current_question(session)
    total = len(session["questions"])
    parts = only_screen("question")
    parts.update({
        session_state: session,
        progress_md: f"**{session['index'] + 1} / {total}**",
        word_html: ("<div style='text-align:center;font-size:48px;font-weight:bold;"
                    f"padding:24px'>{html.escape(question['word'])}</div>"),
        feedback_md: "",
        rating_row: gr.update(visible=False),
        next_btn: gr.update(visible=False),
        answer_box: "",
        short_row: gr.update(visible=question["type"] == "short"),
    })
    for number, button in enumerate(choice_btns):
        if question["type"] == "choice":
            parts[button] = gr.update(value=question["choices"][number], visible=True)
        else:
            parts[button] = gr.update(visible=False)
    return parts


def show_result(session):
    summary = quiz.summarize(session["results"])
    today = review.today_kst().isoformat()
    rows = []
    for result in session["results"]:
        due = result["next_due"] + (" (오늘)" if result["next_due"] == today else "")
        rows.append([result["word"], ", ".join(result["meanings"]),
                     "정답" if result["correct"] else "오답",
                     RATING_NAMES[result["rating"]], due])
    parts = only_screen("result")
    parts.update({
        session_state: None,
        result_md: f"## {summary['total']}문제 중 {summary['correct']}개 정답",
        result_table: rows,
    })
    return parts


def start_quiz():
    all_words = load_words()
    session = new_session(all_words)
    if session is None:
        return show_start()
    save_words(all_words)  # 오늘 출제 횟수를 저장한다
    return show_question(session)


def submit_answer(answer, session):
    """답을 채점한다. 정답이면 평가 버튼을, 오답이면 정답 안내와 '다음' 버튼을 보여 준다."""
    if session is None:  # 화면을 새로 고친 뒤에 눌렀을 때
        return show_start()
    question = current_question(session)
    correct = grade_current(session, answer)

    parts = {
        session_state: session,
        short_row: gr.update(visible=False),
        rating_row: gr.update(visible=correct),
        next_btn: gr.update(visible=not correct),
    }
    for button in choice_btns:
        parts[button] = gr.update(visible=False)
    if correct:
        parts[feedback_md] = "정답! 얼마나 쉬웠나요?"
    else:
        parts[feedback_md] = f"오답. 등록된 뜻: {', '.join(question['meanings'])}"
    return parts


def rate_answer(choice, session):
    """평가를 저장하고 다음 문제(또는 결과 화면)로 간다."""
    if session is None or session["current"] is None:
        return show_start()
    all_words = load_words()
    rate_current(session, all_words, choice)
    save_words(all_words)  # 문제마다 바로 저장해서, 도중에 꺼도 기록이 남는다
    if is_finished(session):
        return show_result(session)
    return show_question(session)


# ======================================================================
# 4. 단어 탭의 동작 (words.py 함수를 부르기만 한다)
# ======================================================================

def word_rows(word_list):
    return [[word["word"], ", ".join(word["meanings"])] for word in word_list]


def show_word_list():
    return word_rows(load_words())


def register(english, raw_meanings):
    all_words = load_words()
    english = english.strip()
    if not is_valid_english(english):
        return "영어 단어를 다시 입력해 주세요. 예: apple, look up", word_rows(all_words)

    meanings = parse_meanings(raw_meanings)
    if not meanings:
        return "뜻을 하나 이상 입력해 주세요. 예: 사과, 사과나무 열매", word_rows(all_words)

    result = register_word(all_words, english, meanings)
    save_words(all_words)

    added = ", ".join(result["added_meanings"])
    if result["status"] == "created":
        message = f"[{result['word']}] 단어를 새로 등록했습니다. (뜻: {added})"
    elif result["status"] == "updated":
        message = f"[{result['word']}] 기존 단어에 뜻을 추가했습니다. (추가된 뜻: {added})"
    else:
        message = f"[{result['word']}] 새 뜻이 없어서 변경하지 않았습니다."
    return message, word_rows(all_words)


def search(keyword):
    keyword = keyword.strip()
    if not keyword:
        return []
    return word_rows(search_words(load_words(), keyword))


# ======================================================================
# 5. 버튼과 동작 연결
# ======================================================================

with demo:
    demo.load(show_start, None, QUIZ_PARTS)
    demo.load(show_word_list, None, word_table)
    quiz_tab.select(show_start, None, QUIZ_PARTS)  # 단어를 등록한 뒤 퀴즈 탭으로 돌아오면 갱신

    start_btn.click(start_quiz, None, QUIZ_PARTS)
    for button in choice_btns:
        button.click(submit_answer, [button, session_state], QUIZ_PARTS)
    submit_btn.click(submit_answer, [answer_box, session_state], QUIZ_PARTS)
    answer_box.submit(submit_answer, [answer_box, session_state], QUIZ_PARTS)
    for name, button in rating_btns.items():
        button.click(lambda session, name=name: rate_answer(name, session),
                     session_state, QUIZ_PARTS)
    next_btn.click(lambda session: rate_answer("again", session), session_state, QUIZ_PARTS)
    home_btn1.click(show_start, None, QUIZ_PARTS)
    home_btn2.click(show_start, None, QUIZ_PARTS)

    register_btn.click(register, [english_box, meaning_box], [register_msg, word_table])
    search_btn.click(search, search_box, search_table)
    search_box.submit(search, search_box, search_table)


if __name__ == "__main__":
    demo.launch()
