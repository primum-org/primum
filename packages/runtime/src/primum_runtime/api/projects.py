"""The projects the board keeps, over HTTP (``docs/specs/projects-on-the-board.md``).

A project is given as a ``.primum`` file, read with its problems, and changed by operations
of ``core``. None of it touches what runs: a package is what the board runs. One is built
from a project and stored, to be activated as any other (``api.deploy``, decision 0033).
"""

import asyncio
from collections.abc import Callable
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Request
from fastapi.responses import Response

from primum_core.preview import Preview
from primum_runtime.api.deploy import Deployment
from primum_runtime.api.models import (
    ERROR_RESPONSES,
    KeptProjectBody,
    PackagesBody,
    PreviewBody,
    ProjectBody,
    ProjectOperation,
    ProjectRevision,
    ProjectsBody,
    RefusalBody,
)
from primum_runtime.api.pairing import paired
from primum_runtime.api.uploads import read_body
from primum_runtime.control import Wall
from primum_runtime.errors import ErrorCode
from primum_runtime.projects import MAX_BYTES, SUFFIX, Kept, Project, Projects

ARCHIVE_TYPE = "application/zip"
# A refusal says why with the issues of ``core``, besides its code.
_REFUSALS: dict[int | str, dict[str, object]] = {422: {"model": RefusalBody}}

router = APIRouter(prefix="/api", dependencies=[Depends(paired)], responses=ERROR_RESPONSES)


class ProjectStore:
    """The projects of the board, for the event loop: reading and checking a project takes
    time in proportion to its size, so every call is made on another thread (panic never
    waits behind one). The projects themselves make their changes one at a time: a request
    that is cancelled leaves its thread working, and nothing here could hold the next."""

    def __init__(self, projects: Projects, changed: Callable[[], None], wall: Wall) -> None:
        self._projects = projects
        self._changed = changed
        self._wall = wall  # the time, when it can be trusted: when a project was changed
        # How many changes there have been: told with the state, so that whoever shows the
        # projects knows to read them again.
        self.changes = 0

    def settle(self) -> None:
        self._projects.settle()

    async def all(self) -> tuple[Kept, ...]:
        return await asyncio.to_thread(self._projects.all)

    async def get(self, project: UUID) -> Project:
        return await asyncio.to_thread(self._projects.get, project)

    async def archive(self, project: UUID) -> bytes:
        return await asyncio.to_thread(self._projects.archive, project)

    async def store(self, content: bytes, replace: str | None) -> Project:
        stored = await asyncio.to_thread(self._projects.store, content, replace, self._wall())
        self._tell()
        return stored

    async def apply(self, project: UUID, revision: str, operation: object) -> Project:
        apply, at = self._projects.apply, self._wall()
        after = await asyncio.to_thread(apply, project, revision, operation, at)
        if after.kept.revision != revision:
            self._tell()
        return after

    async def build(self, project: UUID, revision: str) -> bytes:
        return await asyncio.to_thread(self._projects.build, project, revision)

    async def preview(self, project: UUID, sequence: UUID) -> tuple[Kept, Preview]:
        return await asyncio.to_thread(self._projects.preview, project, sequence)

    def _tell(self) -> None:
        self.changes += 1
        self._changed()


def _store(request: Request) -> ProjectStore:
    store: ProjectStore = request.app.state.projects
    return store


type StoreDep = Annotated[ProjectStore, Depends(_store)]


@router.get("/projects")
async def projects(store: StoreDep) -> ProjectsBody:
    """The projects the board keeps, by name."""
    return ProjectsBody(projects=[KeptProjectBody.of(kept) for kept in await store.all()])


@router.put("/projects", responses=_REFUSALS)
async def store_project(
    request: Request, store: StoreDep, replace: str | None = None
) -> ProjectBody:
    """Give the board a project (the body is its ``.primum`` file). It is kept as it is,
    problems included, and nothing that runs changes. A project the board already keeps is
    replaced only when ``replace`` is the revision it has now."""
    content = await read_body(request, MAX_BYTES, ErrorCode.PROJECT_TOO_LARGE)
    return ProjectBody.read(await store.store(content, replace))


@router.get("/projects/{project_id}")
async def project(project_id: UUID, store: StoreDep) -> ProjectBody:
    """A project the board keeps: its files and its problems."""
    return ProjectBody.read(await store.get(project_id))


@router.get("/projects/{project_id}/archive", response_class=Response)
async def project_archive(project_id: UUID, store: StoreDep) -> Response:
    """The ``.primum`` file of a project the board keeps, to take it elsewhere."""
    content = await store.archive(project_id)
    name = {"Content-Disposition": f'attachment; filename="{project_id}{SUFFIX}"'}
    return Response(content, media_type=ARCHIVE_TYPE, headers=name)


@router.post("/projects/{project_id}/operations", responses=_REFUSALS)
async def apply_operation(project_id: UUID, body: ProjectOperation, store: StoreDep) -> ProjectBody:
    """Change a project with an operation (``docs/specs/operations.md``), made on the
    revision the caller saw. The answer is the project after it, with its new revision."""
    return ProjectBody.read(await store.apply(project_id, body.revision, body.operation))


@router.get("/projects/{project_id}/sequences/{sequence_id}/preview", responses=_REFUSALS)
async def sequence_preview(project_id: UUID, sequence_id: UUID, store: StoreDep) -> PreviewBody:
    """What a sequence of a project does started on its own: the level of each element it
    commands over time, worked out and moving nothing (``docs/specs/preview.md``)."""
    kept, preview = await store.preview(project_id, sequence_id)
    return PreviewBody.of(kept, preview)


@router.post("/projects/{project_id}/package", responses=_REFUSALS)
async def build_package(
    project_id: UUID, body: ProjectRevision, store: StoreDep, request: Request
) -> PackagesBody:
    """Build the package of a project the board keeps, as the caller saw it, and store it
    as any package given to the board: checked against this board and kept to be
    activated, which is another request. Nothing that runs changes."""
    deployment: Deployment = request.app.state.deployment
    deployment.takes_packages()
    await deployment.store(await store.build(project_id, body.revision), body.revision)
    return PackagesBody.of(deployment)
