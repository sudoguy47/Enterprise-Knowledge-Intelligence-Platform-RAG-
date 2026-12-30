from __future__ import annotations

from typing import Callable

import numpy as np

from app.chunking.base import ChunkRecord, count_tokens, new_chunk_key
from app.chunking.protectors import is_atomic_block, split_sentences
from app.parsers.base import ExtractedBlock, ParsedDocument

SUPPORTED_CHUNKING_STRATEGIES = (
    "fixed_size",
    "recursive_character",
    "sentence",
    "semantic",
    "structure_aware",
    "parent_child",
)


def _locate_offsets(full_text: str, snippet: str, cursor: int) -> tuple[int, int]:
    probe = snippet[: min(64, len(snippet))]
    idx = full_text.find(probe, max(0, cursor - 200))
    if idx == -1:
        idx = full_text.find(probe)
    if idx == -1:
        return cursor, cursor + len(snippet)
    return idx, idx + len(snippet)


def _fixed_size_chunks(
    doc: ParsedDocument,
    chunk_size: int,
    chunk_overlap: int,
    base_meta: dict,
) -> list[ChunkRecord]:
    text = doc.text or ""
    if not text.strip():
        return []
    step = max(chunk_size - chunk_overlap, 50)
    chunks: list[ChunkRecord] = []
    idx = 0
    pos = 0
    while pos < len(text):
        end = min(len(text), pos + chunk_size)
        piece = text[pos:end].strip()
        if piece:
            chunks.append(
                ChunkRecord(
                    chunk_key=new_chunk_key(),
                    chunk_index=idx,
                    content=piece,
                    token_count=count_tokens(piece),
                    chunk_type="text",
                    page_number=1,
                    section_title="",
                    heading_hierarchy=[],
                    char_start=pos,
                    char_end=end,
                    metadata={**base_meta, "strategy": "fixed_size"},
                )
            )
            idx += 1
        if end >= len(text):
            break
        pos += step
    return chunks


def _recursive_split(text: str, chunk_size: int, chunk_overlap: int) -> list[str]:
    separators = ["\n\n", "\n", ". ", "; ", " ", ""]

    def _split(segment: str, sep_idx: int) -> list[str]:
        if len(segment) <= chunk_size or sep_idx >= len(separators):
            return [segment.strip()] if segment.strip() else []
        sep = separators[sep_idx]
        if sep == "":
            return [segment[i : i + chunk_size] for i in range(0, len(segment), max(chunk_size - chunk_overlap, 50))]
        parts = segment.split(sep)
        out: list[str] = []
        current = ""
        for part in parts:
            candidate = (current + sep + part) if current else part
            if len(candidate) <= chunk_size:
                current = candidate
            else:
                if current.strip():
                    out.append(current.strip())
                if len(part) > chunk_size:
                    out.extend(_split(part, sep_idx + 1))
                    current = ""
                else:
                    current = part
        if current.strip():
            out.append(current.strip())
        return out

    raw = _split(text, 0)
    if chunk_overlap <= 0 or len(raw) <= 1:
        return raw
    overlapped = [raw[0]]
    for i in range(1, len(raw)):
        tail = raw[i - 1][-chunk_overlap:].strip()
        combined = f"{tail}\n{raw[i]}" if tail else raw[i]
        overlapped.append(combined.strip())
    return overlapped


def _recursive_chunks(
    doc: ParsedDocument, chunk_size: int, chunk_overlap: int, base_meta: dict
) -> list[ChunkRecord]:
    text = doc.text or ""
    pieces = _recursive_split(text, chunk_size, chunk_overlap)
    chunks: list[ChunkRecord] = []
    cursor = 0
    for idx, piece in enumerate(pieces):
        start, end = _locate_offsets(text, piece, cursor)
        cursor = max(cursor, start)
        chunks.append(
            ChunkRecord(
                chunk_key=new_chunk_key(),
                chunk_index=idx,
                content=piece,
                token_count=count_tokens(piece),
                page_number=1,
                char_start=start,
                char_end=end,
                metadata={**base_meta, "strategy": "recursive_character"},
            )
        )
    return chunks


def _sentence_chunks(
    doc: ParsedDocument, chunk_size: int, chunk_overlap: int, base_meta: dict
) -> list[ChunkRecord]:
    sentences = split_sentences(doc.text or "")
    if not sentences:
        return []
    chunks: list[ChunkRecord] = []
    buf: list[str] = []
    buf_len = 0
    cursor = 0
    idx = 0
    for sent in sentences:
        if buf and buf_len + len(sent) + 1 > chunk_size:
            content = " ".join(buf).strip()
            start, end = _locate_offsets(doc.text, content, cursor)
            cursor = max(cursor, start)
            chunks.append(
                ChunkRecord(
                    chunk_key=new_chunk_key(),
                    chunk_index=idx,
                    content=content,
                    token_count=count_tokens(content),
                    char_start=start,
                    char_end=end,
                    metadata={**base_meta, "strategy": "sentence"},
                )
            )
            idx += 1
            # Keep trailing overlap sentences
            keep: list[str] = []
            keep_len = 0
            for prev in reversed(buf):
                if keep_len + len(prev) > chunk_overlap:
                    break
                keep.insert(0, prev)
                keep_len += len(prev) + 1
            buf = keep
            buf_len = keep_len
        buf.append(sent)
        buf_len += len(sent) + 1
    if buf:
        content = " ".join(buf).strip()
        start, end = _locate_offsets(doc.text, content, cursor)
        chunks.append(
            ChunkRecord(
                chunk_key=new_chunk_key(),
                chunk_index=idx,
                content=content,
                token_count=count_tokens(content),
                char_start=start,
                char_end=end,
                metadata={**base_meta, "strategy": "sentence"},
            )
        )
    return chunks


def _semantic_chunks(
    doc: ParsedDocument,
    chunk_size: int,
    chunk_overlap: int,
    base_meta: dict,
    embed_fn: Callable[[list[str]], list[list[float]]] | None = None,
) -> list[ChunkRecord]:
    sentences = split_sentences(doc.text or "")
    if len(sentences) <= 2 or embed_fn is None:
        return _sentence_chunks(doc, chunk_size, chunk_overlap, {**base_meta, "semantic_fallback": embed_fn is None})

    vectors = np.array(embed_fn(sentences), dtype=np.float32)
    norms = np.linalg.norm(vectors, axis=1, keepdims=True)
    norms[norms == 0] = 1.0
    vectors = vectors / norms
    sims = [float(np.dot(vectors[i], vectors[i + 1])) for i in range(len(vectors) - 1)]
    threshold = float(np.percentile(sims, 25)) if sims else 0.5

    chunks: list[ChunkRecord] = []
    cur = [sentences[0]]
    cur_len = len(sentences[0])
    cursor = 0
    idx = 0
    for i, sim in enumerate(sims):
        next_s = sentences[i + 1]
        should_split = (sim < threshold and cur_len >= chunk_size * 0.35) or (cur_len + len(next_s) > chunk_size * 1.25)
        if should_split:
            content = " ".join(cur).strip()
            start, end = _locate_offsets(doc.text, content, cursor)
            cursor = max(cursor, start)
            chunks.append(
                ChunkRecord(
                    chunk_key=new_chunk_key(),
                    chunk_index=idx,
                    content=content,
                    token_count=count_tokens(content),
                    char_start=start,
                    char_end=end,
                    metadata={**base_meta, "strategy": "semantic", "boundary_similarity": round(sim, 3)},
                )
            )
            idx += 1
            cur = [next_s]
            cur_len = len(next_s)
        else:
            cur.append(next_s)
            cur_len += len(next_s) + 1
    if cur:
        content = " ".join(cur).strip()
        start, end = _locate_offsets(doc.text, content, cursor)
        chunks.append(
            ChunkRecord(
                chunk_key=new_chunk_key(),
                chunk_index=idx,
                content=content,
                token_count=count_tokens(content),
                char_start=start,
                char_end=end,
                metadata={**base_meta, "strategy": "semantic"},
            )
        )
    return chunks


def _structure_aware_chunks(
    doc: ParsedDocument,
    chunk_size: int,
    chunk_overlap: int,
    base_meta: dict,
    strategy_label: str = "structure_aware",
) -> list[ChunkRecord]:
    blocks: list[ExtractedBlock] = doc.blocks or [
        ExtractedBlock(text=doc.text, block_type="paragraph", page_number=1)
    ]
    chunks: list[ChunkRecord] = []
    cur_parts: list[str] = []
    cur_heading_path: list[str] = []
    cur_page = 1
    cur_len = 0
    pending_heading: str | None = None
    cursor = 0
    idx = 0

    def flush(chunk_type: str = "text") -> None:
        nonlocal cur_parts, cur_len, idx, cursor
        if not cur_parts:
            return
        content = "\n\n".join(cur_parts).strip()
        cur_parts = []
        cur_len = 0
        if not content:
            return
        start, end = _locate_offsets(doc.text or content, content, cursor)
        cursor = max(cursor, start)
        chunks.append(
            ChunkRecord(
                chunk_key=new_chunk_key(),
                chunk_index=idx,
                content=content,
                token_count=count_tokens(content),
                chunk_type=chunk_type,
                page_number=cur_page,
                section_title=cur_heading_path[-1] if cur_heading_path else "",
                heading_hierarchy=list(cur_heading_path),
                char_start=start,
                char_end=end,
                metadata={**base_meta, "strategy": strategy_label},
            )
        )
        idx += 1

    for blk in blocks:
        text = blk.text.strip()
        if not text:
            continue
        if blk.block_type == "heading":
            # Flush previous section content; attach heading to its FOLLOWING content!
            if cur_parts and not (len(cur_parts) == 1 and cur_parts[0].startswith("#")):
                flush()
            cur_heading_path = list(blk.heading_path) if blk.heading_path else [text]
            cur_page = blk.page_number
            pending_heading = text
            continue

        if blk.heading_path:
            h_changed = blk.heading_path != cur_heading_path and cur_parts
            if h_changed:
                flush()
            cur_heading_path = list(blk.heading_path)

        prefix = f"{'#' * max(1, len(cur_heading_path))} {pending_heading}\n\n" if pending_heading else ""
        pending_heading = None

        if is_atomic_block(blk.block_type, text):
            flush()
            cur_page = blk.page_number
            atomic_content = (prefix + text).strip()
            start, end = _locate_offsets(doc.text or atomic_content, text, cursor)
            cursor = max(cursor, start)
            chunks.append(
                ChunkRecord(
                    chunk_key=new_chunk_key(),
                    chunk_index=idx,
                    content=atomic_content,
                    token_count=count_tokens(atomic_content),
                    chunk_type=blk.block_type if blk.block_type in {"table", "code", "list"} else "text",
                    page_number=cur_page,
                    section_title=cur_heading_path[-1] if cur_heading_path else "",
                    heading_hierarchy=list(cur_heading_path),
                    char_start=start,
                    char_end=end,
                    metadata={**base_meta, "strategy": strategy_label, "atomic_protected": True, **blk.metadata},
                )
            )
            idx += 1
            continue

        piece = (prefix + text).strip()
        if len(piece) > chunk_size:
            flush()
            cur_page = blk.page_number
            for sub in _recursive_split(piece, chunk_size, chunk_overlap):
                start, end = _locate_offsets(doc.text or sub, sub, cursor)
                cursor = max(cursor, start)
                chunks.append(
                    ChunkRecord(
                        chunk_key=new_chunk_key(),
                        chunk_index=idx,
                        content=sub,
                        token_count=count_tokens(sub),
                        chunk_type="text",
                        page_number=cur_page,
                        section_title=cur_heading_path[-1] if cur_heading_path else "",
                        heading_hierarchy=list(cur_heading_path),
                        char_start=start,
                        char_end=end,
                        metadata={**base_meta, "strategy": strategy_label, **blk.metadata},
                    )
                )
                idx += 1
            continue

        if cur_parts and (cur_len + len(piece) + 2 > chunk_size or blk.page_number != cur_page and cur_len > chunk_size * 0.5):
            flush()
        if not cur_parts:
            cur_page = blk.page_number
        cur_parts.append(piece)
        cur_len += len(piece) + 2

    if pending_heading:
        cur_parts.append(pending_heading)
    flush()
    return chunks


def _parent_child_chunks(
    doc: ParsedDocument,
    chunk_size: int,
    chunk_overlap: int,
    base_meta: dict,
) -> list[ChunkRecord]:
    parent_size = max(chunk_size * 2, 1400)
    child_size = max(min(chunk_size // 2, 450), 220)
    child_overlap = min(chunk_overlap // 2, 80)

    parents = _structure_aware_chunks(doc, parent_size, 120, base_meta, strategy_label="parent_child")
    out: list[ChunkRecord] = []
    idx = 0
    for p in parents:
        p.is_parent = True
        p.chunk_index = idx
        p.chunk_type = "parent"
        p.metadata = {**p.metadata, "role": "parent"}
        out.append(p)
        idx += 1

        if is_atomic_block(p.chunk_type, p.content) or len(p.content) <= child_size:
            child_texts = [p.content]
        else:
            child_texts = _recursive_split(p.content, child_size, child_overlap)
        for c_txt in child_texts:
            c_start = p.char_start + max(0, p.content.find(c_txt[:40]))
            out.append(
                ChunkRecord(
                    chunk_key=new_chunk_key(),
                    chunk_index=idx,
                    content=c_txt,
                    token_count=count_tokens(c_txt),
                    chunk_type="text",
                    page_number=p.page_number,
                    section_title=p.section_title,
                    heading_hierarchy=list(p.heading_hierarchy),
                    char_start=c_start,
                    char_end=c_start + len(c_txt),
                    is_parent=False,
                    parent_chunk_key=p.chunk_key,
                    metadata={**base_meta, "strategy": "parent_child", "role": "child"},
                )
            )
            idx += 1
    return out


def chunk_document(
    doc: ParsedDocument,
    *,
    strategy: str = "structure_aware",
    chunk_size: int = 1000,
    chunk_overlap: int = 160,
    base_metadata: dict | None = None,
    embed_fn: Callable[[list[str]], list[list[float]]] | None = None,
) -> list[ChunkRecord]:
    meta = {"filename": doc.filename, "extension": doc.extension, **(base_metadata or {})}
    if strategy == "fixed_size":
        return _fixed_size_chunks(doc, chunk_size, chunk_overlap, meta)
    if strategy == "recursive_character":
        return _recursive_chunks(doc, chunk_size, chunk_overlap, meta)
    if strategy == "sentence":
        return _sentence_chunks(doc, chunk_size, chunk_overlap, meta)
    if strategy == "semantic":
        return _semantic_chunks(doc, chunk_size, chunk_overlap, meta, embed_fn=embed_fn)
    if strategy == "parent_child":
        return _parent_child_chunks(doc, chunk_size, chunk_overlap, meta)
    return _structure_aware_chunks(doc, chunk_size, chunk_overlap, meta)
