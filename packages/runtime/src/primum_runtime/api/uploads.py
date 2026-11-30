"""The body of a request that gives the board a file."""

from fastapi import Request

from primum_runtime.errors import ErrorCode, PrimumError


async def read_body(request: Request, max_bytes: int, too_large: ErrorCode) -> bytes:
    """The body of a request, refused with ``too_large`` (``max_bytes``) as soon as it is
    past what it may be: never read whole first."""
    content = bytearray()
    async for chunk in request.stream():
        content += chunk
        if len(content) > max_bytes:
            raise PrimumError(too_large, {"max_bytes": max_bytes})
    return bytes(content)
