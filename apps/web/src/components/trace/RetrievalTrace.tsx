"use client";

import React from "react";
import { AlertTriangle, CheckCircle2, ChevronRight, ShieldCheck } from "lucide-react";
import { cn } from "@/lib/utils";

export interface TraceStage {
  stage: string;
  status: string;
  duration_ms: number;
  detail: string;
}

export function RetrievalTrace({ stages, traceId }: { stages: TraceStage[]; traceId?: string }) {
  if (!stages?.length) return null;
  const totalMs = stages.reduce((acc, s) => acc + (s.duration_ms || 0), 0);

  return (
    <div className="rounded-xl border border-[var(--border)] bg-[var(--surface-2)]/60 p-3.5">
      <div className="mb-2.5 flex items-center justify-between gap-2">
        <div className="flex items-center gap-1.5 text-xs font-semibold text-[var(--fg)]">
          <ShieldCheck className="h-3.5 w-3.5 text-cyan-400" />
          Execution Trace
          {traceId && (
            <span className="font-mono text-[10px] font-normal text-[var(--muted)]">
              ({traceId})
            </span>
          )}
        </div>
        <span className="font-mono text-[11px] text-cyan-400">{totalMs.toFixed(1)} ms</span>
      </div>
      <div className="flex flex-wrap items-center gap-1.5">
        {stages.map((st, idx) => {
          const isWarn = st.status === "warning" || st.status === "abstained";
          return (
            <React.Fragment key={`${st.stage}-${idx}`}>
              <div
                title={st.detail}
                className={cn(
                  "group relative flex items-center gap-1.5 rounded-lg border px-2 py-1 text-[11px]",
                  isWarn
                    ? "border-amber-500/30 bg-amber-500/10 text-amber-300"
                    : "border-[var(--border)] bg-[var(--surface)] text-[var(--fg)]"
                )}
              >
                {isWarn ? (
                  <AlertTriangle className="h-3 w-3 text-amber-400 shrink-0" />
                ) : (
                  <CheckCircle2 className="h-3 w-3 text-emerald-400 shrink-0" />
                )}
                <span className="font-medium whitespace-nowrap">{st.stage}</span>
                <span className="font-mono text-[10px] text-[var(--muted)]">
                  {st.duration_ms.toFixed(1)}ms
                </span>
              </div>
              {idx < stages.length - 1 && (
                <ChevronRight className="h-3 w-3 text-[var(--muted)] shrink-0" />
              )}
            </React.Fragment>
          );
        })}
      </div>
      <div className="mt-2.5 grid gap-1 text-[11px] text-[var(--muted)] sm:grid-cols-2">
        {stages.map((st, idx) => (
          <div key={`d-${idx}`} className="truncate">
            <span className="font-medium text-[var(--fg)]/80">{st.stage}:</span> {st.detail}
          </div>
        ))}
      </div>
    </div>
  );
}
