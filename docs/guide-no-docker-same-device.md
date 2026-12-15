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

`--dotenv` loads `.env` from this folder (optional, see `.env.example`); a real environment variable wins. On first run,
open `http://127.0.0.1:29403/admin/`, enter the setup code from the console, choose an admin password and press
**Download**.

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
