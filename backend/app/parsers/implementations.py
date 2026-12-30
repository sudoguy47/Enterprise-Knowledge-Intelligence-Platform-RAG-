from __future__ import annotations

import csv
import io
import json
import re
from typing import Any

from bs4 import BeautifulSoup
from charset_normalizer import from_bytes
import defusedxml.ElementTree as DefusedET
import fitz  # PyMuPDF
import olefile
import openpyxl
from docx import Document as DocxDocument
from pptx import Presentation

from app.core.exceptions import ValidationAppError
from app.parsers.base import BaseParser, ExtractedBlock, ParsedDocument
from app.parsers.ocr import ocr_engine


def _decode_bytes(data: bytes) -> str:
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        match = from_bytes(data).best()
        if match is not None:
            return str(match)
        return data.decode("latin-1", errors="replace")


def _rows_to_markdown_table(rows: list[list[Any]]) -> str:
    cleaned = [[str(c).replace("\n", " ").replace("|", "\\|").strip() if c is not None else "" for c in row] for row in rows if any(c is not None and str(c).strip() for c in row)]
    if not cleaned:
        return ""
    col_count = max(len(r) for r in cleaned)
    normalized = [r + [""] * (col_count - len(r)) for r in cleaned]
    header = "| " + " | ".join(normalized[0]) + " |"
    sep = "| " + " | ".join(["---"] * col_count) + " |"
    body = ["| " + " | ".join(r) + " |" for r in normalized[1:]]
    return "\n".join([header, sep, *body])


class PDFParser(BaseParser):
    name = "pymupdf_pdf"
    supported_extensions = ("pdf",)

    def parse(self, data: bytes, filename: str, *, enable_ocr: bool = True) -> ParsedDocument:
        doc = fitz.open(stream=data, filetype="pdf")
        blocks: list[ExtractedBlock] = []
        tables: list[dict[str, Any]] = []
        figures: list[dict[str, Any]] = []
        ocr_pages: list[int] = []
        heading_stack: list[str] = []

        try:
            meta = {k: str(v) for k, v in (doc.metadata or {}).items() if v}
            page_count = len(doc)

            # Estimate body font size across document for heading detection
            font_sizes: list[float] = []
            for pno in range(min(page_count, 10)):
                pdict = doc[pno].get_text("dict")
                for b in pdict.get("blocks", []):
                    for line in b.get("lines", []):
                        for span in line.get("spans", []):
                            if span.get("text", "").strip():
                                font_sizes.append(float(span.get("size", 11.0)))
            body_size = sorted(font_sizes)[len(font_sizes) // 2] if font_sizes else 11.0

            for page_idx in range(page_count):
                page = doc[page_idx]
                page_num = page_idx + 1
                page_text_chars = 0

                # Extract tables first so we preserve table Markdown intact
                try:
                    found_tables = page.find_tables()
                    for t_idx, tbl in enumerate(found_tables.tables if found_tables else []):
                        raw_rows = tbl.extract()
                        md_tbl = _rows_to_markdown_table(raw_rows)
                        if md_tbl:
                            tables.append(
                                {
                                    "page": page_num,
                                    "table_index": t_idx,
                                    "rows": len(raw_rows),
                                    "markdown": md_tbl,
                                }
                            )
                            blocks.append(
                                ExtractedBlock(
                                    text=md_tbl,
                                    block_type="table",
                                    page_number=page_num,
                                    heading_path=list(heading_stack),
                                    metadata={"table_index": t_idx},
                                )
                            )
                except Exception:
                    pass

                # Extract figures/images metadata
                images = page.get_images(full=True)
                for img_idx, img_info in enumerate(images):
                    figures.append(
                        {
                            "page": page_num,
                            "figure_index": img_idx,
                            "xref": img_info[0],
                            "width": img_info[2],
                            "height": img_info[3],
                        }
                    )

                # Extract layout-aware text blocks with heading hierarchy
                pdict = page.get_text("dict")
                for b in pdict.get("blocks", []):
                    if b.get("type") != 0:
                        continue
                    lines_text: list[str] = []
                    max_span_size = 0.0
                    is_bold = False
                    for line in b.get("lines", []):
                        line_str = "".join(s.get("text", "") for s in line.get("spans", [])).strip()
                        if line_str:
                            lines_text.append(line_str)
                        for s in line.get("spans", []):
                            if s.get("text", "").strip():
                                max_span_size = max(max_span_size, float(s.get("size", 11.0)))
                                if s.get("flags", 0) & 16:
                                    is_bold = True
                    content = "\n".join(lines_text).strip()
                    if not content:
                        continue
                    page_text_chars += len(content)
                    is_heading = (
                        len(content) <= 160
                        and (max_span_size >= body_size * 1.18 or (is_bold and max_span_size >= body_size * 1.05))
                    )
                    if is_heading:
                        level = 1 if max_span_size >= body_size * 1.45 else 2
                        heading_stack = heading_stack[: level - 1] + [content.replace("\n", " ")]
                        blocks.append(
                            ExtractedBlock(
                                text=content.replace("\n", " "),
                                block_type="heading",
                                page_number=page_num,
                                heading_level=level,
                                heading_path=list(heading_stack),
                            )
                        )
                    else:
                        blocks.append(
                            ExtractedBlock(
                                text=content,
                                block_type="paragraph",
                                page_number=page_num,
                                heading_path=list(heading_stack),
                            )
                        )

                # Trigger OCR automatically for scanned / image-only pages
                if enable_ocr and page_text_chars < 40 and (images or page_text_chars == 0):
                    pix = page.get_pixmap(dpi=200)
                    ocr_text, ocr_backend = ocr_engine.extract_text_from_image_bytes(pix.tobytes("png"))
                    if ocr_text.strip():
                        ocr_pages.append(page_num)
                        blocks.append(
                            ExtractedBlock(
                                text=ocr_text.strip(),
                                block_type="paragraph",
                                page_number=page_num,
                                heading_path=list(heading_stack),
                                metadata={"ocr": True, "ocr_backend": ocr_backend},
                            )
                        )

            full_text = "\n\n".join(b.text for b in blocks if b.text.strip())
            meta["ocr_pages"] = ocr_pages
            meta["table_count"] = len(tables)
            meta["figure_count"] = len(figures)
            return ParsedDocument(
                filename=filename,
                extension="pdf",
                mime_type="application/pdf",
                text=full_text,
                page_count=max(page_count, 1),
                blocks=blocks,
                tables=tables,
                figures=figures,
                ocr_pages=ocr_pages,
                metadata=meta,
                parser_name=self.name,
            )
        finally:
            doc.close()


class DocxParser(BaseParser):
    name = "python_docx"
    supported_extensions = ("docx",)

    def parse(self, data: bytes, filename: str, *, enable_ocr: bool = True) -> ParsedDocument:
        doc = DocxDocument(io.BytesIO(data))
        blocks: list[ExtractedBlock] = []
        tables: list[dict[str, Any]] = []
        heading_stack: list[str] = []

        # Iterate document XML children in true reading order (paragraphs + tables)
        from docx.oxml.table import CT_Tbl
        from docx.oxml.text.paragraph import CT_P
        from docx.table import Table
        from docx.text.paragraph import Paragraph

        table_idx = 0
        for child in doc.element.body.iterchildren():
            if isinstance(child, CT_P):
                para = Paragraph(child, doc)
                txt = para.text.strip()
                if not txt:
                    continue
                style_name = (para.style.name if para.style else "").lower()
                if "heading" in style_name or style_name == "title":
                    lvl_match = re.search(r"(\d+)", style_name)
                    level = int(lvl_match.group(1)) if lvl_match else 1
                    heading_stack = heading_stack[: max(level - 1, 0)] + [txt]
                    blocks.append(
                        ExtractedBlock(
                            text=txt,
                            block_type="heading",
                            page_number=1,
                            heading_level=level,
                            heading_path=list(heading_stack),
                        )
                    )
                else:
                    blocks.append(
                        ExtractedBlock(
                            text=txt,
                            block_type="paragraph",
                            page_number=1,
                            heading_path=list(heading_stack),
                        )
                    )
            elif isinstance(child, CT_Tbl):
                tbl = Table(child, doc)
                rows = [[cell.text.strip() for cell in row.cells] for row in tbl.rows]
                md_tbl = _rows_to_markdown_table(rows)
                if md_tbl:
                    tables.append({"page": 1, "table_index": table_idx, "rows": len(rows), "markdown": md_tbl})
                    table_idx += 1
                    blocks.append(
                        ExtractedBlock(
                            text=md_tbl,
                            block_type="table",
                            page_number=1,
                            heading_path=list(heading_stack),
                        )
                    )

        props = doc.core_properties
        meta = {
            "author": props.author or "",
            "title": props.title or "",
            "subject": props.subject or "",
            "table_count": len(tables),
        }
        return ParsedDocument(
            filename=filename,
            extension="docx",
            mime_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            text="\n\n".join(b.text for b in blocks),
            page_count=1,
            blocks=blocks,
            tables=tables,
            metadata=meta,
            parser_name=self.name,
        )


class LegacyDocParser(BaseParser):
    name = "ole_legacy_doc"
    supported_extensions = ("doc",)

    def parse(self, data: bytes, filename: str, *, enable_ocr: bool = True) -> ParsedDocument:
        extracted = ""
        meta: dict[str, Any] = {}
        if data.startswith(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"):
            try:
                with olefile.OleFileIO(io.BytesIO(data)) as ole:
                    ole_meta = ole.get_metadata()
                    meta = {
                        "author": str(ole_meta.author or ""),
                        "title": str(ole_meta.title or ""),
                    }
                    if ole.exists("WordDocument"):
                        stream = ole.openstream("WordDocument").read()
                        # Extract readable UTF-16LE / ASCII runs from binary stream
                        ascii_runs = re.findall(rb"[ -~\r\n\t]{8,}", stream)
                        extracted = "\n".join(r.decode("ascii", errors="ignore").strip() for r in ascii_runs)
            except Exception:
                extracted = ""
        if not extracted.strip():
            # RTF or plain-text fallback
            text = _decode_bytes(data)
            if text.lstrip().startswith("{\\rtf"):
                text = re.sub(r"\\[a-zA-Z]+\d*\s?", "", text)
                text = text.replace("{", "").replace("}", "")
            extracted = text.strip()

        blocks = [
            ExtractedBlock(text=p.strip(), block_type="paragraph", page_number=1)
            for p in re.split(r"\n{2,}", extracted)
            if p.strip()
        ]
        return ParsedDocument(
            filename=filename,
            extension="doc",
            mime_type="application/msword",
            text="\n\n".join(b.text for b in blocks),
            page_count=1,
            blocks=blocks,
            metadata=meta,
            parser_name=self.name,
        )


class MarkdownParser(BaseParser):
    name = "markdown_ast"
    supported_extensions = ("md",)

    def parse(self, data: bytes, filename: str, *, enable_ocr: bool = True) -> ParsedDocument:
        text = _decode_bytes(data)
        lines = text.splitlines()
        blocks: list[ExtractedBlock] = []
        tables: list[dict[str, Any]] = []
        heading_stack: list[str] = []
        buf: list[str] = []
        in_code = False
        code_buf: list[str] = []

        def flush_buf() -> None:
            nonlocal buf
            chunk = "\n".join(buf).strip()
            buf = []
            if not chunk:
                return
            if chunk.startswith("|") and "\n|" in chunk:
                tables.append({"page": 1, "markdown": chunk})
                blocks.append(ExtractedBlock(text=chunk, block_type="table", page_number=1, heading_path=list(heading_stack)))
            else:
                btype = "list" if all(re.match(r"^\s*([-*]|\d+\.)\s+", ln) for ln in chunk.splitlines() if ln.strip()) else "paragraph"
                blocks.append(ExtractedBlock(text=chunk, block_type=btype, page_number=1, heading_path=list(heading_stack)))

        for line in lines:
            if line.strip().startswith("```"):
                if in_code:
                    code_buf.append(line)
                    blocks.append(ExtractedBlock(text="\n".join(code_buf), block_type="code", page_number=1, heading_path=list(heading_stack)))
                    code_buf = []
                    in_code = False
                else:
                    flush_buf()
                    in_code = True
                    code_buf = [line]
                continue
            if in_code:
                code_buf.append(line)
                continue

            h_match = re.match(r"^(#{1,6})\s+(.*)$", line)
            if h_match:
                flush_buf()
                level = len(h_match.group(1))
                htext = h_match.group(2).strip()
                heading_stack = heading_stack[: level - 1] + [htext]
                blocks.append(
                    ExtractedBlock(
                        text=htext,
                        block_type="heading",
                        page_number=1,
                        heading_level=level,
                        heading_path=list(heading_stack),
                    )
                )
            elif not line.strip():
                flush_buf()
            else:
                buf.append(line)
        flush_buf()
        if code_buf:
            blocks.append(ExtractedBlock(text="\n".join(code_buf), block_type="code", page_number=1, heading_path=list(heading_stack)))

        return ParsedDocument(
            filename=filename,
            extension="md",
            mime_type="text/markdown",
            text=text,
            page_count=1,
            blocks=blocks,
            tables=tables,
            metadata={"table_count": len(tables)},
            parser_name=self.name,
        )


class TxtParser(BaseParser):
    name = "plain_text"
    supported_extensions = ("txt",)

    def parse(self, data: bytes, filename: str, *, enable_ocr: bool = True) -> ParsedDocument:
        text = _decode_bytes(data).replace("\r\n", "\n").replace("\r", "\n")
        blocks: list[ExtractedBlock] = []
        page_num = 1
        pages = text.split("\f")
        for idx, page_txt in enumerate(pages):
            page_num = idx + 1
            for para in re.split(r"\n{2,}", page_txt):
                cleaned = para.strip()
                if cleaned:
                    blocks.append(ExtractedBlock(text=cleaned, block_type="paragraph", page_number=page_num))
        return ParsedDocument(
            filename=filename,
            extension="txt",
            mime_type="text/plain",
            text=text,
            page_count=max(len(pages), 1),
            blocks=blocks,
            metadata={},
            parser_name=self.name,
        )


class HtmlParser(BaseParser):
    name = "beautifulsoup_html"
    supported_extensions = ("html",)

    def parse(self, data: bytes, filename: str, *, enable_ocr: bool = True) -> ParsedDocument:
        html = _decode_bytes(data)
        soup = BeautifulSoup(html, "html.parser")
        for tag in soup(["script", "style", "noscript", "svg"]):
            tag.decompose()
        title = soup.title.string.strip() if soup.title and soup.title.string else ""
        blocks: list[ExtractedBlock] = []
        tables: list[dict[str, Any]] = []
        heading_stack: list[str] = []

        root = soup.body or soup
        for el in root.find_all(["h1", "h2", "h3", "h4", "p", "pre", "table", "ul", "ol"], recursive=True):
            if el.find_parent("table") and el.name != "table":
                continue
            if el.name in {"h1", "h2", "h3", "h4"}:
                lvl = int(el.name[1])
                txt = el.get_text(" ", strip=True)
                if txt:
                    heading_stack = heading_stack[: lvl - 1] + [txt]
                    blocks.append(ExtractedBlock(text=txt, block_type="heading", page_number=1, heading_level=lvl, heading_path=list(heading_stack)))
            elif el.name == "table":
                rows = [[cell.get_text(" ", strip=True) for cell in tr.find_all(["th", "td"])] for tr in el.find_all("tr")]
                md = _rows_to_markdown_table(rows)
                if md:
                    tables.append({"page": 1, "markdown": md})
                    blocks.append(ExtractedBlock(text=md, block_type="table", page_number=1, heading_path=list(heading_stack)))
            elif el.name == "pre":
                txt = el.get_text()
                if txt.strip():
                    blocks.append(ExtractedBlock(text=f"```\n{txt.strip()}\n```", block_type="code", page_number=1, heading_path=list(heading_stack)))
            elif el.name in {"ul", "ol"}:
                items = [f"- {li.get_text(' ', strip=True)}" for li in el.find_all("li", recursive=False) if li.get_text(strip=True)]
                if items:
                    blocks.append(ExtractedBlock(text="\n".join(items), block_type="list", page_number=1, heading_path=list(heading_stack)))
            else:
                txt = el.get_text(" ", strip=True)
                if txt:
                    blocks.append(ExtractedBlock(text=txt, block_type="paragraph", page_number=1, heading_path=list(heading_stack)))

        return ParsedDocument(
            filename=filename,
            extension="html",
            mime_type="text/html",
            text="\n\n".join(b.text for b in blocks),
            page_count=1,
            blocks=blocks,
            tables=tables,
            metadata={"title": title, "table_count": len(tables)},
            parser_name=self.name,
        )


class CsvParser(BaseParser):
    name = "csv_table"
    supported_extensions = ("csv",)

    def parse(self, data: bytes, filename: str, *, enable_ocr: bool = True) -> ParsedDocument:
        text = _decode_bytes(data)
        reader = csv.reader(io.StringIO(text))
        rows = [row for row in reader if any(c.strip() for c in row)]
        if not rows:
            return ParsedDocument(filename=filename, extension="csv", mime_type="text/csv", text="", page_count=1, parser_name=self.name)
        header = rows[0]
        data_rows = rows[1:]
        blocks: list[ExtractedBlock] = []
        tables: list[dict[str, Any]] = []
        batch_size = 25
        for start in range(0, max(len(data_rows), 1), batch_size):
            batch = [header] + data_rows[start : start + batch_size]
            md = _rows_to_markdown_table(batch)
            tables.append({"page": 1, "row_start": start + 1, "markdown": md})
            blocks.append(
                ExtractedBlock(
                    text=md,
                    block_type="table",
                    page_number=1,
                    heading_path=[f"CSV Rows {start + 1}-{start + len(batch) - 1}"],
                )
            )
        return ParsedDocument(
            filename=filename,
            extension="csv",
            mime_type="text/csv",
            text="\n\n".join(b.text for b in blocks),
            page_count=1,
            blocks=blocks,
            tables=tables,
            metadata={"columns": header, "row_count": len(data_rows)},
            parser_name=self.name,
        )


class XlsxParser(BaseParser):
    name = "openpyxl_xlsx"
    supported_extensions = ("xlsx",)

    def parse(self, data: bytes, filename: str, *, enable_ocr: bool = True) -> ParsedDocument:
        wb = openpyxl.load_workbook(io.BytesIO(data), data_only=True, read_only=True)
        blocks: list[ExtractedBlock] = []
        tables: list[dict[str, Any]] = []
        try:
            for sheet_idx, sheet_name in enumerate(wb.sheetnames):
                ws = wb[sheet_name]
                rows = [list(r) for r in ws.iter_rows(values_only=True) if any(c is not None and str(c).strip() for c in r)]
                if not rows:
                    continue
                blocks.append(
                    ExtractedBlock(
                        text=f"Sheet: {sheet_name}",
                        block_type="heading",
                        page_number=sheet_idx + 1,
                        heading_level=1,
                        heading_path=[sheet_name],
                    )
                )
                header = rows[0]
                for start in range(1, max(len(rows), 2), 30):
                    batch = [header] + rows[start : start + 30]
                    md = _rows_to_markdown_table(batch)
                    if md:
                        tables.append({"page": sheet_idx + 1, "sheet": sheet_name, "markdown": md})
                        blocks.append(
                            ExtractedBlock(
                                text=md,
                                block_type="table",
                                page_number=sheet_idx + 1,
                                heading_path=[sheet_name],
                            )
                        )
            return ParsedDocument(
                filename=filename,
                extension="xlsx",
                mime_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                text="\n\n".join(b.text for b in blocks),
                page_count=max(len(wb.sheetnames), 1),
                blocks=blocks,
                tables=tables,
                metadata={"sheets": list(wb.sheetnames), "table_count": len(tables)},
                parser_name=self.name,
            )
        finally:
            wb.close()


class PptxParser(BaseParser):
    name = "python_pptx"
    supported_extensions = ("pptx",)

    def parse(self, data: bytes, filename: str, *, enable_ocr: bool = True) -> ParsedDocument:
        prs = Presentation(io.BytesIO(data))
        blocks: list[ExtractedBlock] = []
        tables: list[dict[str, Any]] = []
        figures: list[dict[str, Any]] = []
        for idx, slide in enumerate(prs.slides):
            slide_num = idx + 1
            slide_title = ""
            if slide.shapes.title and slide.shapes.title.text:
                slide_title = slide.shapes.title.text.strip()
                blocks.append(
                    ExtractedBlock(
                        text=slide_title,
                        block_type="heading",
                        page_number=slide_num,
                        heading_level=1,
                        heading_path=[f"Slide {slide_num}: {slide_title}"],
                    )
                )
            heading_path = [f"Slide {slide_num}" + (f": {slide_title}" if slide_title else "")]
            for shape in slide.shapes:
                if shape.has_table:
                    rows = [[c.text.strip() for c in r.cells] for r in shape.table.rows]
                    md = _rows_to_markdown_table(rows)
                    if md:
                        tables.append({"page": slide_num, "markdown": md})
                        blocks.append(ExtractedBlock(text=md, block_type="table", page_number=slide_num, heading_path=heading_path))
                elif shape.has_text_frame and shape != slide.shapes.title:
                    txt = shape.text_frame.text.strip()
                    if txt:
                        blocks.append(ExtractedBlock(text=txt, block_type="paragraph", page_number=slide_num, heading_path=heading_path))
                elif shape.shape_type == 13:  # PICTURE
                    figures.append({"page": slide_num, "name": shape.name})
            if slide.has_notes_slide and slide.notes_slide.notes_text_frame:
                note = slide.notes_slide.notes_text_frame.text.strip()
                if note:
                    blocks.append(
                        ExtractedBlock(
                            text=f"Speaker notes: {note}",
                            block_type="slide_note",
                            page_number=slide_num,
                            heading_path=heading_path,
                        )
                    )
        return ParsedDocument(
            filename=filename,
            extension="pptx",
            mime_type="application/vnd.openxmlformats-officedocument.presentationml.presentation",
            text="\n\n".join(b.text for b in blocks),
            page_count=max(len(prs.slides), 1),
            blocks=blocks,
            tables=tables,
            figures=figures,
            metadata={"slide_count": len(prs.slides), "table_count": len(tables), "figure_count": len(figures)},
            parser_name=self.name,
        )


class JsonParser(BaseParser):
    name = "json_hierarchy"
    supported_extensions = ("json",)

    def parse(self, data: bytes, filename: str, *, enable_ocr: bool = True) -> ParsedDocument:
        raw = _decode_bytes(data)
        try:
            obj = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise ValidationAppError(f"Malformed JSON file: {exc}", code="malformed_json") from exc

        blocks: list[ExtractedBlock] = []

        def _walk(node: Any, path: str) -> None:
            if isinstance(node, dict):
                scalars = {k: v for k, v in node.items() if not isinstance(v, (dict, list))}
                if scalars:
                    lines = [f"{k}: {v}" for k, v in scalars.items()]
                    blocks.append(ExtractedBlock(text="\n".join(lines), block_type="paragraph", page_number=1, heading_path=[path]))
                for k, v in node.items():
                    if isinstance(v, (dict, list)):
                        _walk(v, f"{path}.{k}")
            elif isinstance(node, list):
                if all(not isinstance(item, (dict, list)) for item in node):
                    blocks.append(ExtractedBlock(text=f"{path}: {', '.join(str(i) for i in node)}", block_type="list", page_number=1, heading_path=[path]))
                else:
                    for idx, item in enumerate(node):
                        _walk(item, f"{path}[{idx}]")
            else:
                blocks.append(ExtractedBlock(text=f"{path}: {node}", block_type="paragraph", page_number=1, heading_path=[path]))

        _walk(obj, "$")
        return ParsedDocument(
            filename=filename,
            extension="json",
            mime_type="application/json",
            text="\n\n".join(b.text for b in blocks),
            page_count=1,
            blocks=blocks,
            metadata={"root_type": type(obj).__name__},
            parser_name=self.name,
        )


class XmlParser(BaseParser):
    name = "defused_xml"
    supported_extensions = ("xml",)

    def parse(self, data: bytes, filename: str, *, enable_ocr: bool = True) -> ParsedDocument:
        try:
            root = DefusedET.fromstring(data)
        except Exception as exc:
            raise ValidationAppError(f"Unsafe or malformed XML: {exc}", code="unsafe_xml_rejected") from exc

        blocks: list[ExtractedBlock] = []

        def _walk(el: Any, path: list[str]) -> None:
            tag = el.tag.split("}")[-1] if "}" in el.tag else el.tag
            cur_path = path + [tag]
            attrs = " ".join(f"{k}={v}" for k, v in el.attrib.items())
            txt = (el.text or "").strip()
            if txt or attrs:
                content = f"{tag}" + (f" [{attrs}]" if attrs else "") + (f": {txt}" if txt else "")
                blocks.append(ExtractedBlock(text=content, block_type="paragraph", page_number=1, heading_path=cur_path))
            for child in list(el):
                _walk(child, cur_path)

        _walk(root, [])
        return ParsedDocument(
            filename=filename,
            extension="xml",
            mime_type="application/xml",
            text="\n\n".join(b.text for b in blocks),
            page_count=1,
            blocks=blocks,
            metadata={"root_tag": root.tag},
            parser_name=self.name,
        )


class ParserRegistry:
    def __init__(self) -> None:
        self._parsers: dict[str, BaseParser] = {}

    def register(self, parser: BaseParser) -> None:
        for ext in parser.supported_extensions:
            self._parsers[ext.lower()] = parser

    def get(self, extension: str) -> BaseParser:
        parser = self._parsers.get(extension.lower().lstrip("."))
        if not parser:
            raise ValidationAppError(
                f"No parser registered for extension '.{extension}'",
                code="parser_not_found",
            )
        return parser

    def supported_extensions(self) -> list[str]:
        return sorted(self._parsers.keys())


def build_default_parser_registry() -> ParserRegistry:
    reg = ParserRegistry()
    for p in (
        PDFParser(),
        DocxParser(),
        LegacyDocParser(),
        MarkdownParser(),
        TxtParser(),
        HtmlParser(),
        CsvParser(),
        XlsxParser(),
        PptxParser(),
        JsonParser(),
        XmlParser(),
    ):
        reg.register(p)
    return reg


parser_registry = build_default_parser_registry()
