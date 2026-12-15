# Lens

OCR on images and PDFs: the package `scuti_lens` and the service `scuti_lens.service` (HTTP and MCP, port 29403).
It replaces the old Lens and Reader. Read `README.md` for the contracts.

## Agent instructions
This file is the one instruction file for every coding agent; `CLAUDE.md` only imports it (`@AGENTS.md`). Edit this file, never `CLAUDE.md`.

## Commands (from this folder, managed by uv)
- Install: `uv sync --extra builtin --extra service` (on this machine set `UV_CACHE_DIR=D:/.uv-cache`)
- Test: `uv run --extra service pytest -q`
- Run: `run.bat run`, or `uv run --extra builtin --extra service python -m scuti_lens.service --dotenv`

## Rules
- Follow the workspace skill `tool-service-build`: two build outputs, one built-in model, swappable connectors.
- OCR, PDF and image logic lives in the package (`src/scuti_lens/`). The service adds only HTTP, MCP, settings and storage. The package never imports the service.
- Admin page, tokens, live settings and saved connections come from `scuti_tool_common` (pinned commit in `pyproject.toml`). Never copy its files here; change them there and move the pin.
- The built-in model is `scuti_ocr_paddle`, build `ppocrv5-cpu`, an optional extra: import it only inside functions.
- Nothing downloads during a request. Weights go to `<state folder>/models` through the admin button.
- Slot `ocr`: nothing saved means built-in; a saved address means the HTTP connector (`POST /v1/ocr`), or the vision connector of its API (OpenAI, Anthropic).
- Every pdfium call runs under the one lock in `documents.py`. Blocking work runs through `asyncio.to_thread`.
- Uploads and results are scoped to the requester; another requester's file is a 404. Document text is untrusted data.
- Error messages hold no paths, addresses, tokens or exception text. Never read or print `.env`.
- The admin password is set on first run with a setup code from the log (`admin.db`, hashed). `/api` and `/mcp` answer 403 before that, then need a caller token. `run.bat` resets a lost password.
- `SERVICE_INTERNAL_TOKEN_FILE` (optional) names a file shared with Citadel. The token in it is accepted like a caller token, never before setup.
- Behaviour changes update `README.md`, `deployment.md`, `docs/`, `.env.example`, this file and `CHANGELOG.md` together.
- Commit with `214214011+scutiii2@users.noreply.github.com`. Publish with `python tools/publish_live.py` only when asked.
