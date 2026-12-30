import asyncio

from sqlalchemy import select

from incident_platform.config import (
    get_attachment_settings,
    get_settings,
)
from incident_platform.db.session import (
    create_db_engine,
    create_session_factory,
)
from incident_platform.models import Attachment
from incident_platform.storage.local import LocalAttachmentStorage
from incident_platform.storage.s3 import S3AttachmentStorage


async def migrate() -> None:

    settings = get_attachment_settings()

    if settings.attachment_backend != "local":
        raise RuntimeError("Run migration while the local backend is configured")

    engine = create_db_engine(get_settings())
    session_factory = create_session_factory(engine)

    local = LocalAttachmentStorage(settings.attachment_directory)

    s3 = None

    try:
        s3 = S3AttachmentStorage(settings)

        count = 0

        async with session_factory() as session:
            result = await session.stream_scalars(select(Attachment).order_by(Attachment.id))

            async for attachment in result:
                data = await local.read(attachment.object_key)

                if len(data) != attachment.size_bytes:
                    raise RuntimeError(f"Local size mismatch: {attachment.id}")

                await s3.write(
                    attachment.object_key,
                    data,
                    attachment.content_type,
                )

                uploaded = await s3.read(attachment.object_key)

                if uploaded != data:
                    raise RuntimeError(f"Verification failed: {attachment.id}")

                count += 1

        print(f"Verified attachments copied: {count}")

    finally:
        try:
            if s3 is not None:
                await s3.aclose()
        finally:
            await engine.dispose()


if __name__ == "__main__":
    asyncio.run(migrate())
