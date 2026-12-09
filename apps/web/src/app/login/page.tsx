import Link from "next/link";
import { ArrowUpLeft, AudioLines } from "lucide-react";
import { LoginForm } from "@/app/login/login-form";

export default function LoginPage() {
  return (
    <main className="signal-auth" lang="tr">
      <div className="signal-auth-atmosphere" aria-hidden="true"><div className="film-light" /></div>
      <header className="signal-nav signal-wrap">
        <Link href="/" className="signal-brand"><AudioLines aria-hidden="true" /> AkademX10</Link>
        <Link href="/" className="signal-login-link"><ArrowUpLeft size={17} aria-hidden="true" /> Ana sayfa</Link>
      </header>
      <div className="signal-auth-grid signal-wrap">
        <div className="signal-auth-copy">
          <h2>Bir sonraki konuşmaya<br /><em>hazırlan.</em></h2>
        </div>
        <section className="signal-auth-panel" aria-labelledby="login-title">
          <h1 id="login-title">Çalışma alanına gir.</h1>
          <p>Eğitimlerine devam etmek için AkademX10 hesabınla giriş yap.</p>
          <LoginForm />
        </section>
      </div>
    </main>
  );
}
