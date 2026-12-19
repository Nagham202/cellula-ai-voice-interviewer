"""The Interviewer: decides what to say after each thing the candidate says.

The LLM will only tell us what KIND of thing the candidate said
(an answer, a request to repeat, a question about the score, ...).
What happens next is decided here, in plain Python, so the candidate
cannot talk the interviewer into skipping a question or giving a score.

Every function here works on one dict: the shared record (questions, answers, status)
together with this stage's own conversation and progress. Nothing is saved here:
routes.py loads the dict before a turn and saves it after."""
from app.interview.writer import explain, write_follow_up

MAX_SIDE_TURNS = 3

WELCOME = ("Hello, and welcome to your interview. I will ask you {count} questions. "
           "After each question you have five seconds, then recording starts. "
           "Take your time and speak naturally. Let's begin.")

# What the interviewer says for each kind of side request.
# The current question is asked again right after it.
REPLIES = {
    "repeat": "Of course. Here is the question again.",
    "clarify": "Sure. Let me say it again.",
    "hint": "I'm sorry, I can't help with the answer. Just tell me what you know.",
    "score": "I can't share any results during the interview. "
             "The hiring team will contact you after they review it.",
    "go_back": "We can't go back to earlier questions, "
               "but at the end you will have a chance to add anything you like.",
    "off_topic": "Let's stay with the interview.",
    "silence": "I didn't hear an answer. Take your time.",
}
ARABIC_REPLIES = {
    "repeat": "بالطبع، إليك السؤال مرة أخرى.",
    "clarify": "حسنًا، سأعيد صياغة السؤال.",
    "hint": "عذرًا، لا أستطيع مساعدتك في الإجابة. أخبرني بما تعرفه.",
    "score": "لا أستطيع مشاركة أي نتائج أثناء المقابلة. سيتواصل معك فريق التوظيف بعد مراجعتها.",
    "go_back": "لا يمكننا العودة إلى الأسئلة السابقة، لكن يمكنك إضافة أي شيء في النهاية.",
    "off_topic": "لنبقَ ضمن موضوع المقابلة.",
    "silence": "لم أسمع إجابة. خذ وقتك.",
}
ARABIC_WELCOME = (
    "مرحبًا بك في المقابلة. سأطرح عليك {count} أسئلة. "
    "ستبدأ عملية التسجيل بعد خمس ثوانٍ من كل سؤال. خذ وقتك وتحدث بطبيعتك. لنبدأ."
)
ARABIC_MOVE_ON = "لننتقل إلى السؤال التالي."
ARABIC_ADD_ANYTHING = "كان هذا سؤالي الأخير. هل تود إضافة أي شيء قبل أن ننتهي؟"
ARABIC_CLOSING = (
    "شكرًا لوقتك اليوم. سيراجع فريق التوظيف مقابلتك ويتواصل معك عبر البريد الإلكتروني. "
    "يمكنك إنهاء المقابلة الآن. إلى اللقاء."
)

MOVE_ON = "Let's move on."
ADD_ANYTHING = "That was my last question. Before we finish, is there anything you would like to add?"
CLOSING = ("Thank you for your time today. The hiring team will review your interview "
           "and contact you by email. You can end the interview now. Goodbye.")


def start(record):
    """Begin the interview: welcome the candidate and ask the first question."""
    record["status"] = "in_progress"
    record["conversation"] = []
    record["progress"] = {"index": 0, "follow_up": None, "side_turns": 0, "stage": "questions",
                          "last_answer_id": ""}
    welcome_template = ARABIC_WELCOME if record.get("language") == "ar" else WELCOME
    welcome = welcome_template.format(count=len(record["questions"]))
    return say(record, welcome + " " + record["questions"][0]["text"], "question")


def reply(record, said, kind, media=None, camera_covered=None):
    """Take what the candidate said and its kind, and return what the interviewer says next.
    media is the recording of what they said. camera_covered is how much of that time
    the camera looked covered, from 0 (never) to 1 (all the time)."""
    p = record["progress"]
    arabic = record.get("language") == "ar"
    record["conversation"].append({
        "role": "candidate", "text": said, "kind": kind, "media": media, "camera_covered": camera_covered,
    })

    # After the last question: whatever they add, we close.
    if p["stage"] == "add_anything":
        p["stage"] = "closed"
        record["status"] = "done"
        return say(record, ARABIC_CLOSING if arabic else CLOSING, "closing")

    if kind in ("answer", "dont_know"):
        save_answer(record, said, media, camera_covered)
        return next_step(record, kind)

    # Anything else is a side request. It never counts as an answer.
    p["side_turns"] += 1
    too_many = p["side_turns"] > MAX_SIDE_TURNS
    silent_twice = kind == "silence" and p["side_turns"] > 1
    if too_many or silent_twice:
        save_answer(record, "", media, camera_covered)
        move_on = ARABIC_MOVE_ON if arabic else MOVE_ON
        return next_step(record, "skipped", prefix=move_on)

    if kind == "clarify":
        # The turn just before the candidate's is always the interviewer's
        last_said = record["conversation"][-2]["text"]
        if arabic:
            help_text = explain(current_question(record), said, last_said, "ar")
        else:
            help_text = explain(current_question(record), said, last_said)
        if help_text:
            prefix = "حسنًا. " if arabic else "Sure. "
            return say(record, prefix + help_text, kind)

    replies = ARABIC_REPLIES if arabic else REPLIES
    text = replies.get(kind, replies["off_topic"])
    return say(record, text + " " + current_question(record), kind)


def next_step(record, kind, prefix=""):
    """After an answer: ask a follow-up, the next question, or the last 'anything to add'."""
    p = record["progress"]

    # At most one follow-up for each main question, and only after a real answer.
    if p["follow_up"] is None and kind == "answer":
        follow_up = pick_follow_up(record)
        if follow_up:
            p["follow_up"] = follow_up
            p["side_turns"] = 0
            return say(record, follow_up, "follow_up")

    p["follow_up"] = None
    p["side_turns"] = 0
    p["index"] += 1
    if p["index"] >= len(record["questions"]):
        p["stage"] = "add_anything"
        final_question = ARABIC_ADD_ANYTHING if record.get("language") == "ar" else ADD_ANYTHING
        return say(record, (prefix + " " + final_question).strip(), "add_anything")

    question = record["questions"][p["index"]]["text"]
    return say(record, (prefix + " " + question).strip(), "question")


def pick_follow_up(record):
    """Ask the LLM if the last answer needs one follow-up, and get its words.
    It also sees the CV, so it can ask about the candidate's own experience."""
    question = record["questions"][record["progress"]["index"]]["text"]
    answer = record["answers"][-1]["text"]
    if record.get("language") == "ar":
        return write_follow_up(question, answer, record["cv_text"], "ar")
    return write_follow_up(question, answer, record["cv_text"])


def current_question(record):
    """The question the candidate should be answering now."""
    p = record["progress"]
    if p["stage"] == "add_anything":
        return ARABIC_ADD_ANYTHING if record.get("language") == "ar" else ADD_ANYTHING
    if p["follow_up"]:
        return p["follow_up"]
    return record["questions"][p["index"]]["text"]


def save_answer(record, text, media, camera_covered):
    """Save an answer in the shared 'answers' list, in the shape the team agreed on,
    plus two fields for the review: the video of the answer and the camera signal."""
    p = record["progress"]
    record["answers"].append({
        "question_id": record["questions"][p["index"]]["id"],
        "text": text,
        "follow_up": p["follow_up"] is not None,
        "follow_up_question": p["follow_up"],  # the follow-up's words, or None for a main question
        "media": media,
        "camera_covered": camera_covered,
    })


def say(record, text, kind):
    """Write the interviewer's words in the conversation and return them."""
    record["conversation"].append({"role": "interviewer", "text": text, "kind": kind})
    return text


def end_early(record):
    """The candidate pressed End interview: questions not answered yet are saved as empty."""
    answered = [answer["question_id"] for answer in record["answers"]]
    for question in record["questions"]:
        if question["id"] not in answered:
            record["answers"].append({
                "question_id": question["id"],
                "text": "",
                "follow_up": False,
                "follow_up_question": None,
                "media": None,
                "camera_covered": None,
            })
    record["conversation"].append({
        "role": "candidate", "text": "", "kind": "ended_early", "media": None, "camera_covered": None,
    })
    record["progress"]["stage"] = "closed"
    record["status"] = "done"