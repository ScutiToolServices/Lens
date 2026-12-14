"""Lens settings, read from the environment (and optional local dotenv files)."""

from __future__ import annotations

import json
import logging
import os
from dataclasses import dataclass, replace
from pathlib import Path
from tempfile import NamedTemporaryFile


LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})


@dataclass(frozen=True)
class Settings:
    host: str = "127.0.0.1"
    port: int = 29403
    data_dir: Path = Path(".data")
    config_dir: Path | None = None  # set when the data folder was moved: the folder that keeps settings.json
    max_bytes: int = 20 * 1024 * 1024
    max_pages: int = 30
    max_pixels: int = 16_000_000
    dpi: int = 200
    max_regions: int = 32
    max_result_chars: int = 250_000
    timeout_s: int = 110
    ttl_hours: int = 24
    quota_bytes: int = 200 * 1024 * 1024
    concurrency: int = 1
    max_jobs: int = 4
    # Unlocks /admin/ (settings page). Empty = the page is off and settings stay as the environment set them.
    admin_password: str = ""

    def __post_init__(self) -> None:
        bounds = {
            "max_bytes": (104857, 1024 * 1024 * 1024),
            "max_pages": (1, 300), "max_pixels": (1, 16_000_000), "dpi": (72, 600),
            "max_regions": (1, 256), "max_result_chars": (1, 1_000_000), "timeout_s": (1, 110),
            "ttl_hours": (1, 8760), "quota_bytes": (1024 * 1024, 100000 * 1024 * 1024),
            "concurrency": (1, 16), "max_jobs": (1, 32),
        }
        for field, (minimum, maximum) in bounds.items():
            if not minimum <= getattr(self, field) <= maximum:
                raise ValueError(f"Invalid Lens setting: {field} is outside the supported range.")

    @property
    def state_dir(self) -> Path:
        """Where settings.json and backends.json live: the first data folder, even after the data folder was moved."""
        return self.config_dir or self.data_dir

    @property
    def exposed_without_auth(self) -> bool:
        """Listening beyond loopback with no admin password means no tokens, so anything that can reach the port
        could call every tool."""
        return not self.admin_password.strip() and self.host not in LOOPBACK_HOSTS


def _from_environment() -> Settings:
    env = os.environ.get
    return Settings(
        host=env("SERVICE_HOST", "127.0.0.1"),
        port=int(env("SERVICE_PORT", "29403")),
        data_dir=Path(env("SERVICE_DATA_DIR") or ".data"),
        max_bytes=int(env("SERVICE_MAX_UPLOAD_MB", "20")) * 1024 * 1024,
        max_pages=int(env("SERVICE_MAX_PAGES", "30")),
        max_pixels=int(env("SERVICE_MAX_PIXELS", "16000000")),
        dpi=int(env("SERVICE_DPI", "200")),
        max_regions=int(env("SERVICE_MAX_REGIONS", "32")),
        max_result_chars=int(env("SERVICE_MAX_RESULT_CHARS", "250000")),
        timeout_s=int(env("SERVICE_TIMEOUT_S", "110")),
        ttl_hours=int(env("SERVICE_TTL_HOURS", "24")),
        quota_bytes=int(env("SERVICE_QUOTA_MB", "200")) * 1024 * 1024,
        concurrency=int(env("SERVICE_CONCURRENCY", "1")),
        max_jobs=int(env("SERVICE_MAX_JOBS", "4")),
        admin_password=env("SERVICE_ADMIN_PASSWORD", ""),
    )


def with_saved_data_path(settings: Settings) -> Settings:
    """The admin page's "Data folder" setting moves stored data (uploads and results) to another folder.
    It is read once, here at start. Settings and saved model connections stay in the first folder, which is where this
    value is saved. A folder that cannot be written is ignored."""
    try:
        saved = json.loads((settings.data_dir / "settings.json").read_text("utf-8")).get("data_path")
    except (OSError, ValueError, AttributeError):
        return settings
    if not isinstance(saved, str) or not saved.strip():
        return settings
    target = Path(saved.strip()).expanduser()
    if not target.is_absolute():
        target = Path.cwd() / target
    try:
        target.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(dir=target) as probe:
            probe.write(b"x")
            probe.flush()
    except OSError:
        logging.getLogger(__name__).warning("Data folder %s cannot be written; using %s", target, settings.data_dir)
        return settings
    return replace(settings, data_dir=target, config_dir=settings.data_dir)


def load_settings() -> Settings:
    return with_saved_data_path(_from_environment())
