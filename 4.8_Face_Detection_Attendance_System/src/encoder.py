"""Face encoding: builds and caches face encodings from reference photos.

Faces are encoded using DeepFace (default ArcFace model with the specified
detector backend). Encodings are persisted to a pickle cache so they are
computed once and reused on subsequent runs; the cache is invalidated
automatically when the known_faces directory changes, or when the embedding
dimensionality is incompatible with the current model.
"""

import logging
import pickle
from pathlib import Path

import numpy as np
from deepface import DeepFace

import config

logger = logging.getLogger(__name__)

# Supported image file extensions.
IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}

# Known embedding dimensions per DeepFace model. Used to invalidate a stale
# cache when the model changes (e.g. ArcFace 512-d vs Facenet 128-d).
_EMBEDDING_DIMS: dict[str, int] = {
    "ArcFace": 512,
    "VGG-Face": 2622,
    "Facenet": 128,
    "Facenet512": 512,
    "OpenFace": 128,
    "DeepFace": 4096,
    "DeepID": 160,
    "SFace": 128,
    "GhostFaceNet": 512,
}


def image_files_in_dir(directory: Path) -> list[Path]:
    """Return a sorted list of supported image paths inside a directory.

    Args:
        directory: Path to scan for images.

    Returns:
        Sorted list of Path objects whose suffix is a supported image type.
    """
    if not directory.is_dir():
        return []
    return sorted(p for p in directory.iterdir() if p.suffix.lower() in IMAGE_EXTS)


def build_known_encodings(known_faces_dir: Path) -> dict[str, list[list[float]]]:
    """Compute face encodings for every reference image in a directory.

    Each image filename (without extension) is treated as the person's name.
    Images containing exactly one face are used; images with zero or multiple
    faces are skipped and logged so the user can fix bad reference photos.

    Args:
        known_faces_dir: Directory holding one reference image per person.

    Returns:
        dict mapping person name -> list of encodings (one per usable image
        for that name, allowing multiple reference photos per person).
    """
    encodings: dict[str, list[list[float]]] = {}

    for image_path in image_files_in_dir(known_faces_dir):
        name = image_path.stem

        # DeepFace.represent raises ValueError when no face is detected and
        # enforce_detection=True.  A multi-face result is a list with length
        # > 1 — we skip those the same way face_recognition did.
        try:
            results = DeepFace.represent(
                img_path=str(image_path),
                model_name=config.MODEL_NAME,
                detector_backend=config.DETECTOR_BACKEND,
                enforce_detection=True,
                align=True,
                normalization="base",
                l2_normalize=True,
            )
        except ValueError:
            logger.warning("Skipping %s: no face detected", image_path.name)
            continue
        except Exception as exc:
            logger.warning("Skipping %s: encoding failed: %s", image_path.name, exc)
            continue

        if len(results) == 0:
            logger.warning("Skipping %s: no face detected", image_path.name)
            continue
        if len(results) > 1:
            logger.warning(
                "Skipping %s: %d faces detected (need exactly one)",
                image_path.name,
                len(results),
            )
            continue

        embedding = np.asarray(results[0]["embedding"], dtype=np.float64).tolist()
        encodings.setdefault(name, []).append(embedding)
        logger.info("Encoded %s from %s", name, image_path.name)

    if not encodings:
        logger.warning(
            "No valid encodings produced; add reference images to %s",
            known_faces_dir,
        )
    return encodings


def _cache_is_fresh(known_faces_dir: Path, cache_path: Path) -> bool:
    """Return True if the cache is newer than every image in known_faces_dir.

    Uses directory/image mtimes as a cheap staleness check.

    Args:
        known_faces_dir: Directory containing reference images.
        cache_path: Path to the pickle cache file.

    Returns:
        True if the cache can be trusted, False if it must be rebuilt.
    """
    if not cache_path.exists():
        return False
    cache_mtime = cache_path.stat().st_mtime

    newest_source = 0.0
    for p in image_files_in_dir(known_faces_dir):
        newest_source = max(newest_source, p.stat().st_mtime)

    # Also treat a brand-new directory (no images yet) as stale.
    if newest_source == 0.0:
        return False
    return cache_mtime >= newest_source


def _cache_dim_matches(encodings: dict[str, list[list[float]]]) -> bool:
    """Return True if every cached vector dimension matches the current model.

    Args:
        encodings: Loaded cache content (dict of name -> list of vectors).

    Returns:
        True if the expected embedding dimension matches every stored vector,
        or if the model name is not in the lookup table (can't validate).
    """
    expected = _EMBEDDING_DIMS.get(config.MODEL_NAME)
    if expected is None:
        logger.warning(
            "Cannot validate cache dimension for model %s; trusting cache",
            config.MODEL_NAME,
        )
        return True
    for name, vecs in encodings.items():
        for v in vecs:
            if len(v) != expected:
                return False
    return True


def _save_cache(encodings: dict[str, list[list[float]]], cache_path: Path) -> None:
    """Persist encodings to disk as pickle.

    Args:
        encodings: dict of name -> encodings to save.
        cache_path: Destination file path.
    """
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    with cache_path.open("wb") as fh:
        pickle.dump(encodings, fh)
    logger.info("Saved %d encodings to %s", len(encodings), cache_path)


def _load_cache(cache_path: Path) -> dict[str, list[list[float]]]:
    """Load encodings from a pickle file.

    Args:
        cache_path: Path to the pickle cache file.

    Returns:
        dict of name -> encodings. Raises on corrupt cache.
    """
    with cache_path.open("rb") as fh:
        return pickle.load(fh)


def load_or_build_encodings(
    known_faces_dir: Path | None = None,
    cache_path: Path | None = None,
    force_rebuild: bool = False,
) -> dict[str, list[list[float]]]:
    """Return known-face encodings from cache, rebuilding if stale/missing.

    The cache is also invalidated when its embedding vectors do not match the
    current model's expected dimension (e.g. switching from face_recognition
    128-d to ArcFace 512-d).

    Args:
        known_faces_dir: Override the known-faces directory (defaults to
            config.KNOWN_FACES_DIR).
        cache_path: Override the cache path (defaults to config).
        force_rebuild: If True, ignore the cache and always recompute.

    Returns:
        dict mapping person name -> list of face encodings.
    """
    known_faces_dir = known_faces_dir or config.KNOWN_FACES_DIR
    cache_path = cache_path or config.ENCODINGS_CACHE_PATH

    if not force_rebuild and _cache_is_fresh(known_faces_dir, cache_path):
        try:
            encodings = _load_cache(cache_path)
            if _cache_dim_matches(encodings):
                logger.info("Loaded %d encodings from cache", len(encodings))
                return encodings
            logger.warning(
                "Cache embedding dimension mismatch for model %s; rebuilding",
                config.MODEL_NAME,
            )
        except Exception:
            logger.warning("Cache unreadable, rebuilding encodings", exc_info=True)

    encodings = build_known_encodings(known_faces_dir)
    if encodings:
        _save_cache(encodings, cache_path)
    else:
        logger.warning("Encodings empty; not writing cache file.")
    return encodings
