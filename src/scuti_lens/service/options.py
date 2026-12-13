"""Service-specific live settings on the unchanged peer admin runtime."""

from __future__ import annotations

from .config import Settings
from scuti_tool_common.runtime import Config, LiveSettings, Setting

MB = 1024 * 1024

# attribute of Settings -> (setting key, conversion to the attribute's unit)
FIELDS = {
    "max_bytes": ("max_upload_mb", lambda mb: int(mb * MB)),
    "max_pages": ("max_pages", int),
    "max_pixels": ("max_pixels", int),
    "dpi": ("dpi", int),
    "max_regions": ("max_regions", int),
    "max_result_chars": ("max_result_chars", int),
    "timeout_s": ("timeout_s", int),
    "ttl_hours": ("ttl_hours", int),
    "quota_bytes": ("quota_mb", lambda mb: mb * MB),
    "concurrency": ("concurrency", int),
    "max_jobs": ("max_jobs", int),
}


def schema(base: Settings) -> list[Setting]:
    return [
        Setting("max_upload_mb", "Largest upload (MB)", "float", base.max_bytes / MB, minimum=0.1, maximum=1024),
        Setting("max_pages", "Most pages per file", "int", base.max_pages, minimum=1, maximum=300),
        Setting("max_pixels", "Most decoded pixels", "int", base.max_pixels, minimum=1, maximum=16_000_000),
        Setting("dpi", "Render DPI", "int", base.dpi, minimum=72, maximum=600),
        Setting("max_regions", "Most regions per page", "int", base.max_regions, minimum=1, maximum=256),
        Setting("max_result_chars", "Most output characters", "int", base.max_result_chars, minimum=1, maximum=1_000_000),
        Setting("timeout_s", "Job time limit (seconds)", "int", base.timeout_s, minimum=1, maximum=110),
        Setting("ttl_hours", "Keep uploads for (hours)", "int", base.ttl_hours, minimum=1, maximum=8760),
        Setting("quota_mb", "Storage per requester (MB)", "int", base.quota_bytes // MB, minimum=1, maximum=100000),
        Setting("concurrency", "Recognitions at once", "int", base.concurrency, minimum=1, maximum=16, restart=True),
        Setting("max_jobs", "Admitted read jobs", "int", base.max_jobs, minimum=1, maximum=32, restart=True),
        Setting("data_path", "Data folder", "text", "", restart=True,
                help=f"Where uploads and results go. Empty = {base.state_dir}. Applies after a restart; "
                     f"files already stored are not moved. Settings and saved model connection stay in the standard folder."),
    ]


def make_config(base: Settings) -> Config | None:
    """None, so nothing is changeable at run time, unless SERVICE_ADMIN_PASSWORD is set."""
    return Config(base.state_dir / "settings.json", schema(base)) if base.admin_password else None


def live(base: Settings, config: Config | None):
    return LiveSettings(base, config, FIELDS) if config else base
