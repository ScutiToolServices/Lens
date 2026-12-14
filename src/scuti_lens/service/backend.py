"""Resolve the saved OCR slot without owning any recognition logic."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from pathlib import Path

from scuti_lens import AnthropicConnector, HttpConnector, Lens, OpenAIConnector, PaddleConnector
from scuti_tool_common.admin import Backends, ProbeError

from .config import Settings


OCR_SLOT = "ocr"
OCR_APIS = ("localrouter", "openai", "anthropic")
_PROVIDERS = {"openai": OpenAIConnector, "anthropic": AnthropicConnector}


async def probe_ocr(url: str, token: str) -> str:
    """The admin page's Test button for the OCR slot: reachable, then identify the active model."""
    try:
        async with asyncio.timeout(5):
            model = await HttpConnector(url, token=token).model()
    except TimeoutError:
        raise ProbeError("Could not reach that address.") from None
    except Exception:
        raise ProbeError("Could not identify the OCR model at that address.") from None
    return f"Connected; active OCR model: {model}"


class LensSelection:
    """One Lens per connector configuration, so the concurrency limit holds across calls.

    A slot with no address saved runs the built-in PaddleOCR model (weights in the state folder's
    ``models/``); a saved address swaps in the HTTP connector.
    """

    def __init__(
        self,
        settings: Settings,
        backends: Backends,
        lens_factory: Callable[[], Lens] | None,
    ) -> None:
        self._settings = settings
        self._backends = backends
        self._models_dir: Path = settings.state_dir / "models"
        self._injected = lens_factory() if lens_factory else None
        self._max_concurrent: int | None = None
        self._current_lens: tuple[tuple, Lens] | None = None

    async def initialize(self) -> None:
        # Concurrency is restart-only.
        if self._max_concurrent is None:
            self._max_concurrent = await asyncio.to_thread(lambda: self._settings.concurrency)

    def _options(self) -> tuple:
        return (
            self._settings.max_bytes,
            self._settings.max_pages,
            self._settings.max_pixels,
            self._settings.dpi,
            self._settings.max_regions,
            self._settings.max_result_chars,
            self._settings.timeout_s,
            self._max_concurrent or 1,
        )

    def _make_lens(self, ocr_remote, options, provider=("localrouter", "")) -> Lens:
        connector = None
        if ocr_remote is not None:
            url, token = ocr_remote
            api, model = provider
            if api == "localrouter":
                connector = HttpConnector(url, token=token, timeout_s=options[6])
            else:
                connector = _PROVIDERS[api](model, token, url, timeout_s=options[6])
        return Lens(
            connector,
            models_dir=str(self._models_dir),
            max_bytes=options[0],
            max_pages=options[1],
            max_pixels=options[2],
            dpi=options[3],
            max_regions=options[4],
            max_result_chars=options[5],
            timeout_s=options[6],
            max_concurrent=options[7],
        )

    async def current(self) -> tuple[Lens, bool, str]:
        """Return the Lens, whether remote, and its private identity prefix."""
        await self.initialize()
        if self._injected is not None:
            return self._injected, False, "paddle"
        ocr_remote = await self._backends.call(self._backends.get, OCR_SLOT)
        options = await asyncio.to_thread(self._options)
        provider = await self._backends.call(self._backends.provider, OCR_SLOT)
        config_key = (ocr_remote, provider, options)
        if self._current_lens is None or self._current_lens[0] != config_key:
            lens = self._make_lens(ocr_remote, options, provider)
            self._current_lens = (config_key, lens)
        prefix = f"http:{ocr_remote[0].rstrip('/')}:" if ocr_remote else ""
        return self._current_lens[1], ocr_remote is not None, prefix

    async def builtin(self) -> Lens:
        """A Lens with the built-in connector and no saved slots (for downloading the model)."""
        await self.initialize()
        options = await asyncio.to_thread(self._options)
        return await asyncio.to_thread(self._make_lens, None, options)

    async def downloaded(self) -> bool:
        """Whether the built-in PaddleOCR weights are present."""
        try:
            return await PaddleConnector(str(self._models_dir)).ready()
        except Exception:
            return False
