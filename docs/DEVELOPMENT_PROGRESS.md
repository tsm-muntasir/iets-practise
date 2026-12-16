# Development Progress

Last updated: 2026-12-16

## Status

| Phase | Status |
|---|---|
| 1 Foundation | Done and merged |
| 2 Public site, onboarding, dashboard, Settings, legal drafts | Done and merged |
| 3 AI foundation | Done and merged |
| 4 IELTS examination | **Built, CI green, awaiting your review** (PR #5). Not yet run against any real provider, browser microphone or examiner. Calibration tooling is not built |

## Phase 4: what was built

**A complete three-part IELTS Speaking mock test, from the first question to a written report.** It has only ever run against scripted providers in tests. Nobody has taken it in a real browser with a real microphone, and no call has been made to Deepgram or OpenAI.

- **The clock belongs to the server.** A test has a phase and a deadline in the database. Every read and every write first applies the deadlines that have passed, and a sweep every two minutes does the same for tests nobody is looking at. A learner who closes the tab, loses the connection or changes their device clock still gets a test that moves on. The browser only draws a countdown against the server's time.
- **Exam rules** (all in `app/core/exam.py`, with 32 unit tests): Part 1 is 8 questions of up to 60 seconds, Part 2 gives 60 seconds of preparation (which can be ended early) and up to 120 seconds of speaking, Part 3 is 5 questions of up to 90 seconds. A 15 second grace period covers upload time. A question not answered in time is skipped. Ten minutes without an answer ends the test, with no report. These numbers are my reading of the IELTS format and your master prompt. You should check them.
- **Questions** are chosen on the server from a bank of 50 Part 1 questions (10 topics), 10 cue cards and 50 Part 3 questions, preferring ones the learner has not met. **Later questions are never sent to the browser.** The bank is original wording and **needs review by a qualified IELTS instructor.**
- **Answers** are checked before they are kept: allowed audio type, the first bytes really are that container, size limit, and a duration the server measures itself. A recording can be sent again if the upload fails, until the time for that question plus the grace period has passed.
- **The report** is made by a background job: transcribe each answer, measure the transcript (speaking rate, pauses, fillers, word variety), ask the model for a band and evidence per criterion, and check that every quote was really said. Quotes that were not said are dropped. A criterion left without enough evidence causes one retry, then no score. The overall band is computed by code. **Pronunciation is reported as "not assessed"**, because no acoustic provider exists yet, and the overall estimate says it rests on 3 of 4 criteria.
- **Allowance:** one mock test is taken at the start. It is given back if we fail to make the report (provider failure, unverifiable evidence, cost ceiling). It is not given back if the learner leaves, goes idle, or says too little to score.
- **Privacy:** recordings are private, played only to their owner, deleted on request (transcript and report stay), deleted when the learner's retention setting says so, and deleted before an account is deleted. Transcripts and reports are in the data export.
- **Frontend:** mock test page with a microphone check and level meter, the exam room (countdown, record and send, cue card, notes pad, leave with confirmation, recovery when an upload fails, messages for a blocked, missing, busy or interrupted microphone and for unsupported or insecure browsers), and the report page with the score label next to every band, evidence quotes, three priorities, grammar and vocabulary fixes, the measured numbers, transcripts, and playback and deletion of each recording.

## Test results

| Suite | Result |
|---|---|
| Backend (unit, contract and integration, real PostgreSQL 16) | 449 passed, 1 skipped (a test that only applies when ffprobe is missing), 90 percent line coverage |
| Migrations `0001` to `0006` | Upgrade, downgrade to base, upgrade again, `alembic check`: clean |
| Backend lint, format and `mypy app` (102 files) | Clean |
| Frontend (Vitest, 32 files) | 249 passed |
| Frontend `tsc` strict, ESLint, production build, axe-core on the three new screens | Clean |
| Containers, Nginx, secret scan, dependency audit | Clean |

Details and the defects CI found: [TESTING.md](TESTING.md).

## What is not verified

- **Deepgram.** The provider was written from search summaries of its documentation and has never been run. The reply fields and the `en-GB` language parameter are the unverified part.
- **OpenAI evaluation.** The evaluation prompt has never been sent to a real model, so band quality, whether your chosen model accepts the schema (nested objects, 4000 output tokens), the cost per test and the latency are all unknown.
- **Real browser recordings.** The server's duration check runs `ffprobe` on a generated WebM in CI. It has not seen a MediaRecorder file from Chrome, Firefox or Safari, which often have no duration in the header. The fallback that decodes the file is written but only its text parser is tested.
- **A person taking the test.** Nobody has used the exam room with a microphone. Timing, the feel of the countdown, focus handling and the recovery paths are tested with mocks only.
- **S3 storage.** Tested against botocore's stubber, not a bucket.
- **Score quality.** The bands have not been compared with a qualified examiner's. The prompt's band descriptions are my own paraphrase. Every report says the bands are unchecked.
- Still outstanding from earlier phases: colour contrast, screen-reader testing, a manual walk-through of the site.
- **The Celery side has never run.** The task wrappers, the retry delays and the worker's own set-up of providers are not exercised by any test, because tests run the report in the same process. The first real test will be the first time a worker makes a report.
- **Backend coverage is now 90 percent, and earlier figures were too low.** SQLAlchemy's async layer was not traced before. This phase adds the setting that fixes it, so 90 percent is not comparable with the 81 percent reported earlier.

## Not built

- **Calibration tooling** (tables, import, blind rating data, metrics). It is useless without samples and a rater, and it was in the Phase 4 plan. I left it out and did not pretend otherwise. See [CALIBRATION.md](CALIBRATION.md).
- Pronunciation scoring, follow-up questions generated by the model, spoken questions (text to speech), learner correction of a transcript, audio files in the data export, and the mock test on the public site's feature list. The public site still lists it as "coming", on purpose, until it has run for real.

## Decisions for you

| Decision | Why it matters |
|---|---|
| Supply `STT_PROVIDER=deepgram`, `DEEPGRAM_API_KEY`, `DEEPGRAM_MODEL`, and the OpenAI settings, then take one test yourself | This is the first real run of everything above. Expect to fix something |
| Where recordings live: the server's disk (default, needs backups) or S3-compatible storage | Changes backups, cost and what you tell learners. Not decided |
| A qualified IELTS instructor to review the question bank and the rubric wording, and later to rate calibration samples | Without one, the report cannot claim to follow examiner standards |
| Whether the thresholds are right: 10 minutes idle, 3 answers and 100 words minimum, no refund for those cases | They are my choices |
| When to switch the public site's mock test from "coming" to "available" | I would wait until after your first real run |

## Open decisions carried over

Yearly and BDT prices, Bangladesh gateway, Azure TTS for reference audio, email provider and sender, support inbox, company legal details and legal review, VM provider and domain, refund and tax policy.

## Risks

1. The evaluation is the least verified component in the product, and it is the one learners will judge the product by.
2. Browser recording differs between Chrome, Firefox and Safari. Safari in particular records MP4.
3. A learner who mutes their microphone loses a test (no refund) unless they notice the level meter. The microphone check mitigates this and cannot prevent it.
4. GitHub Actions are pinned by major version, not commit hash.
5. A commit pushed by the lock-file workflow does not trigger CI by itself.
6. Prompt-injection defences reduce risk and do not remove it. Output is validated and never executed or rendered as HTML.
