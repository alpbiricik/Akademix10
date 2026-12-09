import unittest
import asyncio
import io
import shutil
import tempfile
from types import SimpleNamespace
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from fastapi import HTTPException
from fastapi import BackgroundTasks, UploadFile

from app.core.auth import Principal
from app.routers import learner, platform
from app.schemas.dtos import (
    AuthoringModuleDraftDTO,
    AuthoringMediaAssetDTO,
    AuthoringStateDraftDTO,
    AuthoringTemplateDraftDTO,
    AuthoringTransitionDTO,
    CompanyTrainingAssignmentCreateDTO,
    TrainingImportDTO,
    TrainingImportUpdateDTO,
)


PLATFORM = Principal(user_id="00000000-0000-0000-0000-000000000001", role="platform", access_token="jwt")
LEARNER = Principal(
    user_id="00000000-0000-0000-0000-000000000002",
    role="learner",
    company_id="00000000-0000-0000-0000-000000000003",
    access_token="jwt",
)


class DraftClient:
    def __init__(self, *, status="draft"):
        draft = TrainingImportDTO(
            importId="00000000-0000-0000-0000-000000000010",
            status=status,
            template=AuthoringTemplateDraftDTO(title="Old"),
            module=AuthoringModuleDraftDTO(title="Old module"),
            states=[AuthoringStateDraftDTO(draftKey="final", order=1, title="Finish", type="final", completionRule="manual")],
            mediaAssets=[AuthoringMediaAssetDTO(
                assetKey="media", fileName="video.mp4", contentType="video/mp4",
                byteSize=5, sha256="0" * 64, storagePath="import/media/video.mp4", uploadStatus="uploaded",
            )],
            canPublish=True,
        )
        self.row = {"id": draft.importId, "status": status, "generated_draft": draft.model_dump(mode="json")}
        self.patches = []

    def select(self, table, query):
        if table == "training_authoring_imports":
            return [self.row]
        if table == "training_media_assets":
            return [{
                "asset_key": "media", "original_file_name": "video.mp4", "content_type": "video/mp4",
                "byte_size": 5, "sha256": "hash", "storage_path": "import/media/video.mp4", "upload_status": "uploaded",
            }]
        raise AssertionError(table)

    def patch(self, table, query, payload):
        self.patches.append((table, query, payload))
        self.row.update(payload)
        return [self.row]


class LearnerMediaClient:
    def __init__(self, media_url="storage://training-media/template/video.mp4"):
        self.signed = []
        self.media_url = media_url

    def select(self, table, query):
        if table == "training_sessions":
            return [{
                "id": "session", "module_id": "module", "template_id": "template",
                "learner_id": LEARNER.user_id, "company_id": LEARNER.company_id,
                "current_state_id": "state", "completed_state_ids": [], "status": "in_progress",
                "started_at": "2026-01-01T00:00:00Z", "updated_at": "2026-01-01T00:00:00Z",
            }]
        if table == "session_usage":
            return []
        if table == "training_states":
            return [{
                "id": "state", "module_id": "module", "order_index": 1, "title": "Video",
                "type": "video", "estimated_min": 1, "avatar_enabled": False,
                "avatar_budget_sec": 0, "prompt": "", "rubric": {}, "skill_tags": [],
                "completion_rule": {"type": "viewed"},
                "media_url": self.media_url,
            }]
        if table == "training_modules":
            return [{"id": "module", "template_id": "template", "title": "Module", "description": "", "duration_min": 1, "status": "active"}]
        if table == "training_templates":
            return [{
                "id": "template", "title": "Training", "description": "", "category": "Leadership",
                "estimated_duration_min": 1, "default_state_count": 1, "skill_tags": [], "status": "active",
                "created_by": PLATFORM.user_id, "version": "1.0", "avatar_policy": {},
            }]
        raise AssertionError(table)

    def create_storage_signed_url(self, bucket, object_path, expires_in):
        self.signed.append((bucket, object_path, expires_in))
        return "https://storage.test/signed-video"


class TrainingAuthoringRouteTests(unittest.TestCase):
    def test_assignment_enrolls_active_company_learners(self):
        class AssignmentClient:
            def __init__(self):
                self.rpc_calls = []

            def select(self, table, query):
                if table == "companies":
                    return [{"id": "company"}]
                if table == "training_modules":
                    return [{"id": "module", "template_id": "template", "status": "active"}]
                if table == "training_templates":
                    return [{"id": "template", "status": "active"}]
                if table == "company_training_assignments":
                    return []
                raise AssertionError(table)

            def insert(self, table, payload):
                self.inserted = (table, payload)
                return [{"id": "assignment", **payload}]

            def rpc(self, name, payload):
                self.rpc_calls.append((name, payload))
                return 2

        client = AssignmentClient()
        body = CompanyTrainingAssignmentCreateDTO(companyId="company", templateId="template", moduleId="module")
        with patch.object(platform, "_client", return_value=client):
            result = platform.create_assignment(body, PLATFORM)
        self.assertEqual(2, result["enrolledLearnerCount"])
        self.assertEqual([("enroll_active_company_learners", {"target_assignment_id": "assignment"})], client.rpc_calls)

    def test_session_start_uses_selected_enrollment(self):
        class SessionClient:
            def __init__(self):
                self.rpc_calls = []

            def select(self, table, query):
                self.query = query
                if table == "learner_enrollments":
                    return [{"id": "selected-enrollment", "status": "not_started"}]
                raise AssertionError(table)

            def rpc(self, name, payload):
                self.rpc_calls.append((name, payload))
                return "selected-session"

        client = SessionClient()
        body = learner.CreateSessionRequest(enrollmentId="selected-enrollment")
        with patch.object(learner, "_client", return_value=client), patch.object(learner, "_load_session", return_value="loaded") as load:
            result = learner.create_session(body, LEARNER)
        self.assertEqual("loaded", result)
        self.assertIn("id=eq.selected-enrollment", client.query)
        self.assertEqual([("start_my_training_session", {"target_enrollment_id": "selected-enrollment"})], client.rpc_calls)
        load.assert_called_once_with(client, "selected-session", LEARNER)

    def test_session_start_rejects_an_unowned_enrollment(self):
        class EmptyClient:
            def select(self, table, query):
                return []

        with patch.object(learner, "_client", return_value=EmptyClient()):
            with self.assertRaises(HTTPException) as raised:
                learner.create_session(learner.CreateSessionRequest(enrollmentId="other-enrollment"), LEARNER)
        self.assertEqual(404, raised.exception.status_code)

    def test_connection_migration_enforces_platform_and_learner_ownership(self):
        migration = (Path(__file__).parents[3] / "supabase" / "migrations" / "0013_assignment_enrollment_session_connection.sql").read_text(encoding="utf-8").lower()
        self.assertIn("if not public.is_platform_user()", migration)
        self.assertIn("enrollment_row.learner_id <> auth.uid()", migration)
        self.assertIn("and status = 'active'", migration)
        self.assertIn("on conflict (assignment_id, learner_id) do nothing", migration)

    def test_large_import_is_queued_before_blocking_analysis(self):
        class QueueClient:
            def insert(self, table, payload):
                self.table = table
                self.payload = payload
                return [payload]

        client = QueueClient()
        tasks = BackgroundTasks()
        upload = UploadFile(filename="training.zip", file=io.BytesIO(b"PK-small-test"))
        with patch.object(platform, "_client", return_value=client):
            result = asyncio.run(platform.import_training_package(tasks, upload, PLATFORM))
        self.assertEqual("processing", result.status)
        self.assertEqual("training_authoring_imports", client.table)
        self.assertEqual("queued", client.payload["source_manifest"]["stage"])
        self.assertEqual(1, len(tasks.tasks))
        queued = tasks.tasks[0]
        self.assertIs(queued.func, platform._process_training_import)
        shutil.rmtree(queued.args[3], ignore_errors=True)

    def test_private_media_rls_has_session_owned_learner_path(self):
        migration = (Path(__file__).parents[3] / "supabase" / "migrations" / "0012_training_authoring_import.sql").read_text(encoding="utf-8").lower()
        self.assertIn("security definer", migration)
        self.assertIn("session_row.learner_id = auth.uid()", migration)
        self.assertIn("assignment.status = 'active'", migration)
        self.assertIn("can_access_training_media(asset.template_id, asset.module_id)", migration)

    def test_stale_processing_import_is_recovered_as_failed(self):
        client = DraftClient(status="processing")
        client.row["updated_at"] = (datetime.now(timezone.utc) - timedelta(seconds=platform.PROCESSING_STALE_SECONDS + 5)).isoformat()
        with patch.object(platform, "_cleanup_stale_upload_directories") as cleanup:
            recovered = platform._recover_stale_import(client, client.row)
        self.assertEqual("failed", recovered["status"])
        self.assertEqual("processing_interrupted", recovered["validation_issues"][0]["code"])
        self.assertIn("status=eq.processing", client.patches[-1][1])
        self.assertIn("updated_at=eq.", client.patches[-1][1])
        cleanup.assert_called_once_with(client.row["id"])

    def test_stale_cleanup_only_removes_the_matching_import_directory(self):
        import_id = "00000000-0000-0000-0000-000000000010"
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            matching = root / f"akademx-upload-{import_id}-active"
            unrelated = root / "akademx-upload-another-import"
            matching.mkdir()
            unrelated.mkdir()
            with patch.object(platform.tempfile, "gettempdir", return_value=temporary):
                platform._cleanup_stale_upload_directories(import_id)
            self.assertFalse(matching.exists())
            self.assertTrue(unrelated.exists())

    def test_heartbeat_wins_stale_recovery_race_without_cleanup(self):
        class RaceClient(DraftClient):
            def patch(self, table, query, payload):
                self.patches.append((table, query, payload))
                self.row["updated_at"] = datetime.now(timezone.utc).isoformat()
                return []

        client = RaceClient(status="processing")
        client.row["updated_at"] = (datetime.now(timezone.utc) - timedelta(seconds=platform.PROCESSING_STALE_SECONDS + 5)).isoformat()
        with patch.object(platform, "_cleanup_stale_upload_directories") as cleanup:
            recovered = platform._recover_stale_import(client, client.row)
        self.assertEqual("processing", recovered["status"])
        cleanup.assert_not_called()

    def test_platform_can_edit_only_reviewable_draft_fields(self):
        client = DraftClient()
        body = TrainingImportUpdateDTO(
            template=AuthoringTemplateDraftDTO(title="Edited"),
            module=AuthoringModuleDraftDTO(title="Edited module"),
            states=[
                AuthoringStateDraftDTO(
                    draftKey="video",
                    order=1,
                    title="Video",
                    type="video",
                    completionRule="viewed",
                    mediaAssetKey="media",
                    transitions=[AuthoringTransitionDTO(targetDraftKey="final")],
                ),
                AuthoringStateDraftDTO(draftKey="final", order=2, title="Finish", type="final", completionRule="manual"),
            ],
        )
        with patch.object(platform, "_client", return_value=client):
            result = platform.update_training_import(client.row["id"], body, PLATFORM)
        self.assertEqual("Edited", result.template.title)
        self.assertTrue(result.canPublish)
        self.assertEqual("training_authoring_imports", client.patches[0][0])

    def test_published_import_cannot_be_edited(self):
        client = DraftClient(status="published")
        body = TrainingImportUpdateDTO(
            template=AuthoringTemplateDraftDTO(title="Edited"),
            module=AuthoringModuleDraftDTO(title="Edited module"),
            states=[AuthoringStateDraftDTO(draftKey="final", order=1, title="Finish", type="final", completionRule="manual")],
        )
        with patch.object(platform, "_client", return_value=client):
            with self.assertRaises(HTTPException) as raised:
                platform.update_training_import(client.row["id"], body, PLATFORM)
        self.assertEqual(409, raised.exception.status_code)

    def test_learner_bundle_resolves_private_media_with_user_jwt(self):
        client = LearnerMediaClient()
        bundle = learner._load_session_data(client, "session", LEARNER)
        self.assertEqual("https://storage.test/signed-video", bundle.states[0].mediaUrl)
        self.assertEqual([("training-media", "template/video.mp4", 3600)], client.signed)

    def test_learner_bundle_resolves_private_r2_media_after_session_authorization(self):
        client = LearnerMediaClient("r2://akademx10-training-media/template/video.mp4")

        class R2Signer:
            def create_signed_url(self, object_path, expires_in):
                self.call = (object_path, expires_in)
                return "https://r2.test/signed-video"

        signer = R2Signer()
        with patch.object(learner, "training_media_storage", return_value=signer) as storage_factory:
            bundle = learner._load_session_data(client, "session", LEARNER)

        self.assertEqual("https://r2.test/signed-video", bundle.states[0].mediaUrl)
        storage_factory.assert_called_once_with(
            provider="r2",
            supabase_client=client,
            bucket="akademx10-training-media",
        )
        self.assertEqual(("template/video.mp4", 3600), signer.call)

    def test_r2_migration_preserves_metadata_rls_and_builds_provider_urls(self):
        migration = (Path(__file__).parents[3] / "supabase" / "migrations" / "0014_training_media_provider.sql").read_text(encoding="utf-8").lower()
        self.assertIn("add column if not exists storage_provider", migration)
        self.assertIn("check (storage_provider in ('supabase', 'r2'))", migration)
        self.assertIn("training_media_assets_provider_object_uidx", migration)
        self.assertIn("new.media_url := case", migration)
        self.assertNotIn("disable row level security", migration)

    def test_authoring_publish_grants_insert_without_bypassing_rls(self):
        migration = (Path(__file__).parents[3] / "supabase" / "migrations" / "0016_grant_platform_authoring_inserts.sql").read_text(encoding="utf-8").lower()
        self.assertIn("grant insert on public.training_templates, public.training_modules, public.training_states", migration)
        self.assertNotIn("disable row level security", migration)
        policies = (Path(__file__).parents[3] / "supabase" / "migrations" / "0002_rls_policies.sql").read_text(encoding="utf-8").lower()
        self.assertIn("create policy platform_manage_templates", policies)
        self.assertIn("create policy platform_manage_modules", policies)
        self.assertIn("create policy platform_manage_states", policies)

    def test_platform_assignment_writes_remain_rls_guarded(self):
        migration = (Path(__file__).parents[3] / "supabase" / "migrations" / "0017_grant_platform_assignment_writes.sql").read_text(encoding="utf-8").lower()
        self.assertIn("grant insert on public.company_training_assignments", migration)
        self.assertIn("grant update(status, starts_at, due_at)", migration)
        self.assertNotIn("disable row level security", migration)
        policies = (Path(__file__).parents[3] / "supabase" / "migrations" / "0002_rls_policies.sql").read_text(encoding="utf-8").lower()
        self.assertIn("create policy platform_manage_assignments", policies)

    def test_ai_state_greeting_migration_only_marks_first_conversation_state(self):
        migration = (Path(__file__).parents[3] / "supabase" / "migrations" / "0018_mark_first_ai_state_greeting.sql").read_text(encoding="utf-8").lower()
        self.assertIn("row_number() over (partition by module_id order by order_index, id)", migration)
        self.assertIn("'{greetlearner}'", migration)
        self.assertIn("conversation_rank = 1", migration)
        self.assertNotIn("disable row level security", migration)

    def test_ai_state_continuity_migration_removes_legacy_greeting_instruction(self):
        migration = (Path(__file__).parents[3] / "supabase" / "migrations" / "0019_remove_repeated_ai_state_greetings.sql").read_text(encoding="utf-8").lower()
        self.assertIn("conversationinstructions", migration)
        self.assertIn("katılımcıyı profilindeki adıyla doğal biçimde karşıla", migration)
        self.assertIn("conversation_rank > 1", migration)
        self.assertNotIn("disable row level security", migration)

    def test_ai_state_name_transition_migration_preserves_name_without_welcome(self):
        migration = (Path(__file__).parents[3] / "supabase" / "migrations" / "0020_use_learner_name_in_ai_state_transitions.sql").read_text(encoding="utf-8").lower()
        self.assertIn("katılımcının profil adını doğal bir geçişte", migration)
        self.assertIn("selamlama, hoş geldin veya yeniden tanışma", migration)
        self.assertIn("conversation_rank > 1", migration)
        self.assertNotIn("disable row level security", migration)

    def test_specific_session_restart_is_owned_and_module_agnostic(self):
        migration = (Path(__file__).parents[3] / "supabase" / "migrations" / "0021_restart_specific_training_session.sql").read_text(encoding="utf-8").lower()
        self.assertIn("restart_my_training_session(target_session_id uuid)", migration)
        self.assertIn("and learner_id = auth.uid()", migration)
        self.assertIn("where module_id = target_session.module_id", migration)
        self.assertIn("where id = target_session.enrollment_id", migration)
        self.assertIn("delete from public.session_answers where session_id = target_session.id", migration)
        self.assertNotIn("00000000-0000-0000-0000-000000000501", migration)
        self.assertNotIn("disable row level security", migration)

    def test_restart_hardening_requires_active_learner_membership_and_preserves_usage(self):
        migration = (Path(__file__).parents[3] / "supabase" / "migrations" / "0022_harden_session_restart.sql").read_text(encoding="utf-8").lower()
        self.assertIn("learner.role = 'learner'", migration)
        self.assertIn("learner.status = 'active'", migration)
        self.assertIn("membership.status = 'active'", migration)
        self.assertIn("membership.company_id = target_session.company_id", migration)
        self.assertIn("assignment.status = 'active'", migration)
        self.assertNotIn("delete from public.session_cost_logs", migration)
        self.assertNotIn("delete from public.session_event_logs", migration)
        self.assertNotIn("update public.session_usage", migration)
        self.assertNotIn("disable row level security", migration)

    def test_restart_creates_a_new_attempt_and_rejects_overdue_enrollment(self):
        migration = (Path(__file__).parents[3] / "supabase" / "migrations" / "0023_restart_as_new_attempt.sql").read_text(encoding="utf-8").lower()
        self.assertIn("enrollment.status in ('not_started', 'in_progress', 'completed')", migration)
        self.assertIn("insert into public.training_sessions", migration)
        self.assertIn("restarted_from_session_id", migration)
        self.assertIn("insert into public.session_usage", migration)
        self.assertNotIn("delete from public.session_cost_logs", migration)
        self.assertNotIn("delete from public.session_event_logs", migration)
        self.assertNotIn("update public.session_usage", migration)
        self.assertNotIn("disable row level security", migration)

    def test_restart_is_idempotent_and_supersedes_the_old_active_attempt(self):
        migration = (Path(__file__).parents[3] / "supabase" / "migrations" / "0024_idempotent_restart_attempt.sql").read_text(encoding="utf-8").lower()
        self.assertIn("'abandoned'", migration)
        self.assertIn("metadata ->> 'restarted_from_session_id' = target_session.id::text", migration)
        self.assertIn("if restarted_session.id is not null", migration)
        self.assertIn("then 'completed' else 'abandoned'", migration)
        self.assertNotIn("delete from public.session_cost_logs", migration)
        self.assertNotIn("disable row level security", migration)

    def test_abandoned_attempt_cannot_be_reactivated_through_learner_rls(self):
        migration = (Path(__file__).parents[3] / "supabase" / "migrations" / "0025_protect_abandoned_sessions.sql").read_text(encoding="utf-8").lower()
        self.assertIn("drop policy if exists learner_update_own_session_progress", migration)
        self.assertIn("using (", migration)
        self.assertIn("with check (", migration)
        self.assertGreaterEqual(migration.count("status <> 'abandoned'"), 2)
        self.assertIn("public.is_learner_user_for(learner_id)", migration)
        self.assertNotIn("disable row level security", migration)

    def test_specific_restart_calls_owned_session_rpc_and_clears_ephemeral_state(self):
        class RestartClient:
            def __init__(self):
                self.calls = []

            def rpc(self, function_name, payload):
                self.calls.append((function_name, payload))
                return "session-2"

        client = RestartClient()
        session = SimpleNamespace(id="session-1")
        restarted_session = SimpleNamespace(id="session-2")
        with patch.object(learner, "_load_session", return_value=restarted_session), \
             patch("app.services.avatar_delivery.cancel_deliveries") as cancel_deliveries, \
             patch("app.services.prepared_opening.cancel_prepared_openings") as cancel_openings, \
             patch("app.services.voice_poc_metrics.voice_poc_metrics.reset_session") as reset_metrics, \
             patch("app.services.scoring_repository.reset_session_scoring_store") as reset_scoring:
            restarted = learner._restart_session(client, session, LEARNER)

        self.assertIs(restarted, restarted_session)
        self.assertEqual([("restart_my_training_session", {"target_session_id": "session-1"})], client.calls)
        for cleanup in (cancel_deliveries, cancel_openings, reset_metrics, reset_scoring):
            self.assertEqual({call.args[0] for call in cleanup.call_args_list}, {"session-1", "session-2"})

    def test_learner_bundle_reuses_one_r2_client_per_bucket(self):
        class TwoVideoClient(LearnerMediaClient):
            def select(self, table, query):
                rows = super().select(table, query)
                if table != "training_states":
                    return rows
                second = {**rows[0], "id": "state-2", "order_index": 2, "media_url": "r2://akademx10-training-media/template/video-2.mp4"}
                return [rows[0], second]

        class R2Signer:
            def __init__(self):
                self.calls = []

            def create_signed_url(self, object_path, expires_in):
                self.calls.append((object_path, expires_in))
                return f"https://r2.test/{object_path}"

        client = TwoVideoClient("r2://akademx10-training-media/template/video-1.mp4")
        signer = R2Signer()
        with patch.object(learner, "training_media_storage", return_value=signer) as storage_factory:
            bundle = learner._load_session_data(client, "session", LEARNER)

        self.assertEqual(2, len(bundle.states))
        storage_factory.assert_called_once()
        self.assertEqual([("template/video-1.mp4", 3600), ("template/video-2.mp4", 3600)], signer.calls)

    def test_failed_provider_cleanup_preserves_asset_metadata_for_retry(self):
        class CleanupClient:
            def __init__(self):
                self.deleted = []
                self.patched = []

            def delete(self, table, query):
                self.deleted.append((table, query))

            def patch(self, table, query, payload):
                self.patched.append((table, query, payload))

        class CleanupStorage:
            def delete_object(self, object_path):
                if object_path == "failed.mp4":
                    raise RuntimeError("provider unavailable")

        client = CleanupClient()
        platform._cleanup_created_media(
            client,
            CleanupStorage(),
            [("asset-ok", "ok.mp4"), ("asset-failed", "failed.mp4")],
        )

        self.assertEqual([("training_media_assets", "id=eq.asset-ok")], client.deleted)
        self.assertEqual(
            [("training_media_assets", "id=eq.asset-failed", {"upload_status": "failed"})],
            client.patched,
        )


if __name__ == "__main__":
    unittest.main()
