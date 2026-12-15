# Review stage final demonstration

## Before the presentation

1. Start Docker Desktop.
2. From the project folder, run:

   ```powershell
   Copy-Item .env.example .env
   docker compose up -d --build
   ```

3. Confirm the app:

   ```powershell
   Invoke-RestMethod http://localhost:8000/health
   ```

   The expected provider in a fresh `.env` is `fake`.

4. For invitations and feedback email in the browser, start Mailpit:

   ```powershell
   docker compose --profile mail up -d mailpit
   ```

   Open `http://localhost:8025`.

## Review demonstration flow

1. Open `http://localhost:8000/setup`.
2. Create an interview using the made-up sample job and CV.
3. Generate and edit the questions.
4. Send an invitation or use the direct candidate link.
5. Complete or close the interview until status is `done`.
6. Open the interview from the recruiter list.
7. Click **Open review**.
8. Click **Generate review**.
9. Show:
   - one score per question;
   - candidate answers;
   - strengths;
   - weak points;
   - recommendation.
10. Edit the report if needed and save it.
11. Edit the email subject and body.
12. Click **Approve email**.
13. With Mailpit running, click **Send approved email**.
14. Open `http://localhost:8025` and show the delivered email.
15. Download the PDF and show candidate, scores, reasons, and report.

## Email state to explain

```text
draft -> approved -> sent
```

- A generated email starts in `draft`.
- Editing resets an unapproved email to `draft`.
- A recruiter must approve it before sending.
- SMTP failure leaves the interview and email in the approved state.
- A successful send changes both to `sent`.
- A sent email cannot be edited or approved again.

## Fake-mode explanation

The demonstration does not require Groq, Ollama, or real voice keys.

- `LLM_PROVIDER=fake` supplies deterministic review JSON.
- `STT_PROVIDER=fake` supplies a fixed candidate sentence.
- `TTS_PROVIDER=fake` creates silent audio for offline testing.

For a real evaluator demonstration, set a Groq key or start Ollama, but first run
the 30-answer evaluator and compare the real metrics.

## After the presentation

```powershell
docker compose stop tunnel
docker compose down
```

Use `docker compose down -v` only if all demonstration data and media should also
be deleted.
