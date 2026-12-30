import boto3
import pytest
from moto import mock_aws

from incident_platform.config import AttachmentSettings
from incident_platform.core.exceptions import AppError
from incident_platform.storage.s3 import S3AttachmentStorage

BUCKET = "incident-test-attachments"
KEY = "incidents/example/screenshot.png"


@pytest.fixture
def s3_settings(monkeypatch):

    monkeypatch.setenv(
        "AWS_ACCESS_KEY_ID",
        "testing",
    )

    monkeypatch.setenv(
        "AWS_SECRET_ACCESS_KEY",
        "testing",
    )

    monkeypatch.setenv(
        "AWS_SESSION_TOKEN",
        "testing",
    )

    with mock_aws():
        client = boto3.client(
            "s3",
            region_name="us-east-1",
        )

        client.create_bucket(Bucket=BUCKET)

        try:
            yield AttachmentSettings(
                attachment_backend="s3",
                s3_bucket=BUCKET,
                s3_region="us-east-1",
                s3_endpoint_url=None,
                s3_access_key_id="testing",
                s3_secret_access_key="testing",
            )

        finally:
            client.close()


@pytest.mark.asyncio
async def test_s3_upload_and_download(s3_settings):

    storage = S3AttachmentStorage(s3_settings)

    try:
        await storage.write(
            KEY,
            b"example-image",
            "image/png",
        )

        assert await storage.read(KEY) == b"example-image"

    finally:
        await storage.aclose()


@pytest.mark.asyncio
async def test_s3_delete(s3_settings):

    storage = S3AttachmentStorage(s3_settings)

    try:
        await storage.write(
            KEY,
            b"example-image",
            "image/png",
        )

        await storage.delete(KEY)

        with pytest.raises(AppError) as exc:
            await storage.read(KEY)

        assert exc.value.status_code == 503

    finally:
        await storage.aclose()


@pytest.mark.asyncio
async def test_missing_s3_object(s3_settings):

    storage = S3AttachmentStorage(s3_settings)

    try:
        with pytest.raises(AppError) as exc:
            await storage.read("missing.png")

        assert exc.value.code == ("ATTACHMENT_STORAGE_ERROR")

    finally:
        await storage.aclose()


@pytest.mark.asyncio
async def test_s3_storage_failure(s3_settings):

    settings = s3_settings.model_copy(update={"s3_bucket": "nonexistent-test-bucket"})

    storage = S3AttachmentStorage(settings)

    try:
        with pytest.raises(AppError) as exc:
            await storage.write(
                KEY,
                b"example-image",
                "image/png",
            )

        assert exc.value.status_code == 503

    finally:
        await storage.aclose()
