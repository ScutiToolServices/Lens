# Lens: Docker on this PC

## Requirements

- Docker with Compose v2.
- The external `citadel_core` network (start the Citadel stack first).

## Settings

In `.env` next to `docker-compose.yml` (copy `.env.example`):

| Variable | Default | Effect |
|---|---|---|
| `SERVICE_PORT` | `29403` | Published port. |
| `SERVICE_BIND` | `0.0.0.0` | Address the published port listens on. `127.0.0.1` hides it from ServiceHub. |
| `SERVICE_ADMIN_PASSWORD` | none | Required. Unlocks `/admin/` and turns token checks on. |
| `BUILTIN` | `1` | `0` builds a smaller image without PaddleOCR; then an OCR address must be saved. |

Everything else is set on the admin page.

## Start

```powershell
docker compose up -d --build
```

Then open `http://127.0.0.1:29403/admin/`, press **Download** for the built-in model (or save an OCR address),
and make a token for each caller. `GET /health` shows `ready: true` when Lens can read.

To reach LocalRouter on the same PC use `http://host.docker.internal:29656`.

## Updating

`docker compose up -d --build`. Settings, tokens, files and model weights live in the `lens_data` volume.

## Problems

| Symptom | Likely cause |
|---|---|
| `ready: false`, calls get 503 | The model is not downloaded, or the saved OCR address is not reachable. |
| 401 | No token in `X-Internal-Token`, a wrong or revoked one, or no `X-Requester-Username`. |
| The container refuses to start | `SERVICE_ADMIN_PASSWORD` is empty. |
| Port already in use | An old `tesseract-ocr` container is still running. |
