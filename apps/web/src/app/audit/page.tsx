"use client";

import React, { useEffect, useState } from "react";
import { Activity, ShieldAlert } from "lucide-react";
import { apiFetch } from "@/lib/api";
import { useAuth } from "@/lib/auth-context";
import { formatDate } from "@/lib/utils";
import { Badge, Card, CardContent, CardHeader, CardTitle, PageHeader } from "@/components/ui/primitives";
import { RetrievalTrace } from "@/components/trace/RetrievalTrace";

export default function AuditPage() {
  const { user } = useAuth();
  const [logs, setLogs] = useState<any[]>([]);
  const [policies, setPolicies] = useState<any[]>([]);
  const [selected, setSelected] = useState<any>(null);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    if (!user) return;
    setErr(null);
    Promise.all([apiFetch("/api/v1/audit/logs"), apiFetch("/api/v1/audit/policies")])
      .then(([l, p]) => {
        setLogs(l.items || []);
        setPolicies(p.items || []);
        if (l.items?.length) setSelected(l.items[0]);
      })
      .catch((e) => setErr(e.message));
  }, [user]);

  if (err) {
    return (
      <div className="space-y-4">
        <PageHeader title="Observability & Audit Logs" subtitle="Request traces, policy versions, token usage, latency, and sanitized errors." />
        <Card className="border-amber-500/30 p-6 flex items-center gap-3">
          <ShieldAlert className="h-5 w-5 text-amber-400" />
          <p className="text-sm text-amber-300">Audit clearance required: {err}. Switch to Security Administrator or Super Administrator.</p>
        </Card>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <PageHeader title="Observability & Audit Logs" subtitle="Sanitized request traces, processing stage latencies, model versions, policy versions, and token counts." />

      {selected?.stages?.length > 0 && (
        <RetrievalTrace stages={selected.stages} traceId={selected.trace_id} />
      )}

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        <Card className="lg:col-span-2 overflow-hidden">
          <CardHeader><CardTitle className="flex items-center gap-2"><Activity className="h-4 w-4 text-cyan-400" /> Trace Logs ({logs.length})</CardTitle></CardHeader>
          <div className="overflow-x-auto max-h-[520px] overflow-y-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-[var(--border)] bg-[var(--surface-2)]/70 text-[11px] uppercase text-[var(--muted)]">
                <tr>
                  <th className="px-4 py-3">Trace ID</th>
                  <th className="px-3 py-3">User / Action</th>
                  <th className="px-3 py-3">Status</th>
                  <th className="px-3 py-3">Latency</th>
                  <th className="px-3 py-3">Policy</th>
                  <th className="px-3 py-3">PII Redact</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--border)]">
                {logs.map((r) => (
                  <tr key={r.id} onClick={() => setSelected(r)} className={`cursor-pointer hover:bg-[var(--surface-2)]/60 ${selected?.id === r.id ? "bg-indigo-500/10" : ""}`}>
                    <td className="px-4 py-2.5 font-mono text-[11px] text-cyan-400">{r.trace_id}</td>
                    <td className="px-3 py-2.5"><p className="font-medium">{r.action}</p><p className="text-[10px] text-[var(--muted)]">{r.user_id}</p></td>
                    <td className="px-3 py-2.5"><Badge tone={r.status === "abstained" ? "amber" : "emerald"}>{r.status}</Badge></td>
                    <td className="px-3 py-2.5 font-mono">{r.latency_ms.toFixed(1)}ms</td>
                    <td className="px-3 py-2.5 font-mono">v{r.policy_version}</td>
                    <td className="px-3 py-2.5 font-mono">{r.pii_redactions}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>

        <Card>
          <CardHeader><CardTitle>Policy Version History</CardTitle></CardHeader>
          <CardContent className="divide-y divide-[var(--border)] p-0">
            {policies.map((p) => (
              <div key={p.version} className="px-5 py-3 text-xs">
                <div className="flex justify-between">
                  <Badge tone="indigo">v{p.version}</Badge>
                  <span className="text-[10px] text-[var(--muted)]">{formatDate(p.created_at)}</span>
                </div>
                <p className="mt-1 text-[var(--fg)]">{p.description}</p>
                <p className="text-[10px] text-[var(--muted)]">Changed by {p.changed_by}</p>
              </div>
            ))}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
