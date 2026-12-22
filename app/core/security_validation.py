import io
from typing import Dict, Any

from fastapi import HTTPException, status
from PIL import Image, ImageFile

# Security Guardrail Constants
MAX_FILE_SIZE_BYTES = 10 * 1024 * 1024  # 10 MB
MAX_IMAGE_DIMENSION = 8000              # Max width or height in pixels

ALLOWED_MIME_TYPES = frozenset({
    "image/png",
    "image/jpeg",
    "image/webp",
})

MIME_TO_FORMAT = {
    "image/png": "PNG",
    "image/jpeg": "JPEG",
    "image/webp": "WEBP",
}

# Reject truncated image streams during verification
ImageFile.LOAD_TRUNCATED_IMAGES = False

# Ensure Pillow has a safe decompression bomb ceiling without loosening a stricter value
if Image.MAX_IMAGE_PIXELS is None or Image.MAX_IMAGE_PIXELS > MAX_IMAGE_DIMENSION * MAX_IMAGE_DIMENSION:
    Image.MAX_IMAGE_PIXELS = MAX_IMAGE_DIMENSION * MAX_IMAGE_DIMENSION


def _detect_magic_format(file_bytes: bytes) -> str:
    """Checks binary magic byte signatures for PNG, JPEG, and WebP."""
    if len(file_bytes) >= 8 and file_bytes.startswith(b"\x89PNG\r\n\x1a\n"):
        return "PNG"
    if len(file_bytes) >= 3 and file_bytes.startswith(b"\xff\xd8\xff"):
        return "JPEG"
    if len(file_bytes) >= 12 and file_bytes[:4] == b"RIFF" and file_bytes[8:12] == b"WEBP":
        return "WEBP"
    raise HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
        detail="Invalid file content: magic bytes do not match PNG, JPEG, or WEBP.",
    )


def validate_uploaded_sketch(file_bytes: bytes, content_type: str) -> Dict[str, Any]:
    """
    Validates an uploaded sketch image against strict security guardrails:
      1. Maximum payload size of 10 MB (HTTP 413).
      2. Non-empty payload check (HTTP 400).
      3. Strict MIME type allowlist: image/png, image/jpeg, image/webp (HTTP 400).
      4. Binary magic byte signature check matching declared MIME type (HTTP 400).
      5. Structural image integrity via PIL.Image.open(...).verify() (HTTP 400).
      6. Decompression bomb & dimension cap (max 8000x8000 px) (HTTP 400).
    """
    if file_bytes is None or len(file_bytes) == 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file is empty.",
        )

    if len(file_bytes) > MAX_FILE_SIZE_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"Uploaded file size exceeds the maximum allowed limit of 10 MB.",
        )

    normalized_mime = (content_type or "").split(";", 1)[0].strip().lower()
    if normalized_mime not in ALLOWED_MIME_TYPES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unsupported MIME type. Only image/png, image/jpeg, and image/webp are allowed.",
        )

    detected_format = _detect_magic_format(file_bytes)
    expected_format = MIME_TO_FORMAT[normalized_mime]
    if detected_format != expected_format:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="File content does not match the declared MIME type.",
        )

    try:
        with Image.open(io.BytesIO(file_bytes)) as img:
            width, height = img.size
            img_format = (img.format or "").upper()

            if width <= 0 or height <= 0:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Invalid image dimensions.",
                )

            if width > MAX_IMAGE_DIMENSION or height > MAX_IMAGE_DIMENSION:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=(
                        f"Image dimensions ({width}x{height}) exceed the maximum "
                        f"allowed limit of {MAX_IMAGE_DIMENSION}x{MAX_IMAGE_DIMENSION}."
                    ),
                )

            if img_format != expected_format:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Decoded image format does not match an allowed image type.",
                )

            img.verify()
    except Image.DecompressionBombError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Image rejected due to decompression bomb protection.",
        )
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or corrupted image file.",
        )

    return {
        "mime_type": normalized_mime,
        "format": detected_format,
        "width": width,
        "height": height,
        "size_bytes": len(file_bytes),
    }
