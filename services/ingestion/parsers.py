"""Multi-source file & export parsers with strict input validation."""
from __future__ import annotations

import csv
import hashlib
import io
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from bs4 import BeautifulSoup
from docx import Document as DocxDocument
from pypdf import PdfReader

ALLOWED_EXTENSIONS: set[str] = {
    ".pdf",
    ".docx",
    ".txt",
    ".md",
    ".markdown",
    ".csv",
    ".json",
    ".html",
    ".htm",
}

BLOCKED_SIGNATURES: list[bytes] = [
    b"MZ",            # Windows PE executable
    b"\x7fELF",       # Linux ELF binary
    b"\xca\xfe\xba\xbe",  # Mach-O
    b"<?php",
]


@dataclass
class ParsedDocument:
    text: str
    title: str
    source_type: str
    page_texts: list[tuple[int, str]] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)


def compute_content_hash(content: bytes | str) -> str:
    raw = content.encode("utf-8") if isinstance(content, str) else content
    return hashlib.sha256(raw).hexdigest()


def validate_upload(filename: str, content: bytes, max_mb: int = 10) -> tuple[bool, str]:
    """Validate uploaded filename, extension, size, and binary signatures."""
    if not filename or ".." in filename or "/" in filename or "\\" in filename:
        # Strip path attempts safely; reject traversal names.
        if ".." in filename:
            return False, "Invalid filename containing path traversal sequence."
    safe_name = Path(filename).name
    ext = Path(safe_name).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        return False, f"Unsupported file type '{ext}'. Allowed: {sorted(ALLOWED_EXTENSIONS)}"
    if len(content) == 0:
        return False, "Uploaded file is empty."
    if len(content) > max_mb * 1024 * 1024:
        return False, f"File exceeds maximum allowed size of {max_mb} MB."
    head = content[:16]
    for sig in BLOCKED_SIGNATURES:
        if head.startswith(sig):
            return False, "Uploaded file matches a blocked executable or script signature."
    return True, "ok"


def _strip_dangerous_html(html: str) -> str:
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style", "noscript", "iframe", "object", "embed"]):
        tag.decompose()
    lines = [line.strip() for line in soup.get_text("\n").splitlines() if line.strip()]
    return "\n".join(lines)


def _parse_json_export(raw_text: str, filename: str) -> tuple[str, str, dict[str, Any]]:
    data = json.loads(raw_text)
    meta: dict[str, Any] = {}
    if isinstance(data, list) and data and isinstance(data[0], dict):
        # Slack-style export array
        if "user" in data[0] and "text" in data[0]:
            lines = [
                f"[{m.get('ts', 'unknown')}] {m.get('user', 'unknown')}: {m.get('text', '')}"
                for m in data
                if isinstance(m, dict)
            ]
            meta["message_count"] = len(lines)
            return "\n".join(lines), "slack_chat", meta
        # Teams-style messages
        if "body" in data[0] or "from" in data[0]:
            lines = []
            for m in data:
                if not isinstance(m, dict):
                    continue
                sender = (m.get("from") or {}).get("user", {}).get("displayName", "Member") if isinstance(m.get("from"), dict) else str(m.get("from", "Member"))
                body = m.get("body", {}).get("content", "") if isinstance(m.get("body"), dict) else str(m.get("body", ""))
                lines.append(f"[{m.get('createdDateTime', '')}] {sender}: {_strip_dangerous_html(body)}")
            meta["message_count"] = len(lines)
            return "\n".join(lines), "teams_chat", meta

    if isinstance(data, dict):
        # Jira-style ticket export
        if "issues" in data and isinstance(data["issues"], list):
            parts = []
            for issue in data["issues"]:
                fields = issue.get("fields", issue)
                parts.append(
                    f"## {issue.get('key', 'TICKET')}: {fields.get('summary', '')}\n"
                    f"Status: {fields.get('status', '')} | Priority: {fields.get('priority', '')}\n"
                    f"{fields.get('description', '')}"
                )
            meta["issue_count"] = len(parts)
            return "\n\n".join(parts), "jira_ticket", meta
        # Zendesk-style ticket export
        if "tickets" in data and isinstance(data["tickets"], list):
            parts = []
            for t in data["tickets"]:
                parts.append(
                    f"## Ticket #{t.get('id', '')}: {t.get('subject', '')}\n"
                    f"Status: {t.get('status', '')} | Priority: {t.get('priority', '')}\n"
                    f"{t.get('description', '')}"
                )
            meta["ticket_count"] = len(parts)
            return "\n\n".join(parts), "zendesk_ticket", meta
        if "content" in data or "text" in data or "body" in data:
            txt = str(data.get("content") or data.get("text") or data.get("body") or "")
            stype = str(data.get("source_type") or "json_document")
            meta.update({k: v for k, v in data.items() if k not in {"content", "text", "body"}})
            return txt, stype, meta

    return json.dumps(data, indent=2), "json_document", meta


def parse_bytes(filename: str, content: bytes, explicit_source_type: str | None = None) -> ParsedDocument:
    """Parse supported document bytes into normalized text + page/metadata structure."""
    safe_name = Path(filename).name
    ext = Path(safe_name).suffix.lower()
    stem_title = Path(safe_name).stem.replace("_", " ").replace("-", " ").strip().title()

    if ext == ".pdf":
        reader = PdfReader(io.BytesIO(content))
        pages: list[tuple[int, str]] = []
        for idx, page in enumerate(reader.pages, start=1):
            p_text = (page.extract_text() or "").strip()
            if p_text:
                pages.append((idx, p_text))
        full = "\n\n".join(p for _, p in pages)
        return ParsedDocument(
            text=full,
            title=stem_title,
            source_type=explicit_source_type or "pdf_document",
            page_texts=pages,
            metadata={"page_count": len(reader.pages)},
        )

    if ext == ".docx":
        doc = DocxDocument(io.BytesIO(content))
        paras = [p.text.strip() for p in doc.paragraphs if p.text.strip()]
        full = "\n\n".join(paras)
        return ParsedDocument(
            text=full,
            title=stem_title,
            source_type=explicit_source_type or "docx_document",
            page_texts=[(1, full)],
            metadata={"paragraph_count": len(paras)},
        )

    text_raw = content.decode("utf-8", errors="replace")

    if ext in {".html", ".htm"}:
        cleaned = _strip_dangerous_html(text_raw)
        soup = BeautifulSoup(text_raw, "html.parser")
        title = soup.title.string.strip() if soup.title and soup.title.string else stem_title
        return ParsedDocument(
            text=cleaned,
            title=title,
            source_type=explicit_source_type or "html_document",
            page_texts=[(1, cleaned)],
        )

    if ext == ".json":
        parsed_text, inferred_type, meta = _parse_json_export(text_raw, safe_name)
        return ParsedDocument(
            text=parsed_text,
            title=str(meta.get("title") or stem_title),
            source_type=explicit_source_type or inferred_type,
            page_texts=[(1, parsed_text)],
            metadata=meta,
        )

    if ext == ".csv":
        reader = csv.DictReader(io.StringIO(text_raw))
        rows = []
        for idx, row in enumerate(reader, start=1):
            row_str = " | ".join(f"{k}: {v}" for k, v in row.items() if v)
            if row_str:
                rows.append(f"Row {idx}: {row_str}")
        full = "\n".join(rows)
        return ParsedDocument(
            text=full,
            title=stem_title,
            source_type=explicit_source_type or "csv_dataset",
            page_texts=[(1, full)],
            metadata={"row_count": len(rows)},
        )

    # Markdown or plain text (also infer transcript/policy title from first heading).
    title = stem_title
    m = re.match(r"^\s*#\s+(.+)$", text_raw, flags=re.MULTILINE)
    if m:
        title = m.group(1).strip()
    inferred = explicit_source_type or ("markdown_doc" if ext in {".md", ".markdown"} else "text_document")
    if "transcript" in safe_name.lower():
        inferred = explicit_source_type or "meeting_transcript"
    elif "slack" in safe_name.lower():
        inferred = explicit_source_type or "slack_chat"
    elif "teams" in safe_name.lower():
        inferred = explicit_source_type or "teams_chat"

    return ParsedDocument(
        text=text_raw.strip(),
        title=title,
        source_type=inferred,
        page_texts=[(1, text_raw.strip())],
    )
