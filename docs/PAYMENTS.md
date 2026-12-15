# Payment Workflows

Status: design v0.2. Nothing is implemented. The payment layer never simulates a successful transaction. Tests use signed webhook fixtures to test verification logic, and manual end-to-end runs use the provider's own test mode.

## 1. Strategy

| Customer | Method | Billing |
|---|---|---|
| International | Stripe subscriptions | Monthly and yearly, automatic renewal |
| Bangladesh | Prepaid 30-day and 90-day passes | No automatic renewal. Local gateway once merchant eligibility and API are verified. Manual verified payment until then |

Plans are tiers (`free`, `pro`, `premium`, `institutional`). Price and billing method are separate (`plan_prices`), so adding or replacing a gateway never changes subscription business logic.

Provisional price points (editable in the admin panel, to be confirmed after cost review): Pro 7.99 USD per month, Premium 14.99 USD per month. Yearly prices are not set yet, and I suggest discounting about two months (roughly 10x monthly) for the owner to confirm. Local prepaid prices are set in BDT by the owner. **Taxes (VAT/GST) and payment fees are not modelled yet** and need an accountant's input before launch.

## 2. Provider interface

```python
class PaymentProvider(Protocol):
    code: str                                  # "stripe", "<bd_gateway>", "manual"
    capabilities: PaymentCapabilities          # recurring, webhooks, needs_server_validation, refunds, portal
    async def create_checkout(self, user, price, *, success_url, cancel_url, idempotency_key) -> CheckoutSession: ...
    async def verify_payment(self, reference: str) -> VerifiedPayment: ...        # server-to-server check where the gateway requires it
    def parse_webhook(self, headers: Mapping, raw_body: bytes) -> PaymentEvent: ...  # verifies signature, raises on failure
    async def cancel(self, subscription) -> None: ...                              # recurring providers only
    async def create_portal_session(self, user) -> str | None: ...
```

The subscription service consumes normalized `PaymentEvent` values (`payment_succeeded`, `payment_failed`, `subscription_updated`, `subscription_canceled`, `refunded`, `dispute_opened`). It does not know which gateway produced them.

## 3. Stripe workflow (recurring)

1. User selects plan and interval. `POST /subscriptions/checkout` creates a Stripe Checkout Session in `subscription` mode with `client_reference_id = user.id` and an idempotency key. The API returns the hosted-checkout URL.
2. User pays on Stripe. The success redirect only shows a "confirming" page that polls `GET /subscriptions/current`. It **never** grants access.
3. Stripe sends signed webhooks to `POST /api/v1/webhooks/stripe`. The handler verifies the signature on the raw body with the endpoint secret, rejects stale timestamps, and inserts the event ID into `webhook_events` (unique). A duplicate event ID is acknowledged and skipped.
4. Handlers update `subscriptions` and `payments` inside one transaction, and mark the webhook `processed`. Out-of-order events are handled by comparing the event's object state and period end, not by arrival order.
5. Renewal: Stripe charges automatically and sends `invoice.paid`, which extends `current_period_end`.
6. Cancellation: `POST /subscriptions/cancel` sets cancel-at-period-end at Stripe. Access continues until `current_period_end`, then the subscription becomes `expired`. The Stripe Billing Portal is also offered for card updates and invoices.
7. Failed payment: `invoice.payment_failed` sets `past_due` and `grace_until = now + grace days` (default 5, configurable). Reminder notifications are sent. If payment succeeds, status returns to `active`. If the grace period ends, the sweep job downgrades to Free. Data is kept.
8. Refunds and disputes: events are recorded in `payments`. Whether a dispute suspends access is a policy decision for the owner (default: access continues, flagged for admin review).
9. Upgrade or downgrade: handled by Stripe proration. The webhook updates the plan.

Stripe event names above are the ones I expect to use. **[Verify]** against current Stripe documentation in Phase 8.

## 4. Bangladesh prepaid workflow

Products: `pro_30d`, `pro_90d`, `premium_30d`, `premium_90d` (rows in `plan_prices` with `kind = prepaid_pass` and `duration_days`).

### 4a. Manual verified payment (available first)
1. User chooses a pass. The API creates a `payments` row `pending_review` with a unique payment reference code and shows payment instructions (account or wallet details configured by the owner in `system_settings`).
2. User pays and submits the transaction ID and optional screenshot (stored as a private attachment, size and type limited).
3. An admin with permission `admin:payments:approve` checks the transaction in the real account statement, then approves or rejects. The action requires a note and is audit-logged with both actor and amount.
4. Approval creates or extends a `subscriptions` row (`provider = manual`, `auto_renew = false`) and sets the payment `succeeded`. Rejection notifies the user.
5. This is a manual operational process. It does not scale and has fraud risk, so it is capped per user (for example one pending submission at a time) and replaced by the gateway flow when available.

### 4b. Local gateway (after verification)
Candidates to evaluate: SSLCommerz, bKash, Nagad, aamarPay. Before building, verify for the chosen one: merchant eligibility for the owner's business, sandbox availability, hosted-checkout and IPN (webhook) behaviour, **server-side transaction validation API**, refund support, settlement currency, and fees.
1. `create_checkout` creates the order and returns the redirect URL.
2. Gateway redirects the user back and also calls our IPN endpoint. **Neither is trusted by itself.** The backend calls the gateway's validation API using the transaction ID and compares amount, currency and our order reference before marking the payment succeeded.
3. On success the same subscription logic as 4a runs.

### Pass semantics
- A pass grants the tier's entitlements for N days from activation. Buying the same tier again while active **extends** the end date by N days.
- Buying a different tier while a pass is active is blocked in v1 (the user is told to wait or contact support). Prorating is out of scope.
- No auto-renewal. Reminders at 7 days and 1 day before expiry. After expiry the user is on Free.

## 5. Subscription state machine

```
incomplete -> active -> past_due -> active
                     \-> canceled (cancel_at_period_end) -> expired
past_due -> expired (grace elapsed)
active (prepaid) -> expired (period end)
```
Entitlements derive only from `subscriptions.status`, `plan_id`, and `current_period_end`, which only webhook handlers, verified gateway callbacks and approved manual payments change.

| Status | Access |
|---|---|
| `active`, `trialing` | Plan entitlements |
| `past_due` | Plan entitlements until `grace_until`, then Free |
| `canceled` with future `current_period_end` | Plan entitlements until period end |
| `expired`, `incomplete` | Free |

## 6. Transaction history and invoices

- `GET /subscriptions/payments` lists the user's payments (provider, amount, currency, status, date, invoice URL).
- Stripe invoice PDFs and receipts are linked from Stripe. For prepaid payments, the platform issues a simple receipt. Legal invoice requirements in Bangladesh and the customer's country need an accountant's review.

## 7. Security

- Webhook endpoints: signature verification on the raw body, replay window, unique event ID, no authentication cookies accepted, rate limited, response body without internal detail.
- Amounts and currencies are always re-derived server-side from `plan_prices`. Client-supplied prices are ignored.
- Card data never touches our servers (hosted checkout only).
- Manual payment attachments are private objects, served by signed URL to admins only.
- Audit log entries for: subscription state changes, manual approvals, refunds, admin plan changes, promo redemptions.

## 8. Testing plan (Phase 8)

- Signed fixture webhooks: valid, bad signature, stale timestamp, duplicate, out-of-order, unknown event.
- State machine tests for every transition, including grace expiry and prepaid extension.
- Entitlement resolution tests across states.
- Stripe test-mode run through hosted checkout (requires owner-supplied test keys).
- Local gateway sandbox run once the gateway is chosen.
- Payment failure UI: declined card, abandoned checkout, delayed webhook.
