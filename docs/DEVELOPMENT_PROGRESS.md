# Development Progress

Last updated: 2026-12-18

## Status

| Phase | Status |
|---|---|
| 1 Foundation | Done and merged |
| 2 Public site, onboarding, dashboard, Settings, legal drafts | Done and merged |
| 3 AI foundation | Done and merged |
| 4 IELTS examination | Done and merged. Never run against a real provider, browser microphone or examiner |
| 5 AI speaking tutor | Done and merged. Never run against a real provider |
| 6 Learning modules | Merged, but **only part of Phase 6**: the pronunciation lab and the study plan are not built |
| 7 Analytics | Done and merged |
| 8 Subscriptions, payments and the cost model | **Built, CI green, awaiting your review** (PR #9). **Never run against Stripe** |

## Phase 8: what was built

**Subscriptions and payments, and the cost model.** Payments stay **off** until you set `PAYMENTS_ENABLED=true` and supply what each method needs.

- **Cost model.** `GET /admin/costs` shows, per feature: calls, tokens, audio seconds, characters, known cost, estimated speech cost and calls whose cost is unknown. It gives the cost of a mock test only when every call in it has a price. **Nothing is priced until you enter prices** (language-model prices and the new speech prices). Unknown is never shown as zero. Speech to text in the mock test was not being logged, so it is now.
- **Card payments (Stripe).** Hosted checkout, customer portal, cancel at period end, and signed webhooks. A return from checkout never grants a plan: only a verified webhook does. Events are stored once, can arrive late or out of order, and can be redelivered without harm. A failed payment keeps the plan on for 5 days (configurable) and then turns it off, and a later payment turns it back on.
- **Bangladesh prepaid passes.** The learner orders a pass, pays outside the app, and enters the transaction ID. An admin checks it and approves or rejects (a rejection needs a reason the learner can read). Nothing is granted before approval. One open order per learner, and one use per transaction ID. Buying the same plan again adds days. A different plan while a pass runs is refused.
- **Subscription page.** Plan, status in plain words, manage and cancel, prices and buttons that appear only when that way of paying really works, the order panel with the reference and your instructions text, and the payment history. Quota errors now link to it.
- **An hourly sweep** ends passes and canceled subscriptions whose period is over.

**Changed from the first design.** A card subscription that is late or past due beyond grace is no longer closed by the sweep, because a late successful retry from Stripe would then be dropped and the learner would pay and get nothing. Access is still off. See PAYMENTS.md section 5.

## Test results

| Suite | Result |
|---|---|
| Backend (unit, contract and integration, real PostgreSQL 16) | 616 passed, 1 skipped, 92 percent line coverage |
| Migrations `0001` to `0008` | Unchanged this phase, still clean |
| Backend lint, format and `mypy app` (128 files) | Clean |
| Frontend (Vitest, 39 files) | 353 passed |
| Frontend `tsc` strict, ESLint, production build, axe-core on both new pages and the charts | Clean |
| Containers, Nginx, secret scan, dependency audit | Clean |

mypy found one variable reused with two types in the first push, which is fixed. Details: [TESTING.md](TESTING.md).

## What is not verified

- **No real data.** The tests use fixed fixtures and flows against scripted providers. Nobody has looked at these charts with a real learner's six weeks of practice.
- **The bands themselves.** Analytics faithfully draws estimates that have never been compared with an examiner's scores.
- **Colour contrast, screen readers and keyboard use of the charts.** Automated checks pass. Nobody has used them with assistive technology.
- **Speaking minutes** come from the time recorded per session. For a mock test that is the length of the recorded answers, and for a conversation, of the spoken turns. Typed turns count as zero minutes.
- Everything still unverified from Phases 3 to 6.

## Not built

- The home-page dashboard sections the PRD lists (recent reports, weakness analysis, weekly activity chart), points, achievements, notifications, and the `analytics_level` tiers.
- Anything on pronunciation, since the lab does not exist.

## Decisions for you

| Decision | Why it matters |
|---|---|
| What basic, standard and advanced analytics should include | The plan table promises three levels. Right now every plan gets everything, limited only by days of history |
| Is a 7-day history on the Free plan what you want? | With one mock test a month, a Free learner will almost never see a band chart |
| Approve the pronunciation lab (needs Azure Speech key and region, and your decision on en-GB phoneme feedback and reference voices) | Still the largest missing piece |
| Groq: language model, speech recognition, or not at all? | Not approved, so nothing uses it. Revoke the key you pasted in chat either way |

## Open decisions carried over

Where recordings live (disk or S3), an IELTS instructor for the question bank and calibration, whether the Free plan includes the tutor, tutor voice and accent, yearly and BDT prices, Bangladesh gateway, email provider and sender, support inbox, company legal details and legal review, VM provider and domain, refund and tax policy.

## Risks

1. A chart of estimated bands looks more certain than it is. The labels, the method-change cuts and the "based on an estimate" marks reduce this and do not remove it.
2. Everything is computed per request. That is fine for a learner's own few hundred rows, and unmeasured under real load.
3. Several features depend on providers nobody has called: speech recognition, the AI model, speech output.
4. GitHub Actions are pinned by major version, not commit hash.
5. A commit pushed by the lock-file workflow does not trigger CI by itself.
