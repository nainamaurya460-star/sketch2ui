"""
Phase B Architectural Validation Suite:
Asynchronous Job Queue, Concurrency Guardrails, Image Decompression Bomb Protection,
and Upload Sanitization
Location: test_async_jobs.py
"""
import io
import time
import uuid
from PIL import Image
from fastapi.testclient import TestClient

from app.main import app
from app.services.file_service import (
    sanitize_filename,
    validate_magic_bytes,
    validate_image_safety,
    MAX_FILE_SIZE,
    MAX_IMAGE_PIXELS
)
from app.services.job_service import get_job_queue, JobQueueService, JOB_TTL_SECONDS

client = TestClient(app)

print("\n" + "=" * 70)
print("     STARTING SKETCH2UI PHASE B ASYNC JOBS & GUARDRAILS TEST SUITE")
print("=" * 70)


def create_valid_png_bytes(width: int = 300, height: int = 300) -> bytes:
    """Generates a valid in-memory PNG image."""
    img = Image.new("RGB", (width, height), color=(240, 240, 240))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


# ----------------------------------------------------------------------
# Test 1: Oversized File Rejection (> 8MB returns HTTP 413)
# ----------------------------------------------------------------------
print("\n--- Test 1: Oversized Payload Guardrail (> 8MB -> HTTP 413) ---")

# Construct oversized dummy buffer: 8.5 MB
oversized_bytes = b"\x89PNG\r\n\x1a\n" + b"\x00" * (MAX_FILE_SIZE + 500_000)

res_oversized = client.post(
    "/api/v1/sketch/predict",
    files={"file": ("huge_sketch.png", oversized_bytes, "image/png")}
)
assert res_oversized.status_code == 413, f"Expected HTTP 413, got {res_oversized.status_code}: {res_oversized.text}"
print("  [OK] Synchronous /predict endpoint correctly rejected 8.5MB payload with HTTP 413")

res_oversized_async = client.post(
    "/api/v1/sketch/predict-async",
    files={"file": ("huge_sketch.png", oversized_bytes, "image/png")}
)
assert res_oversized_async.status_code == 413, f"Expected HTTP 413 on async endpoint, got {res_oversized_async.status_code}"
print("  [OK] Asynchronous /predict-async endpoint correctly rejected 8.5MB payload with HTTP 413")


# ----------------------------------------------------------------------
# Test 2: Non-Image File & Magic Bytes Rejection (HTTP 400)
# ----------------------------------------------------------------------
print("\n--- Test 2: Non-Image File & Spoofed MIME-Type Rejection (HTTP 400) ---")

# Text file disguised as PNG
fake_png_bytes = b"This is plain text content claiming to be an image payload."
res_fake = client.post(
    "/api/v1/sketch/predict",
    files={"file": ("exploit.png", fake_png_bytes, "image/png")}
)
assert res_fake.status_code == 400, f"Expected HTTP 400 for fake image, got {res_fake.status_code}"
assert "magic bytes" in res_fake.text.lower() or "invalid file" in res_fake.text.lower()
print("  [OK] Non-image payload rejected by binary magic byte inspection")

# Random binary file
random_binary = b"\x00\x01\x02\x03\x04\x05\x06\x07\x08\x09\x0a\x0b\x0c"
res_binary = client.post(
    "/api/v1/sketch/predict",
    files={"file": ("corrupt.webp", random_binary, "image/webp")}
)
assert res_binary.status_code == 400
print("  [OK] Corrupt binary stream safely rejected with HTTP 400")


# ----------------------------------------------------------------------
# Test 3: Decompression Bomb Guardrail via Pillow (> 10M Pixels)
# ----------------------------------------------------------------------
print("\n--- Test 3: Decompression Bomb & Resolution Guardrail ---")

# Pillow configured threshold verification
assert MAX_IMAGE_PIXELS == 10_000_000

# Create an image that exceeds 10,000,000 pixels (e.g. 4000x3000 = 12M pixels)
bomb_img = Image.new("RGB", (4000, 3000), color="white")
bomb_buf = io.BytesIO()
bomb_img.save(bomb_buf, format="PNG")
bomb_bytes = bomb_buf.getvalue()

res_bomb = client.post(
    "/api/v1/sketch/predict",
    files={"file": ("decompression_bomb.png", bomb_bytes, "image/png")}
)
assert res_bomb.status_code == 400, f"Expected 400 for decompression bomb, got {res_bomb.status_code}"
assert "decompression bomb" in res_bomb.text.lower() or "pixels" in res_bomb.text.lower()
print("  [OK] 12 Megapixel decompression bomb correctly intercepted and blocked with HTTP 400")


# ----------------------------------------------------------------------
# Test 4: Filename Sanitization & Directory Traversal Neutralization
# ----------------------------------------------------------------------
print("\n--- Test 4: Filename Sanitization & Path Traversal Neutralization ---")

assert sanitize_filename("../../../etc/passwd.png") == "passwd.png"
assert sanitize_filename("..\\..\\Windows\\System32\\cmd.exe.jpg") == "cmd_exe.jpg"
assert sanitize_filename("Wireframe Sketch #1 (Final)!.png") == "Wireframe_Sketch_1_Final.png"
assert sanitize_filename("") != ""
print("  [OK] Path traversal attacks neutralized and filenames slugified cleanly")


# ----------------------------------------------------------------------
# Test 5: Instant Synchronous Inference (Default Mode)
# ----------------------------------------------------------------------
print("\n--- Test 5: Instant Synchronous Inference (Default /predict) ---")

valid_png = create_valid_png_bytes(width=200, height=200)
res_sync = client.post(
    "/api/v1/sketch/predict",
    files={"file": ("mobile_wireframe.png", valid_png, "image/png")}
)
assert res_sync.status_code == 200, f"Sync predict failed: {res_sync.text}"
sync_data = res_sync.json()
assert sync_data["status"] == "success"
assert "generated_code" in sync_data
assert "detected_elements" in sync_data
print(f"  [OK] Synchronous inference returned 200 OK with synthesized code (engine: {sync_data.get('engine_used')})")


# ----------------------------------------------------------------------
# Test 6: Asynchronous Job Enqueue & Polling Lifecycle
# ----------------------------------------------------------------------
print("\n--- Test 6: Asynchronous Job Enqueue & Polling Lifecycle ---")

# Step 1: Dispatch Async Job via POST /api/v1/sketch/predict-async
res_async_post = client.post(
    "/api/v1/sketch/predict-async",
    files={"file": ("dashboard_flow.png", valid_png, "image/png")}
)
assert res_async_post.status_code in [200, 202], f"Async dispatch failed: {res_async_post.text}"
async_init_data = res_async_post.json()
assert "job_id" in async_init_data
job_id = async_init_data["job_id"]
assert async_init_data["status"] in ["queued", "processing"]
print(f"  [OK] Async job dispatched successfully. Job ID: {job_id}")

# Step 2: Poll GET /api/v1/sketch/jobs/{job_id} until completion
max_poll_time = 15.0  # seconds
start_time = time.time()
job_completed = False
final_job = None

while (time.time() - start_time) < max_poll_time:
    res_poll = client.get(f"/api/v1/sketch/jobs/{job_id}")
    assert res_poll.status_code == 200, f"Poll failed: {res_poll.text}"
    job_status_data = res_poll.json()
    status = job_status_data["status"]
    
    if status == "completed":
        job_completed = True
        final_job = job_status_data
        break
    elif status == "failed":
        raise AssertionError(f"Job failed unexpectedly: {job_status_data.get('error')}")

    time.sleep(0.4)

assert job_completed, f"Job {job_id} did not complete within {max_poll_time} seconds"
assert final_job["progress"] == 100
assert final_job["result"] is not None
assert "generated_code" in final_job["result"]
assert "detected_elements" in final_job["result"]
print(f"  [OK] Job polled to completion in {(time.time() - start_time):.2f}s with 100% progress")
print(f"  [OK] Final synthesized code returned in job payload")

# Step 3: Verify 404 on nonexistent job ID
res_404 = client.get(f"/api/v1/sketch/jobs/nonexistent_{uuid.uuid4().hex}")
assert res_404.status_code == 404
print("  [OK] Nonexistent job ID safely returns HTTP 404")


# ----------------------------------------------------------------------
# Test 7: Synchronous Endpoint Query Param Override (?async=true)
# ----------------------------------------------------------------------
print("\n--- Test 7: Query Param Override (/predict?async=true) ---")

res_query_async = client.post(
    "/api/v1/sketch/predict?async=true",
    files={"file": ("query_test.png", valid_png, "image/png")}
)
assert res_query_async.status_code == 200, f"Query async failed: {res_query_async.text}"
query_job_data = res_query_async.json()
assert "job_id" in query_job_data
assert query_job_data["status"] in ["queued", "processing"]
print(f"  [OK] /predict?async=true returned async job ID: {query_job_data['job_id']}")

# ----------------------------------------------------------------------
# Test 8: Job Queue TTL Expiration Cleanup (JOB_TTL_SECONDS = 1800)
# ----------------------------------------------------------------------
print("\n--- Test 8: Job Queue TTL Expiration Cleanup ---")
assert JOB_TTL_SECONDS == 1800
ttl_queue = JobQueueService(max_workers=1)
old_ts = time.time() - (JOB_TTL_SECONDS + 60)
fresh_ts = time.time() - 30

with ttl_queue._lock:
    ttl_queue._jobs["expired_completed"] = {
        "job_id": "expired_completed",
        "status": "completed",
        "_finished_ts": old_ts,
    }
    ttl_queue._jobs["expired_failed"] = {
        "job_id": "expired_failed",
        "status": "failed",
        "_finished_ts": old_ts,
    }
    ttl_queue._jobs["expired_still_processing"] = {
        "job_id": "expired_still_processing",
        "status": "processing",
        "_finished_ts": old_ts,
    }
    ttl_queue._jobs["fresh_completed"] = {
        "job_id": "fresh_completed",
        "status": "completed",
        "_finished_ts": fresh_ts,
    }

new_job = ttl_queue.create_job(file_bytes=valid_png, filename="ttl_trigger.png")
assert ttl_queue.get_job("expired_completed") is None, "Expired completed job must be purged"
assert ttl_queue.get_job("expired_failed") is None, "Expired failed job must be purged"
assert ttl_queue.get_job("expired_still_processing") is not None, "Active processing job must not be purged"
assert ttl_queue.get_job("fresh_completed") is not None, "Recent completed job within TTL must be retained"
assert ttl_queue.get_job(new_job["job_id"]) is not None
print("  [OK] Expired completed/failed jobs (>30m) automatically purged on new job creation")

print("\n" + "=" * 70)
print("     ALL PHASE B ASYNC JOBS & GUARDRAILS TESTS PASSED!        ")
print("=" * 70 + "\n")
