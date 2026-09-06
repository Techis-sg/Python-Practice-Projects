"""Defect detector algorithms.

Each detector takes a pre-processed (grayscale) image and returns a list of
`Defect` objects describing what was found. Detectors are pure functions of a
numpy array so they are trivial to unit-test and to combine into an inspection
pipeline.
"""

from dataclasses import dataclass, field
from typing import Callable
import logging

import cv2
import numpy as np

import config
import preprocessing as pre

logger = logging.getLogger(__name__)


@dataclass
class Defect:
    """A single detected defect region in an image.

    Attributes:
        kind: Human-readable defect category (e.g. Scratch, Crack, Stain).
        bounds: (x, y, width, height) pixel bounding box.
        area: Area of the defect region in pixels.
        centroid: (cx, cy) centre of mass in pixels.
        confidence: Heuristic 0.0-1.0 confidence (1.0 = highest).
    """

    kind: str
    bounds: tuple[int, int, int, int]
    area: int
    centroid: tuple[float, float]
    confidence: float = 1.0


@dataclass
class InspectionResult:
    """Result of running one or more detectors over an image.

    Attributes:
        image_path: Path to the inspected image.
        defects: List of located defects.
        counts: kind -> number of defects of that kind.
        ok: True if no defects were found (passes inspection).
    """

    image_path: str
    defects: list[Defect] = field(default_factory=list)
    counts: dict[str, int] = field(default_factory=dict)

    @property
    def ok(self) -> bool:
        """Return True when the inspection found no defects (part passes)."""
        return not self.defects


def _filter_by_area(stats: np.ndarray, labels: np.ndarray, centroids: np.ndarray) -> list[Defect]:
    """Collect non-background components whose area exceeds MIN_DEFECT_AREA.

    Args:
        stats: Per-label statistics from connectedComponentsWithStats.
        labels: Label image.
        centroids: Per-label centroids.

    Returns:
        List of Defect objects for components above the size threshold.
    """
    defects: list[Defect] = []
    num_labels = stats.shape[0]
    for label in range(1, num_labels):  # skip background (label 0)
        area = int(stats[label, cv2.CC_STAT_AREA])
        if area < config.MIN_DEFECT_AREA:
            continue
        x = int(stats[label, cv2.CC_STAT_LEFT])
        y = int(stats[label, cv2.CC_STAT_TOP])
        w = int(stats[label, cv2.CC_STAT_WIDTH])
        h = int(stats[label, cv2.CC_STAT_HEIGHT])
        cx, cy = float(centroids[label][0]), float(centroids[label][1])
        defects.append(Defect(kind="Area", bounds=(x, y, w, h), area=area, centroid=(cx, cy)))
    return defects


def detect_bright_specks(image: np.ndarray, threshold: int = config.SIMPLE_THRESHOLD) -> list[Defect]:
    """Detect bright specks / blemishes on a darker surface.

    A simple brightness threshold highlights unusually bright pixels, which are
    joined with morphological closing before component analysis.

    Args:
        image: Pre-processed grayscale image.
        threshold: Intensity cut-off above which pixels count as a defect.

    Returns:
        List of Defect objects for bright regions above the minimum area.
    """
    mask = pre.threshold_mask(image, threshold)
    mask = pre.morph_close(mask)
    num_labels, labels, stats, centroids = pre.connected_components(mask)

    defects = _filter_by_area(stats, labels, centroids)
    for d in defects:
        d.kind = "Bright_Spec"
    return defects


def detect_edges(image: np.ndarray,
                 low: int = config.CANNY_LOW,
                 high: int = config.CANNY_HIGH) -> list[Defect]:
    """Detect defects via edge density (cracks, scratches, surface damage).

    Uses Canny edge detection, dilates the edges so small gaps merge, and then
    treats the largest connected regions of dense edges as defects.

    Args:
        image: Pre-processed grayscale image.
        low: Canny low threshold.
        high: Canny high threshold.

    Returns:
        List of Defect objects (kind "Edge") for the largest edge clusters.
    """
    edges = cv2.Canny(image, low, high)
    # Dilate to bridge gaps between nearby edge segments into one region.
    kernel = np.ones((3, 3), np.uint8)
    edges = cv2.dilate(edges, kernel, iterations=2)

    num_labels, labels, stats, centroids = pre.connected_components(edges)
    defects = _filter_by_area(stats, labels, centroids)
    for d in defects:
        d.kind = "Edge"
    return defects


def _classify_aspect_ratio(w: int, h: int) -> str:
    """Classify a component as crack/scratch based on its aspect ratio.

    Args:
        w: Bounding box width in pixels.
        h: Bounding box height in pixels.

    Returns:
        "Crack" if elongated beyond ASPECT_RATIO_CRACK, else "Scratch".
    """
    ratio = max(w, h) / max(1, min(w, h))
    return "Crack" if ratio >= config.ASPECT_RATIO_CRACK else "Scratch"


def detect_scratches_cracks(image: np.ndarray, threshold: int = config.SIMPLE_THRESHOLD) -> list[Defect]:
    """Detect linear scratches and cracks using morphology + aspect ratio.

    Combines brightness thresholding with morphological opening along horizontal
    and vertical lines so long thin linear features stand out from blobs, then
    classifies by aspect ratio.

    Args:
        image: Pre-processed grayscale image.

    Returns:
        List of Defect objects of kind "Scratch" or "Crack".
    """
    # Use an opening with an elongated horizontal kernel to isolate thin lines.
    gray = np.where(image > threshold, 255, 0).astype(np.uint8)

    kernel_h = cv2.getStructuringElement(cv2.MORPH_RECT, (15, 1))
    kernel_v = cv2.getStructuringElement(cv2.MORPH_RECT, (1, 15))
    lines_h = cv2.morphologyEx(gray, cv2.MORPH_OPEN, kernel_h)
    lines_v = cv2.morphologyEx(gray, cv2.MORPH_OPEN, kernel_v)
    lines = cv2.bitwise_or(lines_h, lines_v)

    num_labels, labels, stats, centroids = pre.connected_components(lines)
    defects: list[Defect] = []
    for label in range(1, num_labels):
        area = int(stats[label, cv2.CC_STAT_AREA])
        if area < config.MIN_DEFECT_AREA:
            continue
        x = int(stats[label, cv2.CC_STAT_LEFT])
        y = int(stats[label, cv2.CC_STAT_TOP])
        w = int(stats[label, cv2.CC_STAT_WIDTH])
        h = int(stats[label, cv2.CC_STAT_HEIGHT])
        cx, cy = float(centroids[label][0]), float(centroids[label][1])
        kind = _classify_aspect_ratio(w, h)
        defects.append(Defect(kind=kind, bounds=(x, y, w, h), area=area, centroid=(cx, cy)))
    return defects


def detect_stains(image: np.ndarray, threshold: int = 120) -> list[Defect]:
    """Detect large uniform stains / discoloured regions.

    Any connected region whose bounding circle diameter exceeds a fraction of
    the image width is classified as a stain. Assumes the defect is a compact,
    fairly large dark-or-bright blob.

    Args:
        image: Pre-processed grayscale image.

    Returns:
        List of Defect objects of kind "Stain".
    """
    mask = pre.threshold_mask(image, threshold)
    mask = pre.morph_close(mask, kernel_size=max(3, config.MORPH_KERNEL))
    num_labels, labels, stats, centroids = pre.connected_components(mask)

    image_width = image.shape[1]
    min_diam = config.STAIN_MIN_DIAMETER * image_width

    defects: list[Defect] = []
    for label in range(1, num_labels):
        w = int(stats[label, cv2.CC_STAT_WIDTH])
        h = int(stats[label, cv2.CC_STAT_HEIGHT])
        diam = max(w, h)
        if diam < min_diam:
            continue
        x = int(stats[label, cv2.CC_STAT_LEFT])
        y = int(stats[label, cv2.CC_STAT_TOP])
        area = int(stats[label, cv2.CC_STAT_AREA])
        cx, cy = float(centroids[label][0]), float(centroids[label][1])
        defects.append(Defect(kind="Stain", bounds=(x, y, w, h), area=area, centroid=(cx, cy)))
    return defects


def _iou(a: tuple[int, int, int, int], b: tuple[int, int, int, int]) -> float:
    """Compute Intersection-over-Union for two (x, y, w, h) bounding boxes.

    Args:
        a: (x, y, width, height) of the first box.
        b: (x, y, width, height) of the second box.

    Returns:
        IoU in [0.0, 1.0].
    """
    ax, ay, aw, ah = a
    bx, by, bw, bh = b

    ix = max(min(ax + aw, bx + bw) - max(ax, bx), 0)
    iy = max(min(ay + ah, by + bh) - max(ay, by), 0)
    inter = ix * iy
    if inter == 0:
        return 0.0

    union = (aw * ah) + (bw * bh) - inter
    return inter / float(union)


def run_inspection(image_path: str,
                   detectors: list[Callable[[np.ndarray], list[Defect]]] | None = None) -> InspectionResult:
    """Run the full defect-detection pipeline over one image.

    Combines a set of detectors, deduplicates overlapping detections, and
    reports counts per defect kind.

    Args:
        image_path: Path to the image to inspect.
        detectors: List of detector callables (image -> defects). Defaults to
            all built-in detectors.

    Returns:
        InspectionResult summarizing the findings.
    """
    if detectors is None:
        detectors = [detect_bright_specks, detect_edges, detect_scratches_cracks, detect_stains]

    image = pre.load_image(image_path)
    if image is None:
        return InspectionResult(image_path=str(image_path), defects=[])

    processed = pre.preprocess(image)

    all_defects: list[Defect] = []
    for detector in detectors:
        try:
            found = detector(processed)
            all_defects.extend(found)
        except Exception as exc:
            logger.warning("Detector %s failed on %s: %s", getattr(detector, "__name__", detector), image_path, exc)

    # Merge detections that overlap heavily (IoU >= 0.5). Multiple detectors
    # often fire on the same physical region (e.g. a scratch scores as Edge,
    # Bright_Spec, and Crack); keep the largest bounding box per region so the
    # report lists one defect per underlying anomaly.
    merged: list[Defect] = []
    for d in sorted(all_defects, key=lambda d: d.area, reverse=True):
        absorbed = False
        for kept in merged:
            if _iou(kept.bounds, d.bounds) >= 0.5:
                absorbed = True
                break
        if not absorbed:
            merged.append(d)
    merged.sort(key=lambda d: d.area, reverse=True)

    counts: dict[str, int] = {}
    for d in merged:
        counts[d.kind] = counts.get(d.kind, 0) + 1

    return InspectionResult(
        image_path=str(image_path),
        defects=merged,
        counts=counts,
    )
