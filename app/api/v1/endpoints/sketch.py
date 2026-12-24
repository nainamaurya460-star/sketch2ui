import logging
from pathlib import Path
from typing import List, Optional, Union
import cv2
import numpy as np
from fastapi import APIRouter, UploadFile, File, Form, HTTPException, Request, Query, status
from fastapi.responses import StreamingResponse

from app.core.config import is_local_cv_enabled
from app.core.limiter import limiter
from app.core.security_validation import validate_uploaded_sketch, MAX_FILE_SIZE_BYTES
from app.services.file_service import (
    validate_and_sanitize_upload,
    read_uploaded_file,
    clean_error_response
)
from app.services.cv_engine import preprocess_sketch
from app.services.export_service import generate_project_zip, sanitize_project_name
from app.services.job_service import get_job_queue, run_vision_pipeline
from app.services.multimodal_service import (
    get_multimodal_service,
    normalize_theme,
    GeminiConfigurationError,
    GEMINI_CONFIG_ERROR_MSG,
)
from app.schemas.sketch import (
    SketchPredictResponse,
    ExportZipRequest,
    JobCreateResponse,
    JobStatusResponse,
    RefineUiRequest,
    RefineUiResponse,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1/sketch", tags=["Sketch Engine"])

ALLOWED_MIME_TYPES = {
    "image/png",
    "image/jpeg",
    "image/jpg",
    "image/webp"
}

ALLOWED_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp"}


@router.post(
    "/predict",
    response_model=Union[SketchPredictResponse, JobCreateResponse],
    status_code=status.HTTP_200_OK
)
@limiter.limit("10/minute")
async def predict_sketch(
    request: Request,
    file: UploadFile = File(...),
    is_async: bool = Query(False, alias="async"),
    theme_query: Optional[str] = Query(None, alias="theme"),
    theme_form: Optional[str] = Form(None, alias="theme")
):
    """
    End-to-End Prediction Endpoint:
      1. Validates upload size (10MB max), MIME allowlist, magic bytes, and Pillow integrity/dimensions.
      2. If ?async=true: returns an asynchronous job ID for polling.
      3. If ?async=false (default): executes synchronous inference and returns production code.
    """
    active_theme = normalize_theme(theme_form or theme_query)

    try:
        contents = await file.read(MAX_FILE_SIZE_BYTES + 1)
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Failed to read uploaded file: {str(exc)}")

    # Enforce strict MIME, 10MB size, magic bytes, PIL.verify(), and max dimension (8000x8000) guardrails
    validate_uploaded_sketch(contents, file.content_type or "")

    # Sanitize filename, enforce pixel bomb check, and decode with OpenCV
    safe_bytes, safe_filename, _ = validate_and_sanitize_upload(contents, file.filename)

    # Branch 1: Asynchronous Job Enqueue
    if is_async:
        if not get_multimodal_service().is_available() and not is_local_cv_enabled():
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=GEMINI_CONFIG_ERROR_MSG,
            )
        job = get_job_queue().create_job(file_bytes=safe_bytes, filename=safe_filename, theme=active_theme)
        return JobCreateResponse(
            job_id=job["job_id"],
            status=job["status"],
            message="Job queued for asynchronous processing"
        )

    # Branch 2: Instant Synchronous Return
    try:
        result = run_vision_pipeline(file_bytes=safe_bytes, filename=safe_filename, theme=active_theme)
        return result
    except GeminiConfigurationError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        )
    except Exception as exc:
        raise clean_error_response(exc, context="Sketch vision pipeline")


@router.post(
    "/predict-async",
    response_model=JobCreateResponse,
    status_code=status.HTTP_202_ACCEPTED
)
@limiter.limit("10/minute")
async def predict_sketch_async(
    request: Request,
    file: UploadFile = File(...),
    theme_query: Optional[str] = Query(None, alias="theme"),
    theme_form: Optional[str] = Form(None, alias="theme")
):
    """
    Dedicated Asynchronous Inference Dispatcher:
      Validates upload safety guardrails and returns a tracking job ID.
    """
    active_theme = normalize_theme(theme_form or theme_query)

    try:
        contents = await file.read(MAX_FILE_SIZE_BYTES + 1)
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Failed to read uploaded file: {str(exc)}")

    validate_uploaded_sketch(contents, file.content_type or "")
    safe_bytes, safe_filename, _ = validate_and_sanitize_upload(contents, file.filename)
    if not get_multimodal_service().is_available() and not is_local_cv_enabled():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=GEMINI_CONFIG_ERROR_MSG,
        )
    job = get_job_queue().create_job(file_bytes=safe_bytes, filename=safe_filename, theme=active_theme)

    return JobCreateResponse(
        job_id=job["job_id"],
        status=job["status"],
        message="Job accepted for asynchronous inference"
    )


@router.get(
    "/jobs/{job_id}",
    response_model=JobStatusResponse,
    status_code=status.HTTP_200_OK
)
def get_job_status(job_id: str):
    """
    Polls status, execution progress, telemetry, and final result of an inference job.
    """
    job = get_job_queue().get_job(job_id)
    if not job:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Job '{job_id}' not found"
        )
    return job


@router.post("/process")
async def process_sketch(file: UploadFile = File(...)):
    """
    Legacy contour-based process endpoint for backward compatibility.
    """
    if not file.content_type.startswith("image/"):
        raise HTTPException(status_code=400, detail="Invalid file type. Please upload an image.")

    try:
        contents = await file.read()
        image = read_uploaded_file(contents)

        if image is None:
            raise HTTPException(status_code=400, detail="Corrupted or unreadable image file.")

        processed_img = preprocess_sketch(image)

        contours, _ = cv2.findContours(
            processed_img, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE
        )

        components = []
        for idx, cnt in enumerate(contours):
            x, y, w, h = cv2.boundingRect(cnt)
            if w > 20 and h > 20:
                components.append({
                    "id": idx + 1,
                    "x": int(x),
                    "y": int(y),
                    "width": int(w),
                    "height": int(h),
                    "type": "detected_element"
                })

        return {
            "status": "success",
            "filename": file.filename,
            "total_elements": len(components),
            "elements": components
        }

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Pipeline Error: {str(e)}")


@router.post("/export-zip")
@limiter.limit("30/minute")
async def export_project_zip(request: Request, payload: ExportZipRequest):
    """
    In-Memory Project ZIP Export Endpoint:
      1. Validates presence of synthesized JSX code.
      2. Generates complete Vite + React 19 + Tailwind CSS boilerplate in memory.
      3. Streams ZIP directly with Content-Disposition attachment header.
    """
    if not payload.jsx_code or not payload.jsx_code.strip():
        raise HTTPException(status_code=400, detail="jsx_code cannot be empty.")

    sanitized_name = f"sketch2ui_{sanitize_project_name(payload.project_name)}"
    filename = f"{sanitized_name}.zip"

    try:
        zip_buffer = generate_project_zip(
            project_name=payload.project_name or "Synthesized Wireframe",
            jsx_code=payload.jsx_code
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to generate project ZIP: {str(e)}")

    return StreamingResponse(
        zip_buffer,
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Access-Control-Expose-Headers": "Content-Disposition"
        }
    )


@router.post(
    "/refine",
    response_model=RefineUiResponse,
    status_code=status.HTTP_200_OK
)
@limiter.limit("20/minute")
async def refine_sketch_ui(request: Request, payload: RefineUiRequest):
    """
    Iterative AI UI Refinement Endpoint:
      Modifies existing React + Tailwind JSX according to natural-language instructions
      and the selected theme palette.
    """
    if not payload.current_jsx or not payload.current_jsx.strip():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="current_jsx cannot be empty.")
    if not payload.instruction or not payload.instruction.strip():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="instruction cannot be empty.")

    active_theme = normalize_theme(payload.theme)
    multimodal_service = get_multimodal_service()
    try:
        refined_jsx = multimodal_service.refine_ui_code(
            current_jsx=payload.current_jsx,
            instruction=payload.instruction,
            theme=active_theme,
        )
        return RefineUiResponse(jsx_code=refined_jsx)
    except GeminiConfigurationError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    except Exception as exc:
        raise clean_error_response(exc, context="Sketch UI refinement")
