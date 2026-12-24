"""Errors whose message is safe and useful to show to a user."""

from __future__ import annotations


class LibraryError(Exception):
    """Carries a stable code; the API turns it into `{"detail", "code"}` with `status`."""

    status = 400
    code = "bad_request"

    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


class NotFound(LibraryError):
    status, code = 404, "not_found"


class Conflict(LibraryError):
    status, code = 409, "conflict"


class InvalidInput(LibraryError):
    status, code = 422, "invalid_input"


class TooLarge(LibraryError):
    status, code = 413, "too_large"


class Busy(LibraryError):
    status, code = 429, "busy"


class ModelUnavailable(LibraryError):
    status, code = 503, "model_unavailable"


class AdminRequired(LibraryError):
    status, code = 401, "admin_required"


class AdminDisabled(LibraryError):
    status, code = 403, "admin_disabled"


class ForbiddenOrigin(LibraryError):
    status, code = 403, "forbidden_origin"
