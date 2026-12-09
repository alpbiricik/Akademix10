import hashlib
import os
import re
import shutil
import tempfile
import threading
from pathlib import Path
from datetime import datetime, timezone
from uuid import uuid4

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, Query, UploadFile

from app.core.auth import Principal, require_role
from app.db.supabase_mappers import company_from_row, template_from_row, usage_from_row
from app.db.supabase_rest import SupabaseRequestError, SupabaseUserClient, query_param
from app.schemas.dtos import AuthoringIssueDTO, CompanyDTO, CompanyTrainingAssignmentCreateDTO, PlatformAggregateReportDTO, TrainingImportDTO, TrainingImportUpdateDTO, TrainingTemplateDTO
from app.services.training_archive_service import ArchiveValidationError, MAX_ARCHIVE_BYTES, analyze_training_archive, validate_draft
from app.services.training_authoring_provider import configured_training_authoring_provider
from app.services.training_media_storage import TrainingMediaStorageError, training_media_signed_url_ttl, training_media_storage

router = APIRouter(prefix="/api/platform", tags=["platform"])
TRAINING_MEDIA_BUCKET = "training-media"
PROCESSING_STALE_SECONDS = int(os.getenv("TRAINING_IMPORT_STALE_SECONDS", "1800"))
PROCESSING_HEARTBEAT_SECONDS = max(5, min(60, PROCESSING_STALE_SECONDS // 3))


class ProcessingLeaseLost(RuntimeError):
    pass


def _client(principal: Principal) -> SupabaseUserClient:
    if not principal.access_token:
        raise HTTPException(status_code=401, detail="Missing user access token.")
    return SupabaseUserClient(principal.access_token)


def _import_from_row(row: dict[str, object], media_rows: list[dict[str, object]]) -> TrainingImportDTO:
    draft = TrainingImportDTO.model_validate(row.get("generated_draft") or {})
    draft.status = str(row.get("status") or draft.status)  # type: ignore[assignment]
    stored_issues = row.get("validation_issues")
    if isinstance(stored_issues, list):
        draft.issues = [AuthoringIssueDTO.model_validate(issue) for issue in stored_issues]
    source_manifest = row.get("source_manifest")
    if isinstance(source_manifest, dict):
        draft.processingStage = str(source_manifest.get("stage") or "") or None
        draft.totalMediaCount = int(source_manifest.get("mediaCount") or 0)
        draft.uploadedMediaCount = int(source_manifest.get("uploadedMediaCount") or 0)
    draft.template.id = str(row["published_template_id"]) if row.get("published_template_id") else None
    draft.module.id = str(row["published_module_id"]) if row.get("published_module_id") else None
    stored = {str(item["asset_key"]): item for item in media_rows}
    for asset in draft.mediaAssets:
        item = stored.get(asset.assetKey)
        if item:
            asset.storagePath = str(item.get("storage_path") or "") or None
            asset.uploadStatus = str(item.get("upload_status") or "pending")  # type: ignore[assignment]
    draft.canPublish = draft.status == "draft" and not any(issue.severity == "error" for issue in draft.issues) and all(asset.uploadStatus == "uploaded" for asset in draft.mediaAssets)
    return draft


def _load_import(client: SupabaseUserClient, import_id: str) -> tuple[dict[str, object], list[dict[str, object]]]:
    rows = client.select("training_authoring_imports", f"select=*&id=eq.{import_id}&limit=1")
    if not rows:
        raise HTTPException(status_code=404, detail="Training import not found.")
    row = _recover_stale_import(client, rows[0])
    media = client.select("training_media_assets", f"select=*&import_id=eq.{import_id}&order=original_file_name.asc")
    return row, media


def _recover_stale_import(client: SupabaseUserClient, row: dict[str, object]) -> dict[str, object]:
    if row.get("status") != "processing":
        return row
    raw_timestamp = row.get("updated_at") or row.get("created_at")
    if not isinstance(raw_timestamp, str):
        return row
    try:
        updated_at = datetime.fromisoformat(raw_timestamp.replace("Z", "+00:00"))
    except ValueError:
        return row
    if (datetime.now(timezone.utc) - updated_at.astimezone(timezone.utc)).total_seconds() <= PROCESSING_STALE_SECONDS:
        return row
    issue = {
        "code": "processing_interrupted",
        "severity": "error",
        "message": "Import processing was interrupted. Delete this failed import and upload the package again.",
    }
    updated = client.patch(
        "training_authoring_imports",
        f"id=eq.{row['id']}&status=eq.processing&updated_at=eq.{query_param(raw_timestamp)}",
        {"status": "failed", "validation_issues": [issue], "updated_at": datetime.now(timezone.utc).isoformat()},
    )
    if updated:
        _cleanup_stale_upload_directories(str(row["id"]))
        return updated[0]
    latest = client.select("training_authoring_imports", f"select=*&id=eq.{row['id']}&limit=1")
    return latest[0] if latest else row


def _cleanup_stale_upload_directories(import_id: str) -> None:
    temporary_root = Path(tempfile.gettempdir()).resolve()
    for candidate in temporary_root.glob(f"akademx-upload-{import_id}-*"):
        try:
            resolved = candidate.resolve()
            if resolved.parent != temporary_root or not resolved.is_dir():
                continue
            shutil.rmtree(resolved, ignore_errors=True)
        except OSError:
            continue


def _patch_processing_import(client: SupabaseUserClient, import_id: str, payload: dict[str, object]) -> dict[str, object]:
    updated = client.patch(
        "training_authoring_imports",
        f"id=eq.{import_id}&status=eq.processing",
        {**payload, "updated_at": datetime.now(timezone.utc).isoformat()},
    )
    if not updated:
        raise ProcessingLeaseLost("Training import processing lease was lost.")
    return updated[0]


def _cleanup_created_media(client: SupabaseUserClient, media_storage, created_assets: list[tuple[str, str]]) -> None:
    """Delete metadata only after its object is confirmed deleted.

    A provider failure leaves the row available for a later cleanup retry instead
    of creating an untraceable, billable orphan object.
    """
    for asset_id, storage_path in created_assets:
        try:
            media_storage.delete_object(storage_path)
            client.delete("training_media_assets", f"id=eq.{asset_id}")
        except Exception:
            try:
                client.patch("training_media_assets", f"id=eq.{asset_id}", {"upload_status": "failed"})
            except Exception:
                pass


def _process_training_import(
    access_token: str,
    import_id: str,
    package_path: Path,
    upload_root: Path,
    file_name: str,
    package_bytes: int,
) -> None:
    client = SupabaseUserClient(access_token)
    media_storage = None
    media_paths: dict[str, Path] = {}
    created_assets: list[tuple[str, str]] = []
    heartbeat_stop = threading.Event()
    lease_lost = threading.Event()
    heartbeat: threading.Thread | None = None
    try:
        media_storage = training_media_storage(supabase_client=client)
        _patch_processing_import(client, import_id, {
            "source_manifest": {
                "packageName": file_name,
                "packageBytes": package_bytes,
                "stage": "analyzing",
            },
        })

        heartbeat_client = SupabaseUserClient(access_token)

        def renew_processing_lease() -> None:
            while not heartbeat_stop.wait(PROCESSING_HEARTBEAT_SECONDS):
                try:
                    updated = heartbeat_client.patch(
                        "training_authoring_imports",
                        f"id=eq.{import_id}&status=eq.processing",
                        {"updated_at": datetime.now(timezone.utc).isoformat()},
                    )
                    if not updated:
                        lease_lost.set()
                        return
                except Exception:
                    # A transient heartbeat failure cannot authorize the worker
                    # to overwrite a later failed/deleted status. Every material
                    # update below still compares status=processing.
                    continue

        heartbeat = threading.Thread(target=renew_processing_lease, daemon=True, name=f"training-import-{import_id}")
        heartbeat.start()
        draft, media_paths = analyze_training_archive(
            package_path,
            import_id=import_id,
            provider=configured_training_authoring_provider(),
        )
        if lease_lost.is_set():
            raise ProcessingLeaseLost("Training import processing lease was lost during analysis.")
        _patch_processing_import(client, import_id, {
            "source_manifest": {
                "packageName": file_name,
                "packageBytes": package_bytes,
                "mediaCount": len(draft.mediaAssets),
                "uploadedMediaCount": 0,
                "stage": "uploading_media",
            },
            "generated_draft": draft.model_dump(mode="json"),
            "validation_issues": [issue.model_dump(mode="json") for issue in draft.issues],
        })
        for index, asset in enumerate(draft.mediaAssets, start=1):
            if lease_lost.is_set():
                raise ProcessingLeaseLost("Training import processing lease was lost during media upload.")
            source = media_paths[asset.assetKey]
            safe_name = re.sub(r"[^A-Za-z0-9._-]+", "-", _ascii_storage_name(asset.fileName)).strip("-")
            storage_path = f"{import_id}/{asset.assetKey}/{safe_name}"
            asset_rows = client.insert("training_media_assets", {
                "import_id": import_id,
                "asset_key": asset.assetKey,
                "original_file_name": asset.fileName,
                "content_type": asset.contentType,
                "byte_size": asset.byteSize,
                "sha256": asset.sha256,
                "storage_provider": media_storage.provider,
                "storage_bucket": media_storage.bucket,
                "storage_path": storage_path,
                "upload_status": "pending",
            })
            if not asset_rows:
                raise RuntimeError("Media asset record could not be created.")
            # Record the intended object before the request. If the connection
            # fails after the provider accepted the body, cleanup still attempts it.
            created_assets.append((str(asset_rows[0]["id"]), storage_path))
            media_storage.upload_file(storage_path, source, asset.contentType)
            if lease_lost.is_set():
                raise ProcessingLeaseLost("Training import processing lease was lost during media upload.")
            client.patch("training_media_assets", f"id=eq.{asset_rows[0]['id']}", {"upload_status": "uploaded"})
            asset.storagePath = storage_path
            asset.uploadStatus = "uploaded"
            _patch_processing_import(client, import_id, {
                "source_manifest": {
                    "packageName": file_name,
                    "packageBytes": package_bytes,
                    "mediaCount": len(draft.mediaAssets),
                    "uploadedMediaCount": index,
                    "stage": "uploading_media",
                },
            })
        draft.canPublish = draft.canPublish and all(asset.uploadStatus == "uploaded" for asset in draft.mediaAssets)
        draft.status = "draft" if draft.canPublish else "invalid"
        _patch_processing_import(client, import_id, {
            "status": draft.status,
            "source_manifest": {
                "packageName": file_name,
                "packageBytes": package_bytes,
                "mediaCount": len(draft.mediaAssets),
                "uploadedMediaCount": len(draft.mediaAssets),
                "stage": "ready_for_review",
            },
            "generated_draft": draft.model_dump(mode="json"),
            "validation_issues": [issue.model_dump(mode="json") for issue in draft.issues],
        })
    except ArchiveValidationError as error:
        issue = {"code": "archive_validation_failed", "severity": "error", "message": str(error)}
        try:
            _patch_processing_import(client, import_id, {
                "status": "invalid",
                "validation_issues": [issue],
                "source_manifest": {"packageName": file_name, "packageBytes": package_bytes, "stage": "validation_failed"},
            })
        except ProcessingLeaseLost:
            pass
    except ProcessingLeaseLost:
        if media_storage:
            _cleanup_created_media(client, media_storage, created_assets)
    except Exception:
        if media_storage:
            _cleanup_created_media(client, media_storage, created_assets)
        try:
            _patch_processing_import(client, import_id, {
                "status": "failed",
                "source_manifest": {"packageName": file_name, "packageBytes": package_bytes, "stage": "failed"},
                "validation_issues": [{"code": "processing_failed", "severity": "error", "message": "Training package processing failed."}],
            })
        except ProcessingLeaseLost:
            pass
    finally:
        heartbeat_stop.set()
        if heartbeat:
            heartbeat.join(timeout=2)
        if media_paths:
            shutil.rmtree(next(iter(media_paths.values())).parents[1], ignore_errors=True)
        shutil.rmtree(upload_root, ignore_errors=True)


@router.post("/templates/import-package", response_model=TrainingImportDTO, status_code=202)
async def import_training_package(
    background_tasks: BackgroundTasks,
    archive: UploadFile = File(...),
    principal: Principal = Depends(require_role("platform")),
) -> TrainingImportDTO:
    file_name = Path(archive.filename or "training-package.zip").name
    if Path(file_name).suffix.lower() not in {".zip", ".rar"}:
        raise HTTPException(status_code=422, detail="Training package must be ZIP or RAR.")
    digest = hashlib.sha256()
    total = 0
    import_id = str(uuid4())
    upload_root = Path(tempfile.mkdtemp(prefix=f"akademx-upload-{import_id}-"))
    package_path = upload_root / file_name
    try:
        with package_path.open("wb") as output:
            while chunk := await archive.read(1024 * 1024):
                total += len(chunk)
                if total > MAX_ARCHIVE_BYTES:
                    raise HTTPException(status_code=413, detail="Training package exceeds the upload limit.")
                digest.update(chunk)
                output.write(chunk)
        placeholder = TrainingImportDTO(
            importId=import_id,
            status="processing",
            template={"title": Path(file_name).stem},
            module={"title": Path(file_name).stem},
            states=[],
            mediaAssets=[],
            issues=[],
            canPublish=False,
            processingStage="queued",
        )
        inserted = _client(principal).insert("training_authoring_imports", {
            "id": import_id,
            "created_by": principal.user_id,
            "package_name": file_name,
            "package_sha256": digest.hexdigest(),
            "status": "processing",
            "source_manifest": {"packageName": file_name, "packageBytes": total, "stage": "queued"},
            "generated_draft": placeholder.model_dump(mode="json"),
            "validation_issues": [],
        })
        if not inserted:
            raise HTTPException(status_code=502, detail="Training import could not be created.")
        background_tasks.add_task(
            _process_training_import,
            principal.access_token,
            import_id,
            package_path,
            upload_root,
            file_name,
            total,
        )
        return placeholder
    except Exception:
        shutil.rmtree(upload_root, ignore_errors=True)
        raise


def _ascii_storage_name(value: str) -> str:
    return value.translate(str.maketrans({"ı": "i", "İ": "I", "ş": "s", "Ş": "S", "ğ": "g", "Ğ": "G", "ü": "u", "Ü": "U", "ö": "o", "Ö": "O", "ç": "c", "Ç": "C"}))


@router.get("/template-imports/{import_id}", response_model=TrainingImportDTO)
def get_training_import(import_id: str, principal: Principal = Depends(require_role("platform"))) -> TrainingImportDTO:
    row, media = _load_import(_client(principal), import_id)
    return _import_from_row(row, media)


@router.get("/template-imports", response_model=list[TrainingImportDTO])
def list_training_imports(
    limit: int = Query(default=20, ge=1, le=50),
    principal: Principal = Depends(require_role("platform")),
) -> list[TrainingImportDTO]:
    client = _client(principal)
    rows = client.select("training_authoring_imports", f"select=*&order=created_at.desc&limit={limit}")
    return [
        _import_from_row(
            _recover_stale_import(client, row),
            client.select("training_media_assets", f"select=*&import_id=eq.{row['id']}&order=original_file_name.asc"),
        )
        for row in rows
    ]


@router.delete("/template-imports/{import_id}")
def delete_training_import(import_id: str, principal: Principal = Depends(require_role("platform"))) -> dict[str, bool]:
    client = _client(principal)
    row, media = _load_import(client, import_id)
    if row.get("status") in {"processing", "published"}:
        raise HTTPException(status_code=409, detail="Processing or published imports cannot be deleted.")
    try:
        for asset in media:
            if asset.get("storage_path"):
                storage = training_media_storage(
                    provider=str(asset.get("storage_provider") or "supabase"),
                    supabase_client=client,
                    bucket=str(asset.get("storage_bucket") or TRAINING_MEDIA_BUCKET),
                )
                storage.delete_object(str(asset["storage_path"]))
    except Exception as error:
        raise HTTPException(status_code=502, detail="Training media cleanup failed; import was preserved for retry.") from error
    deleted = client.delete("training_authoring_imports", f"id=eq.{import_id}")
    if not deleted:
        raise HTTPException(status_code=502, detail="Training import could not be deleted.")
    return {"deleted": True}


@router.patch("/template-imports/{import_id}", response_model=TrainingImportDTO)
def update_training_import(
    import_id: str,
    body: TrainingImportUpdateDTO,
    principal: Principal = Depends(require_role("platform")),
) -> TrainingImportDTO:
    client = _client(principal)
    row, media = _load_import(client, import_id)
    if row.get("status") in {"published", "processing"}:
        raise HTTPException(status_code=409, detail="Only draft or invalid imports can be edited.")
    existing = _import_from_row(row, media)
    draft = TrainingImportDTO(
        importId=import_id,
        status="draft",
        template=body.template,
        module=body.module,
        states=body.states,
        mediaAssets=existing.mediaAssets,
        issues=existing.issues,
    )
    draft = validate_draft(draft)
    draft.canPublish = draft.canPublish and all(asset.uploadStatus == "uploaded" for asset in draft.mediaAssets)
    draft.status = "draft" if draft.canPublish else "invalid"
    updated = client.patch(
        "training_authoring_imports",
        f"id=eq.{import_id}",
        {
            "status": draft.status,
            "generated_draft": draft.model_dump(mode="json"),
            "validation_issues": [issue.model_dump(mode="json") for issue in draft.issues],
        },
    )
    if not updated:
        raise HTTPException(status_code=502, detail="Training draft could not be updated.")
    return draft


@router.post("/template-imports/{import_id}/validate", response_model=TrainingImportDTO)
def validate_training_import(import_id: str, principal: Principal = Depends(require_role("platform"))) -> TrainingImportDTO:
    client = _client(principal)
    row, media = _load_import(client, import_id)
    draft = validate_draft(_import_from_row(row, media))
    draft.canPublish = draft.canPublish and all(asset.uploadStatus == "uploaded" for asset in draft.mediaAssets)
    draft.status = "draft" if draft.canPublish else "invalid"
    client.patch("training_authoring_imports", f"id=eq.{import_id}", {"status": draft.status, "generated_draft": draft.model_dump(mode="json"), "validation_issues": [issue.model_dump(mode="json") for issue in draft.issues]})
    return draft


@router.post("/template-imports/{import_id}/publish", response_model=TrainingImportDTO)
def publish_training_import(import_id: str, principal: Principal = Depends(require_role("platform"))) -> TrainingImportDTO:
    client = _client(principal)
    row, media = _load_import(client, import_id)
    draft = _import_from_row(row, media)
    if draft.status == "published":
        return draft
    if not draft.canPublish:
        raise HTTPException(status_code=409, detail="Training import must pass validation before publishing.")
    client.rpc("publish_training_authoring_import", {"target_import_id": import_id})
    row, media = _load_import(client, import_id)
    return _import_from_row(row, media)


@router.post("/template-imports/{import_id}/media/{asset_key}/signed-url")
def get_training_import_media_url(import_id: str, asset_key: str, principal: Principal = Depends(require_role("platform"))) -> dict[str, object]:
    client = _client(principal)
    _, media = _load_import(client, import_id)
    asset = next((item for item in media if item.get("asset_key") == asset_key and item.get("upload_status") == "uploaded"), None)
    if not asset:
        raise HTTPException(status_code=404, detail="Training media not found.")
    try:
        storage = training_media_storage(
            provider=str(asset.get("storage_provider") or "supabase"),
            supabase_client=client,
            bucket=str(asset.get("storage_bucket") or TRAINING_MEDIA_BUCKET),
        )
        expires_in = training_media_signed_url_ttl()
        return {"url": storage.create_signed_url(str(asset["storage_path"]), expires_in), "expiresIn": expires_in}
    except (SupabaseRequestError, TrainingMediaStorageError) as error:
        raise HTTPException(status_code=502, detail="Training media could not be opened.") from error


@router.get("/templates", response_model=list[TrainingTemplateDTO])
def get_templates(principal: Principal = Depends(require_role("platform"))) -> list[TrainingTemplateDTO]:
    return [template_from_row(row) for row in _client(principal).select("training_templates", "select=*&order=title.asc")]


@router.post("/templates", response_model=TrainingTemplateDTO)
def create_template(principal: Principal = Depends(require_role("platform"))) -> TrainingTemplateDTO:
    raise HTTPException(status_code=501, detail="Supabase template creation is not implemented.")


@router.get("/companies", response_model=list[CompanyDTO])
def get_companies(principal: Principal = Depends(require_role("platform"))) -> list[CompanyDTO]:
    client = _client(principal)
    rows = client.select("companies", "select=*&order=name.asc")
    companies = []
    for row in rows:
        members = client.select("company_members", f"select=user_id&company_id=eq.{row['id']}&status=eq.active")
        assignments = client.select("company_training_assignments", f"select=template_id&company_id=eq.{row['id']}&status=eq.active")
        companies.append(company_from_row(row, learner_count=len(members), template_ids=sorted({item["template_id"] for item in assignments})))
    return companies


@router.post("/companies", response_model=CompanyDTO)
def create_company(principal: Principal = Depends(require_role("platform"))) -> CompanyDTO:
    raise HTTPException(status_code=501, detail="Supabase company creation is not implemented.")


@router.post("/assignments")
def create_assignment(body: CompanyTrainingAssignmentCreateDTO, principal: Principal = Depends(require_role("platform"))) -> dict[str, object]:
    client = _client(principal)
    if not client.select("companies", f"select=id&id=eq.{body.companyId}&limit=1"):
        raise HTTPException(status_code=404, detail="Company not found.")
    modules = client.select("training_modules", f"select=id,template_id,status&id=eq.{body.moduleId}&limit=1") if body.moduleId else client.select(
        "training_modules", f"select=id,template_id,status&template_id=eq.{body.templateId}&order=created_at.asc&limit=1"
    )
    if not modules or modules[0].get("template_id") != body.templateId:
        raise HTTPException(status_code=409, detail="Module does not belong to the selected template.")
    module_id = modules[0]["id"]
    templates = client.select("training_templates", f"select=id,status&id=eq.{body.templateId}&limit=1")
    if not templates:
        raise HTTPException(status_code=404, detail="Training template not found.")
    if templates[0].get("status") != "active" or modules[0].get("status") != "active":
        raise HTTPException(status_code=409, detail="Only published training can be assigned.")
    existing = client.select(
        "company_training_assignments",
        f"select=id,template_id,module_id,company_id,status&company_id=eq.{body.companyId}&module_id=eq.{module_id}&limit=1",
    )
    if existing:
        row = existing[0]
        if row.get("status") != "active":
            updated = client.patch("company_training_assignments", f"id=eq.{row['id']}", {"status": "active"})
            row = updated[0] if updated else row
        enrolled_count = client.rpc("enroll_active_company_learners", {"target_assignment_id": row["id"]})
        return {"id": row["id"], "templateId": row["template_id"], "moduleId": row["module_id"], "companyId": row["company_id"], "status": row["status"], "enrolledLearnerCount": int(enrolled_count or 0)}
    inserted = client.insert("company_training_assignments", {
        "company_id": body.companyId,
        "template_id": body.templateId,
        "module_id": module_id,
        "assigned_by": principal.user_id,
        "status": "active",
        "starts_at": body.startsAt,
        "due_at": body.dueAt,
    })
    if not inserted:
        raise HTTPException(status_code=502, detail="Assignment could not be created.")
    row = inserted[0]
    enrolled_count = client.rpc("enroll_active_company_learners", {"target_assignment_id": row["id"]})
    return {"id": row["id"], "templateId": row["template_id"], "moduleId": row["module_id"], "companyId": row["company_id"], "status": row["status"], "enrolledLearnerCount": int(enrolled_count or 0)}


@router.get("/assignments")
def get_assignments(principal: Principal = Depends(require_role("platform"))) -> list[dict[str, object]]:
    rows = _client(principal).select("company_training_assignments", "select=id,template_id,module_id,company_id,status&order=created_at.desc")
    return [
        {
            "id": row["id"],
            "templateId": row["template_id"],
            "moduleId": row["module_id"],
            "companyId": row["company_id"],
            "status": row["status"],
        }
        for row in rows
    ]


@router.get("/reports/aggregate", response_model=PlatformAggregateReportDTO)
def get_platform_aggregate_report(
    template_id: str | None = Query(default=None, alias="templateId"),
    company_id: str | None = Query(default=None, alias="companyId"),
    date_from: str | None = Query(default=None, alias="dateFrom"),
    date_to: str | None = Query(default=None, alias="dateTo"),
    principal: Principal = Depends(require_role("platform")),
) -> PlatformAggregateReportDTO:
    client = _client(principal)
    companies = client.select("companies", "select=id")
    templates = client.select("training_templates", "select=id")
    sessions = client.select("training_sessions", "select=id,status")
    reports = client.select("reports", "select=overall_score")
    scores = [row["overall_score"] for row in reports if row.get("overall_score") is not None]
    from app.schemas.dtos import ReportCoverageDTO, ReportProviderCostSummaryDTO

    return PlatformAggregateReportDTO(
        id="platform-aggregate-supabase",
        sourceScoringSchemaVersions=["1.0"],
        generatedAt="",
        companyCount=len(companies),
        trainingTemplateCount=len(templates),
        sessionSummary=ReportCoverageDTO(
            scoredSessionCount=len(reports),
            totalSessionCount=len(sessions),
            scoringCoverage=(len(reports) / len(sessions)) if sessions else 0,
        ),
        aggregateScoreSummary={
            "averageOverallScore": round(sum(scores) / len(scores), 2) if scores else None,
            "reportCount": len(reports),
        },
        dimensionTrends=[],
        skillTrends=[],
        reportCoverage=ReportCoverageDTO(scoredSessionCount=len(reports), totalSessionCount=len(sessions), scoringCoverage=(len(reports) / len(sessions)) if sessions else 0),
        providerCostSummary=ReportProviderCostSummaryDTO(),
    )


@router.get("/usage")
def get_platform_usage(principal: Principal = Depends(require_role("platform"))) -> dict[str, object]:
    client = _client(principal)
    companies = client.select("companies", "select=id")
    sessions = client.select("training_sessions", "select=id")
    rows = client.select("session_usage", "select=*")
    return {
        "scope": "platform",
        "companyCount": len(companies),
        "sessionCount": len(sessions),
        "sessionUsage": usage_from_row(rows[0]).model_dump() if rows else None,
    }
