# Changelog

## Unreleased

- Deploy in `run.bat` no longer copies `.env` to the server. Set startup overrides in `.env` on the server itself.

## 3.1.0 - 2026-12-15

- `SERVICE_INTERNAL_TOKEN_FILE`: a program sharing that file, such as Citadel, can call the service without a token made on the admin page. Admin setup still comes first.

## 3.0.0 - 2026-12-15

- Set the first admin password at `/admin/` with the one-time code from the startup log. Remove the old `SERVICE_ADMIN_PASSWORD` override; the service no longer reads it. The password hash stays in `admin.db` beside the caller token store.
- `/api` and `/mcp` block requests until setup is complete. After setup, callers need a token in `X-Internal-Token`, even on loopback. `/health` stays open.
- Choose **Reset the admin password** in `run.bat` or run the `reset-password` command to print a new setup code. Existing caller tokens, settings, connections and stored files are kept.

## 2.1.0

- OCR can also use an OpenAI or Anthropic vision model: choose the API and a model name on the Model connections page.

## 2.0.0

Lens is rebuilt as a package (`scuti_lens`) and a service on top of it, and replaces Reader too.

- Reads PDFs as well as images, page by page, with a streamed result.
- Runs PaddleOCR (PP-OCRv5 mobile, CPU) itself, or uses any OCR address saved on the admin page. No Tesseract service.
- Breaking: `POST /api/extract` and `/api/extract/stream` are now `/api/read` and `/api/read/stream`; `mode` and
  `GET /api/modes` are gone; the MCP tools `tool_ocr_extract` and `tool_ocr_modes` are now `tool_ocr_read`.
- Breaking: the Compose service and volume are now `lens` and `lens_data`; old tokens, settings and uploads are not moved.
- The Docker image no longer holds uv's download cache, so it is smaller.

## Before 2.0.0

### Neutral dark theme

The admin page's dark theme uses the neutral dark palette with the orange accent again, in place of the blue-navy one from the tabbed redesign. The light theme is unchanged.

### Service workspace

Admin now opens to a full-width Overview with live readiness, request activity by requester, service details and caller tokens. Use the tabs below the service name for Playground, settings, connections and access management.

### Copy works on plain http and inside a frame

The Copy buttons for a new token and for the addresses now fall back to a hidden text box when the browser refuses the clipboard API (plain http pages, framed pages such as ServiceHub). It is the same fallback the model services already had.

### Playground works behind a path-prefix proxy

The Try it panel built its request URLs from the page origin, so behind ServiceHub (`/s/<id>/`) it called the hub's root and got 404 Not Found. It now resolves routes against the service root (`../` from the admin page). Same-origin checking is unchanged.


### Playground: no token to paste, model picker, autoplay and batch

The playground signs in with a temporary caller token made from the admin session (named `playground (temporary)`, revoked on sign-out), so the service token field is gone. Choices such as voices load by themselves, and a strip above the form shows which models are connected. Services whose lookup reply carries `models` get a Model picker that narrows the choices. Operations with a text field and audio back get an Autoplay toggle and a "One request per line" toggle that sends each line as its own request and plays the results in order.

### Model connections page redesign

Each model slot now shows its state first (saved connection, direct address, runs in this service, or not connected) with the address and whether a token is saved. Editing opens in place: pick a source (saved connection, direct address or in this service) and only the fields for that source appear. A slot that has not been connected opens its editor. Test connection also updates the slot's state. Saved connections are a table with credentials and the slots using them; Add connection opens the form only on request, and a connection in use has its Delete button disabled. The admin API is unchanged.

### Admin navigation

The admin page now has seven sidebar pages: Overview, Playground, Access tokens, Model connections, Runtime & settings, Usage and Connect & API. Overview reads live health and service status; links and browser history select pages. The sidebar collapses to an icon rail and remembers its display preference. Existing connections, tokens, settings and public Playground authentication keep their behavior.

### Breaking: callers use admin-page tokens, not `INTERNAL_API_TOKEN`

`INTERNAL_API_TOKEN` is no longer read. Set `SERVICE_ADMIN_PASSWORD`, open `/admin/`, make one token per caller on the new **Tokens** card (stored hashed in `tokens.json` in the data folder; sent in `X-Internal-Token`) and put it in the caller's configuration (Armory: the extension's `headers`). A token can carry a calls-per-minute limit and an expiry, and **Revoke** cuts a caller off at once. Without an admin password there are no checks, and the service refuses to start on a non-loopback host.

### Breaking: common service environment variables

Service-owned environment variables now use `SERVICE_*`. Old names are no longer read.
Rename old names once in your real `.env`, Compose `environment:` block, and CI/secret settings.

| Old name | New name |
|---|---|
| `LENS_ADMIN_PASSWORD` | `SERVICE_ADMIN_PASSWORD` |
| `LENS_BIND` | `SERVICE_BIND` |
| `LENS_CONCURRENCY` | `SERVICE_CONCURRENCY` |
| `LENS_DATA_DIR` | `SERVICE_DATA_DIR` |
| `LENS_HOST` | `SERVICE_HOST` |
| `LENS_MAX_JOBS` | `SERVICE_MAX_JOBS` |
| `LENS_MAX_PIXELS` | `SERVICE_MAX_PIXELS` |
| `LENS_MAX_REGIONS` | `SERVICE_MAX_REGIONS` |
| `LENS_MAX_RESULT_CHARS` | `SERVICE_MAX_RESULT_CHARS` |
| `LENS_MAX_UPLOAD_MB` | `SERVICE_MAX_UPLOAD_MB` |
| `LENS_PORT` | `SERVICE_PORT` |
| `LENS_QUOTA_MB` | `SERVICE_QUOTA_MB` |
| `LENS_TIMEOUT_S` | `SERVICE_TIMEOUT_S` |
| `LENS_TTL_HOURS` | `SERVICE_TTL_HOURS` |

- Default service port moves from 8093 to 29403. Update any explicit port in your real `.env`, saved model-service connections in `backends.json`, and browser or MCP client configurations once; model-service connection ports also move to the new model port blocks. Docker users who used the Compose default receive the new host and container ports together; explicit host-port overrides remain in effect until changed.
- Model connection labels, Docker CONNECT hosts and documentation use the purpose-prefixed model-service names. Update saved model-service connections to the renamed load balancer hosts using the current connection defaults.

- `run.bat` loads `.env` from the service folder for a local run: it passes `--dotenv`, the service prints which variable names it loaded (never the values), and a real environment variable still wins. A plain `uv run python -m src.run`, Docker and the tests never read `.env`. Lens now reads `.env` the same way (new dependency python-dotenv).
- Untracked folders now start with `.` or `_`: `zip_versions/` is `_zip_versions/`. A local `voices`, `tem_code` or `zip_versions` folder from an older checkout needs renaming by hand.
- `run.bat` is now a menu (run the service, deploy, build the release ZIP) and `run.bat run|deploy|zip` skips it. `tools/deploy.bat`, `tools/make_zip.bat` and `tools/deploy.local.example.bat` are gone; the local deploy target is `tools/deploy.local.ini` (copy `tools/deploy.local.example.ini`).
- Admin page: **Connect to this service** card with the addresses other services can use (this page's address, same PC, Docker network, `host.docker.internal`) and every endpoint, each with a Copy button.
- Recognition runs on a OCR_Tesseract_Model service saved on the admin page; Lens keeps region cutting, preprocessing, uploads, jobs, quota and its result cache.
- Admin Settings: restart-applied Data folder.
