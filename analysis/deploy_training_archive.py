import asyncio
import json
import os
import sys
import urllib.request
from pathlib import Path

from fastapi import BackgroundTasks, UploadFile


ROOT = Path(__file__).parents[1]
API_ROOT = ROOT / "apps" / "api"
sys.path.insert(0, str(API_ROOT))
os.chdir(API_ROOT)
os.environ["TRAINING_AUTHORING_AI_ENABLED"] = "false"

from app.core import config as _config  # noqa: E402,F401
from app.core.auth import get_current_principal  # noqa: E402
from app.db.database import get_database_settings  # noqa: E402
from app.db.supabase_rest import SupabaseUserClient  # noqa: E402
from app.routers import learner, platform  # noqa: E402
from app.schemas.dtos import CompanyTrainingAssignmentCreateDTO  # noqa: E402
from app.services.training_media_storage import training_media_storage  # noqa: E402


ARCHIVE = Path(r"C:\Users\ASUS\Downloads\Alp e Gönderilecek Dosyalar.rar")
NORTHWIND_COMPANY_ID = "00000000-0000-0000-0000-000000000101"


def authenticate(email: str) -> str:
    settings = get_database_settings()
    password = os.environ["LEARNER_PLATFORM_COMPANY_PASSWORD"]
    body = json.dumps({"email": email, "password": password}).encode()
    request = urllib.request.Request(
        f"{settings.supabase_url.rstrip('/')}/auth/v1/token?grant_type=password",
        data=body,
        headers={"apikey": settings.supabase_public_key, "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.load(response)["access_token"]


def publish_assign_and_verify(import_id: str, platform_principal) -> None:
    imported = platform.get_training_import(import_id, platform_principal)
    if imported.status != "published" and not imported.canPublish:
        issues = [{"code": issue.code, "severity": issue.severity, "message": issue.message} for issue in imported.issues]
        raise RuntimeError(f"Import is not publishable: {issues}")

    print(f"Publishing {len(imported.states)} states and {len(imported.mediaAssets)} media assets...", flush=True)
    published = platform.publish_training_import(import_id, platform_principal)
    if not published.template.id or not published.module.id:
        raise RuntimeError("Published training ids were not returned.")

    assignment = platform.create_assignment(
        CompanyTrainingAssignmentCreateDTO(
            companyId=NORTHWIND_COMPANY_ID,
            templateId=published.template.id,
            moduleId=published.module.id,
        ),
        platform_principal,
    )

    print("Authenticating learner and opening the selected training...", flush=True)
    learner_token = authenticate("learner@northwind.local")
    learner_principal = get_current_principal(f"Bearer {learner_token}")
    learner_client = SupabaseUserClient(learner_token)
    enrollments = learner_client.select(
        "learner_enrollments",
        f"select=id,status,module_id&learner_id=eq.{learner_principal.user_id}&module_id=eq.{published.module.id}&limit=1",
    )
    if not enrollments:
        raise RuntimeError("Published training did not create a learner enrollment.")
    session = learner.create_session(learner.CreateSessionRequest(enrollmentId=enrollments[0]["id"]), learner_principal)
    bundle = learner.get_session(session.id, learner_principal)
    video_states = [state for state in bundle.states if state.type == "video"]
    if not video_states or not all(state.mediaUrl and state.mediaUrl.startswith("http") for state in video_states):
        raise RuntimeError("Learner session did not resolve signed video URLs.")

    print(json.dumps({
        "importId": import_id,
        "templateId": published.template.id,
        "moduleId": published.module.id,
        "assignmentId": assignment["id"],
        "newEnrollmentCount": assignment["enrolledLearnerCount"],
        "enrollmentId": enrollments[0]["id"],
        "sessionId": session.id,
        "stateCount": len(bundle.states),
        "videoStateCount": len(video_states),
        "signedVideoCount": sum(1 for state in video_states if state.mediaUrl and state.mediaUrl.startswith("http")),
    }, indent=2), flush=True)


def main() -> None:
    print("Authenticating platform user...", flush=True)
    platform_token = authenticate("platform@akademx10.local")
    platform_principal = get_current_principal(f"Bearer {platform_token}")
    platform_client = SupabaseUserClient(platform_token)

    if "--resume-import" in sys.argv:
        argument_index = sys.argv.index("--resume-import")
        if argument_index + 1 >= len(sys.argv):
            raise RuntimeError("--resume-import requires an import id.")
        publish_assign_and_verify(sys.argv[argument_index + 1], platform_principal)
        return

    interrupted_imports = platform_client.select(
        "training_authoring_imports",
        "select=id,status,published_template_id,package_name&order=created_at.desc&limit=20",
    )
    for interrupted in interrupted_imports:
        if interrupted.get("published_template_id") or interrupted.get("package_name") != ARCHIVE.name:
            continue
        interrupted_import_id = str(interrupted["id"])
        print(f"Cleaning interrupted import {interrupted_import_id}...", flush=True)
        media_rows = platform_client.select(
            "training_media_assets",
            f"select=storage_provider,storage_bucket,storage_path&import_id=eq.{interrupted_import_id}",
        )
        cleanup_failures = []
        for media_row in media_rows:
            if media_row.get("storage_path"):
                try:
                    storage = training_media_storage(
                        provider=str(media_row.get("storage_provider") or "supabase"),
                        supabase_client=platform_client,
                        bucket=str(media_row.get("storage_bucket") or "training-media"),
                    )
                    storage.delete_object(str(media_row["storage_path"]))
                except Exception as error:
                    cleanup_failures.append((str(media_row["storage_path"]), type(error).__name__))
        if cleanup_failures:
            raise RuntimeError(f"Interrupted import media cleanup must be retried: {cleanup_failures}")
        platform_client.patch(
            "training_authoring_imports",
            f"id=eq.{interrupted_import_id}",
            {"status": "failed"},
        )
        platform_client.delete("training_authoring_imports", f"id=eq.{interrupted_import_id}")

    if "--cleanup-only" in sys.argv:
        print("Interrupted imports cleaned.", flush=True)
        return

    tasks = BackgroundTasks()
    source = ARCHIVE.open("rb")
    try:
        print(f"Queuing {ARCHIVE.name} ({ARCHIVE.stat().st_size} bytes)...", flush=True)
        draft = asyncio.run(platform.import_training_package(tasks, UploadFile(filename=ARCHIVE.name, file=source), platform_principal))
    finally:
        source.close()

    if len(tasks.tasks) != 1:
        raise RuntimeError("Import worker was not queued exactly once.")
    task = tasks.tasks[0]
    print(f"Import {draft.importId}: analyzing and uploading {ARCHIVE.name}...", flush=True)
    base_client_type = platform.SupabaseUserClient
    base_storage_factory = platform.training_media_storage

    class ProgressClient(base_client_type):
        def upload_storage_file(self, bucket, object_path, file_path, content_type):
            print(f"Uploading {file_path.name} ({file_path.stat().st_size} bytes)...", flush=True)
            try:
                result = super().upload_storage_file(bucket, object_path, file_path, content_type)
            except Exception as error:
                print(f"Upload failed: {type(error).__name__}, status={getattr(error, 'status_code', 'n/a')}", flush=True)
                raise
            print(f"Uploaded {file_path.name}.", flush=True)
            return result

    class ProgressStorage:
        def __init__(self, storage):
            self._storage = storage
            self.provider = storage.provider
            self.bucket = storage.bucket

        def upload_file(self, object_path, file_path, content_type):
            print(f"Uploading {file_path.name} ({file_path.stat().st_size} bytes) to {self.provider}...", flush=True)
            self._storage.upload_file(object_path, file_path, content_type)
            print(f"Uploaded {file_path.name}.", flush=True)

        def delete_object(self, object_path):
            return self._storage.delete_object(object_path)

        def create_signed_url(self, object_path, expires_in=3600):
            return self._storage.create_signed_url(object_path, expires_in)

    def progress_storage_factory(**kwargs):
        return ProgressStorage(base_storage_factory(**kwargs))

    platform.SupabaseUserClient = ProgressClient
    platform.training_media_storage = progress_storage_factory
    try:
        task.func(*task.args, **task.kwargs)
    finally:
        platform.SupabaseUserClient = base_client_type
        platform.training_media_storage = base_storage_factory

    publish_assign_and_verify(draft.importId, platform_principal)


if __name__ == "__main__":
    main()
