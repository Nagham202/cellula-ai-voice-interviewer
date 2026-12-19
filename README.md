# AI Voice Interviewer

A multi-agent voice interviewer. A recruiter gives a job description and a CV; an AI
writes 5 interview questions; the candidate gets a one-time link by email and answers
the questions out loud; an Evaluator scores the answers and drafts a feedback email
that is sent only after the recruiter approves it.

Cellula Technologies internship graduation project, built by a team of three.
Only made-up job descriptions and CVs are used, never real people's data.

## Languages

Use the language button in the recruiter pages to switch the interface between
English and Modern Standard Arabic. New interviews use the selected language for
questions, the candidate interview, speech recognition, review content, invitation
emails, and review PDFs. Existing interviews keep the language saved when they
were created. Arabic interviews currently use a single Jordanian Arabic voice.

| Stage | Owner | What it does | Status |
|---|---|---|---|
| Setup | Person 1 | Recruiter pages, Question agent, invitation email ([details](app/setup/README.md)) | Done |
| Interview | Person 2 | Live voice interview with follow-ups ([details](app/interview/README.md)) | Done |
| Review | Person 3 | Scores, report, PDF, feedback email after approval ([details](app/review/README.md)) | Done |

## Screenshots

### New Interview
![New Interview](docs/Screnshots/new-interview.png)

### Review Page
![Review Page](docs/Screnshots/review.png)

### CV Box
![CV Box](docs/Screnshots/CV.png)

### Job Description Box
![Job Description](docs/Screnshots/JD.png).

## How it works

```mermaid
flowchart TD
    recruiter([Recruiter])
    candidate([Candidate])
    llm[("LLM<br/>Groq, Ollama or fake")]
    db[("SQLite<br/>one record per interview")]
    mail["Email over SMTP<br/>(Mailpit while testing)"]

    subgraph setup["Setup (Person 1)"]
        form["Recruiter page /setup<br/>paste or upload job + CV"]
        qa["Question agent<br/>5 questions with key points"]
        invite["Send invitation"]
    end

    subgraph interview["Interview (Person 2)"]
        page["Candidate page /interview/token<br/>camera and microphone check"]
        turn["Each answer: speech to text, classifier,<br/>follow-up writer, text to speech"]
        igraph["Interview graph, after the end<br/>speak_questions, transcribe_answers, interviewer_agent"]
    end

    subgraph review["Review (Person 3)"]
        rgraph["Review graph<br/>evaluator_agent, report_writer, email_writer"]
    end

    recruiter --> form --> qa
    qa <--> llm
    qa --> db
    recruiter -->|checks the questions| invite --> mail -->|one-time link| candidate
    candidate --> page --> turn
    turn <--> llm
    turn --> db
    page -->|interview ends| igraph --> db
    db --> rgraph
    rgraph <--> llm
    rgraph -->|report and draft email| recruiter
    recruiter -->|approves| mail
```

The three stages never call each other. They meet only in **one shared interview
record** ([app/schemas.py](app/schemas.py)), saved in SQLite. Each stage has its own
small LangGraph graph ([app/graph.py](app/graph.py)) and may save **only its own fields**;
a test fails if a stage writes anything else.

| Stage | Fields it may change |
|---|---|
| Setup | creates the record, `questions` |
| Interview | `questions` (audio), `answers`, `status` |
| Review | `scores`, `report`, `email`, `status` |

The status shows where an interview is:

```mermaid
stateDiagram-v2
    direction LR
    [*] --> invited: Setup creates it
    invited --> in_progress: candidate starts
    in_progress --> done: interview ends
    done --> sent: recruiter approves the email
```

The link only starts an interview while the status is `invited` and the deadline hasn't
passed. A page refreshed during the interview continues where it stopped.

### The parts every stage shares

| File | What it is |
|---|---|
| [app/schemas.py](app/schemas.py) | The interview record and its parts (Pydantic) |
| [app/store.py](app/store.py) | SQLite storage. `update_fields` saves only the fields you pass, inside a lock, so two stages saving at once don't overwrite each other |
| [app/llm.py](app/llm.py) | `ask_llm_json()`: one function for every agent. `LLM_PROVIDER` picks Groq, Ollama or the fake (fixed replies from `samples/fake_llm/`, used by all tests) |
| [app/graph.py](app/graph.py) | One graph per stage, and `run_stage()`, which saves only the stage's own fields that changed |
| [app/mailer.py](app/mailer.py) | `send_email()`: invitations and feedback emails |
| [app/config.py](app/config.py) | Settings, read from `.env` |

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

For real questions and real speech-to-text, put your own Groq key in `.env` and set
`LLM_PROVIDER=groq` and `STT_PROVIDER=groq`. Each person uses their own key.

On a Mac with Python from python.org, run this once, or downloads (like the interview
voices) fail with `CERTIFICATE_VERIFY_FAILED`:

```bash
"/Applications/Python 3.12/Install Certificates.command"
```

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

## Share the interview with a candidate outside your network (tunnel)

```bash
docker compose --profile tunnel up -d
```

This starts a free Cloudflare quick tunnel: a public `https://….trycloudflare.com` address
for the app, with no account needed. Invitation links use it automatically. The address
is new every time the tunnel starts, and the app asks the tunnel for it again every 30
seconds, so links never point to an old one. HTTPS also matters for the candidate page:
browsers allow the camera and microphone only on HTTPS (or `localhost`).

Through the tunnel, **the candidate's parts are open** (`/interview/…`, `/static/…`,
`/media/…`, `/health`). The recruiter pages answer 403 from outside, and the recruiter
keeps using http://localhost:8000. Cloudflare marks every request it forwards (`cf-ray`
header), which is how the app tells them apart.

### Let a teammate use the whole app from her laptop

One laptop runs the app and the tunnel and works as the server; a teammate opens the
recruiter pages from her own laptop, anywhere, with nothing to install.

1. Make a password and put it in `.env` on the server laptop:
   ```bash
   python -c "import secrets; print(secrets.token_urlsafe(16))"
   ```
   ```
   TEAM_PASSWORD=<the password>
   ```
2. Restart the app (`docker compose up -d app`) and start the tunnel.
3. Find the address: `docker compose logs tunnel | grep trycloudflare`.
4. Send the teammate the address + `/setup` and, separately, the password. Her browser
   asks for it once; any user name works.

Candidates never need the password. Without `TEAM_PASSWORD` the recruiter pages stay
local only. The password must be at least 12 characters, and the app never writes it to
the log. Anyone who has it can see every interview, CVs and answers included, so share
it only with the team and pick a new one after the demo.

Running the app with `uvicorn` on your Mac instead of in Docker: set
`TUNNEL_TARGET=http://host.docker.internal:8000` and `TUNNEL_METRICS_URL=http://localhost:2000`
in `.env`, and start only the tunnel: `docker compose --profile tunnel up -d tunnel`.

A quick tunnel doesn't live forever: after some time Cloudflare deletes it, even though
the container keeps running. The app notices (cloudflared's `/ready` page) and stops putting
that address in invitations. Before a demo, start a fresh one:
`docker compose --profile tunnel up -d --force-recreate tunnel`.

Stop it when you're done (`docker compose stop tunnel`): while it runs, anyone with the
address can reach the candidate page. A quick tunnel is for demos and testing; a real
deployment would use a named tunnel with a fixed address and a personal login for each recruiter.

## Settings

All settings are in `.env` (copy it from [.env.example](.env.example)). The main ones:

| Setting | Values | Default |
|---|---|---|
| `LLM_PROVIDER` | `fake`, `groq`, `ollama` | `fake` |
| `GROQ_API_KEY`, `GROQ_MODEL` | your key; a Groq model | empty; `openai/gpt-oss-120b` |
| `OLLAMA_BASE_URL`, `OLLAMA_MODEL` | where Ollama runs; a pulled model | `http://localhost:11434`; `llama3.1:8b` |
| `STT_PROVIDER`, `TTS_PROVIDER` | speech to text; text to speech | `fake`; `piper` |
| `PUBLIC_BASE_URL` | the start of the link in the invitation (the tunnel's address replaces it while the tunnel runs) | `http://localhost:8000` |
| `TEAM_PASSWORD` | lets teammates use the recruiter pages through the tunnel (12+ characters) | empty: recruiter pages only on this computer |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD` | the mail server | Mailpit on `localhost:1025` |

## How well it works

Each stage measures its agents on fixed, made-up cases. Results are saved in
[evals/results/](evals/results/).

| What | Command | Result |
|---|---|---|
| Question agent, 10 job + CV pairs (7 jobs, 3 hard cases) | `python -m evals.setup.question_eval` | Groq `gpt-oss-120b`: 10/10 cases pass every check, 2.4 s each. Ollama `llama3.1:8b`: 9/10, 10.5 s each |
| Interview classifier, 44 labelled sentences | `python -m evals.interview.classifier_eval` | Groq `gpt-oss-120b`: 39/44 (89%), 0 errors, 0.82 s each; no request was ever saved as an answer. [Details](app/interview/README.md#evaluation) |
| Review evaluator, 30 labelled answers | `python -m evals.review.evaluator_eval` | Live Groq results pending; Ollama requires a running service |

The Question agent checks: 5 questions on 5 different skills, every question about a
skill the job needs, at least one question using the CV, nothing about age, family,
religion, health or nationality, and questions short enough to answer out loud.

## Tests

```bash
pytest -q
```

The complete suite currently has 294 passing tests. Docker smoke tests require a
running Docker Desktop/Linux engine. The repository does not require `.env` for
tests or for the fake-provider default mode.

Every test gets its own temporary database, the fake LLM and fake speech, so the tests
need no keys, no internet and no downloads. CI runs them, and builds the Docker image,
on every push and pull request ([.github/workflows/ci.yml](.github/workflows/ci.yml)).

## Where to put your work

| You want to... | Do this |
|---|---|
| Replace a fake node with a real one | Edit the function in `app/<your stage>/nodes.py`. Keep the name and `def node(state) -> dict`. |
| Add an endpoint | Add it to `router` in `app/<your stage>/routes.py` (already included by `main.py`). |
| Save to the record | `store.update_fields(id, {only your fields})`. Never save the whole record. |
| Call the LLM | `ask_llm_json(prompt, task="<your task>", system=...)` from `app/llm.py`. |
| Change the fake LLM's reply | Edit `samples/fake_llm/<your task>.json`. |
| Send an email | `send_email(to, subject, body)` from `app/mailer.py`. |
| Start from sample data | Interview: `samples/record_after_setup.json`. Review: `samples/record_after_interview.json`. |
| Write tests | `tests/<your stage>/`. |
| Measure an agent | Add a script and its cases under `evals/<your stage>/`, like the two above. |

Shared files (`app/schemas.py`, `app/graph.py`, `app/config.py`, `app/store.py`,
`app/llm.py`, `app/mailer.py`, `app/main.py`, `requirements.txt`, `.env.example`,
`samples/`) change only after a message in the group.

## Team rules

- One branch per person. Pull `main` into your branch before you start, and merge small
  pull requests often, once the tests pass.
- Write only in your own folder.
- Never commit `.env`, API keys or the email password.
- Only made-up data, never a real person's CV.
- Tests use the fake LLM, so they run without Groq or Ollama.
