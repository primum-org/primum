"""``primum-runtime``: start the service with uvicorn.

uvicorn handles `SIGINT` and `SIGTERM` by shutting the application down, which closes the HAL
and applies the safe state (decision 0010). `SIGKILL` cannot be handled.

A program that starts the service as a part of itself (Primum Studio) cannot always stop it:
it may be killed, or fail. With ``--stop-with-stdin`` the service stops when its standard
input is closed, which the system does for that program however it ends, and which is the
same on Linux, macOS and Windows.
"""

import logging
import os
import sys
import threading
from collections.abc import Sequence

import uvicorn

from primum_runtime.api import create_app
from primum_runtime.config import parse_config
from primum_runtime.errors import PrimumError

log = logging.getLogger(__name__)

# Exit status when the service could not start, or stopped without the safe state.
EXIT_FAILED = 1
# The inputs are listened to by watching a descriptor (``add_reader``), which the event loop
# uvicorn takes on Windows cannot do: there the service runs on the one that can. Elsewhere
# uvicorn chooses, as before.
_LOOP = "asyncio:SelectorEventLoop" if sys.platform == "win32" else "auto"
# How long a service whose standard input was closed is given to stop as it should, with
# every output safe, before it is ended as it is: a service that hangs must not be left
# behind either.
STOP_GRACE_S = 10.0


def main(argv: Sequence[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s %(message)s")
    try:
        config = parse_config(sys.argv[1:] if argv is None else argv, os.environ)
    except PrimumError as error:
        log.error("invalid configuration: %s", error)
        return EXIT_FAILED
    app = create_app(config)
    server = uvicorn.Server(
        uvicorn.Config(app, host=config.host, port=config.port, log_config=None, loop=_LOOP)
    )
    if config.stop_with_stdin:
        stop_with_stdin(server)
    # On SIGINT or SIGTERM, uvicorn shuts the app down and then re-raises the signal, so the
    # process ends by it (what systemd expects) and never returns here; the lifespan has
    # already logged whether the safe state was applied.
    try:
        server.run()
    except SystemExit as exit_:
        # A startup that fails (the HAL refuses the claim, the port is taken): uvicorn logs it
        # and exits by itself, with a status of its own. One status says "could not start".
        log.error("the service could not start (uvicorn exited with %s)", exit_.code)
        return EXIT_FAILED
    # A failed shutdown is logged by uvicorn, which then returns normally: the exit status
    # says whether the outputs were left in their safe state.
    stopped_safely: bool = app.state.stopped_safely
    return 0 if server.started and stopped_safely else EXIT_FAILED


def stop_with_stdin(server: uvicorn.Server, grace_s: float = STOP_GRACE_S) -> None:
    """Have ``server`` stop once standard input is closed, on a thread of its own: reading
    it waits, and an event loop cannot watch it on Windows."""
    threading.Thread(target=_watch_stdin, args=(server, grace_s), name="stdin", daemon=True).start()


def _watch_stdin(server: uvicorn.Server, grace_s: float) -> None:
    # No standard input at all is one that is closed: nobody holds the other end.
    source = None if sys.stdin is None else sys.stdin.buffer
    try:
        while source is not None and source.read(1):
            pass  # what is written to it says nothing: only its end does
    except (OSError, ValueError):
        pass  # it cannot be read any more: closed, in another way
    log.info("standard input is closed: who started the service is gone, stopping")
    # As SIGTERM does: the app shuts down, the HAL is closed and the safe state applied.
    server.should_exit = True
    forced = threading.Timer(grace_s, _end_as_it_is)
    forced.daemon = True  # a service that stopped in time ends without waiting for it
    forced.start()


def _end_as_it_is() -> None:
    log.error("the service did not stop in time: ended as it is")
    logging.shutdown()
    os._exit(EXIT_FAILED)
