"""Service-specific failures. `FileRejected` and `EngineFailed` come from `scuti_lens`."""

from __future__ import annotations

from scuti_lens.errors import EngineFailed, FileRejected, LensError


class FileNotFound(LensError):
    code = "file_not_found"
    status = 404


class IdentityRequired(LensError):
    code = "identity_required"
    status = 401


class QuotaExceeded(LensError):
    code = "quota_exceeded"
    status = 413


class TooLarge(LensError):
    code = "too_large"
    status = 413


class Busy(LensError):
    code = "busy"
    status = 429


class InvalidRequest(LensError):
    code = "invalid_request"
    status = 422
