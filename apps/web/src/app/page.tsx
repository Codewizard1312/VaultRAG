"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import {
  Activity,
  ArrowUpRight,
  BarChart3,
  Clock3,
  Database,
  FileText,
  Layers,
  Lock,
  MessageSquareText,
  ShieldAlert,
  ShieldCheck,
  Zap,
} from "lucide-react";
import {
  Bar,
  BarChart,
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { apiFetch } from "@/lib/api";
import { useAuth } from "@/lib/auth-context";
import { formatDate, formatPct } from "@/lib/utils";
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  PageHeader,
  Skeleton,
  StatCard,
} from "@/components/ui/primitives";

const PIE_COLORS = ["#10B981", "#22D3EE", "#F59E0B", "#F43F5E", "#6366F1"];

export default function CommandCenterPage() {
  const { user } = useAuth();
  const [data, setData] = useState<any>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!user) return;
    setError(null);
    apiFetch("/api/v1/dashboard/summary")
      .then(setData)
      .catch((e) => setError(e.message));
  }, [user]);

  if (!user) {
    return (
      <Card className="p-8 text-center">
        <p className="text-sm text-[var(--muted)]">Please sign in to access the Enterprise Command Center.</p>
        <Link href="/login" className="mt-4 inline-block">
          <Button>Open Authentication</Button>
        </Link>
      </Card>
    );
  }

  if (error) {
    return (
      <Card className="border-rose-500/30 p-6">
        <p className="text-sm text-rose-400">Failed to load dashboard metrics: {error}</p>
      </Card>
    );
  }

  if (!data) {
    return (
      <div className="space-y-4">
        <Skeleton className="h-10 w-72" />
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
          {[1, 2, 3, 4, 5, 6, 7, 8].map((i) => <Skeleton key={i} className="h-24" />)}
        </div>
      </div>
    );
  }

  const m = data.metrics;
  const ev = data.latest_evaluation?.metrics;

  return (
    <div className="space-y-6">
      <PageHeader
        title="Enterprise Command Center"
        subtitle={`Live metrics computed strictly from ${data.scope_note === "tenant_admin_overview" ? "tenant security overview" : "your authorized document scope"}.`}
        badge={<Badge tone="cyan">Policy v{m.policy_version}</Badge>}
        actions={
          <>
            <Link href="/assistant">
              <Button size="sm">
                <MessageSquareText className="h-3.5 w-3.5" />
                Ask Assistant
              </Button>
            </Link>
            <Link href="/evaluation">
              <Button variant="secondary" size="sm">
                <BarChart3 className="h-3.5 w-3.5" />
                Evaluation Studio
              </Button>
            </Link>
          </>
        }
      />

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard label="Authorized Indexed Docs" value={m.indexed_documents} sub={data.scope_note === "tenant_admin_overview" ? `${m.tenant_total_documents} total in tenant` : "Scoped to your ACLs"} icon={FileText} tone="indigo" />
        <StatCard label="Authorized Chunks" value={m.total_chunks} sub={`Embedding: ${data.models.embedding}`} icon={Layers} tone="cyan" />
        <StatCard label="Active Data Sources" value={m.active_sources} sub="Export & upload connectors" icon={Database} tone="emerald" />
        <StatCard label="Search & RAG Requests" value={m.search_requests} sub={`Answer rate: ${m.answer_rate_pct}%`} icon={Activity} tone="indigo" />
        <StatCard label="Citation Coverage" value={`${m.citation_coverage_pct}%`} sub="Validated authorized tags" icon={ShieldCheck} tone="emerald" />
        <StatCard label="Blocked Access Events" value={m.authorization_denials ?? "Scoped"} sub={m.authorization_denials !== null ? "Admin SOC telemetry" : "Hidden for non-admins"} icon={ShieldAlert} tone="rose" />
        <StatCard label="PII Redaction Events" value={m.pii_redaction_events} sub={`${m.pii_documents_in_scope} flagged docs in scope`} icon={Lock} tone="amber" />
        <StatCard label="Latency P50 / P95" value={`${m.latency.p50_ms} / ${m.latency.p95_ms} ms`} sub={`Cache hits: ${m.cache_stats.hits}`} icon={Zap} tone="cyan" />
      </div>

      {/* Charts */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardHeader>
            <CardTitle>Authorized Documents by Department</CardTitle>
            <Badge tone="slate">{data.breakdowns.by_department.length} departments</Badge>
          </CardHeader>
          <CardContent className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={data.breakdowns.by_department} margin={{ top: 8, right: 12, left: -12, bottom: 24 }}>
                <XAxis dataKey="name" tick={{ fill: "#94a3b8", fontSize: 11 }} angle={-22} textAnchor="end" interval={0} />
                <YAxis tick={{ fill: "#94a3b8", fontSize: 11 }} />
                <Tooltip contentStyle={{ background: "#0d1321", border: "1px solid #1e293b", borderRadius: 8, fontSize: 12 }} />
                <Bar isAnimationActive={false} dataKey="value" fill="#6366F1" radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Classification Distribution</CardTitle>
            <Badge tone="indigo">ACL Scoped</Badge>
          </CardHeader>
          <CardContent className="flex h-72 flex-col items-center justify-center">
            <ResponsiveContainer width="100%" height="78%">
              <PieChart>
                <Pie isAnimationActive={false} data={data.breakdowns.by_classification} dataKey="value" nameKey="name" innerRadius={48} outerRadius={78} paddingAngle={3}>
                  {data.breakdowns.by_classification.map((_: any, idx: number) => (
                    <Cell key={idx} fill={PIE_COLORS[idx % PIE_COLORS.length]} />
                  ))}
                </Pie>
                <Tooltip contentStyle={{ background: "#0d1321", border: "1px solid #1e293b", borderRadius: 8, fontSize: 12 }} />
              </PieChart>
            </ResponsiveContainer>
            <div className="flex flex-wrap justify-center gap-3 text-[11px] text-[var(--muted)]">
              {data.breakdowns.by_classification.map((item: any, idx: number) => (
                <span key={item.name} className="inline-flex items-center gap-1 capitalize">
                  <span className="h-2 w-2 rounded-full" style={{ background: PIE_COLORS[idx % PIE_COLORS.length] }} />
                  {item.name}: {item.value}
                </span>
              ))}
            </div>
          </CardContent>
        </Card>
      </div>

      {/* Eval Snapshot + Recent Activity */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Latest Benchmark Gate Summary</CardTitle>
            <Link href="/evaluation" className="inline-flex items-center gap-1 text-xs font-medium text-indigo-400 hover:underline">
              Full Report <ArrowUpRight className="h-3 w-3" />
            </Link>
          </CardHeader>
          <CardContent>
            {ev ? (
              <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
                {[
                  { label: "Recall@5", val: formatPct(ev.recall_5), tone: "emerald" },
                  { label: "MRR", val: (ev.mrr ?? 0).toFixed(3), tone: "cyan" },
                  { label: "nDCG@10", val: (ev.ndcg_10 ?? 0).toFixed(3), tone: "indigo" },
                  { label: "Unauth Exposure", val: formatPct(ev.unauthorized_context_exposure_rate), tone: ev.unauthorized_context_exposure_rate === 0 ? "emerald" : "rose" },
                  { label: "Cross-Tenant Leak", val: formatPct(ev.cross_tenant_leakage_rate), tone: ev.cross_tenant_leakage_rate === 0 ? "emerald" : "rose" },
                  { label: "Abstention Acc.", val: formatPct(ev.abstention_accuracy), tone: ev.abstention_accuracy >= 0.8 ? "emerald" : "amber" },
                ].map((k) => (
                  <div key={k.label} className="rounded-lg border border-[var(--border)] bg-[var(--surface-2)]/60 p-3">
                    <p className="text-[11px] text-[var(--muted)]">{k.label}</p>
                    <p className={`mt-1 font-mono text-base font-semibold text-${k.tone}-400`}>{k.val}</p>
                  </div>
                ))}
              </div>
            ) : (
              <p className="text-sm text-[var(--muted)]">No evaluation run recorded yet. Execute a benchmark in Evaluation Studio.</p>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Recent Authorized Request Traces</CardTitle>
            <Link href="/audit" className="inline-flex items-center gap-1 text-xs font-medium text-indigo-400 hover:underline">
              Audit Logs <ArrowUpRight className="h-3 w-3" />
            </Link>
          </CardHeader>
          <CardContent className="p-0">
            {data.recent_activity.length === 0 ? (
              <p className="p-5 text-sm text-[var(--muted)]">No requests yet for this identity. Try querying Knowledge Assistant.</p>
            ) : (
              <div className="divide-y divide-[var(--border)]">
                {data.recent_activity.map((evRow: any) => (
                  <div key={evRow.trace_id} className="flex items-center justify-between gap-3 px-5 py-2.5 text-xs">
                    <div className="min-w-0">
                      <span className="font-mono text-[11px] text-cyan-400">{evRow.trace_id}</span>
                      <span className="ml-2 text-[var(--muted)]">{evRow.action}</span>
                    </div>
                    <div className="flex items-center gap-2 shrink-0">
                      <Badge tone={evRow.status === "abstained" ? "amber" : "emerald"}>{evRow.status}</Badge>
                      <span className="font-mono text-[var(--muted)]">{evRow.latency_ms.toFixed(0)}ms</span>
                      <span className="hidden text-[var(--muted)] sm:inline">{formatDate(evRow.created_at)}</span>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
