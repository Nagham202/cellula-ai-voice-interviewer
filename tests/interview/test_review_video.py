"""The recruiter sees each answer's video on the review page."""
from fastapi.testclient import TestClient

from app import store
from app.main import app
from app.schemas import Answer
from tests.review.test_routes import make_record

client = TestClient(app)


def test_review_page_shows_each_answer_with_its_video():
    record = make_record(answers=[
        Answer(question_id=1, text="I use pytest.", media="media/answers/a_t1_abc.webm", camera_covered=0.35),
        Answer(question_id=1, text="I mock the database.", follow_up=True,
               follow_up_question="How do you fake the database?", media="media/answers/a_t2_def.webm"),
    ])
    store.create(record)

    page = client.get(f"/setup/interviews/{record.id}/review").text

    assert '<video class="answer-video" controls preload="metadata" src="/media/answers/a_t1_abc.webm">' in page
    assert 'src="/media/answers/a_t2_def.webm"' in page
    assert "Main answer" in page and "Follow-up" in page
    assert "How do you fake the database?" in page
    assert "Camera covered 35% of the answer" in page


def test_an_answer_without_a_video_shows_only_its_text():
    store.create(make_record())

    page = client.get("/setup/interviews/review-route/review").text

    assert "<video" not in page
    assert "I use pytest and fake dependencies." in page
