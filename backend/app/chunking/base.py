from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from typing import Any

import tiktoken

try:
    _ENCODER = tiktoken.get_encoding("cl100k_base")
except Exception:
    _ENCODER = None


def count_tokens(text: str) -> int:
    if not text:
        return 0
    if _ENCODER is not None:
        return len(_ENCODER.encode(text, disallowed_special=()))
    return max(1, len(text.split()))


@dataclass
class ChunkRecord:
    chunk_key: str
    chunk_index: int
    content: str
    token_count: int
    chunk_type: str = "text"  # text | table | code | list | parent
    page_number: int = 1
    section_title: str = ""
    heading_hierarchy: list[str] = field(default_factory=list)
    char_start: int = 0
    char_end: int = 0
    is_parent: bool = False
    parent_chunk_key: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


def new_chunk_key() -> str:
    return uuid.uuid4().hex[:16]
