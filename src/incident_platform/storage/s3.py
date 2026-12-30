from typing import BinaryIO

import boto3
from anyio import CapacityLimiter, to_thread
from botocore.config import Config
from botocore.exceptions import (
    BotoCoreError,
    ClientError,
)

from incident_platform.config import AttachmentSettings
from incident_platform.core.exceptions import AppError
from incident_platform.core.uploads import (
    MAX_FILE_SIZE,
    ValidatedScreenshot,
    validate_screenshot,
)


class S3AttachmentStorage:
    def __init__(self, settings: AttachmentSettings) -> None:
        self._bucket = settings.s3_bucket
        self._limiter = CapacityLimiter(2)

        access_key = settings.s3_access_key_id
        secret_key = settings.s3_secret_access_key

        if (access_key is None) != (secret_key is None):
            raise ValueError("Both S3 credentials must be supplied together")

        self._client = boto3.client(
            "s3",
            region_name=settings.s3_region,
            endpoint_url=settings.s3_endpoint_url,
            aws_access_key_id=(access_key.get_secret_value() if access_key is not None else None),
            aws_secret_access_key=(
                secret_key.get_secret_value() if secret_key is not None else None
            ),
            config=Config(
                connect_timeout=5,
                read_timeout=15,
                max_pool_connections=10,
                retries={
                    "mode": "standard",
                    "total_max_attempts": 3,
                },
                s3={"addressing_style": ("path" if settings.s3_endpoint_url else "auto")},
            ),
        )

    @staticmethod
    def _storage_error() -> AppError:
        return AppError(
            message="Attachment storage unavailable",
            code="ATTACHMENT_STORAGE_ERROR",
            status_code=503,
        )

    async def prepare(
        self,
        file: BinaryIO,
        filename: str | None,
        content_type: str | None,
    ) -> ValidatedScreenshot:

        return await to_thread.run_sync(
            validate_screenshot,
            file,
            filename,
            content_type,
            limiter=self._limiter,
        )

    def _write(
        self,
        object_key: str,
        data: bytes,
        content_type: str,
    ) -> None:

        self._client.put_object(
            Bucket=self._bucket,
            Key=object_key,
            Body=data,
            ContentType=content_type,
        )

    async def write(
        self,
        object_key: str,
        data: bytes,
        content_type: str,
    ) -> None:

        try:
            await to_thread.run_sync(
                self._write,
                object_key,
                data,
                content_type,
                limiter=self._limiter,
            )

        except (BotoCoreError, ClientError, OSError) as exc:
            raise self._storage_error() from exc

    def _read(self, object_key: str) -> bytes:

        response = self._client.get_object(
            Bucket=self._bucket,
            Key=object_key,
        )

        body = response["Body"]

        try:
            if response["ContentLength"] > MAX_FILE_SIZE:
                raise self._storage_error()

            data = body.read(MAX_FILE_SIZE + 1)

            if len(data) > MAX_FILE_SIZE:
                raise self._storage_error()

            return data

        finally:
            body.close()

    async def read(self, object_key: str) -> bytes:

        try:
            return await to_thread.run_sync(
                self._read,
                object_key,
                limiter=self._limiter,
            )

        except (BotoCoreError, ClientError, OSError) as exc:
            raise self._storage_error() from exc

    def _delete(self, object_key: str) -> None:

        self._client.delete_object(
            Bucket=self._bucket,
            Key=object_key,
        )

    async def delete(self, object_key: str) -> None:

        try:
            await to_thread.run_sync(
                self._delete,
                object_key,
                limiter=self._limiter,
            )

        except (BotoCoreError, ClientError, OSError) as exc:
            raise self._storage_error() from exc

    async def aclose(self) -> None:
        await to_thread.run_sync(self._client.close)
