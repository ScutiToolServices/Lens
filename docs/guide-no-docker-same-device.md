# Lens: without Docker, on Windows

## Requirements

- uv (`winget install astral-sh.uv`).

## Start

Double-click `run.bat` and choose **1 Run the service** (or `run.bat run`). The first run installs the packages,
including PaddleOCR, which is large.

By hand:

```powershell
uv run --extra builtin --extra service python -m scuti_lens.service --dotenv
```

`--dotenv` loads `.env` from this folder (copy `.env.example`); a real environment variable wins. Without an admin
password Lens listens on `127.0.0.1` only, with no admin page, so the built-in model cannot be downloaded there:
set `SERVICE_ADMIN_PASSWORD`, open `http://127.0.0.1:29403/admin/` and press **Download**.

## Check

```powershell
curl.exe http://127.0.0.1:29403/health
```

## Stop

Ctrl+C. Do not run this and the Docker stack together: both use port 29403.

## Tests

```powershell
uv run --extra service pytest -q
```
