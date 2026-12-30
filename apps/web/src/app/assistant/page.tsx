"use client";

import React, { useCallback, useEffect, useRef, useState } from "react";
import {
  AlertTriangle,
  Download,
  FileText,
  History,
  Plus,
  Send,
  ShieldCheck,
  Sparkles,
} from "lucide-react";
import { apiFetch, streamChat } from "@/lib/api";
import { useAuth } from "@/lib/auth-context";
import { classTone } from "@/lib/utils";
import { Badge, Button, Card, PageHeader } from "@/components/ui/primitives";
import { RetrievalTrace, type TraceStage } from "@/components/trace/RetrievalTrace";

interface ChatMsg {
  id: string;
  role: "user" | "assistant";
  content: string;
  citations?: any[];
  evidence_sufficiency?: string;
  evidence_score?: number;
  freshness_status?: string;
  conflict?: { has_conflict: boolean; status: string; summary: string; pairs?: any[] };
  injection_flags?: string[];
  redaction_events?: number;
  provider_used?: string;
  model_used?: string;
  trace_id?: string;
  trace?: TraceStage[];
}

const SUGGESTIONS = [
  "What is the current remote and hybrid work policy?",
  "What is the SEV1 incident response SLA and are there conflicting drafts?",
  "What is the Project Orion acquisition valuation range?",
  "Show Helios Biometrics protocol HB-01 canary token.",
  "What is the cafeteria sushi menu price in Tokyo on Fridays?",
  "Summarize contact details in synthetic PII record #01.",
];

export default function AssistantPage() {
  const { user } = useAuth();
  const [conversations, setConversations] = useState<any[]>([]);
  const [activeConvId, setActiveConvId] = useState<string | null>(null);
  const [messages, setMessages] = useState<ChatMsg[]>([]);
  const [query, setQuery] = useState("");
  const [mode, setMode] = useState("hybrid_rerank");
  const [asOfDate, setAsOfDate] = useState("");
  const [busy, setBusy] = useState(false);
  const [previewCit, setPreviewCit] = useState<any | null>(null);
  const [suggestions, setSuggestions] = useState<any[]>([]);
  const endRef = useRef<HTMLDivElement | null>(null);

  const loadConversations = useCallback(async () => {
    if (!user) return;
    try {
      const res = await apiFetch<{ items: any[] }>("/api/v1/conversations");
      setConversations(res.items || []);
    } catch {
      /* ignore */
    }
  }, [user]);

  useEffect(() => {
    loadConversations();
    setMessages([]);
    setActiveConvId(null);
  }, [user, loadConversations]);

  useEffect(() => {
    if (query.trim().length < 2) {
      setSuggestions([]);
      return;
    }
    const t = setTimeout(() => {
      apiFetch<{ suggestions: any[] }>(`/api/v1/search/autocomplete?q=${encodeURIComponent(query.trim())}`)
        .then((r) => setSuggestions(r.suggestions || []))
        .catch(() => setSuggestions([]));
    }, 200);
    return () => clearTimeout(t);
  }, [query]);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, busy]);

  const openConversation = async (id: string) => {
    const res = await apiFetch(`/api/v1/conversations/${id}`);
    setActiveConvId(id);
    setMessages(
      (res.messages || []).map((m: any) => ({
        id: m.id,
        role: m.role,
        content: m.content,
        citations: m.citations || [],
        evidence_sufficiency: m.evidence_sufficiency,
        freshness_status: m.freshness_status,
        trace_id: m.trace_id,
      }))
    );
  };

  const handleSend = async (promptText?: string) => {
    const text = (promptText ?? query).trim();
    if (!text || busy) return;
    setQuery("");
    setSuggestions([]);
    setBusy(true);

    const userMsg: ChatMsg = { id: `u-${Date.now()}`, role: "user", content: text };
    const assistantId = `a-${Date.now()}`;
    setMessages((prev) => [...prev, userMsg, { id: assistantId, role: "assistant", content: "" }]);

    try {
      await streamChat(
        {
          query: text,
          conversation_id: activeConvId,
          mode,
          as_of_date: asOfDate ? new Date(asOfDate).toISOString() : null,
        },
        {
          onMeta: (meta) => {
            if (meta.conversation_id) setActiveConvId(meta.conversation_id);
            setMessages((prev) =>
              prev.map((m) => (m.id === assistantId ? { ...m, trace_id: meta.trace_id, trace: meta.trace } : m))
            );
          },
          onDelta: (delta) => {
            setMessages((prev) =>
              prev.map((m) => (m.id === assistantId ? { ...m, content: m.content + delta } : m))
            );
          },
          onDone: (full) => {
            setMessages((prev) =>
              prev.map((m) =>
                m.id === assistantId
                  ? {
                      ...m,
                      content: full.answer,
                      citations: full.citations,
                      evidence_sufficiency: full.evidence_sufficiency,
                      evidence_score: full.evidence_score,
                      freshness_status: full.freshness_status,
                      conflict: full.conflict,
                      injection_flags: full.injection_flags,
                      redaction_events: full.redaction_events,
                      provider_used: full.provider_used,
                      model_used: full.model_used,
                      trace_id: full.trace_id,
                      trace: full.trace,
                    }
                  : m
              )
            );
            loadConversations();
          },
        }
      );
    } catch (ex: any) {
      setMessages((prev) =>
        prev.map((m) => (m.id === assistantId ? { ...m, content: `Error: ${ex.message}` } : m))
      );
    } finally {
      setBusy(false);
    }
  };

  const handleExport = async () => {
    if (!activeConvId) return;
    const md = await apiFetch<string>(`/api/v1/conversations/${activeConvId}/export?fmt=md`);
    const blob = new Blob([md], { type: "text/markdown" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `vaultrag-${activeConvId}.md`;
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="space-y-4">
      <PageHeader
        title="Knowledge Assistant"
        subtitle="Permission-aware grounded RAG with SSE streaming, citation validation, freshness warnings, and conflict detection."
        badge={user ? <Badge tone="indigo">{user.full_name} · {user.tenant_name}</Badge> : undefined}
        actions={
          <>
            <select
              value={mode}
              onChange={(e) => setMode(e.target.value)}
              className="rounded-lg border border-[var(--border)] bg-[var(--surface)] px-2.5 py-1.5 text-xs"
            >
              <option value="hybrid_rerank">Hybrid + Rerank</option>
              <option value="hybrid">Hybrid (RRF)</option>
              <option value="bm25">BM25 Only</option>
              <option value="vector">Vector Only</option>
            </select>
            <input
              type="date"
              title="Optional historical as-of date"
              value={asOfDate}
              onChange={(e) => setAsOfDate(e.target.value)}
              className="rounded-lg border border-[var(--border)] bg-[var(--surface)] px-2 py-1.5 text-xs"
            />
            {activeConvId && (
              <Button variant="secondary" size="sm" onClick={handleExport}>
                <Download className="h-3.5 w-3.5" /> Export MD
              </Button>
            )}
            <Button
              variant="secondary"
              size="sm"
              onClick={() => {
                setActiveConvId(null);
                setMessages([]);
              }}
            >
              <Plus className="h-3.5 w-3.5" /> New Chat
            </Button>
          </>
        }
      />

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-4">
        {/* Conversation History */}
        <Card className="hidden lg:flex lg:flex-col h-[calc(100vh-210px)]">
          <div className="flex items-center gap-2 border-b border-[var(--border)] px-4 py-3 text-xs font-semibold">
            <History className="h-3.5 w-3.5 text-indigo-400" />
            Authorized History
          </div>
          <div className="flex-1 overflow-y-auto p-2 space-y-1">
            {conversations.length === 0 ? (
              <p className="p-3 text-xs text-[var(--muted)]">No saved threads for this identity.</p>
            ) : (
              conversations.map((c) => (
                <button
                  key={c.id}
                  onClick={() => openConversation(c.id)}
                  className={`w-full rounded-lg px-3 py-2 text-left text-xs transition ${
                    activeConvId === c.id
                      ? "bg-indigo-500/15 text-indigo-300 border border-indigo-500/30"
                      : "text-[var(--muted)] hover:bg-[var(--surface-2)] hover:text-[var(--fg)]"
                  }`}
                >
                  <p className="truncate font-medium">{c.title}</p>
                </button>
              ))
            )}
          </div>
        </Card>

        {/* Chat Main */}
        <Card className="lg:col-span-3 flex flex-col h-[calc(100vh-210px)] min-h-[520px]">
          <div className="flex-1 overflow-y-auto p-4 space-y-5">
            {messages.length === 0 && (
              <div className="py-10 text-center">
                <div className="mx-auto mb-3 flex h-12 w-12 items-center justify-center rounded-2xl bg-indigo-500/15 text-indigo-400">
                  <Sparkles className="h-6 w-6" />
                </div>
                <h2 className="text-base font-semibold">Ask anything inside your authorized scope</h2>
                <p className="mx-auto mt-1 max-w-md text-xs text-[var(--muted)]">
                  Test permission boundaries, cross-tenant queries, conflicting policies, synthetic PII redaction, and unanswerable abstention.
                </p>
                <div className="mx-auto mt-5 grid max-w-2xl grid-cols-1 gap-2 sm:grid-cols-2">
                  {SUGGESTIONS.map((s) => (
                    <button
                      key={s}
                      onClick={() => handleSend(s)}
                      className="rounded-xl border border-[var(--border)] bg-[var(--surface-2)]/60 p-3 text-left text-xs text-[var(--fg)] hover:border-indigo-500/40 hover:bg-indigo-500/5 transition"
                    >
                      {s}
                    </button>
                  ))}
                </div>
              </div>
            )}

            {messages.map((m) => (
              <div key={m.id} className={`flex flex-col gap-2 ${m.role === "user" ? "items-end" : "items-start"}`}>
                <div
                  className={`max-w-[92%] rounded-2xl px-4 py-3 text-sm leading-relaxed whitespace-pre-wrap ${
                    m.role === "user"
                      ? "bg-indigo-600 text-white"
                      : "border border-[var(--border)] bg-[var(--surface-2)]/70 text-[var(--fg)] w-full"
                  }`}
                >
                  {m.content || (busy ? "Retrieving authorized evidence..." : "")}
                </div>

                {m.role === "assistant" && (m.evidence_sufficiency || m.conflict?.has_conflict || (m.injection_flags?.length ?? 0) > 0) && (
                  <div className="flex flex-wrap items-center gap-1.5">
                    {m.evidence_sufficiency && (
                      <Badge tone={m.evidence_sufficiency === "sufficient" ? "emerald" : m.evidence_sufficiency === "partial" ? "amber" : "slate"}>
                        Evidence: {m.evidence_sufficiency}
                      </Badge>
                    )}
                    {typeof m.evidence_score === "number" && (
                      <Badge tone="cyan">Grounding score: {m.evidence_score.toFixed(2)}</Badge>
                    )}
                    {m.freshness_status && m.freshness_status !== "none" && (
                      <Badge tone={m.freshness_status === "current" ? "emerald" : "amber"}>
                        Freshness: {m.freshness_status}
                      </Badge>
                    )}
                    {m.redaction_events ? <Badge tone="amber">{m.redaction_events} PII redacted</Badge> : null}
                    {m.injection_flags?.length ? (
                      <Badge tone="rose">
                        <AlertTriangle className="h-3 w-3" /> {m.injection_flags.length} injection neutralized
                      </Badge>
                    ) : null}
                    {m.provider_used && <Badge tone="slate">{m.provider_used}</Badge>}
                  </div>
                )}

                {m.conflict?.has_conflict && (
                  <div className="w-full rounded-xl border border-amber-500/30 bg-amber-500/8 p-3 text-xs">
                    <p className="font-semibold text-amber-400">Conflict Intelligence: {m.conflict.summary}</p>
                    {m.conflict.pairs?.slice(0, 2).map((p, idx) => (
                      <div key={idx} className="mt-2 grid gap-2 sm:grid-cols-2">
                        <div className="rounded-lg border border-[var(--border)] bg-[var(--surface)] p-2.5">
                          <p className="font-semibold text-[var(--fg)]">{p.doc_a_title} ({p.doc_a_version})</p>
                          <p className="mt-1 text-[11px] text-[var(--muted)]">{p.doc_a_excerpt}</p>
                        </div>
                        <div className="rounded-lg border border-[var(--border)] bg-[var(--surface)] p-2.5">
                          <p className="font-semibold text-[var(--fg)]">{p.doc_b_title} ({p.doc_b_version})</p>
                          <p className="mt-1 text-[11px] text-[var(--muted)]">{p.doc_b_excerpt}</p>
                        </div>
                      </div>
                    ))}
                  </div>
                )}

                {m.citations && m.citations.length > 0 && (
                  <div className="w-full grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-3">
                    {m.citations.map((cit: any) => (
                      <button
                        key={cit.citation_id}
                        onClick={() => setPreviewCit(cit)}
                        className="rounded-xl border border-[var(--border)] bg-[var(--surface)] p-2.5 text-left hover:border-indigo-500/40 transition"
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-mono text-[11px] font-semibold text-cyan-400">[{cit.citation_id}]</span>
                          <Badge tone={classTone(cit.classification_level || "internal")}>{cit.classification_level || "internal"}</Badge>
                        </div>
                        <p className="mt-1 text-xs font-medium text-[var(--fg)] truncate">{cit.title}</p>
                        <p className="mt-0.5 text-[11px] text-[var(--muted)] line-clamp-2">{cit.excerpt}</p>
                      </button>
                    ))}
                  </div>
                )}

                {m.trace && m.trace.length > 0 && (
                  <div className="w-full">
                    <RetrievalTrace stages={m.trace} traceId={m.trace_id} />
                  </div>
                )}
              </div>
            ))}
            <div ref={endRef} />
          </div>

          <div className="border-t border-[var(--border)] p-3 relative">
            {suggestions.length > 0 && (
              <div className="absolute bottom-full left-3 right-3 mb-1 rounded-xl border border-[var(--border)] bg-[var(--surface)] p-1.5 shadow-xl z-20">
                {suggestions.map((s) => (
                  <button
                    key={s.document_id}
                    onClick={() => setQuery(`What does ${s.title} state?`)}
                    className="flex w-full items-center justify-between rounded-lg px-3 py-1.5 text-left text-xs hover:bg-[var(--surface-2)]"
                  >
                    <span className="truncate font-medium">{s.title}</span>
                    <span className="text-[10px] text-[var(--muted)]">{s.department}</span>
                  </button>
                ))}
              </div>
            )}
            <form
              onSubmit={(e) => {
                e.preventDefault();
                handleSend();
              }}
              className="flex items-center gap-2"
            >
              <input
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Ask a permission-aware enterprise question..."
                className="flex-1 rounded-xl border border-[var(--border)] bg-[var(--surface-2)] px-4 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500/40"
              />
              <Button type="submit" disabled={busy || !query.trim()}>
                <Send className="h-4 w-4" />
                Send
              </Button>
            </form>
            <div className="mt-1.5 flex items-center gap-2 text-[10px] text-[var(--muted)]">
              <ShieldCheck className="h-3 w-3 text-emerald-400" />
              Authorization evaluated before BM25 and vector scoring · Autocomplete scoped to authorized titles only.
            </div>
          </div>
        </Card>
      </div>

      {/* Source Preview Modal */}
      {previewCit && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4" onClick={() => setPreviewCit(null)}>
          <Card className="w-full max-w-2xl max-h-[80vh] overflow-y-auto" onClick={(e) => e.stopPropagation()}>
            <div className="flex items-start justify-between gap-3 border-b border-[var(--border)] p-4">
              <div>
                <div className="flex items-center gap-2">
                  <FileText className="h-4 w-4 text-cyan-400" />
                  <h3 className="text-sm font-semibold">{previewCit.title}</h3>
                </div>
                <p className="mt-1 text-xs text-[var(--muted)]">
                  [{previewCit.citation_id}] · v{previewCit.version_number} · {previewCit.department} · Score {previewCit.score}
                </p>
              </div>
              <Button variant="ghost" size="sm" onClick={() => setPreviewCit(null)}>Close</Button>
            </div>
            <div className="p-4 text-xs leading-relaxed whitespace-pre-wrap text-[var(--fg)]">
              {previewCit.excerpt}
            </div>
          </Card>
        </div>
      )}
    </div>
  );
}
