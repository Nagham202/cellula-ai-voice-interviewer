from datetime import datetime, timedelta

from fastapi.testclient import TestClient

from app import llm, store
from app.main import app
from app.setup.documents import MAX_UPLOAD_BYTES

client = TestClient(app)

FUTURE = (datetime.now() + timedelta(days=7)).strftime("%Y-%m-%dT%H:%M")


def make_pdf(text: str) -> bytes:
    """A minimal one-page PDF containing the given text."""
    stream = f"BT /F1 12 Tf 72 720 Td ({text}) Tj ET".encode()
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
        b"/Resources << /Font << /F1 5 0 R >> >> /Contents 4 0 R >>",
        b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    pdf, offsets = b"%PDF-1.4\n", []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(pdf))
        pdf += b"%d 0 obj\n" % number + body + b"\nendobj\n"
    xref = len(pdf)
    pdf += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    pdf += b"".join(b"%010d 00000 n \n" % o for o in offsets)
    pdf += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objects) + 1, xref)
    return pdf


def form(**overrides) -> dict:
    data = {
        "candidate_name": "Sara Example",
        "candidate_email": "sara@example.com",
        "voice": "female",
        "deadline": FUTURE,
        "job_text": "Junior Python developer",
        "cv_text": "2 years of Python",
    }
    data.update(overrides)
    return data


def post(data: dict, files: dict | None = None):
    return client.post("/setup/interviews", data=data, files=files, follow_redirects=False)


def test_form_page_loads():
    response = client.get("/setup")
    assert response.status_code == 200
    assert "New interview" in response.text


def test_create_with_pasted_text_saves_record_with_questions():
    response = post(form())
    assert response.status_code == 303

    interview_id = response.headers["location"].rsplit("/", 1)[-1]
    record = store.get(interview_id)
    assert record.status == "invited"
    assert len(record.questions) == 5
    assert record.job_text == "Junior Python developer"


def test_new_interview_uses_the_selected_language_and_arabic_fake_questions():
    test_client = TestClient(app)
    test_client.post("/language", data={"language": "ar"})
    response = test_client.post(
        "/setup/interviews",
        data=form(language="ar"),
        follow_redirects=False,
    )
    assert response.status_code == 303
    interview_id = response.headers["location"].rsplit("/", 1)[-1]
    record = store.get(interview_id)
    assert record.language == "ar"
    assert "كيف تتعامل" in record.questions[0].text
    assert "تُظهر السيرة الذاتية" in record.cv_score.reason
    page = test_client.get(response.headers["location"])
    assert "توافق السيرة الذاتية" in page.text
    assert "الإعدادات" in page.text
    assert "إعدادات الفريق" in test_client.get("/setup/settings").text


def test_created_page_shows_questions_and_public_link(monkeypatch):
    from app.config import settings
    monkeypatch.setattr(settings, "public_base_url", "https://example.trycloudflare.com/")

    page = client.get(post(form()).headers["location"])
    record = store.list_all()[0]
    assert page.status_code == 200
    assert f"https://example.trycloudflare.com/interview/{record.token}" in page.text
    assert "localhost" not in page.text
    assert record.questions[0].text in page.text


def test_created_page_shows_the_cv_match():
    page = client.get(post(form()).headers["location"])
    record = store.list_all()[0]
    assert record.cv_score.score == 80
    assert "CV match" in page.text
    assert record.cv_score.reason in page.text
    assert "Docker" in page.text


def test_interview_is_still_created_when_cv_scoring_fails(monkeypatch):
    def broken(*args, **kwargs):
        raise llm.LLMError("no valid JSON")

    monkeypatch.setattr("app.setup.cv_scorer.ask_llm_json", broken)
    page = client.get(post(form()).headers["location"])
    record = store.list_all()[0]
    assert len(record.questions) == 5
    assert record.cv_score is None
    assert "No CV score" in page.text


def test_cv_can_be_uploaded_as_pdf():
    pdf = make_pdf("Sara knows FastAPI and pytest")
    response = post(form(cv_text=""), files={"cv_file": ("cv.pdf", pdf, "application/pdf")})
    assert response.status_code == 303
    assert "Sara knows FastAPI and pytest" in store.list_all()[0].cv_text


def test_job_can_be_uploaded_as_txt():
    response = post(form(job_text=""), files={"job_file": ("job.txt", b"Backend role", "text/plain")})
    assert response.status_code == 303
    assert store.list_all()[0].job_text == "Backend role"


def test_missing_cv_shows_error_and_saves_nothing():
    response = post(form(cv_text="  "))
    assert response.status_code == 400
    assert "Please paste the CV" in response.text
    assert store.list_all() == []


def test_word_file_is_refused():
    response = post(form(cv_text=""), files={"cv_file": ("cv.docx", b"...", "application/octet-stream")})
    assert response.status_code == 400
    assert "only PDF or TXT" in response.text


def test_file_over_2_mb_is_refused():
    big = b"a" * (MAX_UPLOAD_BYTES + 10)
    response = post(form(cv_text=""), files={"cv_file": ("cv.txt", big, "text/plain")})
    assert response.status_code == 400
    assert "larger than 2 MB" in response.text


def test_pdf_without_text_is_refused():
    response = post(form(cv_text=""), files={"cv_file": ("scan.pdf", make_pdf(""), "application/pdf")})
    assert response.status_code == 400
    assert "no text found" in response.text


def test_past_deadline_is_refused():
    response = post(form(deadline="2020-01-01T10:00"))
    assert response.status_code == 400
    assert "future" in response.text


def test_unknown_voice_is_refused():
    assert post(form(voice="robot")).status_code == 400


def test_form_keeps_typed_values_after_an_error():
    response = post(form(cv_text="", candidate_name="Lina Example"))
    assert 'value="Lina Example"' in response.text


def test_llm_down_shows_message_and_saves_nothing(monkeypatch):
    def llm_down(*args, **kwargs):
        raise llm.LLMUnavailableError("Ollama is not running")

    monkeypatch.setattr("app.setup.question_agent.ask_llm_json", llm_down)
    response = post(form())
    assert response.status_code == 503
    assert "not available" in response.text
    assert store.list_all() == []


def test_unknown_interview_gives_404():
    assert client.get("/setup/interviews/nope").status_code == 404
