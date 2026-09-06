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

# Cosine-distance match threshold for ArcFace embeddings.
# Lower = stricter matching (fewer false positives, more false negatives).
# 0.68 is the recommended starting point for ArcFace cosine distance.
MATCH_THRESHOLD = float(os.environ.get("FACE_MATCH_THRESHOLD", "0.68"))

# Which camera device to open (0 = first/laptop webcam).
CAMERA_INDEX = int(os.environ.get("FACE_CAMERA_INDEX", "0"))

# ---------------------------------------------------------------------------
# DeepFace model settings
# ---------------------------------------------------------------------------

# ArcFace produces 512-d cosine-distance embeddings. Alternative models
# (Facenet, VGG-Face, etc.) are not wired in here by default.
MODEL_NAME = os.environ.get("FACE_MODEL_NAME", "ArcFace")

# Detector backend used by DeepFace to locate faces before encoding.
# "opencv" is the fastest CPU option; "retinaface" is more accurate but
# slower; "yolov8"/"mtcnn" are alternatives.
DETECTOR_BACKEND = os.environ.get("FACE_DETECTOR_BACKEND", "opencv")

# ---------------------------------------------------------------------------
# Runtime behaviour
# ---------------------------------------------------------------------------

# How many frames to skip between attendance checks for the same known person
# while they remain continuously visible in the webcam feed. Reduces the
# number of CSV-dedup checks without missing entries.
LOG_COOLDOWN_FRAMES = 30
