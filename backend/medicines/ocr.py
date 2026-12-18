"""Read text from a prescription photo with Tesseract (free, runs on the server itself)."""
import threading

import cv2
import numpy as np
import pytesseract
from django.conf import settings
from PIL import Image, ImageOps, UnidentifiedImageError

MAX_PIXELS = 50_000_000
MAX_SIDE = 2400
MIN_SIDE = 1600

_slots = threading.BoundedSemaphore(settings.OCR_CONCURRENCY)


class ImageError(Exception):
    """The upload is not a usable image."""


class OCRUnavailable(Exception):
    """Tesseract is not installed or failed."""


def open_image(fileobj) -> Image.Image:
    try:
        img = Image.open(fileobj)
        if img.width * img.height > MAX_PIXELS:
            raise ImageError("Image is too large.")
        img.load()
    except ImageError:
        raise
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError, ValueError):
        raise ImageError("This file is not a readable image.") from None
    img = ImageOps.exif_transpose(img)  # phone photos carry their rotation in EXIF
    if img.mode in ("RGBA", "LA", "P"):
        img = img.convert("RGBA")
        bg = Image.new("RGBA", img.size, (255, 255, 255, 255))
        img = Image.alpha_composite(bg, img)
    img = img.convert("RGB")
    longest = max(img.size)
    if longest > MAX_SIDE:
        f = MAX_SIDE / longest
        img = img.resize((round(img.width * f), round(img.height * f)), Image.LANCZOS)
    return img


def _variants(img: Image.Image) -> list[np.ndarray]:
    gray = cv2.cvtColor(np.array(img), cv2.COLOR_RGB2GRAY)
    longest = max(gray.shape)
    if longest < MIN_SIDE:
        f = MIN_SIDE / longest
        gray = cv2.resize(gray, None, fx=f, fy=f, interpolation=cv2.INTER_CUBIC)
    thresholded = cv2.adaptiveThreshold(
        cv2.medianBlur(gray, 3), 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 31, 15
    )
    # Two readings of the same photo: cleaned-up black/white, and plain grayscale. Their union
    # catches lines that either one alone would miss (shadows vs. faint ink).
    return [thresholded, gray]


def read_lines(img: Image.Image) -> list[str]:
    lines: list[str] = []
    seen: set[str] = set()
    try:
        with _slots:
            for arr in _variants(img):
                text = pytesseract.image_to_string(arr, lang="eng", config="--psm 6", timeout=40)
                for ln in text.splitlines():
                    ln = " ".join(ln.split())
                    if ln and ln.lower() not in seen:
                        seen.add(ln.lower())
                        lines.append(ln)
    except pytesseract.TesseractNotFoundError:
        raise OCRUnavailable("Tesseract is not installed on the server.") from None
    except (RuntimeError, pytesseract.TesseractError) as e:
        raise OCRUnavailable(f"OCR failed: {e}") from None
    return lines
