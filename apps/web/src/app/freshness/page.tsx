"use client";

import React, { useEffect, useState } from "react";
import { AlertTriangle, Clock3, GitCompareArrows } from "lucide-react";
import { apiFetch } from "@/lib/api";
import { useAuth } from "@/lib/auth-context";
import { formatDate } from "@/lib/utils";
import { Badge, Card, CardContent, CardHeader, CardTitle, PageHeader, StatCard } from "@/components/ui/primitives";

export default function FreshnessPage() {
  const { user } = useAuth();
  const [data, setData] = useState<any>(null);

  useEffect(() => {
    if (!user) return;
    apiFetch("/api/v1/freshness/overview").then(setData).catch(() => {});
  }, [user]);

  if (!data) return <div className="p-8 text-sm text-[var(--muted)]">Loading freshness & conflict intelligence...</div>;

  return (
    <div className="space-y-6">
      <PageHeader title="Knowledge Freshness & Conflicts" subtitle="Temporal policy lineage, expired/superseded documents, source-authority ranking, and side-by-side contradictions." />

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
        <StatCard label="Expired Documents" value={data.summary.expired_count} icon={Clock3} tone="amber" />
        <StatCard label="Superseded Versions" value={data.summary.superseded_count} icon={Clock3} tone="indigo" />
        <StatCard label="Conflict Families" value={data.summary.conflict_groups_count} icon={GitCompareArrows} tone="rose" />
      </div>

      <div className="space-y-4">
        {data.conflict_groups.map((cg: any) => (
          <Card key={cg.conflict_group}>
            <CardHeader>
              <CardTitle className="flex items-center gap-2">
                <AlertTriangle className="h-4 w-4 text-amber-400" />
                {cg.topic}
              </CardTitle>
              <Badge tone="cyan">{cg.department}</Badge>
            </CardHeader>
            <CardContent className="grid grid-cols-1 gap-3 md:grid-cols-3">
              {cg.sources.map((s: any) => (
                <div key={s.id} className={`rounded-xl border p-3 text-xs ${s.is_superseded ? "border-amber-500/30 bg-amber-500/5" : s.source_authority >= 5 ? "border-emerald-500/30 bg-emerald-500/5" : "border-[var(--border)] bg-[var(--surface-2)]/50"}`}>
                  <div className="flex items-center justify-between gap-2 mb-1.5">
                    <Badge tone={s.is_superseded ? "amber" : s.source_authority >= 5 ? "emerald" : "slate"}>
                      {s.is_superseded ? "SUPERSEDED" : s.source_authority >= 5 ? "AUTHORITATIVE" : "INFORMAL"}
                    </Badge>
                    <span className="font-mono text-[10px] text-[var(--muted)]">Auth {s.source_authority}/5 · v{s.version_number}</span>
                  </div>
                  <p className="font-semibold text-[var(--fg)]">{s.title}</p>
                  <p className="mt-1 text-[11px] text-[var(--muted)] line-clamp-4">{s.excerpt}</p>
                  <p className="mt-2 font-mono text-[10px] text-[var(--muted)]">
                    Eff {formatDate(s.effective_date)} · Exp {formatDate(s.expiry_date)}
                  </p>
                </div>
              ))}
            </CardContent>
          </Card>
        ))}
      </div>
    </div>
  );
}
