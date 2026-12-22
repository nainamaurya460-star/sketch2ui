"""
Automated Security Hardening Test Suite (Checks #3, #4, #5, #6, #20)
Location: test_security_hardening.py
"""
import io
import uuid
from unittest.mock import patch, MagicMock

import numpy as np
import cv2
from PIL import Image
from fastapi import HTTPException
from fastapi.testclient import TestClient

from app.main import app
from app.core.limiter import limiter
from app.core.security_validation import validate_uploaded_sketch, MAX_FILE_SIZE_BYTES
from app.services.multimodal_service import MultimodalVisionService
from app.services.job_service import JobQueueService

client = TestClient(app)


def _make_valid_png_bytes(width: int = 120, height: int = 120) -> bytes:
    img = np.ones((height, width, 3), dtype=np.uint8) * 255
    cv2.rectangle(img, (10, 10), (width - 10, height - 10), (0, 0, 0), 2)
    _, buf = cv2.imencode(".png", img)
    return buf.tobytes()


def test_fake_png_and_mime_validation():
    print("\n--- Test 1: Fake PNG & MIME Allowlist Rejection (HTTP 400) ---")
    limiter.reset()

    # Plain text / HTML payload disguised as .png with image/png MIME type
    html_payload = b"<html><body><script>alert('xss')</script></body></html>"
    res = client.post(
        "/api/v1/sketch/predict",
        files={"file": ("fake_sketch.png", html_payload, "image/png")},
    )
    assert res.status_code == 400, f"Expected 400 for fake PNG HTML, got {res.status_code}: {res.text}"

    # Renamed executable-like payload
    exe_payload = b"MZ\x90\x00\x03\x00\x00\x00\x04\x00\x00\x00\xff\xff"
    res_async = client.post(
        "/api/v1/sketch/predict-async",
        files={"file": ("malware.png", exe_payload, "image/png")},
    )
    assert res_async.status_code == 400, f"Expected 400 for fake PNG EXE, got {res_async.status_code}: {res_async.text}"

    # Disallowed MIME type even with valid PNG bytes
    valid_png = _make_valid_png_bytes()
    res_mime = client.post(
        "/api/v1/sketch/predict",
        files={"file": ("sketch.png", valid_png, "image/svg+xml")},
    )
    assert res_mime.status_code == 400, f"Expected 400 for SVG MIME type, got {res_mime.status_code}: {res_mime.text}"

    # Empty file
    res_empty = client.post(
        "/api/v1/sketch/predict",
        files={"file": ("empty.png", b"", "image/png")},
    )
    assert res_empty.status_code == 400, f"Expected 400 for empty file, got {res_empty.status_code}"

    # Oversized dimension guard (8001 x 10)
    tall_or_wide = Image.new("RGB", (8001, 10), color="white")
    buf = io.BytesIO()
    tall_or_wide.save(buf, format="PNG")
    try:
        validate_uploaded_sketch(buf.getvalue(), "image/png")
        raise AssertionError("Expected HTTPException(400) for >8000px dimension image")
    except HTTPException as exc:
        assert exc.status_code == 400, f"Expected 400 for >8000px image, got {exc.status_code}"

    # Valid PNG passes validator cleanly
    meta = validate_uploaded_sketch(valid_png, "image/png")
    assert meta["format"] == "PNG"
    assert meta["mime_type"] == "image/png"
    print("  [OK] Fake PNG/HTML, EXE, disallowed MIME, empty file, and >8000px dimensions rejected with 400.")


def test_oversized_upload_rejection():
    print("\n--- Test 2: Oversized Upload Rejection > 10 MB (HTTP 413) ---")
    limiter.reset()

    oversized_bytes = b"\x89PNG\r\n\x1a\n" + (b"\x00" * (MAX_FILE_SIZE_BYTES + 1024))
    res_sync = client.post(
        "/api/v1/sketch/predict",
        files={"file": ("huge.png", oversized_bytes, "image/png")},
    )
    assert res_sync.status_code == 413, f"Expected 413 on /predict, got {res_sync.status_code}: {res_sync.text}"

    res_async = client.post(
        "/api/v1/sketch/predict-async",
        files={"file": ("huge.png", oversized_bytes, "image/png")},
    )
    assert res_async.status_code == 413, f"Expected 413 on /predict-async, got {res_async.status_code}: {res_async.text}"
    print("  [OK] Payloads exceeding 10 MB rejected with HTTP 413 on both /predict and /predict-async.")


def test_refine_request_bounds():
    print("\n--- Test 3: RefineUiRequest Pydantic Bounds (HTTP 422) ---")
    limiter.reset()

    # Invalid theme literal
    res_theme = client.post(
        "/api/v1/sketch/refine",
        json={
            "current_jsx": "<div>Hello</div>",
            "instruction": "Make the button blue",
            "theme": "hacker_neon",
        },
    )
    assert res_theme.status_code == 422, f"Expected 422 for invalid theme, got {res_theme.status_code}: {res_theme.text}"

    # Overly long instruction (> 500 chars)
    res_long_inst = client.post(
        "/api/v1/sketch/refine",
        json={
            "current_jsx": "<div>Hello</div>",
            "instruction": "x" * 501,
            "theme": "modern_dark",
        },
    )
    assert res_long_inst.status_code == 422, f"Expected 422 for >500 char instruction, got {res_long_inst.status_code}"

    # Instruction too short after control char stripping
    res_ctrl_inst = client.post(
        "/api/v1/sketch/refine",
        json={
            "current_jsx": "<div>Hello</div>",
            "instruction": "\x00\x07a\x1f",
            "theme": "clean_light",
        },
    )
    assert res_ctrl_inst.status_code == 422, f"Expected 422 for short stripped instruction, got {res_ctrl_inst.status_code}"

    # Overly long current_jsx (> 100000 chars)
    res_long_jsx = client.post(
        "/api/v1/sketch/refine",
        json={
            "current_jsx": "a" * 100001,
            "instruction": "Change background color",
            "theme": "vibrant_brand",
        },
    )
    assert res_long_jsx.status_code == 422, f"Expected 422 for >100000 char current_jsx, got {res_long_jsx.status_code}"
    print("  [OK] Invalid theme, long/short/control-char instruction, and oversized JSX rejected with HTTP 422.")


def test_rate_limiting():
    print("\n--- Test 4: API Rate Limiting (HTTP 429) ---")
    limiter.reset()

    valid_png = _make_valid_png_bytes()
    mock_result = {
        "status": "success",
        "project_name": "Mock",
        "theme": "modern_dark",
        "elements_count": 0,
        "detected_elements": [],
        "generated_code": {"framework": "React + Tailwind", "jsx": "<div />", "tailwind": "<div />", "json": "{}"},
        "engine_used": "local_cv_fallback",
        "fallback_reason": None,
    }

    # 1. /api/v1/sketch/predict limit: 10/minute
    with patch("app.api.v1.endpoints.sketch.run_vision_pipeline", return_value=mock_result):
        for i in range(10):
            r = client.post(
                "/api/v1/sketch/predict",
                files={"file": ("test.png", valid_png, "image/png")},
            )
            assert r.status_code == 200, f"/predict request {i + 1} failed with {r.status_code}: {r.text}"
        r_limited = client.post(
            "/api/v1/sketch/predict",
            files={"file": ("test.png", valid_png, "image/png")},
        )
    assert r_limited.status_code == 429, f"Expected 429 on 11th /predict call, got {r_limited.status_code}"
    body = r_limited.json()
    assert body == {
        "detail": "Rate limit exceeded. Please wait before retrying.",
        "error_code": "RATE_LIMITED",
    }, f"Unexpected 429 payload: {body}"
    assert r_limited.headers.get("Retry-After") == "60"

    # 2. /api/v1/sketch/refine limit: 20/minute
    limiter.reset()
    with patch.object(MultimodalVisionService, "refine_ui_code", return_value="export default function X(){return <div/>;}"):
        for i in range(20):
            r = client.post(
                "/api/v1/sketch/refine",
                json={"current_jsx": "<div />", "instruction": "Add shadow", "theme": "modern_dark"},
            )
            assert r.status_code == 200, f"/refine request {i + 1} failed with {r.status_code}"
        r_ref_limited = client.post(
            "/api/v1/sketch/refine",
            json={"current_jsx": "<div />", "instruction": "Add shadow", "theme": "modern_dark"},
        )
    assert r_ref_limited.status_code == 429, f"Expected 429 on 21st /refine call, got {r_ref_limited.status_code}"

    # 3. /api/v1/auth/login limit: 10/minute
    limiter.reset()
    for i in range(10):
        r = client.post(
            "/api/v1/auth/login",
            json={"email": "nonexistent@example.com", "password": "wrongpassword"},
        )
        assert r.status_code == 401, f"/auth/login request {i + 1} expected 401, got {r.status_code}"
    r_auth_limited = client.post(
        "/api/v1/auth/login",
        json={"email": "nonexistent@example.com", "password": "wrongpassword"},
    )
    assert r_auth_limited.status_code == 429, f"Expected 429 on 11th /auth/login call, got {r_auth_limited.status_code}"
    limiter.reset()
    print("  [OK] Rate limits enforced (10/min predict, 20/min refine, 10/min auth/login) with structured 429 payload.")


def test_security_headers_and_global_error_handler():
    print("\n--- Test 5: Security Headers & Sanitized Global 500 Handler ---")
    limiter.reset()

    res = client.get("/api/v1/health")
    assert res.status_code == 200
    assert res.headers.get("X-Content-Type-Options") == "nosniff"
    assert res.headers.get("X-Frame-Options") == "DENY"
    assert res.headers.get("Referrer-Policy") == "strict-origin-when-cross-origin"

    # Trigger an unexpected exception and confirm sanitized 500 response
    safe_client = TestClient(app, raise_server_exceptions=False)
    secret_marker = "SUPER_SECRET_DB_PASSWORD_12345_C:\\internal\\path"
    with patch("app.main.process_ui_pipeline", side_effect=RuntimeError(secret_marker)):
        err_res = safe_client.post("/api/v1/predict", json={"boxes": [[0, 0, 100, 100]]})

    assert err_res.status_code == 500, f"Expected 500, got {err_res.status_code}"
    err_body = err_res.json()
    assert err_body.get("detail") == "An internal error occurred."
    assert "error_reference_id" in err_body
    # Validate UUID format
    uuid.UUID(err_body["error_reference_id"])
    assert secret_marker not in err_res.text
    assert "Traceback" not in err_res.text
    assert err_res.headers.get("X-Content-Type-Options") == "nosniff"
    assert err_res.headers.get("X-Frame-Options") == "DENY"
    print(f"  [OK] Security headers verified and global 500 sanitized (ref={err_body['error_reference_id']}).")


def test_atomic_job_creation_rollback():
    print("\n--- Test 6: Atomic Job Queue Rollback on Submit Failure ---")
    queue = JobQueueService(max_workers=1)
    with patch.object(queue._executor, "submit", side_effect=RuntimeError("executor down")):
        try:
            queue.create_job(file_bytes=b"abc", filename="test.png", theme="modern_dark")
            raise AssertionError("Expected RuntimeError from submit failure")
        except RuntimeError:
            pass
    assert queue.list_jobs() == {}, "Orphaned job record remained after submit failure"
    queue._executor.shutdown(wait=False)
    print("  [OK] Failed job submission rolled back cleanly with no orphaned job records.")


if __name__ == "__main__":
    test_fake_png_and_mime_validation()
    test_oversized_upload_rejection()
    test_refine_request_bounds()
    test_rate_limiting()
    test_security_headers_and_global_error_handler()
    test_atomic_job_creation_rollback()
    print("\n=======================================================")
    print("   ALL 6 SECURITY HARDENING TESTS PASSED SUCCESSFULLY! ")
    print("=======================================================")
