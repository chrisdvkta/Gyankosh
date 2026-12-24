"""Protection for a server without logins that runs on somebody's own computer."""

from __future__ import annotations

import json
import logging
from collections.abc import Collection
from urllib.parse import urlsplit

from starlette.datastructures import Headers, MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from learnlib.config import Settings
from learnlib.errors import ForbiddenOrigin, LibraryError, TooLarge

log = logging.getLogger(__name__)

JSON_LIMIT = 1024 * 1024
_SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
_LOOPBACK_NAMES = ("localhost", "127.0.0.1", "[::1]")

# Everything comes from this server, so the pages also work, and stay private, without the internet.
_POLICY = "; ".join(
    [
        "default-src 'self'",
        "script-src 'self' 'unsafe-inline'",  # a static Next.js export starts itself with inline scripts
        "style-src 'self' 'unsafe-inline'",
        "img-src 'self' data: blob:",
        "font-src 'self' data:",
        "worker-src 'self' blob:",
        "object-src 'none'",
        "base-uri 'self'",
        "form-action 'self'",
        "frame-ancestors 'none'",
    ]
)


class Unexpected(LibraryError):
    status, code = 500, "internal"


class Guard:
    """Refuses requests that other web sites make through the user's browser, and bodies that are too large.

    Checking `Host` stops DNS rebinding, where a hostile page renames itself to this address. Checking `Origin`
    stops such a page from sending forms to it.
    """

    def __init__(self, app: ASGIApp, settings: Settings):
        self.app = app
        server = settings.server
        self.hosts: Collection[str] = {h.lower() for h in server.allowed_hosts}
        if not self.hosts and server.is_loopback:
            self.hosts = {*_LOOPBACK_NAMES, _bracketed(server.host.lower())}
        self.origins = {o.rstrip("/").lower() for o in server.cors_origins}
        self.upload_limit = (settings.ingest.max_file_mb * settings.ingest.max_files + 1) * 1024 * 1024

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            if scope["type"] == "lifespan":
                await self.app(scope, receive, send)
            return
        started = False

        async def guarded_send(message: Message) -> None:
            nonlocal started
            if message["type"] == "http.response.start":
                started = True
                headers = MutableHeaders(scope=message)
                headers.setdefault("X-Content-Type-Options", "nosniff")
                headers.setdefault("Referrer-Policy", "no-referrer")
                headers.setdefault("Content-Security-Policy", _POLICY)
                if scope["path"].startswith("/api/"):
                    headers.setdefault("Cache-Control", "no-store")
            await send(message)

        try:
            limit = self.upload_limit if scope["path"].rstrip("/").endswith("/upload") else JSON_LIMIT
            self._check(scope, limit)
            await self.app(scope, _limited(receive, limit), guarded_send)
        except LibraryError as error:
            if started:
                raise
            await _refuse(guarded_send, error)
        except Exception:
            # Handled here and not by the framework, whose answer would lack the headers added above.
            log.exception("error in %s %s", scope["method"], scope["path"])
            if started:
                raise
            await _refuse(guarded_send, Unexpected("Something went wrong. The server's log has the details."))

    def _check(self, scope: Scope, limit: int) -> None:
        headers = Headers(scope=scope)
        host = headers.get("host", "").lower()
        if self.hosts and _without_port(host) not in self.hosts:
            raise ForbiddenOrigin("This address is not allowed. Open the library under its own address.")
        origin = headers.get("origin")
        if origin is not None and scope["method"] not in _SAFE_METHODS:
            same = urlsplit(origin).netloc.lower() == host
            if not same and origin.rstrip("/").lower() not in self.origins:
                raise ForbiddenOrigin("Requests from other web sites are not allowed.")
        length = headers.get("content-length", "")
        if length.isascii() and length.isdigit() and int(length) > limit:
            raise _too_large(limit)


def _limited(receive: Receive, limit: int) -> Receive:
    """Counts what really arrives: the announced length can be missing."""
    received = 0

    async def wrapped() -> Message:
        nonlocal received
        message = await receive()
        if message["type"] == "http.request":
            received += len(message.get("body", b""))
            if received > limit:
                raise _too_large(limit)
        return message

    return wrapped


def _too_large(limit: int) -> TooLarge:
    return TooLarge(f"The request is too large. The limit is {limit // 1024 // 1024} MB.")


def _without_port(host: str) -> str:
    if host.startswith("["):
        return host.partition("]")[0] + "]"
    return host.partition(":")[0]


def _bracketed(host: str) -> str:
    return f"[{host}]" if ":" in host and not host.startswith("[") else host


async def _refuse(send: Send, error: LibraryError) -> None:
    body = json.dumps({"detail": error.message, "code": error.code}).encode()
    await send(
        {
            "type": "http.response.start",
            "status": error.status,
            "headers": [(b"content-type", b"application/json"), (b"connection", b"close")],
        }
    )
    await send({"type": "http.response.body", "body": body})
