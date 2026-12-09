"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useMemo, useState } from "react";
import { AudioLines } from "lucide-react";
import { getLoginNavigationItem, getRoleNavigationItems } from "@/components/layout/navigation-items";
import { roleLabels, type AuthenticatedUser } from "@/lib/auth-types";
import { getTrustedProfile } from "@/lib/supabase-auth";

export function Sidebar() {
  const pathname = usePathname();
  const [user, setUser] = useState<AuthenticatedUser | null>(null);

  useEffect(() => {
    queueMicrotask(() => {
      getTrustedProfile().then(setUser).catch(() => setUser(null));
    });
  }, []);

  const navItems = useMemo(() => (user ? getRoleNavigationItems(user, true) : [getLoginNavigationItem()]), [user]);

  return (
    <aside className="sticky top-6 hidden h-fit w-60 shrink-0 lg:block">
      <div className="workspace-topbar rounded-2xl p-5 text-brand-paper">
        <div className="flex items-center gap-3">
          <div className="rounded-xl bg-brand-mark p-2 text-brand-ink">
            <AudioLines className="h-5 w-5" aria-hidden="true" />
          </div>
          <div>
            <p className="font-semibold">AkademX10 XAI</p>
            <p className="text-xs text-white/60">{user ? roleLabels[user.role] : "Sign in required"}</p>
          </div>
        </div>
      </div>
      <nav aria-label="Çalışma alanı menüsü" className="mt-3 rounded-2xl border border-border bg-brand-paper p-2">
        {navItems.map(({ title, href, icon: Icon }) => (
          <Link
            key={`${title}-${href}`}
            href={href}
            aria-current={pathname === href ? "page" : undefined}
            className="flex items-center gap-3 rounded-xl px-3 py-2.5 text-sm font-medium text-brand-plum transition hover:bg-brand-mist aria-[current=page]:bg-brand-mist aria-[current=page]:text-brand-violet"
          >
            <Icon className="h-4 w-4 text-brand-violet" aria-hidden="true" />
            {title}
          </Link>
        ))}
      </nav>
    </aside>
  );
}
