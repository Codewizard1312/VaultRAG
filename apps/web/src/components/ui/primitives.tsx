import React from "react";
import { cn } from "@/lib/utils";

export function Card({ className, ...props }: React.HTMLAttributes<HTMLDivElement>) {
  return (
    <div
      className={cn(
        "rounded-xl border border-[var(--border)] bg-[var(--surface)] shadow-sm transition-colors",
        className
      )}
      {...props}
    />
  );
}

export function CardHeader({ className, ...props }: React.HTMLAttributes<HTMLDivElement>) {
  return <div className={cn("flex items-center justify-between gap-3 border-b border-[var(--border)] px-5 py-3.5", className)} {...props} />;
}

export function CardTitle({ className, ...props }: React.HTMLAttributes<HTMLHeadingElement>) {
  return <h3 className={cn("text-sm font-semibold tracking-tight text-[var(--fg)]", className)} {...props} />;
}

export function CardContent({ className, ...props }: React.HTMLAttributes<HTMLDivElement>) {
  return <div className={cn("p-5", className)} {...props} />;
}

const badgeTones: Record<string, string> = {
  indigo: "bg-indigo-500/15 text-indigo-400 border-indigo-500/25",
  cyan: "bg-cyan-500/15 text-cyan-400 border-cyan-500/25",
  emerald: "bg-emerald-500/15 text-emerald-400 border-emerald-500/25",
  amber: "bg-amber-500/15 text-amber-400 border-amber-500/25",
  rose: "bg-rose-500/15 text-rose-400 border-rose-500/25",
  slate: "bg-slate-500/15 text-slate-400 border-slate-500/25",
};

export function Badge({
  tone = "slate",
  className,
  children,
}: {
  tone?: "indigo" | "cyan" | "emerald" | "amber" | "rose" | "slate";
  className?: string;
  children: React.ReactNode;
}) {
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[11px] font-medium whitespace-nowrap",
        badgeTones[tone] || badgeTones.slate,
        className
      )}
    >
      {children}
    </span>
  );
}

export function Button({
  variant = "primary",
  size = "md",
  className,
  ...props
}: React.ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: "primary" | "secondary" | "ghost" | "danger";
  size?: "sm" | "md";
}) {
  const variants = {
    primary: "bg-indigo-600 text-white hover:bg-indigo-500 border border-indigo-500/40 shadow-sm shadow-indigo-950/30",
    secondary: "bg-[var(--surface-2)] text-[var(--fg)] hover:opacity-90 border border-[var(--border)]",
    ghost: "text-[var(--muted)] hover:text-[var(--fg)] hover:bg-[var(--surface-2)] border border-transparent",
    danger: "bg-rose-600/15 text-rose-400 hover:bg-rose-600/25 border border-rose-500/30",
  };
  const sizes = {
    sm: "px-2.5 py-1.5 text-xs rounded-lg",
    md: "px-3.5 py-2 text-sm rounded-lg",
  };
  return (
    <button
      className={cn(
        "inline-flex items-center justify-center gap-1.5 font-medium transition-all disabled:opacity-50 disabled:cursor-not-allowed",
        variants[variant],
        sizes[size],
        className
      )}
      {...props}
    />
  );
}

export function StatCard({
  label,
  value,
  sub,
  icon: Icon,
  tone = "indigo",
}: {
  label: string;
  value: string | number;
  sub?: string;
  icon: React.ComponentType<{ className?: string }>;
  tone?: "indigo" | "cyan" | "emerald" | "amber" | "rose";
}) {
  const ring = {
    indigo: "text-indigo-400 bg-indigo-500/10 border-indigo-500/20",
    cyan: "text-cyan-400 bg-cyan-500/10 border-cyan-500/20",
    emerald: "text-emerald-400 bg-emerald-500/10 border-emerald-500/20",
    amber: "text-amber-400 bg-amber-500/10 border-amber-500/20",
    rose: "text-rose-400 bg-rose-500/10 border-rose-500/20",
  }[tone];
  return (
    <Card className="p-4">
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0">
          <p className="text-xs font-medium text-[var(--muted)]">{label}</p>
          <p className="mt-1.5 text-2xl font-semibold tracking-tight tabular-nums text-[var(--fg)]">
            {value}
          </p>
          {sub && <p className="mt-1 text-[11px] text-[var(--muted)] truncate">{sub}</p>}
        </div>
        <div className={cn("rounded-lg border p-2 shrink-0", ring)}>
          <Icon className="h-4 w-4" />
        </div>
      </div>
    </Card>
  );
}

export function Skeleton({ className }: { className?: string }) {
  return <div className={cn("animate-pulse rounded-lg bg-[var(--surface-2)]", className)} />;
}

export function EmptyState({
  title,
  description,
  icon: Icon,
}: {
  title: string;
  description: string;
  icon: React.ComponentType<{ className?: string }>;
}) {
  return (
    <div className="flex flex-col items-center justify-center rounded-xl border border-dashed border-[var(--border)] py-12 px-6 text-center">
      <div className="mb-3 rounded-xl bg-[var(--surface-2)] p-3 text-[var(--muted)]">
        <Icon className="h-6 w-6" />
      </div>
      <p className="text-sm font-medium text-[var(--fg)]">{title}</p>
      <p className="mt-1 max-w-sm text-xs text-[var(--muted)]">{description}</p>
    </div>
  );
}

export function PageHeader({
  title,
  subtitle,
  actions,
  badge,
}: {
  title: string;
  subtitle: string;
  actions?: React.ReactNode;
  badge?: React.ReactNode;
}) {
  return (
    <div className="mb-6 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
      <div>
        <div className="flex flex-wrap items-center gap-2.5">
          <h1 className="text-xl font-semibold tracking-tight text-[var(--fg)] sm:text-2xl">
            {title}
          </h1>
          {badge}
        </div>
        <p className="mt-1 text-sm text-[var(--muted)]">{subtitle}</p>
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </div>
  );
}
