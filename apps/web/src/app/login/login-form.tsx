"use client";

import { useState } from "react";
import type { FormEvent } from "react";
import { useRouter } from "next/navigation";
import { LogIn } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { roleDestinations } from "@/lib/auth-types";
import { signInWithPassword } from "@/lib/supabase-auth";

export function LoginForm() {
  const router = useRouter();
  const [identifier, setIdentifier] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  async function handleLogin(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (submitting) return;
    setError(null);
    setSubmitting(true);
    try {
      const profile = await signInWithPassword(identifier.trim(), password);
      router.push(roleDestinations[profile.role]);
    } catch (err: unknown) {
      const message = err instanceof Error ? err.message : "";
      if (message === "Invalid login credentials") setError("E-posta adresi veya şifre hatalı.");
      else if (message === "Failed to fetch") setError("Giriş servisine ulaşılamadı. Bağlantını kontrol edip tekrar dene.");
      else setError(message || "Giriş yapılamadı. Lütfen tekrar dene.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <form className="space-y-5" onSubmit={handleLogin}>
      <div className="space-y-2">
        <Label htmlFor="login-identifier">E-posta</Label>
        <Input id="login-identifier" type="email" value={identifier} onChange={(event) => setIdentifier(event.target.value)} autoComplete="email" required className="h-12 rounded-xl" />
      </div>
      <div className="space-y-2">
        <Label htmlFor="login-password">Şifre</Label>
        <Input id="login-password" type="password" value={password} onChange={(event) => setPassword(event.target.value)} autoComplete="current-password" required className="h-12 rounded-xl" />
      </div>
      {error ? <p role="alert" className="text-sm font-medium text-red-700">{error}</p> : null}
      <Button type="submit" className="h-12 w-full rounded-full bg-brand-plum text-brand-paper hover:bg-brand-violet" disabled={submitting || !identifier.trim() || !password}>
        <LogIn className="h-4 w-4" />
        {submitting ? "Giriş yapılıyor…" : "Giriş yap"}
      </Button>
    </form>
  );
}
