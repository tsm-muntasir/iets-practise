# SpeakMaster AI: Product Requirements Document

Status: v0.2 (owner decisions incorporated). Date: 2026-12-15.
Source: Master Development Prompt (sections 1-17). This PRD restates those requirements, resolves ambiguities, and records the defaults chosen.

## 1. Product summary

SpeakMaster AI is a subscription SaaS that acts as an on-demand English speaking tutor and IELTS Speaking practice platform. Users speak into a microphone; the system transcribes, evaluates, corrects, and tracks progress over time.

Positioning rules that apply everywhere in the product:

- All AI band scores are **estimated practice scores**, never official IELTS results. The exact label shown with every score is: **"AI-generated practice estimate — not an official IELTS score."** It stays until the calibration acceptance criteria in CALIBRATION.md are met, and even afterwards the score is never described as official. The product is not affiliated with or endorsed by IELTS (IDP, British Council, Cambridge). The UI, reports, emails, and marketing copy must carry this label. Marketing must not say "official", "certified", or "guaranteed band".
- Scoring uses the publicly published IELTS Speaking band descriptors as a rubric reference. We do not claim to replicate examiner judgement.
- A score that could not be measured is shown as "Not assessed", never inferred or invented (see section 6, Pronunciation).

## 2. Target users

| Segment | Primary need |
|---|---|
| IELTS Academic / General Training candidates | Realistic mock tests, band estimates, weakness-targeted practice |
| University students, job seekers | Conversation fluency, interview practice |
| Working professionals | Business English, confidence |
| General learners (BD, IN, PK, NP, SEA, international) | Affordable daily practice, pronunciation |

Markets: Bangladesh first (local payment support), then South Asia and Southeast Asia. Pricing in USD at launch; local-currency display is a later option.

## 3. Goals and non-goals

Goals
1. A learner can complete a three-part IELTS Speaking mock test by voice and receive a structured, evidence-based estimated evaluation.
2. A learner can hold a voice conversation with an AI tutor with grammar, vocabulary and pronunciation feedback.
3. Progress is measured and shown honestly over time.
4. Costs are controlled: every AI/audio call is metered and gated by plan quota on the server.
5. The platform is operable: admin panel, audit logs, health checks, usage and cost visibility.

Non-goals (v1)
- Official IELTS scoring, certification, or score guarantees.
- Writing, Reading, Listening test modules (the daily "listening comprehension" exercise is a short practice item, not an IELTS Listening simulator).
- Native mobile apps (the web app is responsive; mobile is a later decision).
- Human-teacher marketplace or live classes.
- Using user recordings to train models (only with explicit opt-in consent; v1 ships with no training use at all).

## 4. Functional requirements by module

Priority: P0 = required for Definition of Done, P1 = required for production launch but may follow P0 in sequence, P2 = after launch.

### A. Authentication and onboarding (P0)
- Register, email/password login, Google OAuth, email verification, forgot/reset password, logout, session management (list and revoke sessions), profile edit.
- Onboarding captures: full name, email, native language, current level, IELTS status, target band, exam date, daily study time, goals (multi-select from: conversational English, IELTS Speaking, pronunciation, grammar, vocabulary, fluency, job interviews).
- Onboarding output drives dashboard personalisation (target band, goals, daily goal, recommended exercises).
- Acceptance: user can register, verify email, log in with either method, complete onboarding, and the dashboard reads the saved values from the database.

### B. IELTS Speaking exam simulator (P0)
- Part 1: one question at a time, topic-based, spoken answers, live transcript, LLM follow-ups, future questions never sent to the client.
- Part 2: cue card, 60 s preparation with notes, up to 120 s speaking, auto-finalise at expiry, recording and transcript stored. Cue cards come from an admin-managed bank and LLM generation, deduplicated against the user's history.
- Part 3: abstract questions linked to the Part 2 topic, increasing analytic depth, depth-aware follow-ups, no repeated questions.
- Timing is **server-authoritative**: the server records phase start times and deadlines. Client timers are display only. Uploads after deadline plus a small grace window are flagged.
- Completion generates a report: overall band, four criterion bands, strengths, weaknesses, grammar/vocabulary mistakes, unnatural expressions, recommendations, exercises, model answer, priority areas.
- Quota-gated by plan.

### C. Real-time AI conversation tutor (P0)
- Voice in, voice out, transcript shown, session memory, topic and mode selection (casual, daily, academic, business, job interview, IELTS-style, travel, debate, storytelling), difficulty adaptation to learner level.
- Two feedback modes: Instant Correction (after each turn) and Natural Conversation (report at end).
- Tutor behaviour: waits for the user to finish, encourages longer answers, avoids vocabulary above the learner's level, corrects only important errors in flow.
- Text input fallback when the microphone is unavailable.
- Delivery order (owner decision): the first tutor release uses standard turn-based recording (record, transcribe, reply, speak). Low-latency streaming voice is a **separate module** built after the IELTS speaking exam workflow is stable.

### D. Pronunciation lab (P0 core, P1 depth)
- Record words, sentences, paragraphs, longer responses. Show original text, recognised speech, reference audio, words to improve, phoneme feedback where supported, suggested exercises.
- Playback of the user's recording, reference pronunciation (TTS), and individual words.
- The learner selects a preferred learning accent, British (en-GB) or American (en-US). Reference audio is labelled with the accent actually used.
- Phoneme-level feedback is shown only where the provider returns it. If en-GB phoneme data is unavailable, en-GB users get en-GB word-level feedback, and any phoneme feedback comes from the en-US model and is labelled as such. It is never presented as British phoneme feedback.
- Valid British and American pronunciation variants are not penalised. Details in PROVIDERS.md section 7.
- Scoring must come from a pronunciation assessment provider (acoustic), not STT confidence. Capability is declared per locale; the UI shows whether feedback is "Phoneme-level assessed" or "Approximate (word-level)". See ARCHITECTURE.md section 7.
- Repeated difficulty tracking across sessions (P1).

### E. Grammar and vocabulary (P0)
- Grammar analysis with category, incorrect sentence, corrected sentence, explanation; repeated-pattern detection across sessions.
- Vocabulary analysis: range, repetition, collocations, appropriateness, alternatives with examples, difficulty level (CEFR-tagged).
- Personal vocabulary notebook: save, define, listen, examples, mark learned, flashcards, quizzes, spaced repetition (SM-2 style scheduler, deterministic and unit-tested).

### F. Daily practice (P0)
- Daily plan sized to the user's chosen duration (5, 10, 15, 30, 60 min), personalised from recorded weaknesses.
- Seven categories: speaking, vocabulary, grammar, pronunciation, listening comprehension, IELTS question, sentence construction.
- Streaks, points, achievements, weekly targets, difficulty progression.

### G. Speaking feedback engine (P0)
- Four criteria: Fluency and Coherence, Lexical Resource, Grammatical Range and Accuracy, Pronunciation.
- Output is structured JSON validated with Pydantic. Report contents are listed in the master prompt section 3.G (12 items) and are all required fields in the schema.
- Feedback must quote the learner's actual words. Generic advice is rejected by schema rules (minimum evidence items per criterion).
- Fluency evaluation uses measured signals (words per minute, pause counts and lengths from word timestamps, filler counts) in addition to transcript text.

### H. Progress and analytics (P0)
- Metrics, six charts, weekly and monthly reports, history, attempt comparison, recommendations.
- Comparison rule: only compare scores that share the same `rubric_version` and `scoring_method`. When the evaluator changes, show a break in the series and do not draw a trend across it.
- Every score is labelled "estimated". Measured values (speaking minutes, session count, streak, WPM) are labelled "measured".

### Dashboard (P0)
Sections: welcome, level, target band, progress to target, daily goal, continue practising, start mock test, recent reports, weakness analysis, recommended exercises, weekly activity chart. All data from the database.

### Administration (P1)
Separate admin layout with server-side RBAC: user management, content management (IELTS questions, cue cards, topics, vocabulary and grammar exercises, resources), subscriptions and promo codes, analytics (users, MRR, conversion, AI usage), system (provider config, failures, logs, limits, feature flags). Every admin action writes an audit log row.

### Subscriptions (P1)
Plans: Free, Pro ($7.99/mo suggested), Premium ($14.99/mo suggested), Institutional (custom). Server-side entitlement checks. Stripe first; a Bangladesh gateway behind the same `PaymentProvider` interface. Webhook-verified state only: the client redirect never grants access.

## 5. Plan entitlements

Full detail, enforcement design and administration are in [QUOTAS.md](QUOTAS.md). Limits are **provisional launch experiments** stored in the database and editable by admins without code changes. Commercial pricing is finalised only after real API cost data is reviewed.

| Entitlement | Free | Pro | Premium |
|---|---|---|---|
| AI speaking practice per day | 10 min | 45 min | 120 min |
| Full IELTS mock tests per month | 1 | 8 | 20 |
| Speaking feedback | Basic | Detailed | Detailed |
| Grammar and vocabulary analysis | Basic | Full | Full |
| Pronunciation Lab | No | Yes | Yes |
| Analytics | Basic | Standard | Advanced |
| Personalised study plan | No | No | Yes |
| Priority processing | No | No | Yes |
| Practice history | 7 days | Full | Full |

Backend requirements: server-side enforcement only; usage tracked per user across all sessions and devices; remaining daily and monthly allowance visible to the user; all provider usage recorded; limits editable by admins. No plan advertises "unlimited" AI usage.

Payments (see [PAYMENTS.md](PAYMENTS.md)): Stripe monthly and yearly subscriptions for international users. Bangladesh users start with prepaid 30-day and 90-day passes (manual verified payment first, then a local gateway once eligibility and its validation API are verified). Recurring billing is never assumed for local payments.

## 6. Key product decisions and defaults

| Topic | Decision | Reason |
|---|---|---|
| Score language | "Estimated practice band" everywhere | Legal and honesty requirement |
| Pronunciation without acoustic provider | Show "Not assessed", exclude from overall band, state the overall as "estimated from 3 of 4 criteria" | STT confidence and transcript quality are not pronunciation measures |
| Exam timing | Server-authoritative | Prevents cheating and client clock drift |
| Audio retention | Default 90 days, user-configurable 0-365, deletable any time | Privacy and storage cost |
| Training on user data | Off. No opt-in in v1 | Requirement: explicit consent only |
| Account deletion | Soft-delete with 14-day grace, then hard delete of data and storage objects | Recoverability against accidents, then compliance |
| Languages of UI | English only at launch | Scope. Native language is stored to tailor explanations later |
| Frontend language | TypeScript (strict), React, Vite, Bootstrap 5, separate CSS files, no Tailwind | Owner decision |
| Initial providers | OpenAI (LLM, TTS), Deepgram (STT), Azure AI Speech (pronunciation) behind interfaces | Owner decision. See PROVIDERS.md |
| Accent handling | User-selected en-GB or en-US learning accent. Phoneme feedback only where supported and always labelled | Owner decision. See PROVIDERS.md section 7 |
| Score calibration | Human calibration before presenting the AI as reliable. Scores labelled as practice estimates until then | Owner decision. See CALIBRATION.md |
| Minimum age | 16 and over at launch, confirmed at registration, with the confirmation timestamp stored | My default pending lawyer review. Children's accounts are out of scope |
| Hosting | Single Ubuntu VM, Docker Compose, Nginx, no Kubernetes at MVP. Staging and production configured separately | Owner decision |
| Real-time voice | Separate module after the IELTS exam is stable | Owner decision |
| Admin UI | Same React app, separate layout and lazy-loaded chunk, behind server RBAC. Can be fronted by a separate hostname in Nginx | One toolchain; security comes from the API, not from hiding the UI |

## 7. Non-functional requirements

- Security: Argon2id, short-lived access tokens, rotating refresh tokens, RBAC, rate limiting, upload validation, webhook signature verification, audit log. Details in ARCHITECTURE.md section 10.
- Privacy: per-user data isolation, user-controlled deletion and retention, no public profiles.
- Performance targets (initial, to be measured in Phase 10): API p95 under 300 ms for non-AI endpoints; tutor voice turn time-to-first-audio under 2.5 s p50; mock test report generated within 60 s of completion (asynchronous with progress indication).
- Reliability: provider failures degrade gracefully with visible status; no fabricated results.
- Accessibility: WCAG 2.1 AA target for forms and navigation; every voice feature has a text alternative.
- Browser support: current Chrome, Edge, Firefox, Safari (iOS 16+). Feature detection for `getUserMedia` and `MediaRecorder`, with clear messages when unsupported.
- Observability: structured JSON logs with request IDs, health endpoints, latency metrics, AI token and audio-second metering.

## 8. Success metrics

- Activation: percent of registrants completing onboarding and one practice session in 7 days.
- Engagement: weekly active learners, median practice minutes per week, 7-day streak rate.
- Learning outcome: change in estimated band between first and latest mock test, reported only on comparable rubric versions.
- Business: free-to-paid conversion, MRR, churn, AI cost per active user, gross margin.

## 9. Risks

| Risk | Mitigation |
|---|---|
| LLM band estimates drift or overstate | Versioned rubrics, deterministic fluency features, calibration set of reference transcripts scored by a qualified human, shown to the user as ranges and estimates |
| Pronunciation provider lacks en-GB phoneme support | Capability flags, UI labelling, fallback to word-level feedback, en-US phoneme mode available |
| AI cost overrun | Server quotas, per-user monthly cost ceiling, usage logging, admin dashboards, cheaper model tier for non-critical calls |
| Latency makes voice tutor feel slow | Streaming STT/LLM/TTS pipeline, sentence-level TTS chunking, measured budget per stage |
| Audio privacy incident | Private bucket, signed URLs under 10 minutes, ownership checks on every access, retention jobs |
| Bangladesh payment gateway integration unknown | Choose gateway and verify its API in Phase 8 before building; interface isolates the choice |
| Scope size | Phased delivery with tests after each phase; no phase starts before the previous exit criteria pass |

## 10. Legal and compliance

The owner approved drafting a Privacy Policy, Terms of Service, Cookie Policy and a data retention policy. These are templates written by me, **not legal advice**, marked "DRAFT, not legally reviewed" in the repository. A qualified lawyer must review them before public commercial launch, and the product makes no claim of legal compliance until then. Topics that need specific review:

- Learner audio recordings (voice data, retention, deletion).
- Personal data and international transfers (users in Bangladesh, India, Pakistan, Nepal, Southeast Asia and elsewhere, each with its own regime).
- AI provider data processing (OpenAI, Deepgram, Azure) and sub-processor disclosure.
- Deletion requests and the 14-day deletion grace period.
- Subscription cancellation, refunds, auto-renewal disclosures and payment disputes.
- Children: minimum age 16, how age is confirmed, what happens if a minor is found.
- Cookie use (the SPA uses only an essential refresh-token cookie in v1, with no analytics cookies).

Drafts are produced in Phase 2 with the public pages (`docs/legal/`).

## 11. Hosting and operations (initial)

Single cloud VM (Ubuntu) running Docker Compose: Nginx (HTTPS), React static build, FastAPI, PostgreSQL, Redis, Celery workers, S3-compatible object storage for recordings. Requirements: HTTPS, automated database backups, secrets in environment (never committed), health checks, structured logging, monitoring, persistent volumes, separate staging and production configuration. The architecture stays portable for a later move to managed containers and databases. See ARCHITECTURE.md section 15.
