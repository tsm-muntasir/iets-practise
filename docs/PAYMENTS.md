# Payment Workflows

Status: **built in Phase 8, not yet run against a real payment provider.** Card billing (Stripe) and manual prepaid passes (Bangladesh) are implemented and tested with signed fixtures and a stand-in for the Stripe API. No Stripe test-mode run has happened, because no keys were available. Section 9 lists exactly what is verified and what is not.

Payments are **off** until the owner switches them on (`PAYMENTS_ENABLED=true`) and supplies what each method needs. The payment layer never simulates a successful transaction.

## 1. Strategy

| Customer | Method | Billing | State |
|---|---|---|---|
| International | Stripe subscriptions, hosted checkout | Monthly and yearly, automatic renewal | Built, unverified against Stripe |
| Bangladesh | Prepaid passes (for example 30 days) | No automatic renewal. Paid outside the app, approved by an admin | Built |
| Bangladesh | Local gateway (SSLCommerz, bKash, Nagad, aamarPay) | | **Not built.** No gateway has been chosen |

Plans are tiers (`free`, `pro`, `premium`). Price and billing method are separate (`plan_prices`), so a gateway can change without touching subscription rules.

**No prices are built in.** The owner enters them as `plan_prices` rows. Taxes (VAT/GST), invoices for passes, promo codes and expiry reminder emails are **not built**. They need decisions from the owner and an accountant (section 10).

## 2. Code layout

| Piece | File |
|---|---|
| Normalised events, provider interface | `app/payments/interfaces.py` |
| Stripe: signature check, event mapping, HTTP calls | `app/payments/stripe_provider.py` |
| Builds Stripe only when enabled and both secrets are set | `app/payments/factory.py` |
| State machine (pure Python, no database) | `app/core/subscription.py` |
| Use cases: webhook, checkout, cancel, manual passes, sweep | `app/services/subscription_service.py` |
| Learner API, webhook | `app/api/v1/billing.py` |
| Admin payment queue, instructions, speech prices, costs | `app/api/v1/admin.py` |
| Hourly sweep | `app/tasks/billing.py` (Celery beat `billing-sweep`) |

The service consumes normalised `PaymentEvent` values (`checkout_completed`, `payment_succeeded`, `payment_failed`, `subscription_updated`, `subscription_canceled`, `refunded`, `dispute_opened`). It does not know which gateway produced them.

## 3. Stripe workflow (recurring)

1. The learner picks a plan and interval. `POST /subscriptions/checkout` finds the matching `plan_prices` row (`provider = stripe`, `kind = recurring`, with a `provider_price_id`), refuses if the learner already has a live subscription, and creates a Checkout Session in `subscription` mode. `client_reference_id` and the subscription metadata carry our user id. The API returns the hosted-checkout address. Only an `https` address is followed by the browser.
2. The learner pays on Stripe. Coming back to `/app/subscription?checkout=success` shows "waiting for confirmation" until `/users/me/plan` really changes. **A redirect never grants access.**
3. Stripe sends signed events to `POST /api/v1/webhooks/stripe`. The handler:
   - rate limits by sender address, rejects bodies over 1 MB;
   - verifies the signature on the **raw body** and rejects a timestamp more than 5 minutes from now (400, nothing stored);
   - inserts the event into `webhook_events` (unique per provider and event id) and takes a row lock, so two deliveries of one event take turns;
   - skips an event already `processed` (answers 200 `duplicate`);
   - applies it in one transaction and marks it `processed`.
4. **Where a subscription comes from.** `checkout.session.completed` carries no price id, so a subscription row is created from `customer.subscription.created/updated`, which carry the price id and our `metadata.user_id`. The plan is found through `plan_prices.provider_price_id`.
5. **Out-of-order delivery.**
   - A payment or checkout event for a subscription we have not recorded yet answers **500** and is marked `failed`, so Stripe delivers it again. It is applied once the subscription exists.
   - An unknown price id, or a missing or invalid user id, is marked `failed` with the reason and answers **200** (a retry cannot fix it). Admins see it in `GET /admin/payments/webhook-events?status=failed`.
   - The period end only moves forward. A status change from an event older than the last one applied is ignored. A payment is still recorded.
6. Renewal: `invoice.paid` extends the period and records a `payments` row (keyed by the Stripe invoice id, so a replay cannot duplicate it).
7. Cancellation: `POST /subscriptions/cancel` asks Stripe for cancel-at-period-end and sets the local flag. Access continues to the end of the paid period. The Stripe customer portal (`POST /subscriptions/portal`) handles card updates and invoices.
8. Failed payment: `invoice.payment_failed` sets `past_due` and `grace_until = now + PAYMENT_GRACE_DAYS` (default 5). The plan stays on during grace and turns off after it. A later successful payment turns it back on.
9. Plan change in the customer portal: the next `customer.subscription.updated` carries the new price and moves the plan. An unknown new price keeps the old plan and flags the event.
10. Refunds: recorded (`payments.status = refunded` for a full refund, an audit entry for a partial one). **A refund does not remove access.** That is a policy decision for the owner.
11. Disputes: written to the audit log for a person to handle. Access is not changed automatically.

### Stripe set-up (owner)

1. In Stripe, create a Product and Price for each paid plan and interval. Copy each Price id.
2. Add `plan_prices` rows (`provider = stripe`, `kind = recurring`, `interval`, `currency`, `amount_minor`, `provider_price_id`). The amount shown to learners comes from this row. It must match the Stripe price. **The app does not check that they match.**
3. Create a webhook endpoint at `https://<your host>/api/v1/webhooks/stripe` for these events: `checkout.session.completed`, `customer.subscription.created`, `customer.subscription.updated`, `customer.subscription.deleted`, `invoice.paid`, `invoice.payment_failed`, `charge.refunded`, `charge.dispute.created`. Without the subscription events no plan is ever granted.
4. Set `STRIPE_SECRET_KEY`, `STRIPE_WEBHOOK_SECRET` and `PAYMENTS_ENABLED=true` in the environment. Secrets never go in the repository.
5. Enable the customer portal in the Stripe dashboard.
6. Run one purchase in Stripe **test mode** before using live keys (section 9).

## 4. Bangladesh prepaid passes

Rows in `plan_prices` with `provider = manual`, `kind = prepaid_pass` and `duration_days`. Needs `PAYMENTS_ENABLED=true` and the instructions text (below). The local gateway is **not built**.

1. The learner orders a pass: `POST /subscriptions/manual-orders`. The server creates a `payments` row (`pending`) with the amount from `plan_prices` (never from the client) and a reference like `SM-7K3Q9ZAB`. A partial unique index allows **one open manual order per learner**. The page shows the owner's payment instructions.
2. The learner pays outside the app and enters the transaction id: `POST /subscriptions/manual-orders/{id}/submit`. The id is upper-cased, checked (4 to 60 letters, digits, `.`, `_`, `-`) and stored on the payment. It is unique across all payments, so one receipt cannot be used twice (409 `transaction_already_used`). The order becomes `pending_review`. **Nothing is granted yet.**
3. An admin with `admin:payments:approve` checks the transaction in the real account, then approves or rejects (`POST /admin/payments/{id}/approve|reject`). A rejection needs a reason, which the learner can read. Both actions are audit-logged.
4. Approval creates or extends a `subscriptions` row (`provider = manual`, `auto_renew = false`) and sets the payment `succeeded`.
5. A learner can withdraw an order that has not been sent for review.
6. The hourly sweep ends a pass once its end date has passed. Access already stops at the end date without waiting for the sweep.

Rules:
- Buying the same tier while a pass runs **adds** the days to the current end date.
- A different tier while a pass runs: refused (409 `different_pass_active`).
- A live card subscription blocks ordering and approving a pass (409 `already_subscribed`).
- A pass cannot be canceled. It ends by itself.

Not built: screenshot upload, reminder emails at 7 and 1 days, an email to the learner when a payment is approved or rejected (the page shows the result), a printable receipt.

### Instructions text (owner)

Where and how to pay (for example a wallet number and what to write in the note) is entered by an admin with `PUT /admin/system/manual-payment-instructions` (10 to 2000 characters, shown as plain text). Until it is set, manual orders are refused (503).

### Local gateway (not built)
Before building, verify for the chosen gateway: merchant eligibility, sandbox, hosted checkout, IPN behaviour, a **server-side transaction validation API**, refunds, settlement currency, fees. A redirect or IPN alone is never trusted: the backend must validate the transaction and compare amount, currency and our order reference before marking a payment succeeded.

## 5. Subscription state machine

```
incomplete -> active -> past_due -> active
                    \-> (cancel at period end) -> expired
active (prepaid) -> expired    at the end of the period
past_due: access stops when grace ends. The gateway's events settle the record.
```

Entitlements follow only the subscription row (`status`, `plan_id`, `current_period_end`, `grace_until`), which only verified webhooks, approved manual payments and the sweep change.

| Status | Access |
|---|---|
| `active`, `trialing`, before the period end | Plan entitlements |
| `active`, `trialing`, after the period end | Free (waiting for the renewal payment, or for the sweep) |
| `past_due`, before `grace_until` | Plan entitlements |
| `past_due`, after `grace_until` | Free |
| `expired`, `incomplete` | Free |

**Decision made in Phase 8 and different from the first design:** the sweep does *not* expire a card subscription that is past due beyond grace, or past its period end without a cancel. Access is already off. If the record were closed, a late successful retry from Stripe would be dropped and the learner would pay and get nothing. Stripe's own `customer.subscription.deleted` event, or a payment, settles the record. The sweep ends prepaid passes and subscriptions marked cancel-at-period-end.

## 6. Learner API

See `docs/API.md`. `GET /subscriptions/current` (status, whether card and manual payments are available, the open order, the owner's instructions), `GET /subscriptions/payments` (history), `POST /subscriptions/checkout`, `/portal`, `/cancel`, `/manual-orders`, `/manual-orders/{id}/submit`, `/manual-orders/{id}/withdraw`.

Invoice PDFs and receipts are Stripe's, linked from the history. **A receipt for manual passes is not built**, and legal invoice requirements in Bangladesh and the customer's country need an accountant's review.

## 7. Security

- Webhook: signature on the raw body, 5-minute window, unique event id with a row lock, rate limit, 1 MB limit, errors without internal detail, no cookies or tokens accepted.
- Only the normalised event is stored in `webhook_events.payload`. No names, emails or card data.
- Amounts and currencies come from `plan_prices`. Client-supplied prices do not exist.
- Card data never reaches this server (hosted checkout).
- Vendor error text is never sent to the browser. It can echo what we sent.
- Audit log: manual approve and reject, cancel requests, refunds, disputes, payment instruction changes, speech price changes.

## 8. Cost model

`GET /admin/costs?days=30` (permission `admin:system:read`) reports, per feature and capability: calls, successful calls, tokens, audio seconds, characters, known language-model cost, estimated speech cost, and calls whose cost is unknown. It also gives the cost of a mock test (average over reports made in the window).

- Language-model cost is logged per call from the price table (`PUT /admin/system/ai-pricing`).
- Speech cost is computed at report time from logged seconds or characters and an admin-entered price (`PUT /admin/system/speech-pricing`): USD per audio minute for speech to text, USD per million characters for text to speech, with a start date. A call is priced with the price in force on its day.
- **No price is built in.** Without a price a call's cost is unknown and left out of the totals. It is never counted as zero. The mock-test average is shown only when every call in it has a price.
- Speech to text is logged for the mock test (`ielts_transcribe`) and the tutor (`tutor_turn`). Text to speech is logged for the tutor (`tutor_speech`). Mock tests started before Phase 8 have no speech rows.
- Not in the report: payment processor fees, tax, storage and hosting, support time. A margin per plan needs those and the owner's prices.

## 9. What is and is not verified

Verified by automated tests (CI):
- Stripe signature checking: valid, missing, malformed, wrong secret, altered body, stale and future timestamps.
- Event mapping on signed fixtures written from Stripe's documented shapes.
- Every subscription transition, duplicates, replays, out-of-order and late events, grace and its end, cancel, sweep, manual approval and extension, one open order, reused transaction id, access rules per role.
- The HTTP client against a mocked Stripe (request fields, error handling).
- Plan resolution across states through `/users/me/plan`.

**Not verified:**
- Any real Stripe call or event. The field names, the event list, the API version differences for period dates (`current_period_end` on the subscription or on its first item) and the invoice's subscription link (`subscription` or `parent.subscription_details.subscription`) are from documentation. **[Verify]** in Stripe test mode before launch.
- Stripe's idempotency behaviour and the webhook retry schedule as assumed above.
- The customer portal configuration.
- A real manual payment, and the owner's instructions text.
- Behaviour when Stripe prices and `plan_prices` disagree.

## 10. Decisions needed from the owner

1. Prices (monthly, yearly, local passes) and currencies.
2. Stripe account, test keys, Price ids.
3. Bangladesh: keep manual approval, or choose a gateway.
4. The manual payment instructions text.
5. Promo codes: what they do (percent, fixed, duration, stacking). Not built.
6. Tax and invoices, with an accountant.
7. Refund and dispute policy: whether either removes access.
8. Whether `analytics_level` should change what a plan shows (currently it does nothing).

## 11. Known gaps

- If a learner's card checkout completes while a manual pass is running, the card subscription is **not recorded**: the event is kept as `failed` for an admin. The learner is charged by Stripe, so an admin has to refund it or resolve it by hand. Checkout is blocked while a live subscription exists, so this needs a pass to be approved after checkout started.
- No reminder emails. No approval email for passes.
- The sweep runs hourly, so a pass can stay `active` in the database for up to an hour after it ends. Access has already stopped.
