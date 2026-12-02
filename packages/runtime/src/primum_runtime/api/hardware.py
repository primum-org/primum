"""The boards and the drivers this version knows, over HTTP.

A screen that edits the hardware of a project offers the pins of its board and the options
of each element type from here. It is what the board checks its projects against
(``projects.open_projects``), so what a screen offers is what the board accepts.
"""

from fastapi import APIRouter, Depends, Request

from primum_runtime.api.models import ERROR_RESPONSES, KnownHardwareBody
from primum_runtime.api.pairing import paired

router = APIRouter(prefix="/api", dependencies=[Depends(paired)], responses=ERROR_RESPONSES)


@router.get("/hardware")
async def known_hardware(request: Request) -> KnownHardwareBody:
    """The board profiles and the driver manifests of this version, as their files are."""
    body: KnownHardwareBody = request.app.state.hardware
    return body
