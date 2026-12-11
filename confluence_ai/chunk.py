"""Chunking for retrieval. Stdlib only.

markdown_chunks: split at headings; a chunk carries "<page title> > <heading path>" as its first line; code blocks are
never cut; a table longer than the limit is split by rows, each part repeating the header row.
text_chunks: the baseline: fixed windows of characters with overlap, prefixed with the page title.
"""

from __future__ import annotations

import re


def _blocks(md: str) -> list[str]:
    """Paragraph-level blocks; a fenced code block is one block."""
    out, cur, fence = [], [], None
    for line in md.split("\n"):
        m = re.match(r"^(```|~~~~)", line)
        if fence:
            cur.append(line)
            if line.startswith(fence):
                out.append("\n".join(cur))
                cur, fence = [], None
            continue
        if m:
            if cur:
                out.append("\n".join(cur))
            cur, fence = [line], m.group(1)
            continue
        if not line.strip():
            if cur:
                out.append("\n".join(cur))
                cur = []
            continue
        cur.append(line)
    if cur:
        out.append("\n".join(cur))
    return out


def _split_table(block: str, limit: int) -> list[str]:
    lines = block.split("\n")
    head, rows = lines[:2], lines[2:]
    parts, cur = [], []
    for r in rows:
        if cur and len("\n".join(head + cur + [r])) > limit:
            parts.append("\n".join(head + cur))
            cur = []
        cur.append(r)
    if cur:
        parts.append("\n".join(head + cur))
    return parts


def markdown_chunks(md: str, title: str, limit: int = 1500) -> list[str]:
    path: list[tuple[int, str]] = []
    chunks, cur = [], []

    def flush():
        if cur:
            crumbs = " > ".join([title] + [h for _, h in path])
            chunks.append(crumbs + "\n\n" + "\n\n".join(cur))
            cur.clear()

    for b in _blocks(md):
        h = re.match(r"^(#{1,6}) (.*)$", b)
        if h and "\n" not in b:
            flush()
            level = len(h.group(1))
            if level == 1 and h.group(2).strip() == title.strip():
                continue
            path[:] = [(l, t) for l, t in path if l < level] + [(level, h.group(2).strip())]
            continue
        is_table = b.startswith("| ") and "\n|---" in b
        pieces = _split_table(b, limit) if is_table and len(b) > limit else [b]
        for p in pieces:
            if cur and len("\n\n".join(cur + [p])) > limit:
                flush()
            cur.append(p)
    flush()
    return chunks


def text_chunks(text: str, title: str, size: int = 1500, overlap: int = 200) -> list[str]:
    text = re.sub(r"\s+\n", "\n", text)
    out, i = [], 0
    while i < len(text):
        out.append(title + "\n\n" + text[i:i + size])
        if i + size >= len(text):
            break
        i += size - overlap
    return out
