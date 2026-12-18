"""The subscription state machine. Pure Python: a state and an event in, the next state out.

    incomplete -> active -> past_due -> active
                       \\-> (cancel at period end) -> expired
    past_due -> (access stops when the grace period ends; the gateway's events settle the record)
    active (prepaid) -> expired    at the end of the period

Entitlements follow only this state: the status, the plan and the end of the period. Only verified gateway
events, approved manual payments and the expiry sweep change it. A redirect back from checkout never does.

Two protections against events arriving late or twice:
  - The period end only moves forward. A delayed event for an old period cannot shorten what was paid for.
  - A status change from an event older than the last one applied is ignored. (A payment is still recorded.)
"""

from dataclasses import dataclass, replace
from datetime import datetime, timedelta

from app.payments.interfaces import PaymentEvent, PaymentEventType

DEFAULT_GRACE_DAYS = 5
LIVE = ("active", "trialing", "past_due")

# The gateway's own words, mapped to ours.
STRIPE_STATUS = {
    "active": "active",
    "trialing": "trialing",
    "past_due": "past_due",
    "unpaid": "past_due",
    "incomplete": "incomplete",
    "incomplete_expired": "expired",
    "canceled": "expired",
}


@dataclass(frozen=True)
class SubState:
    status: str
    period_start: datetime | None = None
    period_end: datetime | None = None
    cancel_at_period_end: bool = False
    grace_until: datetime | None = None
    canceled_at: datetime | None = None
    auto_renew: bool = True
    last_event_at: datetime | None = None


def _later(a: datetime | None, b: datetime | None) -> datetime | None:
    if a is None:
        return b
    if b is None:
        return a
    return max(a, b)


def _fresh(state: SubState, event: PaymentEvent) -> bool:
    return state.last_event_at is None or event.occurred_at >= state.last_event_at


def new_from_event(event: PaymentEvent, now: datetime) -> SubState | None:
    """A subscription that does not exist yet can only begin with a payment or a checkout."""
    if event.type is PaymentEventType.CHECKOUT_COMPLETED:
        status = "active" if event.provider_status == "paid" else "incomplete"
    elif event.type is PaymentEventType.PAYMENT_SUCCEEDED:
        status = "active"
    elif event.type is PaymentEventType.SUBSCRIPTION_UPDATED:
        status = STRIPE_STATUS.get(event.provider_status or "", "incomplete")
        if status == "expired":
            return None
    else:
        return None
    return SubState(
        status=status,
        period_start=event.period_start,
        period_end=event.period_end,
        cancel_at_period_end=bool(event.cancel_at_period_end),
        auto_renew=True,
        last_event_at=event.occurred_at,
    )


def apply_event(
    state: SubState | None, event: PaymentEvent, now: datetime, grace_days: int = DEFAULT_GRACE_DAYS
) -> SubState | None:
    """The next state. The same state is returned for events that change nothing."""
    if state is None:
        return new_from_event(event, now)
    if state.status == "expired":
        return state  # an ended subscription is not revived by a late event

    t = event.type
    period_end = _later(state.period_end, event.period_end)
    period_start = (
        event.period_start
        if event.period_end and event.period_end >= (state.period_end or event.period_end)
        else state.period_start
    )
    fresh = _fresh(state, event)
    stamp = _later(state.last_event_at, event.occurred_at)

    if t is PaymentEventType.SUBSCRIPTION_CANCELED:
        return replace(
            state, status="expired", canceled_at=now, auto_renew=False, grace_until=None, last_event_at=stamp
        )

    if t in (PaymentEventType.REFUNDED, PaymentEventType.DISPUTE_OPENED):
        return state

    if t in (PaymentEventType.PAYMENT_SUCCEEDED, PaymentEventType.CHECKOUT_COMPLETED):
        paid = t is PaymentEventType.PAYMENT_SUCCEEDED or event.provider_status == "paid"
        if not paid:
            return replace(state, last_event_at=stamp)
        if fresh or state.status == "incomplete":
            return replace(
                state,
                status="active",
                period_start=period_start,
                period_end=period_end,
                grace_until=None,
                last_event_at=stamp,
            )
        return replace(state, period_start=period_start, period_end=period_end)

    if t is PaymentEventType.PAYMENT_FAILED:
        if not fresh or state.status not in ("active", "trialing", "past_due"):
            return state
        grace = (
            state.grace_until
            if state.status == "past_due" and state.grace_until
            else now + timedelta(days=grace_days)
        )
        return replace(state, status="past_due", grace_until=grace, last_event_at=stamp)

    if t is PaymentEventType.SUBSCRIPTION_UPDATED:
        changed = replace(state, period_start=period_start, period_end=period_end)
        if not fresh:
            return changed
        status = STRIPE_STATUS.get(event.provider_status or "", state.status)
        grace_end: datetime | None = state.grace_until
        if status == "past_due" and grace_end is None:
            grace_end = now + timedelta(days=grace_days)
        if status in ("active", "trialing"):
            grace_end = None
        cancel = (
            state.cancel_at_period_end if event.cancel_at_period_end is None else event.cancel_at_period_end
        )
        return replace(
            changed,
            status=status,
            cancel_at_period_end=cancel,
            grace_until=grace_end,
            canceled_at=now if status == "expired" else state.canceled_at,
            last_event_at=stamp,
        )

    return state


def extend_pass(state: SubState | None, days: int, now: datetime) -> SubState:
    """A prepaid pass. Buying again while one is running adds the days to the end of the current period."""
    if days < 1:
        raise ValueError("a pass lasts at least one day")
    running = (
        state is not None and state.status in LIVE and state.period_end is not None and state.period_end > now
    )
    if running and state is not None and state.period_end is not None:
        return replace(
            state, status="active", period_end=state.period_end + timedelta(days=days), grace_until=None
        )
    return SubState(
        status="active",
        period_start=now,
        period_end=now + timedelta(days=days),
        auto_renew=False,
        last_event_at=now,
    )


def expire_if_due(state: SubState, now: datetime) -> SubState:
    """Run by the sweep. Ends what has run out and leaves everything else alone.

    A recurring subscription that is merely past its period end, or past due beyond its grace period, is NOT
    ended here: the gateway may still renew it or collect a retried payment, and a late "paid" event for an
    ended record would be dropped, leaving a learner who paid without access. Access already stops at the
    period end and at the end of the grace period (see PlanService). The gateway's own "deleted" event, or a
    payment, settles the record.
    """
    ends_for_good = state.cancel_at_period_end or not state.auto_renew
    if (
        state.status in ("active", "trialing")
        and ends_for_good
        and state.period_end is not None
        and state.period_end <= now
    ):
        return replace(state, status="expired", auto_renew=False)
    return state
