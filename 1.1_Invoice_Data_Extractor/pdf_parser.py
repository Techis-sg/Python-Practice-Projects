"""PDF text and table extraction.

Implements a thin, swappable parser abstraction so the extraction
orchestrator depends on an interface rather than a concrete library
(Dependency Inversion Principle). Two concrete implementations are
provided: a structured-mode parser (``pdfplumber``) for digital PDFs
and an OCR-mode parser for scanned documents.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path
from typing import Protocol


class TextSource(Protocol):
    """Common textual surface returned by any document parser.

    Attributes:
        text: Full extracted text, newline separated.
        tables: Optional list of extracted row-like structures.
    """

    text: str
    tables: list[list[list[str]]]


class DocumentParser(ABC):
    """Interface for document content extraction."""

    @abstractmethod
    def parse(self, path: Path) -> TextSource:
        """Extract text and tables from a document."""
        raise NotImplementedError


class PdfplumberParser(DocumentParser):
    """Structured extraction for digital (text-layer) PDFs.

    Uses pdfplumber for accurate word positioning and table extraction.
    """

    def parse(self, path: Path) -> TextSource:
        import pdfplumber

        text_parts: list[str] = []
        tables: list[list[list[str]]] = []

        with pdfplumber.open(path) as pdf:
            for page in pdf.pages:
                page_text = page.extract_text() or ""
                if page_text:
                    text_parts.append(page_text)
                tables.extend(page.extract_tables() or [])

        return _TextSource("\n".join(text_parts), tables)


class OcrParser(DocumentParser):
    """OCR-based extraction for scanned (image-only) PDFs.

    Renders each page to an image with pdf2image then reads it with
    pytesseract. Falls back gracefully if the required system binaries
    (poppler / tesseract) are unavailable.
    """

    def parse(self, path: Path) -> TextSource:
        try:
            from pdf2image import convert_from_path
            import pytesseract
        except ImportError as exc:  # optional OCR python packages missing
            raise OcrUnavailable(
                f"OCR unavailable for {path}: {exc}. "
                "Install pytesseract and pdf2image, or use a digital PDF."
            ) from exc

        text_parts: list[str] = []

        try:
            images = convert_from_path(str(path))
        except Exception as exc:  # poppler not installed / corrupt pdf
            raise OcrUnavailable(f"OCR pre-processing failed for {path}: {exc}") from exc

        try:
            for image in images:
                text_parts.append(pytesseract.image_to_string(image))
        except Exception as exc:  # tesseract binary unavailable
            raise OcrUnavailable(f"OCR recognition failed for {path}: {exc}") from exc

        return _TextSource("\n".join(text_parts), [])


class OcrUnavailable(Exception):
    """Raised when OCR cannot run (missing binaries or bad input)."""


class _TextSource:
    """Concrete default implementation of :class:`TextSource`."""

    def __init__(self, text: str, tables: list[list[list[str]]]) -> None:
        self.text = text
        self.tables = tables
