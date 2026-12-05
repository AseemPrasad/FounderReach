"""PyMuPDF-based CV PDF text extraction with noise cleanup and scanned/empty detection.

Handles:
- Multi-page PDFs with clean reading order
- Repeated headers and footers across multi-page documents
- Formatting noise (ligatures, broken hyphenation, bullet glyphs, excessive whitespace)
- Scanned/image-only PDFs and empty documents (explicitly rejected; never silently accepted)
- Malformed, non-PDF, or encrypted/password-protected files
"""

from __future__ import annotations

import re
import unicodedata
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

import pymupdf as fitz  # PyMuPDF

MIN_ALPHA_CHARS = 30

PAGE_NUMBER_RE = re.compile(
    r"^(?:page\s*\d+(?:\s*(?:of|/)\s*\d+)?|\d+\s*/\s*\d+|-\s*\d+\s*-|\d{1,3})$",
    re.IGNORECASE,
)

LIGATURE_MAP = {
    "\ufb00": "ff",
    "\ufb01": "fi",
    "\ufb02": "fl",
    "\ufb03": "ffi",
    "\ufb04": "ffl",
    "\u00a0": " ",
    "\u200b": "",
    "\ufeff": "",
    "\u2013": "-",
    "\u2014": "-",
    "\u2018": "'",
    "\u2019": "'",
    "\u201c": '"',
    "\u201d": '"',
    "\u2022": "- ",
    "\u25cf": "- ",
    "\u25aa": "- ",
    "\u25e6": "- ",
    "\u2023": "- ",
}


class PdfExtractionError(Exception):
    """Structured error raised when a PDF cannot yield usable text."""

    def __init__(
        self,
        code: str,
        message: str,
        *,
        page_count: int = 0,
        image_count: int = 0,
        extracted_chars: int = 0,
    ) -> None:
        super().__init__(message)
        self.code = code  # EMPTY_FILE | MALFORMED_PDF | ENCRYPTED_PDF | SCANNED_OR_IMAGE_ONLY | EMPTY_TEXT
        self.message = message
        self.page_count = page_count
        self.image_count = image_count
        self.extracted_chars = extracted_chars

    def to_dict(self) -> dict[str, object]:
        return {
            "error_code": self.code,
            "message": self.message,
            "page_count": self.page_count,
            "image_count": self.image_count,
            "extracted_chars": self.extracted_chars,
        }


@dataclass(frozen=True)
class PdfExtractionResult:
    text: str
    page_count: int
    image_count: int
    removed_headers_footers: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def _normalize_line(line: str) -> str:
    for src, dst in LIGATURE_MAP.items():
        line = line.replace(src, dst)
    line = unicodedata.normalize("NFKC", line)
    # Strip ASCII control characters except tab
    line = re.sub(r"[\x00-\x08\x0b-\x1f\x7f]", "", line)
    line = re.sub(r"[ \t]+", " ", line).strip()
    return line


def _canonical_edge_key(line: str) -> str:
    """Normalize a candidate header/footer line for cross-page repetition comparison."""
    cleaned = re.sub(r"\d+", "#", line.lower()).strip()
    return re.sub(r"\s+", " ", cleaned)


def _extract_page_lines(page: fitz.Page) -> list[str]:
    """Extract text lines in clean top-to-bottom reading order from a PyMuPDF page."""
    # Sort text blocks by top coordinate (quantized slightly) then left coordinate
    blocks = page.get_text("blocks")
    text_blocks = [b for b in blocks if len(b) >= 5 and isinstance(b[4], str) and b[4].strip()]
    text_blocks.sort(key=lambda b: (round(float(b[1]) / 8.0), float(b[0])))

    lines: list[str] = []
    for block in text_blocks:
        raw_text = block[4]
        for raw_line in raw_text.splitlines():
            norm = _normalize_line(raw_line)
            if norm:
                lines.append(norm)
    return lines


def _strip_repeated_headers_footers(
    pages_lines: list[list[str]],
) -> tuple[list[list[str]], list[str]]:
    """Detect and strip headers/footers repeated across >= 50% of pages (for 2+ page PDFs)."""
    num_pages = len(pages_lines)
    if num_pages < 2:
        # Still strip standalone page numbers if present on last line
        cleaned_single: list[list[str]] = []
        removed_single: list[str] = []
        for lines in pages_lines:
            out = list(lines)
            if out and PAGE_NUMBER_RE.match(out[-1]):
                removed_single.append(out.pop())
            cleaned_single.append(out)
        return cleaned_single, removed_single

    top_counter: Counter[str] = Counter()
    bottom_counter: Counter[str] = Counter()

    for lines in pages_lines:
        if not lines:
            continue
        top_keys = {_canonical_edge_key(l) for l in lines[:2] if len(l) <= 120}
        bot_keys = {_canonical_edge_key(l) for l in lines[-2:] if len(l) <= 120}
        for k in top_keys:
            top_counter[k] += 1
        for k in bot_keys:
            bottom_counter[k] += 1

    threshold = max(2, (num_pages + 1) // 2)
    repeated_tops = {k for k, cnt in top_counter.items() if cnt >= threshold}
    repeated_bots = {k for k, cnt in bottom_counter.items() if cnt >= threshold}

    cleaned_pages: list[list[str]] = []
    removed_samples: list[str] = []
    seen_removed: set[str] = set()

    for lines in pages_lines:
        if not lines:
            cleaned_pages.append([])
            continue
        out = list(lines)

        # Strip repeated top header lines (at most first 2 lines)
        removed_top = 0
        while out and removed_top < 2:
            key = _canonical_edge_key(out[0])
            if key in repeated_tops or PAGE_NUMBER_RE.match(out[0]):
                val = out.pop(0)
                if val.lower() not in seen_removed:
                    seen_removed.add(val.lower())
                    removed_samples.append(val)
                removed_top += 1
            else:
                break

        # Strip repeated bottom footer lines (at most last 2 lines)
        removed_bot = 0
        while out and removed_bot < 2:
            key = _canonical_edge_key(out[-1])
            if key in repeated_bots or PAGE_NUMBER_RE.match(out[-1]):
                val = out.pop()
                if val.lower() not in seen_removed:
                    seen_removed.add(val.lower())
                    removed_samples.append(val)
                removed_bot += 1
            else:
                break

        cleaned_pages.append(out)

    return cleaned_pages, removed_samples


def _rejoin_hyphenated_lines(lines: list[str]) -> list[str]:
    """Fix words split across line breaks with trailing hyphens (e.g., 'distribu-' + 'ted')."""
    if not lines:
        return []
    merged: list[str] = []
    i = 0
    while i < len(lines):
        curr = lines[i]
        if (
            i + 1 < len(lines)
            and re.search(r"[a-zA-Z]{2,}-$", curr)
            and re.match(r"^[a-z]{2,}", lines[i + 1])
        ):
            merged.append(curr[:-1] + lines[i + 1])
            i += 2
        else:
            merged.append(curr)
            i += 1
    return merged


def extract_text_from_pdf_bytes(pdf_bytes: bytes, *, filename: str = "resume.pdf") -> PdfExtractionResult:
    """Extract clean text from PDF bytes using PyMuPDF.

    Raises PdfExtractionError for empty files, malformed/corrupt PDFs, encrypted PDFs,
    or scanned/image-only PDFs with insufficient extractable text.
    """
    if not pdf_bytes or len(pdf_bytes.strip()) == 0:
        raise PdfExtractionError(
            "EMPTY_FILE",
            f"Uploaded file '{filename}' is empty (0 bytes). Please upload a valid PDF CV or enter your profile manually.",
        )

    try:
        doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    except Exception as exc:
        raise PdfExtractionError(
            "MALFORMED_PDF",
            f"Could not parse '{filename}' as a valid PDF document ({type(exc).__name__}). "
            "Please upload an uncorrupted PDF file or enter your profile manually.",
        ) from exc

    try:
        if doc.is_encrypted:
            raise PdfExtractionError(
                "ENCRYPTED_PDF",
                f"'{filename}' is password-protected or encrypted. Please upload an unlocked PDF or enter your profile manually.",
                page_count=len(doc),
            )

        page_count = len(doc)
        if page_count == 0:
            raise PdfExtractionError(
                "EMPTY_TEXT",
                f"'{filename}' contains 0 pages. Please upload a valid PDF CV.",
                page_count=0,
            )

        pages_lines: list[list[str]] = []
        total_images = 0
        warnings: list[str] = []

        for page in doc:
            total_images += len(page.get_images(full=False))
            lines = _extract_page_lines(page)
            pages_lines.append(lines)
    finally:
        doc.close()

    cleaned_pages, removed_hf = _strip_repeated_headers_footers(pages_lines)

    page_texts: list[str] = []
    for lines in cleaned_pages:
        fixed = _rejoin_hyphenated_lines(lines)
        if fixed:
            page_texts.append("\n".join(fixed))

    combined_text = "\n\n".join(page_texts).strip()
    alpha_count = sum(1 for ch in combined_text if ch.isalpha())

    if alpha_count < MIN_ALPHA_CHARS:
        if total_images > 0:
            raise PdfExtractionError(
                "SCANNED_OR_IMAGE_ONLY",
                f"'{filename}' appears to be a scanned or image-only PDF ({page_count} page(s), "
                f"{total_images} embedded image(s), only {alpha_count} extractable alphabetic characters). "
                "FounderReach uses text-based PDF extraction (PyMuPDF) without OCR. "
                "Please export your CV as a text-selectable PDF or enter your background manually.",
                page_count=page_count,
                image_count=total_images,
                extracted_chars=len(combined_text),
            )
        raise PdfExtractionError(
            "EMPTY_TEXT",
            f"No usable text could be extracted from '{filename}' ({page_count} page(s), "
            f"{alpha_count} alphabetic characters found). Please upload a text-based PDF CV or enter your profile manually.",
            page_count=page_count,
            image_count=total_images,
            extracted_chars=len(combined_text),
        )

    if total_images > 0 and alpha_count < 150:
        warnings.append(
            "Low extractable text relative to embedded images; some sections may be image-based and missing. Please review carefully."
        )
    if removed_hf:
        warnings.append(f"Stripped {len(removed_hf)} repeated header/footer/page-number line(s).")

    return PdfExtractionResult(
        text=combined_text,
        page_count=page_count,
        image_count=total_images,
        removed_headers_footers=removed_hf,
        warnings=warnings,
    )


def extract_text_from_pdf_path(path: str | Path) -> PdfExtractionResult:
    """Read a PDF file from disk and extract clean text using PyMuPDF."""
    p = Path(path)
    return extract_text_from_pdf_bytes(p.read_bytes(), filename=p.name)
