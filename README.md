# Lens

OCR on images and PDFs. Two ways to use it:

- **Package** `scuti_lens`: call it from Python.
- **Service** `scuti_lens.service`: HTTP and MCP on port **29403**, with an admin page.

Lens 2.0 replaces the old Lens and Reader. It runs PaddleOCR (PP-OCRv5 mobile, CPU) itself, or sends the pages
to an OCR address you choose, such as [LocalRouter](https://github.com/ScutiModelEngines), or to an OpenAI or
Anthropic vision model.

## Run the service

```powershell
.\run.bat run
```

Or `uv run --extra builtin --extra service python -m scuti_lens.service --dotenv`. Guides:
[deployment.md](deployment.md).

To read files you need one of:

- **Built-in model:** sign in to `/admin/` and press **Download**. Weights go to
  `models/` in the data folder. Nothing downloads during a request.
- **Another OCR service:** save its address under **Model connections**, slot **Text recognition**
  (LocalRouter: `http://127.0.0.1:29656`). For OpenAI or Anthropic, choose that API and enter your key and a vision
  model name; no confidence is reported.

## Admin page

On first run, enter the setup code from the startup log at `http://127.0.0.1:29403/admin/` and choose an admin password; sign in with it afterwards. The page downloads the built-in model, makes access tokens, saves model connections, edits settings, shows usage and sends test requests. See the [web UI guide](docs/guide-web-ui.md) for each card and [admin setup](docs/guide-web-ui.md#admin-setup) for `reset-password`.

## Use the package

```python
import asyncio
from scuti_lens import Lens, download

async def main():
    await download("models")                      # once
    lens = Lens(models_dir="models")
    reading = await lens.read("report.pdf", pages=[1, 2])
    print(reading.text)
    async for page in lens.stream("photo.png", regions=[(0, 0, 400, 120)]):
        print(page.number, page.text, page.confidence)

asyncio.run(main())
```

Install with the `builtin` extra for the built-in model. For a remote one:
`Lens(HttpConnector("http://127.0.0.1:29656", token="..."))`. `OpenAIConnector(model, key)` and
`AnthropicConnector(model, key)` work the same way.

## HTTP

`/api/*` calls need `X-Requester-Username`. `/api/*` and `/mcp` answer 403 until first-run setup is done, then need
`X-Internal-Token` (made on the admin page). A file belongs to the requester who uploaded it.

| Method | Route | What it does |
|---|---|---|
| GET | `/health` | `{"ok": true, "ready": bool}`, no token |
| POST | `/api/files` | Raw PDF, PNG, JPEG or WebP bytes. Returns `{file_id, pages, size_bytes, expires_at}` |
| POST | `/api/read` | `{file_id, pages?, regions?, preprocess?}`. Returns the whole reading |
| POST | `/api/read/stream` | Same body; server-sent events `start`, `page`, `complete`, `error` |
| POST | `/mcp` | MCP tool `tool_ocr_read`, same arguments |

- `pages`: 1-based; leave out for all pages.
- `regions`: images only. Pixel boxes `[x0, y0, x1, y1]`, each read on its own.
- `preprocess`: grayscale and autocontrast first.

Reply: `{file_id, text, pages: [{number, text, confidence, regions}], page_count, model, cached, message}`.
Confidence is 0 to 100 or `null`.

```powershell
$h = @{ 'X-Requester-Username' = 'me'; 'X-Internal-Token' = '<CALLER_TOKEN>' }
$up = Invoke-RestMethod -Method Post http://127.0.0.1:29403/api/files -Headers $h -InFile C:\images\sample.png -ContentType application/octet-stream
Invoke-RestMethod -Method Post http://127.0.0.1:29403/api/read -Headers $h -ContentType application/json -Body (@{ file_id = $up.file_id } | ConvertTo-Json)
```

Errors are `{error, message}`: 400 bad file, page or region; 401 no requester or token; 404 unknown or expired
file; 413 too large or quota full; 422 bad request body; 429 busy; 503 model or storage not available.

A program that shares a volume with the container can use one shared token instead: set `SERVICE_INTERNAL_TOKEN_FILE` to a path. The service writes a random token there on first start and accepts it in `X-Internal-Token` after admin setup, with no rate limit. It is not listed on the admin page. Citadel uses this.

## Limits

Set on the admin page (or `SERVICE_` + the name in capitals before the first change there).

| Setting | Default |
|---|---|
| `max_upload_mb` | 20 |
| `max_pages` | 30 |
| `max_pixels` | 16,000,000 (the most allowed) |
| `dpi` (PDF pages) | 200 |
| `max_regions` | 32 |
| `max_result_chars` | 250,000 |
| `timeout_s` | 110 (the most allowed) |
| `ttl_hours` (uploads and results) | 24 |
| `quota_mb` (per requester) | 200 |
| `concurrency` | 1 (restart) |
| `max_jobs` | 4 (restart) |
| `data_path` | data folder (restart) |

## Citadel

Another container reaches the service at `http://host.docker.internal:29403/mcp`. An Armory entry that still points at
the old `tesseract-ocr` address and tools (`tool_ocr_extract`, `tool_ocr_modes`) has to be changed.

## Tests

```powershell
uv run --extra service pytest -q
```

They use a fake OCR connector; no model is loaded.

## Documentation

- [Purpose](docs/purpose.md)
- [Deployment](deployment.md)
- [Changelog](CHANGELOG.md)
- [Docker on this PC](docs/guide-docker-same-device.md)
- [Docker on another machine](docs/guide-docker-deployment-device.md)
- [Run without Docker](docs/guide-no-docker-same-device.md)
- [Web UI](docs/guide-web-ui.md)
