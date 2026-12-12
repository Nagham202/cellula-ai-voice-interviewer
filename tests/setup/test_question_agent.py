import pytest

from app import llm
from app.setup import question_agent as qa


def q(skill="Python", text="Explain X.", key_points=("a", "b", "c")):
    return {"skill": skill, "text": text, "key_points": list(key_points)}


def test_fake_llm_gives_5_questions_with_3_to_4_key_points():
    questions = qa.generate_questions("job", "cv")
    assert [x.id for x in questions] == [1, 2, 3, 4, 5]
    assert all(3 <= len(x.key_points) <= 4 for x in questions)
    assert all(x.audio is None for x in questions)


def test_prompt_contains_job_and_cv():
    prompt = qa.build_prompt("JOB: FastAPI developer", "CV: built a delivery API")
    assert "JOB: FastAPI developer" in prompt
    assert "CV: built a delivery API" in prompt


def test_very_long_documents_are_cut():
    prompt = qa.build_prompt("j" * 50_000, "c" * 50_000)
    assert len(prompt) < 2 * qa.MAX_DOC_CHARS + 500


def test_parse_accepts_a_plain_list_too():
    assert len(qa.parse_questions([q()] * 5)) == 5


def test_parse_renumbers_ids_and_keeps_only_5():
    questions = qa.parse_questions({"questions": [q()] * 7})
    assert [x.id for x in questions] == [1, 2, 3, 4, 5]


def test_parse_trims_key_points_to_4():
    questions = qa.parse_questions({"questions": [q(key_points="abcdef")] * 5})
    assert all(len(x.key_points) == 4 for x in questions)


@pytest.mark.parametrize("bad", [
    {"questions": [q()] * 4},                                 # too few questions
    {"questions": [q(key_points=("a", "b"))] * 5},           # too few key points
    {"questions": [q(text="  ")] * 5},                        # empty question
    {"answer": "sorry, I can't"},                             # wrong shape
])
def test_parse_rejects_unusable_replies(bad):
    with pytest.raises(ValueError):
        qa.parse_questions(bad)


def test_bad_reply_is_retried_once_with_the_problem_explained(monkeypatch):
    prompts = []
    replies = iter([{"questions": [q()] * 3}, {"questions": [q()] * 5}])

    def fake_llm(prompt, task, system):
        prompts.append(prompt)
        return next(replies)

    monkeypatch.setattr(qa, "ask_llm_json", fake_llm)
    assert len(qa.generate_questions("job", "cv")) == 5
    assert "expected 5 questions, got 3" in prompts[1]


def test_two_bad_replies_raise_llm_error(monkeypatch):
    monkeypatch.setattr(qa, "ask_llm_json", lambda *a, **k: {"questions": []})
    with pytest.raises(llm.LLMError):
        qa.generate_questions("job", "cv")
