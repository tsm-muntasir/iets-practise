"""Build the configured recording storage."""

import logging
from pathlib import Path

from app.core.config import Settings
from app.storage.interfaces import ObjectStorage
from app.storage.local import LocalStorage

log = logging.getLogger(__name__)


def build_storage(settings: Settings) -> ObjectStorage | None:
    """None when the chosen backend is missing settings, so features that need it say so."""
    if settings.storage_backend == "s3":
        if not settings.s3_bucket:
            return None
        import boto3  # imported here so the API starts without boto3 when S3 is not used
        from botocore.config import Config

        from app.storage.s3 import S3Storage

        client = boto3.client(
            "s3",
            region_name=settings.s3_region,
            endpoint_url=settings.s3_endpoint_url,
            aws_access_key_id=settings.s3_access_key_id.get_secret_value()
            if settings.s3_access_key_id
            else None,
            aws_secret_access_key=(
                settings.s3_secret_access_key.get_secret_value() if settings.s3_secret_access_key else None
            ),
            config=Config(
                signature_version="s3v4",  # the default for presigned URLs is an older scheme
                retries={"max_attempts": 3, "mode": "standard"},
                connect_timeout=5,
                read_timeout=30,
            ),
        )
        return S3Storage(client, settings.s3_bucket)
    if settings.is_production_like:
        log.warning(
            "recordings are on local disk. This suits one server only, and the folder must be backed up",
            extra={"path": str(Path(settings.storage_local_dir).resolve())},
        )
    return LocalStorage(settings.storage_local_dir)
