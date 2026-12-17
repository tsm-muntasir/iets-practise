# Development Progress

Last updated: 2026-12-17

## Status

| Phase | Status |
|---|---|
| 1 Foundation | Done and merged |
| 2 Public site, onboarding, dashboard, Settings, legal drafts | Done and merged |
| 3 AI foundation | Done and merged |
| 4 IELTS examination | Done and merged. **Never run against a real provider, browser microphone or examiner.** Calibration tooling not built |
| 5 AI speaking tutor | **Built, CI green, awaiting your review** (PR #6). Not run against any real provider |

## Phase 5: what was built

**A turn-based speaking tutor.** The learner picks one of nine conversation types, optionally a topic, and how corrections should work. The tutor opens the conversation, and the learner answers by typing or by speaking. It has only ever run against scripted providers in tests.

- **Nine modes:** casual, daily life, academic, business, job interview, IELTS-style, travel, debate, storytelling. The IELTS-style mode is told not to give a band score.
- **Level.** Taken from the learner's profile (B1 if none), or chosen when starting. The tutor is told the level in plain language (for example, no idioms at A2). **The level is fixed for a conversation. The tutor does not re-assess it as you talk.**
- **Two ways to be corrected.** *Instant:* after an answer, up to three important mistakes are shown under it. *Natural:* nothing interrupts, and written feedback comes at the end. Every correction must quote words the learner really said and must change something, or it is dropped.
- **Spoken answers** use the same audio checks as the mock test (type, real container, size, measured length, up to 120 seconds). The measured seconds come out of the daily speaking allowance first, and are given back if transcription, the model, or "nothing was heard" fails. **The audio is transcribed and discarded.** Only the text is kept.
- **Typed answers** take one AI text request each, up to 1000 characters.
- **The tutor's replies can be read aloud** (OpenAI text to speech), automatically or on request. The voice is never called British or American, because I could not verify its accent. If no voice is set up, replies stay as text and the page says so.
- **Memory.** The tutor sees the last 12 messages and a short summary of everything older. When more than 16 messages are unsummarised, the oldest are folded into the summary. If summarising fails, the conversation carries on.
- **Limits** (all my provisional choices): 40 turns a conversation, one open conversation on Free and Pro (two on Premium, from the plan setting), a conversation idle for 30 minutes is ended, 120 replies read aloud an hour.
- **End-of-session feedback** (3 or more turns): a summary, strengths, recurring mistakes with corrections, better words, phrases to try, and exactly three next steps. It has no score. Examples that the learner did not say are dropped.
- **Your data:** conversations are listed, can be deleted whole, are in the data export, and go when the account goes.
- **Also changed:** speech recognition and voice calls made by the tutor are now logged next to model calls (audio seconds, characters). Cost stays unknown, because no speech prices exist.

## Test results

| Suite | Result |
|---|---|
| Backend (unit, contract and integration, real PostgreSQL 16) | 516 passed, 1 skipped, 90 percent line coverage |
| Migrations `0001` to `0007` | Upgrade, downgrade to base, upgrade again, `alembic check`: clean |
| Backend lint, format and `mypy app` (111 files) | Clean |
| Frontend (Vitest, 34 files) | 281 passed |
| Frontend `tsc` strict, ESLint, production build, axe-core on the three new screens | Clean |
| Containers, Nginx, secret scan, dependency audit | Clean |

Details and the defects CI found: [TESTING.md](TESTING.md).

## What is not verified

- **OpenAI text to speech** was written from my knowledge of the API and has never been run. The request shape, the voice names and the error codes are unconfirmed.
- **The tutor's quality.** The four prompts have never reached a real model. Whether replies are short, at the right level, and correct, whether the model returns usable corrections, and whether it follows the "do not give a band score" rule are all unknown. Quote checking stops invented examples, and does nothing about a weak reply.
- **Cost per conversation.** Unknown. Conversation turns use the `fast` model and the feedback uses the `quality` one, which is my guess at a sensible split.
- **Browser behaviour.** Nobody has used the conversation page with a microphone. Automatic playback of replies can be blocked by a browser, and the page then shows the Listen button and a message. This is tested with mocks only.
- **The Celery side** (the feedback job, its retries, the five-minute sweep) never runs in tests, which do the work in the same process. The first real conversation will be its first real run.
- Still outstanding from earlier phases: Deepgram and OpenAI never called, real browser recordings, colour contrast, screen-reader testing, a manual walk-through, and the question bank and bands never reviewed by an examiner.

## Not built

- Streaming voice (Phase 5b), changing level mid-conversation, a way to correct what speech recognition heard, accent-labelled voices, keeping tutor audio for replay or pronunciation scoring, and logging of the mock test's transcription usage.
- The public site still lists the tutor as "coming", on purpose.

## Decisions for you

| Decision | Why it matters |
|---|---|
| Supply `TTS_PROVIDER=openai`, `OPENAI_TTS_MODEL` and `OPENAI_TTS_VOICE` as well as the other provider settings, then hold one conversation yourself | First real run of the tutor and its voice |
| Which tutor voice, and whether it needs to be British or American | I cannot verify an accent. Azure voices are labelled by locale (PROVIDERS.md section 6), but that is a decision I have not been given |
| Are 40 turns, 30 idle minutes, 120 seconds an answer and one open conversation right | They are my choices |
| Whether the tutor should be allowed on the Free plan at all | It spends model and speech money. Today the Free plan has 10 speaking minutes and 30 text requests a day |
| When to switch the public site's tutor from "coming" to "available" | I would wait until after your first real run |

## Open decisions carried over

Where recordings live (disk or S3), an IELTS instructor for the question bank and calibration, yearly and BDT prices, Bangladesh gateway, Azure TTS for reference audio, email provider and sender, support inbox, company legal details and legal review, VM provider and domain, refund and tax policy.

## Risks

1. Two features now depend on providers nobody has called: speech recognition and the AI model. Expect to fix something on the first real run.
2. A tutor that talks too much, or corrects wrongly, will teach wrong English. The quote check protects against inventing what the learner said and nothing else.
3. A learner can leave a conversation open on a free plan and block themselves for 30 minutes. They can end it from the conversation page.
4. GitHub Actions are pinned by major version, not commit hash.
5. A commit pushed by the lock-file workflow does not trigger CI by itself.
6. Prompt-injection defences reduce risk and do not remove it. Output is validated and never executed or rendered as HTML.
