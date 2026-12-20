"""What every test of the runtime runs under."""

import asyncio
import sys

# On Windows the service runs on the event loop that can watch the inputs of the simulated
# board (`cli`): the tests run the app on that one too, not on the default of the system,
# which cannot.
if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
