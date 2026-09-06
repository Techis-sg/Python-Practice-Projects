"""Image pre-processing utilities shared by all defect detectors.

Defect detection generally happens on a grayscale version of the incoming
image, optionally blurred to suppress fine surface texture while retaining the
larger structures that indicate real defects. This module centralizes those
repeated steps.
"""

import logging

import cv2
import numpy as np

import config

logger = logging.getLogger(__name__)


def load_image(path: str | Path) -> np.ndarray | None:
    """Load an image from disk as a grayscale numpy array.

    Args:
        path: Path to the image file.

    Returns:
        Grayscale image array, or None if the file could not be read.
    """
    image = cv2.imread(str(path), cv2.IMREAD_GRAYSCALE)
    if image is None:
        logger.error("Could not read image: %s", path)
        return None
    return image


def preprocess(image: np.ndarray, blur_kernel: tuple[int, int] = config.BLUR_KERNEL) -> np.ndarray:
    """Convert to grayscale (if needed) and apply Gaussian blur.

    Args:
        image: Input image (BGR or grayscale).
        blur_kernel: (width, height) of the Gaussian kernel; both must be odd.

    Returns:
        Blurred grayscale image array.
    """
    if image.ndim == 3:
        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    else:
        gray = image
    return cv2.GaussianBlur(gray, blur_kernel, 0)


def threshold_mask(image: np.ndarray, threshold: int = config.SIMPLE_THRESHOLD) -> np.ndarray:
    """Binarize an image so bright (high intensity) regions stand out.

    A pixel is set to 255 when its value exceeds `threshold`. Used to isolate
    bright specks, scratches, or stains against a darker background.

    Args:
        image: Grayscale image array.
        threshold: Intensity cut-off (0-255).

    Returns:
        Binary mask (uint8, values 0 or 255).
    """
    _, mask = cv2.threshold(image, threshold, 255, cv2.THRESH_BINARY)
    return mask


def morph_close(mask: np.ndarray, kernel_size: int = config.MORPH_KERNEL) -> np.ndarray:
    """Close small holes/gaps in a binary mask using a rectangular kernel.

    This merges nearby defect fragments into a single connected region so the
    contour-analysis step sees cohesive defects rather than speckle.

    Args:
        mask: Binary mask (values 0 or 255).
        kernel_size: Side length of the structuring element (odd).

    Returns:
        Closed binary mask.
    """
    kernel = np.ones((kernel_size, kernel_size), np.uint8)
    return cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel)


def connected_components(mask: np.ndarray) -> tuple[int, np.ndarray, tuple, np.ndarray]:
    """Return connected-component statistics for a binary mask.

    Args:
        mask: Binary mask (values 0 or 255).

    Returns:
        (num_labels, labels, stats, centroids) as returned by cv2.connectedComponentsWithStats.
    """
    num_labels, labels, stats, centroids = cv2.connectedComponentsWithStats(
        mask, connectivity=8
    )
    return num_labels, labels, stats, centroids
