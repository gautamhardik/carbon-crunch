"""Decode untrusted image bytes safely and describe their quality."""

from __future__ import annotations

import io
import warnings
from typing import Any

import cv2
import numpy as np
from numpy.typing import NDArray
from PIL import Image, ImageOps

from receipt_reader.config import Settings
from receipt_reader.errors import ImageTooLargeError, InvalidImageError
from receipt_reader.schema import ImageQuality

FORMATS = ("JPEG", "PNG", "WEBP", "BMP", "TIFF")
EXTENSIONS = frozenset({".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tif", ".tiff"})
MIN_SIDE = 32
#: Longer strips than this are not receipts, and recognition needs far more memory for them.
MAX_ASPECT = 20

BgrImage = NDArray[np.uint8]


def decode_image(data: bytes, settings: Settings) -> BgrImage:
    """Decode to BGR with the camera orientation applied.

    The declared size is checked before any pixel data is decompressed, so a small file that
    expands to a huge bitmap is refused cheaply.
    """
    if not data:
        raise InvalidImageError("the file is empty")
    if len(data) > settings.max_image_bytes:
        raise ImageTooLargeError(f"the file is larger than {settings.max_image_bytes} bytes")
    try:
        with warnings.catch_warnings():
            # Pillow warns about large images and damaged camera data; both are handled below.
            warnings.simplefilter("ignore")
            with Image.open(io.BytesIO(data), formats=FORMATS) as image:
                width, height = image.size
                if width * height > settings.max_image_pixels:
                    raise ImageTooLargeError(f"{width}x{height} exceeds {settings.max_image_pixels} pixels")
                if min(width, height) < MIN_SIDE:
                    raise InvalidImageError(f"{width}x{height} is too small to hold a receipt")
                if max(width, height) > MAX_ASPECT * min(width, height):
                    raise InvalidImageError(f"{width}x{height} is too narrow to be a receipt")
                image.load()
                try:
                    upright = ImageOps.exif_transpose(image)
                except Exception:  # damaged camera data; the picture itself is still usable
                    upright = image
                if upright.mode in ("RGBA", "LA", "PA") or "transparency" in upright.info:
                    # Transparent areas would otherwise turn black and hide dark text.
                    rgba = upright.convert("RGBA")
                    paper = Image.new("RGBA", rgba.size, "white")
                    upright = Image.alpha_composite(paper, rgba)
                rgb: NDArray[Any] = np.asarray(upright.convert("RGB"), dtype=np.uint8)
    except InvalidImageError:
        raise
    except Image.DecompressionBombError as exc:
        raise ImageTooLargeError("the image has too many pixels") from exc
    except Exception as exc:
        # Decoders raise many exception types on malformed files (struct.error, TypeError, ...).
        raise InvalidImageError("not a readable JPEG, PNG, WebP, BMP or TIFF image") from exc
    return np.ascontiguousarray(rgb[:, :, ::-1])


def measure_quality(image: BgrImage) -> ImageQuality:
    """Describe sharpness and contrast. The result never alters the image or the review gate.

    Contrast is the gap between the darkest and lightest one percent of pixels. Overall standard
    deviation is misleading here: a clean scan is mostly white paper and scores low on it.
    """
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    sharpness = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    low, high = (float(v) for v in np.percentile(gray, (1, 99)))
    contrast = high - low
    if sharpness < 50 or contrast < 60:
        quality_class = "POOR"
    elif sharpness < 150 or contrast < 110:
        quality_class = "DEGRADED"
    else:
        quality_class = "GOOD"
    return ImageQuality(
        width=int(image.shape[1]),
        height=int(image.shape[0]),
        sharpness=round(sharpness, 2),
        contrast=round(contrast, 2),
        brightness=round(float(gray.mean()), 2),
        quality_class=quality_class,
    )
