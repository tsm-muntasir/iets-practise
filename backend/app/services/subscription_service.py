"""Subscriptions and payments: card billing through Stripe, manual passes for Bangladesh, and the sweep.

What grants access is decided in one place, the subscription row, and that row changes only here:
  - a verified gateway webhook (Stripe),
  - an admin approving a manual payment,
  - the expiry sweep.
A redirect back from checkout, or anything the browser says, never does. See docs/PAYMENTS.md.
"""

import logging
import secrets
import uuid
from collections.abc import Callable, Mapping
from dataclasses import asdict
from datetime import datetime
from typing import Any

from sqlalchemy import func, or_, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.errors import AppError, Conflict, NotFound
from app.core.subscription import SubState, apply_event, expire_if_due, extend_pass, new_from_event
from app.models.billing import Payment, PlanPrice, Subscription, SubscriptionPlan, WebhookEvent
from app.models.identity import User
from app.payments.interfaces import (
    PaymentEvent,
    PaymentEventType,
    PaymentProvider,
    PaymentProviderError,
    PaymentSignatureError,
)
from app.repositories.settings import SettingsRepository
from app.repositories.users import AuthRepository
from app.schemas.billing import (
    AdminPaymentOut,
    CurrentSubscriptionResponse,
    ManualOrderOut,
    PaymentOut,
    SubscriptionOut,
    WebhookEventOut,
)
from app.services.plan_service import LIVE_STATUSES, PlanService

log = logging.getLogger(__name__)

INSTRUCTIONS_KEY = "manual_payment_instructions"
_OPEN_MANUAL = ("pending", "pending_review")
_REFERENCE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # no 0/O or 1/I/L: it is read out and typed by hand


class PaymentsUnavailable(AppError):
    status_code = 503
    code = "payments_unavailable"


class WebhookRetry(AppError):
    """The event cannot be applied yet. A 5xx makes the gateway deliver it again later."""

    status_code = 500
    code = "webhook_retry"


def _state(sub: Subscription) -> SubState:
    return SubState(
        status=sub.status,
        period_start=sub.current_period_start,
        period_end=sub.current_period_end,
        cancel_at_period_end=sub.cancel_at_period_end,
        grace_until=sub.grace_until,
        canceled_at=sub.canceled_at,
        auto_renew=sub.auto_renew,
        last_event_at=sub.last_event_at,
    )


def _write(sub: Subscription, state: SubState) -> None:
    sub.status = state.status
    sub.current_period_start = state.period_start
    sub.current_period_end = state.period_end
    sub.cancel_at_period_end = state.cancel_at_period_end
    sub.grace_until = state.grace_until
    sub.canceled_at = state.canceled_at
    sub.auto_renew = state.auto_renew
    sub.last_event_at = state.last_event_at


def _payload(event: PaymentEvent) -> dict[str, Any]:
    """What is kept of a webhook: the normalised event only. No names, emails or card data."""
    return {k: (v.isoformat() if isinstance(v, datetime) else v) for k, v in asdict(event).items()}


def new_reference() -> str:
    return "SM-" + "".join(secrets.choice(_REFERENCE_ALPHABET) for _ in range(8))


class SubscriptionService:
    def __init__(
        self,
        db: AsyncSession,
        *,
        settings: Settings,
        stripe: PaymentProvider | None,
        clock: Callable[[], datetime],
    ) -> None:
        self.db, self.settings, self.stripe, self.clock = db, settings, stripe, clock

    # ---- reading ---------------------------------------------------------------------------------

    async def _live(self, user_id: uuid.UUID, *, lock: bool = False) -> Subscription | None:
        stmt = select(Subscription).where(
            Subscription.user_id == user_id, Subscription.status.in_(LIVE_STATUSES)
        )
        if lock:
            stmt = stmt.with_for_update()
        return (await self.db.execute(stmt)).scalar_one_or_none()

    async def _instructions(self) -> str | None:
        stored = await SettingsRepository(self.db).get(INSTRUCTIONS_KEY)
        text = (stored or {}).get("text")
        return text.strip() if isinstance(text, str) and text.strip() else None

    async def _manual_prices_exist(self) -> bool:
        found = await self.db.execute(
            select(PlanPrice.id).where(PlanPrice.provider == "manual", PlanPrice.is_active.is_(True)).limit(1)
        )
        return found.first() is not None

    def _order_out(
        self, payment: Payment, price: PlanPrice | None, plan: SubscriptionPlan | None
    ) -> ManualOrderOut:
        return ManualOrderOut(
            id=payment.id,
            status="pending_review" if payment.status == "pending_review" else "pending",
            plan_code=plan.code if plan else None,
            plan_name=plan.name if plan else None,
            duration_days=price.duration_days if price else None,
            amount_minor=payment.amount_minor,
            currency=payment.currency,
            reference=payment.manual_reference or "",
            transaction_id=payment.provider_payment_id,
            created_at=payment.created_at,
        )

    async def current(self, user: User) -> CurrentSubscriptionResponse:
        now = self.clock()
        resolved = await PlanService(self.db).resolve(user.id, now)
        live = await self._live(user.id)
        subscription = None
        if live is not None:
            plan = await self.db.get(SubscriptionPlan, live.plan_id)
            subscription = SubscriptionOut(
                status=live.status,
                provider=live.provider,
                kind="prepaid_pass" if live.provider == "manual" else "recurring",
                plan_code=plan.code if plan else "",
                plan_name=plan.name if plan else "",
                current_period_end=live.current_period_end,
                cancel_at_period_end=live.cancel_at_period_end,
                grace_until=live.grace_until,
                grants_access=resolved.subscription is not None and resolved.subscription.id == live.id,
            )
        order_row = (
            await self.db.execute(
                select(Payment, PlanPrice, SubscriptionPlan)
                .outerjoin(PlanPrice, PlanPrice.id == Payment.plan_price_id)
                .outerjoin(SubscriptionPlan, SubscriptionPlan.id == PlanPrice.plan_id)
                .where(
                    Payment.user_id == user.id,
                    Payment.provider == "manual",
                    Payment.status.in_(_OPEN_MANUAL),
                )
            )
        ).first()
        instructions = await self._instructions()
        enabled = self.settings.payments_enabled
        return CurrentSubscriptionResponse(
            payments_enabled=enabled,
            card_payments_available=self.stripe is not None,
            manual_payments_available=enabled
            and instructions is not None
            and await self._manual_prices_exist(),
            subscription=subscription,
            open_manual_order=self._order_out(*order_row) if order_row else None,
            manual_payment_instructions=instructions if enabled else None,
        )

    async def payments(self, user: User, limit: int = 100) -> list[PaymentOut]:
        rows = (
            await self.db.execute(
                select(Payment, SubscriptionPlan.code)
                .outerjoin(PlanPrice, PlanPrice.id == Payment.plan_price_id)
                .outerjoin(SubscriptionPlan, SubscriptionPlan.id == PlanPrice.plan_id)
                .where(Payment.user_id == user.id)
                .order_by(Payment.created_at.desc())
                .limit(limit)
            )
        ).all()
        return [
            PaymentOut(
                id=p.id,
                provider=p.provider,
                status=p.status,
                amount_minor=p.amount_minor,
                currency=p.currency,
                plan_code=code,
                created_at=p.created_at,
                paid_at=p.paid_at,
                invoice_url=p.invoice_url,
                reference=p.manual_reference,
                transaction_id=p.provider_payment_id if p.provider == "manual" else None,
                failure_reason=p.failure_reason,
                review_note=p.review_note,
            )
            for p, code in rows
        ]

    # ---- card billing (Stripe) -------------------------------------------------------------------

    def _require_stripe(self) -> PaymentProvider:
        if not self.settings.payments_enabled or self.stripe is None:
            raise PaymentsUnavailable("Card payments are not available yet.")
        return self.stripe

    async def checkout(self, user: User, plan_code: str, interval: str) -> str:
        stripe = self._require_stripe()
        price = (
            await self.db.execute(
                select(PlanPrice)
                .join(SubscriptionPlan, SubscriptionPlan.id == PlanPrice.plan_id)
                .where(
                    SubscriptionPlan.code == plan_code,
                    SubscriptionPlan.is_active.is_(True),
                    PlanPrice.provider == "stripe",
                    PlanPrice.kind == "recurring",
                    PlanPrice.interval == interval,
                    PlanPrice.is_active.is_(True),
                    PlanPrice.provider_price_id.is_not(None),
                )
            )
        ).scalar_one_or_none()
        if price is None or price.provider_price_id is None:
            raise NotFound("That plan is not available for card payment.", code="price_not_found")
        if await self._live(user.id) is not None:
            raise Conflict(
                "You already have a subscription. Manage or cancel it before choosing another.",
                code="already_subscribed",
            )
        now = self.clock()
        base = self.settings.frontend_url.rstrip("/")
        try:
            session = await stripe.create_checkout(
                user_id=str(user.id),
                email=user.email,
                provider_price_id=price.provider_price_id,
                success_url=f"{base}/app/subscription?checkout=success",
                cancel_url=f"{base}/app/subscription?checkout=canceled",
                # The same learner choosing the same price within the hour gets the same session.
                idempotency_key=f"checkout:{user.id}:{price.id}:{int(now.timestamp()) // 3600}",
            )
        except PaymentProviderError as exc:
            log.warning("stripe checkout failed: %s", exc)
            raise AppError(
                "We could not start the payment. Please try again in a moment.",
                code="payment_provider_error",
                status_code=502,
            ) from exc
        return session.redirect_url

    async def portal(self, user: User) -> str:
        stripe = self._require_stripe()
        customer = (
            await self.db.execute(
                select(Subscription.provider_customer_id)
                .where(
                    Subscription.user_id == user.id,
                    Subscription.provider == "stripe",
                    Subscription.provider_customer_id.is_not(None),
                )
                .order_by(Subscription.created_at.desc())
                .limit(1)
            )
        ).scalar_one_or_none()
        if customer is None:
            raise NotFound("There is no card subscription to manage.", code="no_billing_account")
        try:
            return await stripe.create_portal_session(
                customer, f"{self.settings.frontend_url.rstrip('/')}/app/subscription"
            )
        except PaymentProviderError as exc:
            log.warning("stripe portal failed: %s", exc)
            raise AppError(
                "We could not open the billing page. Please try again in a moment.",
                code="payment_provider_error",
                status_code=502,
            ) from exc

    async def cancel(self, user: User, ip: str | None) -> None:
        """Ends renewal at the end of the paid period. Access continues until then."""
        sub = await self._live(user.id, lock=True)
        if sub is None:
            raise NotFound("You have no active subscription.", code="no_subscription")
        if sub.provider == "manual":
            raise Conflict(
                "A prepaid pass ends by itself on its end date. There is nothing to cancel.",
                code="pass_cannot_be_canceled",
            )
        stripe = self._require_stripe()
        if sub.provider_subscription_id is None:
            raise Conflict("This subscription cannot be canceled from here.", code="not_cancelable")
        try:
            await stripe.cancel_at_period_end(sub.provider_subscription_id)
        except PaymentProviderError as exc:
            log.warning("stripe cancel failed: %s", exc)
            raise AppError(
                "We could not cancel just now. Please try again in a moment.",
                code="payment_provider_error",
                status_code=502,
            ) from exc
        # Stripe's own event confirms it. Setting it here too keeps the screen right in the meantime.
        sub.cancel_at_period_end = True
        AuthRepository(self.db).add_audit(
            action="subscription.cancel_requested",
            actor_user_id=user.id,
            entity_type="subscription",
            entity_id=str(sub.id),
            ip=ip,
        )
        await self.db.commit()

    # ---- Stripe webhooks -------------------------------------------------------------------------

    async def handle_webhook(self, headers: Mapping[str, str], raw_body: bytes) -> str:
        """Verify, record once, apply once. Returns a short word for the logs and tests."""
        if self.stripe is None:
            raise PaymentsUnavailable("Payments are not enabled.")
        now = self.clock()
        try:
            event = self.stripe.parse_webhook(headers, raw_body, now)
        except PaymentSignatureError as exc:
            log.warning("stripe webhook rejected: %s", exc)
            raise AppError("Invalid signature.", code="invalid_signature", status_code=400) from exc
        if event is None:
            return "ignored"

        await self.db.execute(
            pg_insert(WebhookEvent)
            .values(
                provider=event.provider,
                event_id=event.event_id,
                event_type=event.type.value,
                payload=_payload(event),
            )
            .on_conflict_do_nothing(index_elements=["provider", "event_id"])
        )
        await self.db.commit()
        # The row lock makes two deliveries of the same event take turns.
        row = (
            await self.db.execute(
                select(WebhookEvent)
                .where(WebhookEvent.provider == event.provider, WebhookEvent.event_id == event.event_id)
                .with_for_update()
            )
        ).scalar_one()
        if row.status == "processed":
            await self.db.rollback()
            return "duplicate"

        try:
            outcome, problem = await self._apply(event, now)
        except Exception as exc:
            await self.db.rollback()
            await self._mark_failed(event, str(exc) if isinstance(exc, WebhookRetry) else type(exc).__name__)
            raise
        row.status = "failed" if problem else "processed"
        row.error = problem
        row.processed_at = now
        await self.db.commit()
        if problem:
            log.error("stripe event could not be applied", extra={"event_id": event.event_id, "why": problem})
        return outcome

    async def _mark_failed(self, event: PaymentEvent, why: str) -> None:
        await self.db.execute(
            update(WebhookEvent)
            .where(WebhookEvent.provider == event.provider, WebhookEvent.event_id == event.event_id)
            .values(status="failed", error=why[:500])
        )
        await self.db.commit()

    async def _price_by_provider_id(self, provider_price_id: str | None) -> PlanPrice | None:
        if not provider_price_id:
            return None
        return (
            await self.db.execute(
                select(PlanPrice).where(
                    PlanPrice.provider == "stripe", PlanPrice.provider_price_id == provider_price_id
                )
            )
        ).scalar_one_or_none()

    async def _apply(self, event: PaymentEvent, now: datetime) -> tuple[str, str | None]:
        """(what happened, a problem to record). A problem is kept for an admin and not retried."""
        grace = self.settings.payment_grace_days
        if event.type is PaymentEventType.DISPUTE_OPENED:
            AuthRepository(self.db).add_audit(
                action="payment.dispute_opened",
                actor_user_id=None,
                entity_type="payment",
                entity_id=event.provider_payment_id,
                meta={
                    "event_id": event.event_id,
                    "amount_minor": event.amount_minor,
                    "currency": event.currency,
                },
            )
            return "dispute_recorded", None
        if event.type is PaymentEventType.REFUNDED:
            return await self._refund(event)

        sub: Subscription | None = None
        if event.provider_subscription_id:
            sub = (
                await self.db.execute(
                    select(Subscription)
                    .where(
                        Subscription.provider == "stripe",
                        Subscription.provider_subscription_id == event.provider_subscription_id,
                    )
                    .with_for_update()
                )
            ).scalar_one_or_none()

        if sub is None:
            if event.type is PaymentEventType.SUBSCRIPTION_UPDATED:
                return await self._create_subscription(event, now)
            if event.type is PaymentEventType.SUBSCRIPTION_CANCELED or not event.provider_subscription_id:
                return "no_subscription", None
            # A payment or checkout arriving ahead of the subscription it belongs to.
            raise WebhookRetry("the subscription for this event has not been recorded yet")

        before = _state(sub)
        after = apply_event(before, event, now, grace)
        if after is not None and after != before:
            try:
                async with self.db.begin_nested():
                    _write(sub, after)
                    await self.db.flush()
            except IntegrityError:
                return "conflict", "another live subscription exists for this learner"
        if event.provider_customer_id and not sub.provider_customer_id:
            sub.provider_customer_id = event.provider_customer_id

        problem = None
        if event.type is PaymentEventType.SUBSCRIPTION_UPDATED and event.provider_price_id:
            problem = await self._follow_plan_change(sub, event.provider_price_id)
        if event.type in (PaymentEventType.PAYMENT_SUCCEEDED, PaymentEventType.PAYMENT_FAILED):
            await self._record_payment(sub, event)
        return event.type.value, problem

    async def _create_subscription(self, event: PaymentEvent, now: datetime) -> tuple[str, str | None]:
        price = await self._price_by_provider_id(event.provider_price_id)
        if price is None:
            return "unknown_price", f"no plan price has the gateway id {event.provider_price_id!r}"
        try:
            user_id = uuid.UUID(event.user_id or "")
        except ValueError:
            return "unknown_user", "the subscription carries no valid user id"
        if await self.db.get(User, user_id) is None:
            return "unknown_user", "the user for this subscription no longer exists"
        state = new_from_event(event, now)
        if state is None:
            return "ignored", None
        sub = Subscription(
            user_id=user_id,
            plan_id=price.plan_id,
            plan_price_id=price.id,
            provider="stripe",
            provider_customer_id=event.provider_customer_id,
            provider_subscription_id=event.provider_subscription_id,
            status=state.status,
            current_period_start=state.period_start,
            current_period_end=state.period_end,
            cancel_at_period_end=state.cancel_at_period_end,
            auto_renew=state.auto_renew,
            last_event_at=state.last_event_at,
        )
        try:
            async with self.db.begin_nested():
                self.db.add(sub)
                await self.db.flush()
        except IntegrityError:
            return "conflict", "the learner already has a live subscription, so this one was not recorded"
        return "subscription_created", None

    async def _follow_plan_change(self, sub: Subscription, provider_price_id: str) -> str | None:
        price = await self._price_by_provider_id(provider_price_id)
        if price is None:
            return f"the subscription moved to an unknown gateway price {provider_price_id!r}; plan unchanged"
        sub.plan_id, sub.plan_price_id = price.plan_id, price.id
        return None

    async def _record_payment(self, sub: Subscription, event: PaymentEvent) -> None:
        if not event.provider_payment_id:
            return
        succeeded = event.type is PaymentEventType.PAYMENT_SUCCEEDED
        existing = (
            await self.db.execute(
                select(Payment).where(
                    Payment.provider == "stripe", Payment.provider_payment_id == event.provider_payment_id
                )
            )
        ).scalar_one_or_none()
        if existing is not None:
            # A late "failed" must not undo a payment that has since gone through or been refunded.
            if succeeded and existing.status != "refunded":
                existing.status, existing.paid_at, existing.failure_reason = (
                    "succeeded",
                    event.occurred_at,
                    None,
                )
            elif not succeeded and existing.status not in ("succeeded", "refunded"):
                existing.failure_reason = event.failure_reason
            if event.invoice_url:
                existing.invoice_url = event.invoice_url
            return
        price = await self.db.get(PlanPrice, sub.plan_price_id) if sub.plan_price_id else None
        self.db.add(
            Payment(
                user_id=sub.user_id,
                subscription_id=sub.id,
                plan_price_id=sub.plan_price_id,
                provider="stripe",
                provider_payment_id=event.provider_payment_id,
                amount_minor=event.amount_minor or 0,
                currency=event.currency or (price.currency if price else "USD"),
                status="succeeded" if succeeded else "failed",
                failure_reason=None if succeeded else event.failure_reason,
                invoice_url=event.invoice_url,
                paid_at=event.occurred_at if succeeded else None,
            )
        )
        try:
            await self.db.flush()
        except IntegrityError as exc:  # the same invoice recorded by a parallel delivery
            raise WebhookRetry("the payment was recorded at the same moment by another request") from exc

    async def _refund(self, event: PaymentEvent) -> tuple[str, str | None]:
        """A refund is recorded. It does not remove access: that is a decision for the owner (PAYMENTS.md)."""
        if not event.provider_payment_id:
            return "ignored", None
        payment = (
            await self.db.execute(
                select(Payment)
                .where(Payment.provider == "stripe", Payment.provider_payment_id == event.provider_payment_id)
                .with_for_update()
            )
        ).scalar_one_or_none()
        if payment is None:
            return "no_payment", None
        full = (event.amount_minor or 0) >= payment.amount_minor
        if full:
            payment.status = "refunded"
        AuthRepository(self.db).add_audit(
            action="payment.refunded" if full else "payment.partially_refunded",
            actor_user_id=None,
            entity_type="payment",
            entity_id=str(payment.id),
            meta={"event_id": event.event_id, "amount_minor": event.amount_minor},
        )
        return "refund_recorded", None

    # ---- manual prepaid passes -------------------------------------------------------------------

    async def manual_order(self, user: User, plan_code: str, duration_days: int) -> ManualOrderOut:
        if not self.settings.payments_enabled:
            raise PaymentsUnavailable("Payments are not available yet.")
        if await self._instructions() is None:
            raise PaymentsUnavailable("Manual payments are not available yet.")
        row = (
            await self.db.execute(
                select(PlanPrice, SubscriptionPlan)
                .join(SubscriptionPlan, SubscriptionPlan.id == PlanPrice.plan_id)
                .where(
                    SubscriptionPlan.code == plan_code,
                    SubscriptionPlan.is_active.is_(True),
                    PlanPrice.provider == "manual",
                    PlanPrice.kind == "prepaid_pass",
                    PlanPrice.duration_days == duration_days,
                    PlanPrice.is_active.is_(True),
                )
            )
        ).first()
        if row is None:
            raise NotFound("That pass is not available.", code="price_not_found")
        price, plan = row
        live = await self._live(user.id)
        if live is not None:
            if live.provider != "manual":
                raise Conflict(
                    "You already have a card subscription. Cancel it before buying a pass.",
                    code="already_subscribed",
                )
            if live.plan_id != plan.id:
                raise Conflict(
                    "You already have a pass for a different plan. Buy again when it ends.",
                    code="different_pass_active",
                )
        payment = Payment(
            user_id=user.id,
            plan_price_id=price.id,
            provider="manual",
            amount_minor=price.amount_minor,
            currency=price.currency,
            status="pending",
            manual_reference=new_reference(),
        )
        try:
            async with self.db.begin_nested():
                self.db.add(payment)
                await self.db.flush()
        except IntegrityError as exc:
            raise Conflict(
                "You already have an order waiting. Finish or withdraw it first.", code="order_already_open"
            ) from exc
        await self.db.commit()
        await self.db.refresh(payment)
        return self._order_out(payment, price, plan)

    async def _own_order(self, user: User, payment_id: uuid.UUID) -> Payment:
        payment = (
            await self.db.execute(
                select(Payment)
                .where(Payment.id == payment_id, Payment.user_id == user.id, Payment.provider == "manual")
                .with_for_update()
            )
        ).scalar_one_or_none()
        if payment is None:
            raise NotFound("Order not found.", code="order_not_found")
        return payment

    async def _order_view(self, payment: Payment) -> ManualOrderOut:
        price = await self.db.get(PlanPrice, payment.plan_price_id) if payment.plan_price_id else None
        plan = await self.db.get(SubscriptionPlan, price.plan_id) if price else None
        return self._order_out(payment, price, plan)

    async def manual_submit(self, user: User, payment_id: uuid.UUID, transaction_id: str) -> ManualOrderOut:
        payment = await self._own_order(user, payment_id)
        if payment.status != "pending":
            raise Conflict("This order is not waiting for a transaction ID.", code="order_not_open")
        try:
            # Inside the savepoint: opening one flushes pending changes first, which would escape it.
            async with self.db.begin_nested():
                payment.provider_payment_id = transaction_id
                payment.status = "pending_review"
                await self.db.flush()
        except IntegrityError as exc:
            await self.db.refresh(payment)
            raise Conflict(
                "That transaction ID has already been used. Check it and try again.",
                code="transaction_already_used",
            ) from exc
        await self.db.commit()
        await self.db.refresh(payment)
        return await self._order_view(payment)

    async def manual_withdraw(self, user: User, payment_id: uuid.UUID) -> None:
        payment = await self._own_order(user, payment_id)
        if payment.status != "pending":
            raise Conflict(
                "This order has been sent for review and can only be closed by an administrator.",
                code="order_not_open",
            )
        payment.status = "rejected"
        payment.review_note = "Withdrawn by the learner."
        payment.reviewed_at = self.clock()
        await self.db.commit()

    # ---- manual payments: admin ------------------------------------------------------------------

    def _admin_out(
        self, payment: Payment, email: str | None, plan_code: str | None, duration_days: int | None
    ) -> AdminPaymentOut:
        return AdminPaymentOut(
            id=payment.id,
            user_id=payment.user_id,
            user_email=email,
            provider=payment.provider,
            status=payment.status,
            amount_minor=payment.amount_minor,
            currency=payment.currency,
            plan_code=plan_code,
            duration_days=duration_days,
            reference=payment.manual_reference,
            transaction_id=payment.provider_payment_id if payment.provider == "manual" else None,
            created_at=payment.created_at,
            paid_at=payment.paid_at,
            reviewed_at=payment.reviewed_at,
            review_note=payment.review_note,
        )

    async def admin_list(
        self, *, status: str | None, provider: str | None, limit: int, offset: int
    ) -> tuple[list[AdminPaymentOut], int]:
        conditions = []
        if status:
            conditions.append(Payment.status == status)
        if provider:
            conditions.append(Payment.provider == provider)
        total = (
            await self.db.execute(select(func.count()).select_from(Payment).where(*conditions))
        ).scalar_one()
        rows = (
            await self.db.execute(
                select(Payment, User.email, SubscriptionPlan.code, PlanPrice.duration_days)
                .outerjoin(User, User.id == Payment.user_id)
                .outerjoin(PlanPrice, PlanPrice.id == Payment.plan_price_id)
                .outerjoin(SubscriptionPlan, SubscriptionPlan.id == PlanPrice.plan_id)
                .where(*conditions)
                .order_by(Payment.created_at.desc())
                .limit(limit)
                .offset(offset)
            )
        ).all()
        return [self._admin_out(p, e, c, d) for p, e, c, d in rows], total

    async def admin_webhook_events(self, status: str | None, limit: int = 100) -> list[WebhookEventOut]:
        stmt = select(WebhookEvent).order_by(WebhookEvent.received_at.desc()).limit(limit)
        if status:
            stmt = stmt.where(WebhookEvent.status == status)
        rows = (await self.db.execute(stmt)).scalars().all()
        return [
            WebhookEventOut(
                id=w.id,
                provider=w.provider,
                event_id=w.event_id,
                event_type=w.event_type,
                status=w.status,
                error=w.error,
                received_at=w.received_at,
                processed_at=w.processed_at,
            )
            for w in rows
        ]

    async def _review(self, payment_id: uuid.UUID) -> tuple[Payment, PlanPrice | None]:
        payment = (
            await self.db.execute(
                select(Payment)
                .where(Payment.id == payment_id, Payment.provider == "manual")
                .with_for_update()
            )
        ).scalar_one_or_none()
        if payment is None:
            raise NotFound("Payment not found.", code="payment_not_found")
        price = await self.db.get(PlanPrice, payment.plan_price_id) if payment.plan_price_id else None
        return payment, price

    async def admin_approve(self, admin: User, payment_id: uuid.UUID, ip: str | None) -> AdminPaymentOut:
        """Only a human who has checked the payment arrived does this. It is the one way a pass is granted."""
        payment, price = await self._review(payment_id)
        if payment.status != "pending_review":
            raise Conflict("Only a payment sent for review can be approved.", code="payment_not_reviewable")
        if payment.user_id is None or price is None or price.duration_days is None:
            raise Conflict(
                "This payment cannot be approved: the learner or the pass no longer exists.",
                code="payment_orphaned",
            )
        now = self.clock()
        live = await self._live(payment.user_id, lock=True)
        if live is not None and live.provider != "manual":
            raise Conflict(
                "The learner has a card subscription. Resolve it before approving a pass.",
                code="already_subscribed",
            )
        if live is not None and live.plan_id != price.plan_id:
            raise Conflict(
                "The learner has an active pass for a different plan.", code="different_pass_active"
            )
        if live is None:
            sub = Subscription(
                user_id=payment.user_id,
                plan_id=price.plan_id,
                plan_price_id=price.id,
                provider="manual",
                status="active",
            )
            self.db.add(sub)
        else:
            sub = live
        state = extend_pass(_state(sub) if live is not None else None, price.duration_days, now)
        sub.plan_price_id = price.id
        _write(sub, state)
        await self.db.flush()
        payment.status = "succeeded"
        payment.subscription_id = sub.id
        payment.paid_at = now
        payment.reviewed_by, payment.reviewed_at = admin.id, now
        AuthRepository(self.db).add_audit(
            action="admin.payment_approved",
            actor_user_id=admin.id,
            entity_type="payment",
            entity_id=str(payment.id),
            ip=ip,
            meta={"user_id": str(payment.user_id), "days": price.duration_days},
        )
        await self.db.commit()
        return await self._admin_one(payment.id)

    async def admin_reject(
        self, admin: User, payment_id: uuid.UUID, note: str, ip: str | None
    ) -> AdminPaymentOut:
        payment, _ = await self._review(payment_id)
        if payment.status not in _OPEN_MANUAL:
            raise Conflict("Only an open payment can be rejected.", code="payment_not_reviewable")
        now = self.clock()
        payment.status = "rejected"
        payment.review_note = note
        payment.reviewed_by, payment.reviewed_at = admin.id, now
        AuthRepository(self.db).add_audit(
            action="admin.payment_rejected",
            actor_user_id=admin.id,
            entity_type="payment",
            entity_id=str(payment.id),
            ip=ip,
            meta={"user_id": str(payment.user_id) if payment.user_id else None},
        )
        await self.db.commit()
        return await self._admin_one(payment.id)

    async def _admin_one(self, payment_id: uuid.UUID) -> AdminPaymentOut:
        row = (
            await self.db.execute(
                select(Payment, User.email, SubscriptionPlan.code, PlanPrice.duration_days)
                .outerjoin(User, User.id == Payment.user_id)
                .outerjoin(PlanPrice, PlanPrice.id == Payment.plan_price_id)
                .outerjoin(SubscriptionPlan, SubscriptionPlan.id == PlanPrice.plan_id)
                .where(Payment.id == payment_id)
            )
        ).one()
        return self._admin_out(*row)

    # ---- sweep -----------------------------------------------------------------------------------

    async def sweep(self) -> int:
        """Ends what has run out. Safe to run any number of times, and from several workers at once."""
        now = self.clock()
        due = (
            (
                await self.db.execute(
                    select(Subscription)
                    .where(
                        Subscription.status.in_(("active", "trialing")),
                        Subscription.current_period_end <= now,
                        or_(
                            Subscription.cancel_at_period_end.is_(True),
                            Subscription.auto_renew.is_(False),
                        ),
                    )
                    .order_by(Subscription.current_period_end)
                    .limit(500)
                    .with_for_update(skip_locked=True)
                )
            )
            .scalars()
            .all()
        )
        ended = 0
        for sub in due:
            before = _state(sub)
            after = expire_if_due(before, now)
            if after != before:
                _write(sub, after)
                ended += 1
        await self.db.commit()
        return ended
