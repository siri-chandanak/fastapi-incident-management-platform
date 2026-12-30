from typing import BinaryIO, Protocol

from incident_platform.core.uploads import (
    ValidatedScreenshot,
)


class AttachmentStorage(Protocol):
    async def prepare(
        self,
        file: BinaryIO,
        filename: str | None,
        content_type: str | None,
    ) -> ValidatedScreenshot: ...

    async def write(
        self,
        object_key: str,
        data: bytes,
        content_type: str,
    ) -> None: ...

    async def read(
        self,
        object_key: str,
    ) -> bytes: ...

    async def delete(
        self,
        object_key: str,
    ) -> None: ...

    async def aclose(self) -> None: ...
