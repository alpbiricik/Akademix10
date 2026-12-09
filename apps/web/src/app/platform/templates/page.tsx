"use client";

import { useEffect, useState } from "react";
import { PlusCircle } from "lucide-react";
import { ProtectedRoute } from "@/components/auth/protected-route";
import { AppShell } from "@/components/layout/app-shell";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { TrainingPackageImporter } from "@/components/platform/training-package-importer";
import { getPlatformTemplates } from "@/lib/adapters/platformAdapter";

type PlatformTemplates = Awaited<ReturnType<typeof getPlatformTemplates>>;

export default function PlatformTemplatesPage() {
  const [templates, setTemplates] = useState<PlatformTemplates>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [reloadKey, setReloadKey] = useState(0);

  useEffect(() => {
    let cancelled = false;
    getPlatformTemplates()
      .then((data) => {
        if (!cancelled) {
          setTemplates(data);
          setLoading(false);
        }
      })
      .catch((err) => {
        if (!cancelled) {
          setError(err instanceof Error ? err.message : "Failed to load templates.");
          setLoading(false);
        }
      });
    return () => {
      cancelled = true;
    };
  }, [reloadKey]);

  return (
    <AppShell>
      <ProtectedRoute allowedRoles={["platform"]}>
        <div className="space-y-6">
          <section className="rounded-lg border border-slate-200 bg-white p-6 shadow-sm">
            <div className="flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
              <div>
                <p className="text-sm font-semibold uppercase tracking-wide text-teal-700">Platform templates</p>
                <h1 className="mt-2 text-3xl font-semibold">Training template library</h1>
                <p className="mt-2 max-w-3xl text-slate-600">Platform creates and configures reusable training products before assigning them to customer companies.</p>
              </div>
              <Button
                type="button"
                onClick={() => document.getElementById("training-package-import")?.scrollIntoView({ behavior: "smooth", block: "start" })}
                className="bg-slate-950 text-white hover:bg-slate-800"
              >
                <PlusCircle className="h-4 w-4" />
                Paketten eğitim oluştur
              </Button>
            </div>
          </section>

          <section id="training-package-import" className="scroll-mt-4">
            <TrainingPackageImporter onPublished={() => setReloadKey((value) => value + 1)} />
          </section>

          {loading ? (
            <div className="rounded-lg border border-slate-200 bg-white p-8 text-center text-slate-500">
              Loading templates...
            </div>
          ) : error ? (
            <div className="rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-700">
              {error}
            </div>
          ) : templates.length === 0 ? (
            <div className="rounded-lg border border-slate-200 bg-white p-8 text-center text-slate-500">
              No templates found.
            </div>
          ) : (
            <div className="grid gap-4 md:grid-cols-2">
              {templates.map((template) => (
                <Card key={template.id} className="rounded-lg border-slate-200">
                  <CardHeader>
                    <div className="flex items-start justify-between gap-3">
                      <CardTitle>{template.title}</CardTitle>
                      <Badge variant="secondary">{template.category}</Badge>
                    </div>
                  </CardHeader>
                  <CardContent className="space-y-4">
                    <p className="text-sm leading-6 text-slate-600">{template.description}</p>
                    <div className="flex flex-wrap gap-2">
                      {[`${template.defaultStateCount} state`, "Video akışı", "AI yönergeleri", "Promptlar", "Rubrikler", "Yetkinlik etiketleri"].map((item) => (
                        <Badge key={item} variant="outline">{item}</Badge>
                      ))}
                    </div>
                  </CardContent>
                </Card>
              ))}
            </div>
          )}
        </div>
      </ProtectedRoute>
    </AppShell>
  );
}
