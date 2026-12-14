"""Stable, coded failures. Messages are safe to show a user: no paths, no secrets."""


class LensError(Exception):
    code = "lens_error"


class FileRejected(LensError):
    code = "file_rejected"


class EngineFailed(LensError):
    code = "engine_failed"
