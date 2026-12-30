from dataclasses import dataclass, field
from io import BytesIO
from typing import BinaryIO

from PIL import Image, UnidentifiedImageError

from incident_platform.core.exceptions import AppError

MAX_FILE_SIZE = 10 * 1024 * 1024
MAX_IMAGE_PIXELS = 12_000_000

SUPPORTED_FORMATS = {
    "PNG": ("image/png", ".png"),
    "JPEG": ("image/jpeg", ".jpg"),
    "WEBP": ("image/webp", ".webp"),
}


@dataclass(frozen=True, slots=True)
class ValidatedScreenshot:
    filename: str
    content_type: str
    extension: str
    data: bytes = field(repr=False)

    @property
    def size_bytes(self) -> int:
        return len(self.data)


def upload_error(
    message: str,
    *,
    code: str = "INVALID_ATTACHMENT",
    status_code: int = 400,
) -> AppError:

    return AppError(
        message=message,
        code=code,
        status_code=status_code,
    )


def validate_screenshot(
    file: BinaryIO,
    filename: str | None,
    declared_content_type: str | None,
) -> ValidatedScreenshot:

    safe_filename = (filename or "screenshot").replace("\\", "/").rsplit("/", 1)[-1]

    safe_filename = "".join(
        character for character in safe_filename if character.isprintable()
    ).strip()

    safe_filename = safe_filename[:255] or "screenshot"

    file.seek(0)

    data = file.read(MAX_FILE_SIZE + 1)

    if not data:
        raise upload_error("Attachment is empty")

    if len(data) > MAX_FILE_SIZE:
        raise upload_error(
            "Attachment exceeds the 10 MiB limit",
            code="ATTACHMENT_TOO_LARGE",
            status_code=413,
        )

    declared_type = (declared_content_type or "").lower()

    if declared_type not in {value[0] for value in SUPPORTED_FORMATS.values()}:
        raise upload_error(
            "Unsupported attachment content type",
            code="UNSUPPORTED_MEDIA_TYPE",
            status_code=415,
        )

    try:
        with Image.open(
            BytesIO(data),
            formats=list(SUPPORTED_FORMATS),
        ) as image:
            image_format = image.format

            if image_format not in SUPPORTED_FORMATS:
                raise upload_error(
                    "Unsupported image format",
                    status_code=415,
                )

            if image.width * image.height > MAX_IMAGE_PIXELS:
                raise upload_error(
                    "Image resolution exceeds the limit",
                    status_code=413,
                )

            if getattr(image, "n_frames", 1) != 1:
                raise upload_error("Animated images are not supported")

            image.verify()

        content_type, extension = SUPPORTED_FORMATS[image_format]

        if declared_type != content_type:
            raise upload_error(
                "Declared content type does not match the actual image format",
                status_code=415,
            )

        # Reopen and decode the verified image.
        with Image.open(
            BytesIO(data),
            formats=[image_format],
        ) as image:
            image.load()

            mode = "RGB" if image_format == "JPEG" else "RGBA"

            normalized = image.convert(mode)

            try:
                # Remove inherited metadata.
                normalized.info.clear()

                output = BytesIO()

                normalized.save(
                    output,
                    format=image_format,
                )

                validated_data = output.getvalue()

            finally:
                normalized.close()

    except (
        UnidentifiedImageError,
        Image.DecompressionBombError,
        Image.DecompressionBombWarning,
        OSError,
        ValueError,
    ) as exc:
        raise upload_error("Invalid or corrupted image") from exc

    if len(validated_data) > MAX_FILE_SIZE:
        raise upload_error(
            "Normalized image exceeds the 10 MiB limit",
            code="ATTACHMENT_TOO_LARGE",
            status_code=413,
        )

    return ValidatedScreenshot(
        filename=safe_filename,
        content_type=content_type,
        extension=extension,
        data=validated_data,
    )
