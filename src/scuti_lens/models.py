"""Frozen result models for OCR."""


from dataclasses import dataclass


@dataclass(frozen=True)
class PageText:
    """The text of one recognition run and a confidence on a 0..100 scale."""

    text: str
    confidence: float | None


@dataclass(frozen=True)
class Region:
    """One recognized region: a pixel box, its text and its confidence."""

    box: tuple[int, int, int, int]
    text: str
    confidence: float | None


@dataclass(frozen=True)
class Page:
    """One page of a document; ``number`` starts at 1."""

    number: int
    text: str
    confidence: float | None
    regions: list[Region]


@dataclass(frozen=True)
class Reading:
    """A complete reading: all pages joined with ``\n\n``."""

    text: str
    pages: list[Page]
    page_count: int
    model: str | None
