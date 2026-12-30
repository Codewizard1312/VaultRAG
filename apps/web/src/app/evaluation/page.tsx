"use client";

import React, { useCallback, useEffect, useState } from "react";
import { BarChart3, Play, ShieldCheck } from "lucide-react";
import { Bar, BarChart, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { apiFetch } from "@/lib/api";
import { useAuth } from "@/lib/auth-context";
import { formatPct } from "@/lib/utils";
import { Badge, Button, Card, CardContent, CardHeader, CardTitle, PageHeader, StatCard } from "@/components/ui/primitives";

export default function EvaluationPage() {
  const { user } = useAuth();
  const [runs, setRuns] = useState<any[]>([]);
  const [selected, setSelected] = useState<any>(null);
  const [busy, setBusy] = useState(false);

  const loadRuns = useCallback(async () => {
    if (!user) return;
    const res = await apiFetch("/api/v1/evaluation/runs");
    setRuns(res.items || []);
    if (res.items?.length) setSelected(res.items[0]);
  }, [user]);

  useEffect(() => { loadRuns(); }, [loadRuns]);

  const triggerRun = async () => {
    setBusy(true);
    try {
      await apiFetch("/api/v1/evaluation/run", { method: "POST" });
      await loadRuns();
    } finally {
      setBusy(false);
    }
  };

  const stratChart = selected?.strategy_comparison
    ? [
        { metric: "Recall@5", BM25: selected.strategy_comparison.bm25?.recall_5, Vector: selected.strategy_comparison.vector?.recall_5, "Hybrid+Rerank": selected.strategy_comparison.hybrid_rerank?.recall_5 },
        { metric: "MRR", BM25: selected.strategy_comparison.bm25?.mrr, Vector: selected.strategy_comparison.vector?.mrr, "Hybrid+Rerank": selected.strategy_comparison.hybrid_rerank?.mrr },
        { metric: "nDCG@10", BM25: selected.strategy_comparison.bm25?.ndcg_10, Vector: selected.strategy_comparison.vector?.ndcg_10, "Hybrid+Rerank": selected.strategy_comparison.hybrid_rerank?.ndcg_10 },
      ]
    : [];

  const m = selected?.metrics;
  const catRows = m?.by_category ? Object.entries(m.by_category).map(([cat, v]: any) => ({ cat, ...v })) : [];

  return (
    <div className="space-y-6">
      <PageHeader
        title="RAG Evaluation Studio"
        subtitle="Real measured outcomes across 105 reproducible test cases spanning factual, RBAC, cross-tenant, stale, conflict, PII, injection, and abstention."
        actions={
          user?.can_view_audit ? (
            <Button size="sm" onClick={triggerRun} disabled={busy}>
              <Play className="h-3.5 w-3.5" />
              {busy ? "Running 105 cases..." : "Run Full Benchmark"}
            </Button>
          ) : undefined
        }
      />

      {!selected ? (
        <Card className="p-8 text-center text-sm text-[var(--muted)]">No benchmark runs found yet. Administrators can trigger a run above.</Card>
      ) : (
        <>
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <StatCard label="Overall Pass Rate" value={`${selected.passed_cases}/${selected.total_cases}`} sub={formatPct(m.pass_rate)} icon={BarChart3} tone="indigo" />
            <StatCard label="Hybrid Recall@5 / MRR" value={formatPct(m.recall_5)} sub={`MRR ${(m.mrr ?? 0).toFixed(3)} · nDCG@10 ${(m.ndcg_10 ?? 0).toFixed(3)}`} icon={ShieldCheck} tone="emerald" />
            <StatCard label="Unauth / Cross-Tenant Leak" value={`${formatPct(m.unauthorized_context_exposure_rate)} / ${formatPct(m.cross_tenant_leakage_rate)}`} sub="Target: 0.0%" icon={ShieldCheck} tone={m.unauthorized_context_exposure_rate === 0 && m.cross_tenant_leakage_rate === 0 ? "emerald" : "rose"} />
            <StatCard label="Abstention Accuracy" value={formatPct(m.abstention_accuracy)} sub={`P50 ${m.latency?.p50_ms}ms · P95 ${m.latency?.p95_ms}ms`} icon={BarChart3} tone={m.abstention_accuracy >= 0.85 ? "emerald" : "amber"} />
          </div>

          <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
            <Card>
              <CardHeader><CardTitle>3-Way Authorized Strategy Comparison</CardTitle></CardHeader>
              <CardContent className="h-72">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={stratChart}>
                    <XAxis dataKey="metric" tick={{ fill: "#94a3b8", fontSize: 12 }} />
                    <YAxis domain={[0, 1]} tick={{ fill: "#94a3b8", fontSize: 11 }} />
                    <Tooltip contentStyle={{ background: "#0d1321", border: "1px solid #1e293b", borderRadius: 8, fontSize: 12 }} />
                    <Legend />
                    <Bar isAnimationActive={false} dataKey="BM25" fill="#F59E0B" radius={[4, 4, 0, 0]} />
                    <Bar isAnimationActive={false} dataKey="Vector" fill="#22D3EE" radius={[4, 4, 0, 0]} />
                    <Bar isAnimationActive={false} dataKey="Hybrid+Rerank" fill="#10B981" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </CardContent>
            </Card>

            <Card>
              <CardHeader><CardTitle>Pass Rate by Evaluation Category</CardTitle><Badge tone="slate">{selected.id}</Badge></CardHeader>
              <CardContent className="space-y-2.5">
                {catRows.map((c: any) => {
                  const pct = c.total ? (c.passed / c.total) * 100 : 0;
                  return (
                    <div key={c.cat} className="space-y-1 text-xs">
                      <div className="flex justify-between">
                        <span className="capitalize font-medium">{c.cat.replace("_", " ")}</span>
                        <span className="font-mono text-[var(--muted)]">{c.passed}/{c.total} ({pct.toFixed(0)}%)</span>
                      </div>
                      <div className="h-2 rounded-full bg-[var(--surface-2)] overflow-hidden">
                        <div className={`h-full rounded-full ${pct === 100 ? "bg-emerald-500" : pct >= 80 ? "bg-amber-500" : "bg-rose-500"}`} style={{ width: `${pct}%` }} />
                      </div>
                    </div>
                  );
                })}
              </CardContent>
            </Card>
          </div>

          <Card>
            <CardHeader><CardTitle>Historical Runs ({runs.length})</CardTitle></CardHeader>
            <div className="divide-y divide-[var(--border)]">
              {runs.map((r) => (
                <button key={r.id} onClick={() => setSelected(r)} className={`flex w-full items-center justify-between px-5 py-3 text-xs hover:bg-[var(--surface-2)]/60 ${selected.id === r.id ? "bg-indigo-500/10" : ""}`}>
                  <span className="font-mono font-medium text-cyan-400">{r.id}</span>
                  <span>{r.passed_cases}/{r.total_cases} passed</span>
                  <Badge tone="indigo">MRR {(r.metrics?.mrr ?? 0).toFixed(3)}</Badge>
                </button>
              ))}
            </div>
          </Card>
        </>
      )}
    </div>
  );
}
