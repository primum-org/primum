"""HTTP and WebSocket routes.

Every handler is ``async``: they run on the event loop's thread, one at a time, so the
controller and the broadcaster are never used from two threads (FastAPI runs plain ``def``
handlers in a thread pool).
"""

import asyncio
import contextlib
import time
from collections.abc import Callable
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, WebSocket, WebSocketDisconnect
from starlette.requests import HTTPConnection

from primum_runtime.api.broadcast import StateBroadcaster, Subscription
from primum_runtime.api.deploy import Deployment
from primum_runtime.api.models import (
    ERROR_RESPONSES,
    OutputCommand,
    PackageChoice,
    PackagesBody,
    StateBody,
    TraceBody,
    VariableValue,
)
from primum_runtime.api.pairing import (
    WS_POLICY_VIOLATION,
    paired,
    protocol,
    still_paired,
    unpairings,
)
from primum_runtime.api.projects import ProjectStore
from primum_runtime.api.uploads import read_body
from primum_runtime.control import Controller, State
from primum_runtime.deployed import MAX_BYTES
from primum_runtime.errors import ErrorCode
from primum_runtime.trace import Trace

# Nothing here is seen or commanded but by a paired device, panic included.
router = APIRouter(prefix="/api", dependencies=[Depends(paired)], responses=ERROR_RESPONSES)
# How long the WebSocket of the state stays silent at most. Whoever listens takes three of
# these without a word for a board that is gone (docs/specs/events.md).
BEAT_S = 2.0
WS_NORMAL = 1000  # the close code of a WebSocket that ends as it should (RFC 6455)


def _deployment(request: Request) -> Deployment:
    deployment: Deployment = request.app.state.deployment
    return deployment


def _controller(request: Request) -> Controller:
    # Asked for at each request: activating a package makes a new one.
    return _deployment(request).controller


type DeploymentDep = Annotated[Deployment, Depends(_deployment)]


type ControllerDep = Annotated[Controller, Depends(_controller)]


def _said(connection: HTTPConnection) -> Callable[[State], StateBody]:
    """How a state is told to whoever asks: with what the service knows besides it."""
    store: ProjectStore = connection.app.state.projects
    return lambda state: StateBody.of(state, store.changes)


type SaidDep = Annotated[Callable[[State], StateBody], Depends(_said)]


@router.get("/status")
async def status(controller: ControllerDep, said: SaidDep) -> StateBody:
    return said(controller.state())


@router.put("/outputs/{output_id}")
async def command_output(
    output_id: str, command: OutputCommand, controller: ControllerDep, said: SaidDep
) -> StateBody:
    """``output_id`` is the ``id`` the state gives the output."""
    controller.command(output_id, command.action, command.arguments, command.durationMs)
    return said(controller.state())


@router.delete("/outputs/{output_id}")
async def release_output(output_id: str, controller: ControllerDep, said: SaidDep) -> StateBody:
    """Let go of an output a person commanded: it goes back to what the sequences say."""
    controller.release(output_id)
    return said(controller.state())


@router.post("/sequences/{sequence_id}/start")
async def start_sequence(sequence_id: str, controller: ControllerDep, said: SaidDep) -> StateBody:
    controller.start_sequence(sequence_id)
    return said(controller.state())


@router.post("/sequences/{sequence_id}/stop")
async def stop_sequence(sequence_id: str, controller: ControllerDep, said: SaidDep) -> StateBody:
    controller.stop_sequence(sequence_id)
    return said(controller.state())


@router.put("/variables/{variable_id}")
async def set_variable(
    variable_id: str, body: VariableValue, controller: ControllerDep, said: SaidDep
) -> StateBody:
    """Give a variable of the package a value. Commands that start from now on read it."""
    controller.set_variable(variable_id, body.value)
    return said(controller.state())


@router.post("/events/{event_id}/fire")
async def fire_event(event_id: str, controller: ControllerDep, said: SaidDep) -> StateBody:
    """Make an event of the package happen: one whose source is ``ui`` or ``api``. An event
    that listens to an element only happens when the element says so."""
    controller.fire_event(event_id)
    return said(controller.state())


@router.post("/panic")
async def panic(controller: ControllerDep, said: SaidDep) -> StateBody:
    controller.panic()
    return said(controller.state())


@router.delete("/panic")
async def release_panic(controller: ControllerDep, said: SaidDep) -> StateBody:
    controller.release_panic()
    return said(controller.state())


@router.get("/package")
async def packages(deployment: DeploymentDep) -> PackagesBody:
    """The package that runs, the one before it and the one stored to be activated."""
    return PackagesBody.of(deployment)


@router.put("/package")
async def store_package(request: Request, deployment: DeploymentDep) -> PackagesBody:
    """Give the board a package (the body is the ``.package.json``, as ``primum build``
    writes it). It is checked against this board and kept, and nothing that runs changes:
    activating it is another request, that names it by its hash."""
    await deployment.store(await read_body(request, MAX_BYTES, ErrorCode.PACKAGE_TOO_LARGE))
    return PackagesBody.of(deployment)


@router.post("/package/activate")
async def activate_package(body: PackageChoice, deployment: DeploymentDep) -> PackagesBody:
    """Run a package the board keeps, named by its hash: the one stored last, or the one
    before the active one. Everything stops and every output goes to its safe state first."""
    await deployment.activate(body.hash)
    return PackagesBody.of(deployment)


@router.post("/package/rollback")
async def rollback_package(deployment: DeploymentDep) -> PackagesBody:
    """Run again the package that ran before the active one."""
    await deployment.rollback()
    return PackagesBody.of(deployment)


@router.get("/trace")
async def trace(request: Request, after: Annotated[int, Query(ge=0)] = 0) -> TraceBody:
    """What the board did, oldest first: the entries numbered above ``after`` that are still
    kept (all of them without it)."""
    kept: Trace = request.app.state.trace
    return TraceBody.of(kept, after)


@router.websocket("/trace/ws")
async def trace_updates(websocket: WebSocket, after: int = 0) -> None:
    """Send the entries above ``after`` that are kept, at once and also if there are none,
    then each new one as it is noted, until either side closes. Each message is as
    ``GET /api/trace`` answers. A negative ``after`` is refused: the connection is closed."""
    kept: Trace = websocket.app.state.trace
    broadcaster: StateBroadcaster = websocket.app.state.broadcaster
    if after < 0:  # refused, as GET /api/trace refuses it: never taken as something else
        await websocket.close(code=WS_POLICY_VIOLATION)
        return
    await websocket.accept(subprotocol=protocol(websocket))
    news = asyncio.Event()
    news.set()  # what is there already
    unsubscribe = kept.subscribe(news.set)
    # The service stopping ends the feed: the broadcaster of states says when.
    stopping = broadcaster.subscribe()
    tasks = {
        asyncio.create_task(_send_trace(websocket, kept, news, after)),
        asyncio.create_task(_wait_for_disconnect(websocket)),
    }
    ending = asyncio.create_task(_wait_for_the_end(websocket, stopping))
    try:
        done, pending = await asyncio.wait({*tasks, ending}, return_when=asyncio.FIRST_COMPLETED)
        for task in pending:
            task.cancel()
        for task in done:
            task.result()  # re-raise what went wrong, if anything
        code = ending.result() if ending in done else WS_NORMAL
        with contextlib.suppress(RuntimeError):  # the client is gone already
            await websocket.close(code=code)
    finally:
        unsubscribe()
        stopping.close()


async def _send_trace(websocket: WebSocket, kept: Trace, news: asyncio.Event, after: int) -> None:
    """A slow client is never waited for by the controller: it is sent, when it can take
    it, whatever is kept above the last entry it has."""
    # Asked for what follows an entry this trace never reached: what the client has is of
    # another trace (the service restarted). It is sent this one from its start.
    sent = after if after <= kept.last else 0
    first = True
    try:
        while True:
            await news.wait()
            news.clear()
            body = TraceBody.of(kept, sent)
            # The first message always goes, also with nothing in it: a client that asks
            # for what follows an entry this trace never reached (the service restarted)
            # must be told where the trace is, not left waiting for that entry.
            if body.entries or first:
                await websocket.send_json(body.model_dump())
            if body.entries:
                sent = body.entries[-1].number
            first = False
    except WebSocketDisconnect:
        return


async def _wait_for_the_end(websocket: WebSocket, stopping: Subscription) -> int:
    """Wait until this connection must be closed, and say with which code: the service is
    stopping, or its device was forgotten. A device forgotten here is noticed at once (a
    state is published for it); one forgotten from outside, with ``primum-pairing
    --renew``, within a beat, whether states are being said or not."""
    beat_s: float = websocket.app.state.beat_s
    watch = _PairingWatch(websocket)
    while True:
        # Woken by every state, and after a beat without one.
        with contextlib.suppress(TimeoutError):
            if await asyncio.wait_for(stopping.next(), beat_s) is None:
                return WS_NORMAL
        if watch.forgotten():
            return WS_POLICY_VIOLATION


class _PairingWatch:
    """Whether the device of an open WebSocket has been forgotten, asked without reading
    the devices each time something is sent: once the service says it forgot one, and
    once every beat by the clock, however much is said meanwhile, since a code renewed
    from the board is another process's doing and nothing here is told."""

    def __init__(self, websocket: WebSocket) -> None:
        self._websocket = websocket
        self._seen = unpairings(websocket)
        self._beat_s: float = websocket.app.state.beat_s
        self._look_at = time.monotonic() + self._beat_s

    def forgotten(self) -> bool:
        count, now = unpairings(self._websocket), time.monotonic()
        if count == self._seen and now < self._look_at:
            return False
        self._seen, self._look_at = count, now + self._beat_s
        return not still_paired(self._websocket)


@router.websocket("/ws")
async def state_updates(websocket: WebSocket) -> None:
    """Send the current state on connect, then every new state, until either side closes.
    When nothing changes for ``BEAT_S``, the state is sent again: a board that is frozen
    or out of reach closes nothing, and whoever listens can only tell by its silence."""
    deployment: Deployment = websocket.app.state.deployment
    broadcaster: StateBroadcaster = websocket.app.state.broadcaster
    await websocket.accept(subprotocol=protocol(websocket))
    # Subscribed before the current state is read, so no change falls in between.
    subscription = broadcaster.subscribe()
    tasks = {
        asyncio.create_task(_send_states(websocket, deployment, subscription)),
        asyncio.create_task(_wait_for_disconnect(websocket)),
    }
    try:
        done, pending = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        for task in pending:
            task.cancel()
        for task in done:
            task.result()  # re-raise what went wrong, if anything
    finally:
        subscription.close()


async def _send_states(
    websocket: WebSocket, deployment: Deployment, subscription: Subscription
) -> None:
    beat_s: float = websocket.app.state.beat_s
    state: State | None = deployment.controller.state()
    watch = _PairingWatch(websocket)
    try:
        while state is not None:
            if watch.forgotten():
                await websocket.close(code=WS_POLICY_VIOLATION)
                return
            await websocket.send_json(_said(websocket)(state).model_dump())
            try:
                state = await asyncio.wait_for(subscription.next(), beat_s)
            except TimeoutError:
                # Nothing changed: the state is said again. Asked of what runs now, which
                # may be another controller than when this connection opened.
                state = deployment.controller.state()
    except WebSocketDisconnect:
        return  # the client left while a state was being sent
    await websocket.close()  # the service is stopping


async def _wait_for_disconnect(websocket: WebSocket) -> None:
    # The client sends nothing; reading is how a closed connection is noticed.
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        return
