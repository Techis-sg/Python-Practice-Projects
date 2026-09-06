"""Face recognition: match faces in frames against known encodings, and run
the live webcam attendance loop.

This module depends on encoder.py (for the encodings dict), camera access via
OpenCV, and attendance_logger.py (to record first-seen-per-day entries). The
camera loop draws bounding boxes + name labels, logs attendance for known
faces, flags unknowns, and exits cleanly on 'q'.

DeepFace (ArcFace) replaces the former face_recognition backend. Return shape
is unchanged: list[(name, (top, right, bottom, left), distance)].
"""

import logging
from collections import defaultdict

import cv2
import numpy as np
from deepface import DeepFace

import attendance_logger
import config
from encoder import load_or_build_encodings

logger = logging.getLogger(__name__)


def _flatten_known(known_encodings: dict[str, list[list[float]]]) -> tuple[list, list[str]]:
    """Flatten a name -> [encodings] dict into parallel arrays.

    Args:
        known_encodings: dict of name -> list of 512-d encodings.

    Returns:
        (all_encodings, labels) where each encoding in all_encodings has a
        matching label in labels.
    """
    all_encodings: list[list[float]] = []
    labels: list[str] = []
    for name, encs in known_encodings.items():
        for enc in encs:
            all_encodings.append(enc)
            labels.append(name)
    return all_encodings, labels


def _best_match(face_encoding, all_encodings, labels, threshold: float) -> tuple[str, float]:
    """Return the closest known name and cosine distance, or ("Unknown", dist).

    Cosine distance = 1 - cosine_similarity. Both probe and known vectors are
    L2-normalised here for safety (encoder stores normalised vectors too).

    Args:
        face_encoding: Embedding of the detected face (unit-normalised).
        all_encodings: Flattened list of all known encodings.
        labels: Parallel list of names for all_encodings.
        threshold: Maximum acceptable cosine distance for a match.

    Returns:
        (name, distance): name is "Unknown" when nothing is within threshold.
    """
    if not all_encodings:
        return "Unknown", float("inf")

    probe = np.asarray(face_encoding, dtype=np.float64)
    probe_norm = np.linalg.norm(probe)
    if probe_norm == 0:
        return "Unknown", float("inf")
    probe = probe / probe_norm

    best_name = "Unknown"
    best_distance = float("inf")
    for enc, label in zip(all_encodings, labels):
        known = np.asarray(enc, dtype=np.float64)
        known_norm = np.linalg.norm(known)
        if known_norm == 0:
            continue
        cosine_sim = float(np.dot(probe, known / known_norm))
        distance = 1.0 - cosine_sim
        if distance < best_distance:
            best_distance = distance
            best_name = label

    name = best_name if best_distance <= threshold else "Unknown"
    return name, best_distance


def _area_to_box(area: dict) -> tuple[int, int, int, int]:
    """Convert a DeepFace facial_area dict to (top, right, bottom, left).

    Handles both x/y/w/h and left/top/right/bottom key conventions across
    detector backends.

    Args:
        area: Facial-area dict as returned by DeepFace.

    Returns:
        (top, right, bottom, left) pixel coordinates for cv2.rectangle.
    """
    x = area.get("x", area.get("left", 0))
    y = area.get("y", area.get("top", 0))
    w = area.get("w", area.get("width", 0))
    h = area.get("h", area.get("height", 0))
    return int(y), int(x + w), int(y + h), int(x)


def recognize_from_frame(
    frame: np.ndarray,
    known_encodings: dict[str, list[list[float]]],
    tolerance: float = config.MATCH_THRESHOLD,
) -> list[tuple[str, tuple[int, int, int, int], float]]:
    """Detect faces in a frame and match each against known encodings.

    Args:
        frame: BGR image array (OpenCV format) to analyse.
        known_encodings: dict of name -> list of encodings.
        tolerance: Cosine-distance threshold for a positive match.

    Returns:
        List of (name, (top, right, bottom, left), distance) tuples, one per
        detected face. `name` is "Unknown" when no known encoding matches.
    """
    try:
        results = DeepFace.represent(
            img_path=frame,  # BGR numpy array is equivalent to a file path
            model_name=config.MODEL_NAME,
            detector_backend=config.DETECTOR_BACKEND,
            enforce_detection=False,
            align=True,
            normalization="base",
            l2_normalize=True,
        )
    except Exception as exc:
        logger.warning("DeepFace.represent failed on frame: %s", exc)
        return []

    if not results:
        return []

    all_encodings, labels = _flatten_known(known_encodings)

    recognized: list[tuple[str, tuple[int, int, int, int], float]] = []
    for result in results:
        # DeepFace emits a confidence-0 phantom "face" for no-face frames
        # when enforce_detection=False; ignore it like the old no-face path.
        confidence = result.get("face_confidence")
        if confidence is None or confidence == 0:
            continue
        embedding = result.get("embedding")
        if embedding is None:
            continue

        name, distance = _best_match(embedding, all_encodings, labels, tolerance)
        location = _area_to_box(result.get("facial_area") or {})
        recognized.append((name, location, distance))
    return recognized


def _draw_box(frame: np.ndarray, location, name: str, distance: float) -> None:
    """Draw bounding box + name label on the frame in place.

    Args:
        frame: BGR image to draw on (mutated in place).
        location: (top, right, bottom, left) face coords.
        name: Recognized name or "Unknown".
        distance: Match distance (for the label suffix).
    """
    top, right, bottom, left = location
    color = (0, 255, 0) if name != "Unknown" else (0, 0, 255)

    cv2.rectangle(frame, (left, top), (right, bottom), color, 2)
    label = f"{name} ({distance:.2f})" if name != "Unknown" else f"{name}"
    cv2.rectangle(frame, (left, bottom - 25), (right, bottom), color, cv2.FILLED)
    cv2.putText(
        frame,
        label,
        (left + 6, bottom - 6),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.5,
        (0, 0, 0),
        1,
        cv2.LINE_AA,
    )


def run_camera_loop(
    known_encodings: dict[str, list[list[float]]],
    camera_index: int = config.CAMERA_INDEX,
    tolerance: float = config.MATCH_THRESHOLD,
) -> None:
    """Open the webcam and run the live attendance-recognition loop.

    Matches are logged (deduplicated per day) for known faces. Press 'q' to
    exit. This is a blocking call that runs until the user quits.

    Args:
        known_encodings: dict of name -> list of encodings to recognize.
        camera_index: OpenCV camera device index.
        tolerance: Cosine-distance threshold for a positive match.
    """
    # Cooldown map: name -> frame counter since last attendance attempt, used
    # to avoid hammering the CSV-logic every frame for a continuously visible
    # person.
    last_log_frame: defaultdict[str, int] = defaultdict(lambda: 0)

    cap = cv2.VideoCapture(camera_index)
    if not cap.isOpened():
        logger.error("Could not open camera index %d", camera_index)
        return

    logger.info("Camera opened. Press 'q' in the window to quit.")

    frame_count = 0
    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                logger.warning("Failed to read frame; continuing.")
                continue

            results = recognize_from_frame(frame, known_encodings, tolerance)

            for name, location, distance in results:
                _draw_box(frame, location, name, distance)

                # Only attempt to log known faces.
                if name == "Unknown":
                    continue

                # Respect the attendance-log cooldown for this person.
                if frame_count - last_log_frame[name] < config.LOG_COOLDOWN_FRAMES:
                    continue
                last_log_frame[name] = frame_count

                logged = attendance_logger.log_attendance(name)
                if logged:
                    logger.info("%s marked present", name)

            cv2.imshow("Face Attendance", frame)

            # Break out cleanly when the user presses 'q'.
            if cv2.waitKey(1) & 0xFF == ord("q"):
                logger.info("Quit requested; shutting down.")
                break

            frame_count += 1

    except KeyboardInterrupt:
        logger.info("Interrupted; shutting down.")
    finally:
        cap.release()
        cv2.destroyAllWindows()


def recognize_from_image(
    image_path: str,
    known_encodings: dict[str, list[list[float]]],
    tolerance: float = config.MATCH_THRESHOLD,
    show: bool = True,
) -> list[tuple[str, tuple[int, int, int, int], float]]:
    """Recognize faces in a static image file (useful for testing).

    Args:
        image_path: Path to the image to analyse.
        known_encodings: dict of name -> list of encodings.
        tolerance: Cosine-distance threshold for a positive match.
        show: If True, display the annotated image and wait for a key.

    Returns:
        List of (name, location, distance) tuples, as in recognize_from_frame.
    """
    frame = cv2.imread(image_path)
    if frame is None:
        logger.error("Could not read image %s", image_path)
        return []

    results = recognize_from_frame(frame, known_encodings, tolerance)
    for name, location, distance in results:
        _draw_box(frame, location, name, distance)

    if show:
        cv2.imshow("Recognition Result", frame)
        cv2.waitKey(0)
        cv2.destroyAllWindows()
    return results