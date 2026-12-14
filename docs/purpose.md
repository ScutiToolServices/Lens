# Purpose

**Kind:** images and PDFs → text

**Tags:** `cpu`, `mcp`, `http`, `streaming`

| | |
|---|---|
| Input | An uploaded PDF, PNG, JPEG or WebP, then optional pages, pixel regions (images) and grayscale preprocessing. Over `POST /api/read`, `POST /api/read/stream` or the MCP tool `tool_ocr_read`. |
| Output | The text of every page with a confidence, as one JSON reply or page by page as a server-sent stream. |
| Needs | Nothing else: the built-in PaddleOCR model (PP-OCRv5 mobile, downloaded from the admin page), or an OCR address saved on the admin page (LocalRouter or compatible). |
| Runs on | CPU. |

**Use for:** text from scans, photos and PDF documents, or from parts of an image.
**Not for:** text already stored inside a PDF (pages are rendered and recognized), table or layout reconstruction.
