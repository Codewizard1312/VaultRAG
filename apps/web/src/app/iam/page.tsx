"use client";

import React, { useEffect, useState } from "react";
import { Check, KeyRound, ShieldAlert, X } from "lucide-react";
import { apiFetch } from "@/lib/api";
import { useAuth } from "@/lib/auth-context";
import { classificationLabel, classTone } from "@/lib/utils";
import { Badge, Card, CardContent, CardHeader, CardTitle, PageHeader } from "@/components/ui/primitives";

export default function IamPage() {
  const { user } = useAuth();
  const [data, setData] = useState<any>(null);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    if (!user) return;
    setErr(null);
    apiFetch("/api/v1/iam/overview")
      .then(setData)
      .catch((e) => setErr(e.message));
  }, [user]);

  if (err) {
    return (
      <div className="space-y-4">
        <PageHeader title="Identity & Access Management" subtitle="RBAC + ABAC governance, group memberships, clearances, and live permission matrix." />
        <Card className="border-amber-500/30 p-6 flex items-center gap-3">
          <ShieldAlert className="h-5 w-5 text-amber-400 shrink-0" />
          <p className="text-sm text-amber-300">
            Access restricted: {err}. Switch to <strong>Super Administrator</strong> or <strong>Security Administrator</strong> in the top bar to manage IAM.
          </p>
        </Card>
      </div>
    );
  }

  if (!data) return <div className="p-8 text-sm text-[var(--muted)]">Loading IAM overview...</div>;

  return (
    <div className="space-y-6">
      <PageHeader
        title="Identity & Access Management"
        subtitle="Super Administrators manage roles and clearances, yet do NOT bypass document-level explicit-deny or clearance ACLs."
        badge={<Badge tone="indigo">{data.users.length} identities</Badge>}
      />

      <Card>
        <CardHeader><CardTitle className="flex items-center gap-2"><KeyRound className="h-4 w-4 text-cyan-400" /> Interactive Permission Matrix (Live Policy Evaluation)</CardTitle></CardHeader>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-[11px]">
            <thead className="border-b border-[var(--border)] bg-[var(--surface-2)]/70 uppercase text-[var(--muted)]">
              <tr>
                <th className="sticky left-0 bg-[var(--surface-2)] px-4 py-3 min-w-[230px]">Document / Class</th>
                {data.users.map((u: any) => (
                  <th key={u.id} className="px-2 py-3 text-center whitespace-nowrap">
                    <p className="font-semibold text-[var(--fg)]">{u.full_name.split(" ")[0]}</p>
                    <p className="font-normal text-[9px]">{classificationLabel(u.clearance_level)}</p>
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-[var(--border)]">
              {data.permission_matrix.map((row: any) => (
                <tr key={row.document_id}>
                  <td className="sticky left-0 bg-[var(--surface)] px-4 py-2.5">
                    <p className="font-medium truncate max-w-[240px]">{row.title}</p>
                    <div className="mt-0.5 flex items-center gap-1.5">
                      <Badge tone={classTone(row.classification_level)}>{row.classification_level}</Badge>
                      <span className="text-[10px] text-[var(--muted)]">{row.department}</span>
                    </div>
                  </td>
                  {data.users.map((u: any) => {
                    const cell = row.access[u.id];
                    return (
                      <td key={u.id} className="px-2 py-2.5 text-center" title={cell?.reason}>
                        {cell?.allowed ? (
                          <span className="inline-flex h-6 w-6 items-center justify-center rounded-md bg-emerald-500/15 text-emerald-400">
                            <Check className="h-3.5 w-3.5" />
                          </span>
                        ) : (
                          <span className="inline-flex h-6 w-6 items-center justify-center rounded-md bg-rose-500/10 text-rose-400/80">
                            <X className="h-3.5 w-3.5" />
                          </span>
                        )}
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader><CardTitle>Tenant Users</CardTitle></CardHeader>
          <CardContent className="divide-y divide-[var(--border)] p-0">
            {data.users.map((u: any) => (
              <div key={u.id} className="flex items-center justify-between gap-3 px-5 py-3 text-xs">
                <div>
                  <p className="font-semibold">{u.full_name} {u.is_external && <Badge tone="slate">External</Badge>}</p>
                  <p className="text-[11px] text-[var(--muted)]">{u.job_title} · {u.department}</p>
                </div>
                <div className="flex items-center gap-1.5">
                  <Badge tone={classTone(classificationLabel(u.clearance_level))}>{classificationLabel(u.clearance_level)}</Badge>
                </div>
              </div>
            ))}
          </CardContent>
        </Card>

        <Card>
          <CardHeader><CardTitle>Enterprise Groups</CardTitle></CardHeader>
          <CardContent className="divide-y divide-[var(--border)] p-0">
            {data.groups.map((g: any) => (
              <div key={g.id} className="flex items-center justify-between gap-3 px-5 py-3 text-xs">
                <div>
                  <p className="font-semibold">{g.name}</p>
                  <p className="text-[11px] text-[var(--muted)]">{g.description}</p>
                </div>
                <Badge tone="cyan">{g.department}</Badge>
              </div>
            ))}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
