"use client";

import React, { useState } from "react";
import { FlaskConical, Play } from "lucide-react";
import { apiFetch } from "@/lib/api";
import { useAuth } from "@/lib/auth-context";
import { classTone } from "@/lib/utils";
import { Badge, Button, Card, CardContent, CardHeader, CardTitle, PageHeader } from "@/components/ui/primitives";
import { RetrievalTrace } from "@/components/trace/RetrievalTrace";

export default function PlaygroundPage() {
  const { user } = useAuth();
  const [query, setQuery] = useState("What is the current remote work policy?");
  const [topK, setTopK] = useState(5);
  const [useExp, setUseExp] = useState(true);
  const [data, setData] = useState<any>(null);
  const [busy, setBusy] = useState(false);

  const runCompare = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!user) return;
    setBusy(true);
    try {
      const res = await apiFetch("/api/v1/search/compare", {
        method: "POST",
        body: JSON.stringify({ query, top_k: topK, use_query_expansion: useExp }),
      });
      setData(res);
    } finally {
      setBusy(false);
    }
  };

  const strategies = [
    { key: "bm25", label: "BM25 Lexical Only", tone: "amber" as const },
    { key: "vector", label: "Dense Vector Only (LSA)", tone: "cyan" as const },
    { key: "hybrid_rerank", label: "Hybrid RRF + Rerank", tone: "emerald" as const },
  ];

  return (
    <div className="space-y-6">
      <PageHeader
        title="Retrieval Playground"
        subtitle="Compare BM25, dense vector cosine similarity, and RRF + reranking strictly inside your authorized chunk scope."
      />

      <Card className="p-4">
        <form onSubmit={runCompare} className="flex flex-wrap items-center gap-3">
          <input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            className="flex-1 min-w-[260px] rounded-lg border border-[var(--border)] bg-[var(--surface-2)] px-3.5 py-2 text-sm"
            placeholder="Enter a test query..."
          />
          <select value={topK} onChange={(e) => setTopK(Number(e.target.value))} className="rounded-lg border border-[var(--border)] bg-[var(--surface-2)] px-3 py-2 text-xs">
            {[3, 5, 8, 10].map((k) => <option key={k} value={k}>Top-{k}</option>)}
          </select>
          <label className="flex items-center gap-1.5 text-xs text-[var(--muted)]">
            <input type="checkbox" checked={useExp} onChange={(e) => setUseExp(e.target.checked)} />
            Query expansion
          </label>
          <Button type="submit" disabled={busy}>
            <Play className="h-3.5 w-3.5" />
            {busy ? "Running..." : "Compare Strategies"}
          </Button>
        </form>
      </Card>

      {data && (
        <>
          <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
            {strategies.map(({ key, label, tone }) => {
              const s = data.strategies[key];
              return (
                <Card key={key} className="flex flex-col">
                  <CardHeader>
                    <CardTitle className="flex items-center gap-2">
                      <FlaskConical className="h-4 w-4 text-indigo-400" />
                      {label}
                    </CardTitle>
                    <Badge tone={tone}>{s.latency_ms.toFixed(1)} ms</Badge>
                  </CardHeader>
                  <CardContent className="space-y-2.5 flex-1">
                    {s.results.length === 0 ? (
                      <p className="text-xs text-[var(--muted)]">No authorized matches.</p>
                    ) : (
                      s.results.map((r: any, idx: number) => (
                        <div key={r.chunk_id} className="rounded-lg border border-[var(--border)] bg-[var(--surface-2)]/50 p-2.5 text-xs">
                          <div className="flex items-center justify-between gap-2">
                            <span className="font-mono text-[10px] text-cyan-400">#{idx + 1} · {r.document_id}</span>
                            <Badge tone={classTone(r.classification_level)}>{r.classification_level}</Badge>
                          </div>
                          <p className="mt-1 font-semibold leading-snug">{r.title}</p>
                          <div className="mt-1 flex flex-wrap gap-2 font-mono text-[10px] text-[var(--muted)]">
                            {key === "bm25" && <span>BM25: {r.bm25_score.toFixed(2)}</span>}
                            {key === "vector" && <span>Cos: {r.vector_score.toFixed(3)}</span>}
                            {key === "hybrid_rerank" && (
                              <>
                                <span>Rerank: {r.rerank_score.toFixed(3)}</span>
                                <span>Fresh: {r.freshness_score.toFixed(2)}</span>
                              </>
                            )}
                          </div>
                        </div>
                      ))
                    )}
                  </CardContent>
                </Card>
              );
            })}
          </div>
          <RetrievalTrace stages={data.strategies.hybrid_rerank.trace} traceId={data.strategies.hybrid_rerank.trace_id} />
        </>
      )}
    </div>
  );
}
