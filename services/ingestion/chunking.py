"""Configurable document chunking strategies with parent-child support.

Default target: ~400-600 tokens per chunk with ~60-100 tokens overlap.
Approximation: 1 token ~ 0.75 words (so 480 tokens ~ 360 words, 80 tokens ~ 60 words).
"""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass


@dataclass(frozen=True)
class ChunkRecord:
    chunk_index: int
    content: str
    heading: str | None
    page_number: int
    token_count: int
    content_hash: str
    parent_chunk_index: int | None = None
    strategy: str = "heading_aware"


def estimate_tokens(text: str) -> int:
    words = len(text.split())
    return max(1, int(round(words * 1.33)))


def _hash_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:32]


def _word_window_chunks(
    text: str,
    target_tokens: int,
    overlap_tokens: int,
    heading: str | None,
    page_number: int,
    strategy: str,
    start_idx: int = 0,
    parent_idx: int | None = None,
) -> list[ChunkRecord]:
    words = text.split()
    if not words:
        return []
    win = max(60, int(target_tokens / 1.33))
    ov = max(0, min(win // 3, int(overlap_tokens / 1.33)))
    step = max(1, win - ov)

    chunks: list[ChunkRecord] = []
    pos = 0
    idx = start_idx
    while pos < len(words):
        segment = " ".join(words[pos : pos + win]).strip()
        if segment:
            chunks.append(
                ChunkRecord(
                    chunk_index=idx,
                    content=segment,
                    heading=heading,
                    page_number=page_number,
                    token_count=estimate_tokens(segment),
                    content_hash=_hash_text(segment),
                    parent_chunk_index=parent_idx,
                    strategy=strategy,
                )
            )
            idx += 1
        if pos + win >= len(words):
            break
        pos += step
    return chunks


def _split_sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[.!?])\s+(?=[A-Z0-9\"'(\[])", text.strip())
    return [p.strip() for p in parts if p.strip()]


def chunk_document(
    text: str,
    *,
    strategy: str = "heading_aware",
    chunk_tokens: int = 480,
    overlap_tokens: int = 80,
    page_texts: list[tuple[int, str]] | None = None,
) -> list[ChunkRecord]:
    """Chunk a document using one of 5 strategies:
    fixed | recursive | sentence | heading_aware | parent_child
    """
    cleaned = (text or "").strip()
    if not cleaned:
        return []

    pages = page_texts if page_texts else [(1, cleaned)]
    results: list[ChunkRecord] = []
    next_idx = 0

    if strategy == "fixed":
        for page_num, p_text in pages:
            batch = _word_window_chunks(p_text, chunk_tokens, overlap_tokens, None, page_num, "fixed", next_idx)
            results.extend(batch)
            next_idx += len(batch)
        return results

    if strategy == "sentence":
        for page_num, p_text in pages:
            sents = _split_sentences(p_text)
            buf: list[str] = []
            buf_tok = 0
            for sent in sents:
                s_tok = estimate_tokens(sent)
                if buf and buf_tok + s_tok > chunk_tokens:
                    content = " ".join(buf).strip()
                    results.append(
                        ChunkRecord(next_idx, content, None, page_num, estimate_tokens(content), _hash_text(content), None, "sentence")
                    )
                    next_idx += 1
                    # Keep trailing overlap sentences.
                    ov_buf: list[str] = []
                    ov_tok = 0
                    for prev in reversed(buf):
                        pt = estimate_tokens(prev)
                        if ov_tok + pt > overlap_tokens and ov_buf:
                            break
                        ov_buf.insert(0, prev)
                        ov_tok += pt
                    buf = ov_buf
                    buf_tok = ov_tok
                buf.append(sent)
                buf_tok += s_tok
            if buf:
                content = " ".join(buf).strip()
                results.append(
                    ChunkRecord(next_idx, content, None, page_num, estimate_tokens(content), _hash_text(content), None, "sentence")
                )
                next_idx += 1
        return results

    if strategy == "recursive":
        for page_num, p_text in pages:
            paragraphs = [p.strip() for p in re.split(r"\n{2,}", p_text) if p.strip()]
            buf = ""
            for para in paragraphs:
                candidate = f"{buf}\n\n{para}".strip() if buf else para
                if estimate_tokens(candidate) <= chunk_tokens:
                    buf = candidate
                else:
                    if buf:
                        results.append(
                            ChunkRecord(next_idx, buf, None, page_num, estimate_tokens(buf), _hash_text(buf), None, "recursive")
                        )
                        next_idx += 1
                    if estimate_tokens(para) > chunk_tokens:
                        sub = _word_window_chunks(para, chunk_tokens, overlap_tokens, None, page_num, "recursive", next_idx)
                        results.extend(sub)
                        next_idx += len(sub)
                        buf = ""
                    else:
                        buf = para
            if buf:
                results.append(
                    ChunkRecord(next_idx, buf, None, page_num, estimate_tokens(buf), _hash_text(buf), None, "recursive")
                )
                next_idx += 1
        return results

    # heading_aware or parent_child
    heading_re = re.compile(r"^(#{1,4})\s+(.+)$", flags=re.MULTILINE)
    for page_num, p_text in pages:
        sections: list[tuple[str | None, str]] = []
        matches = list(heading_re.finditer(p_text))
        if not matches:
            sections.append((None, p_text))
        else:
            if matches[0].start() > 0:
                preamble = p_text[: matches[0].start()].strip()
                if preamble:
                    sections.append(("Overview", preamble))
            for i, m in enumerate(matches):
                heading = m.group(2).strip()
                end = matches[i + 1].start() if i + 1 < len(matches) else len(p_text)
                body = p_text[m.start() : end].strip()
                if body:
                    sections.append((heading, body))

        for heading, body in sections:
            if strategy == "parent_child":
                parent_idx = next_idx
                results.append(
                    ChunkRecord(
                        parent_idx,
                        body,
                        heading,
                        page_num,
                        estimate_tokens(body),
                        _hash_text(body),
                        None,
                        "parent_child_parent",
                    )
                )
                next_idx += 1
                if estimate_tokens(body) > max(180, chunk_tokens // 2):
                    children = _word_window_chunks(
                        body,
                        max(160, chunk_tokens // 2),
                        max(30, overlap_tokens // 2),
                        heading,
                        page_num,
                        "parent_child_child",
                        next_idx,
                        parent_idx=parent_idx,
                    )
                    results.extend(children)
                    next_idx += len(children)
            else:
                if estimate_tokens(body) <= chunk_tokens:
                    results.append(
                        ChunkRecord(next_idx, body, heading, page_num, estimate_tokens(body), _hash_text(body), None, "heading_aware")
                    )
                    next_idx += 1
                else:
                    sub = _word_window_chunks(body, chunk_tokens, overlap_tokens, heading, page_num, "heading_aware", next_idx)
                    results.extend(sub)
                    next_idx += len(sub)

    return results
