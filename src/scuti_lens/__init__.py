"""scuti_lens: OCR on images and PDFs as a library.

Public names: :class:`Lens`, :class:`OcrConnector`, :class:`PaddleConnector`,
:class:`HttpConnector`, :func:`download`, :class:`PageText`, :class:`Region`,
:class:`Page`, :class:`Reading`, :class:`LensError`, :class:`FileRejected`,
:class:`EngineFailed`.
"""

from .connectors import AnthropicConnector, HttpConnector, OcrConnector, OpenAIConnector, PaddleConnector, download
from .core import Lens
from .documents import fit_image, page_count, render_page, sniff  # noqa: F401  (useful helpers, not in the public export list)
from .errors import EngineFailed, FileRejected, LensError
from .models import Page, PageText, Reading, Region

__all__ = [
    "Lens",
    "OcrConnector",
    "PaddleConnector",
    "AnthropicConnector",
    "HttpConnector",
    "OpenAIConnector",
    "download",
    "PageText",
    "Region",
    "Page",
    "Reading",
    "LensError",
    "FileRejected",
    "EngineFailed",
]
