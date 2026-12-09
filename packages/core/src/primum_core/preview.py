"""What a sequence does to its elements over time, started on its own: its preview.

Nothing moves: this is what the engine would do, worked out. A sequence is read as the
compiler reads it (its blocks flattened, its clips made commands by the rule of decision
0017, constants and parameters put in place), and each element it commands is followed from
the start of the sequence: the level it is at, from 0 to 100, in pieces that are flat or go
in a straight line from one level to another (a fade, decision 0027).

It is the sequence alone: no other sequence runs, nobody holds an output by hand, and each
variable an argument reads has its initial value. Only a project that passed every check is
previewed (a ``Workspace``).
"""

import itertools
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass
from uuid import UUID

from primum_core.commands import Span, timeline_of
from primum_core.compiler import arguments_of
from primum_core.errors import CoreErrorCode, Issue, Location
from primum_core.formats import Parsed
from primum_core.generated.model import Driver, Element, Hardware, Variable, Variables
from primum_core.references import LocatedContent
from primum_core.sources import Names
from primum_core.states import rest_level
from primum_core.timeline import flatten_all, holds, sequences_of
from primum_core.values import Value
from primum_core.workspace import Workspace


@dataclass(frozen=True)
class Segment:
    """A piece of an element's time in which its level is flat or goes in a straight line:
    from ``start_ms`` at ``start_level`` to ``end_ms`` at ``end_level``. ``end_ms`` is
    ``None`` for the piece a sequence that holds stays in until it is stopped. ``clip`` is
    the clip that commands the element then; ``None`` while nothing does, and the element
    is in its safe state."""

    start_ms: int
    end_ms: int | None
    start_level: float
    end_level: float
    clip: UUID | None


@dataclass(frozen=True)
class ElementPreview:
    """An element the sequence commands: the level of its safe state and its pieces, in
    order and with no gap, from the start of the sequence to its end."""

    element: UUID
    rest_level: float
    segments: tuple[Segment, ...]


@dataclass(frozen=True)
class ReadVariable:
    """A variable an argument of the sequence reads, and the value the preview took for it:
    its initial one."""

    id: UUID
    name: str
    value: Value


@dataclass(frozen=True)
class Preview:
    """What a sequence does started on its own: how long it lasts, whether it then holds
    until it is stopped, the elements it commands and the variables it read."""

    sequence: UUID
    duration_ms: int
    holds: bool
    elements: tuple[ElementPreview, ...]
    variables: tuple[ReadVariable, ...]


@dataclass(frozen=True)
class _Motion:
    """A command as the preview needs it: when it is in force, how long its action takes,
    the level it ends at and, when its action moves the element, the one it starts from
    (``None``: from where the element is when it first commands it)."""

    clip: UUID
    start: int
    until: int | None
    length: int
    end_level: float
    moves: bool
    from_level: float | None

    def in_force(self, at_ms: int) -> bool:
        return self.start <= at_ms and (self.until is None or at_ms < self.until)

    @property
    def settles(self) -> int:
        """When its action is over and the element stays where it ends."""
        return self.start + self.length if self.moves else self.start


def preview_sequence(workspace: Workspace, sequence_id: UUID) -> Parsed[Preview]:
    """The preview of a sequence of a valid project, or why it has none: no sequence has
    that id, or it is a component, which is never started on its own."""
    files = [
        LocatedContent(file.content, Location(file.path, file_id=file.content.id))
        for file in workspace.files
    ]
    sequences = sequences_of(files)
    if sequence_id not in sequences:
        return Parsed(
            None, (Issue(CoreErrorCode.PREVIEW_UNKNOWN_SEQUENCE, {"id": str(sequence_id)}),)
        )
    sequence, location = sequences[sequence_id]
    if sequence.parameters:
        component = Issue(CoreErrorCode.PREVIEW_OF_COMPONENT, {"sequence": sequence.name}, location)
        return Parsed(None, (component,))
    contents = [file.content for file in files]
    elements = {
        element.id: element
        for content in contents
        if isinstance(content, Hardware)
        for element in content.elements
    }
    reader = _Reader(Names(files), contents)
    clips = flatten_all(sequences)[sequence_id]
    timeline = timeline_of(sequence, clips)
    held = holds(sequence)
    end = max((clip.end for clip in clips), default=0)
    previews = tuple(
        _element_preview(elements[element], spans, workspace.drivers, reader, end, held)
        for element, spans in timeline.spans.items()
    )
    return Parsed(Preview(sequence_id, end, held, previews, reader.read()))


class _Reader:
    """Gives each command the values of its arguments, and remembers the variables read."""

    def __init__(self, names: Names, contents: Iterable[object]) -> None:
        self._names = names
        self._variables: Mapping[UUID, Variable] = {
            variable.id: variable
            for content in contents
            if isinstance(content, Variables)
            for variable in content.variables
        }
        self._read: dict[UUID, Variable] = {}

    def values(self, span: Span, driver: Driver) -> dict[str, Value]:
        action = next(a for a in driver.actions if a.name == span.clip.action)
        values: dict[str, Value] = {}
        for argument in arguments_of(span.flat, action.parameters, self._names):
            name = str(argument["name"])
            if "variable" in argument:
                variable = self._variables[UUID(str(argument["variable"]))]
                self._read[variable.id] = variable
                values[name] = variable.initial
            else:
                values[name] = _value(argument["value"])
        return values

    def read(self) -> tuple[ReadVariable, ...]:
        """The variables read, by name: the same project always gives the same preview."""
        read = sorted(self._read.values(), key=lambda variable: (variable.name, str(variable.id)))
        return tuple(
            ReadVariable(variable.id, variable.name, variable.initial) for variable in read
        )


def _value(value: object) -> Value:
    if not isinstance(value, str | int | float | bool):
        raise TypeError(f"an argument is a value: {value!r}")
    return value


def _element_preview(
    element: Element,
    spans: tuple[Span, ...],
    drivers: Mapping[str, Driver],
    reader: _Reader,
    end: int,
    held: bool,
) -> ElementPreview:
    driver = drivers[element.type]
    rest = rest_level(driver)
    if rest is None:  # the checks refuse a clip on an element with no state to command
        raise ValueError(f"element {element.id} has no safe state to rest in")
    motions = [_motion(span, driver, reader.values(span, driver)) for span in spans]
    return ElementPreview(element.id, rest, tuple(_merged(_segments(motions, rest, end, held))))


def _motion(span: Span, driver: Driver, values: Mapping[str, Value]) -> _Motion:
    clip = span.clip
    action = next(a for a in driver.actions if a.name == clip.action)
    end_level = _level(action.end_state, values)
    if end_level is None:
        raise ValueError(f"clip {clip.id} ends at no level: the checks let through {clip.action}")
    moves = action.start_state is not None and clip.duration_ms > 0
    from_level = _level(action.start_state, values) if moves else None
    return _Motion(clip.id, span.start, span.until, clip.duration_ms, end_level, moves, from_level)


def _level(state: float | str | None, values: Mapping[str, Value]) -> float | None:
    """The level a state of an action is: written in the manifest, or the value of the
    parameter it names. ``None`` for a parameter that was left out."""
    if state is None or not isinstance(state, str):
        return state
    value = values.get(state)
    if isinstance(value, bool | str):  # the manifest check refuses it: a state is a number
        raise TypeError(f"the state {state!r} is not a level: {value!r}")
    return value


def _segments(motions: list[_Motion], rest: float, end: int, held: bool) -> Iterator[Segment]:
    """The element's time cut where anything changes: a command starts, stops being in
    force, or its action is over. Between two cuts one command commands it, the one that
    started last (a clip with a length before an instant command of the same instant,
    decision 0017), or none."""
    cuts = {0, end}
    for motion in motions:
        cuts.update({motion.start, motion.settles})
        if motion.until is not None:
            cuts.add(motion.until)
    instants = sorted(cut for cut in cuts if cut <= end)
    pieces: list[tuple[int, int | None]] = list(itertools.pairwise(instants))
    if held:
        pieces.append((end, None))
    level = rest
    # By clip and start: a component included twice gives the same clip twice.
    started_from: dict[tuple[UUID, int], float] = {}
    for start, until in pieces:
        in_force = [motion for motion in motions if motion.in_force(start)]
        if not in_force:
            level = rest
            yield Segment(start, until, rest, rest, None)
            continue
        motion = max(in_force, key=lambda each: (each.start, each.length > 0))
        # A fade with no start of its own starts from where the element is when it is first
        # handed it, and its time counts from when it started.
        base = started_from.setdefault(
            (motion.clip, motion.start),
            level if motion.from_level is None else motion.from_level,
        )
        first = _level_at(motion, base, start)
        level = first if until is None else _level_at(motion, base, until)
        yield Segment(start, until, first, level, motion.clip)


def _level_at(motion: _Motion, base: float, at_ms: int) -> float:
    if not motion.moves:
        return motion.end_level
    gone = min(1.0, max(0.0, (at_ms - motion.start) / motion.length))
    return base + (motion.end_level - base) * gone


def _merged(segments: Iterator[Segment]) -> Iterator[Segment]:
    """Pieces that follow each other and say nothing new are one: the same clip, or none,
    flat at one level before and after a cut that was another command's."""
    last: Segment | None = None
    for segment in segments:
        if last is not None and _continues(last, segment):
            last = Segment(
                last.start_ms, segment.end_ms, last.start_level, segment.end_level, last.clip
            )
            continue
        if last is not None:
            yield last
        last = segment
    if last is not None:
        yield last


def _continues(last: Segment, segment: Segment) -> bool:
    flat = last.start_level == last.end_level == segment.start_level == segment.end_level
    return last.clip == segment.clip and flat
