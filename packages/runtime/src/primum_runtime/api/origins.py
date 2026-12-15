"""Pages of another origin: which ones a browser is told it may use the API from.

A browser lets a page read only what its own origin serves, unless the service says
otherwise. This service says so to one kind of page: one served by the computer the browser
runs on (``127.0.0.1``, ``localhost``). Such a page is a program of that computer, as
Primum Studio is, whose window shows the page of its local board and asks other boards
from there. A program can ask a board anything without a browser; its page is let do the
same, and no more: it is paired as a program is, by a token it sends itself
(``primum_runtime.api.pairing``). The cookie of a paired browser never crosses origins.

A page of any other site is told nothing, as before: a browser does not let it read an
answer, nor send JSON or a token. ``Origin`` is written by the browser, not by the page.
"""

from ipaddress import ip_address
from urllib.parse import urlsplit

from starlette.datastructures import Headers, MutableHeaders
from starlette.responses import Response
from starlette.types import ASGIApp, Message, Receive, Scope, Send

API = "/api/"
METHODS = "GET, POST, PUT, DELETE"
# What a page sends that a browser asks leave for: its token, and the type of a JSON body.
HEADERS = "Authorization, Content-Type"
# What a page may read of an answer beyond its body: the name of a project file.
EXPOSED = "Content-Disposition"
# How long a browser keeps the leave it was given before asking again, in seconds.
MAX_AGE_S = 600
NO_CONTENT = 204
_LOCALHOST = "localhost"


def is_own(origin: str, host: str | None) -> bool:
    """Whether ``origin`` is the page this service serves, asked for as ``host``."""
    return urlsplit(origin).netloc == host


def of_this_computer(origin: str) -> bool:
    """Whether a page of ``origin`` is served by the computer its browser runs on. An
    origin that names nothing (``null``: a file, a sandboxed frame) is not."""
    try:
        host = urlsplit(origin).hostname
    except ValueError:
        return False
    if not host:
        return False
    if host == _LOCALHOST or host.endswith("." + _LOCALHOST):
        return True
    try:
        return ip_address(host).is_loopback
    except ValueError:
        return False


class OtherOrigins:
    """Tells a browser that a page of the computer it runs on may use the API: answers the
    leave it asks before a request (``OPTIONS``), and marks the answers. Every other
    request goes through as it came."""

    def __init__(self, app: ASGIApp) -> None:
        self._app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        origin = _other_origin(scope)
        if origin is None:
            await self._app(scope, receive, send)
            return
        asked = Headers(scope=scope)
        if scope["method"] == "OPTIONS" and "access-control-request-method" in asked:
            leave = {
                "Access-Control-Allow-Origin": origin,
                "Access-Control-Allow-Methods": METHODS,
                "Access-Control-Allow-Headers": HEADERS,
                "Access-Control-Max-Age": str(MAX_AGE_S),
                "Vary": "Origin",
            }
            await Response(status_code=NO_CONTENT, headers=leave)(scope, receive, send)
            return

        async def marked(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                headers["Access-Control-Allow-Origin"] = origin
                headers["Access-Control-Expose-Headers"] = EXPOSED
                headers.add_vary_header("Origin")
            await send(message)

        await self._app(scope, receive, marked)


def _other_origin(scope: Scope) -> str | None:
    """The origin of a request of the API that a page of this computer, not this service's
    own, makes; nothing for any other request."""
    if scope["type"] != "http" or not scope["path"].startswith(API):
        return None
    headers = Headers(scope=scope)
    origin = headers.get("origin")
    if origin is None or is_own(origin, headers.get("host")) or not of_this_computer(origin):
        return None
    return origin
