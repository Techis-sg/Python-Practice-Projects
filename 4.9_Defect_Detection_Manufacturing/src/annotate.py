"""Annotation and result-display helpers for defect inspection.

Draws detected defects onto a copy of the original colour image and writes the
annotated file plus optional report CSV. Kept separate from the detection logic
so the detection code stays pure (testable without GUI/storage side effects).
"""

import csv
import logging
from pathlib import Path

import cv2

import config
from defects import InspectionResult

logger = logging.getLogger(__name__)

# Colour per defect kind (BGR). Distinct hues for easy human scanning.
KIND_COLORS = {
    "Bright_Spec": (0, 255, 255),   # cyan
    "Edge": (255, 0, 255),          # magenta
    "Scratch": (0, 200, 0),         # green
    "Crack": (0, 0, 255),           # red
    "Stain": (255, 0, 0),           # blue
}
_DEFAULT_COLOR = (255, 255, 255)


def annotate(image_path: str, result: InspectionResult) -> tuple[bool, str | None]:
    """Draw defect bounding boxes + labels on a colour copy and save it.

    Args:
        image_path: Path to the original image.
        result: InspectionResult for that image.

    Returns:
        (saved, out_path_or_None). `saved` is False if the image could not be
        read or no defects were found.
    """
    image = cv2.imread(image_path)
    if image is None:
        logger.error("Could not read image for annotation: %s", image_path)
        return False, None

    if not result.defects:
        return False, None

    for d in result.defects:
        x, y, w, h = d.bounds
        color = KIND_COLORS.get(d.kind, _DEFAULT_COLOR)
        cv2.rectangle(image, (x, y), (x + w, y + h), color, 2)
        label = f"{d.kind} ({d.confidence:.2f})"
        cv2.putText(image, label, (x, max(y - 6, 15)), cv2.FONT_HERSHEY_SIMPLEX,
                    0.5, color, 1, cv2.LINE_AA)

    config.OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    out_path = config.OUTPUT_DIR / f"annotated_{Path(image_path).name}"
    cv2.imwrite(str(out_path), image)
    logger.info("Wrote annotated image: %s", out_path)
    return True, str(out_path)


def write_report(results: list[InspectionResult], report_path: Path = config.REPORT_FILE) -> None:
    """Write per-image inspection results to a CSV report.

    Args:
        results: List of InspectionResult to summarize.
        report_path: Destination CSV path.
    """
    report_path.parent.mkdir(parents=True, exist_ok=True)
    with report_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(["image", "ok", "total_defects", "kinds"])
        for r in results:
            kinds = "; ".join(f"{k}:{n}" for k, n in r.counts.items()) or "none"
            writer.writerow([r.image_path, "PASS" if r.ok else "FAIL", len(r.defects), kinds])
    logger.info("Wrote report to %s", report_path)


def print_result(result: InspectionResult) -> None:
    """Print a single inspection result in human-readable form.

    Args:
        result: InspectionResult to display.
    """
    status = "PASS" if result.ok else "FAIL"
    label = Path(result.image_path).name
    print(f"[{status}] {label}: {len(result.defects)} defect(s)")

    for d in result.defects:
        print(f"    - {d.kind} at {d.bounds} area={d.area} confidence={d.confidence:.2f}")
