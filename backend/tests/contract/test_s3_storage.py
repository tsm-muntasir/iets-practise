import io

import pytest

boto3 = pytest.importorskip("boto3")

from botocore.config import Config  # noqa: E402
from botocore.exceptions import ClientError  # noqa: E402
from botocore.response import StreamingBody  # noqa: E402
from botocore.stub import Stubber  # noqa: E402

from app.storage.interfaces import StorageError  # noqa: E402
from app.storage.s3 import S3Storage  # noqa: E402


def make():
    client = boto3.client(
        "s3",
        region_name="us-east-1",
        aws_access_key_id="test",
        aws_secret_access_key="test",
        config=Config(signature_version="s3v4"),
    )
    return S3Storage(client, "bucket"), Stubber(client)


async def test_put_asks_for_server_side_encryption_and_the_given_content_type():
    storage, stub = make()
    stub.add_response(
        "put_object",
        {},
        {
            "Bucket": "bucket",
            "Key": "k",
            "Body": b"data",
            "ContentType": "audio/wav",
            "ServerSideEncryption": "AES256",
        },
    )
    with stub:
        await storage.put("k", b"data", "audio/wav")
        stub.assert_no_pending_responses()


async def test_get_returns_the_bytes():
    storage, stub = make()
    stub.add_response(
        "get_object", {"Body": StreamingBody(io.BytesIO(b"hello"), 5)}, {"Bucket": "bucket", "Key": "k"}
    )
    with stub:
        assert await storage.get("k") == b"hello"


async def test_delete_is_repeatable():
    storage, stub = make()
    stub.add_response("delete_object", {}, {"Bucket": "bucket", "Key": "k"})
    stub.add_response("delete_object", {}, {"Bucket": "bucket", "Key": "k"})
    with stub:
        await storage.delete("k")
        await storage.delete("k")


async def test_vendor_errors_become_storage_errors_without_the_vendor_message():
    storage, stub = make()
    stub.add_client_error("get_object", service_error_code="AccessDenied", service_message="secret detail")
    with stub, pytest.raises(StorageError) as caught:
        await storage.get("k")
    assert "secret detail" not in str(caught.value)
    assert isinstance(caught.value.__cause__, ClientError)


async def test_a_presigned_url_is_time_limited_and_signed():
    storage, _ = make()
    url = await storage.presigned_url("users/u/recordings/r.webm", 300)
    assert (
        url is not None
        and url.startswith("https://")
        and "X-Amz-Signature" in url
        and "X-Amz-Expires=300" in url
    )
