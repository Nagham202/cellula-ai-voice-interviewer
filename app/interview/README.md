# Interview stage (Person 2)

This stage runs the live interview. The candidate opens the one-time link, checks
the camera and microphone, and then talks with an AI interviewer by voice. Every
answer is turned into text and saved in the shared record, so the Review stage can
score it.

> **Status:** the whole stage works from start to end in this repo: the page, the
> server, speech-to-text, text-to-speech, the interview graph and 66 tests. It runs
> with the fake LLM for now. When Groq is connected in `app/llm.py`, the classifier,
> the follow-ups and the help answers use it, with no change here.

## How one interview runs

```
Lobby                    Interview room                                   End
camera and mic check -> welcome and question 1 (voice only)           -> "Thank you" page
instructions            5-second countdown, then recording starts
consent checkbox        the candidate presses "Done answering"
                        the AI replies: the next question, one follow-up,
                        or help (repeat or clarify)
                        ... until "Anything to add?" and the closing words
```

## Screenshots

The camera was covered on purpose in these screenshots.

**1. Lobby:** the candidate turns on the camera and microphone, reads the rules and agrees to be recorded.

![Lobby](screenshots/lobby.png)

**2. Covered camera warning:** shown when the camera picture is very dark or has no details. The candidate can still start.

![Covered camera warning](screenshots/lobby-camera-covered.png)

**3. The interviewer speaks:** the question is spoken only, never shown on screen.

![The interviewer speaks](screenshots/room-speaking.png)

**4. Recording:** the candidate answers and presses Done answering, for up to 2 minutes.

![Recording](screenshots/room-recording.png)

**5. Help:** the rules again, at any time.

![Help](screenshots/help.png)

**6. End interview:** the page asks before ending the interview early.

![End interview](screenshots/end-dialog.png)

**7. The end:** the candidate sees a thank-you page, never the results.

![The end](screenshots/finished.png)

## What is different from the work split, and why

| What | Why |
|---|---|
| **A real conversation:** welcome, question, 5-second countdown, recording, a short "Okay" while the server works, then the reply. "Anything to add?" comes before the closing words. | So it feels like a real interview, not a form. |
| **Questions are spoken only**, never shown on screen. | Like a real interview: the candidate can't read the question and answer from the text. |
| **A classifier** sorts what the candidate said into `answer`, `dont_know`, `repeat`, `clarify`, `hint`, `score`, `go_back`, `off_topic` or `silence`. Plain Python decides what happens next, not the LLM. Requests never count as answers. | The candidate can't talk the interviewer into skipping a question or giving a score, and "Can you repeat that?" is never saved as an answer. It got 15 of 15 right on Groq, in about 0.7 s, and it is now measured on 40 hand-labelled sentences (see [Measure it](#measure-it)). |
| **Clarify** explains the question, or a word in it, in different words each time, without giving the answer. | A candidate who doesn't know one word still gets a fair chance. |
| **Follow-up:** at most one per question, after a short answer or when a detail is worth asking about. It also sees the CV, so it can ask about the candidate's own experience, for example "Your CV mentions a payment API. How did you test it?". It uses only facts written in the CV, and never the candidate's contact details. | One follow-up keeps the interview short. Linking the answer to the CV is what a real recruiter does. |
| **Video** with the voice for every answer, at low quality (250 kbps). The work split said microphone only, with video later. | The recruiter can see the candidate while they answer. |
| **Speech-to-text on Groq** (`whisper-large-v3-turbo`). Local `faster-whisper` stays as a private mode (`STT_PROVIDER=local`). A voice check (VAD) runs first. | `faster-whisper` on a laptop CPU took 13 to 65 s per answer. With Groq, a whole turn takes about 4 s on average. The VAD check stops Whisper from writing "Thank you." when there is only silence. |
| **Lobby:** camera and microphone check, instructions, and a consent checkbox. | We start only when the devices work, and we never record anyone without their consent. |
| **End interview** button with a confirmation, and a **Help** button. | The candidate can leave at any time. Questions that were not answered are saved with empty text. |
| **Error handling:** a Try again button when the internet cuts or the voice doesn't play. The server never takes the same answer twice, and a refreshed page continues where it stopped. | A short network problem shouldn't ruin an interview. |
| **Covered camera check:** a warning in the lobby, and a measure during every answer. | We warn instead of blocking, because a dark room can look like a covered camera. The recruiter sees the measure in the record. |
| **The LLM was chosen by measuring:** Groq `openai/gpt-oss-20b` by default, and Ollama `qwen2.5:3b` as a private mode (11 of 13 right, about 3.2 s). `qwen2.5:1.5b` got 7 of 13, and 8B models don't fit in my laptop's memory. | The numbers decided, as the work split asks. |
| **This stage's own table** (`interview_sessions`) for the conversation and the progress. | A team test lets this stage change only `questions`, `answers` and `status` in the shared record, and only this stage needs the conversation. |
| **The interview graph runs after the interview, in the background.** | A graph can't wait for the candidate between turns. Running it at the end keeps the record complete for the Review stage, and the candidate never waits for it. |
| **An evaluation set for the classifier:** 40 hand-labelled sentences and a script that measures it. | So we know how well it works from numbers, not from a feeling. An LLM failure is counted as an error, never as a right answer. |
| **LangSmith tracing**, off by default. | When something goes wrong in a turn, we can see which step it was, with its input, output and time. |
| **Video file names with a random part.** | Anyone who knows an address under `/media` can open it, so the addresses must not be guessable. |
| **Voices download once into the Docker volume**, with a command to download them before a demo. | The image stays small, the voices stay after `docker compose down`, and the first candidate doesn't wait. |
| **Fake speech** (`STT_PROVIDER=fake`, `TTS_PROVIDER=fake`) for tests. | Tests and CI run with no keys and no downloads, like the fake LLM. |

## How it is built

| File | What it does |
|---|---|
| `routes.py` | The candidate's page, and three requests: `POST /interview/{token}/start`, `/turn` and `/end`. Before a turn it joins the shared record and this stage's own table into one dict, and after the turn it splits the dict again to save it. |
| `interviewer.py` | The decisions: welcome, follow-up or next question, side requests, "Anything to add?", the closing words, and ending early. Plain Python, and it saves nothing itself. |
| `classifier.py` | The LLM puts one label on what the candidate said. |
| `writer.py` | The LLM writes a follow-up, or explains a question the candidate didn't understand. |
| `stt.py` | Speech-to-text: Groq, local faster-whisper, or fake. |
| `tts.py` | Text-to-speech with Piper. The same sentence is made only once, then reused. |
| `session_store.py` | This stage's own table, `interview_sessions`, for the conversation and the progress. |
| `nodes.py` | The interview graph's nodes. |
| `settings.py` | `STT_PROVIDER`, `TTS_PROVIDER` and the folder for the voice models. |
| `templates/interview.html`, `static/interview/` | The candidate's page. |

**Why the live interview is not the graph:** a LangGraph graph runs in one go, and it
can't wait for the candidate between turns. So the conversation runs turn by turn in
`routes.py` and `interviewer.py`, and the graph (`speak_questions → transcribe_answers →
interviewer_agent`) runs in the background when the interview ends, so the candidate
never waits for it. It gives every question its own audio, transcribes any recording
that has no text, saves empty answers for questions that were not answered, and sets
the status to `done`. The same graph can close an interview the candidate left open
without pressing End interview: `graph.run_stage("interview", interview_id)`.

## What this stage writes to the record

Only its own fields: `questions[].audio`, `answers` and `status`. One answer looks like this:

```json
{
  "question_id": 5,
  "text": "In my internship we had a Dockerfile that started from a Python image ...",
  "follow_up": true,
  "follow_up_question": "Can you give a concrete example from a project you worked on?",
  "media": "media/answers/a1b2c3_t11_9f8e7d6c5b4a3f2e.webm",
  "camera_covered": 0.0
}
```

- A follow-up answer is a separate entry with the same `question_id` and `follow_up: true`.
- Empty `text` means the question was not answered, for example when the candidate ended the interview early.
- `media` is the video of the answer. The app serves it at `/` + `media`. The file name has a random part, because anyone who knows an address under `/media` can open it.
- `camera_covered` goes from 0 (never covered) to 1 (covered for the whole answer). `media` and `camera_covered` are `null` when nothing was recorded.
- The full conversation (with "Anything to add?" and the help requests) and the interview's progress are kept in this stage's own table, `interview_sessions`, in the same SQLite file. The shared record only gets what the team needs.

## Run it

Without Docker:

```bash
uvicorn app.main:app --reload --env-file .env
```

Open `/setup`, create an interview, and open its link. `--env-file` is only needed for
LangSmith, which reads environment variables and not the `.env` file.

With Docker:

```bash
docker compose up -d --build
```

The Piper voices download once into the `app-data` volume, the first time each voice
is needed (about 60 MB and 45 s each), and they stay after `docker compose down`.
To download them before a demo, so the first candidate doesn't wait:

```bash
docker compose exec app python -c "
from app.interview.tts import load_voice
load_voice('female')
load_voice('male')
"
```

Settings in `.env`: `STT_PROVIDER` (`groq`, `local` or `fake`), `TTS_PROVIDER` (`piper`
or `fake`), and the LangSmith settings below.

## Measure it

```bash
python -m evals.interview.classifier_eval
```

`evals/interview/classifier_cases.json` has 40 sentences, 5 for each kind, written and
labelled by hand. Some are hard on purpose: an answer that starts with a question, a
request for help that contains a correct fact, and two attempts to give the interviewer
orders. The script prints the accuracy, the accuracy for each kind, the errors and the
time, and saves the result in `evals/results/`. An LLM failure counts as an error, never
as an answer. The fake LLM's result is not saved, because it always says `answer`.

> Result with Groq: coming when Groq is connected in `app/llm.py`.

## See inside it (LangSmith)

Set `LANGSMITH_TRACING=true`, `LANGSMITH_API_KEY` and `LANGSMITH_PROJECT` in `.env`.
Every answer becomes one trace, `interview_turn`, with `speech_to_text`, `classify`,
`write_follow_up` and `text_to_speech` inside it, each with its input, output and time.
The interview graph shows as its own trace. Tracing is off by default, so tests and
normal runs send nothing.

Traces hold the whole record: what the candidate said, the CV, the email and the link
token. So we turn tracing on only for test interviews. For real candidates, set
`LANGSMITH_HIDE_INPUTS=true` and `LANGSMITH_HIDE_OUTPUTS=true`.

## Tests

```bash
python -m pytest tests/interview -q
```

66 tests. They run with the fake LLM and fake speech, with no keys and no internet:
the decisions, both tables, the routes (a full interview, a refresh, an answer sent
twice, ending early, an expired link), the graph nodes, the evaluation's counting,
and the shape of the LangSmith trace.

## Ideas we tried or decided against

- **Ending an answer by itself after a silence.** We built it (a visible countdown that
  any word cancels), tried it, and removed it. A countdown while the candidate is
  thinking can make her feel rushed, and a calm interview matters more than saving
  one click.
- **Harder or easier questions depending on the answers.** Every candidate would get a
  different interview, so comparing them would not be fair.
- **A retriever (RAG) inside the interview.** The job description, the CV and the key points
  are short enough to go whole into the prompt, so there is nothing to search. Searching
  across many interviews is different, because they don't fit in one prompt (see the ideas
  at the end).

---

## Notes for the team (temporary, I will remove this part later)

**What I changed outside my folder** (each one merged after all checks passed):

- `app/schemas.py`: two optional fields on `Answer`, `media` and `camera_covered`. They default to `None`, so existing code works as before. Without them, the store would silently drop these fields when it reads the record.
- `samples/record_after_interview.json` and `samples/record_after_review.json`: the same two fields, added to the answers only. Both files changed together, because a test checks that the Review stage doesn't change the answers. Question 3's answer has `camera_covered: 0.35` as an example.
- `tests/conftest.py`: every test now also gets fake speech (speech-to-text and text-to-speech), next to the fake LLM. Without it, `test_graph.py` would download a Piper voice in CI, because the interview nodes are real now.
- `requirements.txt`: `langsmith==0.16.12`. It was already installed with `langgraph`. It is written now because my code imports it.
- `.env.example`: the LangSmith settings, off by default, with a privacy note.
- I didn't touch `graph.py` or `OWNED_FIELDS`. All 134 tests pass.

**For everyone:** when `LANGSMITH_TRACING=true`, LangGraph also sends the whole record of the setup and review graphs to LangSmith (the CV, the email and the link token). Keep it off for real candidates, or hide the inputs and outputs.

**Review stage (Person 3):** each answer's video can be shown on the review page, and the camera measure can go in the report. The samples already have the final shape, so they are safe to build on. For scoring: one question can have two entries (the main answer and the follow-up), and empty `text` means not answered.

**Setup stage (Person 1):** the setup page's link now opens the interview at `/interview/{token}`. The interview follows your link rules: `done` and `sent` refuse the link, `in_progress` continues after a refresh, and a link past its deadline can't start a new interview. Groq has shut down `llama-3.3-70b-versatile`, and `openai/gpt-oss-20b` works well for me.

### Ideas (only if you like them)

- **Search across interviews** *(the recruiter pages, Person 1 and Person 3)*: the recruiter types something like "Who explained Docker well?" or a word like "Kubernetes", and sees the answers that match, from all candidates, each with a link to its text and its video.
- **A list of candidates with their status** *(Person 1)*: invited, in progress, done or sent, so the recruiter sees everything in one place.
- **Close an interview that was left open** *(Person 1)*: when the deadline passes and the candidate never pressed End interview, one button runs `graph.run_stage("interview", interview_id)`, which saves empty answers and sets the status to `done`, so the interview can be reviewed.
- **Groq in `app/llm.py`** *(Person 1)*: the interview stage already calls `ask_llm_json`, so it uses Groq as soon as it is connected, with no change.
- **Check every score has evidence** *(Person 3)*: after the Evaluator scores an answer, a second check makes sure each score quotes the candidate's own words, and that those words really are in the answer. If not, the Evaluator scores it again.
- **A fairness test for the Evaluator** *(Person 3)*: the same answer in clean English and with grammar mistakes should get the same score.
- **Measure the Evaluator against people** *(Person 3)*: a few answers scored by hand, compared with the Evaluator's scores.