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
| Backend (unit, contract and integration, real PostgreSQL 16) | 768 passed, 1 skipped, 93 percent line coverage |
| Migrations `0001` to `0009` (up, down, up, `alembic check`) | Clean |
| Backend lint, format and `mypy app` strict (137 files) | Clean |
| Frontend (Vitest) | 387 passed (40 files) |
| Frontend `tsc` strict, ESLint, production build, axe-core on the subscription page | Clean |
| Containers, Nginx, secret scan, dependency audit | Clean |

CI found three defects in the first pushes, all fixed: a unique-key conflict on a reused transaction ID escaped its savepoint (opening a savepoint flushes pending changes first), the route-enumeration test did not know about routes with an id in the path, and `mypy` flagged one variable reused with two types. Details: [TESTING.md](TESTING.md).

## What is not verified

- **Stripe.** No real Stripe call, event or webhook has happened, because no keys were available. The tests use events written from Stripe's documentation and a stand-in for its API. Field names, the event list, how the period dates are reported (they differ between API versions) and how the invoice points to its subscription are all **[Verify]** in Stripe test mode. A test run needs your test keys and Price ids.
- **A real manual payment.** Nobody has made, checked and approved one, and your instructions text does not exist yet.
- **Amounts.** The app shows `plan_prices` and does not check them against Stripe. If they differ, learners are charged Stripe's amount.
- **Costs.** No prices are entered, so the cost report shows unknown cost wherever a call has no price. Nobody has seen it with real usage. It leaves out payment fees, tax, storage and hosting.
- Everything still unverified from Phases 3 to 7.

## Not built

- Promo codes (what a code does is undefined), tax and invoices, reminder emails (expiry, failed payment), an email when a pass is approved or rejected, a receipt for manual passes, screenshots with a manual payment.
- A local Bangladesh gateway. None is chosen, and each needs its own eligibility and API check.
- Access changes on refund or dispute. Both are recorded and left to a person.
- The pronunciation lab and the study plan. The `analytics_level` tiers.

## Known gap

If a learner's card checkout completes while a manual pass is running, the card subscription is not recorded. The event is kept as `failed` for an admin and the learner has been charged, so an admin must refund it or resolve it by hand. Checkout is blocked while a live subscription exists, so this needs an approval during checkout.

## Decisions for you

| Decision | Why it matters |
|---|---|
| Prices: monthly, yearly, and BDT for passes | Nothing can be sold until `plan_prices` rows exist. The cost report is the input to this |
| Stripe test keys and Price ids | Needed for the test-mode run that Phase 8 still owes |
| Bangladesh: stay with manual approval, or pick a gateway | Manual approval does not scale and a person must check every payment |
| The manual payment instructions text | Learners cannot order a pass until it is written |
| Should a refund or a dispute remove access? | Today neither does |
| Promo codes: what should a code do? | Not built until this is defined |
| Tax and invoices | Needs an accountant |
| Approve the pronunciation lab (Azure Speech key and region) | Still the largest missing piece |
| What basic, standard and advanced analytics should include | `analytics_level` does nothing today |
| Groq: language model, speech recognition, or not at all? | Not approved, so nothing uses it. Revoke the key you pasted in chat either way |

## Open decisions carried over

Where recordings live (disk or S3), an IELTS instructor for the question bank and calibration, whether the Free plan includes the tutor, tutor voice and accent, email provider and sender, support inbox, company legal details and legal review, VM provider and domain.

## Risks

1. Money. The webhook code has never met a real Stripe event. A wrong field name would mean a paid learner gets no plan, or a plan without payment. The test-mode run is the check, and it should come before any live key.
2. A manual approval depends on a person checking a real account statement. A mistake there is a financial mistake.
3. Several features depend on providers nobody has called: speech recognition, the AI model, speech output.
4. GitHub Actions are pinned by major version, not commit hash.
5. A commit pushed by the lock-file workflow does not trigger CI by itself.
