"use client";

import React, { useEffect, useState } from "react";
import { RotateCcw, Save, ShieldAlert } from "lucide-react";
import { apiFetch } from "@/lib/api";
import { useAuth } from "@/lib/auth-context";
import { Badge, Button, Card, CardContent, CardHeader, CardTitle, PageHeader } from "@/components/ui/primitives";

export default function SettingsPage() {
  const { user, refreshUser } = useAuth();
  const [cfg, setCfg] = useState<any>(null);
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    if (!user) return;
    setErr(null);
    apiFetch("/api/v1/admin/settings")
      .then(setCfg)
      .catch((e) => setErr(e.message));
  }, [user]);

  const handleSave = async () => {
    setMsg(null);
    const { _runtime, ...rest } = cfg;
    await apiFetch("/api/v1/admin/settings", { method: "PUT", body: JSON.stringify({ settings: rest }) });
    setMsg("Settings saved and authorization-aware query cache invalidated.");
  };

  const handleReset = async () => {
    if (!confirm("Reset synthetic enterprise dataset to initial baseline?")) return;
    setMsg("Resetting dataset...");
    await apiFetch("/api/v1/admin/reset-demo", { method: "POST" });
    await refreshUser();
    setMsg("Synthetic demo dataset restored to reproducible seed state.");
  };

  if (err) {
    return (
      <div className="space-y-4">
        <PageHeader title="Administration & Settings" subtitle="Model provider, chunking, retrieval, security, and data retention controls." />
        <Card className="border-amber-500/30 p-6 flex items-center gap-3">
          <ShieldAlert className="h-5 w-5 text-amber-400" />
          <p className="text-sm text-amber-300">Administrator access required: {err}. Switch to Super Administrator or Security Administrator.</p>
        </Card>
      </div>
    );
  }
  if (!cfg) return <div className="p-8 text-sm text-[var(--muted)]">Loading settings...</div>;

  return (
    <div className="space-y-6">
      <PageHeader
        title="Administration & Settings"
        subtitle="Configure LLM providers, chunking defaults, retrieval depth, PII policy, and reproducible demo resets."
        actions={
          <>
            <Button variant="secondary" size="sm" onClick={handleReset}><RotateCcw className="h-3.5 w-3.5" /> Reset Demo Data</Button>
            <Button size="sm" onClick={handleSave}><Save className="h-3.5 w-3.5" /> Save Settings</Button>
          </>
        }
      />

      {msg && <div className="rounded-xl border border-emerald-500/30 bg-emerald-500/10 px-4 py-3 text-xs text-emerald-300">{msg}</div>}

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader><CardTitle>Model & Retrieval Configuration</CardTitle></CardHeader>
          <CardContent className="space-y-4 text-xs">
            <div>
              <label className="text-[var(--muted)] font-medium">LLM Generation Provider</label>
              <select value={cfg.llm_provider} onChange={(e) => setCfg({ ...cfg, llm_provider: e.target.value })} className="mt-1 w-full rounded-lg border border-[var(--border)] bg-[var(--surface-2)] px-3 py-2">
                <option value="extractive">Extractive Grounded Fallback (Zero Cost / Offline)</option>
                <option value="gemini">Google Gemini (Free-tier API Key required)</option>
                <option value="openai_compatible">OpenAI-Compatible (Groq / OpenRouter)</option>
                <option value="ollama">Ollama Local Inference</option>
              </select>
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="text-[var(--muted)] font-medium">Top-K Retrieval</label>
                <input type="number" min={1} max={25} value={cfg.top_k} onChange={(e) => setCfg({ ...cfg, top_k: Number(e.target.value) })} className="mt-1 w-full rounded-lg border border-[var(--border)] bg-[var(--surface-2)] px-3 py-2" />
              </div>
              <div>
                <label className="text-[var(--muted)] font-medium">Rerank Depth</label>
                <input type="number" min={5} max={40} value={cfg.rerank_depth} onChange={(e) => setCfg({ ...cfg, rerank_depth: Number(e.target.value) })} className="mt-1 w-full rounded-lg border border-[var(--border)] bg-[var(--surface-2)] px-3 py-2" />
              </div>
            </div>
            <div>
              <label className="text-[var(--muted)] font-medium">Default Chunk Strategy</label>
              <select value={cfg.chunk_strategy} onChange={(e) => setCfg({ ...cfg, chunk_strategy: e.target.value })} className="mt-1 w-full rounded-lg border border-[var(--border)] bg-[var(--surface-2)] px-3 py-2">
                <option value="heading_aware">heading_aware</option>
                <option value="recursive">recursive</option>
                <option value="sentence">sentence</option>
                <option value="fixed">fixed</option>
                <option value="parent_child">parent_child</option>
              </select>
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader><CardTitle>Privacy, Security & Runtime Info</CardTitle></CardHeader>
          <CardContent className="space-y-4 text-xs">
            <label className="flex items-center justify-between rounded-lg border border-[var(--border)] bg-[var(--surface-2)]/60 p-3">
              <span>Allow Restricted PII to External LLM</span>
              <input type="checkbox" checked={Boolean(cfg.allow_restricted_pii_external)} onChange={(e) => setCfg({ ...cfg, allow_restricted_pii_external: e.target.checked })} />
            </label>
            <label className="flex items-center justify-between rounded-lg border border-[var(--border)] bg-[var(--surface-2)]/60 p-3">
              <span>Strict Fail-Closed ACL Metadata Quarantine</span>
              <input type="checkbox" checked={Boolean(cfg.strict_fail_closed)} onChange={(e) => setCfg({ ...cfg, strict_fail_closed: e.target.checked })} />
            </label>
            <div className="rounded-lg border border-[var(--border)] bg-[var(--surface-2)]/50 p-3 space-y-1.5 font-mono text-[11px]">
              <div className="flex justify-between"><span>Database</span><Badge tone="cyan">{cfg._runtime.database_dialect}</Badge></div>
              <div className="flex justify-between"><span>Embedding Backend</span><span>{cfg._runtime.embedding_backend}</span></div>
              <div className="flex justify-between"><span>Reranker Backend</span><span>{cfg._runtime.reranker_backend}</span></div>
              <div className="flex justify-between"><span>Max Upload MB</span><span>{cfg._runtime.max_upload_mb}</span></div>
              <div className="flex justify-between"><span>Cache Entries / Hits</span><span>{cfg._runtime.cache_stats.entries} / {cfg._runtime.cache_stats.hits}</span></div>
            </div>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
