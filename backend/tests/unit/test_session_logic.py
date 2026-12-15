from datetime import UTC, datetime, timedelta

from app.core.session_logic import RefreshOutcome, RefreshTokenState, evaluate_refresh

NOW = datetime(2026, 12, 15, 12, 0, tzinfo=UTC)


def state(
    revoked_at: datetime | None = None,
    revoked_reason: str | None = None,
    expires_at: datetime = NOW + timedelta(days=1),
) -> RefreshTokenState:
    return RefreshTokenState(revoked_at, revoked_reason, expires_at)


def test_unknown_token_is_invalid():
    assert evaluate_refresh(None, NOW) is RefreshOutcome.INVALID


def test_valid_token_ok():
    assert evaluate_refresh(state(), NOW) is RefreshOutcome.OK


def test_expired_token():
    assert evaluate_refresh(state(expires_at=NOW), NOW) is RefreshOutcome.EXPIRED
    assert evaluate_refresh(state(expires_at=NOW - timedelta(seconds=1)), NOW) is RefreshOutcome.EXPIRED


def test_rotated_token_reused_after_grace_means_theft():
    s = state(revoked_at=NOW - timedelta(minutes=5), revoked_reason="rotated")
    assert evaluate_refresh(s, NOW) is RefreshOutcome.REUSED


def test_rotated_token_inside_grace_is_a_race_not_theft():
    s = state(revoked_at=NOW - timedelta(seconds=3), revoked_reason="rotated")
    assert evaluate_refresh(s, NOW) is RefreshOutcome.RACE


def test_grace_boundary_is_inclusive():
    s = state(revoked_at=NOW - timedelta(seconds=10), revoked_reason="rotated")
    assert evaluate_refresh(s, NOW) is RefreshOutcome.RACE
    s = state(revoked_at=NOW - timedelta(seconds=11), revoked_reason="rotated")
    assert evaluate_refresh(s, NOW) is RefreshOutcome.REUSED


def test_logout_or_password_reset_revocation_is_not_reuse():
    for reason in ("logout", "password_reset", "admin"):
        s = state(revoked_at=NOW - timedelta(days=2), revoked_reason=reason)
        assert evaluate_refresh(s, NOW) is RefreshOutcome.REVOKED
