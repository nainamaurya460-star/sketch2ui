import logging
import os
import uuid
from fastapi import FastAPI, UploadFile, File, HTTPException, Request
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from slowapi.errors import RateLimitExceeded
import cv2
import numpy as np
from pydantic import BaseModel
from typing import List

logger = logging.getLogger(__name__)

# Services & Schemas Imports
from app.services.cv_engine import preprocess_sketch
from app.services.heuristic_service import process_ui_pipeline
from app.core.limiter import limiter
from app.core.database import init_db
from app.api.v1.endpoints.sketch import router as sketch_router
from app.api.v1.endpoints.health import router as health_router
from app.api.v1.endpoints.auth import router as auth_router
from app.api.v1.endpoints.projects import router as projects_router

app = FastAPI(
    title="ASketch2UI API",
    description="Backend API engine for sketch processing, YOLOv8 vision pipeline, and React UI synthesis",
    version="1.0.0"
)

# Attach Slowapi Rate Limiter to app state
app.state.limiter = limiter

SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "strict-origin-when-cross-origin",
}


@app.exception_handler(RateLimitExceeded)
async def rate_limit_custom_handler(request: Request, exc: RateLimitExceeded):
    response = JSONResponse(
        status_code=429,
        content={
            "detail": "Rate limit exceeded. Please wait before retrying.",
            "error_code": "RATE_LIMITED",
        }
    )
    response.headers["Retry-After"] = "60"
    return response


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    error_reference_id = str(uuid.uuid4())
    logger.exception(
        "[ErrorRef %s] Unhandled exception on %s %s",
        error_reference_id,
        request.method,
        request.url.path,
    )
    return JSONResponse(
        status_code=500,
        content={
            "detail": "An internal error occurred.",
            "error_reference_id": error_reference_id,
        },
        headers=SECURITY_HEADERS,
    )


@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    if request.url.path.startswith("/api") or request.url.path in ("/", "/health"):
        response.headers["X-Frame-Options"] = "DENY"
    return response

# CORS Setup: dynamically read ALLOWED_ORIGINS env var (comma-separated), falling back to local dev origins
raw_allowed_origins = os.getenv("ALLOWED_ORIGINS")
if raw_allowed_origins and raw_allowed_origins.strip():
    allowed_origins = [origin.strip() for origin in raw_allowed_origins.split(",") if origin.strip()]
else:
    allowed_origins = [
        "http://localhost:5173",
        "http://localhost:3000",
    ]

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["Content-Disposition"],
)

# Mount Routers: Health Diagnostics, Sketch Engine, Auth & Projects
app.include_router(health_router, prefix="/api/v1")
app.include_router(health_router)
app.include_router(sketch_router)
app.include_router(auth_router)
app.include_router(projects_router)


@app.on_event("startup")
async def startup_warmup():
    """Initialize database and warmup neural pipelines on server start."""
    try:
        init_db()
    except Exception as e:
        print(f"Warning: database initialization failed: {e}")

    try:
        from app.services.ocr_service import get_ocr_service
        ocr = get_ocr_service()
        ocr.warmup()
    except Exception:
        pass

class BoundingBoxRequest(BaseModel):
    boxes: List[List[int]]

@app.get("/", tags=["Health"])
def read_root():
    return {"message": "Welcome to ASketch2UI Backend Engine!"}

@app.post("/api/detect-contours", tags=["Sketch Engine"])
async def detect_contours(file: UploadFile = File(...)):
    """
    Upload a wireframe sketch image to extract bounding boxes for UI components.
    """
    if not file.content_type.startswith("image/"):
        raise HTTPException(status_code=400, detail="Uploaded file is not a valid image")

    try:
        contents = await file.read()
        nparr = np.frombuffer(contents, np.uint8)
        image = cv2.imdecode(nparr, cv2.IMREAD_COLOR)

        if image is None:
            raise HTTPException(status_code=400, detail="Invalid image file format")

        # 1. Apply preprocess engine
        processed_image = preprocess_sketch(image)

        # 2. Extract contours
        contours, _ = cv2.findContours(
            processed_image, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE
        )

        boxes = []
        for cnt in contours:
            x, y, w, h = cv2.boundingRect(cnt)
            # Filter noise dots
            if w > 15 and h > 15:
                boxes.append({"x": x, "y": y, "width": w, "height": h})

        return {
            "status": "success",
            "total_shapes": len(boxes),
            "bounding_boxes": boxes
        }

    except HTTPException:
        raise
    except Exception:
        raise

@app.post("/api/v1/predict", tags=["Prediction Engine"])
def predict_ui_elements(payload: BoundingBoxRequest):
    """
    Predict UI components based on bounding box coordinates using geometry heuristics.
    """
    if not payload.boxes:
        raise HTTPException(status_code=400, detail="Bounding boxes list cannot be empty")
    return process_ui_pipeline(payload.boxes)