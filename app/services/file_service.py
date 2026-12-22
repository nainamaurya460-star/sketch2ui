import io
import re
import uuid
import logging
from pathlib import Path
from typing import Tuple, Optional
import cv2
import numpy as np
from PIL import Image, ImageFile
from fastapi import HTTPException, status

logger = logging.getLogger(__name__)

# Security & Concurrency Guardrail Thresholds
MAX_FILE_SIZE = 10 * 1024 * 1024  # 10 Megabytes maximum upload size
MAX_IMAGE_PIXELS = 10_000_000     # 10 Megapixels maximum decompression threshold

# Configure Pillow to detect decompression bomb vulnerabilities
Image.MAX_IMAGE_PIXELS = MAX_IMAGE_PIXELS
ImageFile.LOAD_TRUNCATED_IMAGES = False

ALLOWED_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp"}


def sanitize_filename(filename: Optional[str]) -> str:
    """
    Sanitizes raw client filename into a clean, safe alphanumeric slug.
    Prevents directory traversal attacks (../) and illegal OS symbols.
    """
    if not filename or not filename.strip():
        return f"sketch_{uuid.uuid4().hex[:8]}.png"

    # Extract base name to defeat traversal
    clean_base = Path(filename).name.strip()
    path_obj = Path(clean_base)
    stem = path_obj.stem
    ext = path_obj.suffix.lower()

    if ext not in ALLOWED_EXTENSIONS:
        ext = ".png"

    # Replace all non-alphanumeric characters with underscores
    sanitized_stem = re.sub(r"[^a-zA-Z0-9_\-]", "_", stem)
    sanitized_stem = re.sub(r"_+", "_", sanitized_stem).strip("_")

    if not sanitized_stem:
        sanitized_stem = f"sketch_{uuid.uuid4().hex[:8]}"

    return f"{sanitized_stem}{ext}"


def validate_magic_bytes(contents: bytes) -> str:
    """
    Inspects leading magic header bytes to verify authentic image payload.
    Supports authentic JPEG, PNG, and WEBP signatures.
    """
    if not contents or len(contents) < 8:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file is empty or too small to be a valid image."
        )

    # 1. PNG Magic Bytes: \x89PNG\r\n\x1a\n
    if contents.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"

    # 2. JPEG Magic Bytes: \xff\xd8\xff
    if contents.startswith(b"\xff\xd8\xff"):
        return "jpeg"

    # 3. WEBP Magic Bytes: RIFF....WEBP
    if len(contents) >= 12 and contents[:4] == b"RIFF" and contents[8:12] == b"WEBP":
        return "webp"

    raise HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
        detail="Invalid file signature: magic bytes do not match supported image formats (JPEG, PNG, WEBP)."
    )


def validate_image_safety(contents: bytes) -> Tuple[int, int]:
    """
    Validates image payload against decompression bombs, excessive resolutions,
    and corrupt byte streams via Pillow.
    """
    try:
        with Image.open(io.BytesIO(contents)) as pil_img:
            width, height = pil_img.size
            total_pixels = width * height

            if total_pixels > MAX_IMAGE_PIXELS:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Decompression bomb protection: image resolution ({width}x{height} = {total_pixels} pixels) "
                           f"exceeds maximum allowed threshold of {MAX_IMAGE_PIXELS} pixels."
                )

            # Pillow verify checks structural image integrity
            pil_img.verify()
            return width, height

    except Image.DecompressionBombError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Decompression bomb detected: image exceeds maximum pixel threshold of {MAX_IMAGE_PIXELS}."
        )
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid or corrupt image content: {str(exc)}"
        )


def validate_and_sanitize_upload(file_bytes: bytes, filename: Optional[str] = None) -> Tuple[bytes, str, np.ndarray]:
    """
    Comprehensive upload gatekeeper enforcing:
      1. Max file payload size (10MB).
      2. Authentic binary magic byte verification.
      3. Pillow decompression bomb & resolution guardrails.
      4. Safe alphanumeric filename sanitization.
      5. Reliable OpenCV BGR array decoding.
    """
    # 1. Enforce payload size limit (HTTP 413)
    if len(file_bytes) > MAX_FILE_SIZE:
        raise HTTPException(
            status_code=413,
            detail=f"Uploaded file size ({len(file_bytes)} bytes) exceeds the maximum allowed limit of 10MB."
        )

    # 2. Magic byte validation
    validate_magic_bytes(file_bytes)

    # 3. Decompression bomb & Pillow safety verification
    validate_image_safety(file_bytes)

    # 4. Filename sanitization
    safe_filename = sanitize_filename(filename)

    # 5. Decode into OpenCV image
    nparr = np.frombuffer(file_bytes, np.uint8)
    image = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
    if image is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Failed to decode image with OpenCV engine."
        )

    return file_bytes, safe_filename, image


def clean_error_response(exc: Exception, context: str = "Vision inference") -> HTTPException:
    """
    Strips internal Python stack trace from client responses, logs full traceback
    with a tracking UUID, and returns a clean, sanitized HTTP exception.
    """
    if isinstance(exc, HTTPException):
        return exc

    error_id = str(uuid.uuid4())
    logger.error(f"[Ref: {error_id}] {context} encountered an unhandled error: {exc}", exc_info=True)
    return HTTPException(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        detail=f"{context} failed unexpectedly. Error Reference ID: {error_id}"
    )


# Backward-compatible helper methods
def load_image_from_disk(image_path: str) -> np.ndarray:
    """
    Loads an image safely from a file path (Handles Windows path issues).
    """
    path_obj = Path(image_path).resolve()
    if not path_obj.is_file():
        raise FileNotFoundError(f"File not found: {path_obj}")

    image = cv2.imread(str(path_obj))
    if image is None:
        image = cv2.imdecode(np.fromfile(str(path_obj), dtype=np.uint8), cv2.IMREAD_COLOR)

    if image is None:
        raise ValueError(f"Corrupt or unreadable image file: {path_obj}")
    return image


def read_uploaded_file(file_bytes: bytes) -> np.ndarray:
    """
    Converts uploaded byte stream into OpenCV image format.
    """
    nparr = np.frombuffer(file_bytes, np.uint8)
    image = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
    return image
