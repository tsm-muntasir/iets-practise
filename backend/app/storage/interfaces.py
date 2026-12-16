"""Object storage for recordings. Private by default: nothing is served without an ownership check."""

from typing import Protocol


class StorageError(Exception):
    """Storage could not complete the operation. The message is safe to log, not to show to users."""


class ObjectStorage(Protocol):
    name: str

    async def put(self, key: str, data: bytes, content_type: str) -> None: ...

    async def get(self, key: str) -> bytes: ...

    async def delete(self, key: str) -> None:
        """Deleting a key that does not exist is not an error: deletion must be repeatable."""
        ...

    async def presigned_url(self, key: str, expires_seconds: int) -> str | None:
        """A time-limited download address, or None if this storage cannot make one (the API then streams)."""
        ...


def recording_key(user_id: object, recording_id: object, extension: str) -> str:
    """Random, per-user object key. Nothing from the client's filename is ever used."""
    return f"users/{user_id}/recordings/{recording_id}.{extension}"
