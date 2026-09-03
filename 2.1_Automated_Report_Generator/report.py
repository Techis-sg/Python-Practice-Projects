"""Report building: summarize metrics and render to Excel + PDF.

The :class:`ReportBuilder` aggregates :class:`Metric` records into a
pandas summary (total, average, count, min/max per category with a grand
total) and renders:

* **Excel** via pandas/openpyxl (``.xlsx``).
* **PDF** via reportlab platypus (``.pdf``).

Rendering is pure data-to-file: the report content is trusted (derived
from the analyst's own data), but text is still placed with reportlab
paragraph styles and never interpreted as markup, and CSV is written by
pandas (safe quoting), so no injection occurs in output files.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from datasource import Metric


@dataclass(frozen=True)
class Report:
    """A generated report (summary + rendered artifacts).

    Attributes:
        summary: pandas DataFrame with per-category and grand totals.
        excel_path: Path to the written ``.xlsx`` (if any).
        pdf_path: Path to the written ``.pdf`` (if any).
    """

    summary: object  # pandas.DataFrame
    excel_path: Path | None = None
    pdf_path: Path | None = None


class ReportBuilder:
    """Aggregate metrics and produce Excel/PDF artifacts."""

    def __init__(self, date_column: str = "date"):
        self._date_column = date_column

    def build(self, metrics: list[Metric], out_dir: Path, title: str = "Metrics Report",
              excel: bool = True, pdf: bool = True) -> Report:
        """Build a report from ``metrics`` into ``out_dir``.

        Args:
            metrics: Ordered metrics to summarize.
            out_dir: Directory to write artifacts into.
            title: Report title used in the PDF.
            excel: Whether to write an ``.xlsx``.
            pdf: Whether to write a ``.pdf``.

        Returns:
            A :class:`Report`.
        """
        summary = self._summarize(metrics)
        out_dir = Path(out_dir)
        out_dir.mkdir(parents=True, exist_ok=True)

        excel_path = None
        if excel:
            excel_path = out_dir / "report.xlsx"
            summary.to_excel(excel_path, index=False)

        pdf_path = None
        if pdf:
            pdf_path = out_dir / "report.pdf"
            self._render_pdf(summary, pdf_path, title, metrics)

        return Report(summary=summary, excel_path=excel_path, pdf_path=pdf_path)

    def _summarize(self, metrics: list[Metric]):
        import pandas as pd

        if not metrics:
            return pd.DataFrame(columns=["category", "count", "total", "average", "min", "max"])
        rows = [{"category": m.category, "value": m.value} for m in metrics]
        df = pd.DataFrame(rows)
        grouped = (
            df.groupby("category")["value"]
            .agg(count="size", total="sum", average="mean", min="min", max="max")
            .reset_index()
        )
        grand = {
            "category": "TOTAL",
            "count": int(len(df)),
            "total": float(df["value"].sum()),
            "average": float(df["value"].mean()),
            "min": float(df["value"].min()),
            "max": float(df["value"].max()),
        }
        return pd.concat([grouped, pd.DataFrame([grand])], ignore_index=True)

    def _render_pdf(self, summary, pdf_path: Path, title: str, metrics: list[Metric]) -> None:
        from reportlab.lib import colors
        from reportlab.lib.pagesizes import letter
        from reportlab.lib.styles import getSampleStyleSheet
        from reportlab.lib.units import inch
        from reportlab.platypus import SimpleDocTemplate, Spacer, Table, TableStyle, Paragraph

        doc = SimpleDocTemplate(str(pdf_path), pagesize=letter)
        styles = getSampleStyleSheet()
        story = [Paragraph(_safe(title), styles["Title"]), Spacer(1, 0.2 * inch)]

        story.append(Paragraph("Summary by Category", styles["Heading2"]))
        data = [["Category", "Count", "Total", "Average", "Min", "Max"]]
        for _, row in summary.iterrows():
            data.append([
                str(row["category"]),
                str(row["count"]),
                f'{row["total"]:,.2f}',
                f'{row["average"]:,.2f}',
                f'{row["min"]:,.2f}',
                f'{row["max"]:,.2f}',
            ])
        table = Table(data)
        table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.grey),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.whitesmoke),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.black),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ]))
        story.append(table)
        story.append(Spacer(1, 0.3 * inch))

        story.append(Paragraph("Rows", styles["Heading2"]))
        for m in metrics:
            story.append(Paragraph(
                _safe(f"{m.date} - {m.category}: {m.value:,.2f}"), styles["BodyText"]
            ))

        doc.build(story)


def _safe(text: str) -> str:
    """Escape XML/paragraph-special characters for reportlab paragraphs."""
    return (
        str(text)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )
