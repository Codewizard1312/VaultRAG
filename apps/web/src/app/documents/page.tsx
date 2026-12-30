"use client";

import React, { useCallback, useEffect, useState } from "react";
import { FileText, RefreshCw, Search, Trash2, Layers } from "lucide-react";
import { apiFetch } from "@/lib/api";
import { useAuth } from "@/lib/auth-context";
import { classTone, formatDate } from "@/lib/utils";
import { Badge, Button, Card, PageHeader } from "@/components/ui/primitives";

export default function DocumentsPage() {
  const { user } = useAuth();
  const [docs, setDocs] = useState<any[]>([]);
  const [total, setTotal] = useState(0);
  const [q, setQ] = useState("");
  const [dept, setDept] = useState("");
  const [cls, setCls] = useState("");
  const [selected, setSelected] = useState<any | null>(null);
  const [chunks, setChunks] = useState<any[]>([]);

  const loadDocs = useCallback(async () => {
    if (!user) return;
    const params = new URLSearchParams({ limit: "100" });
    if (q.trim()) params.set("q", q.trim());
    if (dept) params.set("department", dept);
    if (cls) params.set("classification", cls);
    const res = await apiFetch(`/api/v1/documents?${params.toString()}`);
    setDocs(res.items || []);
    setTotal(res.total || 0);
  }, [user, q, dept, cls]);

  useEffect(() => {
    loadDocs();
  }, [loadDocs]);

  const inspectDoc = async (docId: string) => {
    const [detail, chunkData] = await Promise.all([
      apiFetch(`/api/v1/documents/${docId}`),
      apiFetch(`/api/v1/documents/${docId}/chunks`),
    ]);
    setSelected(detail);
    setChunks(chunkData.chunks || []);
  };

  const handleReindex = async (docId: string) => {
    await apiFetch(`/api/v1/documents/${docId}/reindex`, { method: "POST" });
    await inspectDoc(docId);
    loadDocs();
  };

  const handleDelete = async (docId: string) => {
    if (!confirm("Soft-delete this document from retrieval?")) return;
    await apiFetch(`/api/v1/documents/${docId}`, { method: "DELETE" });
    setSelected(null);
    loadDocs();
  };

  return (
    <div className="space-y-5">
      <PageHeader
        title="Document Intelligence"
        subtitle="Explore strictly authorized documents, classification badges, version lineage, and chunk-level previews."
        badge={<Badge tone="cyan">{total} authorized</Badge>}
      />

      <Card className="p-4 flex flex-wrap items-center gap-3">
        <div className="relative flex-1 min-w-[220px]">
          <Search className="h-4 w-4 text-[var(--muted)] absolute left-3 top-2.5" />
          <input
            value={q}
            onChange={(e) => setQ(e.target.value)}
            placeholder="Search authorized document titles..."
            className="w-full rounded-lg border border-[var(--border)] bg-[var(--surface-2)] pl-9 pr-3 py-2 text-xs"
          />
        </div>
        <select value={dept} onChange={(e) => setDept(e.target.value)} className="rounded-lg border border-[var(--border)] bg-[var(--surface-2)] px-3 py-2 text-xs">
          <option value="">All Departments</option>
          {["Engineering", "Human Resources", "Finance", "Legal", "Customer Support", "Sales", "IT and Security", "Executive Management"].map((d) => (
            <option key={d} value={d}>{d}</option>
          ))}
        </select>
        <select value={cls} onChange={(e) => setCls(e.target.value)} className="rounded-lg border border-[var(--border)] bg-[var(--surface-2)] px-3 py-2 text-xs">
          <option value="">All Classifications</option>
          {["public", "internal", "confidential", "restricted"].map((c) => (
            <option key={c} value={c}>{c}</option>
          ))}
        </select>
      </Card>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        <Card className="lg:col-span-2 overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-[var(--border)] bg-[var(--surface-2)]/70 text-[11px] uppercase text-[var(--muted)]">
                <tr>
                  <th className="px-4 py-3">Document</th>
                  <th className="px-3 py-3">Dept</th>
                  <th className="px-3 py-3">Class</th>
                  <th className="px-3 py-3">PII</th>
                  <th className="px-3 py-3">Ver</th>
                  <th className="px-3 py-3">Chunks</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--border)]">
                {docs.map((d) => (
                  <tr
                    key={d.id}
                    onClick={() => inspectDoc(d.id)}
                    className={`cursor-pointer hover:bg-[var(--surface-2)]/60 transition ${selected?.id === d.id ? "bg-indigo-500/10" : ""}`}
                  >
                    <td className="px-4 py-3">
                      <p className="font-medium text-[var(--fg)]">{d.title}</p>
                      <p className="font-mono text-[10px] text-[var(--muted)]">{d.id} · {d.source_type}</p>
                    </td>
                    <td className="px-3 py-3 text-[var(--muted)]">{d.department}</td>
                    <td className="px-3 py-3">
                      <Badge tone={classTone(d.classification_level)}>{d.classification_level}</Badge>
                    </td>
                    <td className="px-3 py-3">
                      {d.pii_classification !== "none" ? (
                        <Badge tone="rose">{d.pii_classification}</Badge>
                      ) : (
                        <span className="text-[var(--muted)]">—</span>
                      )}
                    </td>
                    <td className="px-3 py-3 font-mono">
                      v{d.version_number}
                      {d.is_superseded && <span className="ml-1 text-amber-400">old</span>}
                    </td>
                    <td className="px-3 py-3 font-mono">{d.chunk_count}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>

        <Card className="h-[calc(100vh-250px)] min-h-[420px] flex flex-col">
          <div className="border-b border-[var(--border)] px-4 py-3 flex items-center justify-between">
            <span className="text-xs font-semibold flex items-center gap-1.5">
              <FileText className="h-3.5 w-3.5 text-cyan-400" />
              Authorized Inspector
            </span>
            {selected && (
              <div className="flex gap-1">
                <Button variant="ghost" size="sm" onClick={() => handleReindex(selected.id)} title="Reindex"><RefreshCw className="h-3.5 w-3.5" /></Button>
                <Button variant="ghost" size="sm" onClick={() => handleDelete(selected.id)} title="Delete"><Trash2 className="h-3.5 w-3.5 text-rose-400" /></Button>
              </div>
            )}
          </div>
          <div className="flex-1 overflow-y-auto p-4 space-y-4 text-xs">
            {!selected ? (
              <p className="text-[var(--muted)]">Select any authorized document row to inspect redacted content, metadata, version lineage, and chunks.</p>
            ) : (
              <>
                <div>
                  <h3 className="text-sm font-semibold">{selected.title}</h3>
                  <p className="mt-1 text-[var(--muted)]">
                    Updated {formatDate(selected.updated_at)} · SHA {selected.content_hash} · Authority {selected.source_authority}/5
                  </p>
                  <div className="mt-2 flex flex-wrap gap-1.5">
                    <Badge tone={classTone(selected.classification_level)}>{selected.classification_level}</Badge>
                    {selected.is_superseded && <Badge tone="amber">Superseded</Badge>}
                    {selected.has_prompt_injection && <Badge tone="rose">Untrusted Injection Marker</Badge>}
                    {selected.redaction_count > 0 && <Badge tone="amber">{selected.redaction_count} PII redacted</Badge>}
                  </div>
                </div>
                <div className="rounded-lg border border-[var(--border)] bg-[var(--surface-2)]/60 p-3 whitespace-pre-wrap leading-relaxed max-h-56 overflow-y-auto">
                  {selected.content_preview}
                </div>
                <div>
                  <p className="mb-2 font-semibold flex items-center gap-1.5"><Layers className="h-3.5 w-3.5 text-indigo-400" /> Chunks ({chunks.length})</p>
                  <div className="space-y-2">
                    {chunks.map((c) => (
                      <div key={c.chunk_id} className="rounded-lg border border-[var(--border)] p-2.5">
                        <div className="flex justify-between font-mono text-[10px] text-[var(--muted)]">
                          <span>{c.heading || `Chunk #${c.chunk_index}`}</span>
                          <span>{c.token_count} tok · {c.strategy}</span>
                        </div>
                        <p className="mt-1 text-[11px] line-clamp-3">{c.content}</p>
                      </div>
                    ))}
                  </div>
                </div>
              </>
            )}
          </div>
        </Card>
      </div>
    </div>
  );
}
