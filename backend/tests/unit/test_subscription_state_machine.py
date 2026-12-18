from datetime import UTC, datetime, timedelta

import pytest

from app.core.subscription import SubState, apply_event, expire_if_due, extend_pass
from app.payments.interfaces import PaymentEvent
from app.payments.interfaces import PaymentEventType as T

NOW = datetime(2026, 12, 17, 12, 0, tzinfo=UTC)
MONTH = timedelta(days=30)


def ev(kind: T, minutes: int = 0, **over) -> PaymentEvent:
    base = {
        "provider": "stripe",
        "event_id": f"e{minutes}{kind}",
        "type": kind,
        "occurred_at": NOW + timedelta(minutes=minutes),
    }
    return PaymentEvent(**{**base, **over})


def active(**over) -> SubState:
    base = {"status": "active", "period_start": NOW - MONTH, "period_end": NOW + MONTH, "last_event_at": NOW}
    return SubState(**{**base, **over})


# ---- beginning ---------------------------------------------------------------------------------
def test_a_paid_checkout_starts_an_active_subscription():
    s = apply_event(None, ev(T.CHECKOUT_COMPLETED, provider_status="paid", period_end=NOW + MONTH), NOW)
    assert s is not None and s.status == "active" and s.period_end == NOW + MONTH and s.auto_renew


def test_a_checkout_that_is_not_paid_yet_is_incomplete_and_grants_nothing():
    s = apply_event(None, ev(T.CHECKOUT_COMPLETED, provider_status="unpaid"), NOW)
    assert s is not None and s.status == "incomplete"


def test_a_payment_alone_can_start_a_subscription_when_its_checkout_event_was_lost():
    assert apply_event(None, ev(T.PAYMENT_SUCCEEDED, period_end=NOW + MONTH), NOW).status == "active"  # type: ignore[union-attr]


def test_events_that_cannot_start_anything_do_not():
    for kind in (T.PAYMENT_FAILED, T.SUBSCRIPTION_CANCELED, T.REFUNDED, T.DISPUTE_OPENED):
        assert apply_event(None, ev(kind), NOW) is None
    assert apply_event(None, ev(T.SUBSCRIPTION_UPDATED, provider_status="canceled"), NOW) is None


def test_an_incomplete_subscription_becomes_active_when_the_payment_arrives():
    s = apply_event(
        SubState("incomplete", last_event_at=NOW), ev(T.PAYMENT_SUCCEEDED, 1, period_end=NOW + MONTH), NOW
    )
    assert s is not None and s.status == "active"


# ---- renewal, failure and grace --------------------------------------------------------------------
def test_renewal_moves_the_period_end_forward_and_keeps_the_plan_active():
    s = apply_event(
        active(), ev(T.PAYMENT_SUCCEEDED, 5, period_start=NOW + MONTH, period_end=NOW + 2 * MONTH), NOW
    )
    assert s is not None and s.period_end == NOW + 2 * MONTH and s.period_start == NOW + MONTH


def test_a_failed_payment_starts_the_grace_period():
    s = apply_event(active(), ev(T.PAYMENT_FAILED, 5), NOW + timedelta(minutes=5))
    assert s is not None and s.status == "past_due"
    assert s.grace_until == NOW + timedelta(minutes=5) + timedelta(days=5)


def test_a_second_failure_does_not_extend_the_grace_period():
    first = apply_event(active(), ev(T.PAYMENT_FAILED, 5), NOW)
    second = apply_event(first, ev(T.PAYMENT_FAILED, 60), NOW + timedelta(days=2))
    assert second is not None and second.grace_until == first.grace_until  # type: ignore[union-attr]


def test_paying_during_the_grace_period_restores_the_plan():
    failed = apply_event(active(), ev(T.PAYMENT_FAILED, 5), NOW)
    paid = apply_event(
        failed, ev(T.PAYMENT_SUCCEEDED, 600, period_end=NOW + 2 * MONTH), NOW + timedelta(days=1)
    )
    assert paid is not None and paid.status == "active" and paid.grace_until is None


def test_the_sweep_leaves_a_past_due_record_alone_so_a_late_payment_still_restores_it():
    failed = apply_event(active(), ev(T.PAYMENT_FAILED, 5), NOW)
    assert failed is not None
    late = NOW + timedelta(days=9)
    assert expire_if_due(failed, late).status == "past_due"
    paid = apply_event(failed, ev(T.PAYMENT_SUCCEEDED, 60 * 24 * 9, period_end=late + MONTH), late)
    assert paid is not None and paid.status == "active" and paid.grace_until is None


def test_the_grace_length_is_configurable():
    s = apply_event(active(), ev(T.PAYMENT_FAILED, 5), NOW, grace_days=2)
    assert s is not None and s.grace_until == NOW + timedelta(days=2)


# ---- cancelling -----------------------------------------------------------------------------------
def test_cancelling_at_period_end_keeps_access_until_then_and_the_sweep_ends_it():
    s = apply_event(
        active(), ev(T.SUBSCRIPTION_UPDATED, 5, provider_status="active", cancel_at_period_end=True), NOW
    )
    assert s is not None and s.status == "active" and s.cancel_at_period_end
    assert expire_if_due(s, NOW + MONTH - timedelta(hours=1)).status == "active"
    assert expire_if_due(s, NOW + MONTH + timedelta(hours=1)).status == "expired"


def test_the_gateway_deleting_the_subscription_ends_it_at_once():
    s = apply_event(active(), ev(T.SUBSCRIPTION_CANCELED, 5), NOW)
    assert s is not None and s.status == "expired" and s.canceled_at == NOW and not s.auto_renew


def test_a_resumed_subscription_clears_the_pending_cancellation():
    pending = active(cancel_at_period_end=True)
    s = apply_event(
        pending, ev(T.SUBSCRIPTION_UPDATED, 5, provider_status="active", cancel_at_period_end=False), NOW
    )
    assert s is not None and not s.cancel_at_period_end


def test_an_update_that_says_nothing_about_cancelling_leaves_it_as_it_was():
    s = apply_event(
        active(cancel_at_period_end=True), ev(T.SUBSCRIPTION_UPDATED, 5, provider_status="active"), NOW
    )
    assert s is not None and s.cancel_at_period_end


def test_an_ended_subscription_is_not_revived_by_a_late_event():
    gone = SubState("expired", last_event_at=NOW)
    for kind in (T.PAYMENT_SUCCEEDED, T.SUBSCRIPTION_UPDATED, T.CHECKOUT_COMPLETED):
        assert apply_event(gone, ev(kind, 10, provider_status="active", period_end=NOW + MONTH), NOW) == gone


# ---- events out of order ------------------------------------------------------------------------------
def test_a_late_event_for_an_old_period_cannot_shorten_what_was_paid_for():
    s = apply_event(active(), ev(T.PAYMENT_SUCCEEDED, -60, period_end=NOW + timedelta(days=1)), NOW)
    assert s is not None and s.period_end == NOW + MONTH


def test_an_older_failure_does_not_undo_a_newer_payment():
    s = apply_event(
        active(last_event_at=NOW + timedelta(minutes=30)),
        ev(T.PAYMENT_FAILED, 10),
        NOW + timedelta(minutes=40),
    )
    assert s is not None and s.status == "active"


def test_an_older_update_does_not_change_the_status_but_does_not_lose_the_period_either():
    state = active(last_event_at=NOW + timedelta(minutes=30), cancel_at_period_end=False)
    s = apply_event(
        state,
        ev(
            T.SUBSCRIPTION_UPDATED,
            10,
            provider_status="past_due",
            cancel_at_period_end=True,
            period_end=NOW + 2 * MONTH,
        ),
        NOW,
    )
    assert (
        s is not None
        and s.status == "active"
        and not s.cancel_at_period_end
        and s.period_end == NOW + 2 * MONTH
    )


def test_the_same_event_applied_twice_gives_the_same_state():
    event = ev(T.PAYMENT_SUCCEEDED, 5, period_end=NOW + 2 * MONTH)
    once = apply_event(active(), event, NOW)
    assert apply_event(once, event, NOW) == once


def test_refunds_and_disputes_change_nothing_about_access():
    state = active()
    assert (
        apply_event(state, ev(T.REFUNDED, 5), NOW) == state
        and apply_event(state, ev(T.DISPUTE_OPENED, 5), NOW) == state
    )


def test_the_gateways_status_words_map_to_ours():
    for word, expected in (
        ("trialing", "trialing"),
        ("past_due", "past_due"),
        ("unpaid", "past_due"),
        ("incomplete", "incomplete"),
        ("canceled", "expired"),
    ):
        s = apply_event(active(), ev(T.SUBSCRIPTION_UPDATED, 5, provider_status=word), NOW)
        assert s is not None and s.status == expected, word


# ---- prepaid passes ----------------------------------------------------------------------------------------
def test_a_first_pass_starts_now_and_never_renews():
    s = extend_pass(None, 30, NOW)
    assert (s.status, s.period_start, s.period_end, s.auto_renew) == (
        "active",
        NOW,
        NOW + timedelta(days=30),
        False,
    )


def test_buying_again_while_a_pass_runs_adds_the_days_to_its_end():
    first = extend_pass(None, 30, NOW)
    second = extend_pass(first, 90, NOW + timedelta(days=10))
    assert second.period_end == NOW + timedelta(days=120) and second.period_start == NOW


def test_buying_after_a_pass_ended_starts_a_fresh_one():
    old = SubState("expired", period_end=NOW - timedelta(days=3), auto_renew=False)
    s = extend_pass(old, 30, NOW)
    assert s.period_start == NOW and s.period_end == NOW + timedelta(days=30)


def test_a_pass_ends_by_itself_at_its_end_date():
    s = extend_pass(None, 30, NOW)
    assert expire_if_due(s, NOW + timedelta(days=29)).status == "active"
    assert expire_if_due(s, NOW + timedelta(days=30)).status == "expired"


def test_a_pass_must_last_at_least_a_day():
    with pytest.raises(ValueError):
        extend_pass(None, 0, NOW)


def test_a_recurring_subscription_past_its_end_is_left_for_the_gateway_to_renew_or_delete():
    stale = active(period_end=NOW - timedelta(hours=1))
    assert expire_if_due(stale, NOW).status == "active"
