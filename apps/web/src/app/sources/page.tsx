"use client";

import React, { useCallback, useEffect, useState } from "react";
import { CheckCircle2, Database, RefreshCw, UploadCloud, XCircle } from "lucide-react";
import { apiFetch } from "@/lib/api";
import { useAuth } from "@/lib/auth-context";
import { formatDate } from "@/lib/utils";
import { Badge, Button, Card, CardContent, CardHeader, CardTitle, PageHeader } from "@/components/ui/primitives";

export default function SourcesPage() {
  const { user } = useAuth();
  const [sources, setSources] = useState<any[]>([]);
  const [jobs, setJobs] = useState<any[]>([]);
  const [file, setFile] = useState<File | null>(null);
  const [title, setTitle] = useState("");
  const [dept, setDept] = useState("Engineering");
  const [cls, setCls] = useState("internal");
  const [strategy, setStrategy] = useState("heading_aware");
  const [uploadMsg, setUploadMsg] = useState<{ tone: "emerald" | "rose" | "amber"; text: string } | null>(null);
  const [busy, setBusy] = useState(false);

  const loadAll = useCallback(async () => {
    if (!user) return;
    const [s, j] = await Promise.all([
      apiFetch("/api/v1/sources"),
      apiFetch("/api/v1/sources/jobs"),
    ]);
    setSources(s.items || []);
    setJobs(j.items || []);
  }, [user]);

  useEffect(() => { loadAll(); }, [loadAll]);

  const handleUpload = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!file) return;
    setBusy(true);
    setUploadMsg(null);
    try {
      const fd = new FormData();
      fd.append("file", file);
      fd.append("title", title);
      fd.append("department", dept);
      fd.append("classification_level", cls);
      fd.append("chunk_strategy", strategy);
      const res = await apiFetch("/api/v1/documents/upload", { method: "POST", body: fd });
      setUploadMsg({
        tone: res.quarantined ? "amber" : "emerald",
        text: res.quarantined
          ? `Document quarantined (missing/invalid ACL metadata). Job ${res.job_id}.`
          : `Indexed '${res.document.title}' into ${res.document.chunk_count} chunks.${res.injection_warnings?.length ? ` Warning: ${res.injection_warnings.length} injection markers flagged.` : ""}`,
      });
      setFile(null);
      setTitle("");
      loadAll();
    } catch (ex: any) {
      setUploadMsg({ tone: "rose", text: ex.message });
    } finally {
      setBusy(false);
    }
  };

  const retryJob = async (id: string) => {
    await apiFetch(`/api/v1/sources/jobs/${id}/retry`, { method: "POST" });
    loadAll();
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="Data Source Management"
        subtitle="Multi-source export connectors, validated drag-and-drop uploads, duplicate detection, and ingestion job monitoring."
      />

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardHeader>
            <CardTitle>Connected Enterprise Sources</CardTitle>
            <Badge tone="emerald">Export Mode (Free Tier)</Badge>
          </CardHeader>
          <CardContent className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            {sources.map((s) => (
              <div key={s.id} className="rounded-xl border border-[var(--border)] bg-[var(--surface-2)]/50 p-3.5">
                <div className="flex items-start justify-between gap-2">
                  <div className="flex items-center gap-2 min-w-0">
                    <Database className="h-4 w-4 text-cyan-400 shrink-0" />
                    <p className="text-xs font-semibold truncate">{s.name}</p>
                  </div>
                  <Badge tone="emerald">{s.status}</Badge>
                </div>
                <p className="mt-1.5 text-[11px] text-[var(--muted)]">{s.description}</p>
                <div className="mt-2.5 flex items-center justify-between text-[10px] font-mono text-[var(--muted)]">
                  <span>{s.source_type} · {s.connector_mode}</span>
                  <span>{s.document_count !== null ? `${s.document_count} docs` : "ACL scoped"}</span>
                </div>
              </div>
            ))}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Secure Document Upload</CardTitle>
            <Badge tone="indigo">Untrusted Input Guard</Badge>
          </CardHeader>
          <CardContent>
            <form onSubmit={handleUpload} className="space-y-3 text-xs">
              <label className="flex cursor-pointer flex-col items-center justify-center rounded-xl border-2 border-dashed border-[var(--border)] bg-[var(--surface-2)]/50 p-5 text-center hover:border-indigo-500/50 transition">
                <UploadCloud className="h-6 w-6 text-indigo-400 mb-1.5" />
                <span className="font-medium">{file ? file.name : "Drop or select PDF, DOCX, MD, TXT, CSV, JSON, HTML"}</span>
                <span className="mt-0.5 text-[10px] text-[var(--muted)]">Max 10 MB · Binary signatures validated</span>
                <input type="file" className="hidden" onChange={(e) => setFile(e.target.files?.[0] || null)} />
              </label>
              <input value={title} onChange={(e) => setTitle(e.target.value)} placeholder="Optional document title" className="w-full rounded-lg border border-[var(--border)] bg-[var(--surface-2)] px-3 py-2" />
              <div className="grid grid-cols-2 gap-2">
                <select value={dept} onChange={(e) => setDept(e.target.value)} className="rounded-lg border border-[var(--border)] bg-[var(--surface-2)] px-2.5 py-2">
                  {["Engineering", "Human Resources", "Finance", "Legal", "Customer Support", "Sales", "IT and Security", "Executive Management"].map((d) => <option key={d} value={d}>{d}</option>)}
                </select>
                <select value={cls} onChange={(e) => setCls(e.target.value)} className="rounded-lg border border-[var(--border)] bg-[var(--surface-2)] px-2.5 py-2">
                  {["public", "internal", "confidential", "restricted"].map((c) => <option key={c} value={c}>{c}</option>)}
                </select>
              </div>
              <select value={strategy} onChange={(e) => setStrategy(e.target.value)} className="w-full rounded-lg border border-[var(--border)] bg-[var(--surface-2)] px-2.5 py-2">
                <option value="heading_aware">Chunking: Heading-Aware (Default)</option>
                <option value="recursive">Chunking: Recursive</option>
                <option value="sentence">Chunking: Sentence</option>
                <option value="fixed">Chunking: Fixed-Size</option>
                <option value="parent_child">Chunking: Parent-Child</option>
              </select>
              {uploadMsg && (
                <div className={`rounded-lg border p-2.5 text-[11px] ${uploadMsg.tone === "emerald" ? "border-emerald-500/30 bg-emerald-500/10 text-emerald-300" : uploadMsg.tone === "amber" ? "border-amber-500/30 bg-amber-500/10 text-amber-300" : "border-rose-500/30 bg-rose-500/10 text-rose-300"}`}>
                  {uploadMsg.text}
                </div>
              )}
              <Button type="submit" disabled={!file || busy} className="w-full">
                {busy ? "Validating & Indexing..." : "Ingest Document"}
              </Button>
            </form>
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader><CardTitle>Ingestion & Sync Job History</CardTitle></CardHeader>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-[var(--border)] bg-[var(--surface-2)]/70 text-[11px] uppercase text-[var(--muted)]">
              <tr>
                <th className="px-4 py-3">File / Batch</th>
                <th className="px-3 py-3">Status</th>
                <th className="px-3 py-3">Chunks</th>
                <th className="px-3 py-3">Duration</th>
                <th className="px-3 py-3">Created</th>
                <th className="px-3 py-3">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[var(--border)]">
              {jobs.map((j) => (
                <tr key={j.id}>
                  <td className="px-4 py-3">
                    <p className="font-medium">{j.filename}</p>
                    {j.error_message && <p className="text-[11px] text-rose-400">{j.error_message}</p>}
                  </td>
                  <td className="px-3 py-3">
                    <Badge tone={j.status === "completed" ? "emerald" : j.status === "failed" ? "rose" : "amber"}>
                      {j.status === "completed" ? <CheckCircle2 className="h-3 w-3" /> : j.status === "failed" ? <XCircle className="h-3 w-3" /> : null}
                      {j.status}
                    </Badge>
                  </td>
                  <td className="px-3 py-3 font-mono">{j.chunks_created}</td>
                  <td className="px-3 py-3 font-mono">{j.duration_ms.toFixed(0)}ms</td>
                  <td className="px-3 py-3 text-[var(--muted)]">{formatDate(j.created_at)}</td>
                  <td className="px-3 py-3">
                    {j.status === "failed" && (
                      <Button variant="secondary" size="sm" onClick={() => retryJob(j.id)}>
                        <RefreshCw className="h-3 w-3" /> Retry
                      </Button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
    </div>
  );
}
