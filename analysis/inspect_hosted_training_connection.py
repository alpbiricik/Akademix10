import json
import os
import urllib.parse
import urllib.request
from pathlib import Path


def load_env(path: Path) -> None:
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key, value.strip().strip('"').strip("'"))


load_env(Path(__file__).parents[1] / "apps" / "api" / ".env")
base = os.environ["SUPABASE_URL"].rstrip("/")
key = os.environ["SUPABASE_PUBLISHABLE_KEY"]
password = os.environ["LEARNER_PLATFORM_COMPANY_PASSWORD"]


def authenticate(email: str) -> str:
    body = json.dumps({"email": email, "password": password}).encode()
    request = urllib.request.Request(
        f"{base}/auth/v1/token?grant_type=password",
        data=body,
        headers={"apikey": key, "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.load(response)["access_token"]


def select(token: str, table: str, query: str) -> list[dict]:
    request = urllib.request.Request(
        f"{base}/rest/v1/{table}?{query}",
        headers={"apikey": key, "Authorization": f"Bearer {token}"},
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.load(response)


def rpc(token: str, function_name: str, payload: dict):
    request = urllib.request.Request(
        f"{base}/rest/v1/rpc/{function_name}",
        data=json.dumps(payload).encode(),
        headers={
            "apikey": key,
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        },
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.load(response)


platform_token = authenticate("platform@akademx10.local")
learner_token = authenticate("learner@northwind.local")

imports = select(platform_token, "training_authoring_imports", "select=id,status,published_template_id,published_module_id,package_name&order=created_at.desc&limit=10")
latest_import_media = select(
    platform_token,
    "training_media_assets",
    f"select=id,import_id,original_file_name,byte_size,storage_path,upload_status&import_id=eq.{imports[0]['id']}&order=original_file_name.asc" if imports else "select=id&limit=0",
)
assignments = select(platform_token, "company_training_assignments", "select=id,company_id,template_id,module_id,status&order=created_at.desc&limit=20")
enrollments = select(learner_token, "learner_enrollments", "select=id,assignment_id,module_id,status&order=assigned_at.desc&limit=20")
existing_assignment_enrollment_result = rpc(
    platform_token,
    "enroll_active_company_learners",
    {"target_assignment_id": assignments[0]["id"]},
)
existing_session_id = rpc(
    learner_token,
    "start_my_training_session",
    {"target_enrollment_id": enrollments[0]["id"]},
)

print(json.dumps({
    "imports": imports,
    "latestImportMedia": latest_import_media,
    "assignmentCount": len(assignments),
    "assignments": assignments,
    "learnerEnrollmentCount": len(enrollments),
    "learnerEnrollments": enrollments,
    "existingAssignmentNewEnrollmentCount": existing_assignment_enrollment_result,
    "selectedEnrollmentSessionId": existing_session_id,
}, ensure_ascii=False, indent=2))
