"""Generates VaultRAG branding visuals (LinkedIn 1200x627, GitHub 1280x640, README banner) using real benchmark metrics."""
from __future__ import annotations

import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

REPO_ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = REPO_ROOT / "assets" / "branding"
REPORT_PATH = REPO_ROOT / "datasets" / "evaluation" / "latest_report.json"


def _font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = [
        "C:/Windows/Fonts/segoeuib.ttf" if bold else "C:/Windows/Fonts/segoeui.ttf",
        "C:/Windows/Fonts/arialbd.ttf" if bold else "C:/Windows/Fonts/arial.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ]
    for path in candidates:
        if Path(path).exists():
            return ImageFont.truetype(path, size=size)
    return ImageFont.load_default()


def draw_card(width: int, height: int, out_path: Path, report: dict) -> None:
    img = Image.new("RGB", (width, height), "#070b14")
    d = ImageDraw.Draw(img)

    # Subtle structural grid
    for x in range(0, width, 48):
        d.line([(x, 0), (x, height)], fill="#10182b", width=1)
    for y in range(0, height, 48):
        d.line([(0, y), (width, y)], fill="#10182b", width=1)

    # Accent strips
    d.rectangle([0, 0, width, 6], fill="#6366f1")
    d.rectangle([int(width * 0.55), 0, width, 6], fill="#22d3ee")

    # Left branding block
    pad_x = 64
    d.rounded_rectangle([pad_x, 58, pad_x + 210, 92], radius=16, fill="#111b33", outline="#31416b", width=1)
    d.text((pad_x + 16, 65), "ZERO-LEAKAGE ENTERPRISE RAG", font=_font(12, True), fill="#22d3ee")

    d.text((pad_x, 118), "VaultRAG", font=_font(76, True), fill="#f8fafc")
    d.text((pad_x, 212), "Permission-Aware Enterprise", font=_font(28, True), fill="#cbd5e1")
    d.text((pad_x, 248), "Knowledge Intelligence", font=_font(28, True), fill="#818cf8")

    # Tagline pill row
    tags = ["Secure Retrieval", "Hybrid Search", "RBAC / ABAC", "RAG Evaluation"]
    tx = pad_x
    ty = 320
    for tag in tags:
        tw = max(120, len(tag) * 9 + 28)
        if tx + tw > width - 480:
            tx = pad_x
            ty += 42
        d.rounded_rectangle([tx, ty, tx + tw, ty + 32], radius=8, fill="#0f172a", outline="#334155", width=1)
        d.text((tx + 14, ty + 7), tag, font=_font(14, True), fill="#e2e8f0")
        tx += tw + 12

    # Pipeline visual along bottom
    stages = ["Auth & ACL", "BM25 + LSA", "RRF Fusion", "Rerank", "PII Guard", "Citations"]
    px = pad_x
    py = height - 110
    for i, st in enumerate(stages):
        bw = 112
        d.rounded_rectangle([px, py, px + bw, py + 44], radius=10, fill="#0d1321", outline="#6366f1" if i == 0 else "#22d3ee" if i in (1, 2) else "#10b981", width=2)
        d.text((px + 14, py + 13), st, font=_font(13, True), fill="#f1f5f9")
        if i < len(stages) - 1:
            d.line([(px + bw + 4, py + 22), (px + bw + 20, py + 22)], fill="#475569", width=2)
        px += bw + 24

    # Right metrics panel (real measured data!)
    m = report["metrics"]
    panel_x0 = width - 430
    panel_y0 = 76
    panel_x1 = width - 56
    panel_y1 = height - 150
    d.rounded_rectangle([panel_x0, panel_y0, panel_x1, panel_y1], radius=18, fill="#0d1321", outline="#1e293b", width=2)
    d.text((panel_x0 + 28, panel_y0 + 24), "MEASURED BENCHMARK (105 CASES)", font=_font(13, True), fill="#94a3b8")
    d.line([(panel_x0 + 24, panel_y0 + 50), (panel_x1 - 24, panel_y0 + 50)], fill="#1e293b", width=1)

    rows = [
        ("Recall@5 (Hybrid)", f"{m['recall_5']*100:.1f}%", "#10b981"),
        ("MRR / nDCG@10", f"{m['mrr']:.3f} / {m['ndcg_10']:.3f}", "#22d3ee"),
        ("Unauth Context Exposure", f"{m['unauthorized_context_exposure_rate']*100:.1f}%", "#10b981"),
        ("Cross-Tenant Leakage", f"{m['cross_tenant_leakage_rate']*100:.1f}%", "#10b981"),
        ("Abstention Accuracy", f"{m['abstention_accuracy']*100:.1f}%", "#818cf8"),
        ("PII Redaction Recall", f"{m['pii_redaction_recall']*100:.1f}%", "#f59e0b"),
        ("Retrieval P50 Latency", f"{report['strategy_comparison']['hybrid_rerank']['latency']['p50_ms']:.1f} ms", "#e2e8f0"),
    ]
    ry = panel_y0 + 68
    for label, val, color in rows:
        d.text((panel_x0 + 28, ry), label, font=_font(15, False), fill="#cbd5e1")
        d.text((panel_x1 - 152, ry), val, font=_font(16, True), fill=color)
        ry += 44

    # Footer
    d.text((pad_x, height - 42), "github.com/Codewizard1312/VaultRAG  ·  FastAPI  ·  Next.js 15  ·  SQLite / PostgreSQL+pgvector", font=_font(13, False), fill="#64748b")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_path, format="PNG", optimize=True)
    print(f"Saved {out_path} ({width}x{height})")


def main() -> None:
    report = json.loads(REPORT_PATH.read_text(encoding="utf-8"))
    draw_card(1200, 627, OUT_DIR / "linkedin_thumbnail.png", report)
    draw_card(1280, 640, OUT_DIR / "github_social_preview.png", report)
    draw_card(1200, 420, OUT_DIR / "vaultrag_banner.png", report)


if __name__ == "__main__":
    main()
