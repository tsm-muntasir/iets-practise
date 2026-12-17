# Development Progress

Last updated: 2026-12-17

## Status

| Phase | Status |
|---|---|
| 1 Foundation | Done and merged |
| 2 Public site, onboarding, dashboard, Settings, legal drafts | Done and merged |
| 3 AI foundation | Done and merged |
| 4 IELTS examination | Done and merged. Never run against a real provider, browser microphone or examiner |
| 5 AI speaking tutor | Done and merged. Never run against a real provider |
| 6 Learning modules | **Partly built, CI green, awaiting your review** (PR #7). **The pronunciation lab and the study plan are not built** |

## Phase 6: what was built

**Three learning tools that sit on top of the tutor and the mock test.** None of them needs a new provider.

- **Vocabulary Builder.** Save a word with a meaning and an example. A meaning can be typed or suggested by the AI (labelled "written by the AI", and editable). Words are scheduled with **SM-2**, the classic spaced-repetition algorithm, in a pure function with its own unit tests. After a flashcard the learner presses Again, Hard, Good or Easy. A word becomes "learned" once its interval reaches 21 days (my convention). Every review is recorded. There is a four-option quiz made from the learner's own words. The notebook has a size limit from the plan (100 on Free).
- **Grammar Coach.** Mistakes are collected from what the learner actually said: instant corrections in tutor conversations, the end-of-session feedback of natural conversations, and the grammar issues in mock-test reports. Each is filed under one of nine kinds (tenses, articles, prepositions and so on). The coach shows them grouped, flags a kind that keeps coming back, and builds a five-question multiple-choice exercise from the learner's own mistakes of one kind. **The right answers stay on the server until the exercise is handed in.** The exercise is checked in code (one blank, three different options, one right answer) and rejected, with the request given back, if the AI gets it wrong.
- **Daily Practice.** Every tutor turn, mock test, word review and exercise counts as practice on the learner's own calendar day, using their time zone setting (so 23:30 in Dhaka counts for that evening). The streak is not broken until a whole day passes with nothing. Today's plan is built from facts: words due, a repeated grammar mistake, how long since a mock test, and the minutes the learner chose. Each task says why it is there. The minutes are estimates, and are labelled as such.
- **Changed along the way.** The tutor and the mock-test evaluation now ask the model to name the kind of each grammar mistake (prompts `tutor.turn` and `tutor.session_report` are now v2 and `ielts.speaking_evaluation` is v2). Reports made by an earlier version simply have no kind and are filed under "other". Data export now includes vocabulary, grammar mistakes and practice days.

## Test results

| Suite | Result |
|---|---|
| Backend (unit, contract and integration, real PostgreSQL 16) | 571 passed, 1 skipped, 91 percent line coverage |
| Migrations `0001` to `0008` | Upgrade, downgrade to base, upgrade again, `alembic check`: clean |
| Frontend (Vitest, 36 files) | 307 passed |
| Frontend `tsc` strict, ESLint, production build, axe-core on every new screen | Clean |
| Containers, Nginx, secret scan, dependency audit | Clean |

mypy found two typing mistakes in the first push, which are fixed. Details and the defects CI found: [TESTING.md](TESTING.md).

## What is not verified

- **The AI-written parts.** Suggested meanings and the grammar exercises have never reached a real model. Quality (are the meanings right, are the wrong options plausible, is exactly one answer right) is unknown. The code checks the shape of an exercise and cannot check that its answer is correct English.
- **The category the model gives each mistake.** It is the model's judgement, and nobody has compared it with a teacher's. A wrong category sends the learner to the wrong exercises.
- **SM-2 on real learners.** The arithmetic is tested. Whether its intervals suit your learners is not. The "learned after 21 days" line and the grade labels are my choices.
- **Browsers.** Nobody has used these pages with a keyboard or a screen reader beyond the automated checks.
- Everything still unverified from Phases 3 to 5 (no real call to OpenAI or Deepgram, the Celery side, real browser recordings, the examiner review of the question bank and the bands).

## Not built

- **Pronunciation Lab.** It needs the Azure pronunciation provider, reference audio with a verified accent, and your decision on accent labelling and on Azure voices (PROVIDERS.md section 6). Until then reports and the tutor say pronunciation is "not assessed".
- **Personalised study plan**, listening and sentence-construction tasks, points and achievements, weekly targets, and saving a word straight from a tutor reply or report.
- Deleting a single grammar mistake or practice day.
- The public site still lists these features as "coming".

## Decisions for you

| Decision | Why it matters |
|---|---|
| Approve building the pronunciation lab, which means: Azure Speech key and region, a decision on whether en-GB learners get phoneme feedback from the en-US model (clearly labelled) or word-level only, and whether to use Azure voices for reference audio | It is the biggest missing piece, and the product's "pronunciation not assessed" label depends on it |
| Groq: you sent a key earlier. Do you want Groq as a language model or for speech recognition? | It is not an approved provider, so nothing uses it. I need a yes or no. Revoke the key you pasted in chat either way |
| Whether to keep the 21-day "learned" threshold and the 100-word Free notebook | Both are my choices |
| Whether the daily plan should ever suggest a mock test on the Free plan (1 a month) | It currently does when the allowance is left and a week has passed |

## Open decisions carried over

Where recordings live (disk or S3), an IELTS instructor for the question bank and calibration, whether the Free plan includes the tutor, tutor voice and accent, yearly and BDT prices, Bangladesh gateway, email provider and sender, support inbox, company legal details and legal review, VM provider and domain, refund and tax policy.

## Risks

1. A wrong exercise teaches wrong English. The code checks shape, and no one has read a generated exercise yet.
2. Mistake categories come from the model, and the coach's whole plan rests on them.
3. A learner who changes their time zone setting changes which day their past practice falls on only from then on. Old days keep the zone they were recorded in.
4. Several features depend on providers nobody has called: speech recognition, the AI model, speech output.
5. GitHub Actions are pinned by major version, not commit hash.
6. A commit pushed by the lock-file workflow does not trigger CI by itself.
