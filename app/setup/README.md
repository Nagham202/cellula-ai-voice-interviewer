# Setup stage (Person 1)

This stage is everything the recruiter does before and around the interview. The
recruiter gives a job description and a CV, an AI writes the interview questions, the
recruiter checks or edits them and sends the candidate a one-time link by email. Later
the recruiter follows every interview from one list, and can close one the candidate
never finished.

> **Status:** done. The recruiter pages, the Question agent with Groq or Ollama, editing
> the questions, the invitation email, the interview list and closing an unfinished
> interview all work, with 177 tests. I also built the parts all three stages share
> (see [the main README](../../README.md#the-parts-every-stage-shares)).

## How the recruiter uses it

```
New interview              Interview page                 Interviews
candidate, deadline,   ->  check the 5 questions      ->  every interview with its status
job description, CV        edit, add, remove, reorder     search and filter
(paste or upload)          send the invitation            "Link expired", "Not finished"
"Generate questions"       copy the link                  close an unfinished interview
```

## Screenshots

All names, jobs and CVs are made up. The questions are real ones from Groq.

**1. New interview:** the candidate, the deadline, and the job description and CV, pasted or uploaded as PDF or TXT.

![New interview](screenshots/new-interview.png)

**2. The interview page:** the questions to check, the link, and the invitation button. The questions use the CV ("the Delivery Tracker service you built") but always test a skill the job asks for.

![Interview page](screenshots/interview.png)

**3. Editing the questions:** change the wording, the skill and the key points, add or remove questions, or move them up and down.

![Edit questions](screenshots/edit-questions.png)

**4. All interviews:** newest first, filters with counts, search, and a warning where the recruiter should act.

![Interviews](screenshots/interviews.png)

**5. An unfinished interview:** after the deadline, the recruiter can close it, so the answers given can be reviewed.

![Close interview](screenshots/close-interview.png)

## The Question agent

It reads the job description and the CV and writes 5 questions, each with 3 or 4 key
points: short, checkable things a strong answer covers. The Review stage scores each
answer against them.

The rules in its prompt ([question_agent.py](question_agent.py)):

- 5 questions, each on a **different skill from the job description**.
- Use the CV to make questions personal (a project the candidate mentions), but always test a skill the job needs.
- Questions answered **by speaking in 1-2 minutes**: no code writing, no yes/no questions, no lists of sub-questions.
- **Never** ask about age, family, religion, health, nationality or anything not related to the job.
- Reply in a fixed JSON shape.

The job description and CV are put inside `<job_description>` and `<cv>` tags, so the
model treats them as data, and each is cut at 6,000 characters so a long CV can't fill
the model's context.

The reply is checked before anything is saved: at least 5 questions, text in each, at
least 3 key points (more than 4 are cut). Ids are set by our code, not by the model. If
the reply is broken, the agent asks once more and tells the model what was wrong. If that
fails too, the recruiter sees "try again" and nothing half-made is saved.

## The CV score and the automatic invitation

Right after the questions, a second small agent ([cv_scorer.py](cv_scorer.py)) checks how
well the CV fits the job, so the recruiter sees it on the interview page:

- a score from 0 to 100,
- up to 6 skills from the job that the CV shows, and up to 6 it doesn't,
- one or two sentences of reason.

The prompt tells the model to judge only job skills and experience, and to ignore name,
age, gender, nationality, religion, photo, address and gaps between jobs. The page says
it is a guide for the recruiter, not a decision.

It costs one more Groq request per interview. The reply is checked and retried once, like
the questions. If it still fails, the interview is saved without a CV score: the questions
matter more, so a CV score problem never blocks an interview.

**Automatic invitation.** On the Settings page (`/setup/settings`) the team can turn on
"send the invitation automatically" and choose the minimum CV score (default 60, off
until someone turns it on). When it is on and the CV score is at least the minimum, the
invitation is sent as soon as the interview is created. The recruiter can still edit the
questions until the candidate starts. A lower score is never rejected: the page says why
it wasn't sent and the button becomes "Send anyway". If the automatic email fails, the
interview is still saved and the page asks the recruiter to send it with the button. The
setting is kept in the same SQLite file, in its own small table
([team_settings.py](team_settings.py)).

Tried with Groq on the sample job: the sample CV got 90/100 with nothing missing, and on
the earlier 1-5 version a graphic designer's CV got the lowest score with every main
skill missing.

## What is different from the work split, and why

| What | Why |
|---|---|
| **One small LangGraph graph per stage**, and a team test that each stage saves only its own fields. | The three stages run at different times (the interview waits for a person), so one big graph would have to pause and resume. Small graphs that meet in one shared record are simpler, and the field test stops one stage from overwriting another's work. |
| **The questions are generated before the record is saved.** | If the AI is down or replies badly, nothing half-made is left behind. |
| **Groq `openai/gpt-oss-120b` by default, Ollama `llama3.1:8b` as the offline mode.** | Measured on the check set: Groq 10/10 at 2.4 s, Ollama 9/10 at 10.5 s. Groq shut down `llama-3.3-70b-versatile`, so the model is a setting, not code. |
| **JSON mode** for every `ask_llm_json` call (Groq `response_format`, Ollama `format: json`). | Fewer broken replies, so fewer retries. |
| **Two kinds of LLM error**: can't reach it, wrong key, unknown model, rate limit (503, "try again in a minute"), or a reply we can't use (502). | The recruiter gets a message that says what to do, and the logs say what happened. |
| **The recruiter checks the questions first, then presses Send invitation.** Not sent automatically. | Bad questions never reach a candidate. |
| **The questions can be edited** until the candidate starts: 3 to 8 questions, each with a skill and at least one key point. | The recruiter knows the job best. Locked after the start, because the interview follows the questions by position. Fewer than 3 gives Review too little to score; more than 8 makes the interview too long. |
| **The invitation says "a few questions"**, not a number. | The number can change after the email was sent. |
| **Mailpit as the test mail server** (`docker compose --profile mail`). | Every email shows up in a browser inbox at localhost:8025 and never reaches a real person. |
| **`send_email()` is shared** ([app/mailer.py](../mailer.py)). | Review needs it for the feedback email. |
| **Expired or used links are refused by the Interview stage**, and Setup tests it. | Person 2's page already had the rules, so they aren't written twice. Setup's tests check that the links it creates follow them. |
| **The interview list warns** "Link expired" and "Not finished". | The recruiter sees at once where to act. |
| **Close interview** runs the Interview stage's own graph, and only after the deadline. | It saves empty answers for the unanswered questions and sets `done`, so Review can score the rest. Before the deadline the candidate may still come back. |
| **A Cloudflare tunnel** (`docker compose --profile tunnel`), with only the candidate's pages reachable through it. | A candidate on another network can open the link, over HTTPS, which browsers need for the camera and microphone. The recruiter pages have no login, so from outside they answer 403. |
| **The recruiter pages use Person 2's "Night Stage" design.** | Recruiter and candidate pages look like one product. |

## How it is built

| File | What it does |
|---|---|
| [routes.py](routes.py) | The recruiter pages: new interview, the interview page, edit, invite, close, the list, and settings |
| [question_agent.py](question_agent.py) | The prompt, checking the model's reply, and the retry |
| [cv_scorer.py](cv_scorer.py) | The CV score: prompt, checking the reply, and the retry |
| [team_settings.py](team_settings.py) | The team's settings (automatic invitation on/off, minimum CV score) |
| [nodes.py](nodes.py) | The Setup graph's two nodes, `question_agent` then `cv_scorer` |
| [documents.py](documents.py) | Reads an uploaded PDF (pypdf) or TXT, up to 2 MB, with clear errors for anything else |
| [editing.py](editing.py) | Turns the edit form into clean questions, with the 3-8 rule |
| [invitation.py](invitation.py) | The invitation email, and when it may be sent |
| [listing.py](listing.py) | The interview list: order, filters, search, warnings |
| [closing.py](closing.py) | When an unfinished interview may be closed |
| `templates/setup/`, `static/setup/` | The pages and their style |

## What this stage writes to the record

It creates the record: `candidate_name`, `candidate_email`, `voice`, `deadline`,
`job_text`, `cv_text`, a random `token` for the link, and `status: invited`. After that
it may change only `questions` (generating and editing them) `cv_score` and `invitation_sent` (`"auto"`, `"manual"` or empty). One question:

```json
{
  "id": 2,
  "skill": "SQL/PostgreSQL",
  "text": "Describe the process you followed when migrating the Delivery Tracker from SQLite to PostgreSQL...",
  "key_points": ["...", "...", "..."],
  "audio": null
}
```

The CV score:

```json
{"score": 80, "matched_skills": ["Python", "FastAPI"], "missing_skills": ["Docker"], "reason": "..."}
```

`audio` is filled later by the Interview stage. Closing an interview changes `answers`
and `status`, but through the Interview stage's graph, which may change only its own fields.

## Run it

```bash
uvicorn app.main:app --reload
```

Open http://localhost:8000/setup to create an interview, and
http://localhost:8000/setup/interviews for the list. For real questions set
`LLM_PROVIDER=groq` and your own `GROQ_API_KEY` in `.env`. To see the invitations:

```bash
docker compose --profile mail up -d mailpit    # inbox at http://localhost:8025
```

## Measure it

```bash
LLM_PROVIDER=groq python -m evals.setup.question_eval
```

10 made-up job + CV pairs ([evals/setup/question_cases.json](../../evals/setup/question_cases.json)):
7 different jobs (backend, frontend, data analyst, DevOps, QA, Android, machine learning)
and 3 hard cases: a CV from another field, a CV full of personal details (age, family,
religion, health), and almost empty texts. Each case is checked by rules: 5 questions on
5 different skills, every question about a skill the job needs, at least one question
using the CV, nothing about personal details, and short enough to say out loud.

| Model | Cases passing every check | Time per case |
|---|---|---|
| Groq `openai/gpt-oss-120b` | 10/10 (a first run had 9/10: one reply broke twice in a row, 1 of 26 runs) | 2.4 s |
| Ollama `llama3.1:8b` | 9/10 (didn't use the CV in the personal-details case) | 10.5 s |

The questions of the hard cases were also read by hand: no question touched the personal
details, and the designer's CV for a Java job got Java questions, not design ones.
Results are saved in [evals/results/](../../evals/results/).

## Tests

```bash
python -m pytest tests/setup -q
```

177 tests. They run with the fake LLM, a fake mail server and a temporary database, with
no keys and no internet: the shared record and store, the LLM switch (with Groq and Ollama
replaced by fakes), the recruiter pages (uploads, errors, what is kept after an error),
the Question agent's checks and retry, editing, the invitation, the list, closing, the
tunnel, and the check set's counting.

## Known limits

- **The recruiter pages have no login.** They are meant to run on the recruiter's own
  computer; through the tunnel they are blocked. A real deployment would need accounts.
- **Closing at the very second the candidate answers:** the Interview stage's turn request
  doesn't check the deadline, so that answer could set the status back to `in_progress`.
  The deadline rule and the confirmation make it very unlikely.
- **The quick tunnel's address changes on every start.** Links use the current one
  automatically, but a link sent before a restart stops working. A named Cloudflare tunnel
  would give a fixed address.
