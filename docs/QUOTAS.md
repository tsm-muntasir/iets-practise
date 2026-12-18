# Subscription Plans and Usage Quotas

Status: v0.3. The enforcement described here is implemented (Phase 3) and tested against PostgreSQL, including simultaneous requests. All limits are **provisional launch experiments**. They live in the database and are editable by administrators without code changes. Review real usage and cost data before finalising commercial pricing.

## 1. Initial limits

| Entitlement key | Free | Pro | Premium |
|---|---|---|---|
| `speaking_minutes_per_day` | 10 | 45 | 120 |
| `mock_tests_per_month` | 1 | 8 | 20 |
| `report_detail` | `basic` | `detailed` | `detailed` |
| `grammar_vocab_analysis` | `basic` | `full` | `full` |
| `pronunciation_lab` | false | true | true |
| `analytics_level` | `basic` | `standard` | `advanced` |
| `study_plan` | false | false | true |
| `priority_processing` | false | false | true |
| `history_days` | 7 | unlimited | unlimited |
| `vocabulary_notebook_limit` | 100 | 5000 | 5000 |
| `ai_text_requests_per_day` | 30 | 200 | 600 |
| `max_concurrent_sessions` | 1 | 1 | 2 |
| `monthly_cost_ceiling_usd` | null | null | null |

Notes
- The first two rows come from the product owner's decision. The remaining rows are my proposals consistent with that decision.
- `ai_text_requests_per_day` caps typed-text AI calls (grammar checks, vocabulary lookups, daily-challenge generation). I added it because speaking minutes do not bound text-only usage, and the master prompt forbids unbounded AI usage. The numbers are guesses to be replaced by measured data.
- `history_days: unlimited` means "no time limit", subject to the user's own recording retention setting.
- `monthly_cost_ceiling_usd` is a per-user circuit breaker. It stays `null` (inactive) until provider prices are configured (PROVIDERS.md section 4).
- Free users get no standalone Pronunciation Lab (per the approved plan list). Pronunciation is still assessed inside mock tests, so every report has all four criteria when the provider is configured.

## 2. What counts as a metered minute

- **Unit:** seconds of learner audio accepted by the server for AI processing, measured by the server from the stored audio (never from client-reported duration).
- **Counts toward `speaking_minutes_per_day`:** tutor sessions, pronunciation drills, single-response speaking practice, speaking daily challenges.
- **Does not count toward it:** IELTS mock test audio. A mock test is charged to `mock_tests_per_month` instead, so a learner on a 10-minute daily allowance can still take a full test they have quota for.
- Output audio (TTS) is not counted against the learner's minutes. Its cost is tracked in `ai_usage_logs`.
- Submissions are rounded up to whole seconds. The server rejects a single upload longer than the maximum for its context (for example 125 seconds for a Part 2 answer, plus a grace window).

## 3. Periods and resets

| Quota | Period | Key stored in `usage_counters.period_key` |
|---|---|---|
| Daily | UTC calendar day | `d:2026-12-15` |
| Monthly, Free plan | UTC calendar month | `m:2026-12` |
| Monthly, paid plans | Subscription billing period | `p:<subscription_id>:<period_start_date>` |

UTC day boundaries are used (not the learner's timezone) so that changing a timezone setting cannot reset the allowance. The UI shows the reset time in the learner's local time.

## 4. Enforcement design (backend only)

1. **Resolve entitlements** with one function: plan limits (`subscription_plans.entitlements`), overlaid by any active `user_entitlement_overrides` row, overlaid by global caps from `system_settings`. The most restrictive value wins when a global cap exists.
2. **Reserve atomically in PostgreSQL** with a conditional update:
   `UPDATE usage_counters SET used = used + :n WHERE user_id = :u AND feature_key = :k AND period_key = :p AND used + :n <= :limit RETURNING used` (after an `INSERT ... ON CONFLICT DO NOTHING` of the row). Zero rows returned means the quota is exhausted. One statement means two concurrent requests cannot both pass the check.
3. **Count per user, not per session.** Counters are keyed by `user_id`, so opening many sessions, tabs or devices cannot multiply the allowance. `max_concurrent_sessions` additionally limits simultaneous active sessions.
4. **Charge on acceptance, refund on provider failure.** Audio seconds are charged when the server accepts and measures the upload. If processing fails because of a provider error (not a user error), the charge is reversed and a `usage_adjustments` entry (type `refund`) is recorded in the `ai_usage_logs` row's metadata. Mock-test quota is charged at start and refunded automatically if the test fails for provider reasons.
5. **Idempotency:** the charge for a given upload is keyed by the recording ID, so retries and duplicate requests are not double-charged.
6. **Redis is not used for quota truth.** It may cache entitlement lookups for a short time. Quota decisions always read PostgreSQL.
7. **Streaming sessions (real-time module)** charge in short intervals while audio streams in and stop the stream when the allowance reaches zero.
8. Errors use HTTP `402` with code `quota_exceeded` or `plan_required` and a body that includes the entitlement key, the limit, the amount used, and the reset time.

## 5. Showing allowances to users

`GET /api/v1/usage/allowances` returns, per metered feature: limit, used, remaining, period, and `resets_at`. The dashboard, the tutor, and the exam start screen show the remaining amount before the user starts, and warn at 80 percent and 100 percent. The values come from the same function used for enforcement.

## 6. Administration without code changes

- Admins edit plan entitlements (`subscription_plans.entitlements`) and global caps (`system_settings`) in the admin panel. Every change is written to `audit_logs` with before and after values.
- Per-user overrides (support goodwill, institutional arrangements) use `user_entitlement_overrides` with a reason and an expiry.
- Changes apply to new reservations immediately. Used amounts are not rewritten.
- Entitlement values are validated against a schema (known keys, types, non-negative) before saving.

## 7. Cost review process

1. After each launch phase, export per-feature average cost from `ai_usage_logs` (requires prices configured).
2. Compute cost per speaking minute, per mock test, and per active user per month for each plan.
3. Compare against plan price and expected payment fees. Adjust limits, models, or prices.
4. Record each change and the data behind it in `docs/DEVELOPMENT_PROGRESS.md`.


## 8e. Billing (Phase 8)

A plan's limits apply while a subscription grants the plan, and stop when it does not: a card subscription at the end of the paid period (or after the grace period of a failed payment), and a prepaid pass at its end date. Monthly allowances of a paid plan follow the subscription's own billing period. A learner who is not entitled falls back to Free, and nothing they made is deleted. The cost report (`GET /admin/costs`) is the input for section 7. It cannot suggest prices or limits until prices for language-model and speech calls are entered. See [PAYMENTS.md](PAYMENTS.md).

## 8d. Analytics (Phase 7)

`history_days` is enforced: it limits every analytics answer and the history list to that many recent days, counted in the learner's own calendar. Older data is **kept, not deleted**, and appears again if the limit is raised. **`analytics_level` (basic, standard, advanced) is not enforced**, because nothing defines what each level should include. Analytics call no model and cost the learner nothing.

## 8c. Learning modules (Phase 6)

A suggested meaning for a word, and a set of grammar exercises, each take one `ai_text_requests` and give it back if the model fails or returns something unusable. Reviewing, quizzes, patterns and the daily plan call no model and cost the learner nothing. The notebook size follows the plan's `vocabulary_notebook_limit` (100 on Free).

## 8b. Tutor (Phase 5)

A **spoken** turn takes the measured length of the recording (whole seconds, at least one) from the daily `speaking_seconds` allowance before anything is transcribed. It is given back if transcription fails, if nothing was heard, or if the model fails. A **typed** turn takes one `ai_text_requests`. The tutor's opening message takes one `ai_text_requests` too. Summaries of older turns and the end-of-session feedback are not charged to the learner, but they are logged and count towards the monthly cost ceiling. Replies read aloud are not charged. They are rate limited (120 an hour per learner, provisional).

`max_concurrent_sessions` is now enforced for tutor conversations. On the Free and Pro plans a learner can have one open at a time. A conversation nobody touches for 30 minutes is ended. These limits (40 turns a conversation, 120 seconds a spoken answer, 30 minutes idle) are my provisional choices.

## 8a. Mock tests (Phase 4)

A mock test is charged when it starts (`source_type=mock_test`, `source_id=<test id>`), using the same atomic reserve as every other allowance. Starting is refused with nothing charged when speech recognition, the AI model or storage is not set up, when the learner already has a test running, or when the allowance is used up.

Given back automatically: a provider failure while making the report (speech recognition, the model, or storage), an evaluation whose evidence could not be verified after one retry, and the monthly cost ceiling being reached. **Not** given back: leaving the test, being idle for 10 minutes, or giving too little speech to score (fewer than 3 answers or 100 words). These two thresholds and the 10 minutes are my provisional choices, not tested against real learners.

Audio recorded in a mock test is **not** counted against the daily speaking minutes. The mock test has its own monthly allowance.

## 8. Implementation status (Phase 3)

Built: atomic reserve and idempotent refund (`app/repositories/quota.py`), resolution of plan, then override, then global cap (`app/services/plan_service.py`, cap key `entitlement_caps` in `system_settings`), UTC period keys, `GET /usage/allowances`, the Subscription page card, and the per-user monthly cost ceiling.

Enforced today: `ai_text_requests` (every gateway call that passes a user and a charge). Enforced from Phase 4: `mock_tests`. Defined and ready but not yet consumed by a feature: `speaking_seconds` (Phase 5 will charge server-measured audio seconds). `max_concurrent_sessions` is stored but not enforced until sessions exist.

The cost ceiling only has an effect once prices are configured, because calls without a known price count as unknown, not zero. The admin pricing endpoint warns while the table is empty.

Tested guarantees: 20 parallel requests against a limit of 5 let exactly 5 through and call the provider exactly 5 times. Charging the same source twice charges once. A refund happens once and never takes a counter below zero. Counters are per user. A plan change by an admin applies on the next request.
