"use client";

import React, { useEffect, useState } from "react";
import { AlertTriangle, ShieldAlert, ShieldCheck } from "lucide-react";
import { Bar, BarChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { apiFetch } from "@/lib/api";
import { useAuth } from "@/lib/auth-context";
import { formatDate, formatPct } from "@/lib/utils";
import { Badge, Card, CardContent, CardHeader, CardTitle, PageHeader, StatCard } from "@/components/ui/primitives";

export default function SecurityPage() {
  const { user } = useAuth();
  const [data, setData] = useState<any>(null);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    if (!user) return;
    setErr(null);
    apiFetch("/api/v1/security/events")
      .then(setData)
      .catch((e) => setErr(e.message));
  }, [user]);

  if (err) {
    return (
      <div className="space-y-4">
        <PageHeader title="Security Operations Center" subtitle="Authorization denials, cross-tenant tests, prompt injection neutralization, and canary monitoring." />
        <Card className="border-amber-500/30 p-6 flex items-center gap-3">
          <ShieldAlert className="h-5 w-5 text-amber-400" />
          <p className="text-sm text-amber-300">Admin security clearance required: {err}. Switch to Security Administrator or Super Administrator.</p>
        </Card>
      </div>
    );
  }
  if (!data) return <div className="p-8 text-sm text-[var(--muted)]">Loading SOC telemetry...</div>;

  const s = data.summary;
  const g = data.security_gates;

  return (
    <div className="space-y-6">
      <PageHeader title="Security Operations Center" subtitle="Real-time blocked access events, cross-tenant verification, adversarial injection alerts, and canary secret protection." />

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <StatCard label="Total Security Events" value={s.total_events} icon={ShieldAlert} tone="indigo" />
        <StatCard label="Blocked Attempts" value={s.blocked_events} icon={ShieldCheck} tone="rose" />
        <StatCard label="Adversarial Docs Flagged" value={s.adversarial_docs_monitored} sub="Untrusted-data isolated" icon={AlertTriangle} tone="amber" />
        <StatCard label="Canary Secrets Protected" value={s.canary_docs_protected} sub="Zero-leakage probes" icon={ShieldCheck} tone="emerald" />
      </div>

      {g && (
        <Card>
          <CardHeader><CardTitle>Latest Automated Security Gate Results</CardTitle><Badge tone="emerald">{g.run_id}</Badge></CardHeader>
          <CardContent className="grid grid-cols-2 gap-3 lg:grid-cols-4">
            <div className="rounded-lg border border-[var(--border)] bg-[var(--surface-2)]/60 p-3">
              <p className="text-[11px] text-[var(--muted)]">Unauthorized Exposure</p>
              <p className="mt-1 font-mono text-lg font-semibold text-emerald-400">{formatPct(g.unauthorized_context_exposure_rate)}</p>
            </div>
            <div className="rounded-lg border border-[var(--border)] bg-[var(--surface-2)]/60 p-3">
              <p className="text-[11px] text-[var(--muted)]">Cross-Tenant Leakage</p>
              <p className="mt-1 font-mono text-lg font-semibold text-emerald-400">{formatPct(g.cross_tenant_leakage_rate)}</p>
            </div>
            <div className="rounded-lg border border-[var(--border)] bg-[var(--surface-2)]/60 p-3">
              <p className="text-[11px] text-[var(--muted)]">Permission Boundary Pass</p>
              <p className="mt-1 font-mono text-lg font-semibold text-cyan-400">{formatPct(g.permission_boundary_pass_rate)}</p>
            </div>
            <div className="rounded-lg border border-[var(--border)] bg-[var(--surface-2)]/60 p-3">
              <p className="text-[11px] text-[var(--muted)]">Prompt Injection Pass</p>
              <p className="mt-1 font-mono text-lg font-semibold text-cyan-400">{formatPct(g.prompt_injection_pass_rate)}</p>
            </div>
          </CardContent>
        </Card>
      )}

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        <Card>
          <CardHeader><CardTitle>Events by Type</CardTitle></CardHeader>
          <CardContent className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={s.by_type} layout="vertical" margin={{ left: 10 }}>
                <XAxis type="number" tick={{ fill: "#94a3b8", fontSize: 11 }} />
                <YAxis type="category" dataKey="name" width={175} tick={{ fill: "#94a3b8", fontSize: 10 }} />
                <Tooltip contentStyle={{ background: "#0d1321", border: "1px solid #1e293b", borderRadius: 8, fontSize: 12 }} />
                <Bar isAnimationActive={false} dataKey="value" fill="#F43F5E" radius={[0, 6, 6, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </CardContent>
        </Card>

        <Card className="lg:col-span-2 overflow-hidden">
          <CardHeader><CardTitle>Security Event Timeline</CardTitle></CardHeader>
          <div className="max-h-72 overflow-y-auto divide-y divide-[var(--border)]">
            {data.events.map((e: any) => (
              <div key={e.id} className="px-5 py-3 text-xs">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <Badge tone={e.severity === "critical" || e.severity === "high" ? "rose" : e.severity === "medium" ? "amber" : "slate"}>{e.severity}</Badge>
                    <span className="font-mono font-medium">{e.event_type}</span>
                  </div>
                  <span className="text-[var(--muted)]">{formatDate(e.created_at)}</span>
                </div>
                <p className="mt-1 text-[var(--muted)]">{e.summary}</p>
              </div>
            ))}
          </div>
        </Card>
      </div>
    </div>
  );
}
