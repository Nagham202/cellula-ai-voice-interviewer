# Interview stage (Person 2)

This stage runs the live interview. The candidate opens the one-time link, checks
the camera and microphone, and then talks with an AI interviewer by voice. Every
answer is turned into text and saved in the shared record, so the Review stage can
score it.

> **Status:** the interview works from start to end on my machine (page, server,
> speech and LLM). I am moving it into this folder now. Until then, `nodes.py` here
> still has the fake nodes from the skeleton.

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

![Lobby](screenshots/1-lobby.png)

**2. Covered camera warning:** shown when the camera picture is very dark or has no details. The candidate can still start.

![Covered camera warning](screenshots/2-lobby-camera-covered.png)

**3. The interviewer speaks:** the question is spoken only, never shown on screen.

![The interviewer speaks](screenshots/3-room-speaking.png)

**4. Recording:** the candidate answers and presses Done answering, for up to 2 minutes.

![Recording](screenshots/4-room-recording.png)

**5. Help:** the rules again, at any time.

![Help](screenshots/5-help.png)

**6. End interview:** the page asks before ending the interview early.

![End interview](screenshots/6-end-dialog.png)

**7. The end:** the candidate sees a thank-you page, never the results.

![The end](screenshots/7-finished.png)

## What is different from the work split, and why

| What | Why |
|---|---|
| **A real conversation:** welcome, question, 5-second countdown, recording, a short "Okay" while the server works, then the reply. "Anything to add?" comes before the closing words. | So it feels like a real interview, not a form. |
| **Questions are spoken only**, never shown on screen. | Like a real interview: the candidate can't read the question and answer from the text. |
| **A classifier** sorts what the candidate said into `answer`, `dont_know`, `repeat`, `clarify`, `hint`, `score`, `go_back`, `off_topic` or `silence`. Plain Python decides what happens next, not the LLM. Requests never count as answers. | The candidate can't talk the interviewer into skipping a question or giving a score, and "Can you repeat that?" is never saved as an answer. It got 15 of 15 right on Groq, in about 0.7 s. |
| **Clarify** explains the question, or a word in it, in different words each time, without giving the answer. | A candidate who doesn't know one word still gets a fair chance. |
| **Follow-up:** at most one per question, after a short answer or when a detail is worth asking about. | One follow-up keeps the interview short, and asking about details makes it feel real. |
| **Video** with the voice for every answer, at low quality (250 kbps). The work split said microphone only, with video later. | The recruiter can see the candidate while they answer. |
| **Speech-to-text on Groq** (`whisper-large-v3-turbo`). Local `faster-whisper` stays as a private mode (`STT_PROVIDER=local`). A voice check (VAD) runs first. | `faster-whisper` on a laptop CPU took 13 to 65 s per answer. With Groq, a whole turn takes about 4 s on average. The VAD check stops Whisper from writing "Thank you." when there is only silence. |
| **Lobby:** camera and microphone check, instructions, and a consent checkbox. | We start only when the devices work, and we never record anyone without their consent. |
| **End interview** button with a confirmation, and a **Help** button. | The candidate can leave at any time. Questions that were not answered are saved with empty text. |
| **Error handling:** a Try again button when the internet cuts or the voice doesn't play. The server never takes the same answer twice, and a refreshed page continues where it stopped. | A short network problem shouldn't ruin an interview. |
| **Covered camera check:** a warning in the lobby, and a measure during every answer. | We warn instead of blocking, because a dark room can look like a covered camera. The recruiter sees the measure in the record. |
| **The LLM was chosen by measuring:** Groq `openai/gpt-oss-20b` by default, and Ollama `qwen2.5:3b` as a private mode (11 of 13 right, about 3.2 s). `qwen2.5:1.5b` got 7 of 13, and 8B models don't fit in my laptop's memory. | The numbers decided, as the work split asks. |

## What this stage writes to the record

Only its own fields: `questions[].audio`, `answers` and `status`. One answer looks like this:

```json
{
  "question_id": 5,
  "text": "In my internship we had a Dockerfile that started from a Python image ...",
  "follow_up": true,
  "follow_up_question": "Can you give a concrete example from a project you worked on?",
  "media": "media/answers/a1b2c3_t11.webm",
  "camera_covered": 0.0
}
```

- A follow-up answer is a separate entry with the same `question_id` and `follow_up: true`.
- Empty `text` means the question was not answered, for example when the candidate ended the interview early.
- `media` is the video of the answer. The app serves it at `/` + `media`, for example `/media/answers/a1b2c3_t11.webm`.
- `camera_covered` goes from 0 (never covered) to 1 (covered for the whole answer). `media` and `camera_covered` are `null` when nothing was recorded.
- The full conversation (with "Anything to add?" and the help requests) and the interview's progress are kept in this stage's own table, not in the shared record.

---

## Notes for the team (temporary, I will remove this part later)

**What I changed outside my folder** (merged after all checks passed):

- `app/schemas.py`: two optional fields on `Answer`, `media` and `camera_covered`. They default to `None`, so existing code works as before. Without them, the store would silently drop these fields when it reads the record.
- `samples/record_after_interview.json` and `samples/record_after_review.json`: the same two fields, added to the answers only. Both files changed together, because a test checks that the Review stage doesn't change the answers. Question 3's answer has `camera_covered: 0.35` as an example.
- `tests/interview/test_answer_fields.py`: 4 new tests. All 46 tests pass.
- I didn't touch `graph.py` or `OWNED_FIELDS`.

**Sara:** each answer's video can be shown on the review page, and the camera measure can go in the report. The samples already have the final shape, so they are safe to build on. For scoring: one question can have two entries (the main answer and the follow-up), and empty `text` means not answered.

**Nagham:** nothing to change on your side. Two things that may help: Groq has shut down `llama-3.3-70b-versatile`, and `openai/gpt-oss-20b` works well for me. The interview link will be `PUBLIC_BASE_URL` + `/interview/` + token.
