"use client";

import React, { useEffect, useState } from "react";
import { Lock, ScanLine, ShieldCheck } from "lucide-react";
import { Bar, BarChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { apiFetch } from "@/lib/api";
import { useAuth } from "@/lib/auth-context";
import { classTone } from "@/lib/utils";
import { Badge, Button, Card, CardContent, CardHeader, CardTitle, PageHeader, StatCard } from "@/components/ui/primitives";

export default function PrivacyPage() {
  const { user } = useAuth();
  const [data, setData] = useState<any>(null);
  const [sample, setSample] = useState("Employee EMP-40999 | email: test.person@meridian-synth.example | Aadhaar-like: 2345 6789 0123 | PAN: ABCDE1234F | Card: 4111 1111 1111 1111 | Key: MRD_SEC_SYNTH_9999XYZ123456");
  const [scanResult, setScanResult] = useState<any>(null);

  useEffect(() => {
    if (!user) return;
    apiFetch("/api/v1/privacy/overview").then(setData).catch(() => {});
  }, [user]);

  const runScan = async () => {
    const res = await apiFetch("/api/v1/privacy/scan", { method: "POST", body: JSON.stringify({ text: sample }) });
    setScanResult(res);
  };

  if (!data) return <div className="p-8 text-sm text-[var(--muted)]">Loading PII governance metrics...</div>;

  return (
    <div className="space-y-6">
      <PageHeader title="PII Governance Center" subtitle="Synthetic sensitive-data classification, role-dependent redaction, and external-LLM exfiltration blocking." badge={<Badge tone="amber">Probabilistic · Not Compliance Cert</Badge>} />

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
        <StatCard label="Flagged PII Docs in Scope" value={data.summary.pii_documents_in_scope} icon={Lock} tone="rose" />
        <StatCard label="Total Redaction Events" value={data.summary.total_redaction_events} icon={ShieldCheck} tone="amber" />
        <StatCard label="External LLM Policy" value={data.policy.allow_restricted_pii_external ? "Permitted" : "Blocked"} sub={`Mode: ${data.policy.redaction_mode}`} icon={ScanLine} tone="emerald" />
      </div>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader><CardTitle>Detected PII Categories (Authorized Scope)</CardTitle></CardHeader>
          <CardContent className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={data.summary.by_category}>
                <XAxis dataKey="name" tick={{ fill: "#94a3b8", fontSize: 10 }} angle={-20} textAnchor="end" height={45} />
                <YAxis tick={{ fill: "#94a3b8", fontSize: 11 }} />
                <Tooltip contentStyle={{ background: "#0d1321", border: "1px solid #1e293b", borderRadius: 8, fontSize: 12 }} />
                <Bar isAnimationActive={false} dataKey="value" fill="#F59E0B" radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </CardContent>
        </Card>

        <Card>
          <CardHeader><CardTitle>Interactive Synthetic PII Redaction Tester</CardTitle></CardHeader>
          <CardContent className="space-y-3 text-xs">
            <textarea rows={4} value={sample} onChange={(e) => setSample(e.target.value)} className="w-full rounded-lg border border-[var(--border)] bg-[var(--surface-2)] p-3 font-mono text-[11px]" />
            <Button size="sm" onClick={runScan}><ScanLine className="h-3.5 w-3.5" /> Scan & Redact</Button>
            {scanResult && (
              <div className="rounded-lg border border-emerald-500/30 bg-emerald-500/8 p-3 space-y-2">
                <p className="font-semibold text-emerald-400">Detected {scanResult.finding_count} entities ({scanResult.categories.join(", ")})</p>
                <p className="font-mono text-[11px] whitespace-pre-wrap">{scanResult.redacted_text}</p>
              </div>
            )}
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader><CardTitle>Flagged Documents in Your Authorized Scope</CardTitle></CardHeader>
        <div className="divide-y divide-[var(--border)]">
          {data.flagged_documents.length === 0 ? (
            <p className="p-5 text-xs text-[var(--muted)]">Zero PII-flagged documents are accessible to your current identity.</p>
          ) : (
            data.flagged_documents.map((d: any) => (
              <div key={d.document_id} className="flex flex-wrap items-center justify-between gap-2 px-5 py-3 text-xs">
                <div>
                  <p className="font-medium">{d.title}</p>
                  <p className="text-[11px] text-[var(--muted)]">{d.department} · {d.document_id}</p>
                </div>
                <div className="flex flex-wrap gap-1.5">
                  <Badge tone={classTone(d.classification_level)}>{d.classification_level}</Badge>
                  <Badge tone="rose">{d.pii_classification}</Badge>
                </div>
              </div>
            ))
          )}
        </div>
      </Card>
    </div>
  );
}
