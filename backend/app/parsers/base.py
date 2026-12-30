from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any


@dataclass
class ExtractedBlock:
    text: str
    block_type: str = "paragraph"  # heading | paragraph | table | code | list | figure | slide_note
    page_number: int = 1
    heading_level: int = 0
    heading_path: list[str] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class ParsedDocument:
    filename: str
    extension: str
    mime_type: str
    text: str
    page_count: int
    blocks: list[ExtractedBlock] = field(default_factory=list)
    tables: list[dict[str, Any]] = field(default_factory=list)
    figures: list[dict[str, Any]] = field(default_factory=list)
    ocr_pages: list[int] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)
    parser_name: str = "base"


class BaseParser(ABC):
    name: str = "base"
    supported_extensions: tuple[str, ...] = ()

    @abstractmethod
    def parse(self, data: bytes, filename: str, *, enable_ocr: bool = True) -> ParsedDocument:
        raise NotImplementedError
