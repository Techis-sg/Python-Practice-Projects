"""Face recognition: match faces in frames against known encodings, and run
the live webcam attendance loop.

This module depends on encoder.py (for the encodings dict), camera access via
OpenCV, and attendance_logger.py (to record first-seen-per-day entries). The
camera loop draws bounding boxes + name labels, logs attendance for known
faces, flags unknowns, and exits cleanly on 'q'.
"""

import logging
import time
from collections import defaultdict

import cv2
import face_recognition
import numpy as np

import attendance_logger
import config
from encoder import load_or_build_encodings

logger = logging.getLogger(__name__)


def _flatten_known(known_encodings: dict[str, list[list[float]]]) -> tuple[list, list[str]]:
    """Flatten a name -> [encodings] dict into parallel arrays.

    Args:
        known_encodings: dict of name -> list of 128-d encodings.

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


def _best_match(face_encoding, all_encodings, labels, tolerance: float) -> tuple[str, float]:
    """Return the closest known name and distance, or ("Unknown", distance).

    Args:
        face_encoding: 128-d encoding of the detected face.
        all_encodings: Flattened list of all known encodings.
        labels: Parallel list of names for all_encodings.
        tolerance: Maximum acceptable distance for a match.

    Returns:
        (name, distance): name is "Unknown" when nothing is within tolerance.
    """
    distances = face_recognition.face_distance(all_encodings, face_encoding)
    if len(distances) == 0:
        return "Unknown", float("inf")

    best_index = int(np.argmin(distances))
    best_distance = float(distances[best_index])
    name = labels[best_index] if best_distance <= tolerance else "Unknown"
    return name, best_distance


def recognize_from_frame(
    frame: np.ndarray,
    known_encodings: dict[str, list[list[float]]],
    tolerance: float = config.TOLERANCE,
) -> list[tuple[str, tuple[int, int, int, int], float]]:
    """Detect faces in a frame and match each against known encodings.

    Args:
        frame: BGR image array (OpenCV format) to analyse.
        known_encodings: dict of name -> list of encodings.
        tolerance: Distance threshold for a positive match.

    Returns:
        List of (name, (top, right, bottom, left), distance) tuples, one per
        detected face. `name` is "Unknown" when no known encoding matches.
    """
    # Convert BGR (OpenCV) -> RGB (face_recognition) once for the frame.
    rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)

    face_locations = face_recognition.face_locations(
        rgb, model=config.DETECTION_MODEL
    )
    if not face_locations:
        return []

    face_encodings = face_recognition.face_encodings(rgb, face_locations)
    all_encodings, labels = _flatten_known(known_encodings)

    results: list[tuple[str, tuple[int, int, int, int], float]] = []
    for encoding, location in zip(face_encodings, face_locations):
        name, distance = _best_match(encoding, all_encodings, labels, tolerance)
        results.append((name, location, distance))
    return results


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
    tolerance: float = config.TOLERANCE,
) -> None:
    """Open the webcam and run the live attendance-recognition loop.

    Matches are logged (deduplicated per day) for known faces. Press 'q' to
    exit. This is a blocking call that runs until the user quits.

    Args:
        known_encodings: dict of name -> list of encodings to recognize.
        camera_index: OpenCV camera device index.
        tolerance: Distance threshold for a positive match.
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
    tolerance: float = config.TOLERANCE,
    show: bool = True,
) -> list[tuple[str, tuple[int, int, int, int], float]]:
    """Recognize faces in a static image file (useful for testing).

    Args:
        image_path: Path to the image to analyse.
        known_encodings: dict of name -> list of encodings.
        tolerance: Distance threshold for a positive match.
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
