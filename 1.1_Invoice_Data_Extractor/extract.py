"""Invoice field extraction and parsing orchestration.

The extraction stage is built as a collection of small, single-purpose
field extractors (Single Responsibility Principle) that are composed by
:class:`InvoiceExtractor`. Each extractor takes raw document text and
returns a single field, allowing them to be mixed, replaced, or extended
independently without affecting the others.
"""

from __future__ import annotations

import re
from abc import ABC, abstractmethod
from datetime import date
from pathlib import Path

from models import Invoice, LineItem
from pdf_parser import (
    DocumentParser,
    OcrUnavailable,
    OcrParser,
    PdfplumberParser,
    TextSource,
)

# Vendor line heuristics: labelled ("Vendor: X") or a standalone
# capitalized company line (e.g. document header).
_VENDOR_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\b(?:vendor|from|billed to)\s*[:]\s*(.+)$", re.IGNORECASE),
    re.compile(r"^\s*([A-Z][A-Za-z0-9&,.+' -]{4,})\s*$", re.MULTILINE),
)

# Invoice total: "Total: 123.45" or "Total" adjacent to an amount.
_TOTAL_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\b(?:total|amount due|grand total|balance due)\s*[:.]?\s*\$?\s*([\d,]+\.\d{2})", re.IGNORECASE),
    re.compile(r"\b(?:total|amount due)\b.{0,10}?\$?\s*([\d,]+\.\d{2})", re.IGNORECASE),
)

# Invoice numbers: labelled or bare alphanumeric with hyphens/slashes.
_INVOICE_NO_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\b(?:invoice\s*(?:no|number|#)|credit memo\s*(?:#|no|number))\s*[:.]?\s*([A-Za-z0-9\-/]+)", re.IGNORECASE),
    re.compile(r"\b(?:invoice|inv)\s*[:.]?\s*([A-Za-z0-9]{4,}(?:[-/][A-Za-z0-9]+)*)\b", re.IGNORECASE),
)

_LABELLED_DATE_RE = re.compile(
    r"\b(?:date|invoice date|billing date)\s*[:.]?\s*"
    r"(\d{4}-\d{1,2}-\d{1,2}|\d{1,2}[/.-]\d{1,2}[/.-]\d{2,4})",
    re.IGNORECASE,
)

_GENERIC_DATE_RE = re.compile(
    r"\b(\d{4}-\d{1,2}-\d{1,2}|\d{1,2}[/.-]\d{1,2}[/.-]\d{2,4})\b"
)

# Currency amounts, e.g. "1,234.56" or "1234.56".
_AMOUNT_RE = re.compile(r"^\$?\s*([\d,]+\.\d{2})$")


class FieldExtractor(ABC):
    """Extracts a single invoice field from raw document text."""

    @abstractmethod
    def header(self) -> str:
        """Human-readable label for the extracted field."""
        raise NotImplementedError

    @abstractmethod
    def extract(self, text: str) -> object | None:
        """Return the extracted field value or ``None`` if not found."""
        raise NotImplementedError


class VendorExtractor(FieldExtractor):
    """Identifies the invoicing vendor from document text."""

    def header(self) -> str:
        return "vendor"

    def extract(self, text: str) -> str | None:
        for pattern in _VENDOR_PATTERNS:
            match = pattern.search(text)
            if match:
                candidate = match.group(1).strip()
                if candidate and len(candidate) <= 60:
                    return candidate
        return None


class DateExtractor(FieldExtractor):
    """Extracts an invoice date, preferring an explicitly labelled one.

    Falls back to any date-like token; each known format is tried in
    order of decreasing ambiguity before raising.
    """

    def header(self) -> str:
        return "date"

    def extract(self, text: str) -> date | None:
        """Return the invoice date or ``None`` if none is found."""
        labelled = _LABELLED_DATE_RE.search(text)
        match = labelled if labelled else _GENERIC_DATE_RE.search(text)
        if not match:
            return None
        return _parse_date(match.group(1))


class TotalExtractor(FieldExtractor):
    """Extracts the invoice grand total."""

    def header(self) -> str:
        return "amount"

    def extract(self, text: str) -> float | None:
        for pattern in _TOTAL_PATTERNS:
            match = pattern.search(text)
            if match:
                return _parse_amount(match.group(1))
        return None


class InvoiceNumberExtractor(FieldExtractor):
    """Extracts the vendor-assigned invoice number."""

    def header(self) -> str:
        return "invoice_number"

    def extract(self, text: str) -> str | None:
        for pattern in _INVOICE_NO_PATTERNS:
            match = pattern.search(text)
            if match:
                return match.group(1).strip()
        return None


class InvoiceExtractor:
    """Orchestrates parsing: document -> field extractors -> Invoice.

    Uses a structured PDF parser first; if that yields no usable text it
    transparently retries with the OCR parser. Field-level failures never
    abort the whole document -- best-effort extraction is the contract,
    so a partial invoice (e.g. amount but no vendor) is still returned.
    """

    def __init__(
        self,
        structured_parser: DocumentParser | None = None,
        ocr_parser: DocumentParser | None = None,
    ) -> None:
        self._structured_parser = structured_parser or PdfplumberParser()
        self._ocr_parser = ocr_parser or OcrParser()
        self._extractors: list[FieldExtractor] = [
            VendorExtractor(),
            DateExtractor(),
            TotalExtractor(),
            InvoiceNumberExtractor(),
        ]

    def extract(self, path: Path) -> Invoice:
        """Parse ``path`` and produce a best-effort :class:`Invoice`.

        Raises:
            FileNotFoundError: If ``path`` does not exist.
            ValueError: If the document cannot be parsed by any backend.
        """
        if not path.is_file():
            raise FileNotFoundError(f"Invoice not found: {path}")

        source = self._load_text(path)
        invoice = Invoice(source_file=str(path))

        for extractor in self._extractors:
            value = extractor.extract(source.text)
            if value is None:
                continue
            setattr(invoice, extractor.header(), value)

        invoice.line_items = self._extract_line_items(source)
        return invoice

    def _load_text(self, path: Path) -> TextSource:
        """Attempt structured extraction, then OCR, returning the text.

        A structured-parse failure typically means the PDF is an image
        scan with no text layer, so we transparently fall back to OCR.
        """
        try:
            return self._structured_parser.parse(path)
        except Exception as exc:
            # Structured failure isn't fatal -- the file may be a scan.
            _ = exc

        try:
            return self._ocr_parser.parse(path)
        except OcrUnavailable as exc:
            raise ValueError(str(exc)) from exc

    def _extract_line_items(self, source: TextSource) -> list[LineItem]:
        items: list[LineItem] = []
        for table in source.tables:
            for row in table:
                item = self._row_to_line_item(row)
                if item is not None:
                    items.append(item)
        return items

    @staticmethod
    def _row_to_line_item(row: list[str | None]) -> LineItem | None:
        """Convert one table row to a LineItem, skipping header rows."""
        cells = [c.strip() if c else "" for c in row]
        if not any(cells):
            return None
        # Skip common header/meta rows that match names, not items.
        joined = " ".join(cells).lower()
        if any(word in joined for word in ("description", "qty", "amount", "total")):
            return None

        description = cells[0] or "Unknown item"
        quantity = _parse_float(cells[1]) if len(cells) > 1 else None
        unit_price = _parse_float(cells[2]) if len(cells) > 2 else None
        amount = _parse_float(cells[-1]) if len(cells) > 1 else None
        return LineItem(description, quantity, unit_price, amount)


def _parse_date(raw: str) -> date | None:
    """Parse a date token across supported formats (en-US / ISO)."""
    import datetime

    raw = raw.strip()
    for fmt in ("%Y-%m-%d", "%m/%d/%Y", "%m/%d/%y", "%d/%m/%Y"):
        try:
            return datetime.datetime.strptime(raw, fmt).date()
        except ValueError:
            continue
    return None


def _parse_amount(raw: str) -> float | None:
    """Parse a formatted currency amount, tolerating commas."""
    cleaned = re.sub(r"[^\d.]", "", raw)
    try:
        return float(cleaned)
    except ValueError:
        return None


def _parse_float(raw: str) -> float | None:
    """Safely parse a numeric cell, returning None on failure."""
    match = _AMOUNT_RE.match(raw.strip())
    if not match:
        try:
            return float(raw.strip())
        except ValueError:
            return None
    return _parse_amount(match.group(1))
