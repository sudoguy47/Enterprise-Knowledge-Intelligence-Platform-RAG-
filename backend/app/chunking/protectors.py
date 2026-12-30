from __future__ import annotations

import re

_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9\"'(\[])")


def split_sentences(text: str) -> list[str]:
    """Split text into sentences while respecting abbreviations lightly."""
    cleaned = text.strip()
    if not cleaned:
        return []
    parts = _SENTENCE_SPLIT_RE.split(cleaned)
    return [p.strip() for p in parts if p.strip()]


def is_atomic_block(block_type: str, text: str) -> bool:
    """Protect tables, code blocks, structured lists, and definitions from mid-block splitting."""
    if block_type in {"table", "code"}:
        return True
    stripped = text.strip()
    if stripped.startswith("```") and stripped.endswith("```"):
        return True
    lines = [ln for ln in stripped.splitlines() if ln.strip()]
    if len(lines) >= 2 and all(ln.lstrip().startswith("|") for ln in lines):
        return True
    if len(lines) >= 2 and len(stripped) <= 2400 and all(
        re.match(r"^\s*([-*+]|\d+\.)\s+", ln) for ln in lines
    ):
        return True
    if re.match(r"^(Definition|Note|Policy|Rule|SLA|KPI)\s*:", stripped, re.I) and len(stripped) <= 1800:
        return True
    return False
