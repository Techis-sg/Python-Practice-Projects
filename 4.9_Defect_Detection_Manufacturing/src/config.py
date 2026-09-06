"""Central configuration for the manufacturing defect-detection system.

All tunable values (paths, pre-processing parameters, defect thresholds, and
inspection definitions) live here so operators and engineers can adjust them
in one place and tune behavior per production line.
"""

import os
from pathlib import Path

# ---------------------------------------------------------------------------
# Filesystem layout
# ---------------------------------------------------------------------------

# Root of the project (one level above this src/ directory).
PROJECT_ROOT = Path(__file__).resolve().parent.parent

# Where inspection images and sample defect photos live.
DATA_DIR = PROJECT_ROOT / "data"
SAMPLES_DIR = DATA_DIR / "samples"

# Directory to save annotated result images (defects highlighted).
OUTPUT_DIR = PROJECT_ROOT / "output"

# Optional report file produced by the batch inspection command.
REPORT_FILE = OUTPUT_DIR / "inspection_report.csv"

# ---------------------------------------------------------------------------
# Image pre-processing
# ---------------------------------------------------------------------------

# Grayscale -> Gaussian blur kernel size (must be odd). Larger blurs smooth
# away fine texture, making larger defects easier to isolate.
BLUR_KERNEL = tuple(
    int(x) for x in os.environ.get("DEFECT_BLUR_KERNEL", "5,5").split(",")
)

# Binary threshold used by simple detectors (0-255). Lower = more sensitive.
SIMPLE_THRESHOLD = int(os.environ.get("DEFECT_SIMPLE_THRESHOLD", "50"))

# Canny edge low/high thresholds for the edge-focus detector.
CANNY_LOW = int(os.environ.get("DEFECT_CANNY_LOW", "30"))
CANNY_HIGH = int(os.environ.get("DEFECT_CANNY_HIGH", "100"))

# Morphological kernel size for closing small gaps in defect regions.
MORPH_KERNEL = int(os.environ.get("DEFECT_MORPH_KERNEL", "5"))

# ---------------------------------------------------------------------------
# Defect classification
# ---------------------------------------------------------------------------

# A connected component smaller than this area (pixels) is treated as noise.
MIN_DEFECT_AREA = int(os.environ.get("DEFECT_MIN_AREA", "80"))

# Multi-lobed (high aspect ratio / elongated) regions are flagged as cracks
# or scratches; the aspect-ratio threshold is computed as width/height.
ASPECT_RATIO_CRACK = float(os.environ.get("DEFECT_ASPECT_RATIO", "3.0"))

# Diameter (fraction of image width) above which a compact defect is a stain.
STAIN_MIN_DIAMETER = float(os.environ.get("DEFECT_STAIN_DIAM", "0.15"))
