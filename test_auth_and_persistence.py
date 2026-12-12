"""
Phase A Architectural Validation Suite:
Cloud Persistence, SQLAlchemy 2.0 ORM, JWT Authentication & Multi-Tenant Isolation
Location: test_auth_and_persistence.py
"""
import atexit
import os
import subprocess
import sys
import uuid
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.main import app
from app.core.database import Base, get_db
from app.models.user import User  # noqa: F401
from app.models.project import Project  # noqa: F401

# Isolated temporary SQLite test database (never touches live app/sketch2ui.db)
TEST_DB_PATH = os.path.abspath("./test_temp.db")
TEST_DB_URL = f"sqlite:///{TEST_DB_PATH}"

if os.path.exists(TEST_DB_PATH):
    os.remove(TEST_DB_PATH)

test_engine = create_engine(TEST_DB_URL, connect_args={"check_same_thread": False})
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)
Base.metadata.create_all(bind=test_engine)


def override_get_db():
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()


app.dependency_overrides[get_db] = override_get_db


def _cleanup_test_db():
    app.dependency_overrides.pop(get_db, None)
    test_engine.dispose()
    if os.path.exists(TEST_DB_PATH):
        try:
            os.remove(TEST_DB_PATH)
        except OSError:
            pass


atexit.register(_cleanup_test_db)
client = TestClient(app)

print("\n" + "=" * 70)
print("     STARTING SKETCH2UI PHASE A AUTH & PERSISTENCE TEST SUITE")
print("=" * 70)

test_suffix = uuid.uuid4().hex[:8]
user_a_email = f"user_a_{test_suffix}@example.com"
user_b_email = f"user_b_{test_suffix}@example.com"
common_password = "SecurePassword123!"

# ----------------------------------------------------------------------
# Test 1: User Registration & Token Minting
# ----------------------------------------------------------------------
print("\n--- Test 1: User Signup & JWT Generation ---")

signup_payload = {
    "email": user_a_email,
    "password": common_password,
    "name": "User Alpha"
}
res_signup = client.post("/api/v1/auth/signup", json=signup_payload)
assert res_signup.status_code == 201, f"Signup failed: {res_signup.text}"
data_signup = res_signup.json()

assert "access_token" in data_signup, "No access_token returned on signup"
assert data_signup["token_type"] == "bearer", f"Expected bearer token_type, got {data_signup['token_type']}"
assert data_signup["user"]["email"] == user_a_email
assert data_signup["user"]["tier"] == "free"
assert "id" in data_signup["user"]
user_a_token = data_signup["access_token"]
user_a_id = data_signup["user"]["id"]
print(f"  [OK] User signed up successfully with ID: {user_a_id}")
print(f"  [OK] Bearer token received: {user_a_token[:25]}...")

# Duplicate registration check
res_dup = client.post("/api/v1/auth/signup", json=signup_payload)
assert res_dup.status_code == 400, f"Expected 400 for duplicate email, got {res_dup.status_code}"
print("  [OK] Duplicate email rejected with HTTP 400")

# ----------------------------------------------------------------------
# Test 2: User Login & Invalid Credentials Guardrail
# ----------------------------------------------------------------------
print("\n--- Test 2: User Login & Verification ---")

# Valid Login
login_payload = {
    "email": user_a_email,
    "password": common_password
}
res_login = client.post("/api/v1/auth/login", json=login_payload)
assert res_login.status_code == 200, f"Login failed: {res_login.text}"
data_login = res_login.json()
assert "access_token" in data_login
assert data_login["user"]["id"] == user_a_id
print("  [OK] Successful authentication and token issuance")

# Invalid Password Login
res_bad_pw = client.post("/api/v1/auth/login", json={"email": user_a_email, "password": "WrongPassword"})
assert res_bad_pw.status_code == 401, f"Expected 401 for wrong password, got {res_bad_pw.status_code}"
print("  [OK] Invalid password correctly rejected with HTTP 401")

# ----------------------------------------------------------------------
# Test 3: Authenticated /api/v1/auth/me Profile Check
# ----------------------------------------------------------------------
print("\n--- Test 3: Authenticated Profile (/api/v1/auth/me) ---")

res_me = client.get(
    "/api/v1/auth/me",
    headers={"Authorization": f"Bearer {user_a_token}"}
)
assert res_me.status_code == 200, f"Profile lookup failed: {res_me.text}"
me_data = res_me.json()
assert me_data["email"] == user_a_email
assert me_data["id"] == user_a_id
print(f"  [OK] Profile retrieved for user: {me_data['name']} ({me_data['email']})")

# Unauthenticated access to /me must fail with 401
res_unauth = client.get("/api/v1/auth/me")
assert res_unauth.status_code == 401, f"Expected 401 without auth, got {res_unauth.status_code}"
print("  [OK] Unauthenticated access rejected with HTTP 401")

# ----------------------------------------------------------------------
# Test 4: Multi-Tenant Project Isolation (User A vs User B)
# ----------------------------------------------------------------------
print("\n--- Test 4: Multi-Tenant Project Isolation ---")

# Register User B
res_signup_b = client.post(
    "/api/v1/auth/signup",
    json={"email": user_b_email, "password": common_password, "name": "User Beta"}
)
assert res_signup_b.status_code == 201
user_b_token = res_signup_b.json()["access_token"]
user_b_id = res_signup_b.json()["user"]["id"]

# User A creates a project
project_a_payload = {
    "title": "Alpha Dashboard Wireframe",
    "thumbnail_url": "data:image/png;base64,alpha_sample",
    "ast_json": {"elements": [{"type": "button", "label": "Alpha Action"}]},
    "jsx_code": "export default function Alpha() { return <button>Alpha</button>; }",
    "tailwind_code": "p-4 bg-zinc-900"
}
res_proj_a = client.post(
    "/api/v1/projects",
    json=project_a_payload,
    headers={"Authorization": f"Bearer {user_a_token}"}
)
assert res_proj_a.status_code == 201, f"Project creation failed: {res_proj_a.text}"
proj_a_data = res_proj_a.json()
proj_a_id = proj_a_data["id"]
assert proj_a_data["user_id"] == user_a_id
assert proj_a_data["title"] == "Alpha Dashboard Wireframe"
print(f"  [OK] User A created project with ID: {proj_a_id}")

# User B creates a project
project_b_payload = {
    "title": "Beta Landing Wireframe",
    "thumbnail_url": "data:image/png;base64,beta_sample",
    "ast_json": {"elements": [{"type": "heading", "text": "Beta Wireframe"}]},
    "jsx_code": "export default function Beta() { return <h1>Beta</h1>; }",
    "tailwind_code": "text-2xl font-bold"
}
res_proj_b = client.post(
    "/api/v1/projects",
    json=project_b_payload,
    headers={"Authorization": f"Bearer {user_b_token}"}
)
assert res_proj_b.status_code == 201
proj_b_id = res_proj_b.json()["id"]
print(f"  [OK] User B created project with ID: {proj_b_id}")

# Verify User A only sees User A's project
res_list_a = client.get("/api/v1/projects", headers={"Authorization": f"Bearer {user_a_token}"})
assert res_list_a.status_code == 200
projs_a = res_list_a.json()
a_ids = [p["id"] for p in projs_a]
assert proj_a_id in a_ids, "User A project not in User A's list"
assert proj_b_id not in a_ids, "Data leak! User B's project appeared in User A's list"
print("  [OK] User A listing properly isolated (User B projects hidden)")

# Verify User B only sees User B's project
res_list_b = client.get("/api/v1/projects", headers={"Authorization": f"Bearer {user_b_token}"})
assert res_list_b.status_code == 200
projs_b = res_list_b.json()
b_ids = [p["id"] for p in projs_b]
assert proj_b_id in b_ids, "User B project not in User B's list"
assert proj_a_id not in b_ids, "Data leak! User A's project appeared in User B's list"
print("  [OK] User B listing properly isolated (User A projects hidden)")

# ----------------------------------------------------------------------
# Test 5: Tenant Security Guardrails (Unauthorized Access & Deletion)
# ----------------------------------------------------------------------
print("\n--- Test 5: Tenant Access & Modification Guardrails ---")

# User B tries to read User A's project -> 403 Forbidden
res_forbidden_get = client.get(
    f"/api/v1/projects/{proj_a_id}",
    headers={"Authorization": f"Bearer {user_b_token}"}
)
assert res_forbidden_get.status_code == 403, f"Expected 403, got {res_forbidden_get.status_code}"
print("  [OK] User B prevented from viewing User A's project (HTTP 403)")

# User B tries to delete User A's project -> 403 Forbidden
res_forbidden_del = client.delete(
    f"/api/v1/projects/{proj_a_id}",
    headers={"Authorization": f"Bearer {user_b_token}"}
)
assert res_forbidden_del.status_code == 403, f"Expected 403, got {res_forbidden_del.status_code}"
print("  [OK] User B prevented from deleting User A's project (HTTP 403)")

# User A successfully updates their project
res_update_a = client.put(
    f"/api/v1/projects/{proj_a_id}",
    json={"title": "Updated Alpha Wireframe", "tailwind_code": "p-6 bg-black"},
    headers={"Authorization": f"Bearer {user_a_token}"}
)
assert res_update_a.status_code == 200
assert res_update_a.json()["title"] == "Updated Alpha Wireframe"
print("  [OK] User A successfully updated project metadata")

# User A successfully deletes their project
res_del_a = client.delete(
    f"/api/v1/projects/{proj_a_id}",
    headers={"Authorization": f"Bearer {user_a_token}"}
)
assert res_del_a.status_code == 200
print("  [OK] User A successfully deleted project")

# ----------------------------------------------------------------------
# Test 6: Guest Session Isolation (X-Guest-Session-Id)
# ----------------------------------------------------------------------
print("\n--- Test 6: Guest Session Isolation (X-Guest-Session-Id) ---")

guest_a_session = f"guest-a-{uuid.uuid4().hex[:8]}"
guest_b_session = f"guest-b-{uuid.uuid4().hex[:8]}"

# Unauthenticated list without X-Guest-Session-Id must return [] (no leak)
res_no_header_list = client.get("/api/v1/projects")
assert res_no_header_list.status_code == 200, f"Expected 200, got {res_no_header_list.status_code}"
assert res_no_header_list.json() == [], f"Expected empty list without guest header, got {res_no_header_list.json()}"
print("  [OK] Missing X-Guest-Session-Id returns [] without leaking guest projects")

# Guest A creates a project with X-Guest-Session-Id
guest_payload = {
    "title": "Guest A Anonymous Wireframe",
    "jsx_code": "<p>Guest A Component</p>",
    "tailwind_code": "text-sm text-zinc-400"
}
res_guest_create = client.post(
    "/api/v1/projects",
    json=guest_payload,
    headers={"X-Guest-Session-Id": guest_a_session}
)
assert res_guest_create.status_code == 201, f"Guest project creation failed: {res_guest_create.text}"
guest_proj = res_guest_create.json()
assert guest_proj["user_id"] is None, "Guest project should have user_id=None"
assert guest_proj["guest_session_id"] == guest_a_session
guest_proj_id = guest_proj["id"]
print(f"  [OK] Guest A project created with guest_session_id={guest_a_session} (ID: {guest_proj_id})")

# Guest A sees their project
res_guest_a_list = client.get(
    "/api/v1/projects",
    headers={"X-Guest-Session-Id": guest_a_session}
)
assert res_guest_a_list.status_code == 200
guest_a_ids = [p["id"] for p in res_guest_a_list.json()]
assert guest_proj_id in guest_a_ids, "Guest A project should appear in Guest A's list"
assert proj_b_id not in guest_a_ids, "Registered user projects must not leak to guest list"

# Guest B cannot see Guest A's project in list
res_guest_b_list = client.get(
    "/api/v1/projects",
    headers={"X-Guest-Session-Id": guest_b_session}
)
assert res_guest_b_list.status_code == 200
guest_b_ids = [p["id"] for p in res_guest_b_list.json()]
assert guest_proj_id not in guest_b_ids, "Data leak! Guest A project appeared in Guest B list"
print("  [OK] Guest B list properly isolated from Guest A projects")

# Guest B cannot GET, PUT, or DELETE Guest A's project -> 403 Forbidden
res_gb_get = client.get(
    f"/api/v1/projects/{guest_proj_id}",
    headers={"X-Guest-Session-Id": guest_b_session}
)
assert res_gb_get.status_code == 403, f"Expected 403 on Guest B GET, got {res_gb_get.status_code}"

res_gb_put = client.put(
    f"/api/v1/projects/{guest_proj_id}",
    json={"title": "Hijacked Title"},
    headers={"X-Guest-Session-Id": guest_b_session}
)
assert res_gb_put.status_code == 403, f"Expected 403 on Guest B PUT, got {res_gb_put.status_code}"

res_gb_del = client.delete(
    f"/api/v1/projects/{guest_proj_id}",
    headers={"X-Guest-Session-Id": guest_b_session}
)
assert res_gb_del.status_code == 403, f"Expected 403 on Guest B DELETE, got {res_gb_del.status_code}"
print("  [OK] Guest B blocked from reading, updating, or deleting Guest A's project (HTTP 403)")

# Anonymous caller without header cannot access Guest A's project -> 403 Forbidden
res_nohdr_get = client.get(f"/api/v1/projects/{guest_proj_id}")
assert res_nohdr_get.status_code == 403, f"Expected 403 without header, got {res_nohdr_get.status_code}"
print("  [OK] Headerless request blocked from accessing Guest A's project (HTTP 403)")

# Guest A can update and delete their own project
res_ga_put = client.put(
    f"/api/v1/projects/{guest_proj_id}",
    json={"title": "Guest A Updated Wireframe"},
    headers={"X-Guest-Session-Id": guest_a_session}
)
assert res_ga_put.status_code == 200
assert res_ga_put.json()["title"] == "Guest A Updated Wireframe"

res_ga_del = client.delete(
    f"/api/v1/projects/{guest_proj_id}",
    headers={"X-Guest-Session-Id": guest_a_session}
)
assert res_ga_del.status_code == 200
print("  [OK] Guest A successfully updated and deleted their own project")

# ----------------------------------------------------------------------
# Test 7: Production JWT Secret Enforcement
# ----------------------------------------------------------------------
print("\n--- Test 7: Production JWT Secret Guardrail ---")

prod_env = os.environ.copy()
prod_env["ENVIRONMENT"] = "production"
prod_env.pop("JWT_SECRET_KEY", None)
res_prod_missing = subprocess.run(
    [sys.executable, "-c", "import app.core.security"],
    env=prod_env,
    capture_output=True,
    text=True,
)
assert res_prod_missing.returncode != 0
assert "JWT_SECRET_KEY must be set to a strong secret in production" in res_prod_missing.stderr

prod_env["JWT_SECRET_KEY"] = "sketch2ui-super-secret-jwt-key-2026-production"
res_prod_default = subprocess.run(
    [sys.executable, "-c", "import app.core.security"],
    env=prod_env,
    capture_output=True,
    text=True,
)
assert res_prod_default.returncode != 0
assert "JWT_SECRET_KEY must be set to a strong secret in production" in res_prod_default.stderr

prod_env["JWT_SECRET_KEY"] = "custom-strong-prod-secret-value-xyz"
res_prod_ok = subprocess.run(
    [sys.executable, "-c", "import app.core.security"],
    env=prod_env,
    capture_output=True,
    text=True,
)
assert res_prod_ok.returncode == 0, f"Valid production JWT_SECRET_KEY failed: {res_prod_ok.stderr}"
print("  [OK] Production JWT_SECRET_KEY enforcement verified")

# ----------------------------------------------------------------------
# Test 8: Lightweight VLM-First Mode (ENABLE_LOCAL_CV=false)
# ----------------------------------------------------------------------
print("\n--- Test 8: Lightweight VLM-First Mode (ENABLE_LOCAL_CV=false) ---")
vlm_env = os.environ.copy()
vlm_env["ENABLE_LOCAL_CV"] = "false"
vlm_check = (
    "import sys; "
    "from app.api.v1.endpoints.health import health_diagnostics; "
    "from app.services.yolo_service import get_yolo_classifier; "
    "from app.services.ocr_service import get_ocr_service; "
    "assert get_yolo_classifier() is None; "
    "ocr = get_ocr_service(); "
    "assert ocr._reader is None; "
    "h = health_diagnostics(); "
    "assert h['services']['yolo_detector'] == 'disabled'; "
    "assert h['services']['ocr_engine'] == 'disabled'; "
    "assert 'torch' not in sys.modules, 'torch should not be loaded when ENABLE_LOCAL_CV=false'; "
    "assert 'ultralytics' not in sys.modules, 'ultralytics should not be loaded when ENABLE_LOCAL_CV=false'; "
    "assert 'easyocr' not in sys.modules, 'easyocr should not be loaded when ENABLE_LOCAL_CV=false'; "
    "print('VLM_LIGHTWEIGHT_OK')"
)
res_vlm = subprocess.run(
    [sys.executable, "-c", vlm_check],
    env=vlm_env,
    capture_output=True,
    text=True,
)
assert res_vlm.returncode == 0, f"Lightweight VLM mode check failed: {res_vlm.stderr}"
assert "VLM_LIGHTWEIGHT_OK" in res_vlm.stdout
print("  [OK] ENABLE_LOCAL_CV=false skips loading torch/ultralytics/easyocr into RAM")

print("\n" + "=" * 70)
print("     ALL PHASE A AUTH & PERSISTENCE TESTS PASSED SUCCESSFULLY!    ")
print("=" * 70 + "\n")
