"""S3-compatible storage (AWS S3, Cloudflare R2, Backblaze B2, MinIO) through boto3.

Written from boto3's documented API and not run against a real bucket. boto3 is synchronous, so each
call runs in a worker thread. Objects are written with server-side encryption requested, and the bucket
must be private: downloads go through presigned URLs that expire in minutes, issued only after the API
has checked ownership.
"""

import asyncio
from collections.abc import Callable
from typing import Any, TypeVar

from app.storage.interfaces import StorageError

T = TypeVar("T")


class S3Storage:
    name = "s3"

    def __init__(self, client: Any, bucket: str) -> None:
        self._client, self._bucket = client, bucket

    async def put(self, key: str, data: bytes, content_type: str) -> None:
        def call() -> None:
            self._client.put_object(
                Bucket=self._bucket,
                Key=key,
                Body=data,
                ContentType=content_type,
                ServerSideEncryption="AES256",
            )

        await self._run(call, "upload")

    async def get(self, key: str) -> bytes:
        def call() -> bytes:
            body: bytes = self._client.get_object(Bucket=self._bucket, Key=key)["Body"].read()
            return body

        return await self._run(call, "download")

    async def delete(self, key: str) -> None:
        await self._run(lambda: self._client.delete_object(Bucket=self._bucket, Key=key), "delete")

    async def presigned_url(self, key: str, expires_seconds: int) -> str | None:
        def call() -> str:
            url: str = self._client.generate_presigned_url(
                "get_object", Params={"Bucket": self._bucket, "Key": key}, ExpiresIn=expires_seconds
            )
            return url

        return await self._run(call, "sign")

    @staticmethod
    async def _run(call: Callable[[], T], action: str) -> T:
        try:
            return await asyncio.to_thread(call)
        except Exception as exc:  # boto3 raises many types. All become one that callers handle.
            raise StorageError(f"storage {action} failed ({type(exc).__name__})") from exc
