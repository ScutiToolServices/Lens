# Deploying Lens

Lens is one HTTP and MCP service on port 29403.

## Ways to run it

| Way to run it | Guide |
|---|---|
| Docker Desktop on this PC | [guide-docker-same-device.md](docs/guide-docker-same-device.md) |
| Docker on another always-on machine, published with `run.bat` (Deploy) | [guide-docker-deployment-device.md](docs/guide-docker-deployment-device.md) |
| Directly on Windows, no Docker | [guide-no-docker-same-device.md](docs/guide-no-docker-same-device.md) |

The admin page is covered by [guide-web-ui.md](docs/guide-web-ui.md).

**Coming from Lens 1.x:** the Compose service is now `lens` (was `tesseract-ocr`) with a new volume `lens_data`.
Run `docker compose down --remove-orphans` with the old files first, or port 29403 stays taken. Old uploads,
tokens and settings stay in the old volume and are not used: make new tokens.
