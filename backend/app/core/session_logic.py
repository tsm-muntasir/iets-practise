"""Refresh-token rotation decisions as a pure function. Standard library only.

Rules
- A refresh token is single use. Using it rotates it: the old row is revoked with reason
  "rotated" and a new row in the same family is issued.
- Presenting an already-rotated token again is treated as theft and revokes the whole
  family, except inside a short grace window that covers two browser tabs refreshing at
  the same moment. In that window the second request is refused without revoking, and
  the client simply retries with the cookie the first request set.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum


class RefreshOutcome(StrEnum):
    OK = "ok"
    INVALID = "invalid"  # unknown token
    EXPIRED = "expired"
    REUSED = "reused"  # revoke the whole family
    RACE = "race"  # concurrent refresh, refuse without revoking
    REVOKED = "revoked"  # revoked for another reason (logout, password reset)


@dataclass(frozen=True)
class RefreshTokenState:
    revoked_at: datetime | None
    revoked_reason: str | None
    expires_at: datetime


ROTATION_GRACE = timedelta(seconds=10)


def evaluate_refresh(
    state: RefreshTokenState | None,
    now: datetime,
    grace: timedelta = ROTATION_GRACE,
) -> RefreshOutcome:
    if state is None:
        return RefreshOutcome.INVALID
    if state.revoked_at is not None:
        if state.revoked_reason == "rotated":
            if now - state.revoked_at <= grace:
                return RefreshOutcome.RACE
            return RefreshOutcome.REUSED
        return RefreshOutcome.REVOKED
    if state.expires_at <= now:
        return RefreshOutcome.EXPIRED
    return RefreshOutcome.OK
