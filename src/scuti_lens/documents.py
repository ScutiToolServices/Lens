"""Blocking document checks and page rendering (callers use ``asyncio.to_thread``).

PDFs use ``pypdfium2``. pdfium is not thread-safe, so every pdfium call runs under the
one module-level lock. Nothing here touches the event loop.
"""

from __future__ import annotations

import io
import math
import threading
from contextlib import closing
from typing import Literal

from PIL import Image, ImageOps

from .errors import EngineFailed, FileRejected

ImageType = Literal["pdf", "png", "jpeg", "webp"]

# pdfium is not thread-safe: one lock around every pdfium call.
_pdfium_lock = threading.Lock()


def sniff(data: bytes) -> ImageType:
    """Return ``"pdf" | "png" | "jpeg" | "webp"`` from the magic bytes, else ``FileRejected``."""
    if data.startswith(b"%PDF"):
        return "pdf"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if data.startswith(b"\xff\xd8\xff"):
        return "jpeg"
    if data.startswith(b"RIFF") and data[8:12] == b"WEBP":
        return "webp"
    raise FileRejected("Send a PDF, PNG, JPEG or WebP image")


def _check_image(image: Image.Image, max_pixels: int) -> None:
    if image.width * image.height > max_pixels:
        raise FileRejected("The image is too large")
    if getattr(image, "n_frames", 1) != 1:
        raise FileRejected("Send one static PNG, JPEG or WebP image")


def page_count(data: bytes, *, max_pages: int, max_pixels: int) -> int:
    """Validate the whole file and return its page count (an image counts as 1).

    Rejects animated images, images over ``max_pixels`` (checked before pixels are decoded),
    unreadable or password-protected PDFs and PDFs over ``max_pages``.
    """
    kind = sniff(data)
    if kind != "pdf":
        try:
            with Image.open(io.BytesIO(data), formats=["PNG", "JPEG", "WEBP"]) as image:
                _check_image(image, max_pixels)
                image.load()
        except (OSError, ValueError, Image.DecompressionBombError) as exc:
            raise FileRejected("Send a valid PNG, JPEG or WebP image") from exc
        if max_pages < 1:
            raise FileRejected("The file has too many pages")
        return 1

    try:
        import pypdfium2 as pdfium
    except ImportError as exc:
        raise EngineFailed("Install pypdfium2 to read PDFs.") from exc
    with _pdfium_lock:
        try:
            with closing(pdfium.PdfDocument(data)) as document:
                count = len(document)
                if count <= 0:
                    raise FileRejected("The PDF has no pages")
                if count > max_pages:
                    raise FileRejected(f"The PDF has more than {max_pages} pages")
                for index in range(count):
                    with closing(document[index]) as page:
                        _pdf_size(page)
                return count
        except FileRejected:
            raise
        except Exception as exc:
            raise FileRejected("Send a readable, unprotected PDF") from exc


def _pdf_size(page) -> tuple[float, float]:
    width, height = page.get_size()
    if not all(math.isfinite(size) and size > 0 for size in (width, height)):
        raise FileRejected("The PDF has an invalid page size")
    return width, height


def render_page(data: bytes, number: int, *, dpi: int, max_pixels: int) -> bytes:
    """Return page *number* (1-based) as PNG bytes.

    For images EXIF rotation is applied, so region coordinates are in displayed pixels. A PDF page
    that would exceed ``max_pixels`` is rendered at a lower DPI instead of being rejected.
    """
    kind = sniff(data)
    if kind != "pdf":
        if number != 1:
            raise FileRejected("The page is out of range")
        try:
            with Image.open(io.BytesIO(data), formats=["PNG", "JPEG", "WEBP"]) as image:
                _check_image(image, max_pixels)
                with ImageOps.exif_transpose(image) as oriented:
                    if oriented.mode not in {"1", "L", "LA", "I", "I;16", "P", "RGB", "RGBA"}:
                        with oriented.convert("RGB") as rgb:
                            return _png_bytes(rgb)
                    return _png_bytes(oriented)
        except (OSError, ValueError, Image.DecompressionBombError) as exc:
            raise FileRejected("Send a valid PNG, JPEG or WebP image") from exc

    try:
        import pypdfium2 as pdfium
    except ImportError as exc:
        raise EngineFailed("Install pypdfium2 to render PDFs.") from exc
    with _pdfium_lock:
        try:
            with closing(pdfium.PdfDocument(data)) as document:
                if not 1 <= number <= len(document):
                    raise FileRejected("The page is out of range")
                with closing(document[number - 1]) as page:
                    width, height = _pdf_size(page)
                    scale = dpi / 72.0
                    if not math.isfinite(scale) or scale <= 0 or max_pixels < 1:
                        raise FileRejected("Invalid PDF rendering limits")
                    # PDFium rounds each pixel dimension up. Check before allocating.
                    while math.ceil(width * scale) * math.ceil(height * scale) > max_pixels:
                        scale *= 0.5
                    with closing(page.render(scale=scale)) as bitmap:
                        with bitmap.to_pil() as image:
                            return _png_bytes(image)
        except FileRejected:
            raise
        except Exception as exc:
            raise EngineFailed("The PDF page could not be rendered.") from exc


def _png_bytes(image: Image.Image) -> bytes:
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def fit_image(png: bytes, limit: int = 10 * 1024 * 1024) -> bytes:
    """Return *png* unchanged when small enough, else a JPEG re-encode under *limit*.

    Raises ``FileRejected`` when it cannot fit.
    """
    if len(png) <= limit:
        return png
    try:
        with Image.open(io.BytesIO(png), formats=["PNG"]) as image:
            image.load()
            quality = 90
            while quality > 10:
                buffer = io.BytesIO()
                image.convert("RGB").save(buffer, format="JPEG", quality=quality)
                if len(buffer.getvalue()) <= limit:
                    return buffer.getvalue()
                quality -= 10
    except (OSError, ValueError) as exc:
        raise FileRejected("Send a valid image") from exc
    raise FileRejected("The image is too large to process")
