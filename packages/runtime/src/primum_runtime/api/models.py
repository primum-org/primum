"""Request and response bodies of the HTTP API (pydantic at this edge only, decision 0008)."""

from pathlib import PurePosixPath
from typing import TYPE_CHECKING, Literal

from pydantic import BaseModel, ConfigDict, Field

from primum_core.errors import Issue
from primum_core.preview import Preview
from primum_core.scopes import ROOT, Takeable
from primum_runtime.control import State
from primum_runtime.errors import ErrorParam, PrimumError
from primum_runtime.pairing import MAX_NAME, Device
from primum_runtime.projects import Kept, Project
from primum_runtime.shipped import Shipped
from primum_runtime.trace import Entry, Trace

if TYPE_CHECKING:  # deploy imports nothing of this module, but it is the API's own
    from primum_runtime.api.deploy import Deployment


# The largest file of a project sent as text with the project. A show of 3000 clips is a
# few hundred kilobytes; what is larger is no file a screen edits, and an answer is written
# on the event loop, where panic waits behind it.
MAX_TEXT_BYTES = 512 * 1024


class _Body(BaseModel):
    # Strict: "yes" or 1 are not booleans, and unknown fields are mistakes, not extensions.
    model_config = ConfigDict(strict=True, extra="forbid", frozen=True)


class OutputCommand(_Body):
    """One of the actions of the output's driver, with the arguments it takes by name:
    ``{"action": "on"}``, ``{"action": "set", "arguments": {"level": 40}}``."""

    action: str
    arguments: dict[str, int | float | bool | str] = Field(default_factory=dict)
    # A test: after this long the output goes to rest on its own. Its limits are the
    # controller's, answered with their own code.
    durationMs: int | None = None  # noqa: N815 (the name in the JSON body)


class VariableValue(_Body):
    """The value to give a variable: ``{"value": 40}``. Of its type and within its limits,
    which are the controller's to check, answered with their own codes."""

    value: int | float | bool | str


class OutputStateBody(_Body):
    id: str  # what the output is commanded by: PUT /api/outputs/{id}
    name: str
    on: bool
    level: float
    actions: list[str]
    remainingMs: int | None  # noqa: N815 (the name in the JSON body)
    restFailed: bool  # noqa: N815
    # Who commands it: "manual", "test", "sequence", or nobody (it rests).
    controlledBy: str | None  # noqa: N815


class InputStateBody(_Body):
    id: str
    name: str
    active: bool
    lostEvents: int  # noqa: N815 (changes that never arrived, and so started nothing)


class EventStateBody(_Body):
    id: str  # what it is fired by, unless its source is an element: POST /api/events/{id}/fire
    name: str
    source: str  # "element", "ui" or "api"


class ScheduleStateBody(_Body):
    id: str
    name: str
    open: bool | None  # whether one of its windows is open now; null while the time is not known


class AutomationStateBody(_Body):
    id: str
    name: str
    enabled: bool
    # What went wrong the last time something it waits for happened, as an error is told.
    problem: "ErrorBody | None"


class SequenceStateBody(_Body):
    id: str  # what it is started and stopped by: POST /api/sequences/{id}/start
    name: str
    running: bool


class VariableStateBody(_Body):
    id: str  # what it is set by: PUT /api/variables/{id}
    name: str
    type: str
    value: int | float | bool | str
    min: float | None
    max: float | None
    setting: bool
    persistent: bool  # kept across a restart
    label: str | None  # what to call it instead of its name
    step: float | None  # how much to change a number at a time; the board takes any value


class StateBody(_Body):
    outputs: list[OutputStateBody]
    inputs: list[InputStateBody]
    panic: bool
    sequences: list[SequenceStateBody]  # of the package that is running; none without one
    variables: list[VariableStateBody]  # of that package too, with the value each has now
    events: list[EventStateBody]
    automations: list[AutomationStateBody]
    schedules: list[ScheduleStateBody]
    timeKnown: bool  # noqa: N815 (until the board knows the time, no schedule happens)
    # The values of persistent variables could not be kept: a restart would lose changes.
    variablesUnsaved: bool  # noqa: N815
    package: str | None  # the hash of the package that runs: another one, read the packages again
    # A number that is another after any change to the projects the board keeps: read them
    # again when it is not the one you had, and after connecting again (it starts over
    # with the service).
    projects: int
    # Above that of every state reported before, by a command's answer or the WebSocket:
    # of two states that crossed on their way, the one with the higher number is the later.
    revision: int

    @classmethod
    def of(cls, state: State, projects: int) -> "StateBody":
        """``state``, and the number of the changes to the projects there have been."""
        outputs = [
            OutputStateBody(
                id=output.id,
                name=output.name,
                on=output.on,
                level=output.level,
                actions=list(output.actions),
                remainingMs=output.remaining_ms,
                restFailed=output.rest_failed,
                controlledBy=output.controlled_by,
            )
            for output in state.outputs
        ]
        inputs = [
            InputStateBody(
                id=item.id, name=item.name, active=item.active, lostEvents=item.lost_events
            )
            for item in state.inputs
        ]
        events = [
            EventStateBody(id=item.id, name=item.name, source=item.source) for item in state.events
        ]
        automations = [
            AutomationStateBody(
                id=item.id,
                name=item.name,
                enabled=item.enabled,
                problem=None if item.problem is None else ErrorBody.of(item.problem),
            )
            for item in state.automations
        ]
        sequences = [
            SequenceStateBody(id=item.id, name=item.name, running=item.running)
            for item in state.sequences
        ]
        variables = [
            VariableStateBody(
                id=item.id,
                name=item.name,
                type=item.type,
                value=item.value,
                min=item.min,
                max=item.max,
                setting=item.setting,
                persistent=item.persistent,
                label=item.label,
                step=item.step,
            )
            for item in state.variables
        ]
        return cls(
            outputs=outputs,
            inputs=inputs,
            panic=state.panic,
            sequences=sequences,
            variables=variables,
            events=events,
            automations=automations,
            schedules=[
                ScheduleStateBody(id=item.id, name=item.name, open=item.open)
                for item in state.schedules
            ],
            timeKnown=state.time_known,
            variablesUnsaved=state.variables_unsaved,
            package=state.package,
            projects=projects,
            revision=state.revision,
        )


class TraceEntryBody(_Body):
    """One thing the board did: a ``kind`` and its ``params``, as an error is a code and
    its params. ``cause`` is the number of the entry that led to it, if one did."""

    number: int
    atMs: int  # noqa: N815 (since the service started, on the clock that never jumps)
    time: str | None  # the time of day (ISO 8601, UTC), when the board knows it
    kind: str
    params: dict[str, ErrorParam]
    cause: int | None

    @classmethod
    def of(cls, entry: Entry) -> "TraceEntryBody":
        return cls(
            number=entry.number,
            atMs=entry.at_ms,
            time=None if entry.time is None else entry.time.isoformat(),
            kind=entry.kind,
            params=dict(entry.params),
            cause=entry.cause,
        )


class TraceBody(_Body):
    """The entries asked for, oldest first. ``first`` is the oldest entry still kept and
    ``last`` the newest ever noted: asked for entries after one that is below ``first`` less
    one, some were noted and are gone. Asked for entries after one above ``last``, or with a
    ``run`` that is not the one the caller had, the service restarted: start again from 0."""

    entries: list[TraceEntryBody]
    first: int
    last: int
    run: str  # the id of this trace: another one means the service restarted, numbers from 1

    @classmethod
    def of(cls, trace: Trace, after: int) -> "TraceBody":
        entries = [TraceEntryBody.of(entry) for entry in trace.entries(after)]
        return cls(entries=entries, first=trace.first, last=trace.last, run=trace.run)


class PairingRequest(_Body):
    """The board's pairing code, and what the device calls itself:
    ``{"code": "123456", "name": "Joan's phone"}``."""

    code: str = Field(max_length=32)
    name: str = Field(default="", max_length=MAX_NAME)


class DeviceBody(_Body):
    id: str
    name: str
    current: bool  # the one that asks

    @classmethod
    def of(cls, device: Device, asking: Device | None) -> "DeviceBody":
        return cls(id=device.id, name=device.name, current=device == asking)


class PairingBody(_Body):
    required: bool  # false for a service started with --no-pairing
    device: DeviceBody | None  # whoever asks, if it is paired


class PairedBody(_Body):
    token: str  # told this once: for ``Authorization: Bearer``
    device: DeviceBody


class PackageChoice(_Body):
    """The package to activate, by its hash: ``{"hash": "sha256:…"}``."""

    hash: str


class PackageBody(_Body):
    hash: str
    project: str | None  # its name; null for a package that is kept and no longer reads
    # When it was stored (ISO 8601, UTC); null if the board did not know the time then.
    storedAt: str | None  # noqa: N815 (the name in the JSON body)
    # The id of its project; null for one stored before the board noted it.
    projectId: str | None  # noqa: N815
    # The revision of the project it was built from, for one the board built from a
    # project it keeps; null for one given from outside.
    revision: str | None


class PackagesBody(_Body):
    """The packages of the board. ``running`` is what runs now: the active package, unless
    it could not be run (then ``problem`` says why, and nothing runs), or what the service
    was told to drive by its options (then ``fixed``: no package can be stored)."""

    running: PackageBody | None
    active: PackageBody | None
    previous: PackageBody | None
    staged: PackageBody | None
    problem: "ErrorBody | None"
    fixed: bool

    @classmethod
    def of(cls, deployment: "Deployment") -> "PackagesBody":
        pointers = deployment.pointers()
        running = deployment.running.package
        problem = deployment.problem
        return cls(
            running=None
            if running is None
            else PackageBody(
                hash=running.hash,
                project=running.project.name,
                storedAt=deployment.stored_at(running.hash),
                projectId=str(running.project.id),
                revision=deployment.built_from(running.hash),
            ),
            active=_kept(deployment, pointers.active),
            previous=_kept(deployment, pointers.previous),
            staged=_kept(deployment, pointers.staged),
            problem=None if problem is None else ErrorBody.of(problem),
            fixed=deployment.fixed,
        )


def _kept(deployment: "Deployment", package: str | None) -> PackageBody | None:
    if package is None:
        return None
    return PackageBody(
        hash=package,
        project=deployment.project_of(package),
        storedAt=deployment.stored_at(package),
        projectId=deployment.owner_of(package),
        revision=deployment.built_from(package),
    )


class ErrorBody(_Body):
    """Every error response: a code and its params, never text (decision 0009)."""

    code: str
    params: dict[str, ErrorParam]

    @classmethod
    def of(cls, error: PrimumError) -> "ErrorBody":
        """An error as a client is told it, in an answer of its own or inside another:
        where the board keeps its files is never part of it (the service logs it)."""
        params = {name: value for name, value in error.params.items() if name != "path"}
        return cls(code=error.code.value, params=params)


class IssueBody(_Body):
    """One problem of a project, as ``core`` reports it: a code and its params, never text,
    and where it is: the file, by its path and by its id once that is known, and a JSON
    Pointer inside it ("" is the whole file). All three are null for a problem that is of
    what was asked and not of a file."""

    code: str
    params: dict[str, ErrorParam]
    severity: str  # "error" or "warning"
    path: str | None
    pointer: str | None
    fileId: str | None  # noqa: N815 (the name in the JSON body)

    @classmethod
    def of(cls, issue: Issue) -> "IssueBody":
        place = issue.location
        return cls(
            code=issue.code.value,
            params=dict(issue.params),
            severity=issue.severity.value,
            path=None if place is None else place.path.as_posix(),
            pointer=None if place is None else place.pointer,
            fileId=None if place is None or place.file_id is None else str(place.file_id),
        )


class RefusalBody(ErrorBody):
    """An error that is a refusal of ``core``: besides its code, the issues that say why."""

    issues: list[IssueBody]


class ProjectFileBody(_Body):
    path: str  # inside the project, with "/" between folders
    bytes: int  # its size
    # What it holds; null for a file that is not text (UTF-8), or is past what any file of a
    # project's formats is (``MAX_TEXT_BYTES``): its archive has it.
    text: str | None


class KeptProjectBody(_Body):
    id: str
    name: str | None  # null when its manifest has no name that can be read
    # What the project is now: said with every change asked of it, and another after one.
    revision: str
    # When it was last given or changed (ISO 8601, UTC); null if the board did not know
    # the time then.
    changedAt: str | None  # noqa: N815 (the name in the JSON body)

    @classmethod
    def of(cls, kept: Kept) -> "KeptProjectBody":
        return cls(
            id=str(kept.id), name=kept.name, revision=kept.revision, changedAt=kept.changed_at
        )


class ProjectsBody(_Body):
    projects: list[KeptProjectBody]


class TakeableNameBody(_Body):
    """A name an argument may take its value from: a ``parameter`` of the sequence, or a
    ``constant`` or a ``variable`` its folder sees, and the type of value it stands for."""

    name: str
    kind: Literal["parameter", "constant", "variable"]
    type: str


def _names(taken: tuple[Takeable, ...]) -> list[TakeableNameBody]:
    return [
        TakeableNameBody(name=each.name, kind=each.kind, type=each.value_type) for each in taken
    ]


class SequenceNamesBody(_Body):
    sequence: str
    names: list[TakeableNameBody]


class FolderNamesBody(_Body):
    """The constants and variables a file in ``folder`` sees; ``""`` is the project's own."""

    folder: str
    names: list[TakeableNameBody]


class ProjectBody(KeptProjectBody):
    """A project the board keeps: its files, and the problems it has as a whole, warnings
    included. ``valid`` is whether a package can be built from it: no problem is an error.
    ``names`` are the names an argument of each sequence may take its value from
    (``valueOf``), and ``seen`` the constants and variables a file of each folder sees, which
    an automation names in its condition and its actions; a folder not listed sees what the
    nearest one above it does. Both whatever problems the project has: a form offers them."""

    valid: bool
    files: list[ProjectFileBody]
    problems: list[IssueBody]
    names: list[SequenceNamesBody]
    seen: list[FolderNamesBody]

    @classmethod
    def read(cls, project: Project) -> "ProjectBody":
        return cls(
            id=str(project.kept.id),
            name=project.kept.name,
            revision=project.kept.revision,
            changedAt=project.kept.changed_at,
            valid=project.valid,
            files=[
                ProjectFileBody(path=path.as_posix(), bytes=len(content), text=_text(content))
                for path, content in sorted(project.files.items())
            ],
            problems=[IssueBody.of(problem) for problem in project.problems],
            names=[
                SequenceNamesBody(sequence=str(sequence), names=_names(names))
                for sequence, names in sorted(project.names.items())
            ],
            seen=[
                FolderNamesBody(folder=_folder(folder), names=_names(names))
                for folder, names in sorted(project.seen.items())
            ],
        )


def _folder(folder: PurePosixPath) -> str:
    return "" if folder == ROOT else folder.as_posix()


def _text(content: bytes) -> str | None:
    if len(content) > MAX_TEXT_BYTES:
        return None
    try:
        return content.decode("utf-8")
    except UnicodeDecodeError:
        return None


class PreviewSegmentBody(_Body):
    """A piece of an element's time in which its level (0 to 100) is flat or goes in a
    straight line from ``startLevel`` to ``endLevel``. ``endMs`` is null for the piece a
    sequence that holds stays in; ``clip`` is null while nothing commands the element."""

    startMs: int  # noqa: N815 (the name in the JSON body)
    endMs: int | None  # noqa: N815
    startLevel: float  # noqa: N815
    endLevel: float  # noqa: N815
    clip: str | None


class PreviewElementBody(_Body):
    element: str
    restLevel: float  # noqa: N815 (the name in the JSON body)
    segments: list[PreviewSegmentBody]


class PreviewVariableBody(_Body):
    """A variable an argument reads, and the value the preview took for it: its initial one."""

    id: str
    name: str
    value: float | bool | str


class PreviewBody(_Body):
    """What a sequence does started on its own (``docs/specs/preview.md``), and the revision
    of the project it was worked out from."""

    sequence: str
    revision: str
    durationMs: int  # noqa: N815 (the name in the JSON body)
    holds: bool
    elements: list[PreviewElementBody]
    variables: list[PreviewVariableBody]

    @classmethod
    def of(cls, kept: Kept, preview: Preview) -> "PreviewBody":
        return cls(
            sequence=str(preview.sequence),
            revision=kept.revision,
            durationMs=preview.duration_ms,
            holds=preview.holds,
            elements=[
                PreviewElementBody(
                    element=str(element.element),
                    restLevel=element.rest_level,
                    segments=[
                        PreviewSegmentBody(
                            startMs=segment.start_ms,
                            endMs=segment.end_ms,
                            startLevel=segment.start_level,
                            endLevel=segment.end_level,
                            clip=None if segment.clip is None else str(segment.clip),
                        )
                        for segment in element.segments
                    ],
                )
                for element in preview.elements
            ],
            variables=[
                PreviewVariableBody(id=str(read.id), name=read.name, value=read.value)
                for read in preview.variables
            ],
        )


class ProjectOperation(_Body):
    """A change asked of a project: the operation (``schemas/operation.schema.json``,
    checked by ``core``, not here) and the revision of the project it was made on:
    ``{"revision": "sha256:…", "operation": {"type": "set_project", "name": "Shop"}}``."""

    revision: str
    operation: dict[str, object]


class ProjectRevision(_Body):
    """The project a package is asked of, as the caller saw it:
    ``{"revision": "sha256:…"}``."""

    revision: str


class KnownHardwareBody(_Body):
    """The boards and the element types this version knows: each profile and each manifest
    as its file is (``schemas/board-profile.schema.json``, ``schemas/driver.schema.json``),
    boards by model and drivers by element type."""

    boards: list[dict[str, object]]
    drivers: list[dict[str, object]]

    @classmethod
    def of(cls, shipped: Shipped) -> "KnownHardwareBody":
        return cls(
            boards=[dict(board) for board in shipped.boards],
            drivers=[dict(driver) for driver in shipped.drivers],
        )


# What every route may answer instead of its own body: said once, so that the description
# of the API (and the types the web UI takes from it) has the shape of an error.
ERROR_RESPONSES: dict[int | str, dict[str, object]] = {"default": {"model": ErrorBody}}
