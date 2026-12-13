# AI Voice Interviewer

A multi-agent voice interviewer. A recruiter uploads a job description and a CV; the
candidate gets a one-time link and answers 5 spoken questions by microphone; an
Evaluator scores the answers and drafts an email that is sent only after the
recruiter approves it.

Cellula Technologies internship graduation project, built by a team of three.
Only made-up job descriptions and CVs are used, never real people's data.

## Quick start

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env          # defaults use the fake LLM: no keys needed
pytest -q                     # all tests should pass
uvicorn app.main:app --reload
```

Open http://localhost:8000/health. You should see `{"status":"ok","llm_provider":"fake"}`.
The recruiter page is at http://localhost:8000/setup.

## Run with Docker

```bash
cp .env.example .env
docker compose up -d --build
docker compose ps              # app should be "healthy"
docker compose logs -f app
docker compose down            # stop (data is kept in Docker volumes)
```

Ollama: on a Mac, install the Ollama app and run it natively (it uses the GPU; inside
Docker it can only use the CPU). The app container reaches it automatically. To run
Ollama inside Docker instead, set `OLLAMA_BASE_URL_DOCKER=http://ollama:11434` in `.env`
and start with `docker compose --profile ollama up -d`.

Email: `docker compose --profile mail up -d` starts Mailpit, a test mail server.
Invitations sent from the recruiter page show up at http://localhost:8025 instead of
a real inbox. It works for the app in Docker and for `uvicorn` on your Mac.

## How it fits together

Three stages, each run by its own small LangGraph graph, meet only in one shared
interview record saved in SQLite.

| Stage | Owner | Graph nodes |
|---|---|---|
| Setup | Person 1 | `question_agent` |
| Interview | Person 2 | `speak_questions` → `transcribe_answers` → `interviewer_agent` |
| Review | Person 3 | `evaluator_agent` → `report_writer` → `email_writer` |

Status: `invited` → `in_progress` → `done` → `sent`.

## Where to put your work

| You want to... | Do this |
|---|---|
| Replace a fake node with a real one | Edit the function in `app/<your stage>/nodes.py`. Keep the name and `def node(state) -> dict`. |
| Add an endpoint | Add it to `router` in `app/<your stage>/routes.py` (already included by `main.py`). |
| Save to the record | `store.update_fields(id, {only your fields})`. Never save the whole record. |
| Call the LLM | `ask_llm_json(prompt, task="<your task>")` from `app/llm.py`. |
| Change the fake LLM's reply | Edit `samples/fake_llm/<your task>.json`. |
| Start from sample data | Person 2: `samples/record_after_setup.json`. Person 3: `samples/record_after_interview.json`. |
| Write tests | `tests/<your stage>/`. Every test gets a temporary database and the fake LLM automatically. |

Shared files (`app/schemas.py`, `app/graph.py`, `app/config.py`, `app/store.py`,
`app/llm.py`, `app/main.py`) change only after a message in the group.

## Team rules

- One branch per person; merge your own pull request once the tests pass.
- Write only in your own folder.
- Never commit `.env`, API keys or the email password.
- Tests use the fake LLM, so they run without Groq or Ollama.

<!-- Coming next: Docker Compose, CI, architecture diagram, one section per stage. -->
