import pytest
from pydantic import ValidationError

from app.schemas import Answer


def test_old_answers_still_work_without_the_new_fields():
    answer = Answer(question_id=1, text="My answer")
    assert answer.media is None
    assert answer.camera_covered is None


def test_answer_keeps_its_video_and_camera_signal():
    answer = Answer(question_id=1, text="My answer",
                    media="media/answers/a1_t1.webm", camera_covered=0.25)
    assert answer.media == "media/answers/a1_t1.webm"
    assert answer.camera_covered == 0.25


@pytest.mark.parametrize("bad", [-0.1, 1.5])
def test_camera_signal_must_be_between_0_and_1(bad):
    with pytest.raises(ValidationError):
        Answer(question_id=1, text="My answer", camera_covered=bad)
