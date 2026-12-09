"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import {
  AlertCircle,
  ArrowRight,
  CheckCircle2,
  FileArchive,
  FileVideo,
  GitBranch,
  LoaderCircle,
  Pencil,
  RefreshCw,
  Save,
  Send,
  UploadCloud,
  X,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import {
  assignTemplateToCompany,
  getPlatformCompanies,
  getTrainingImport,
  getTrainingImports,
  importTrainingPackage,
  publishTrainingImport,
  updateTrainingImport,
  validateTrainingImport,
} from "@/lib/adapters/platformAdapter";
import { ApiError } from "@/lib/api/errors";
import type { CompanyDTO } from "@/lib/contracts/dtos";
import type { TrainingImportDraftUpdateDTO, TrainingImportDTO, TrainingImportIssueDTO, TrainingImportStateDraftDTO } from "@/lib/contracts/training-authoring";

type Operation = "idle" | "uploading" | "validating" | "saving" | "publishing" | "assigning";

interface TrainingPackageImporterProps {
  onPublished?: () => void;
}

export function TrainingPackageImporter({ onPublished }: TrainingPackageImporterProps) {
  const fileInputRef = useRef<HTMLInputElement>(null);
  const [archive, setArchive] = useState<File | null>(null);
  const [result, setResult] = useState<TrainingImportDTO | null>(null);
  const [operation, setOperation] = useState<Operation>("idle");
  const [uploadProgress, setUploadProgress] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [companies, setCompanies] = useState<CompanyDTO[]>([]);
  const [selectedCompanyIds, setSelectedCompanyIds] = useState<string[]>([]);
  const [recentImports, setRecentImports] = useState<TrainingImportDTO[]>([]);
  const processingImportId = result?.status === "processing" ? result.importId : null;

  useEffect(() => {
    let active = true;
    getPlatformCompanies()
      .then((items) => {
        if (!active) return;
        setCompanies(items);
      })
      .catch(() => {
        // Company loading does not block package authoring or publishing.
      });
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    let active = true;
    getTrainingImports()
      .then((items) => {
        if (active) setRecentImports(items);
      })
      .catch(() => {
        // A fresh upload remains available even if history cannot be loaded.
      });
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    if (!processingImportId) return;
    let active = true;
    let timer: ReturnType<typeof setTimeout> | undefined;
    let attempts = 0;
    const poll = async () => {
      attempts += 1;
      try {
        const updated = await getTrainingImport(processingImportId);
        if (!active) return;
        setResult(updated);
        setRecentImports((current) => [updated, ...current.filter((item) => item.importId !== updated.importId)]);
        if (updated.status === "processing" && attempts < 120) {
          timer = setTimeout(poll, 2000);
        } else if (updated.status === "processing") {
          setError("Paket analizi beklenenden uzun sürüyor. Bir süre sonra Durumu yenile düğmesini kullanın.");
        }
      } catch (pollError) {
        if (active) setError(readableError(pollError, "Paket analizinin durumu alınamadı."));
      }
    };
    timer = setTimeout(poll, 1500);
    return () => {
      active = false;
      if (timer) clearTimeout(timer);
    };
  }, [processingImportId]);

  const blockingIssues = useMemo(
    () => result?.issues.filter((issue) => issue.severity === "error") ?? [],
    [result]
  );
  const isBusy = operation !== "idle" || result?.status === "processing";
  const isPublished = result?.status === "published";

  function chooseArchive(file: File | null) {
    setError(null);
    setNotice(null);
    setResult(null);
    setUploadProgress(null);
    if (!file) {
      setArchive(null);
      return;
    }
    const extension = file.name.toLocaleLowerCase("tr-TR").split(".").pop();
    if (extension !== "zip" && extension !== "rar") {
      setArchive(null);
      setError("Yalnızca .zip veya .rar eğitim paketleri yüklenebilir.");
      if (fileInputRef.current) fileInputRef.current.value = "";
      return;
    }
    if (file.size === 0) {
      setArchive(null);
      setError("Seçilen arşiv boş.");
      return;
    }
    setArchive(file);
  }

  async function uploadArchive() {
    if (!archive || isBusy) return;
    setOperation("uploading");
    setError(null);
    setNotice(null);
    setUploadProgress(0);
    try {
      const imported = await importTrainingPackage(archive, setUploadProgress);
      setResult(imported);
      setRecentImports((current) => [imported, ...current.filter((item) => item.importId !== imported.importId)]);
      setNotice(imported.status === "processing"
        ? "Paket yüklendi; analiz ve özel medya aktarımı arka planda devam ediyor."
        : imported.canPublish
          ? "Paket taslağa dönüştürüldü. Sıralamayı ve vaka dallarını kontrol edip yayınlayabilirsiniz."
          : "Paket taslağa dönüştürüldü. Yayınlamadan önce engelleyici sorunları düzeltin.");
    } catch (uploadError) {
      setError(readableError(uploadError, "Eğitim paketi yüklenemedi."));
    } finally {
      setOperation("idle");
    }
  }

  async function refreshImport() {
    if (!result || operation !== "idle") return;
    setError(null);
    try {
      const updated = await getTrainingImport(result.importId);
      setResult(updated);
      setRecentImports((current) => [updated, ...current.filter((item) => item.importId !== updated.importId)]);
    } catch (refreshError) {
      setError(readableError(refreshError, "Paket analizinin durumu alınamadı."));
    }
  }

  async function validateDraft() {
    if (!result || isBusy) return;
    setOperation("validating");
    setError(null);
    setNotice(null);
    try {
      const validated = await validateTrainingImport(result.importId);
      setResult(validated);
      setNotice(validated.canPublish
        ? "Doğrulama tamamlandı; taslak yayınlanmaya hazır."
        : "Doğrulama tamamlandı; aşağıdaki engelleyici sorunlar devam ediyor.");
    } catch (validationError) {
      setError(readableError(validationError, "Taslak doğrulanamadı."));
    } finally {
      setOperation("idle");
    }
  }

  async function saveDraft(update: TrainingImportDraftUpdateDTO) {
    if (!result || isBusy) return false;
    setOperation("saving");
    setError(null);
    setNotice(null);
    try {
      const saved = await updateTrainingImport(result.importId, update);
      setResult(saved);
      setNotice(saved.canPublish
        ? "Taslak kaydedildi ve doğrulandı. Yayınlamadan önce son kez önizleyebilirsiniz."
        : "Taslak kaydedildi; engelleyici doğrulama sorunlarını düzeltmeniz gerekiyor.");
      return true;
    } catch (saveError) {
      setError(readableError(saveError, "Taslak kaydedilemedi."));
      return false;
    } finally {
      setOperation("idle");
    }
  }

  async function publishDraft() {
    if (!result || !result.canPublish || isBusy || isPublished) return;
    setOperation("publishing");
    setError(null);
    setNotice(null);
    try {
      const published = await publishTrainingImport(result.importId);
      setResult(published);
      setNotice("Eğitim yayınlandı. Artık bir şirkete atayabilirsiniz.");
      onPublished?.();
    } catch (publishError) {
      setError(readableError(publishError, "Eğitim yayınlanamadı."));
    } finally {
      setOperation("idle");
    }
  }

  async function assignPublishedTraining() {
    const templateId = result?.template.id;
    const moduleId = result?.module.id;
    if (!templateId || selectedCompanyIds.length === 0 || isBusy) return;
    setOperation("assigning");
    setError(null);
    setNotice(null);
    try {
      const assignments = await Promise.allSettled(selectedCompanyIds.map((companyId) => (
        assignTemplateToCompany({ templateId, moduleId: moduleId ?? undefined, companyId })
      )));
      const succeeded = assignments.filter((item) => item.status === "fulfilled").length;
      const failed = assignments.length - succeeded;
      if (failed > 0) {
        setError(`${succeeded} şirket ataması tamamlandı; ${failed} atama başarısız oldu. Başarısız şirketleri yeniden deneyin.`);
      } else {
        setNotice(`Eğitim seçilen ${succeeded} şirkete atandı.`);
      }
    } catch (assignmentError) {
      setError(readableError(assignmentError, "Eğitim şirkete atanamadı."));
    } finally {
      setOperation("idle");
    }
  }

  return (
    <div className="space-y-6">
      <Card className="rounded-lg border-slate-200">
        <CardHeader>
          <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
            <div>
              <CardTitle className="flex items-center gap-2 text-lg">
                <FileArchive className="h-5 w-5 text-teal-700" />
                Eğitim paketinden taslak oluştur
              </CardTitle>
              <p className="mt-2 max-w-3xl text-sm leading-6 text-slate-600">
                Kaynak PDF veya DOCX ile videoları tek bir ZIP ya da RAR arşivine koyun. Sistem içerikleri eşleştirir,
                state sırasını ve vaka dallarını taslak olarak çıkarır. Yayınlamadan önce sonuçları burada kontrol edin.
              </p>
            </div>
            <Badge variant="outline">Platform yetkisi</Badge>
          </div>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="rounded-lg border border-dashed border-slate-300 bg-slate-50 p-5">
            <label htmlFor="training-package" className="block text-sm font-medium text-slate-950">
              Eğitim paketi
            </label>
            <input
              ref={fileInputRef}
              id="training-package"
              type="file"
              accept=".zip,.rar,application/zip,application/vnd.rar,application/x-rar-compressed"
              disabled={isBusy}
              onChange={(event) => chooseArchive(event.target.files?.[0] ?? null)}
              className="mt-2 block w-full cursor-pointer rounded-md border border-slate-200 bg-white text-sm text-slate-700 file:mr-4 file:border-0 file:border-r file:border-slate-200 file:bg-slate-100 file:px-4 file:py-2.5 file:font-medium disabled:cursor-not-allowed disabled:opacity-60"
            />
            <p className="mt-2 text-xs leading-5 text-slate-500">
              Arşiv içinde tek yetkili kaynak doküman ve bu dokümanda adı geçen video dosyaları bulunmalıdır.
            </p>
          </div>

          {archive ? (
            <div className="flex flex-col gap-3 rounded-lg border border-slate-200 p-4 sm:flex-row sm:items-center sm:justify-between">
              <div className="min-w-0">
                <p className="truncate font-medium text-slate-950">{archive.name}</p>
                <p className="mt-1 text-sm text-slate-500">{formatFileSize(archive.size)}</p>
              </div>
              <Button type="button" onClick={uploadArchive} disabled={isBusy} className="bg-slate-950 text-white hover:bg-slate-800">
                {operation === "uploading" ? <LoaderCircle className="h-4 w-4 animate-spin" /> : <UploadCloud className="h-4 w-4" />}
                {operation === "uploading" ? "Yükleniyor" : "Taslak oluştur"}
              </Button>
            </div>
          ) : null}

          {operation === "uploading" ? (
            <div role="status" aria-live="polite" className="rounded-lg border border-teal-200 bg-teal-50 p-4">
              <div className="flex items-center justify-between gap-4 text-sm font-medium text-teal-950">
                <span>Arşiv yükleniyor; ardından içerikler ve video eşleşmeleri analiz edilecek.</span>
                <span>{uploadProgress === null ? "…" : `%${uploadProgress}`}</span>
              </div>
              <div className="mt-3 h-2 overflow-hidden rounded-full bg-teal-100" aria-hidden="true">
                <div
                  className="h-full rounded-full bg-teal-700 transition-[width]"
                  style={{ width: `${uploadProgress ?? 15}%` }}
                />
              </div>
            </div>
          ) : null}

          {result?.status === "processing" ? (
            <div role="status" aria-live="polite" className="flex flex-col gap-3 rounded-lg border border-sky-200 bg-sky-50 p-4 text-sm text-sky-900 sm:flex-row sm:items-center sm:justify-between">
              <div className="flex items-start gap-2">
                <LoaderCircle className="mt-0.5 h-4 w-4 shrink-0 animate-spin" />
                <div>
                  <p>{processingStageLabel(result.processingStage)}</p>
                  {result.totalMediaCount > 0 ? (
                    <p className="mt-1 text-xs text-sky-700">
                      {result.uploadedMediaCount} / {result.totalMediaCount} video güvenli depoya aktarıldı.
                    </p>
                  ) : null}
                </div>
              </div>
              <Button type="button" size="sm" variant="outline" onClick={refreshImport} disabled={operation !== "idle"}>
                <RefreshCw className="h-4 w-4" />
                Durumu yenile
              </Button>
            </div>
          ) : null}

          {error ? <StatusMessage tone="error">{error}</StatusMessage> : null}
          {notice ? <StatusMessage tone="success">{notice}</StatusMessage> : null}

          {!result && recentImports.length > 0 ? (
            <div className="rounded-lg border border-slate-200 p-4">
              <p className="text-sm font-medium text-slate-950">Son taslaklar</p>
              <div className="mt-3 flex flex-wrap gap-2">
                {recentImports.slice(0, 6).map((item) => (
                  <Button key={item.importId} type="button" variant="outline" onClick={() => setResult(item)}>
                    {item.template.title} · {item.status}
                  </Button>
                ))}
              </div>
            </div>
          ) : null}
        </CardContent>
      </Card>

      {result ? (
        <ImportPreview
          result={result}
          blockingIssueCount={blockingIssues.length}
          operation={operation}
          onValidate={validateDraft}
          onSave={saveDraft}
          onPublish={publishDraft}
        />
      ) : null}

      {isPublished ? (
        <Card className="rounded-lg border-emerald-200">
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <Send className="h-5 w-5 text-emerald-700" />
              Şirkete ata
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-4">
            {companies.length === 0 ? (
              <p className="text-sm text-slate-600">Atanabilir şirket bulunamadı.</p>
            ) : (
              <fieldset disabled={isBusy}>
                <legend className="text-sm font-medium text-slate-950">Eğitimi alacak şirketler</legend>
                <div className="mt-3 grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
                  {companies.map((company) => (
                    <label key={company.id} className="flex cursor-pointer items-start gap-3 rounded-lg border border-slate-200 p-3 text-sm has-[:checked]:border-teal-600 has-[:checked]:bg-teal-50">
                      <input
                        type="checkbox"
                        checked={selectedCompanyIds.includes(company.id)}
                        onChange={(event) => setSelectedCompanyIds((current) => event.target.checked
                          ? [...current, company.id]
                          : current.filter((id) => id !== company.id))}
                        className="mt-0.5 h-4 w-4 accent-teal-700"
                      />
                      <span>
                        <span className="block font-medium text-slate-950">{company.name}</span>
                        <span className="mt-1 block text-xs text-slate-500">{company.industry} · {company.learnerCount} katılımcı</span>
                      </span>
                    </label>
                  ))}
                </div>
              </fieldset>
            )}
            <Button type="button" onClick={assignPublishedTraining} disabled={isBusy || selectedCompanyIds.length === 0}>
              {operation === "assigning" ? <LoaderCircle className="h-4 w-4 animate-spin" /> : <Send className="h-4 w-4" />}
              {selectedCompanyIds.length > 0 ? `${selectedCompanyIds.length} şirkete ata` : "Şirket seçin"}
            </Button>
          </CardContent>
        </Card>
      ) : null}
    </div>
  );
}

function ImportPreview({
  result,
  blockingIssueCount,
  operation,
  onValidate,
  onSave,
  onPublish,
}: {
  result: TrainingImportDTO;
  blockingIssueCount: number;
  operation: Operation;
  onValidate: () => void;
  onSave: (draft: TrainingImportDraftUpdateDTO) => Promise<boolean>;
  onPublish: () => void;
}) {
  const isBusy = operation !== "idle";
  const isPublished = result.status === "published";
  const orderedStates = [...result.states].sort((left, right) => left.order - right.order);
  const [editing, setEditing] = useState(false);
  const [editable, setEditable] = useState<TrainingImportDraftUpdateDTO>(() => editableDraft(result));

  return (
    <Card className="rounded-lg border-slate-200">
      <CardHeader>
        <div className="flex flex-col gap-4 lg:flex-row lg:items-start lg:justify-between">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <CardTitle className="text-xl">{result.template.title}</CardTitle>
              <Badge className={isPublished ? "bg-emerald-50 text-emerald-800" : "bg-amber-50 text-amber-800"}>
                {isPublished ? "Yayınlandı" : "Taslak"}
              </Badge>
            </div>
            <p className="mt-2 max-w-3xl text-sm leading-6 text-slate-600">{result.template.description}</p>
          </div>
          <div className="flex flex-wrap gap-2">
            {!isPublished ? (
              <Button type="button" variant="outline" onClick={() => { setEditable(editableDraft(result)); setEditing(true); }} disabled={isBusy || editing}>
                <Pencil className="h-4 w-4" />
                Taslağı düzenle
              </Button>
            ) : null}
            {!isPublished ? (
              <Button type="button" variant="outline" onClick={onValidate} disabled={isBusy}>
                {operation === "validating" ? <LoaderCircle className="h-4 w-4 animate-spin" /> : <RefreshCw className="h-4 w-4" />}
                Yeniden doğrula
              </Button>
            ) : null}
            <Button type="button" onClick={onPublish} disabled={isBusy || !result.canPublish || isPublished}>
              {operation === "publishing" ? <LoaderCircle className="h-4 w-4 animate-spin" /> : <CheckCircle2 className="h-4 w-4" />}
              {isPublished ? "Yayınlandı" : "Eğitimi yayınla"}
            </Button>
          </div>
        </div>
      </CardHeader>
      <CardContent className="space-y-6">
        {editing ? (
          <DraftEditor
            value={editable}
            disabled={isBusy}
            onChange={setEditable}
            onCancel={() => {
              setEditable(editableDraft(result));
              setEditing(false);
            }}
            onSave={async () => {
              const saved = await onSave(normalizeDraftOrder(editable));
              if (saved) setEditing(false);
            }}
          />
        ) : null}
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <Metric label="Modül" value={result.module.title} />
          <Metric label="Tahmini süre" value={`${result.template.estimatedDurationMin} dk`} />
          <Metric label="State" value={`${result.states.length}`} />
          <Metric label="Medya" value={`${result.mediaAssets.length}`} />
        </div>

        <IssueList issues={result.issues} />

        {!result.canPublish && blockingIssueCount > 0 ? (
          <p className="text-sm font-medium text-red-700" role="status">
            {blockingIssueCount} engelleyici sorun çözülmeden eğitim yayınlanamaz.
          </p>
        ) : null}

        <section aria-labelledby="state-preview-title">
          <div className="flex flex-col gap-2 sm:flex-row sm:items-end sm:justify-between">
            <div>
              <h3 id="state-preview-title" className="text-base font-semibold text-slate-950">State sırası ve dallanma önizlemesi</h3>
              <p className="mt-1 text-sm text-slate-600">Bu sıra yayınlanan eğitimde kullanılacak; dallar seçilen cevaba göre hedef state’e gider.</p>
            </div>
            <Badge variant="outline">{result.module.durationMin} dk modül</Badge>
          </div>
          <ol className="mt-4 space-y-3">
            {orderedStates.map((state) => <StatePreviewItem key={state.draftKey} state={state} assets={result.mediaAssets} />)}
          </ol>
        </section>
      </CardContent>
    </Card>
  );
}

function DraftEditor({
  value,
  disabled,
  onChange,
  onCancel,
  onSave,
}: {
  value: TrainingImportDraftUpdateDTO;
  disabled: boolean;
  onChange: (value: TrainingImportDraftUpdateDTO) => void;
  onCancel: () => void;
  onSave: () => Promise<void>;
}) {
  const states = [...value.states].sort((left, right) => left.order - right.order);
  function updateState(index: number, update: Partial<TrainingImportStateDraftDTO>) {
    const next = [...states];
    next[index] = { ...next[index], ...update };
    onChange({ ...value, states: next });
  }
  return (
    <section aria-labelledby="draft-editor-title" className="space-y-5 rounded-lg border border-teal-200 bg-teal-50/40 p-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h3 id="draft-editor-title" className="font-semibold text-slate-950">Yayın öncesi taslak düzenleme</h3>
          <p className="mt-1 text-sm text-slate-600">Başlıkları ve AI amaçlarını değiştirin. State sırası dallanma grafiğine bağlıdır; geçiş editörü eklenene kadar burada taşınamaz.</p>
        </div>
        <div className="flex gap-2">
          <Button type="button" variant="outline" onClick={onCancel} disabled={disabled}><X className="h-4 w-4" />Vazgeç</Button>
          <Button type="button" onClick={() => void onSave()} disabled={disabled}><Save className="h-4 w-4" />{disabled ? "Kaydediliyor" : "Kaydet ve doğrula"}</Button>
        </div>
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <EditorField label="Eğitim başlığı">
          <input className="w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm" value={value.template.title} onChange={(event) => onChange({ ...value, template: { ...value.template, title: event.target.value } })} />
        </EditorField>
        <EditorField label="Modül başlığı">
          <input className="w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm" value={value.module.title} onChange={(event) => onChange({ ...value, module: { ...value.module, title: event.target.value } })} />
        </EditorField>
        <EditorField label="Eğitim açıklaması">
          <textarea className="min-h-24 w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm" value={value.template.description} onChange={(event) => onChange({ ...value, template: { ...value.template, description: event.target.value } })} />
        </EditorField>
        <EditorField label="Modül açıklaması">
          <textarea className="min-h-24 w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm" value={value.module.description} onChange={(event) => onChange({ ...value, module: { ...value.module, description: event.target.value } })} />
        </EditorField>
      </div>

      <div className="space-y-3">
        {states.map((state, index) => (
          <article key={state.draftKey} className="rounded-lg border border-slate-200 bg-white p-4">
            <div className="grid gap-3 lg:grid-cols-[1fr_180px]">
              <EditorField label={`Adım ${index + 1} başlığı`}>
                <input className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm" value={state.title} onChange={(event) => updateState(index, { title: event.target.value })} />
              </EditorField>
              <EditorField label="State türü">
                <select className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm" value={state.type} onChange={(event) => updateState(index, { type: event.target.value as TrainingImportStateDraftDTO["type"] })}>
                  {(["intro", "video", "avatar", "live_avatar", "question", "roleplay", "reflection", "feedback", "final"] as const).map((type) => <option key={type} value={type}>{type}</option>)}
                </select>
              </EditorField>
            </div>
            <EditorField label="Katılımcıya gösterilecek metin / AI amacı">
              <textarea className="mt-2 min-h-20 w-full rounded-md border border-slate-300 px-3 py-2 text-sm" value={state.prompt} onChange={(event) => updateState(index, { prompt: event.target.value })} />
            </EditorField>
            {state.conversationConfig ? (
              <div className="mt-3 grid gap-3 lg:grid-cols-2">
                <EditorField label="AI konuşma amacı">
                  <textarea className="min-h-20 w-full rounded-md border border-slate-300 px-3 py-2 text-sm" value={state.conversationConfig.objective} onChange={(event) => updateState(index, { conversationConfig: { ...state.conversationConfig!, objective: event.target.value } })} />
                </EditorField>
                <EditorField label="AI konuşma talimatı">
                  <textarea className="min-h-20 w-full rounded-md border border-slate-300 px-3 py-2 text-sm" value={state.conversationConfig.conversationInstructions} onChange={(event) => updateState(index, { conversationConfig: { ...state.conversationConfig!, conversationInstructions: event.target.value } })} />
                </EditorField>
              </div>
            ) : null}
          </article>
        ))}
      </div>
    </section>
  );
}

function EditorField({ label, children }: { label: string; children: React.ReactNode }) {
  return <label className="block text-sm font-medium text-slate-800"><span className="mb-1 block">{label}</span>{children}</label>;
}

function editableDraft(result: TrainingImportDTO): TrainingImportDraftUpdateDTO {
  return {
    template: structuredClone(result.template),
    module: structuredClone(result.module),
    states: structuredClone(result.states),
  };
}

function normalizeDraftOrder(draft: TrainingImportDraftUpdateDTO): TrainingImportDraftUpdateDTO {
  return {
    ...draft,
    states: [...draft.states].sort((left, right) => left.order - right.order).map((state, index) => ({ ...state, order: index + 1 })),
  };
}

function StatePreviewItem({ state, assets }: { state: TrainingImportStateDraftDTO; assets: TrainingImportDTO["mediaAssets"] }) {
  const asset = assets.find((item) => item.assetKey === state.mediaAssetKey);
  const interactionPrompt = state.interactionConfig.question ?? state.interactionConfig.prompt;
  const interactionOptions = state.interactionConfig.options ?? [];
  return (
    <li className="rounded-lg border border-slate-200 bg-white p-4">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
        <div className="flex min-w-0 gap-3">
          <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-slate-950 text-sm font-semibold text-white">{state.order}</span>
          <div className="min-w-0">
            <p className="font-medium text-slate-950">{state.title}</p>
            <div className="mt-2 flex flex-wrap gap-2">
              <Badge variant="secondary">{state.type}</Badge>
              <Badge variant="outline">{state.completionRule}</Badge>
              {state.avatarEnabled ? <Badge variant="outline">Avatar</Badge> : null}
              {asset ? <Badge variant="outline"><FileVideo className="h-3 w-3" />{asset.fileName}</Badge> : null}
            </div>
          </div>
        </div>
        <span className="text-xs text-slate-500">{state.draftKey}</span>
      </div>

      {interactionPrompt ? (
        <div className="mt-3 rounded-md bg-slate-50 p-3 text-sm text-slate-700">
          <p className="font-medium">Etkileşim</p>
          <p className="mt-1 leading-6">{interactionPrompt}</p>
          {interactionOptions.length > 0 ? (
            <ul className="mt-2 grid gap-1.5 sm:grid-cols-2">
              {interactionOptions.map((option) => (
                <li key={option.value} className="rounded border border-slate-200 bg-white px-2.5 py-2 text-xs">
                  <span className="font-semibold">{option.value}</span> · {option.label}
                </li>
              ))}
            </ul>
          ) : null}
          <p className="mt-1 text-xs text-slate-500">Medya {state.interactionConfig.pauseMedia ? "duraklatılır" : "oynamaya devam eder"}.</p>
        </div>
      ) : null}

      {state.prompt ? (
        <details className="mt-3 rounded-md border border-slate-200 bg-slate-50 p-3 text-sm">
          <summary className="cursor-pointer font-medium text-slate-800">State içeriğini ve AI talimatını incele</summary>
          <p className="mt-2 whitespace-pre-wrap leading-6 text-slate-600">{state.prompt}</p>
        </details>
      ) : null}

      {state.transitions.length > 0 ? (
        <div className="mt-3 border-t border-slate-100 pt-3">
          <p className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wide text-slate-500">
            <GitBranch className="h-4 w-4" /> Geçişler
          </p>
          <div className="mt-2 flex flex-wrap gap-2">
            {state.transitions.map((transition, index) => (
              <span key={`${transition.targetDraftKey}-${index}`} className="inline-flex items-center gap-1 rounded-md bg-teal-50 px-2.5 py-1.5 text-xs text-teal-900">
                {transitionLabel(transition.when)}
                <ArrowRight className="h-3 w-3" />
                {transition.targetDraftKey}
              </span>
            ))}
          </div>
        </div>
      ) : null}
    </li>
  );
}

function IssueList({ issues }: { issues: TrainingImportIssueDTO[] }) {
  if (issues.length === 0) {
    return <StatusMessage tone="success">Kaynak doküman, medya eşleşmeleri ve state geçişlerinde sorun bulunmadı.</StatusMessage>;
  }
  return (
    <section aria-labelledby="import-issues-title">
      <h3 id="import-issues-title" className="text-base font-semibold text-slate-950">Paket doğrulama sonuçları</h3>
      <ul className="mt-3 space-y-2">
        {issues.map((issue, index) => (
          <li key={`${issue.code}-${issue.fileName ?? index}`} className={`rounded-lg border p-3 text-sm ${issue.severity === "error" ? "border-red-200 bg-red-50 text-red-800" : "border-amber-200 bg-amber-50 text-amber-900"}`}>
            <div className="flex items-start gap-2">
              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
              <div>
                <p className="font-medium">{issue.message}</p>
                <p className="mt-1 text-xs opacity-80">{issue.code}{issue.fileName ? ` · ${issue.fileName}` : ""}</p>
              </div>
            </div>
          </li>
        ))}
      </ul>
    </section>
  );
}

function StatusMessage({ tone, children }: { tone: "error" | "success"; children: React.ReactNode }) {
  return (
    <div
      role={tone === "error" ? "alert" : "status"}
      aria-live="polite"
      className={`rounded-lg border p-4 text-sm ${tone === "error" ? "border-red-200 bg-red-50 text-red-800" : "border-emerald-200 bg-emerald-50 text-emerald-800"}`}
    >
      <div className="flex items-start gap-2">
        {tone === "error" ? <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" /> : <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0" />}
        <span>{children}</span>
      </div>
    </div>
  );
}

function Metric({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-lg border border-slate-200 bg-slate-50 p-3">
      <p className="text-xs font-medium uppercase tracking-wide text-slate-500">{label}</p>
      <p className="mt-1 truncate font-semibold text-slate-950">{value}</p>
    </div>
  );
}

function formatFileSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  if (bytes < 1024 * 1024 * 1024) return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
  return `${(bytes / (1024 * 1024 * 1024)).toFixed(2)} GB`;
}

function processingStageLabel(stage?: string | null): string {
  if (stage === "uploading_media") return "Eğitim akışı hazırlandı; videolar güvenli depoya aktarılıyor.";
  if (stage === "ready_for_review") return "İşlem tamamlandı; taslak incelemeye hazırlanıyor.";
  if (stage === "validation_failed") return "Paket doğrulanamadı; ayrıntılar yükleniyor.";
  if (stage === "failed") return "Paket işlenemedi; hata ayrıntıları yükleniyor.";
  return "Kaynak doküman, videolar, state sırası ve vaka dalları analiz ediliyor.";
}

function transitionLabel(condition: Record<string, unknown>): string {
  const answer = condition.answerValue ?? condition.answerEquals ?? condition.option ?? condition.value;
  if (typeof answer === "string" && answer.trim()) return answer;
  if (condition.default === true || condition.always === true || Object.keys(condition).length === 0) return "Devam";
  return Object.entries(condition)
    .map(([key, value]) => `${key}: ${String(value)}`)
    .join(", ");
}

function readableError(error: unknown, fallback: string): string {
  if (error instanceof ApiError) {
    const payload = error.payload as { detail?: string | { message?: string } } | undefined;
    if (typeof payload?.detail === "string") return payload.detail;
    if (payload?.detail && typeof payload.detail === "object" && typeof payload.detail.message === "string") return payload.detail.message;
    if (error.status === 413) return "Arşiv sunucunun izin verdiği boyut sınırını aşıyor.";
  }
  return error instanceof Error && error.message ? error.message : fallback;
}
