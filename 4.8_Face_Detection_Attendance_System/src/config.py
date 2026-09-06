"""Central configuration constants for the face attendance system.

All tunable values (paths, thresholds, camera index, etc.) live here so they
can be adjusted in a single place. Environment variables can override the
defaults where noted.
"""

import os
from pathlib import Path

# ---------------------------------------------------------------------------
# Filesystem layout
# ---------------------------------------------------------------------------

# Root of the project (one level above this src/ directory).
PROJECT_ROOT = Path(__file__).resolve().parent.parent

# Directory holding one reference image per known person.
# Filename (without extension) is treated as the person's name.
KNOWN_FACES_DIR = PROJECT_ROOT / "data" / "known_faces"

# Append-only CSV log of attendance entries.
ATTENDANCE_FILE = PROJECT_ROOT / "data" / "attendance.csv"

# Pickle cache of pre-computed face encodings to avoid re-encoding every run.
ENCODINGS_CACHE_PATH = PROJECT_ROOT / "data" / "known_encodings.pkl"

# ---------------------------------------------------------------------------
# Recognition tuning
# ---------------------------------------------------------------------------

# face_recognition distance threshold. Lower = stricter matching (fewer false
# positives but also more false negatives). 0.6 is the library standard.
TOLERANCE = float(os.environ.get("FACE_TOLERANCE", "0.6"))

# Which camera device to open (0 = first/laptop webcam).
CAMERA_INDEX = int(os.environ.get("FACE_CAMERA_INDEX", "0"))

# ---------------------------------------------------------------------------
# Runtime behaviour
# ---------------------------------------------------------------------------

# Optional downscale factor passed to face_recognition's CNN/HOG detectors.
# Smaller numbers are faster but detect smaller faces; "large" is more
# accurate for far faces.
DETECTION_MODEL = "hog"

# How many frames to skip between attendance checks for the same known person
# while they remain continuously visible in the webcam feed. Reduces the
# number of CSV-dedup checks without missing entries.
LOG_COOLDOWN_FRAMES = 30
