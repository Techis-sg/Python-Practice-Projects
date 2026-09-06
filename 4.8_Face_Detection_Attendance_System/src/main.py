"""CLI entrypoint for the face-based attendance system.

Usage examples (run from the project root, inside the virtual env):

    python src/main.py register --name "Alice"
    python src/main.py run
    python src/main.py report
    python src/main.py report --date 2026-09-06
    python src/main.py test --image path/to/test.jpg

Subcommands:
    register : capture a reference photo and save it as a known face.
    run      : start the live webcam recognition + attendance loop.
    report   : print attendance records (optionally for a specific date).
    test     : recognize faces in a static image (no camera required).
"""

import argparse
import logging
import sys
from pathlib import Path

import config
from attendance_logger import log_attendance, report_attendance
from encoder import load_or_build_encodings
from recognizer import recognize_from_image, run_camera_loop


def setup_logging(verbose: bool) -> None:
    """Configure logging for CLI use.

    Args:
        verbose: If True, set level to DEBUG; otherwise INFO.
    """
    level = logging.DEBUG if verbose else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(asctime)s %(levelname)-7s %(name)s: %(message)s",
        datefmt="%H:%M:%S",
    )


def cmd_register(args: argparse.Namespace) -> int:
    """Capture a reference photo and save it under a person's name.

    Args:
        args: argparse namespace with `.name`.

    Returns:
        Exit code (0 = success).
    """
    import cv2
    from deepface import DeepFace

    name = args.name.strip().replace(" ", "_")
    if not name:
        logging.getLogger(__name__).error("Name cannot be empty.")
        return 1

    known_dir = Path(config.KNOWN_FACES_DIR)
    known_dir.mkdir(parents=True, exist_ok=True)
    out_path = known_dir / f"{name}.jpg"

    # Prompt user, then count down from the webcam for the capture.
    print(f"Look at the camera. Capturing photo for '{name}' in 3 seconds...")
    cap = cv2.VideoCapture(args.camera)
    if not cap.isOpened():
        logging.getLogger(__name__).error("Could not open camera %d", args.camera)
        return 1

    import time

    time.sleep(3)
    ok, frame = cap.read()
    cap.release()
    cv2.destroyAllWindows()
    if not ok:
        logging.getLogger(__name__).error("Failed to capture a frame.")
        return 1

    # Sanity-check the frame actually contains exactly one face.
    try:
        detected = DeepFace.represent(
            img_path=frame,
            model_name=config.MODEL_NAME,
            detector_backend=config.DETECTOR_BACKEND,
            enforce_detection=True,
            align=True,
            normalization="base",
            l2_normalize=True,
        )
    except ValueError:
        detected = []
    if len(detected) != 1:
        logging.getLogger(__name__).error(
            "Captured frame has %d faces; need exactly one.", len(detected)
        )
        return 1

    cv2.imwrite(str(out_path), frame)
    # Force a rebuild so the new reference is used immediately.
    load_or_build_encodings(force_rebuild=True)
    print(f"Registered '{name}' -> {out_path}")
    return 0


def cmd_run(args: argparse.Namespace) -> int:
    """Load encodings and start the live attendance loop.

    Args:
        args: argparse namespace (unused here beyond config).

    Returns:
        Exit code (0 = clean return).
    """
    logger = logging.getLogger("register")
    encodings = load_or_build_encodings(force_rebuild=args.rebuild)
    if not encodings:
        logger.error(
            "No known faces available. Register someone first: "
            "python src/main.py register --name <name>"
        )
        return 1
    run_camera_loop(encodings, camera_index=args.camera, tolerance=config.MATCH_THRESHOLD)
    return 0


def cmd_report(args: argparse.Namespace) -> int:
    """Print attendance records for today (or a given date).

    Args:
        args: argparse namespace with `.date`.

    Returns:
        Exit code (0 = success).
    """
    print(report_attendance(args.date))
    return 0


def cmd_test(args: argparse.Namespace) -> int:
    """Recognize faces in a static image (no camera). Useful for testing.

    Args:
        args: argparse namespace with `.image`.

    Returns:
        Exit code (0 = success).
    """
    encodings = load_or_build_encodings(force_rebuild=args.rebuild)
    if not encodings:
        logging.getLogger(__name__).error("No known faces available to match against.")
        return 1
    results = recognize_from_image(args.image, encodings, show=not args.no_show)
    for name, location, distance in results:
        print(f"{name:<15} box={location} distance={distance:.3f}")
    if not results:
        print("No faces detected in the image.")
    return 0


def build_parser() -> argparse.ArgumentParser:
    """Construct the top-level argument parser with subcommands.

    Returns:
        Configured argparse.ArgumentParser.
    """
    parser = argparse.ArgumentParser(
        prog="face_attendance",
        description="Face-based attendance system (register, run, report, test).",
    )
    parser.add_argument(
        "--verbose", action="store_true", help="Enable debug logging."
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_register = sub.add_parser("register", help="Register a new known face.")
    p_register.add_argument(
        "--name", required=True, help="Person's name (used as the reference file name)."
    )
    p_register.add_argument(
        "--camera", type=int, default=config.CAMERA_INDEX, help="Camera index."
    )
    p_register.set_defaults(func=cmd_register)

    p_run = sub.add_parser("run", help="Run the live attendance recognition loop.")
    p_run.add_argument("--camera", type=int, default=config.CAMERA_INDEX, help="Camera index.")
    p_run.add_argument(
        "--rebuild", action="store_true", help="Force-rebuild encodings before running."
    )
    p_run.set_defaults(func=cmd_run)

    p_report = sub.add_parser("report", help="Print attendance records.")
    p_report.add_argument("--date", default=None, help="ISO date (YYYY-MM-DD) to filter.")
    p_report.set_defaults(func=cmd_report)

    p_test = sub.add_parser("test", help="Recognize faces in a static image.")
    p_test.add_argument("--image", required=True, help="Path to the test image.")
    p_test.add_argument("--rebuild", action="store_true", help="Force-rebuild encodings.")
    p_test.add_argument(
        "--no-show", action="store_true", help="Do not display the annotated image."
    )
    p_test.set_defaults(func=cmd_test)

    return parser


def main(argv: list[str] | None = None) -> int:
    """Program entry point: parse args, set up logging, dispatch subcommand.

    Args:
        argv: Optional argument list (defaults to sys.argv[1:]).

    Returns:
        Exit code.
    """
    parser = build_parser()
    args = parser.parse_args(argv)
    setup_logging(args.verbose)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
