import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

export function formatPct(val: number | null | undefined, digits = 1): string {
  if (val === null || val === undefined || Number.isNaN(val)) return "—";
  return `${(val * 100).toFixed(digits)}%`;
}

export function formatDate(iso: string | null | undefined): string {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleDateString("en-US", { month: "short", day: "numeric", year: "numeric" });
}

export function classificationLabel(level: number): string {
  return ["Public", "Internal", "Confidential", "Restricted"][level] ?? "Internal";
}

export function classTone(level: string): "emerald" | "cyan" | "amber" | "rose" | "slate" {
  switch (level.toLowerCase()) {
    case "public":
      return "emerald";
    case "internal":
      return "cyan";
    case "confidential":
      return "amber";
    case "restricted":
      return "rose";
    default:
      return "slate";
  }
}
