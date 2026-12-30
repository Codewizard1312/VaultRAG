import type { Metadata } from "next";
import "./globals.css";
import { AuthProvider } from "@/lib/auth-context";
import { AppShell } from "@/components/layout/AppShell";

export const metadata: Metadata = {
  title: "VaultRAG — Permission-Aware Enterprise Knowledge Intelligence",
  description:
    "Zero-leakage enterprise RAG platform with pre-retrieval RBAC/ABAC, hybrid BM25 + dense vector search, RRF, PII governance, freshness awareness, and reproducible evaluation.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className="dark" suppressHydrationWarning>
      <body className="font-sans antialiased">
        <AuthProvider>
          <AppShell>{children}</AppShell>
        </AuthProvider>
      </body>
    </html>
  );
}
