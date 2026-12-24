import uuid
import time
import logging
import threading
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Dict, Any, Optional, Callable

import cv2
import numpy as np

from app.core.config import is_local_cv_enabled
from app.services.camera_services import detect_paper_and_warp
from app.services.yolo_service import get_yolo_classifier
from app.services.ocr_service import get_ocr_service
from app.services.heuristic_service import (
    synthesize_layout_code,
    apply_semantic_reclassification,
    synthesize_vlm_ast
)
from app.services.multimodal_service import (
    get_multimodal_service,
    GeminiConfigurationError,
    GEMINI_CONFIG_ERROR_MSG,
)

logger = logging.getLogger(__name__)


def run_vision_pipeline(
    file_bytes: bytes,
    filename: Optional[str] = None,
    progress_callback: Optional[Callable[[int, str, float], None]] = None,
    theme: str = "modern_dark"
) -> Dict[str, Any]:
    """
    Executes the full end-to-end vision pipeline:
      1. Normalization & Project naming.
      2. Multimodal VLM inference (Gemini / Claude) if enabled.
      3. Perspective paper warp detection & correction.
      4. YOLOv8 component detection with fallback thresholds.
      5. Spatial OCR text extraction.
      6. Semantic re-classification pass.
      7. Production React 19 + Tailwind CSS synthesis.
    """
    if progress_callback:
        progress_callback(10, "Normalizing sketch and validating canvas...", 3.0)

    # Determine project name from filename
    project_name = "Synthesized Wireframe"
    if filename:
        stem = Path(filename).stem
        if stem and stem.lower() not in ["image", "untitled", "file", "blob", "sketch", "captured_frame"]:
            clean_name = stem.replace("_", " ").replace("-", " ").strip().title()
            if clean_name:
                project_name = clean_name

    # Phase 2: Hybrid Multimodal Vision Reasoning Engine
    multimodal_service = get_multimodal_service()
    fallback_reason: Optional[str] = None
    active_theme = theme or "modern_dark"
    if multimodal_service.is_available():
        try:
            if progress_callback:
                progress_callback(35, "Analyzing sketch with Multimodal VLM...", 2.0)
            ast_data = multimodal_service.analyze_sketch(file_bytes, theme=active_theme)
            generated_code = synthesize_vlm_ast(ast_data, project_name=project_name, theme=active_theme)
            # Prioritize direct VLM production_jsx as the primary jsx output when available
            if isinstance(ast_data, dict) and ast_data.get("production_jsx") and generated_code.get("production_jsx"):
                generated_code["jsx"] = generated_code["production_jsx"]
            response_elements = multimodal_service.ast_to_detected_elements(ast_data)
            # Strictly sort elements top-to-bottom by bounding box position: [ymin, xmin, ymax, xmax]
            response_elements.sort(key=lambda elem: (elem['box'][0], elem['box'][1]))
            if progress_callback:
                progress_callback(100, "Synthesizing production React code...", 0.0)
            return {
                "status": "success",
                "project_name": project_name,
                "theme": active_theme,
                "elements_count": len(response_elements),
                "detected_elements": response_elements,
                "generated_code": generated_code,
                "engine_used": "multimodal_vision",
                "fallback_reason": None
            }
        except GeminiConfigurationError:
            if not is_local_cv_enabled():
                raise
            fallback_reason = GEMINI_CONFIG_ERROR_MSG
            logger.error(
                f"[Demo Fallback] {fallback_reason} Running explicitly enabled local CV demo_fallback.",
                exc_info=True
            )
        except Exception as e:
            fallback_reason = f"Multimodal vision inference failed ({type(e).__name__}): {str(e)}"
            if not is_local_cv_enabled():
                logger.error(f"[VLM Error] {fallback_reason} (ENABLE_LOCAL_CV=false)", exc_info=True)
                raise RuntimeError(f"Multimodal vision inference failed: {str(e)}") from e
            logger.error(
                f"[Demo Fallback] {fallback_reason}. Running explicitly enabled local CV demo_fallback.",
                exc_info=True
            )
            print(f"[Demo Fallback ERROR] {fallback_reason}", flush=True)
    else:
        if not is_local_cv_enabled():
            logger.warning(f"[VLM Unavailable] {GEMINI_CONFIG_ERROR_MSG} (ENABLE_LOCAL_CV=false)")
            raise GeminiConfigurationError(GEMINI_CONFIG_ERROR_MSG)
        fallback_reason = "No Gemini API Key found in environment. Using explicitly enabled demo_fallback (local YOLO+OCR)."
        logger.warning(f"[Demo Fallback] {fallback_reason}")
        print(f"[Demo Fallback] {fallback_reason}", flush=True)

    if not is_local_cv_enabled():
        raise GeminiConfigurationError(GEMINI_CONFIG_ERROR_MSG)

    # Step A (Perspective Warp)
    if progress_callback:
        progress_callback(25, "Detecting perspective & paper boundaries...", 2.5)

    nparr = np.frombuffer(file_bytes, np.uint8)
    image = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
    active_image = image

    try:
        warped_crop, paper_found = detect_paper_and_warp(image)
        if paper_found and warped_crop is not None and warped_crop.size > 0:
            if warped_crop.shape[0] >= 30 and warped_crop.shape[1] >= 30:
                active_image = warped_crop
    except Exception:
        active_image = image

    # Step B (YOLOv8 Detection)
    if progress_callback:
        progress_callback(50, "Recognizing UI components with YOLOv8...", 1.8)

    classifier = get_yolo_classifier()
    if classifier is None:
        raise RuntimeError(
            f"Local CV fallback is disabled or unavailable. Details: {fallback_reason}"
        )
    detected_elements = classifier.predict_image(active_image, confidence_threshold=0.18, iou=0.45)

    if len(detected_elements) == 0 and active_image is not image:
        raw_detections = classifier.predict_image(image, confidence_threshold=0.18, iou=0.45)
        if len(raw_detections) > 0:
            detected_elements = raw_detections

    if len(detected_elements) == 0:
        detected_elements = classifier.predict_image(active_image, confidence_threshold=0.12, iou=0.45)

    # Step C (Handwritten Text OCR Pipeline)
    if progress_callback:
        progress_callback(75, "Extracting spatial text and OCR keywords...", 1.0)

    ocr_service = get_ocr_service()
    if not any(el.get("_ocr_done") for el in detected_elements):
        detected_elements = ocr_service.batch_extract_component_texts(active_image, detected_elements)

    # Heuristic Semantic Re-Classification Pass
    detected_elements = apply_semantic_reclassification(detected_elements, active_image, sort_reading_order=True)

    # Strictly sort elements top-to-bottom by bounding box position: [ymin, xmin, ymax, xmax]
    for el in detected_elements:
        if "box" not in el or not isinstance(el["box"], (list, tuple)) or len(el["box"]) != 4:
            y1 = el.get("y1", el.get("y", 0))
            x1 = el.get("x1", el.get("x", 0))
            y2 = el.get("y2", y1 + el.get("h", el.get("height", 40)))
            x2 = el.get("x2", x1 + el.get("w", el.get("width", 100)))
            el["box"] = [y1, x1, y2, x2]
    detected_elements.sort(key=lambda elem: (elem['box'][0], elem['box'][1]))

    # Step D (Spatial Hierarchy & React / Tailwind Code Synthesis)
    if progress_callback:
        progress_callback(90, "Synthesizing React & Tailwind production code...", 0.4)

    generated_code = synthesize_layout_code(detected_elements, project_name=project_name, theme=active_theme)

    response_elements = []
    for item in detected_elements:
        c_name = item.get("class_name") or item["name"]
        el_dict = {
            "name": c_name,
            "class_name": c_name,
            "conf": item["conf"],
            "box": item["box"],
            "color": item.get("color", "bg-cyan-500")
        }
        if item.get("text"):
            el_dict["text"] = item["text"]
        if item.get("label_above"):
            el_dict["label_above"] = item["label_above"]
        if item.get("placeholder"):
            el_dict["placeholder"] = item["placeholder"]
        if item.get("variant"):
            el_dict["variant"] = item["variant"]
        response_elements.append(el_dict)

    response_elements.sort(key=lambda elem: (elem['box'][0], elem['box'][1]))

    if progress_callback:
        progress_callback(100, "Synthesizing React code complete", 0.0)

    return {
        "status": "success",
        "project_name": project_name,
        "theme": active_theme,
        "elements_count": len(response_elements),
        "detected_elements": response_elements,
        "generated_code": generated_code,
        "engine_used": "demo_fallback",
        "fallback_reason": fallback_reason
    }


JOB_TTL_SECONDS = 1800


class JobQueueService:
    """
    Thread-safe in-memory task runner managing inference concurrency,
    job status polling, TTL cleanup, and background thread execution.
    """
    def __init__(self, max_workers: int = 2, ttl_seconds: int = JOB_TTL_SECONDS):
        self._jobs: Dict[str, Dict[str, Any]] = {}
        self._lock = threading.RLock()
        self._executor = ThreadPoolExecutor(max_workers=max_workers, thread_name_prefix="sketch_worker")
        self.ttl_seconds = ttl_seconds

    def purge_expired_jobs(self, now_ts: Optional[float] = None) -> int:
        """Removes completed/failed jobs older than ttl_seconds to prevent unbounded RAM growth."""
        current_ts = now_ts if now_ts is not None else time.time()
        expired_ids = []

        with self._lock:
            for jid, record in self._jobs.items():
                if record.get("status") not in ("completed", "failed"):
                    continue
                finished_ts = record.get("_finished_ts")
                if finished_ts is None and record.get("updated_at"):
                    try:
                        finished_ts = datetime.fromisoformat(record["updated_at"]).timestamp()
                    except Exception:
                        finished_ts = None
                if finished_ts is not None and (current_ts - finished_ts) >= self.ttl_seconds:
                    expired_ids.append(jid)

            for jid in expired_ids:
                self._jobs.pop(jid, None)

        return len(expired_ids)

    def create_job(self, file_bytes: bytes, filename: Optional[str] = None, theme: str = "modern_dark") -> Dict[str, Any]:
        """Purges expired jobs, then creates and enqueues an asynchronous inference job."""
        job_id = str(uuid.uuid4())
        now_dt = datetime.utcnow()
        now = now_dt.isoformat()

        job_record = {
            "job_id": job_id,
            "status": "queued",
            "progress": 0,
            "step": "Queued in inference engine",
            "estimated_remaining_seconds": 3.5,
            "created_at": now,
            "updated_at": now,
            "_finished_ts": None,
            "result": None,
            "error": None,
            "error_id": None
        }

        with self._lock:
            self.purge_expired_jobs()
            self._jobs[job_id] = job_record

        # Dispatch execution to background worker pool; roll back record on submission failure
        try:
            self._executor.submit(self._worker_execute, job_id, file_bytes, filename, theme)
        except Exception:
            with self._lock:
                self._jobs.pop(job_id, None)
            raise
        return job_record

    def _worker_execute(self, job_id: str, file_bytes: bytes, filename: Optional[str], theme: str = "modern_dark"):
        """Background thread worker running the pipeline and updating state."""
        def update_progress(pct: int, step_desc: str, remaining_sec: float = 0.0):
            with self._lock:
                if job_id in self._jobs:
                    self._jobs[job_id]["status"] = "processing"
                    self._jobs[job_id]["progress"] = pct
                    self._jobs[job_id]["step"] = step_desc
                    self._jobs[job_id]["estimated_remaining_seconds"] = remaining_sec
                    self._jobs[job_id]["updated_at"] = datetime.utcnow().isoformat()

        update_progress(5, "Worker assigned, starting inference pipeline...", 3.2)

        try:
            result = run_vision_pipeline(
                file_bytes=file_bytes,
                filename=filename,
                progress_callback=update_progress,
                theme=theme
            )
            with self._lock:
                if job_id in self._jobs:
                    self._jobs[job_id]["status"] = "completed"
                    self._jobs[job_id]["progress"] = 100
                    self._jobs[job_id]["step"] = "Processing completed successfully"
                    self._jobs[job_id]["estimated_remaining_seconds"] = 0.0
                    self._jobs[job_id]["result"] = result
                    self._jobs[job_id]["updated_at"] = datetime.utcnow().isoformat()
                    self._jobs[job_id]["_finished_ts"] = time.time()

        except GeminiConfigurationError as exc:
            error_id = str(uuid.uuid4())
            logger.error(f"[Job {job_id} Error {error_id}] Gemini config error: {exc}")
            with self._lock:
                if job_id in self._jobs:
                    self._jobs[job_id]["status"] = "failed"
                    self._jobs[job_id]["progress"] = 0
                    self._jobs[job_id]["step"] = "Configuration error"
                    self._jobs[job_id]["estimated_remaining_seconds"] = 0.0
                    self._jobs[job_id]["error"] = str(exc)
                    self._jobs[job_id]["error_id"] = error_id
                    self._jobs[job_id]["updated_at"] = datetime.utcnow().isoformat()
                    self._jobs[job_id]["_finished_ts"] = time.time()

        except Exception as exc:
            error_id = str(uuid.uuid4())
            logger.error(f"[Job {job_id} Error {error_id}] Inference failed: {exc}", exc_info=True)
            with self._lock:
                if job_id in self._jobs:
                    self._jobs[job_id]["status"] = "failed"
                    self._jobs[job_id]["progress"] = 0
                    self._jobs[job_id]["step"] = "Inference failed"
                    self._jobs[job_id]["estimated_remaining_seconds"] = 0.0
                    self._jobs[job_id]["error"] = f"Inference processing failed. Reference ID: {error_id}"
                    self._jobs[job_id]["error_id"] = error_id
                    self._jobs[job_id]["updated_at"] = datetime.utcnow().isoformat()
                    self._jobs[job_id]["_finished_ts"] = time.time()

    def get_job(self, job_id: str) -> Optional[Dict[str, Any]]:
        """Returns a copy of the job record, or None if not found."""
        with self._lock:
            job = self._jobs.get(job_id)
            if not job:
                return None
            copy = dict(job)
            copy.pop("_finished_ts", None)
            return copy

    def list_jobs(self) -> Dict[str, Dict[str, Any]]:
        """Returns snapshot of all active jobs."""
        with self._lock:
            snapshot = {}
            for k, v in self._jobs.items():
                copy = dict(v)
                copy.pop("_finished_ts", None)
                snapshot[k] = copy
            return snapshot


JobManager = JobQueueService


# Singleton job queue instance
_job_queue_instance: Optional[JobQueueService] = None


def get_job_queue() -> JobQueueService:
    """Returns singleton instance of the JobQueueService."""
    global _job_queue_instance
    if _job_queue_instance is None:
        _job_queue_instance = JobQueueService(max_workers=2)
    return _job_queue_instance
