"""Lens: OCR on images and PDFs through one connector."""

from __future__ import annotations

import asyncio
import io
from collections.abc import AsyncIterator
from contextlib import aclosing
from pathlib import Path

from PIL import Image, ImageOps

from .connectors import OcrConnector, PaddleConnector
from .documents import fit_image, page_count, render_page, sniff
from .errors import EngineFailed, FileRejected
from .models import Page, PageText, Reading, Region


class Lens:
    """OCR on images and PDFs through one connector.

    Defaults use the built-in PaddleOCR model in ``models_dir``. Blocking document
    work runs off the event loop; pdfium calls are serialized by the lock in
    :mod:`scuti_lens.documents`. At most ``max_concurrent`` recognitions run at a
    time, shared by every call on this :class:`Lens`.
    """

    def __init__(
        self,
        connector: OcrConnector | None = None,
        *,
        models_dir: str = "models",
        max_bytes: int = 20 * 1024 * 1024,
        max_pages: int = 30,
        max_pixels: int = 16_000_000,
        dpi: int = 200,
        max_regions: int = 32,
        max_result_chars: int = 250_000,
        timeout_s: float = 110,
        max_concurrent: int = 1,
    ) -> None:
        self._connector = connector if connector is not None else PaddleConnector(models_dir)
        self._max_bytes = max_bytes
        self._max_pages = max_pages
        self._max_pixels = max_pixels
        self._dpi = dpi
        self._max_regions = max_regions
        self._max_result_chars = max_result_chars
        self._timeout_s = timeout_s
        self._slots = asyncio.Semaphore(max_concurrent)

    async def _read_source(self, source) -> bytes:
        if isinstance(source, (bytes, bytearray, memoryview)):
            size = source.nbytes if isinstance(source, memoryview) else len(source)
            if size > self._max_bytes:
                raise FileRejected("The file is too large")
            return bytes(source)
        return await asyncio.to_thread(self._read_path, source)

    def _read_path(self, source) -> bytes:
        try:
            with Path(source).open("rb") as file:
                data = file.read(self._max_bytes + 1)
        except (OSError, ValueError, TypeError) as error:
            raise FileRejected("The file could not be read") from error
        if len(data) > self._max_bytes:
            raise FileRejected("The file is too large")
        return data

    async def inspect(self, source) -> int:
        """Return the page count of *source*, validating the file."""
        data = await self._read_source(source)
        return await asyncio.to_thread(
            page_count, data, max_pages=self._max_pages, max_pixels=self._max_pixels
        )

    def stream(self, source, *, pages=None, regions=None, preprocess=False) -> AsyncIterator[Page]:
        """Yield one :class:`Page` at a time for *source* (bytes or a path)."""
        return self._stream(source, pages=pages, regions=regions, preprocess=preprocess)

    async def _stream(self, source, pages, regions, preprocess):
        deadline = asyncio.get_running_loop().time() + self._timeout_s
        try:
            async with asyncio.timeout_at(deadline):
                data = await self._read_source(source)
                total = await self.inspect(data)
            async with aclosing(self._stream_from_data(data, total, pages, regions, preprocess, deadline)) as results:
                async for page in results:
                    yield page
        except TimeoutError as error:
            raise EngineFailed("The OCR deadline passed.") from error

    async def _prepare(self, data, total, pages, regions):
        """Validate selection against an already inspected document, without doing OCR."""
        kind = sniff(data)
        page_numbers = self._resolve_pages(pages, total)
        self._validate_regions(kind, regions)
        if regions:
            width, height = await asyncio.to_thread(self._image_size, data)
            if any(box[2] > width or box[3] > height for box in regions):
                raise FileRejected("A region is outside the image")
        return kind, page_numbers

    async def _stream_from_data(self, data, total, pages, regions, preprocess, deadline):
        async with asyncio.timeout_at(deadline):
            kind, page_numbers = await self._prepare(data, total, pages, regions)
        chars = 0
        for index, number in enumerate(page_numbers):
            # Leave the timeout scope before yielding to the caller.
            async with asyncio.timeout_at(deadline):
                png = await asyncio.to_thread(
                    render_page, data, number, dpi=self._dpi, max_pixels=self._max_pixels
                )
                page = await self._recognize_page(kind, png, number, regions, preprocess)
            chars += len(page.text) + (2 if index else 0)
            if chars > self._max_result_chars:
                raise FileRejected("The result is too large")
            yield page

    async def read(self, source, *, pages=None, regions=None, preprocess=False) -> Reading:
        """Read *source* and collect the same page stream with its file metadata."""
        deadline = asyncio.get_running_loop().time() + self._timeout_s
        try:
            async with asyncio.timeout_at(deadline):
                data = await self._read_source(source)
                total = await self.inspect(data)
                collected = [page async for page in self._stream_from_data(
                    data, total, pages, regions, preprocess, deadline
                )]
                model = await self.identity()
        except TimeoutError as error:
            raise EngineFailed("The OCR deadline passed.") from error
        return Reading(text="\n\n".join(page.text for page in collected),
                       pages=collected, page_count=total, model=model)

    async def identity(self) -> str | None:
        """Who is recognizing: the connector and model, or None when unknown."""
        return await self._connector.identity()

    async def ready(self) -> bool:
        """Whether this Lens can recognize right now. Never raises."""
        try:
            return await self._connector.ready()
        except Exception:
            return False

    async def download(self) -> None:
        """Pull the built-in model weights; EngineFailed when there is nothing to pull."""
        pull = getattr(self._connector, "download", None)
        if pull is None:
            raise EngineFailed("This connection has nothing to download.")
        await pull()

    # ---- validation helpers -------------------------------------------------

    def _resolve_pages(self, pages, total: int) -> list[int]:
        if pages is None:
            return list(range(1, total + 1))
        if len(pages) == 0:
            raise FileRejected("Choose at least one page")
        page_numbers: list[int] = []
        seen: set[int] = set()
        for page in pages:
            if isinstance(page, bool) or not isinstance(page, int):
                raise FileRejected("Pages must be whole numbers")
            if page < 1 or page > total:
                raise FileRejected("A page is out of range")
            if page in seen:
                raise FileRejected("A page is listed more than once")
            seen.add(page)
            page_numbers.append(page)
        return sorted(page_numbers)

    def _validate_regions(self, kind: str, regions) -> None:
        if regions is None:
            return
        if kind != "png" and kind != "jpeg" and kind != "webp":
            raise FileRejected("Regions are only for images")
        if len(regions) > self._max_regions:
            raise FileRejected(f"At most {self._max_regions} regions")
        for box in regions:
            if not isinstance(box, (tuple, list)) or len(box) != 4:
                raise FileRejected("A region needs x0,y0,x1,y1")
            x0, y0, x1, y1 = box
            if not all(type(v) is int for v in box):
                raise FileRejected("Region coordinates must be whole numbers")
            if not (0 <= x0 < x1) or not (0 <= y0 < y1):
                raise FileRejected("A region box is empty or negative")

    # ---- per-page recognition ----------------------------------------------

    async def _recognize_page(self, kind: str, png: bytes, number: int, regions, preprocess: bool) -> Page:
        if kind in ("png", "jpeg", "webp") and regions:
            return await self._recognize_regions(png, number, regions, preprocess)
        page_text = await self._recognize_image(png, preprocess)
        return Page(
            number=number,
            text=page_text.text,
            confidence=page_text.confidence,
            regions=[],
        )

    async def _recognize_regions(self, png: bytes, number: int, regions, preprocess: bool) -> Page:
        pieces: list[PageText] = []
        region_objects: list[Region] = []
        chars = 0
        for box in regions:
            crop = await asyncio.to_thread(self._crop, png, box)
            page_text = await self._recognize_image(crop, preprocess)
            chars += len(page_text.text) + bool(pieces)
            if chars > self._max_result_chars:
                raise FileRejected("The result is too large")
            pieces.append(page_text)
            region_objects.append(Region(box=tuple(box), text=page_text.text, confidence=page_text.confidence))
        text = "\n".join(piece.text for piece in pieces)
        confidence = self._mean_confidence([piece.confidence for piece in pieces])
        return Page(number=number, text=text, confidence=confidence, regions=region_objects)

    async def _recognize_image(self, png: bytes, preprocess: bool) -> PageText:
        if preprocess:
            png = await asyncio.to_thread(self._preprocess, png)
        png = await asyncio.to_thread(fit_image, png)
        async with self._slots:
            return await self._connector.recognize(png)

    # ---- image helpers (blocking, run in threads) --------------------------

    @staticmethod
    def _preprocess(png: bytes) -> bytes:
        with Image.open(io.BytesIO(png), formats=["PNG"]) as image:
            image = ImageOps.autocontrast(image.convert("L"))
            buffer = io.BytesIO()
            image.save(buffer, format="PNG")
            return buffer.getvalue()

    @staticmethod
    def _image_size(data: bytes) -> tuple[int, int]:
        try:
            with Image.open(io.BytesIO(data), formats=["PNG", "JPEG", "WEBP"]) as image:
                if image.getexif().get(274) in (5, 6, 7, 8):
                    return image.height, image.width
                return image.width, image.height
        except (OSError, ValueError, Image.DecompressionBombError) as error:
            raise FileRejected("Send a valid PNG, JPEG or WebP image") from error

    @staticmethod
    def _crop(png: bytes, box: tuple[int, int, int, int]) -> bytes:
        x0, y0, x1, y1 = box
        with Image.open(io.BytesIO(png), formats=["PNG"]) as image:
            cropped = image.crop((x0, y0, x1, y1))
            buffer = io.BytesIO()
            cropped.save(buffer, format="PNG")
            return buffer.getvalue()

    @staticmethod
    def _mean_confidence(values) -> float | None:
        scored = [value for value in values if value is not None]
        return sum(scored) / len(scored) if scored else None
