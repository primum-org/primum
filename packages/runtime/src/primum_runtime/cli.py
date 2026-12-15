"""``primum-runtime``: start the service with uvicorn.

uvicorn handles `SIGINT` and `SIGTERM` by shutting the application down, which closes the HAL
and applies the safe state (decision 0010). `SIGKILL` cannot be handled.
"""

import logging
import os
import sys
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
