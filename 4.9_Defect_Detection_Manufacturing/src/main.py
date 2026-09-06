"""Command-line interface for the manufacturing defect-detection system.

Subcommands:
    inspect   : inspect a single image, print and (optionally) annotate defects.
    batch     : inspect every image in a directory, write a CSV report.
    demo      : generate synthetic sample defect images and inspect them.

Run `python src/main.py <subcommand> --help` for per-command options.
"""

import argparse
import logging
import sys
from pathlib import Path

import config
from annotate import annotate, print_result, write_report
from defects import InspectionResult, run_inspection
from preprocessing import load_image


def setup_logging(verbose: bool) -> None:
    """Configure CLI logging.

    Args:
        verbose: If True, log at DEBUG level; otherwise INFO.
    """
    logging.basicConfig(
        level=logging.DEBUG if verbose else logging.INFO,
        format="%(asctime)s %(levelname)-7s %(name)s: %(message)s",
        datefmt="%H:%M:%S",
    )


def cmd_inspect(args: argparse.Namespace) -> int:
    """Inspect a single image.

    Args:
        args: argparse namespace with `.image` and `.no_annotate`.

    Returns:
        Exit code (0 = clean).
    """
    result = run_inspection(args.image)
    print_result(result)
    if result.defects and not args.no_annotate:
        annotate(args.image, result)
    return 0


def cmd_batch(args: argparse.Namespace) -> int:
    """Inspect every image in a directory.

    Args:
        args: argparse namespace with `.dir`, `.no_annotate`, `.report`.

    Returns:
        Exit code (0 = clean).
    """
    directory = Path(args.dir)
    if not directory.is_dir():
        logging.getLogger(__name__).error("Not a directory: %s", directory)
        return 1

    exts = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}
    images = sorted(p for p in directory.iterdir() if p.suffix.lower() in exts)
    if not images:
        logging.getLogger(__name__).warning("No images found in %s", directory)
        return 0

    results: list[InspectionResult] = []
    for image_path in images:
        result = run_inspection(str(image_path))
        print_result(result)
        if result.defects and not args.no_annotate:
            annotate(str(image_path), result)
        results.append(result)

    write_report(results, Path(args.report))
    fails = sum(1 for r in results if not r.ok)
    print(f"\nSummary: {len(results) - fails}/{len(results)} images OK. Report -> {args.report}")
    return 0


def cmd_demo(args: argparse.Namespace) -> int:
    """Generate a synthetic sample image and run inspection on it.

    Creates data/samples/demo_defect.png with a simulated bright scratch, a
    dark stain, and a speck, then inspects it so users can see the pipeline
    without real manufacturing imagery.

    Args:
        args: argparse namespace (unused, kept for symmetric CLI).

    Returns:
        Exit code (0 = clean).
    """
    import cv2
    import numpy as np

    config.SAMPLES_DIR.mkdir(parents=True, exist_ok=True)
    # Dark uniform surface so bright anomalies (scratch/specks/stain) stand out
    # above the brightness-threshold detectors while the background does not.
    canvas = np.full((300, 400, 3), 40, np.uint8)

    # A bright horizontal scratch across the middle.
    cv2.line(canvas, (60, 100), (320, 110), (255, 255, 255), 3)
    # A large bright stain blob (bright defect a few percent of image width).
    cv2.circle(canvas, (280, 240), 28, (255, 255, 255), -1)
    # A couple of small bright specks.
    cv2.circle(canvas, (80, 240), 8, (255, 255, 255), -1)
    cv2.circle(canvas, (100, 60), 6, (255, 255, 255), -1)

    target = config.SAMPLES_DIR / "demo_defect.png"
    cv2.imwrite(str(target), canvas)
    print(f"Wrote synthetic sample: {target}")

    result = run_inspection(str(target))
    print_result(result)
    if result.defects:
        annotate(str(target), result)
    return 0


def build_parser() -> argparse.ArgumentParser:
    """Construct the top-level argument parser.

    Returns:
        Configured argparse.ArgumentParser.
    """
    parser = argparse.ArgumentParser(
        prog="defect_detector",
        description="Manufacturing surface defect detection (scratches, cracks, stains).",
    )
    parser.add_argument("--verbose", action="store_true", help="Debug logging.")
    sub = parser.add_subparsers(dest="command", required=True)

    p_inspect = sub.add_parser("inspect", help="Inspect a single image.")
    p_inspect.add_argument("image", help="Path to the image.")
    p_inspect.add_argument("--no-annotate", action="store_true",
                           help="Do not write an annotated copy.")
    p_inspect.set_defaults(func=cmd_inspect)

    p_batch = sub.add_parser("batch", help="Inspect every image in a directory.")
    p_batch.add_argument("dir", help="Directory of images.")
    p_batch.add_argument("--no-annotate", action="store_true",
                         help="Do not write annotated copies.")
    p_batch.add_argument("--report", default=str(config.REPORT_FILE),
                         help="Output CSV report path.")
    p_batch.set_defaults(func=cmd_batch)

    p_demo = sub.add_parser("demo", help="Generate + inspect a synthetic sample.")
    p_demo.set_defaults(func=cmd_demo)

    return parser


def main(argv: list[str] | None = None) -> int:
    """Program entry point.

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
