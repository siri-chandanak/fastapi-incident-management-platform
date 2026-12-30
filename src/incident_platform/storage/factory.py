from incident_platform.config import AttachmentSettings
from incident_platform.storage.base import AttachmentStorage
from incident_platform.storage.local import LocalAttachmentStorage
from incident_platform.storage.s3 import S3AttachmentStorage


def create_attachment_storage(
    settings: AttachmentSettings,
) -> AttachmentStorage:

    if settings.attachment_backend == "s3":
        return S3AttachmentStorage(settings)

    return LocalAttachmentStorage(settings.attachment_directory)
