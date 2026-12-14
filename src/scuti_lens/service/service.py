"""Upload, read and cache: per-request orchestration around the Lens package."""

from __future__ import annotations

import asyncio
import hashlib
import json
import re
from collections.abc import AsyncIterator
from contextlib import AsyncExitStack, aclosing, asynccontextmanager

from scuti_lens import Lens
from scuti_lens.errors import EngineFailed, FileRejected

from .backend import LensSelection
from .config import Settings
from .errors import Busy, IdentityRequired, InvalidRequest, TooLarge
from .store import Store

_ID = re.compile(r"[0-9a-f]{32}")


class LensService:
    def __init__(self, settings: Settings, selection: LensSelection, store: Store) -> None:
        self._settings = settings
        self._selection = selection
        self._store = store
        self._active = 0
        self._max_jobs = settings.max_jobs
        self._locks: dict[tuple, tuple[asyncio.Lock, int]] = {}

    # ---- capacity -------------------------------------------------------

    def acquire_job(self) -> bool:
        if self._active >= self._max_jobs:
            return False
        self._active += 1
        return True

    def release_job(self) -> None:
        self._active -= 1

    # ---- upload ---------------------------------------------------------

    async def upload(self, owner: str, filename: str, data: bytes) -> dict:
        if not owner:
            raise IdentityRequired("Lens needs to know who is asking.")
        max_bytes, max_pages, max_pixels, ttl_hours, quota = await asyncio.to_thread(
            lambda: (self._settings.max_bytes, self._settings.max_pages, self._settings.max_pixels,
                     self._settings.ttl_hours, self._settings.quota_bytes)
        )
        if len(data) > max_bytes:
            raise TooLarge("The file is too large.")
        from scuti_lens.documents import page_count

        pages = await asyncio.to_thread(page_count, data, max_pages=max_pages, max_pixels=max_pixels)
        return await asyncio.to_thread(self._store.put, owner, filename, data, pages, ttl_hours * 3600, quota)

    @asynccontextmanager
    async def _serialize(self, key):
        lock, users = self._locks.get(key, (None, 0))
        if lock is None:
            lock = asyncio.Lock()
        self._locks[key] = lock, users + 1
        try:
            async with lock:
                yield
        finally:
            _, users = self._locks[key]
            if users == 1:
                del self._locks[key]
            else:
                self._locks[key] = lock, users - 1

    async def read(self, owner: str, file_id: str, pages, regions, preprocess: bool) -> dict:
        """Return the complete read result (with ``cached`` set) for one read."""
        async with aclosing(self.stream(owner, file_id, pages, regions, preprocess)) as events:
            async for event in events:
                if event["type"] == "complete":
                    return event["result"]
        raise EngineFailed("Lens did not produce a complete result.")

    async def stream(
        self, owner: str, file_id: str, pages, regions, preprocess: bool
    ) -> AsyncIterator[dict]:
        if not owner:
            raise IdentityRequired("Lens needs to know who is asking.")
        if not _ID.fullmatch(file_id):
            raise InvalidRequest("Send a valid file_id.")
        if not self.acquire_job():
            raise Busy("Lens is busy. Try again shortly.")
        try:
            async with aclosing(self._read_events(owner, file_id, pages, regions, preprocess)) as events:
                async for event in events:
                    yield event
        except TimeoutError as error:
            raise EngineFailed("The OCR deadline passed.") from error
        finally:
            self.release_job()

    async def _read_events(self, owner, file_id, pages, regions, preprocess):
        loop = asyncio.get_running_loop()
        started = loop.time()
        async with AsyncExitStack() as stack:
            async with asyncio.timeout_at(started + 110):
                timeout, dpi, max_chars, quota, max_bytes = await asyncio.to_thread(
                    lambda: (self._settings.timeout_s, self._settings.dpi, self._settings.max_result_chars,
                             self._settings.quota_bytes, self._settings.max_bytes)
                )
            deadline = started + timeout
            async with asyncio.timeout_at(deadline):
                metadata = await asyncio.to_thread(self._store.get, owner, file_id)
                if metadata["size_bytes"] > max_bytes:
                    raise TooLarge("The file is too large.")
                content = await asyncio.to_thread(self._store.get, owner, file_id, content=True)
                lens, is_remote, prefix = await self._selection.current()
                total = await lens.inspect(content)
                _, page_numbers = await lens._prepare(content, total, pages, regions)
                identity = await lens.identity()
                signature = None
                cached = None
                if identity is not None:
                    signature = hashlib.sha256(json.dumps(
                        [identity, page_numbers, regions, preprocess, dpi], separators=(",", ":")
                    ).encode()).hexdigest()
                    await stack.enter_async_context(self._serialize((owner, file_id, signature)))
                    cached = await asyncio.to_thread(self._store.get_result, owner, file_id, signature)
                    if cached is not None and len(cached["text"]) > max_chars:
                        raise FileRejected("The result is too large.")

            yield {"type": "start", "total": len(page_numbers), "cached": cached is not None}
            if cached is not None:
                for page in cached["pages"]:
                    yield {"type": "page", "result": page}
                yield {"type": "complete", "result": {**cached, "cached": True}}
                return

            pages_out: list[dict] = []
            async with aclosing(lens.stream(content, pages=page_numbers, regions=regions, preprocess=preprocess)) as results:
                while True:
                    async with asyncio.timeout_at(deadline):
                        page = await anext(results, None)
                    if page is None:
                        break
                    page_out = {
                        "number": page.number,
                        "text": page.text,
                        "confidence": page.confidence,
                        "regions": [
                            {"box": list(r.box), "text": r.text, "confidence": r.confidence}
                            for r in page.regions
                        ],
                    }
                    pages_out.append(page_out)
                    yield {"type": "page", "result": page_out}

            async with asyncio.timeout_at(deadline):
                model = identity.removeprefix(prefix) if identity is not None and is_remote else identity
                result = {
                    "file_id": file_id,
                    "text": "\n\n".join(page["text"] for page in pages_out),
                    "pages": pages_out,
                    "page_count": total,
                    "model": model,
                    "cached": False,
                    "message": f"Read {len(pages_out)} page(s).",
                }
                if len(result["text"]) > max_chars:
                    raise FileRejected("The result is too large.")
                if signature is not None:
                    await asyncio.to_thread(self._store.put_result, owner, file_id, signature, result, quota)
            yield {"type": "complete", "result": result}
