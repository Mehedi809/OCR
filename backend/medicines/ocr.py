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


def _remove_table_lines(gray: np.ndarray) -> np.ndarray:
    """Erase table borders. Printed prescriptions often list medicines in a grid, and the ruled
    lines make Tesseract skip whole rows. Long horizontal/vertical strokes are painted over with
    the page colour; a stroke must span roughly a twelfth of the page, so letters are never touched."""
    h, w = gray.shape
    ink = cv2.adaptiveThreshold(gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY_INV, 31, 15)
    horizontal = cv2.morphologyEx(ink, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (max(60, w // 12), 1)))
    vertical = cv2.morphologyEx(ink, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (1, max(60, h // 12))))
    lines = cv2.dilate(cv2.bitwise_or(horizontal, vertical), np.ones((3, 3), np.uint8))
    cleaned = gray.copy()
    cleaned[lines > 0] = int(np.percentile(gray, 90))  # the page background
    return cleaned


def _variants(img: Image.Image) -> list[np.ndarray]:
    gray = cv2.cvtColor(np.array(img), cv2.COLOR_RGB2GRAY)
    longest = max(gray.shape)
    if longest < MIN_SIDE:
        f = MIN_SIDE / longest
        gray = cv2.resize(gray, None, fx=f, fy=f, interpolation=cv2.INTER_CUBIC)
    gray = _remove_table_lines(gray)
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
