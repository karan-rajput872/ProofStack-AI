"""Document validation and structured text extraction for PDF, DOCX, TXT, and CSV."""

from __future__ import annotations

import csv
from dataclasses import dataclass, field
import io
import re
from typing import Any

from docx import Document as DocxDocument
from pypdf import PdfReader

SUPPORTED_EXTENSIONS = {".pdf", ".docx", ".txt", ".csv"}
ALLOWED_MIME_TYPES = {
    ".pdf": {"application/pdf", "application/octet-stream"},
    ".docx": {
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "application/octet-stream",
    },
    ".txt": {"text/plain", "application/octet-stream"},
    ".csv": {"text/csv", "application/csv", "text/plain", "application/octet-stream"},
}

MAX_CSV_ROWS = 500


@dataclass
class ExtractedSegment:
    text: str
    normalized_text: str
    page_number: int | None = None
    section_reference: str | None = None
    char_start: int | None = None
    char_end: int | None = None
    extraction_method: str = "plain_text"


@dataclass
class ExtractionOutcome:
    segments: list[ExtractedSegment] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    status: str = "completed"


def sanitize_filename(filename: str) -> str:
    base = filename.replace("\\", "/").split("/")[-1].strip()
    cleaned = re.sub(r"[^A-Za-z0-9._-]", "_", base)
    return cleaned or "uploaded_source"


def validate_upload(
    filename: str,
    content_type: str | None,
    data: bytes,
    max_size_bytes: int,
) -> tuple[str, str, str]:
    """Validate extension, MIME type, size, empty payload, and file signature."""
    if not filename or not filename.strip():
        raise ValueError("Filename is required.")

    cleaned_name = sanitize_filename(filename)
    dot_idx = cleaned_name.rfind(".")
    if dot_idx == -1:
        raise ValueError("File must have a supported extension (.pdf, .docx, .txt, .csv).")

    ext = cleaned_name[dot_idx:].lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise ValueError(f"Unsupported file format '{ext}'. Supported: .pdf, .docx, .txt, .csv.")

    if not data:
        raise ValueError("Uploaded file is empty.")

    if len(data) > max_size_bytes:
        raise ValueError(f"File exceeds maximum allowed size of {max_size_bytes} bytes.")

    mime = (content_type or "application/octet-stream").split(";")[0].strip().lower()
    if mime not in ALLOWED_MIME_TYPES[ext]:
        raise ValueError(f"MIME type '{mime}' is not permitted for '{ext}' files.")

    if ext == ".pdf" and not data.startswith(b"%PDF-"):
        raise ValueError("Invalid PDF signature.")
    if ext == ".docx" and not data.startswith(b"PK"):
        raise ValueError("Invalid DOCX archive signature.")

    return cleaned_name, ext, mime


def _normalize_text(text: str) -> str:
    return " ".join(text.strip().split())


def extract_document_segments(ext: str, data: bytes) -> ExtractionOutcome:
    """Extract text segments with page/section provenance."""
    if ext == ".txt":
        return _extract_txt(data)
    if ext == ".csv":
        return _extract_csv(data)
    if ext == ".pdf":
        return _extract_pdf(data)
    if ext == ".docx":
        return _extract_docx(data)
    raise ValueError(f"Unsupported extension: {ext}")


def _extract_txt(data: bytes) -> ExtractionOutcome:
    try:
        raw = data.decode("utf-8")
    except UnicodeDecodeError:
        raw = data.decode("latin-1", errors="replace")

    segments: list[ExtractedSegment] = []
    offset = 0
    for idx, block in enumerate(re.split(r"\r?\n\s*\r?\n", raw), start=1):
        stripped = block.strip()
        if stripped:
            start = raw.find(stripped, offset)
            end = start + len(stripped) if start != -1 else None
            if start != -1:
                offset = end or offset
            segments.append(
                ExtractedSegment(
                    text=stripped,
                    normalized_text=_normalize_text(stripped),
                    section_reference=f"Paragraph {idx}",
                    char_start=start if start != -1 else None,
                    char_end=end,
                    extraction_method="txt_utf8",
                )
            )
    if not segments and raw.strip():
        segments.append(
            ExtractedSegment(
                text=raw.strip(),
                normalized_text=_normalize_text(raw),
                section_reference="Full Text",
                extraction_method="txt_utf8",
            )
        )
    return ExtractionOutcome(segments=segments, status="completed" if segments else "partially_completed")


def _extract_csv(data: bytes) -> ExtractionOutcome:
    text = data.decode("utf-8", errors="replace")
    reader = csv.reader(io.StringIO(text))
    rows = list(reader)
    if not rows:
        return ExtractionOutcome(warnings=["CSV file contained no rows."], status="partially_completed")

    headers = [h.strip() for h in rows[0]]
    if not any(headers):
        raise ValueError("CSV file has empty headers.")

    segments: list[ExtractedSegment] = []
    warnings: list[str] = []
    data_rows = rows[1:]
    if len(data_rows) > MAX_CSV_ROWS:
        warnings.append(f"CSV truncated to first {MAX_CSV_ROWS} rows.")
        data_rows = data_rows[:MAX_CSV_ROWS]

    for idx, row in enumerate(data_rows, start=1):
        pairs = [
            f"{headers[col] if col < len(headers) else f'col_{col}'}: {val.strip()}"
            for col, val in enumerate(row)
            if val.strip()
        ]
        if pairs:
            formatted = " | ".join(pairs)
            segments.append(
                ExtractedSegment(
                    text=formatted,
                    normalized_text=_normalize_text(formatted),
                    section_reference=f"CSV Row {idx}",
                    extraction_method="csv_structured",
                )
            )
    return ExtractionOutcome(segments=segments, warnings=warnings, status="completed" if segments else "partially_completed")


def _extract_pdf(data: bytes) -> ExtractionOutcome:
    try:
        reader = PdfReader(io.BytesIO(data))
    except Exception as exc:
        raise ValueError(f"Malformed PDF file: {type(exc).__name__}") from exc

    segments: list[ExtractedSegment] = []
    warnings: list[str] = []
    empty_pages: list[int] = []

    for page_num, page in enumerate(reader.pages, start=1):
        page_text = (page.extract_text() or "").strip()
        if not page_text:
            empty_pages.append(page_num)
            continue
        segments.append(
            ExtractedSegment(
                text=page_text,
                normalized_text=_normalize_text(page_text),
                page_number=page_num,
                section_reference=f"Page {page_num}",
                extraction_method="pypdf_text",
            )
        )

    if empty_pages:
        warnings.append(
            f"Pages {empty_pages} yielded no extractable text (scanned/image-only pages require OCR)."
        )

    status = "completed"
    if not segments:
        status = "partially_completed"
    elif empty_pages:
        status = "partially_completed"
    return ExtractionOutcome(segments=segments, warnings=warnings, status=status)


def _extract_docx(data: bytes) -> ExtractionOutcome:
    try:
        doc = DocxDocument(io.BytesIO(data))
    except Exception as exc:
        raise ValueError(f"Malformed DOCX file: {type(exc).__name__}") from exc

    segments: list[ExtractedSegment] = []
    current_section = "Document Body"
    for para in doc.paragraphs:
        text = para.text.strip()
        if not text:
            continue
        style_name = para.style.name if para.style else ""
        if style_name.startswith("Heading"):
            current_section = text[:120]
            continue
        segments.append(
            ExtractedSegment(
                text=text,
                normalized_text=_normalize_text(text),
                section_reference=current_section,
                extraction_method="python_docx",
            )
        )

    for t_idx, table in enumerate(doc.tables, start=1):
        for r_idx, row in enumerate(table.rows, start=1):
            cells = [c.text.strip() for c in row.cells if c.text.strip()]
            if cells:
                joined = " | ".join(cells)
                segments.append(
                    ExtractedSegment(
                        text=joined,
                        normalized_text=_normalize_text(joined),
                        section_reference=f"Table {t_idx} Row {r_idx}",
                        extraction_method="python_docx_table",
                    )
                )

    return ExtractionOutcome(
        segments=segments,
        status="completed" if segments else "partially_completed",
    )
