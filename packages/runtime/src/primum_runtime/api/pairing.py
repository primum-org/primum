"""Pairing over HTTP: who may use the API, and the routes a device pairs through.

Every route of the API but these asks for a paired device (``paired``): its token, in the
cookie a browser keeps or in ``Authorization: Bearer`` for a program. Nothing is seen and
nothing is commanded without it, panic included. A service started with ``--no-pairing``
asks for nothing: that is for a laptop, never for a board.

A service given a session token (``PRIMUM_SESSION_TOKEN``) is a part of the program that
started it: it lets in who sends that token, the same two ways, and nobody pairs with it.

The cookie is ``HttpOnly`` (the page's code never reads it) and ``SameSite=Strict`` (another
site's page cannot make the browser send it, in a request or in a WebSocket). ``SameSite``
tells sites apart, not ports: a page served from another port of the board is the same
site. So a request that says where it comes from (``Origin``, which a browser always sends
across origins and with a WebSocket) must come from the service's own page.

One other page is let in: a page of the computer its browser runs on
(``primum_runtime.api.origins``), which is a program of that computer and pairs as one. It
sends the token itself, never by the cookie: ``Authorization: Bearer`` in a request and,
since a browser gives a WebSocket no headers, as one of the protocols it offers
(``primum.bearer.<token>``, beside ``primum``).
"""

import hmac
from typing import Annotated

from fastapi import APIRouter, Depends, Response, WebSocketException
from starlette.requests import HTTPConnection

from primum_runtime.api.models import (
    ERROR_RESPONSES,
    DeviceBody,
    PairedBody,
    PairingBody,
    PairingRequest,
)
from primum_runtime.api.origins import is_own, of_this_computer
from primum_runtime.errors import ErrorCode, PrimumError
from primum_runtime.pairing import Device, Pairing

router = APIRouter(prefix="/api/pairing", responses=ERROR_RESPONSES)
COOKIE = "primum_session"
# As long as a browser keeps a cookie (they cap it near 400 days); it is given again each
# time the page asks whether it is paired, so a device in use never runs out.
COOKIE_MAX_AGE_S = 400 * 24 * 60 * 60
_BEARER = "bearer "
# The close code of a WebSocket for a request that is refused (RFC 6455, 1008).
WS_POLICY_VIOLATION = 1008
# What a page offers as the protocols of a WebSocket to send its token: this one, which
# the service takes, and its token after ``WS_BEARER``.
WS_PROTOCOL = "primum"
WS_BEARER = "primum.bearer."


def _pairing(connection: HTTPConnection) -> Pairing | None:
    pairing: Pairing | None = connection.app.state.pairing
    return pairing


def _sent(connection: HTTPConnection) -> str | None:
    """The token whoever asks sent itself, as a program does: a browser adds it to nothing
    by its own."""
    authorization = connection.headers.get("authorization", "")
    if authorization.lower().startswith(_BEARER):
        return authorization[len(_BEARER) :].strip()
    for offered in connection.scope.get("subprotocols", ()):
        if offered.startswith(WS_BEARER):
            token: str = offered[len(WS_BEARER) :]
            return token
    return None


def _token(connection: HTTPConnection) -> str | None:
    sent = _sent(connection)
    return connection.cookies.get(COOKIE) if sent is None else sent


def protocol(connection: HTTPConnection) -> str | None:
    """The protocol to open a WebSocket with: a browser that offered some closes one that
    is opened with none of them."""
    return WS_PROTOCOL if WS_PROTOCOL in connection.scope.get("subprotocols", ()) else None


def _device(connection: HTTPConnection) -> Device | None:
    pairing = _pairing(connection)
    token = _token(connection)
    return None if pairing is None or token is None else pairing.device(token)


def _session(connection: HTTPConnection) -> str | None:
    session: str | None = connection.app.state.session_token
    return session


def _open(connection: HTTPConnection) -> bool:
    """Whether this service asks nothing of anyone."""
    return _pairing(connection) is None and _session(connection) is None


def _known(connection: HTTPConnection) -> bool:
    """Whether whoever asks is let in: the holder of the session token of a service that
    has one, a paired device of any other."""
    session = _session(connection)
    if session is None:
        return _device(connection) is not None
    token = _token(connection)
    return token is not None and hmac.compare_digest(token.encode(), session.encode())


def paired(connection: HTTPConnection) -> None:
    """Refuse whoever is not a paired device, or does not hold the session token:
    ``pairing.required`` (401), or a WebSocket that is not opened."""
    if _open(connection):
        return
    refused = None
    if not _known(connection):
        refused = PrimumError(ErrorCode.PAIRING_REQUIRED)
    elif not _from_where_it_may(connection):
        refused = PrimumError(ErrorCode.REQUEST_ORIGIN_REFUSED)
    if refused is None:
        return
    if connection.scope["type"] == "websocket":
        raise WebSocketException(code=WS_POLICY_VIOLATION)
    raise refused


def still_paired(connection: HTTPConnection) -> bool:
    """Whether whoever opened ``connection`` would be let in now. A WebSocket is let in
    once and stays open: it asks this before it goes on sending."""
    return _open(connection) or _known(connection)


def unpairings(connection: HTTPConnection) -> int:
    """How many devices this service has forgotten: another number than the one a
    connection last saw means it should ask whether it is ``still_paired``."""
    count: int = connection.app.state.unpairings
    return count


def _forgotten(connection: HTTPConnection) -> None:
    """A device was forgotten: the connections it has open are told to look, now."""
    connection.app.state.unpairings += 1
    connection.app.state.tell_the_state()


def _from_where_it_may(connection: HTTPConnection) -> bool:
    """Whether a request that says where it comes from comes from this service's page, or
    from a page of the computer its browser runs on that sent the token itself: the cookie
    is for the service's own page only. A program says nothing, and has the token because
    it paired."""
    origin = connection.headers.get("origin")
    if origin is None or is_own(origin, connection.headers.get("host")):
        return True
    return _sent(connection) is not None and of_this_computer(origin)


def _on(connection: HTTPConnection) -> Pairing:
    pairing = _pairing(connection)
    if pairing is None:
        raise PrimumError(ErrorCode.PAIRING_OFF)
    return pairing


type PairingDep = Annotated[Pairing, Depends(_on)]
type DeviceDep = Annotated[Device | None, Depends(_device)]


@router.get("")
async def status(connection: HTTPConnection, response: Response, device: DeviceDep) -> PairingBody:
    """Whether this service asks for pairing, and whether whoever asks is paired. The
    holder of a session token is asked for nothing; anyone else there is, though nobody
    pairs with such a service."""
    token = connection.cookies.get(COOKIE)
    if device is not None and token is not None:
        _keep(response, token)
    return PairingBody(
        required=not _open(connection) and not (_session(connection) and _known(connection)),
        device=None if device is None else DeviceBody.of(device, device),
    )


@router.post("")
async def pair(body: PairingRequest, response: Response, pairing: PairingDep) -> PairedBody:
    """Pair with the board's code. The token comes once, here: in the cookie for a browser,
    in the body for a program."""
    device, token = pairing.pair(body.code, body.name)
    _keep(response, token)
    return PairedBody(token=token, device=DeviceBody.of(device, device))


@router.delete("", dependencies=[Depends(paired)])
async def unpair(
    connection: HTTPConnection, response: Response, pairing: PairingDep, device: DeviceDep
) -> PairingBody:
    """Forget the device that asks."""
    if device is not None:
        pairing.forget(device.id)
        _forgotten(connection)
    response.delete_cookie(COOKIE)
    return PairingBody(required=True, device=None)


@router.get("/devices", dependencies=[Depends(paired)])
async def devices(pairing: PairingDep, device: DeviceDep) -> list[DeviceBody]:
    return [DeviceBody.of(each, device) for each in pairing.devices()]


@router.delete("/devices/{device_id}", dependencies=[Depends(paired)])
async def forget(
    connection: HTTPConnection, device_id: str, pairing: PairingDep, device: DeviceDep
) -> list[DeviceBody]:
    """Forget a device, lost or no longer wanted: its token is worth nothing from now on,
    and what it has open is closed."""
    pairing.forget(device_id)
    _forgotten(connection)
    return [DeviceBody.of(each, device) for each in pairing.devices()]


def _keep(response: Response, token: str) -> None:
    response.set_cookie(
        COOKIE, token, max_age=COOKIE_MAX_AGE_S, httponly=True, samesite="strict", path="/"
    )
