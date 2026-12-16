# AI Voice Interviewer

## Slide 1 — Title
- AI Voice Interviewer
- Setup, Voice Interview, Review and Reporting
- Cellula Technologies Internship Team

## Slide 2 — Problem
- Recruiters spend time writing questions and reviewing notes.
- Multiple stages can use inconsistent evidence.
- Feedback quality varies.
- Speech, browser, LLM and email systems need a controlled workflow.

## Slide 3 — Solution
1. Recruiter provides job description and CV.
2. Setup agent generates questions.
3. Candidate opens a one-time invitation.
4. Voice interview captures and transcribes answers.
5. Review agents score and report.
6. Recruiter approves and sends feedback.

## Slide 4 — Architecture
- Setup -> shared Pydantic/SQLite record -> Interview -> Review
- LangGraph runs one graph per stage.
- Stages may update only their owned fields.
- FastAPI serves recruiter and candidate pages.

## Slide 5 — Setup
- PDF/TXT or pasted documents.
- Five editable questions.
- 3–8 questions in the editing workflow.
- SMTP invitation with public interview link.
- Interview list and unfinished-interview closing.

## Slide 6 — Interview
- Camera/microphone checks and consent.
- Countdown and voice recording.
- Piper or fake text-to-speech.
- Groq, local Whisper or fake speech-to-text.
- Classification and follow-ups.
- Refresh and duplicate-answer protection.

## Slide 7 — Review
- One score per question.
- Main and follow-up answers grouped together.
- Strengths and weak points.
- `next round` or `reject`.
- Candidate email draft.

## Slide 8 — Recruiter Review Workflow
- Generate review.
- Inspect scores and recordings.
- Edit report.
- Edit email.
- Approve.
- Send.
- Download PDF.

## Slide 9 — Email Safeguards
- `draft -> approved -> sent`
- Empty subject or body is blocked.
- Sent email cannot be edited.
- SMTP failure leaves approved state unchanged.
- Successful SMTP changes both email and interview status to sent.

## Slide 10 — Evaluation
- 10 Setup job/CV cases.
- 40 Interview classifier sentences.
- 30 Review evaluator answers.
- Exact accuracy.
- Within-one accuracy.
- Mean absolute error.
- Confusion matrix and timing.

## Slide 11 — Evaluation Status
- 271 tests pass.
- Fake-review evaluation confirms the implementation.
- Groq requires a configured API key.
- Ollama requires a running service and model.
- Real comparison results are not estimated.

## Slide 12 — Quality and Safety
- Pydantic validation.
- SQLite field-level updates.
- Made-up candidate and job data.
- Fake providers for offline tests.
- Candidate-only quick-tunnel allow-list.
- No email before approval.

## Slide 13 — Limitations and Next Steps
- Recruiter authentication.
- CSRF protection.
- Secure media retention.
- Automatic Review execution.
- Durable background queue.
- Live Groq/Ollama comparisons.
- Human reviewer fairness studies.

## Slide 14 — Conclusion
- Three-stage agent architecture is complete.
- Voice interview, review, PDF and email workflow operate end to end.
- Test isolation and field ownership are strong.
- The remaining work is mainly production security and live evaluation.
