"use client";

import React, { useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  Activity,
  BarChart3,
  Clock3,
  Database,
  FileSearch,
  FlaskConical,
  KeyRound,
  LayoutDashboard,
  Lock,
  Menu,
  MessageSquareText,
  Moon,
  Settings,
  Shield,
  ShieldAlert,
  Sun,
  UserCheck,
  X,
} from "lucide-react";
import { useAuth } from "@/lib/auth-context";
import { classificationLabel, cn } from "@/lib/utils";
import { Badge } from "@/components/ui/primitives";

const NAV_ITEMS = [
  { href: "/", label: "Command Center", icon: LayoutDashboard },
  { href: "/assistant", label: "Knowledge Assistant", icon: MessageSquareText },
  { href: "/documents", label: "Document Intelligence", icon: FileSearch },
  { href: "/sources", label: "Data Sources", icon: Database },
  { href: "/iam", label: "Identity & Access", icon: KeyRound },
  { href: "/security", label: "Security Ops Center", icon: ShieldAlert },
  { href: "/privacy", label: "PII Governance", icon: Lock },
  { href: "/playground", label: "Retrieval Playground", icon: FlaskConical },
  { href: "/evaluation", label: "Evaluation Studio", icon: BarChart3 },
  { href: "/freshness", label: "Freshness & Conflicts", icon: Clock3 },
  { href: "/audit", label: "Observability & Audit", icon: Activity },
  { href: "/settings", label: "Admin & Settings", icon: Settings },
];

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const { user, demoAccounts, theme, toggleTheme, switchDemoIdentity, loading } = useAuth();
  const [mobileOpen, setMobileOpen] = useState(false);

  if (pathname === "/login") return <>{children}</>;

  const sidebarContent = (
    <div className="flex h-full flex-col">
      <div className="flex items-center gap-2.5 border-b border-[var(--border)] px-4 py-4">
        <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-gradient-to-br from-indigo-500 to-cyan-500 text-white shadow-sm">
          <Shield className="h-4 w-4" />
        </div>
        <div className="min-w-0">
          <p className="text-sm font-bold tracking-tight text-[var(--fg)]">VaultRAG</p>
          <p className="truncate text-[10px] font-medium uppercase tracking-wider text-cyan-400">
            Meridian Enterprise
          </p>
        </div>
      </div>

      <nav className="flex-1 overflow-y-auto px-2.5 py-3 space-y-0.5">
        {NAV_ITEMS.map(({ href, label, icon: Icon }) => {
          const active = pathname === href;
          return (
            <Link
              key={href}
              href={href}
              onClick={() => setMobileOpen(false)}
              className={cn(
                "flex items-center gap-2.5 rounded-lg px-3 py-2 text-[13px] font-medium transition-colors",
                active
                  ? "bg-indigo-500/15 text-indigo-400 border border-indigo-500/25"
                  : "text-[var(--muted)] hover:bg-[var(--surface-2)] hover:text-[var(--fg)] border border-transparent"
              )}
            >
              <Icon className="h-4 w-4 shrink-0" />
              <span className="truncate">{label}</span>
            </Link>
          );
        })}
      </nav>

      <div className="border-t border-[var(--border)] p-3">
        <div className="rounded-lg border border-[var(--border)] bg-[var(--surface-2)]/70 p-2.5">
          <div className="flex items-center gap-1.5 text-[10px] font-semibold uppercase tracking-wider text-emerald-400">
            <UserCheck className="h-3 w-3" />
            Pre-Retrieval ACL
          </div>
          <p className="mt-1 text-[11px] leading-relaxed text-[var(--muted)]">
            {user ? (
              <>
                <span className="font-medium text-[var(--fg)]">{user.tenant_name}</span>
                <br />
                Clearance: {classificationLabel(user.clearance_level)} · Policy v{user.policy_version}
              </>
            ) : (
              "Sign in to resolve tenant & ACL scope."
            )}
          </p>
        </div>
      </div>
    </div>
  );

  return (
    <div className="flex min-h-screen bg-[var(--bg)] text-[var(--fg)]">
      {/* Desktop Sidebar */}
      <aside className="hidden w-60 shrink-0 border-r border-[var(--border)] bg-[var(--surface)] lg:block lg:sticky lg:top-0 lg:h-screen">
        {sidebarContent}
      </aside>

      {/* Mobile Drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div className="fixed inset-0 bg-black/60" onClick={() => setMobileOpen(false)} />
          <aside className="relative z-10 w-64 max-w-[80vw] border-r border-[var(--border)] bg-[var(--surface)]">
            <button
              aria-label="Close navigation"
              onClick={() => setMobileOpen(false)}
              className="absolute right-3 top-3 rounded-lg p-1.5 text-[var(--muted)] hover:text-[var(--fg)]"
            >
              <X className="h-4 w-4" />
            </button>
            {sidebarContent}
          </aside>
        </div>
      )}

      {/* Main Column */}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 flex h-14 items-center justify-between gap-3 border-b border-[var(--border)] bg-[var(--surface)]/90 px-4 backdrop-blur-md lg:px-6">
          <div className="flex items-center gap-2.5 min-w-0">
            <button
              aria-label="Open navigation"
              onClick={() => setMobileOpen(true)}
              className="rounded-lg border border-[var(--border)] p-1.5 text-[var(--muted)] hover:text-[var(--fg)] lg:hidden"
            >
              <Menu className="h-4 w-4" />
            </button>
            <Badge tone="amber">SYNTHETIC DEMO</Badge>
            <span className="hidden text-xs text-[var(--muted)] md:inline truncate">
              Permission-Aware Enterprise Knowledge Intelligence
            </span>
          </div>

          <div className="flex items-center gap-2">
            {demoAccounts.length > 0 && (
              <select
                aria-label="Switch synthetic demo identity"
                value={user?.user_id || ""}
                onChange={(e) => switchDemoIdentity(e.target.value)}
                className="max-w-[210px] rounded-lg border border-[var(--border)] bg-[var(--surface-2)] px-2.5 py-1.5 text-xs font-medium text-[var(--fg)] focus:outline-none focus:ring-2 focus:ring-indigo-500/40"
              >
                {demoAccounts.map((acc) => (
                  <option key={acc.user_id} value={acc.user_id}>
                    {acc.full_name} — {acc.job_title} ({acc.tenant_id === "tenant_helios" ? "Helios" : "Meridian"})
                  </option>
                ))}
              </select>
            )}
            <button
              aria-label="Toggle theme"
              onClick={toggleTheme}
              className="rounded-lg border border-[var(--border)] bg-[var(--surface-2)] p-1.5 text-[var(--muted)] hover:text-[var(--fg)]"
            >
              {theme === "dark" ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
            </button>
            <Link
              href="/login"
              className="hidden sm:inline-flex items-center rounded-lg border border-[var(--border)] px-2.5 py-1.5 text-xs font-medium text-[var(--muted)] hover:text-[var(--fg)]"
            >
              Auth
            </Link>
          </div>
        </header>

        <main className="mx-auto w-full max-w-[1440px] flex-1 p-4 lg:p-6">
          {loading ? (
            <div className="space-y-4 py-8">
              <div className="h-8 w-56 animate-pulse rounded-lg bg-[var(--surface-2)]" />
              <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
                {[1, 2, 3, 4].map((i) => (
                  <div key={i} className="h-24 animate-pulse rounded-xl bg-[var(--surface-2)]" />
                ))}
              </div>
            </div>
          ) : (
            children
          )}
        </main>
      </div>
    </div>
  );
}
