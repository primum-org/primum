"""How large the body of a request may be, whatever route takes it.

FastAPI reads a JSON body whole and parses it on the event loop before the route sees it,
so a body of any size keeps the loop, and panic behind it, for as long as it takes. No JSON
body of the API needs more than a few hundred bytes: all are cut at ``MAX_JSON_BYTES``.
The routes that take a file (``uploads``) are left to read it themselves, a piece at a
time, with the limit and the code of their own (``api.uploads.read_body``).
"""

from collections.abc import Collection

from starlette.exceptions import HTTPException
from starlette.types import ASGIApp, Message, Receive, Scope, Send

MAX_JSON_BYTES = 64 * 1024
TOO_LARGE = 413


class BodyLimit:
    """Refuses with 413 the body of an HTTP request once it is past ``MAX_JSON_BYTES``,
    unless its route (method and path) is one of ``uploads``."""

    def __init__(self, app: ASGIApp, uploads: Collection[tuple[str, str]]) -> None:
        self._app = app
        self._uploads = uploads

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or (scope["method"], scope["path"]) in self._uploads:
            await self._app(scope, receive, send)
            return
        left = MAX_JSON_BYTES

        async def limited() -> Message:
            nonlocal left
            message = await receive()
            left -= len(message.get("body", b""))
            if left < 0:
                # Raised to whoever reads the body, inside the application, so that it is
                # answered as every error of the API is.
                raise HTTPException(TOO_LARGE)
            return message

        await self._app(scope, limited, send)
