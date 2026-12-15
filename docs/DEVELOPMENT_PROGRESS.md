# Development Progress

Last updated: 2026-12-15

## Status

| Phase | Status |
|---|---|
| 1 Foundation | Done and merged |
| 2 Public site, onboarding, dashboard, Settings, legal drafts | Done and merged |
| 3 AI foundation | **Done, CI green, awaiting your review** (PR #4) |
| 4 IELTS examination | Not started. Needs your approval of the evaluation prompts first |

## Phase 3: what was built

**A language-model layer that every future AI feature will go through.** Nothing you can see in the product changed except one card, because Phase 3 is plumbing. It does not score, evaluate or tutor anything, as agreed.

- **Provider abstraction.** One interface, an OpenAI implementation, and a clearly labelled development provider that returns only a canned example each prompt supplies and refuses otherwise. It is blocked in staging and production, including as a fallback. Nothing is hardcoded: model names come from `OPENAI_MODEL_FAST` and `OPENAI_MODEL_QUALITY`.
- **Resilience.** Per-call timeout, retries with backoff for transient errors only, a circuit breaker, and an optional fallback provider. A billing-limit 429 is told apart from a rate-limit 429 and is never retried.
- **Structured output.** The model is asked for JSON, which is validated against a Pydantic model. If it fails, the exact problems are sent back once. If the second reply also fails, it is rejected. Unvalidated output is never returned.
- **Prompt management.** Versioned prompts. Everything a person wrote or said is wrapped in labelled data blocks, and a user cannot close the block early. This reduces prompt injection and does not remove it.
- **Usage and cost tracking.** Every call writes a row, including failures. Cost comes from a price table you set in the admin API. **There are no prices in the code, so cost shows as unknown until you enter them, never as zero.**
- **Quotas.** The allowance is taken atomically in PostgreSQL before a call and given back if the learner got nothing. Tested with parallel requests. Limits come from the database, so changing them needs no code. There is a per-user monthly cost ceiling that switches on once prices exist.
- **Admin tools.** Test the provider with a real call, see usage and failure rate, set prices. Each is permission-checked and audit-logged.
- **Learner view.** The Subscription page shows what is left of each allowance and when it resets. `GET /usage/allowances`.

## Test results

| Suite | Result |
|---|---|
| Backend | 291 passed, 81 percent coverage, mypy and ruff clean, migrations `0001` to `0004` round-trip |
| Frontend | 205 passed (28 files), strict type-check, lint, build and axe-core checks clean |
| Containers, Nginx, secret scan, dependency audits | Clean |

Details and the defects CI found: [TESTING.md](TESTING.md).

## What is not verified

- **No call has been made to OpenAI.** The provider is written from OpenAI's documentation and tested against mocked responses. I could not read the docs pages directly, only search summaries. The first real check is `POST /admin/system/providers/llm/test` once you set a key and model names.
- **Model names and prices.** I did not choose or verify any, by design. You supply them.
- **Whether your chosen models support strict structured output.** Support depends on the model. If not, the admin test returns `provider_bad_request`.
- Still outstanding from Phase 2: a manual browser walk-through, colour contrast, screen-reader testing.

## Not built, by design

- Evaluation, scoring and tutor prompts (need your approval). Only a connectivity prompt exists.
- Deepgram, OpenAI text-to-speech and Azure pronunciation implementations. They belong to the phases that use them.
- Enforcement of `speaking_seconds` and `mock_tests`. The counters and rules are ready, and the first features that consume audio and tests will charge them.

## Decisions for you

| Decision | Why it matters |
|---|---|
| Supply `OPENAI_API_KEY`, `OPENAI_MODEL_FAST`, `OPENAI_MODEL_QUALITY` in the server environment, then run the admin provider test | Until then every AI feature reports "not available" |
| Enter OpenAI prices (admin API) from their current price list | Without them cost is unknown and the cost ceiling cannot act |
| Approve the evaluation approach before Phase 4 | The scoring prompts, the rubric wording, and how the transcript signals feed the criteria shape what learners are told. See ARCHITECTURE.md section 7 and CALIBRATION.md |
| Which models: one cheap `fast` model for conversation turns and one stronger `quality` model for reports | Drives cost per mock test, which decides the plan limits |

## Open decisions carried over (none blocks Phase 4)

Yearly and BDT prices, Bangladesh gateway, Azure TTS for reference audio, email provider and sender, support inbox, company legal details and legal review, VM provider and domain, the IELTS instructor for calibration, refund and tax policy.

## Risks

1. GitHub Actions are pinned by major version, not commit hash.
2. A commit pushed by the lock-file workflow does not trigger CI by itself.
3. The OpenAI provider is the single least-verified component, and all later AI work depends on it.
4. Prompt-injection defences reduce risk and do not remove it. Output is validated and never executed or rendered as HTML.
