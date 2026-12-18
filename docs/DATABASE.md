# SpeakMaster AI: Database Design

Status: v0.2 (owner decisions incorporated). PostgreSQL 16. Nothing is migrated yet. The migration plan in section 4 says which tables arrive in which phase.

## 1. Conventions

- Primary keys: `uuid` (`gen_random_uuid()`), except pure join tables with composite keys.
- Timestamps: `timestamptz`, UTC. Every table has `created_at`; mutable tables also have `updated_at`.
- Strings that are closed sets use `varchar` + `CHECK` constraint instead of native enums, so adding a value is a simple migration.
- Email is `citext` with a unique index (case-insensitive).
- Money: integer minor units plus ISO currency code. No floating point.
- Bands: `numeric(2,1)` with `CHECK (band BETWEEN 0 AND 9 AND (band*2) = floor(band*2))` (0.5 steps).
- Semi-structured payloads (AI report, word timings, exercise content) use `jsonb`. Anything we filter, join, sort, or aggregate on is a real column.
- Naming: plural snake_case tables, `<table_singular>_id` foreign keys, indexes `ix_<table>_<cols>`, unique `uq_<table>_<cols>`.
- Ownership: every user-owned table carries `user_id` directly (even when reachable through a parent), so ownership checks and bulk deletion are a single indexed predicate.

## 2. Delete and retention rules

| Data | Rule |
|---|---|
| User-owned learning data (sessions, recordings, transcripts, messages, evaluations, scores, errors, vocabulary, challenges, snapshots, notifications) | `ON DELETE CASCADE` from `users`. Account deletion also enqueues storage-object removal, because the DB cannot delete objects. |
| `speaking_recordings` | Row is kept as a tombstone (`deleted_at` set, `storage_key` nulled) when only the audio is deleted, so evaluations keep their history without audio. |
| `payments`, `subscriptions` | `ON DELETE SET NULL` on `user_id` after the personal fields are anonymized. Financial records are retained for the legally required period. |
| `audit_logs` | `actor_user_id` is `SET NULL`. Rows are never deleted by the app. The app DB role has `INSERT, SELECT` only on this table. |
| `ai_usage_logs` | `user_id` is `SET NULL` so cost reporting survives deletion. |
| Content tables (`ielts_questions`, `cue_cards`, ...) | `created_by` is `SET NULL`. |

Account deletion flow: `users.status = 'pending_deletion'`, `deletion_scheduled_at = now() + 14 days`, sessions revoked. After the grace period a job deletes the user row (cascade), removes objects, and anonymizes financial rows.

## 3. Schema

Legend: PK primary key, FK foreign key, UQ unique, IX index, `?` nullable.

### 3.1 Identity and access (Phase 1)

**users** : id PK, email citext UQ, email_verified_at?, password_hash? (null for OAuth-only), terms_accepted_at, terms_version, age_confirmed_at (minimum age 16, see PRD), status (`active|suspended|pending_deletion`), deletion_scheduled_at?, last_login_at?, created_at, updated_at.
IX: `(status)`.

**oauth_accounts** : id PK, user_id FK, provider (`google`), provider_user_id, email, created_at. UQ `(provider, provider_user_id)`. IX `(user_id)`.

**auth_sessions** (refresh tokens) : id PK, user_id FK, family_id uuid, token_hash UQ, user_agent?, ip?, created_at, last_used_at, expires_at, revoked_at?, revoked_reason?, replaced_by_id? FK self. IX `(user_id)`, `(family_id)`, `(expires_at)`.
Reuse of a revoked token revokes every row with the same `family_id`.

**auth_tokens** (email verification, password reset) : id PK, user_id FK, purpose (`verify_email|reset_password`), token_hash UQ, expires_at, used_at?, created_at. IX `(user_id, purpose)`.

**user_profiles** : user_id PK/FK (1:1), full_name, native_language, country?, timezone (default `UTC`), current_level (`A1|A2|B1|B2|C1|C2`), ielts_status (`not_planning|preparing|booked|taken`), ielts_module? (`academic|general`), target_band? numeric(2,1), exam_date?, daily_minutes (`CHECK IN (5,10,15,30,60)`), onboarding_completed_at?, created_at, updated_at.

**user_preferences** : user_id PK/FK (1:1), accent (`en-GB|en-US`, default `en-GB`, the preferred learning accent), tts_voice?, feedback_mode (`instant|natural`), recording_retention_days (`CHECK BETWEEN 0 AND 365`, default 90), email_reminders bool, reminder_time?, ai_training_consent bool default false (reserved, unused in v1), created_at, updated_at.

**roles** : id PK, name UQ (`learner|admin|content_manager|support|teacher`), description.
**permissions** : id PK, code UQ (for example `admin:users:read`, `admin:content:write`), description.
**role_permissions** : `(role_id, permission_id)` PK, both FK cascade.
**user_roles** : `(user_id, role_id)` PK, both FK cascade, granted_by? FK users SET NULL, created_at. Every new user gets `learner` in the same transaction as creation.

**audit_logs** : id PK (bigint identity, ordered), actor_user_id? FK SET NULL, action (for example `auth.login`, `admin.user.suspend`), entity_type?, entity_id?, ip?, user_agent?, metadata jsonb, created_at. IX `(actor_user_id, created_at)`, `(entity_type, entity_id)`, `(action, created_at)`.

### 3.2 Subscriptions and payments (schema Phase 1, behaviour Phase 8)

**subscription_plans** (tiers) : id PK, code UQ (`free|pro|premium|institutional`), name, entitlements jsonb (keys and provisional values in QUOTAS.md, validated against a schema before save), is_active, sort_order, created_at, updated_at. Editable by admins, so limits change without code.

**plan_prices** : id PK, plan_id FK, provider (`stripe|<bd_gateway>|manual`), kind (`recurring|prepaid_pass`), interval? (`month|year`), duration_days? (30 or 90 for passes), currency, amount_minor, provider_price_id?, is_active, created_at. CHECK `(kind='recurring' AND interval IS NOT NULL) OR (kind='prepaid_pass' AND duration_days IS NOT NULL)`. UQ `(plan_id, provider, kind, interval, duration_days, currency)`. Keeps billing method separate from the tier.

**user_entitlement_overrides** : id PK, user_id FK cascade, entitlements jsonb (partial overrides), reason, expires_at?, created_by? FK SET NULL, created_at. Used for support goodwill and institutional arrangements. IX `(user_id, expires_at)`.

**subscriptions** : id PK, user_id? FK SET NULL, plan_id FK, status (`active|trialing|past_due|canceled|expired|incomplete`), provider (`stripe|<bd_gateway>|manual`), provider_customer_id?, provider_subscription_id?, current_period_start?, current_period_end?, cancel_at_period_end bool, auto_renew bool (false for prepaid passes), plan_price_id? FK, canceled_at?, grace_until?, created_at, updated_at.
UQ `(provider, provider_subscription_id)`. Partial UQ `(user_id) WHERE status IN ('active','trialing','past_due')` enforces one live subscription per user. IX `(status, current_period_end)` for the expiry sweep.
Users with no row are on Free. Entitlement resolution is a single service function with tests.

**payments** : id PK, user_id? FK SET NULL, subscription_id? FK SET NULL, provider, provider_payment_id, amount_minor, currency, status (`pending|pending_review|succeeded|failed|refunded|rejected`), failure_reason?, invoice_url?, paid_at?, manual_reference? (transaction ID for manual or prepaid payments), reviewed_by? FK SET NULL, reviewed_at?, review_note?, created_at. Status adds `pending_review` for manual payments. UQ `(provider, provider_payment_id)`. IX `(user_id, created_at)`.

**As built in Phase 8 (migration `0009_payments`).** `subscriptions.last_event_at` is the time of the last gateway event that changed the status, so an older event cannot undo a newer one. `payments.plan_price_id` (FK `plan_prices`, SET NULL) records what a payment was for. A partial unique index `uq_payments_one_open_manual_per_user` on `(user_id) WHERE provider = 'manual' AND status IN ('pending','pending_review')` allows one open manual order per learner. For manual payments `manual_reference` holds our reference (`SM-XXXXXXXX`) and `provider_payment_id` holds the learner's transaction ID, which the existing unique constraint makes single-use across all learners. For Stripe, `provider_payment_id` is the invoice id, so a replayed event cannot record a payment twice. `webhook_events.payload` keeps only the normalised event.

**webhook_events** (idempotency) : id PK, provider, event_id, event_type, payload jsonb, status (`received|processed|failed`), error?, received_at, processed_at?. UQ `(provider, event_id)`.

**promo_codes** : id PK, code UQ (case-insensitive), discount_type (`percent|amount`), discount_value, plan_id? FK, max_redemptions?, redeemed_count, valid_from?, valid_until?, is_active, created_by? FK SET NULL.
**promo_redemptions** : id PK, promo_code_id FK, user_id FK, redeemed_at. UQ `(promo_code_id, user_id)`.

**usage_counters** (quota source of truth) : id PK, user_id FK cascade, feature_key (`speaking_seconds`, `mock_tests`, `ai_text_requests`), period_key (`d:2026-12-15`, `m:2026-12` or `p:<subscription_id>:<period_start>`, see QUOTAS.md section 3), used bigint, updated_at, UQ `(user_id, feature_key, period_key)`, `CHECK (used >= 0)`. Reserved with an atomic conditional `UPDATE ... WHERE used + :n <= :limit`. Speaking usage is stored in seconds.

**usage_charges** (idempotency and refunds) : id PK, user_id FK cascade, feature_key, period_key, amount, source_type (`recording|mock_test|text_request`), source_id, status (`charged|refunded`), created_at, refunded_at?, UQ `(source_type, source_id, feature_key)` so a retry cannot charge twice.

### 3.3 Practice, recordings, transcripts (Phases 4-5)

**practice_sessions** : id PK, user_id FK, kind (`ielts_mock|tutor|pronunciation|grammar|vocabulary|daily_challenge`), status (`active|completed|abandoned|failed`), mode? (tutor mode or topic), difficulty?, feedback_mode?, started_at, ended_at?, duration_seconds?, speaking_seconds?, summary jsonb. IX `(user_id, started_at DESC)`, `(user_id, kind, started_at DESC)`.

**speaking_recordings** : id PK, user_id FK, session_id? FK, storage_key? UQ (null after deletion), mime_type, size_bytes, duration_ms, sha256, source (`user_turn|full_session|pronunciation_attempt`), retention_expires_at?, deleted_at?, created_at. IX `(user_id, created_at DESC)`, partial IX `(retention_expires_at) WHERE deleted_at IS NULL` for the purge job.

**transcripts** : id PK, user_id FK, recording_id? FK, session_id? FK, text, words jsonb (array of `{w, start_ms, end_ms, confidence}`), language, provider, model, mean_confidence?, edited_text? (learner correction), created_at. IX `(user_id, created_at DESC)`, `(recording_id)`.

**conversation_messages** : id PK, session_id FK, user_id FK, seq int, role (`user|assistant|feedback`), content, transcript_id? FK, tokens_in?, tokens_out?, created_at. UQ `(session_id, seq)`.

**As built in Phase 5 (migration `0007_tutor`).** `tutor_sessions` holds mode, topic, level, feedback mode, accent, status (`active|ended|abandoned`), the running `summary` of older turns with `summarized_through`, `user_turns`, and the feedback (`report_status`, `report` jsonb). It links one-to-one to a `practice_sessions` row of kind `tutor`. `conversation_messages` holds each message (`role`, `content`, `input_mode`, `duration_ms`, the `corrections` shown, an optional `transcript_id`), unique on `(tutor_session_id, seq)`. Tutor audio is transcribed and discarded, so a spoken turn has a `transcripts` row and no `speaking_recordings` row. The feedback is not an evaluation: it has no band, so it is not stored in `speaking_evaluations`.

### 3.4 IELTS content and tests (Phase 4)

**ielts_questions** (admin-managed bank, Parts 1 and 3) : id PK, part (`1|3`), topic, text, difficulty (`1..5`), status (`draft|published|archived`), source (`bank|ai_reviewed`), created_by? FK, created_at, updated_at. IX `(part, topic, status)`. UQ on `(part, md5(lower(text)))` to block duplicates.

**cue_cards** : id PK, topic, theme, prompt, bullet_points jsonb (array of 3-4 strings), closing_prompt, difficulty, status, source, created_by?, created_at, updated_at. Linked Part 3 questions: **cue_card_questions** `(cue_card_id, question_id)` PK.

**ielts_mock_tests** : id PK, user_id FK, session_id FK UQ, module (`academic|general`), accent, status (`created|part1|part2_prep|part2_speaking|part3|processing|completed|failed|abandoned`), phase_started_at?, phase_deadline_at?, cue_card_id? FK, report_status (`pending|processing|ready|failed`), quota_charged bool, started_at, completed_at?, created_at. IX `(user_id, started_at DESC)`.

**ielts_test_turns** : id PK, test_id FK cascade, user_id FK, part (`1|2|3`), seq, question_text (snapshot), question_id? FK, asked_at, answered_at?, recording_id? FK, transcript_id? FK, prep_notes? (Part 2), flags jsonb (late upload, empty answer), created_at. UQ `(test_id, seq)`. IX `(user_id)`.
Past questions per user for anti-repetition are queried from this table (`question_id`, `question_text` hash).

### 3.4a As built in Phase 4 (migrations `0005_ielts_exam` and `0006_seed_ielts_content`)

The tables above are the design. These are the differences in what was built, and the rules the database enforces.

- `ielts_mock_tests` stores the state machine directly: `phase`, `phase_started_at`, `phase_deadline_at`, `last_activity_at`, `part1_done`, `part3_done`, `prep_notes`. It also holds `plan` (the questions chosen for this test, in order, kept on the server so later questions are never sent to the browser), `config` (the exam rules in force), `report_status`, `report_error`, `report_updated_at`, `report_attempts` and `quota_charged`.
- A partial unique index `uq_ielts_mock_tests_one_active_per_user` allows one running test per learner, so two quick requests cannot start two.
- `ielts_test_turns` keeps a copy of the question text, `accept_until` (deadline plus the 15 second grace), `status` (`asked|answered|skipped`) and links to the recording and transcript.
- `ielts_questions` has `text_key` (lower-case text) with a unique `(part, text_key)`. `cue_card_questions` has `position`, so Part 3 runs from concrete to abstract.
- `speaking_evaluations` and `skill_scores` carry CHECK constraints: `is_estimate` must be true, bands are whole or half numbers from 0 to 9, a criterion that was not assessed has no band and an assessed one must have one.
- Seed content in `0006` is 50 Part 1 questions (10 topics), 10 cue cards and 50 Part 3 questions. It is original wording written for this product and **needs review by a qualified IELTS instructor** before launch.
- Recordings have `storage_key` (cleared when the audio is deleted, leaving a tombstone), `retention_expires_at` and `deleted_at`.

### 3.5 Evaluation and scoring (Phases 4, 6, 7)

**speaking_evaluations** : id PK, user_id FK, session_id FK, test_id? FK, kind (`ielts_mock|tutor_session|single_response`), status (`pending|ready|failed`), rubric_version, scoring_method (for example `llm+signals+azure_pa_v1`), prompt_version, provider, model, overall_band? numeric(2,1), overall_basis (`4_of_4|3_of_4`), is_estimate bool default true CHECK true, report jsonb (validated structure of master prompt 3.G), signals jsonb (WPM, pauses, fillers, TTR), error?, created_at. UQ `(test_id) WHERE test_id IS NOT NULL AND kind='ielts_mock'`. IX `(user_id, created_at DESC)`, `(user_id, rubric_version, scoring_method, created_at)`.

**skill_scores** : id PK, evaluation_id FK cascade, user_id FK, criterion (`fluency_coherence|lexical_resource|grammar_range_accuracy|pronunciation`), assessment_status (`assessed|not_assessed`), band? numeric(2,1) (null when not assessed, enforced by CHECK), method, rubric_version, scoring_method, created_at. UQ `(evaluation_id, criterion)`. IX `(user_id, criterion, created_at)`. Denormalized version columns let analytics filter without joins.

**grammar_errors** : id PK, user_id FK, session_id? FK, evaluation_id? FK, message_id? FK, category (`subject_verb_agreement|tense|article|preposition|sentence_structure|word_order|verb_form|complex_sentence|other`), original, corrected, explanation, severity (`minor|major`), pattern_key (normalized category + rule, for repeat detection), created_at. IX `(user_id, pattern_key)`, `(user_id, created_at DESC)`.

**pronunciation_evaluations** : id PK, user_id FK, session_id? FK, recording_id FK, evaluation_id? FK, reference_text?, requested_accent (`en-GB|en-US`, the learner's preference), assessed_locale (`en-GB|en-US`, what the provider actually assessed), reference_accent? (accent of the reference audio, null if not verified), mode (`scripted|unscripted`), provider, capability_level (`phoneme|word|none`), accuracy_score? numeric(5,2), fluency_score?, completeness_score?, prosody_score?, pace_wpm?, words jsonb (`{word, accuracy, error_type, phonemes[]?}`), difficult_phonemes jsonb, notes, created_at. IX `(user_id, created_at DESC)`.
`capability_level`, `requested_accent` and `assessed_locale` record what the provider actually delivered, so the UI can always label "phoneme-level assessed (American English model)" versus "word-level" and never presents en-US phoneme data as en-GB.

**pronunciation_difficulties** : id PK, user_id FK, kind (`phoneme|word`), key, occurrences, avg_score, last_seen_at. UQ `(user_id, kind, key)`. Updated by the pronunciation pipeline to detect repeated problems.

### 3.6 Vocabulary (Phase 6)

**vocabulary_items** (shared dictionary) : id PK, lemma, part_of_speech, definition, cefr_level?, ipa_en_gb?, ipa_en_us?, examples jsonb, synonyms jsonb, collocations jsonb, source (`admin|ai`), status, created_at. UQ `(lower(lemma), part_of_speech)`.

**user_vocabulary** : id PK, user_id FK, vocabulary_item_id? FK, word, word_key (normalized lowercase), definition?, example?, source_session_id? FK SET NULL, status (`new|learning|learned`), ease_factor numeric(4,2) default 2.50, interval_days int, repetitions int, lapses int, due_at, last_reviewed_at?, created_at, updated_at. UQ `(user_id, word_key)`. IX `(user_id, due_at)` for the review queue, `(user_id, status)`.

**vocabulary_reviews** : id PK, user_vocabulary_id FK cascade, user_id FK, quality (`0..5`), interval_before, interval_after, reviewed_at. IX `(user_id, reviewed_at)`. Feeds the vocabulary-growth chart, and makes the scheduler auditable.

**As built in Phase 6 (migration `0008_learning`).** `user_vocabulary` holds the learner's own words with the SM-2 state (`ease`, `interval_days`, `repetitions`, `lapses`, `due_at`) and `status` (`new|learning|learned`), unique on `(user_id, word_key)`. `vocabulary_reviews` records every review. There is **no shared dictionary table** (`vocabulary_items`): each learner's notebook is self-contained. `grammar_errors` holds mistakes quoted from tutor conversations and mock tests, with a `category` and a unique `(user_id, source, source_id, said_key)` so the same mistake from the same source is stored once. `grammar_exercise_sets` stores the generated exercises with their answers, and the learner's answers and score once handed in. `practice_activity` counts, per learner, per calendar day in the learner's own time zone and per kind of practice, what they did. It feeds the streak and today's plan, and **replaces the `daily_challenges` and `challenge_completions` tables in the design, which were not built.**

### 3.7 Daily practice, goals, progress, engagement (Phases 6-7)

**exercises** (admin-managed bank) : id PK, type (`grammar|vocabulary|sentence_construction|listening|pronunciation|speaking_prompt|ielts_question`), difficulty, tags text[], payload jsonb, status, created_by?, created_at, updated_at. IX GIN `(tags)`, `(type, difficulty, status)`.
**practice_topics** : id PK, name UQ, category, level_min, status, created_at.
**learning_resources** : id PK, title, kind (`article|video|link`), url, summary, tags text[], status, created_by?.

**daily_challenges** : id PK, user_id FK, challenge_date, ordinal, category, exercise_id? FK, payload jsonb (generated content snapshot), difficulty, estimated_minutes, points, weakness_key? (why it was chosen), created_at. UQ `(user_id, challenge_date, ordinal)`.
**challenge_completions** : id PK, challenge_id FK UQ, user_id FK, score?, time_spent_seconds, points_awarded, completed_at.

**learning_goals** : id PK, user_id FK, goal_type (`conversation|ielts_speaking|pronunciation|grammar|vocabulary|fluency|job_interview`), weekly_target_minutes?, is_active, created_at. UQ `(user_id, goal_type)`. Target band and exam date live on `user_profiles`.

**progress_snapshots** : id PK, user_id FK, period (`day|week|month`), period_start date, metrics jsonb (minutes, sessions, streak, WPM, grammar error rate, new words, per-criterion mean bands), rubric_version?, created_at. UQ `(user_id, period, period_start)`. Rebuildable from source tables, so the aggregation job can be re-run safely.

**achievements** : id PK, code UQ, name, description, criteria jsonb, points, icon.
**user_achievements** : id PK, user_id FK, achievement_id FK, earned_at. UQ `(user_id, achievement_id)`.
**notifications** : id PK, user_id FK, type, title, body, data jsonb, read_at?, created_at. IX `(user_id, read_at, created_at DESC)`.

**As built in Phase 7: no `progress_snapshots` table.** Analytics are computed from the source tables on every request (`practice_sessions`, `speaking_evaluations`, `skill_scores`, `practice_activity`, `user_vocabulary`, `vocabulary_reviews`, `grammar_errors`). A learner's data is small, and a stored snapshot is one more thing that can disagree with the truth. If measured load ever needs it, a snapshot job can be added behind the same functions. `achievements`, `user_achievements` and `notifications` were not built either.

### 3.8 Operations (Phases 3, 9)

**ai_usage_logs** : id bigint identity PK, user_id? FK SET NULL, feature, capability (`llm` for now), provider, model?, prompt_id?, prompt_version?, attempts, input_tokens, output_tokens, audio_seconds?, characters?, cost_micro_usd? (NULL means unknown, never zero), latency_ms, status (`ok|error|rate_limited|timeout|refused|invalid_output|not_configured|quota_exhausted`), error_code?, is_dev_fallback, request_id?, created_at. IX `(created_at)`, `(user_id, created_at)`, `(provider, status, created_at)`. Partition by month once volume warrants (decide in Phase 10 from measured row counts).

**system_settings** : key PK, value jsonb, updated_by? FK SET NULL, updated_at. Holds non-secret configuration. Keys in use: `ai_pricing` (`{entries: [{provider, model, input_per_million_usd, output_per_million_usd, effective_from}]}`) and `entitlement_caps` (global ceilings that override plan limits, for example `{"speaking_minutes_per_day": 30}`). Secrets are never stored here.

### 3.9 Calibration (Phase 4, separate from learner data; see CALIBRATION.md)

None of these tables references `users`. Access requires the `calibration:manage` permission.

**calibration_samples** : id PK, storage_key (private prefix, separate from learner recordings), duration_ms, transcript, transcript_provider, part (`1|2|3|full`), level_band_hint? (rater's rough band range), l1_group, accent_group, consent_reference, source (`volunteer|opt_in_import`), split (`tune|validate`, frozen once set), status (`active|withdrawn`), created_at. CHECK that `split` never changes after creation (enforced by trigger). IX `(split, status)`.

**human_ratings** : id PK, sample_id FK cascade, rater_label (pseudonymous), criterion (`fluency_coherence|lexical_resource|grammar_range_accuracy|pronunciation`), band numeric(2,1), notes?, rated_at, blind bool. UQ `(sample_id, rater_label, criterion)`. Human scores live only here.

**calibration_runs** : id PK, split, rubric_version, prompt_version, model, scoring_method, code_revision, run_at, notes.
**calibration_run_scores** : id PK, run_id FK cascade, sample_id FK, criterion, band? numeric(2,1), assessment_status. UQ `(run_id, sample_id, criterion)`.

### 3.10 Deferred tables (Institutional plan, after Phase 9)

`institutions`, `institution_members` (role: student|teacher|admin), `classes`, `assignments`, `assignment_submissions`. These are not in the 31 required tables. They are designed when the Institutional plan is scheduled, and they must reference existing `users`, `practice_sessions`, and `speaking_evaluations` and reuse the same ownership model, with teacher read access granted by explicit membership and student consent flag.

## 4. Migration plan

Migrations are written per phase, so each phase is deployable and reversible.

| Migration | Phase | Contents |
|---|---|---|
| `0001_identity` | 1 | extensions (`citext`, `pgcrypto`), users, oauth_accounts, auth_sessions, auth_tokens, user_profiles, user_preferences, learning_goals, roles, permissions, role_permissions, user_roles, audit_logs; seed roles and permissions |
| `0002_plans` | 1 | subscription_plans, plan_prices, user_entitlement_overrides, subscriptions, payments, webhook_events, usage_counters, usage_charges; seed Free/Pro/Premium with the entitlements in QUOTAS.md. Stripe and local prices are added by admin or by the Phase 8 seed after prices are confirmed |
| `0003_account_controls` | 2 | Allows the `cancel_deletion` token purpose |
| `0004_ai_ops` | 3 | ai_usage_logs, system_settings |
| `0004_practice_core` | 4 | calibration_samples, human_ratings, calibration_runs, calibration_run_scores, practice_sessions, speaking_recordings, transcripts, conversation_messages, ielts_questions, cue_cards, cue_card_questions, ielts_mock_tests, ielts_test_turns, speaking_evaluations, skill_scores |
| `0005_learning` | 6 | grammar_errors, pronunciation_evaluations, pronunciation_difficulties, vocabulary_items, user_vocabulary, vocabulary_reviews, exercises, practice_topics, learning_resources, daily_challenges, challenge_completions |
| `0006_progress` | 7 | progress_snapshots, achievements, user_achievements, notifications |
| `0009_payments` | 8 | `subscriptions.last_event_at`, `payments.plan_price_id`, one open manual payment per learner. **Promo tables were planned for Phase 8 and are not built** |

Notes
- `learning_goals` is created in `0001_identity` because onboarding (Phase 1) stores goals there. Section 3 groups tables by domain, and this table is authoritative for timing.
- All 31 tables from the master prompt exist after `0006`, and the additions below sit alongside them. The additions (`oauth_accounts`, `auth_sessions`, `auth_tokens`, `role_permissions`, `webhook_events`, `usage_counters`, `usage_charges`, `plan_prices`, `user_entitlement_overrides`, four calibration tables, `vocabulary_reviews`, `pronunciation_difficulties`, `ielts_test_turns`, `cue_card_questions`, `exercises`, `practice_topics`, `learning_resources`, `system_settings`, `promo_codes`, `promo_redemptions`) are required by the features listed in the prompt (OAuth, refresh rotation, webhook idempotency, quotas, SRS history, per-turn exam storage, content management, promos).
- CI runs `alembic upgrade head` on an empty database, then `alembic check` to confirm that models and migrations match, then downgrade to base to confirm reversibility.
- Seeds (roles, permissions, plans, achievements) are in migrations or idempotent seed scripts, never in application startup.

## 5. Isolation and access control

1. Repositories for user-owned tables require `user_id` on every read and write method. There is no unscoped getter.
2. Services take the authenticated user from the request dependency and never accept `user_id` from the client for these resources.
3. Foreign or missing rows return `404`.
4. Signed storage URLs are issued only after the ownership check.
5. Automated test: for each user-owned resource type, user B requests user A's record by ID (read, update, delete, signed URL) and must get 404.
6. Evaluate Postgres row-level security as defence in depth in Phase 10. It adds per-request session settings and complicates pooling and Celery workers, so it is not in the first implementation.

## 6. Entity relationships (core)

```mermaid
erDiagram
  users ||--|| user_profiles : has
  users ||--|| user_preferences : has
  users ||--o{ user_roles : has
  roles ||--o{ user_roles : grants
  users ||--o{ practice_sessions : owns
  practice_sessions ||--o{ speaking_recordings : contains
  speaking_recordings ||--o| transcripts : transcribed_as
  practice_sessions ||--o{ conversation_messages : contains
  practice_sessions ||--o| ielts_mock_tests : is
  ielts_mock_tests ||--o{ ielts_test_turns : has
  ielts_mock_tests }o--o| cue_cards : uses
  practice_sessions ||--o{ speaking_evaluations : evaluated_by
  speaking_evaluations ||--o{ skill_scores : scores
  speaking_evaluations ||--o{ grammar_errors : finds
  speaking_recordings ||--o{ pronunciation_evaluations : assessed_by
  users ||--o{ user_vocabulary : saves
  vocabulary_items ||--o{ user_vocabulary : defines
  users ||--o{ subscriptions : has
  subscription_plans ||--o{ subscriptions : of
  subscriptions ||--o{ payments : bills
  users ||--o{ daily_challenges : receives
  daily_challenges ||--o| challenge_completions : completed_by
  users ||--o{ progress_snapshots : summarised_in
```
