"""Tool result models. `message` comes last: ember's generic formatter shows it first."""

from __future__ import annotations

from pydantic import BaseModel, Field


class RegionOut(BaseModel):
    box: list[int] = Field(description="Pixel box x0,y0,x1,y1")
    text: str
    confidence: float | None = None


class PageOut(BaseModel):
    number: int = Field(description="1-based page number")
    text: str
    confidence: float | None = None
    regions: list[RegionOut] = Field(default_factory=list)


class UploadResult(BaseModel):
    file_id: str = Field(description="32 hex characters, owned by the requester")
    pages: int = Field(description="Pages in the file")
    size_bytes: int
    expires_at: float = Field(description="Unix epoch seconds")


class ReadResult(BaseModel):
    file_id: str
    text: str = Field(description="Page texts joined with blank lines")
    pages: list[PageOut]
    page_count: int = Field(description="Pages in the file")
    model: str | None = Field(default=None, description="The active OCR model")
    cached: bool = False
    message: str
