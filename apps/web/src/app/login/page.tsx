"use client";

import React, { useState } from "react";
import { useRouter } from "next/navigation";
import { Shield, Lock, ArrowRight } from "lucide-react";
import { useAuth } from "@/lib/auth-context";
import { Badge, Button, Card, CardContent } from "@/components/ui/primitives";
import { classificationLabel, classTone } from "@/lib/utils";

export default function LoginPage() {
  const router = useRouter();
  const { demoAccounts, login, switchDemoIdentity } = useAuth();
  const [email, setEmail] = useState("elena.rostova@meridian-synth.example");
  const [password, setPassword] = useState("VaultRAG!Demo2026");
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setErr(null);
    setBusy(true);
    try {
      await login(email, password);
      router.push("/");
    } catch (ex: any) {
      setErr(ex.message || "Login failed");
    } finally {
      setBusy(false);
    }
  };

  const handleDemo = async (userId: string) => {
    setErr(null);
    setBusy(true);
    try {
      await switchDemoIdentity(userId);
      router.push("/");
    } catch (ex: any) {
      setErr(ex.message || "Demo switch failed");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-[var(--bg)] p-4">
      <div className="grid w-full max-w-5xl grid-cols-1 gap-6 lg:grid-cols-5">
        <Card className="lg:col-span-2 p-6 flex flex-col justify-between">
          <div>
            <div className="flex items-center gap-2.5 mb-6">
              <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-indigo-500 to-cyan-500 text-white">
                <Shield className="h-5 w-5" />
              </div>
              <div>
                <h1 className="text-lg font-bold tracking-tight">VaultRAG</h1>
                <p className="text-[11px] uppercase tracking-wider text-cyan-400">Enterprise Security Auth</p>
              </div>
            </div>
            <h2 className="text-xl font-semibold">Sign in to Meridian Technologies</h2>
            <p className="mt-1 text-xs text-[var(--muted)]">
              Authentication resolves your tenant, roles, group memberships, and clearance strictly server-side.
            </p>

            <form onSubmit={handleSubmit} className="mt-6 space-y-4">
              <div>
                <label className="text-xs font-medium text-[var(--muted)]">Work Email</label>
                <input
                  type="email"
                  required
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-[var(--border)] bg-[var(--surface-2)] px-3 py-2 text-sm text-[var(--fg)] focus:outline-none focus:ring-2 focus:ring-indigo-500/40"
                />
              </div>
              <div>
                <label className="text-xs font-medium text-[var(--muted)]">Password</label>
                <input
                  type="password"
                  required
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-[var(--border)] bg-[var(--surface-2)] px-3 py-2 text-sm text-[var(--fg)] focus:outline-none focus:ring-2 focus:ring-indigo-500/40"
                />
              </div>
              {err && <p className="text-xs text-rose-400">{err}</p>}
              <Button type="submit" disabled={busy} className="w-full">
                <Lock className="h-3.5 w-3.5" />
                Sign In Securely
              </Button>
            </form>
          </div>
          <p className="mt-6 text-[11px] text-[var(--muted)]">
            Synthetic demo password: <code className="font-mono text-cyan-400">VaultRAG!Demo2026</code>
          </p>
        </Card>

        <Card className="lg:col-span-3">
          <div className="flex items-center justify-between border-b border-[var(--border)] px-5 py-4">
            <div>
              <h3 className="text-sm font-semibold">Controlled Synthetic Demo Identities</h3>
              <p className="text-xs text-[var(--muted)]">
                Switch personas to test pre-retrieval RBAC, explicit-deny, and cross-tenant isolation.
              </p>
            </div>
            <Badge tone="amber">DEMO ONLY</Badge>
          </div>
          <CardContent className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
            {demoAccounts.map((acc) => {
              const lvl = classificationLabel(acc.clearance_level);
              return (
                <button
                  key={acc.user_id}
                  disabled={busy}
                  onClick={() => handleDemo(acc.user_id)}
                  className="group flex flex-col items-start gap-1.5 rounded-xl border border-[var(--border)] bg-[var(--surface-2)]/50 p-3 text-left transition hover:border-indigo-500/40 hover:bg-indigo-500/5"
                >
                  <div className="flex w-full items-center justify-between gap-2">
                    <span className="text-xs font-semibold text-[var(--fg)] truncate">{acc.full_name}</span>
                    <ArrowRight className="h-3.5 w-3.5 text-[var(--muted)] transition group-hover:translate-x-0.5 group-hover:text-indigo-400" />
                  </div>
                  <span className="text-[11px] text-[var(--muted)] truncate w-full">{acc.job_title} · {acc.department}</span>
                  <div className="flex flex-wrap items-center gap-1.5 pt-0.5">
                    <Badge tone={acc.tenant_id === "tenant_helios" ? "rose" : "indigo"}>
                      {acc.tenant_id === "tenant_helios" ? "Helios Tenant" : "Meridian"}
                    </Badge>
                    <Badge tone={classTone(lvl)}>{lvl}</Badge>
                    {acc.is_external && <Badge tone="slate">External</Badge>}
                  </div>
                </button>
              );
            })}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
