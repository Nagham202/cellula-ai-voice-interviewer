"""Shared interview record. Talk to the team before changing it."""

import secrets
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

Status = Literal["invited", "in_progress", "done", "sent"]
Voice = Literal["male", "female"]
Language = Literal["en", "ar"]


class Question(BaseModel):
    id: int
    text: str
    skill: str
    key_points: list[str] = Field(min_length=1)
    audio: str | None = None


class Answer(BaseModel):
    question_id: int
    text: str
    follow_up: bool = False
    follow_up_question: str | None = None
    # the video of this answer, for the review page (None if nothing was recorded)
    media: str | None = None
    # how much of the answer the camera looked covered: 0 never, 1 all the time
    # (None if nothing was recorded)
    camera_covered: float | None = Field(default=None, ge=0, le=1)


class CvScore(BaseModel):
    # how well the CV fits the job, before the interview, from 0 to 100
    score: int = Field(ge=0, le=100)
    matched_skills: list[str] = []
    missing_skills: list[str] = []
    reason: str


class Score(BaseModel):
    question_id: int
    score: int = Field(ge=1, le=5)
    reason: str


class Report(BaseModel):
    strengths: list[str] = []
    weak_points: list[str] = []
    suggestion: str  # "next round" or "reject"


class Email(BaseModel):
    subject: str
    body: str
    status: Literal["draft", "approved", "sent"] = "draft"


class InterviewRecord(BaseModel):
    # Setup
    id: str
    status: Status = "invited"
    # kept separate from id, which the recruiter sees, so links can't be guessed
    token: str = Field(default_factory=lambda: secrets.token_urlsafe(16))
    candidate_name: str
    candidate_email: str
    voice: Voice = "female"
    language: Language = "en"
    deadline: datetime
    job_text: str
    cv_text: str
    questions: list[Question] = []
    cv_score: CvScore | None = None
    # how the last invitation went out: by the auto-invite rule or by the recruiter's button
    invitation_sent: Literal["auto", "manual"] | None = None
    # Interview
    answers: list[Answer] = []
    # Review
    scores: list[Score] = []
    report: Report | None = None
    email: Email | None = None
    # camera recording, if we get to it
    video: str | None = None
