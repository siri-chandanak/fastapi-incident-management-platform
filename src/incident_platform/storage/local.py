import os
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import BinaryIO

from anyio import CapacityLimiter, to_thread

from incident_platform.core.exceptions import AppError
from incident_platform.core.uploads import (
    MAX_FILE_SIZE,
    ValidatedScreenshot,
    validate_screenshot,
)


class LocalAttachmentStorage:
    def __init__(self, root: Path) -> None:
        self._root = root.resolve()

        self._limiter = CapacityLimiter(2)

    def _resolve(self, object_key: str) -> Path:
        destination = (self._root / object_key).resolve()

        if not destination.is_relative_to(self._root):
            raise AppError(
                message="Invalid attachment path",
                code="ATTACHMENT_STORAGE_ERROR",
                status_code=500,
            )

        return destination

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
    ) -> None:

        destination = self._resolve(object_key)
        destination.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        temporary_path = None

        try:
            with NamedTemporaryFile(
                dir=destination.parent,
                delete=False,
            ) as temporary:
                temporary_path = Path(temporary.name)

                temporary.write(data)

            os.replace(
                temporary_path,
                destination,
            )

        finally:
            if temporary_path is not None:
                temporary_path.unlink(missing_ok=True)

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
                limiter=self._limiter,
            )

        except OSError as exc:
            raise AppError(
                message="Attachment storage unavailable",
                code="ATTACHMENT_STORAGE_ERROR",
                status_code=503,
            ) from exc

    def _delete(self, object_key: str) -> None:
        self._resolve(object_key).unlink(missing_ok=True)

    async def delete(self, object_key: str) -> None:

        await to_thread.run_sync(
            self._delete,
            object_key,
            limiter=self._limiter,
        )

    def _download_path(self, object_key: str) -> Path:
        path = self._resolve(object_key)

        if not path.is_file():
            raise AppError(
                message="Attachment file unavailable",
                code="ATTACHMENT_STORAGE_ERROR",
                status_code=503,
            )

        return path

    async def download_path(
        self,
        object_key: str,
    ) -> Path:

        return await to_thread.run_sync(
            self._download_path,
            object_key,
            limiter=self._limiter,
        )

    def _read(self, object_key: str) -> bytes:
        path = self._download_path(object_key)

        with path.open("rb") as file:
            data = file.read(MAX_FILE_SIZE + 1)

        if len(data) > MAX_FILE_SIZE:
            raise AppError(
                message="Stored attachment exceeds size limit",
                code="ATTACHMENT_STORAGE_ERROR",
                status_code=503,
            )

        return data

    async def read(self, object_key: str) -> bytes:

        try:
            return await to_thread.run_sync(
                self._read,
                object_key,
                limiter=self._limiter,
            )

        except OSError as exc:
            raise AppError(
                message="Attachment storage unavailable",
                code="ATTACHMENT_STORAGE_ERROR",
                status_code=503,
            ) from exc

    async def aclose(self) -> None:
        pass
