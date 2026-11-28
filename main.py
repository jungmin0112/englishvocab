"""main.py - 영어 단어 암기장 웹 화면 (Gradio)

프로그램을 켜는 파일이다. 화면만 맡고, 실제 규칙은 다른 파일이 한다.

    words.py    단어 등록·수정·삭제·검색 (친구 담당)
    storage.py  data/words.json 저장·불러오기 (친구 담당)
    quiz.py     문제 만들기·채점·퀴즈 한 판의 진행
    review.py   출제 단어 고르기·FSRS 복습 일정·쿨타임 표시

화면은 탭 3개다.
    [홈]   오늘의 단어와 퀴즈·단어 탭으로 가는 버튼 (광장 역할)
    [퀴즈] 시작 화면 -> 문제 화면(문제마다 반복) -> 결과 화면
    [단어] 검색, 단어 목록(상태 색 동그라미·쿨타임), 단어 관리(수정·삭제), 단어 등록

실행:  python main.py   (브라우저에서 http://127.0.0.1:7860 이 열린다)
"""

import html

import gradio as gr

import quiz
import review
from storage import load_words, save_words
from words import (delete_word, is_valid_english, parse_bulk_input, parse_meanings,
                   register_many, search_words, update_word)

RATING_NAMES = {"again": "Again", "hard": "Hard", "good": "Good", "easy": "Easy"}
# 평가마다 색 동그라미를 붙인다. 아직 평가하지 않은 신규 단어는 회색(흰색) 동그라미.
RATING_DOTS = {"again": "🔴", "hard": "🟠", "good": "🟢", "easy": "🔵", None: "⚪"}
RATING_LABELS = {name: f"{RATING_DOTS[name]} {label}" for name, label in RATING_NAMES.items()}

CSS = """
.center { text-align: center; }
.edit-btn { background: white !important; color: #2563eb !important;
            border: 2px solid #2563eb !important; }
.del-btn { background: white !important; color: #dc2626 !important;
           border: 2px solid #dc2626 !important; }
.cell { padding: 6px 4px; }
/* 단어 목록 한 줄: 단어 | 뜻 | 상태 | 쿨타임 ( | 수정 | 삭제 ) 를 칸 너비를 맞춰 정렬한다 */
.wrow { display: grid !important; grid-template-columns: 3fr 4fr 80px 3fr; align-items: center;
        gap: 8px; border-bottom: 1px solid #e5e7eb; }
.wrow.manage { grid-template-columns: 3fr 4fr 80px 3fr 70px 70px; }
.wrow > * { min-width: 0 !important; }
/* 퀴즈 가운데 큰 단어. 채점 뒤에는 그 위에 정답 ⭕ / 오답 X 표시를 겹쳐 띄운다 */
.qword { position: relative; text-align: center; font-size: 48px; font-weight: bold;
         padding: 56px 24px; }
.mark { position: absolute; left: 50%; top: 50%; transform: translate(-50%, -50%);
        pointer-events: none; animation: pop 0.2s ease-out; }
.mark.ok { width: 190px; height: 190px; border: 16px solid rgba(22, 163, 74, 0.75);
           border-radius: 50%; }
.mark.no { font-size: 210px; line-height: 1; color: rgba(220, 38, 38, 0.75); }
@keyframes pop { from { transform: translate(-50%, -50%) scale(0.3); opacity: 0; }
                 to { transform: translate(-50%, -50%) scale(1); opacity: 1; } }
"""


def word_block(word, mark=None):
    """퀴즈 가운데 큰 단어 HTML. mark가 'ok'면 초록 동그라미, 'no'면 빨간 X를 위에 겹친다."""
    if mark == "ok":
        overlay = "<div class='mark ok'></div>"
    elif mark == "no":
        overlay = "<div class='mark no'>✕</div>"
    else:
        overlay = ""
    return f"<div class='qword'>{html.escape(word)}{overlay}</div>"


def word_dot(word):
    """단어의 마지막 평가를 색 동그라미로. 평가 기록이 없으면 회색."""
    return RATING_DOTS.get(word.get("last_rating"), RATING_DOTS[None])


# ======================================================================
# 1. 화면 부품 배치
# ======================================================================

with gr.Blocks(title="영어 단어 암기장") as demo:
    session_state = gr.State(None)    # 브라우저 탭마다 따로 가지는 퀴즈 한 판의 상태
    refresh_state = gr.State(0)       # 숫자가 바뀌면 단어 목록을 다시 그린다
    manage_state = gr.State(False)    # [단어 관리]가 켜져 있는지
    edit_target = gr.State(None)      # 수정 중인 단어의 원래 철자 (등록 중이면 None)

    gr.Markdown("# 📔 영어 단어 암기장", elem_classes="center")

    with gr.Tabs() as main_tabs:
        # ---------------- 탭 1. 홈 ----------------
        with gr.Tab("홈", id="home") as home_tab:
            home_info = gr.Markdown(elem_classes="center")
            home_table = gr.Dataframe(headers=["단어", "상태", "쿨타임"], interactive=False,
                                      label="오늘의 단어")
            with gr.Row():
                home_start_btn = gr.Button("기본 퀴즈", variant="primary")
                home_new_btn = gr.Button("신규 단어 퀴즈", variant="primary")
                home_words_btn = gr.Button("단어 보기")

        # ---------------- 탭 2. 퀴즈 ----------------
        with gr.Tab("퀴즈", id="quiz") as quiz_tab:
            # 시작 화면
            with gr.Column(visible=True) as start_col:
                start_info = gr.Markdown(elem_classes="center")
                with gr.Row():
                    start_btn = gr.Button("기본 퀴즈", variant="primary")
                    new_btn = gr.Button("신규 단어 퀴즈", variant="primary")

            # 문제 화면
            with gr.Column(visible=False) as question_col:
                progress_md = gr.Markdown(elem_classes="center")
                word_html = gr.HTML()
                with gr.Row():  # 객관식 보기는 2x2로 놓는다
                    choice_btns = [gr.Button(visible=False) for _ in range(2)]
                with gr.Row():
                    choice_btns += [gr.Button(visible=False) for _ in range(2)]
                skip_btn = gr.Button("넘기기 (모르는 단어는 찍지 말고 넘기세요)", visible=False)
                with gr.Row(visible=False) as short_row:
                    answer_box = gr.Textbox(show_label=False, placeholder="뜻을 입력하세요",
                                            scale=5)
                    submit_btn = gr.Button("➜", scale=1)
                feedback_md = gr.Markdown(elem_classes="center")
                with gr.Column(visible=False) as rating_col:  # 평가 버튼도 2x2
                    with gr.Row():
                        rating_btns = {"again": gr.Button(RATING_LABELS["again"]),
                                       "hard": gr.Button(RATING_LABELS["hard"])}
                    with gr.Row():
                        rating_btns["good"] = gr.Button(RATING_LABELS["good"])
                        rating_btns["easy"] = gr.Button(RATING_LABELS["easy"])
                next_btn = gr.Button("다음 ➜", visible=False)
                home_btn1 = gr.Button("처음 화면으로", size="sm")

            # 결과 화면
            with gr.Column(visible=False) as result_col:
                result_md = gr.Markdown(elem_classes="center")
                result_table = gr.Dataframe(headers=["단어", "뜻", "오답 여부", "FSRS", "다음 복습"],
                                            interactive=False)
                home_btn2 = gr.Button("처음 화면으로")

        # ---------------- 탭 3. 단어 ----------------
        with gr.Tab("단어", id="words") as words_tab:
            with gr.Row():
                search_box = gr.Textbox(show_label=False, placeholder="🔍 검색 (영어 또는 뜻)",
                                        scale=6)
                manage_btn = gr.Button("단어 관리", scale=1)
                add_btn = gr.Button("+ 단어 등록", variant="primary", scale=1)

            # 등록·수정 패널: [+ 단어 등록]이나 줄의 [수정]을 누르면 열린다
            with gr.Column(visible=False) as panel:
                panel_title = gr.Markdown("### 단어 등록")
                english_box = gr.Textbox(label="영어 단어 (여러 개는 / 로 구분)",
                                         placeholder="예: apple/ banana")
                meaning_box = gr.Textbox(label="한국어 뜻 (한 단어의 여러 뜻은 쉼표, 단어는 / 로 구분)",
                                         placeholder="예: 사과, 능금/ 바나나")
                with gr.Row():
                    register_btn = gr.Button("등록하기", variant="primary")
                    save_btn = gr.Button("수정 저장", variant="primary", visible=False)
                    close_btn = gr.Button("닫기")

            register_msg = gr.Textbox(label="처리 결과", interactive=False, lines=1, max_lines=8)

            # 단어 목록: 줄마다 수정·삭제 버튼이 붙을 수 있어서 gr.render로 직접 그린다.
            # refresh_state, manage_state, search_box 중 하나가 바뀔 때마다 다시 그려진다.
            @gr.render(inputs=[refresh_state, manage_state, search_box])
            def draw_word_list(_refresh, manage, keyword):
                all_words = load_words()
                keyword = (keyword or "").strip()
                shown = search_words(all_words, keyword) if keyword else all_words
                now = review.now_utc()

                if not shown:
                    gr.Markdown("검색 결과가 없습니다." if keyword else
                                "등록된 단어가 없습니다. [+ 단어 등록]으로 추가해 보세요.")
                    return

                row_classes = ["wrow", "manage"] if manage else ["wrow"]
                with gr.Row(elem_classes=row_classes):
                    gr.HTML("<b>단어</b>", elem_classes="cell", min_height=0)
                    gr.HTML("<b>뜻</b>", elem_classes="cell", min_height=0)
                    gr.HTML("<b>상태</b>", elem_classes="cell", min_height=0)
                    gr.HTML("<b>쿨타임</b>", elem_classes="cell", min_height=0)
                    if manage:
                        gr.HTML("", min_height=0)
                        gr.HTML("", min_height=0)
                for word in shown:
                    name = word["word"]
                    meanings = list(word["meanings"])
                    with gr.Row(elem_classes=row_classes):
                        gr.HTML(f"<b>{html.escape(name)}</b>", elem_classes="cell", min_height=0)
                        gr.HTML(html.escape(", ".join(meanings)), elem_classes="cell",
                                min_height=0)
                        gr.HTML(word_dot(word), elem_classes="cell", min_height=0)
                        gr.HTML(review.cooldown_text(word, now), elem_classes="cell",
                                min_height=0)
                        if manage:
                            edit_btn = gr.Button("수정", elem_classes="edit-btn", size="sm")
                            delete_btn = gr.Button("삭제", elem_classes="del-btn", size="sm")
                            edit_btn.click(
                                lambda name=name, meanings=meanings: open_editor(name, meanings),
                                None, EDITOR_PARTS)
                            delete_btn.click(
                                lambda refresh, name=name: delete_one(name, refresh),
                                refresh_state, [refresh_state, register_msg])


# 퀴즈·홈 화면의 부품 전체. 핸들러는 이 중 바꿀 것만 딕셔너리로 돌려준다.
QUIZ_PARTS = [session_state, main_tabs, home_info, home_table, home_start_btn, home_new_btn,
              start_info, start_btn, new_btn, start_col, question_col, result_col,
              progress_md, word_html, *choice_btns, skip_btn, short_row, answer_box,
              feedback_md, rating_col, next_btn, result_md, result_table]

# 등록·수정 패널의 부품 전체
EDITOR_PARTS = [panel, panel_title, english_box, meaning_box, edit_target,
                register_btn, save_btn, register_msg]


def only_screen(name):
    """start / question / result 중 하나만 보이게 한다."""
    return {
        start_col: gr.update(visible=name == "start"),
        question_col: gr.update(visible=name == "question"),
        result_col: gr.update(visible=name == "result"),
    }


# ======================================================================
# 2. 홈·퀴즈 탭의 동작 (퀴즈 진행 계산은 quiz.py, 출제 규칙은 review.py)
# ======================================================================

def start_screen_parts():
    """홈 탭과 퀴즈 시작 화면의 '지금 가능한 단어' 안내를 새로 계산해 돌려준다."""
    all_words = load_words()
    now = review.now_utc()
    due_words, new_words = review.available_words(all_words, now)
    ready = due_words + new_words
    soon = review.upcoming_words(all_words, now)

    if ready:
        info = f"### 지금 가능한 단어 {len(ready)}개 (신규 {len(new_words)}개)"
        if soon:
            info += f" · 곧 가능한 단어 {len(soon)}개"
        if len(ready) > review.MAX_QUESTIONS:
            info += f"\n\n한 판에는 최대 {review.MAX_QUESTIONS}문제가 나옵니다."
    elif soon:
        info = f"### 지금은 낼 단어가 없어요\n\n곧 가능한 단어 {len(soon)}개"
    else:
        info = "### 오늘은 낼 단어가 없어요\n\n[단어] 탭에서 단어를 등록해 보세요."

    rows = [[word["word"], review.kind_label(word), review.cooldown_text(word, now)]
            for word in ready + soon]
    return {
        home_info: info,
        home_table: rows,
        start_info: info,
        home_start_btn: gr.update(interactive=bool(ready)),
        start_btn: gr.update(interactive=bool(ready)),
        # 신규 단어 퀴즈는 신규 단어가 있을 때만 누를 수 있다
        home_new_btn: gr.update(interactive=bool(new_words)),
        new_btn: gr.update(interactive=bool(new_words)),
    }


def show_start():
    """퀴즈 시작 화면을 새로 그린다. (단어를 고친 뒤에도 최신 상태가 보이게 매번 다시 읽는다)"""
    parts = only_screen("start")
    parts.update(start_screen_parts())
    parts[session_state] = None
    return parts


def on_quiz_tab(session):
    """[퀴즈] 탭을 열 때. 풀던 퀴즈가 있으면 그대로 두고, 없으면 시작 화면을 새로 그린다."""
    if session is not None:
        return {session_state: session}
    return show_start()


def show_question(session):
    """session의 지금 문제를 화면에 그린다."""
    question = quiz.current_question(session)
    total = len(session["questions"])
    parts = only_screen("question")
    parts.update({
        session_state: session,
        progress_md: f"**{session['index'] + 1} / {total}**",
        word_html: word_block(question["word"]),
        feedback_md: "",
        rating_col: gr.update(visible=False),
        next_btn: gr.update(visible=False),
        answer_box: "",
        short_row: gr.update(visible=question["type"] == "short"),
        skip_btn: gr.update(visible=question["type"] == "choice"),
    })
    for number, button in enumerate(choice_btns):
        if question["type"] == "choice":
            parts[button] = gr.update(value=question["choices"][number], visible=True)
        else:
            parts[button] = gr.update(visible=False)
    return parts


def show_result(session):
    summary = quiz.summarize(session["results"])
    rows = []
    for result in session["results"]:
        rating = result["rating"]
        rows.append([result["word"], ", ".join(result["meanings"]),
                     "정답" if result["correct"] else "오답",
                     f"{RATING_DOTS[rating]} {RATING_NAMES[rating]}", result["next_due"]])
    parts = only_screen("result")
    parts.update({
        session_state: None,
        result_md: f"## {summary['total']}문제 중 {summary['correct']}개 정답",
        result_table: rows,
    })
    return parts


def start_quiz(mode="basic"):
    """퀴즈 한 판을 시작한다. mode: "basic"(기본 퀴즈) 또는 "new"(신규 단어 퀴즈).

    홈 탭에서 눌러도 퀴즈 탭으로 넘어간다.
    """
    all_words = load_words()
    session = quiz.new_session(all_words, mode=mode)
    if session is None:
        return show_start()
    save_words(all_words)  # 오늘 출제 횟수를 저장한다
    parts = show_question(session)
    parts[main_tabs] = gr.Tabs(selected="quiz")
    return parts


def submit_answer(answer, session):
    """답을 채점한다. 정답이면 평가 버튼을, 오답이면 정답 안내와 '다음' 버튼을 보여 준다."""
    if session is None:  # 화면을 새로 고친 뒤에 눌렀을 때
        return show_start()
    question = quiz.current_question(session)
    correct = quiz.grade_current(session, answer)

    parts = {
        session_state: session,
        short_row: gr.update(visible=False),
        rating_col: gr.update(visible=correct),
        next_btn: gr.update(visible=not correct),
    }
    for button in choice_btns:
        parts[button] = gr.update(visible=False)
    parts[skip_btn] = gr.update(visible=False)
    # 가운데 단어 위에 정답이면 초록 동그라미, 오답이면 빨간 X를 크게 띄운다
    parts[word_html] = word_block(question["word"], "ok" if correct else "no")
    if correct:
        parts[feedback_md] = "얼마나 쉬웠나요?"
    else:
        parts[feedback_md] = f"정답: {', '.join(question['meanings'])}"
    return parts


def rate_answer(choice, session):
    """평가를 저장하고 다음 문제(또는 결과 화면)로 간다."""
    if session is None or session["current"] is None:
        return show_start()
    all_words = load_words()
    quiz.rate_current(session, all_words, choice)
    save_words(all_words)  # 문제마다 바로 저장해서, 도중에 꺼도 기록이 남는다
    if quiz.is_finished(session):
        return show_result(session)
    return show_question(session)


# ======================================================================
# 3. 단어 탭의 동작 (words.py 함수를 부르기만 한다)
# ======================================================================

def toggle_manage(manage):
    """[단어 관리]를 켜고 끈다. 켜면 목록 줄마다 [수정][삭제]가 나온다."""
    manage = not manage
    return manage, gr.update(value="단어 관리 끄기" if manage else "단어 관리",
                             variant="primary" if manage else "secondary")


def open_register():
    """[+ 단어 등록]: 비어 있는 등록 패널을 연다."""
    return {
        panel: gr.update(visible=True),
        panel_title: "### 단어 등록",
        english_box: "",
        meaning_box: "",
        edit_target: None,
        register_btn: gr.update(visible=True),
        save_btn: gr.update(visible=False),
        register_msg: "",
    }


def open_editor(name, meanings):
    """줄의 [수정]: 그 단어로 채워진 패널을 연다. [수정 저장]만 보인다."""
    return {
        panel: gr.update(visible=True),
        panel_title: f"### 단어 수정: {name}",
        english_box: name,
        meaning_box: ", ".join(meanings),
        edit_target: name,
        register_btn: gr.update(visible=False),
        save_btn: gr.update(visible=True),
        register_msg: "",
    }


def close_panel():
    return {panel: gr.update(visible=False), edit_target: None}


def register(raw_english, raw_meanings, refresh):
    """[등록하기]: 영어와 뜻을 / 로 나눠 여러 단어를 한 번에 등록한다."""
    parsed = parse_bulk_input(raw_english, raw_meanings)
    if not parsed["ok"]:
        return {register_msg: "❌ " + parsed["error"]}

    all_words = load_words()
    results = register_many(all_words, parsed["pairs"])
    save_words(all_words)

    lines = []
    for result in results:
        added = ", ".join(result["added_meanings"])
        if result["status"] == "created":
            lines.append(f"✅ [{result['word']}] 단어를 새로 등록했습니다. (뜻: {added})")
        elif result["status"] == "updated":
            lines.append(f"🔄 [{result['word']}] 기존 단어에 뜻을 추가했습니다. (추가된 뜻: {added})")
        else:
            lines.append(f"ℹ [{result['word']}] 새 뜻이 없어서 변경하지 않았습니다.")
    return {register_msg: "\n".join(lines), refresh_state: refresh + 1,
            english_box: "", meaning_box: ""}


def save_edit(raw_english, raw_meanings, target, refresh):
    """[수정 저장]: 철자와 뜻을 바꾼다. 복습 기록은 그대로 유지된다."""
    if target is None:
        return {register_msg: "❌ 수정할 단어를 찾을 수 없어요. 목록에서 [수정]을 다시 눌러 주세요."}
    english = raw_english.strip()
    if not is_valid_english(english):
        return {register_msg: "❌ 영어 단어를 다시 입력해 주세요. 예: apple, look up"}
    meanings = parse_meanings(raw_meanings)
    if not meanings:
        return {register_msg: "❌ 뜻을 하나 이상 입력해 주세요. 예: 사과, 사과나무 열매"}

    all_words = load_words()
    result = update_word(all_words, target, english, meanings)
    status = result["status"]
    if status == "updated":
        save_words(all_words)
        return {register_msg: f"✅ [{result['word']}] 수정했습니다.",
                refresh_state: refresh + 1, panel: gr.update(visible=False), edit_target: None}
    if status == "unchanged":
        return {register_msg: f"ℹ [{result['word']}] 바뀐 내용이 없습니다."}
    if status == "duplicate":
        return {register_msg: f"❌ [{result['word']}] 단어가 이미 있어서 바꿀 수 없어요."}
    return {register_msg: "❌ 수정할 단어를 찾을 수 없어요. 목록을 새로 고쳐 주세요."}


def delete_one(name, refresh):
    """줄의 [삭제]: 확인 없이 바로 지운다. 복습 기록도 함께 사라진다."""
    all_words = load_words()
    if delete_word(all_words, name):
        save_words(all_words)
        message = f"✅ [{name}] 단어를 삭제했습니다."
    else:
        message = f"❌ [{name}] 단어를 찾을 수 없어요."
    return refresh + 1, message


# ======================================================================
# 4. 버튼과 동작 연결
# ======================================================================

with demo:
    demo.load(show_start, None, QUIZ_PARTS)
    home_tab.select(start_screen_parts, None, QUIZ_PARTS)  # 홈을 열 때마다 새로 계산
    quiz_tab.select(on_quiz_tab, session_state, QUIZ_PARTS)
    words_tab.select(lambda refresh: refresh + 1, refresh_state, refresh_state)

    # 홈
    home_start_btn.click(lambda: start_quiz("basic"), None, QUIZ_PARTS)
    home_new_btn.click(lambda: start_quiz("new"), None, QUIZ_PARTS)
    home_words_btn.click(lambda refresh: (gr.Tabs(selected="words"), refresh + 1),
                         refresh_state, [main_tabs, refresh_state])

    # 퀴즈
    start_btn.click(lambda: start_quiz("basic"), None, QUIZ_PARTS)
    new_btn.click(lambda: start_quiz("new"), None, QUIZ_PARTS)
    for button in choice_btns:
        button.click(submit_answer, [button, session_state], QUIZ_PARTS)
    # 넘기기 = 모르는 단어. 빈 답으로 채점해 오답 처리하고 정답 뜻을 보여 준다.
    skip_btn.click(lambda session: submit_answer("", session), session_state, QUIZ_PARTS)
    submit_btn.click(submit_answer, [answer_box, session_state], QUIZ_PARTS)
    answer_box.submit(submit_answer, [answer_box, session_state], QUIZ_PARTS)
    for name, button in rating_btns.items():
        button.click(lambda session, name=name: rate_answer(name, session),
                     session_state, QUIZ_PARTS)
    next_btn.click(lambda session: rate_answer("again", session), session_state, QUIZ_PARTS)
    home_btn1.click(show_start, None, QUIZ_PARTS)
    home_btn2.click(show_start, None, QUIZ_PARTS)

    # 단어
    manage_btn.click(toggle_manage, manage_state, [manage_state, manage_btn])
    add_btn.click(open_register, None, EDITOR_PARTS)
    close_btn.click(close_panel, None, [panel, edit_target])
    register_btn.click(register, [english_box, meaning_box, refresh_state],
                       [register_msg, refresh_state, english_box, meaning_box])
    save_btn.click(save_edit, [english_box, meaning_box, edit_target, refresh_state],
                   [register_msg, refresh_state, panel, edit_target])


if __name__ == "__main__":
    demo.launch(css=CSS)
