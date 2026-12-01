"""Who commands each output: panic, then a person, then the sequences (decision 0006).

The API and the engine reach the elements through a ``Controller``, never through the HAL. It
makes a driver for each element, claims them all at once and keeps them by key (an element's
id, or its name when it has none). It is the arbiter of every output it owns. From the top:

1. **Panic**: every output in its safe state, every sequence stopped, and nothing else
   accepted until it is released.
2. **A person**: a command of the API. Without a duration it is manual control and stays
   until it is released; with one it is a test, and expires on its own. One or the other per
   output: a command replaces the one before.
3. **The sequences** of the package that is running, as the engine says (``engine``): the
   highest priority, then the command that started last.

When a layer has nothing to say, the one below does; when none has, the output rests in its
driver's safe state. So a test that expires, or manual control that is released, gives the
output back to the sequences, not to rest.

A command of a sequence may move its output over its clip (a ``fade``): the level then goes
from where the clip starts to where it ends, in proportion to the time gone by, in steps of
``FADE_STEP_S``. Without a ``from`` it starts at the level the output had when the command
first commanded it. An argument read from a variable takes the variable's value at that
same moment, and keeps it while the command lasts.

Variables are the package's, at their initial values when the service starts; one marked
``persistent`` starts at the value it was kept at (``kept``), if that still fits it
(decision 0031). A value set to one (``set_variable``) is of its type and within its limits,
or it is refused: commands that read a variable count on that. The controller keeps nothing
on disk: whoever does asks it for ``persistent_values`` and tells it how that went
(``values_kept``), which the state repeats.

An output is only written when what it should be at changes. One that cannot be taken
there, or whose command cannot even be worked out (a value its driver refuses), does not
stop the others, whatever it raises: it is logged once, its state says so
(``rest_failed``), and it is tried again every ``RETRY_REST_S`` until it gets there.

Automations act when something happens (decision 0029): an input of the package turns on
or off (``read_inputs``), or the API fires an event (``fire_event``). Which act is ``core``'s
to say (``primum_core.automations``); here their actions are done, in order: sequences
started and stopped through the engine, variables set and incremented. An automation never
writes an output. While panic is on, what happens is ignored: nothing acts, nothing is kept
for later. An action that fails does not stop the ones after it; that, and a condition that
could not be worked out, is logged and stays in the automation's state until an event next
concerns it and nothing goes wrong.

Schedules happen by the time of day (decision 0030): the controller is given a second
clock, ``wall``, that tells the time only when it can be trusted. Each minute, and when the
service starts, ``expire`` asks ``core`` which schedules happen since it last looked
(``primum_core.schedules``): a time that was passed, a window that opened, or a window that
is open the first time the time is known. They are events as any other. Durations never use
that clock.

What it decides it notes in its ``trace`` (decision 0032, ``primum_runtime.trace``): what
happened, which automations it concerned and what they did, the sequences that started and
ended, what a person commanded, panic. Not the level of each output at each instant: that
is the state's.

Time is a monotonic clock the controller is given. Whoever owns the event loop calls
``expire`` when ``next_expiry_s`` says: a test runs out, a command of a sequence starts or
ends, a fade is due its next step, or an output is due to be tried again. Inputs are
listened to: ``read_inputs`` takes their changes from the HAL. Listeners are told the new
``State`` after every change; they must not block.
"""

import contextlib
import itertools
import logging
import math
import time
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from uuid import UUID
from zoneinfo import ZoneInfo

from primum_core.automations import incremented, verdicts
from primum_core.generated.model import (
    Command,
    Driver,
    Package,
    PackageAction,
    PackageAutomation,
    PackageEvent,
    PackageSchedule,
    PackageVariable,
)
from primum_core.schedules import happens, is_open
from primum_core.values import NUMERIC, Value, fits
from primum_runtime.drivers import (
    DigitalInputDriver,
    ElementConfig,
    OptionLimits,
    OutputDriver,
    create_driver,
)
from primum_runtime.engine import Asked, Engine, Run
from primum_runtime.errors import ErrorCode, ErrorParam, PrimumError
from primum_runtime.hal import Claim, Hal, InputSpec, OutputSpec, PwmSpec
from primum_runtime.trace import Kind, Trace

log = logging.getLogger(__name__)

type Listener = Callable[[State], None]
type Clock = Callable[[], float]  # seconds of a monotonic clock
# The time of day, with its zone, when it can be trusted; ``None`` while it cannot.
type Wall = Callable[[], datetime | None]

MS_PER_S = 1000
# How long a test may last: long enough to look at a wire, never long enough to forget it.
MIN_TEST_MS = 1_000
MAX_TEST_MS = 300_000
# How long until an output that could not be taken where it should be is tried again.
RETRY_REST_S = 5.0
# How often an output that a sequence is moving (a fade) is written, and how often listeners
# are told while nothing but that happens: a level every 20 ms is smooth to the eye, and a
# state every 20 ms would drown whoever listens.
FADE_STEP_S = 0.02
FADE_TOLD_S = 0.25
SECONDS_PER_MINUTE = 60
# Schedules are looked at as each minute turns, this long after, so as not to wake a moment
# before it; and this often while the time is not known, to notice when it is.
AFTER_THE_MINUTE_S = 0.05
CLOCK_POLL_S = 10.0
# A clock that goes back up to this far is waited for (the hour repeated when summer time
# ends); further back, the time is taken as newly known.
CLOCK_BACK = timedelta(hours=2)
# Who commands an output, as its state says it.
MANUAL, TEST, SEQUENCE = "manual", "test", "sequence"
# How the trace is told a sequence stopped running because it reached its end.
ENDED = "ended"


@dataclass(frozen=True)
class OutputState:
    """An output: its level, from 0 to 100, whether that is on at all, and the actions it
    can be asked for (those of its driver's manifest). ``id`` is what it is commanded by;
    without one of its own it is its name. ``controlled_by`` says who commands it: a person
    (``manual``, or ``test`` with its time left), a ``sequence``, or nobody: it rests."""

    name: str
    on: bool
    level: float
    actions: tuple[str, ...]
    remaining_ms: int | None = None  # of a test: until it expires
    rest_failed: bool = False  # it could not be taken where it should be (yet)
    id: str = ""
    controlled_by: str | None = None

    def __post_init__(self) -> None:
        if not self.id:
            object.__setattr__(self, "id", self.name)


@dataclass(frozen=True)
class InputState:
    """An input, and how many of its changes never arrived (the kernel drops the oldest of
    a burst it cannot hold): events that started nothing."""

    name: str
    active: bool
    id: str = ""
    lost_events: int = 0

    def __post_init__(self) -> None:
        if not self.id:
            object.__setattr__(self, "id", self.name)


@dataclass(frozen=True)
class SequenceState:
    """A sequence of the package that is running, and whether it is running."""

    id: str
    name: str
    running: bool


@dataclass(frozen=True)
class VariableState:
    """A variable of the package that is running, and the value it has now."""

    id: str
    name: str
    type: str
    value: Value
    min: float | None = None
    max: float | None = None
    setting: bool = False
    persistent: bool = False  # kept across a restart
    # For whoever shows it: what to call it instead of its name, and how much to change a
    # number at a time. The controller takes any value within the limits.
    label: str | None = None
    step: float | None = None


@dataclass(frozen=True)
class EventState:
    """An event of the package that is running. One whose ``source`` is not ``element`` can
    be fired by its id."""

    id: str
    name: str
    source: str


@dataclass(frozen=True)
class AutomationState:
    """An automation of the package that is running. ``problem`` is what went wrong the last
    time something it waits for happened, if anything did: ``automation.condition_failed``
    or ``automation.action_failed``. A condition that is worked out and is false is not a
    problem."""

    id: str
    name: str
    enabled: bool
    problem: PrimumError | None = None


@dataclass(frozen=True)
class ScheduleState:
    """A schedule of the package that is running, and whether one of its windows is open
    now; ``None`` while the time is not known."""

    id: str
    name: str
    open: bool | None


@dataclass(frozen=True)
class State:
    """What the controller reports: every output and every input, in configuration order,
    panic, and the sequences, the variables, the events, the schedules and the automations
    of the package, if it runs one. ``time_known`` says whether the board knows the time:
    until it does, no schedule happens. Both that and ``open`` of each schedule are as the
    controller last looked (each minute), so the state never says more than it acted on."""

    outputs: tuple[OutputState, ...]
    inputs: tuple[InputState, ...]
    panic: bool
    sequences: tuple[SequenceState, ...] = ()
    variables: tuple[VariableState, ...] = ()
    events: tuple[EventState, ...] = ()
    automations: tuple[AutomationState, ...] = ()
    schedules: tuple[ScheduleState, ...] = ()
    time_known: bool = False
    # The values of persistent variables could not be kept the last time it was tried: a
    # restart now would lose what changed since they last were.
    variables_unsaved: bool = False
    # The hash of the package that runs, if one does: whoever shows the packages of the
    # board reads them again when it is another.
    package: str | None = None
    # Which of two states is the later one: each has a number above the one reported
    # before it, across the controllers of one service. It says nothing of what the state
    # holds, and two states that hold the same are equal whatever their numbers.
    revision: int = field(default=0, compare=False)


@dataclass(frozen=True)
class _Motion:
    """What a command of a sequence asks of its output over its clip, fixed when it first
    commands it: where it ends, and where it starts from if it moves there (a fade)."""

    end: float
    start: float | None = None  # ``None``: it holds ``end`` for the whole clip


@dataclass(frozen=True)
class _Held:
    """What a person asked of an output: the level, and until when if it is a test."""

    level: float
    until: float | None = None


class Controller:
    """Owns the elements claimed from one HAL, through their drivers: their arbiter."""

    def __init__(
        self,
        hal: Hal,
        elements: Sequence[ElementConfig],
        manifests: Mapping[str, Driver],
        limits: OptionLimits,
        before_claim: Callable[[Claim], None] | None = None,
        clock: Clock = time.monotonic,
        package: Package | None = None,
        wall: Wall = lambda: None,
        kept: Mapping[UUID, Value] | None = None,
        trace: Trace | None = None,
        origin: float | None = None,
        opening: tuple[Kind, Mapping[str, ErrorParam]] | None = None,
        revisions: Iterator[int] | None = None,
    ) -> None:
        """Make the driver of every element and claim them all at once. Outputs start in
        their safe state, and no sequence of ``package`` is running.

        Fails, before anything is claimed, with what ``create_driver`` reports for an element
        (a type without a driver, an option its manifest or its board does not take); then
        with what the HAL reports for the claim. Two elements of one key (its id, or its
        name when it has none) are a mistake of the caller: ``ValueError``.

        ``before_claim`` is called with what is about to be claimed, and may refuse it by
        raising: it is how the service declares its outputs before they can go on.
        """
        keys = [element.key for element in elements]
        if len(set(keys)) != len(keys):
            raise ValueError(f"two elements have the same id or name: {keys}")
        self._hal = hal
        drivers = [create_driver(element, manifests, limits) for element in elements]
        specs = [driver.spec for driver in drivers]
        claim = Claim(
            outputs=[spec for spec in specs if isinstance(spec, OutputSpec)],
            inputs=[spec for spec in specs if isinstance(spec, InputSpec)],
            pwms=[spec for spec in specs if isinstance(spec, PwmSpec)],
        )
        if before_claim is not None:
            before_claim(claim)
        hal.claim(claim)
        for driver in drivers:
            driver.bind(hal)
        self._outputs = {d.key: d for d in drivers if isinstance(d, OutputDriver)}
        self._inputs = {d.pin: d for d in drivers if isinstance(d, DigitalInputDriver)}
        self._panic = False
        self._listeners: list[Listener] = []
        self._clock = clock
        # A service that changes the package it runs makes a new controller and goes on
        # with the same trace: it gives the trace, and the instant its times count from.
        self._started = clock() if origin is None else origin
        self._wall = wall
        self.trace = Trace() if trace is None else trace
        # The numbers of the states it reports: the service's, so that they go on rising
        # when a package is activated and another controller takes over.
        self._revisions = itertools.count(1) if revisions is None else revisions
        self._package_hash = None if package is None else package.hash
        self._held: dict[str, _Held] = {}  # what a person asked of each output
        self._retry_at: dict[str, float] = {}  # outputs not where they should be: when next
        # The level each output was last taken to, while that is known: the claim left them
        # all in their safe state.
        self._at = {key: output.rest_level for key, output in self._outputs.items()}
        self._engine = None if package is None else Engine(package)
        variables = () if package is None else package.variables
        self._variables: Mapping[UUID, PackageVariable] = {v.id: v for v in variables}
        self._values: dict[UUID, Value] = {v.id: v.initial for v in variables}
        self._unsaved = False
        # The runs the trace last told of: what started or ended since is what is new.
        self._traced_runs: frozenset[Run] = frozenset()
        # The sequences something asked to stop since then: stopped by it, not by a group.
        self._asked_to_stop: set[UUID] = set()
        # Whether the trace was last told the time is known: as its last entry says.
        last = self.trace.entries(self.trace.last - 1)
        self._time_traced = bool(last) and last[-1].time is not None
        started: dict[str, ErrorParam] = (
            {} if package is None else {"project": package.project.name, "package": package.hash}
        )
        # Its first entry: the service starting, unless whoever made it says what it is
        # (a package activated on a service that was running already).
        kind, told = opening or (Kind.SERVICE_STARTED, started)
        self._traced(kind, told)
        for variable in variables:
            self._restore(variable, kept or {})
        self._events: Mapping[UUID, PackageEvent] = (
            {} if package is None else {event.id: event for event in package.events}
        )
        self._automations: tuple[PackageAutomation, ...] = (
            () if package is None else package.automations
        )
        # What went wrong the last time each automation was concerned, while it has not
        # acted cleanly since.
        self._problems: dict[UUID, PrimumError] = {}
        self._schedules: tuple[PackageSchedule, ...] = () if package is None else package.schedules
        zone = None if package is None else package.time_zone
        self._zone = None if zone is None else ZoneInfo(zone)
        # The local time the schedules were last looked at, while the time is known; and
        # whether they have been looked at at all (the service has just started).
        self._looked_at: datetime | None = None  # the latest: it never goes back
        self._instant: datetime | None = None  # when they were last looked at, as an instant
        self._looked = False
        # The schedules with a window open at that look; ``None``: the time was not known.
        # What the state says, so that it never runs ahead of what the controller acted on.
        self._open: frozenset[UUID] | None = None
        # Those open at the latest time looked at (``_looked_at``): what a window opens
        # against.
        self._were_open: frozenset[UUID] = frozenset()
        # What each command that has commanded an output asks of it: by its sequence, when
        # it started, and the command.
        self._motions: dict[tuple[UUID, int, Command], _Motion] = {}
        # The command of a sequence that last took each output somewhere, while nothing else
        # has since: where a fade without a ``from`` that follows it starts from.
        self._last: dict[str, tuple[Asked, _Motion]] = {}
        self._ran: tuple[UUID, ...] = ()  # the sequences running when listeners were last told
        self._told_at = clock()  # when listeners were last told
        self._settled_at = clock()  # when the outputs were last taken where they should be

    def state(self) -> State:
        # One reading per output: its level may come from the hardware, and change.
        levels = {key: driver.level for key, driver in self._outputs.items()}
        now = self._clock()
        outputs = tuple(
            OutputState(
                driver.name,
                levels[key] > 0,
                levels[key],
                driver.actions,
                self._remaining_ms(key, now),
                key in self._retry_at,
                key,
                self._controlled_by(key, now),
            )
            for key, driver in self._outputs.items()
        )
        inputs = tuple(
            InputState(driver.name, driver.active, driver.key, driver.lost_events)
            for driver in self._inputs.values()
        )
        events = tuple(
            EventState(str(event.id), event.name, event.source) for event in self._events.values()
        )
        automations = tuple(
            AutomationState(
                str(automation.id),
                automation.name,
                automation.enabled,
                self._problems.get(automation.id),
            )
            for automation in self._automations
        )
        variables = tuple(
            VariableState(
                str(variable.id),
                variable.name,
                variable.type,
                self._values[variable.id],
                variable.min,
                variable.max,
                variable.setting,
                variable.persistent,
                variable.label,
                variable.step,
            )
            for variable in self._variables.values()
        )
        schedules = tuple(
            ScheduleState(
                str(schedule.id),
                schedule.name,
                None if self._open is None else schedule.id in self._open,
            )
            for schedule in self._schedules
        )
        return State(
            outputs,
            inputs,
            self._panic,
            self._sequences(now),
            variables,
            events,
            automations,
            schedules,
            self._open is not None,
            self._unsaved,
            self._package_hash,
            next(self._revisions),
        )

    def command(
        self,
        name: str,
        action: str,
        arguments: Mapping[str, Value] | None = None,
        duration_ms: int | None = None,
    ) -> None:
        """Ask output ``name`` (its id, or its name when it has no id) for one of the actions
        of its driver, as an instant command, over whatever the sequences say.

        Without ``duration_ms`` it is manual control: the output stays as the command leaves
        it until it is released (``release``) or commanded again. With it the command is a
        test: when that time has passed the output goes back to what the sequences say, or to
        rest (``expire``). Either way it replaces what was asked of that output before.

        Fails with ``output.unknown`` (param ``name``), ``panic.active`` while panic is on,
        ``test.duration_out_of_range`` (``duration_ms``, ``min_ms``, ``max_ms``), or what the
        driver reports for the action and its arguments: all of them before anything is
        written, and then nothing changes, a test under way included. Once the output is
        being written, whatever fails (``element.level_not_reached``, or an error of the
        hardware reading it back) the output may have changed: listeners are told, a test
        still expires, and a command without a duration does not end a test under way.
        """
        output = self._outputs.get(name)
        if output is None:
            raise PrimumError(ErrorCode.OUTPUT_UNKNOWN, {"name": name})
        if self._panic:
            raise PrimumError(ErrorCode.PANIC_ACTIVE)
        if duration_ms is not None and not MIN_TEST_MS <= duration_ms <= MAX_TEST_MS:
            params = {"duration_ms": duration_ms, "min_ms": MIN_TEST_MS, "max_ms": MAX_TEST_MS}
            raise PrimumError(ErrorCode.TEST_DURATION_OUT_OF_RANGE, params)
        level = output.level_for(action, arguments)  # refused here, nothing has changed
        until = None if duration_ms is None else self._clock() + duration_ms / MS_PER_S
        told: dict[str, ErrorParam] = {"id": name, "name": output.name, "action": action}
        if duration_ms is not None:
            told["durationMs"] = duration_ms
        try:
            output.go_to(level)
        except Exception:
            # Written or not, nobody knows now: the output may be on. A test must still
            # expire, and a test under way must not be ended by a command that failed.
            if until is not None:
                self._held[name] = _Held(level, until)
            self._at.pop(name, None)
            self._last.pop(name, None)
            # Noted all the same: the output may have changed, and a test that goes on to
            # expire needs what explains it.
            self._traced(Kind.OUTPUT_COMMANDED, {**told, "failed": True})
            self._notify()
            raise
        self._held[name] = _Held(level, until)
        self._at[name] = level
        self._last.pop(name, None)  # a person took it there, not a sequence
        # Commanded, and it went: no longer waiting to get anywhere. If it was failing, this
        # is its recovery: every failure noted gets one, whichever way it ends.
        if self._retry_at.pop(name, None) is not None:
            self._traced(Kind.OUTPUT_RECOVERED, {"id": name, "name": output.name})
        self._traced(Kind.OUTPUT_COMMANDED, told)
        self._notify()

    def release(self, name: str) -> None:
        """Let go of output ``name``: what a person asked of it, manual control or a test,
        is over, and it goes to what the sequences say, or to rest. One that nobody holds
        stays as it is. ``output.unknown`` for one there is not."""
        if name not in self._outputs:
            raise PrimumError(ErrorCode.OUTPUT_UNKNOWN, {"name": name})
        if self._held.pop(name, None) is None:
            return
        self._traced(Kind.OUTPUT_RELEASED, {"id": name, "name": self._outputs[name].name})
        self._settle(self._clock())
        self._notify()

    def start_sequence(self, sequence: str) -> None:
        """Start a sequence of the package, by its id. ``sequence.unknown`` (``id``) for one
        the package does not have, or with no package; ``panic.active`` while panic is on."""
        engine, found = self._sequence(sequence)
        if self._panic:
            raise PrimumError(ErrorCode.PANIC_ACTIVE)
        now = self._clock()
        self._trace_runs(now, ENDED)
        engine.start(found, _ms(now))
        log.info("sequence %s started", sequence)
        self._trace_runs(now, "api")
        self._settle(now)
        self._notify()

    def stop_sequence(self, sequence: str) -> None:
        """Stop a sequence of the package, by its id; one that is not running stays so.
        ``sequence.unknown`` for one the package does not have."""
        engine, found = self._sequence(sequence)
        now = self._clock()
        self._trace_runs(now, ENDED)
        engine.stop(found)
        self._asked_to_stop.add(found)
        log.info("sequence %s stopped", sequence)
        self._trace_runs(now, "api")
        self._settle(now)
        self._notify()

    def stop_all(self, by: str) -> None:
        """Stop every sequence, and note each as stopped by ``by``: what runs is about to be
        replaced (a package activated in its place). The outputs are left to whoever closes
        the HAL, which makes them safe."""
        if self._engine is None:
            return
        now = self._clock()
        self._trace_runs(now, ENDED)
        self._engine.stop_all()
        self._trace_runs(now, by)

    def set_variable(self, variable: str, value: Value) -> None:
        """Give a variable of the package a value, by its id.

        Fails, changing nothing, with ``variable.unknown`` (``id``; also with no package),
        ``variable.value_invalid`` (``name``, ``type``) for a value of another type, or one
        that is no number (NaN, an infinity), and
        ``variable.value_out_of_range`` (``name``, ``value``, and the ``min`` and ``max`` it
        has) for a number outside its limits. A command that already commands its output
        keeps the value it read; the next one to start reads the new one.
        """
        try:
            found = self._variables.get(UUID(variable))
        except ValueError:
            found = None
        if found is None:
            raise PrimumError(ErrorCode.VARIABLE_UNKNOWN, {"id": variable})
        refused = _refusal(found, value)
        if refused is not None:
            raise refused
        self._values[found.id] = value
        self._trace_value(found, "api")
        self._notify()

    def note(self, kind: Kind, params: Mapping[str, ErrorParam] | None = None) -> int:
        """Note in the trace something that whoever runs the controller decided, and that
        the controller cannot know: a package stored, one that could not be activated."""
        return self._traced(kind, params)

    def persistent_values(self) -> dict[UUID, Value]:
        """The value each persistent variable has now, by its id: what is worth keeping."""
        return {
            variable.id: self._values[variable.id]
            for variable in self._variables.values()
            if variable.persistent
        }

    def values_kept(self, kept: bool) -> None:
        """Whoever keeps the persistent values says how the last try went. Listeners are told
        if that changed: the state says while they are not kept (``variables_unsaved``)."""
        if self._unsaved == kept:
            self._unsaved = not kept
            self._traced(Kind.VARIABLES_SAVED if kept else Kind.VARIABLES_UNSAVED)
            self._notify()

    def _restore(self, variable: PackageVariable, kept: Mapping[UUID, Value]) -> None:
        """Start a persistent variable at the value it was kept at, if it still fits: a new
        package may have changed its type or its limits, and then it starts at its initial
        value, as the project says it does when nothing else is known."""
        if not variable.persistent or variable.id not in kept:
            return
        value = kept[variable.id]
        refused = _refusal(variable, value)
        if refused is None:
            self._values[variable.id] = value
        else:
            log.warning(
                "%s was kept at %r, which it no longer takes (%s): it starts at %r",
                variable.name,
                value,
                refused.code,
                variable.initial,
            )
            dropped = {"id": str(variable.id), "name": variable.name, "problem": refused.code.value}
            self._traced(Kind.VARIABLE_KEPT_VALUE_DROPPED, dropped)

    def next_expiry_s(self) -> float | None:
        """In how many seconds ``expire`` next has something to do (0 if it already has): a
        test runs out, a command of a running sequence starts or ends, a fade is due its
        next step, or an output is due to be tried again. ``None`` while nothing is pending.
        """
        now = self._clock()
        due = [held.until for held in self._held.values() if held.until is not None]
        due += self._retry_at.values()
        if self._engine is not None:
            change = self._engine.next_change_ms(_ms(now))
            if change is not None:
                due.append(change / MS_PER_S)
            if self._moving(now):
                # From the last time the outputs were settled, not from now: this is asked
                # at every change of state, and a step counted from whoever asked last
                # would never come while the state keeps changing for other reasons.
                due.append(self._settled_at + FADE_STEP_S)
        if self._schedules:
            due.append(now + self._until_schedules_s())
        return max(0.0, min(due) - now) if due else None

    def expire(self) -> None:
        """Bring every output to what it should be at now; never blocks.

        Tests that have run out are over, the sequences are where their time says, and an
        output that could not be taken where it should be is tried again if it is due. An
        output that fails does not stop the others, whatever it raises (the real HAL lets an
        ``OSError`` of a line through): nobody is waiting for an answer here. That it failed
        does not say it is on: the write may have worked and the read-back failed. Listeners
        are told once, if anything changed; while the only thing that changes is the level
        of a fade, every ``FADE_TOLD_S`` and not at every step.
        """
        now = self._clock()
        expired = [key for key, held in self._held.items() if _over(held, now)]
        for key in expired:
            del self._held[key]
            self._traced(Kind.OUTPUT_TEST_ENDED, {"id": key, "name": self._outputs[key].name})
        self._trace_runs(now, ENDED)
        open_before = self._open
        happened = self._due_schedules()
        if happened and self._panic:
            log.info("%d schedules ignored: panic is on", len(happened))
            for schedule in happened:
                self._traced(Kind.EVENT_IGNORED, {**self._source(schedule), "reason": "panic"})
            happened = []
        for schedule in happened:
            self._act_on(schedule, now)
        moving = self._moving(now)
        written = self._settle(now)
        # Nothing written but the steps of fades is told now and then, not at every step.
        only_steps = bool(written) and written <= moving
        told_lately = now - self._told_at < FADE_TOLD_S
        # A window that opens or closes, or the time coming to be known, changes what the
        # state says even when nothing happens for it.
        told = bool(happened) or open_before != self._open
        changed = self._running(now) != self._ran or (written and not only_steps)
        other = expired or told or changed
        if other or (only_steps and not told_lately):
            self._notify()

    def events_fd(self) -> int | None:
        """What to watch to know when ``read_inputs`` has something to read; ``None`` when
        there are no inputs."""
        return self._hal.events_fd()

    def read_inputs(self) -> None:
        """Take the changes of the inputs since the last call; never blocks. Each change is
        what the events of the package that listen to that input wait for: their
        automations act, in the order the changes came. Listeners are told once, if any
        input changed.

        While panic is on the inputs are still read, and their changes start nothing.
        """
        happened: list[UUID] = []
        changed = False
        for change in self._hal.read_events():
            driver = self._inputs[change.pin]
            if not driver.handle(change):
                continue
            changed = True
            trigger = "on" if driver.active else "off"
            happened += (
                event.id
                for event in self._events.values()
                if event.trigger == trigger and str(event.element) == driver.key
            )
        if not changed:
            return
        if self._panic:
            if happened:
                log.info("%d events ignored: panic is on", len(happened))
            for event in happened:
                self._traced(Kind.EVENT_IGNORED, {**self._source(event), "reason": "panic"})
        elif happened:
            now = self._clock()
            self._trace_runs(now, ENDED)
            for event in happened:
                self._act_on(event, now)
            self._settle(now)
        self._notify()

    def fire_event(self, event: str) -> None:
        """Make an event of the package happen, by its id: its automations act.

        Only an event a person or a program is the source of (``ui``, ``api``). One that
        listens to an element happens when the element says so, and never because someone
        asked: ``event.not_fireable`` (``id``, ``name``). ``event.unknown`` (``id``) for one
        the package does not have, or with no package; ``panic.active`` while panic is on.
        """
        try:
            found = self._events.get(UUID(event))
        except ValueError:
            found = None
        if found is None:
            raise PrimumError(ErrorCode.EVENT_UNKNOWN, {"id": event})
        if found.source == "element":
            raise PrimumError(ErrorCode.EVENT_NOT_FIREABLE, {"id": event, "name": found.name})
        if self._panic:
            raise PrimumError(ErrorCode.PANIC_ACTIVE)
        now = self._clock()
        self._trace_runs(now, ENDED)
        self._act_on(found.id, now)
        self._settle(now)
        self._notify()

    def panic(self) -> None:
        """Latch panic, stop every sequence and put every output in its safe state.

        Panic is latched before the safe state is tried, so no command gets through even if
        some output fails; that failure is raised (``hal.safe_state_incomplete``,
        ``hal.safe_state_unverified``). Every test and all manual control end. What panic
        could not make safe is then tried again every ``RETRY_REST_S``, whatever it was
        doing, and says so (``rest_failed``): a panic that fails must not leave an output on
        for good that would have gone off by itself.
        """
        now = self._clock()
        self._trace_runs(now, ENDED)
        latched = self._traced(Kind.PANIC_ON) if not self._panic else None
        self._panic = True
        self._held.clear()  # nothing is left to expire: everything rests now
        failing = frozenset(self._retry_at)  # said already: not again at every panic
        self._retry_at.clear()
        self._last.clear()
        if self._engine is not None:
            self._engine.stop_all()
        self._trace_runs(now, "panic", latched)
        not_safe: list[str] = []
        try:
            self._hal.apply_safe_state()
        except Exception as error:
            not_safe = self._not_safe(error)
            raise
        finally:
            retry_at = self._clock() + RETRY_REST_S
            for key, output in self._outputs.items():
                told: dict[str, ErrorParam] = {"id": key, "name": output.name}
                if key in not_safe:
                    self._retry_at[key] = retry_at
                    self._at.pop(key, None)
                    if key not in failing:
                        self._traced(Kind.OUTPUT_FAILED, told, latched)
                else:
                    self._at[key] = output.rest_level
                    # It was failing, and panic made it safe: every failure noted gets
                    # its recovery, or it would read as broken for ever.
                    if key in failing:
                        self._traced(Kind.OUTPUT_RECOVERED, told, latched)
            self._notify()

    def release_panic(self) -> None:
        """Accept commands again. Outputs stay in their safe state until commanded."""
        if not self._panic:
            return
        self._panic = False
        self._traced(Kind.PANIC_RELEASED)
        self._notify()

    def subscribe(self, listener: Listener) -> Callable[[], None]:
        """Call ``listener`` with the new state after every change; returns an unsubscribe."""
        self._listeners.append(listener)
        return lambda: self._listeners.remove(listener)

    def _local(self) -> datetime | None:
        """The time now where the project is, without its zone: what ``core`` reads a
        schedule against. ``None`` while the time is not known, or the package has no
        schedules to read."""
        if self._zone is None:
            return None
        trusted = self._wall()
        return None if trusted is None else trusted.astimezone(self._zone).replace(tzinfo=None)

    def _until_schedules_s(self) -> float:
        """In how long the schedules are next due a look: at once the first time, then as
        each minute turns, since their times are whole minutes."""
        if not self._looked:
            return 0.0
        local = self._local()
        if local is None:
            return CLOCK_POLL_S
        gone = local.second + local.microsecond / 1_000_000
        return SECONDS_PER_MINUTE - gone + AFTER_THE_MINUTE_S

    def _due_schedules(self) -> list[UUID]:
        """The schedules that happen since they were last looked at (``core`` says which),
        and remember that they were. While the time is not known, none: and when it comes
        to be, those with a window open.

        ``core`` is told the local time now and the local time of the look before. That one
        is counted back from now by the time that really went by (instants, not what the
        clock on the wall said then): when summer time starts the wall goes from 01:59 to
        03:00 in a minute, and a time at 03:00 was passed a minute ago, not an hour.
        """
        self._looked = True
        trusted = None if self._zone is None else self._wall()
        if trusted is None:
            self._looked_at = self._instant = None
            self._open = None
            return []
        local = trusted.astimezone(self._zone).replace(tzinfo=None)
        latest, before = self._looked_at, self._instant
        self._instant = trusted
        self._open = frozenset(s.id for s in self._schedules if is_open(s, local))
        since = None
        if latest is not None and before is not None:
            if local < latest:
                if latest - local <= CLOCK_BACK:
                    return []  # an hour lived twice: nothing happens again until it is past
            else:
                # Never before the latest time already looked at: what happened up to it
                # has happened.
                since = max(local - (trusted - before), latest)
        self._looked_at = local
        # A window opens against what was open at the look before, as that look saw it;
        # ``since`` may be a time of day that never was. With the time newly known, none was.
        # Not against the look just before either, while the clock was being waited for:
        # in the hour lived twice a window closes and opens again, and it opened once.
        previously = self._were_open if since is not None else frozenset[UUID]()
        self._were_open = self._open
        return [
            schedule.id
            for schedule in self._schedules
            if happens(schedule, schedule.id in previously, since, local)
        ]

    def _open_schedules(self) -> frozenset[UUID] | None:
        """The schedules with a window open now, for the automations that only act during
        some; ``None`` while the time is not known."""
        local = self._local()
        if local is None:
            return None
        return frozenset(s.id for s in self._schedules if is_open(s, local))

    def _traced(
        self, kind: Kind, params: Mapping[str, ErrorParam] | None = None, cause: int | None = None
    ) -> int:
        """Note something in the trace, at the time it is now; its number.

        The time of day goes with it when the board knows it. That it came to be known, or
        stopped being, is an entry of its own, before the first one it changes: whatever the
        package, with schedules or without. Only the service starting comes before it."""
        since_start = _ms(self._clock() - self._started)
        time = self._wall()
        turned = (time is not None) != self._time_traced
        self._time_traced = time is not None
        change = Kind.TIME_KNOWN if time is not None else Kind.TIME_UNKNOWN
        if turned and self.trace.last:
            self.trace.add(change, {}, since_start, time)
        number = self.trace.add(kind, params or {}, since_start, time, cause)
        if turned and number == 1:
            self.trace.add(change, {}, since_start, time)
        return number

    def _source(self, source: UUID) -> dict[str, ErrorParam]:
        """An event or a schedule, as the trace names what happened."""
        event = self._events.get(source)
        if event is not None:
            return {"id": str(source), "name": event.name, "source": event.source}
        schedule = next(s for s in self._schedules if s.id == source)
        return {"id": str(source), "name": schedule.name, "source": "schedule"}

    def _trace_runs(self, now: float, by: str, cause: int | None = None) -> None:
        """Note the sequences that started or stopped running since the trace last looked,
        and who did it (``by``): ``ENDED`` for those that reached their end on their own.
        A sequence started while it runs is one entry, a restart."""
        if self._engine is None:
            return
        runs = frozenset(self._engine.running(_ms(now)))
        gone, new = self._traced_runs - runs, runs - self._traced_runs
        self._traced_runs = runs
        # Asked to stop up to this look, and no further: a stop that found nothing running
        # must not be remembered for a run that starts after it.
        asked_to_stop, self._asked_to_stop = self._asked_to_stop, set()
        names = {sequence.id: sequence.name for sequence in self._engine.sequences}
        groups = {sequence.id: sequence.exclusive_group for sequence in self._engine.sequences}
        taken = {groups[run.sequence] for run in new} - {None}
        restarted = {run.sequence for run in new} & {run.sequence for run in gone}
        for run in sorted(gone, key=lambda run: run.started_ms):
            if run.sequence in restarted:
                continue
            told: dict[str, ErrorParam] = {"id": str(run.sequence), "name": names[run.sequence]}
            if by == ENDED:
                self._traced(Kind.SEQUENCE_ENDED, told, cause)
            else:
                # Stopped by one that started in its exclusive group, not by who started it:
                # unless it was asked to stop, and then it was stopped by who asked.
                asked = by != ENDED and run.sequence in asked_to_stop
                why = "exclusive_group" if groups[run.sequence] in taken and not asked else by
                self._traced(Kind.SEQUENCE_STOPPED, {**told, "by": why}, cause)
        for run in sorted(new, key=lambda run: run.started_ms):
            told = {"id": str(run.sequence), "name": names[run.sequence], "by": by}
            if run.sequence in restarted:
                told["restarted"] = True
            self._traced(Kind.SEQUENCE_STARTED, told, cause)

    def _trace_value(self, variable: PackageVariable, by: str, cause: int | None = None) -> None:
        told: dict[str, ErrorParam] = {
            "id": str(variable.id),
            "name": variable.name,
            "value": self._values[variable.id],
            "by": by,
        }
        self._traced(Kind.VARIABLE_CHANGED, told, cause)

    def _act_on(self, source: UUID, now: float) -> None:
        """Something happened: the automations that wait for it act, each condition worked
        out on the values the variables have now, before any of them acts.

        Nothing gets out of here, whatever goes wrong: the next event must still be dealt
        with, and whoever reads the inputs stops listening to them on an error.
        """
        what = self._source(source)
        name = what["name"]
        log.info("event %s (%s)", name, source)
        happened = self._traced(Kind.EVENT_HAPPENED, what)
        try:
            concerned = verdicts(self._automations, source, self._values, self._open_schedules())
        except Exception:
            log.exception("event %s could not be dealt with: its automations did nothing", name)
            self._traced(Kind.EVENT_FAILED, what, happened)
            return
        for verdict in concerned:
            automation = verdict.automation
            told: dict[str, ErrorParam] = {"id": str(automation.id), "name": automation.name}
            problem: PrimumError | None = None
            if verdict.failure is not None:
                params = {"automation": automation.name, "reason": verdict.failure.reason}
                problem = PrimumError(ErrorCode.AUTOMATION_CONDITION_FAILED, params)
                log.warning("%s", problem)
            elif verdict.acts:
                acted = self._traced(Kind.AUTOMATION_ACTED, told, happened)
                problem = self._do_all(automation, now, acted)
                self._trace_runs(now, "automation", acted)
            else:
                self._traced(Kind.AUTOMATION_DID_NOT_ACT, told, happened)
            # Concerned, and nothing went wrong: also when its condition was just false.
            if problem is None:
                self._problems.pop(automation.id, None)
            else:
                self._problems[automation.id] = problem
                # ``problem`` is the code the state gives the automation; what an action
                # failed with, when it says, is ``failure``.
                details = {
                    "failure" if name == "problem" else name: value
                    for name, value in problem.params.items()
                    if name != "automation"
                }
                failed = {**told, **details, "problem": problem.code.value}
                self._traced(Kind.AUTOMATION_FAILED, failed, happened)

    def _do_all(self, automation: PackageAutomation, now: float, cause: int) -> PrimumError | None:
        """Do the actions of an automation, in order; the first that failed, if any did.
        One that fails does not stop the ones after it."""
        log.info("automation %s acts", automation.name)
        problem: PrimumError | None = None
        for action in automation.do:
            try:
                self._do(action, now, cause)
            except Exception as error:
                params = {"automation": automation.name, "action": action.action}
                if isinstance(error, PrimumError):
                    params["problem"] = error.code.value
                log.exception("automation %s: %s failed", automation.name, action.action)
                problem = problem or PrimumError(ErrorCode.AUTOMATION_ACTION_FAILED, params)
        return problem

    def _do(self, action: PackageAction, now: float, cause: int) -> None:
        """One action of an automation. A package that holds together gives each what it
        needs (``primum_core.package``): a sequence, or a variable and a value of its type."""
        if self._engine is not None and action.sequence is not None:
            if action.action == "start_sequence":
                self._engine.start(action.sequence, _ms(now))
            else:
                self._engine.stop(action.sequence)
                self._asked_to_stop.add(action.sequence)
            return
        if action.variable is None:
            raise ValueError(f"{action.action} names nothing to act on")
        variable = self._variables[action.variable]
        if action.action == "increment_variable":
            # One operation on the value, never a read here and a write later (the event
            # loop runs one thing at a time): two events cannot lose a count.
            self._values[variable.id] = incremented(
                variable, self._values[variable.id], _amount(action.value)
            )
        elif action.value is not None:
            self._values[variable.id] = action.value
        self._trace_value(variable, "automation", cause)

    def _not_safe(self, error: Exception) -> list[str]:
        """The outputs a failed safe state names (by the pins in its params); every output
        when it does not say which."""
        pins = error.params.get("pins") if isinstance(error, PrimumError) else None
        if not isinstance(pins, tuple):
            return list(self._outputs)
        return [name for name, driver in self._outputs.items() if driver.pin in pins]

    def _wanted(self, key: str, now: float) -> tuple[float, Asked | None]:
        """The level output ``key`` should be at: what the highest layer with something to
        say asks of it. And the command of a sequence that asks it, when one does."""
        output = self._outputs[key]
        if self._panic:
            return output.rest_level, None
        held = self._held.get(key)
        if held is not None:
            return held.level, None
        asked = self._asked(key, now)
        if asked is None:
            return output.rest_level, None
        return _level_at(asked, self._motion_of(key, asked, now), _ms(now)), asked

    def _asked(self, key: str, now: float) -> Asked | None:
        """What the sequences ask of output ``key``, if anything."""
        if self._engine is None:
            return None
        return self._engine.asked(UUID(key), _ms(now))

    def _motion_of(self, key: str, asked: Asked, now: float) -> _Motion:
        """What the command asks of its output, worked out the first time it commands it and
        kept: its variables are read then, and a fade without a ``from`` starts from the
        level the output has then."""
        command = asked.command
        known = (asked.sequence, asked.since_ms, command)
        motion = self._motions.get(known)
        if motion is None:
            output = self._outputs[key]
            arguments = {
                argument.name: self._values[argument.variable]
                if argument.variable is not None
                else argument.value
                for argument in command.arguments
            }
            given = {name: value for name, value in arguments.items() if value is not None}
            end = output.level_for(command.action, given)
            start = None
            if command.duration_ms > 0 and output.moves(command.action):
                start = output.start_level_for(command.action, given)
                if start is None:
                    start = self._level_before(key, asked, _ms(now))
            motion = self._motions[known] = _Motion(end, start)
        return motion

    def _level_before(self, key: str, asked: Asked, now_ms: int) -> float:
        """The level output ``key`` has when ``asked`` first commands it: where a fade
        without a ``from`` starts from.

        If a command of a sequence was the last to take it anywhere, it is where that
        command had it, by its own time, at the instant it handed the output over: its end
        if its action was over, however long ago its last step was written. A fade written
        every 20 ms is rarely written at its last instant, and the one that follows must
        start from where it ended, not from its last step.

        The handover is when the command before stopped being in force, never before
        ``asked`` started and never after now: a command that starts under a higher
        priority gets the output when that one ends, at the level it left it, not at the
        one it had when this command started. A command that was no longer in force when
        this one started handed the output to something else meanwhile; then, and when no
        sequence had the output, it is the level it was last taken to, read from the
        hardware only if that is not known.
        """
        last = self._last.get(key)
        if last is not None:
            before, motion = last
            until = before.command.until_ms
            ends = None if until is None else before.since_ms - before.command.at_ms + until
            if ends is None or ends >= asked.since_ms:
                handed_over = max(asked.since_ms, now_ms if ends is None else min(ends, now_ms))
                return _level_at(before, motion, handed_over)
        known_level = self._at.get(key)
        return self._outputs[key].level if known_level is None else known_level

    def _note(self, now: float) -> None:
        """Fix what every command that commands an output now asks of it, before anything is
        written: so a fade without a ``from`` starts from the level its output had, whoever
        commanded it, and also while a person holds the output. And forget the commands of
        sequences that no longer run."""
        if self._engine is None:
            return
        for key in self._outputs:
            asked = self._asked(key, now)
            if asked is None:
                continue
            # If what this output is asked cannot be worked out (a value its driver refuses),
            # ``_settle`` finds the same, logs it, says so in the state and tries again: here
            # it must only not keep the other outputs from being settled.
            with contextlib.suppress(Exception):
                self._motion_of(key, asked, now)
        runs = {(run.sequence, run.started_ms) for run in self._engine.running(_ms(now))}
        self._motions = {
            known: motion
            for known, motion in self._motions.items()
            if (known[0], known[1] - known[2].at_ms) in runs
        }

    def _moving(self, now: float) -> frozenset[str]:
        """The outputs a sequence is moving right now: those written at every step."""
        if self._panic or self._engine is None:
            return frozenset()
        moving: set[str] = set()
        for key in self._outputs:
            asked = None if key in self._held else self._asked(key, now)
            if asked is None or asked.settled:
                continue
            try:
                motion = self._motion_of(key, asked, now)
            except Exception:  # noqa: S112 (an output that cannot be worked out moves nothing)
                continue  # ``_settle`` says so; the timer must still be told when to come
            if motion.start is not None and motion.start != motion.end:
                moving.add(key)
        return frozenset(moving)

    def _settle(self, now: float) -> frozenset[str]:
        """Take each output to the level it should be at, if it is not known to be there, or
        if it failed to get there and is due to be tried again. The outputs it tried."""
        self._note(now)
        self._settled_at = now
        tried: set[str] = set()
        for key, output in self._outputs.items():
            retry_at = self._retry_at.get(key)
            if retry_at is not None and retry_at > now:
                continue
            try:
                wanted, asked = self._wanted(key, now)
                if retry_at is None and key in self._at and self._at[key] == wanted:
                    self._taken_by(key, asked, now)
                    continue
                tried.add(key)
                output.go_to(wanted)
            except Exception as error:  # the others must still be taken where they should be
                tried.add(key)
                # Said once, not at every retry: its state goes on saying it meanwhile.
                if retry_at is None:
                    log.error(
                        "%s could not be taken where it should be (trying again every %g s): %s",
                        output.name,
                        RETRY_REST_S,
                        error,
                    )
                    self._traced(Kind.OUTPUT_FAILED, {"id": key, "name": output.name})
                self._retry_at[key] = now + RETRY_REST_S
                self._at.pop(key, None)
                self._last.pop(key, None)
            else:
                if retry_at is not None:
                    log.info("%s is where it should be after all", output.name)
                    self._traced(Kind.OUTPUT_RECOVERED, {"id": key, "name": output.name})
                    del self._retry_at[key]
                self._at[key] = wanted
                self._taken_by(key, asked, now)
        return frozenset(tried)

    def _taken_by(self, key: str, asked: Asked | None, now: float) -> None:
        """Remember which command of a sequence has output ``key`` where it is, if one has."""
        if asked is None:
            self._last.pop(key, None)
        else:
            self._last[key] = (asked, self._motion_of(key, asked, now))

    def _controlled_by(self, key: str, now: float) -> str | None:
        if self._panic:
            return None
        held = self._held.get(key)
        if held is not None:
            return MANUAL if held.until is None else TEST
        return None if self._asked(key, now) is None else SEQUENCE

    def _sequence(self, sequence: str) -> tuple[Engine, UUID]:
        """The engine and the id of a sequence asked for by text; ``sequence.unknown`` when
        there is no package, or the text is no id."""
        try:
            found = UUID(sequence)
        except ValueError:
            found = None
        if self._engine is None or found is None:
            raise PrimumError(ErrorCode.SEQUENCE_UNKNOWN, {"id": sequence})
        return self._engine, found

    def _running(self, now: float) -> tuple[UUID, ...]:
        if self._engine is None:
            return ()
        return tuple(run.sequence for run in self._engine.running(_ms(now)))

    def _sequences(self, now: float) -> tuple[SequenceState, ...]:
        if self._engine is None:
            return ()
        running = set(self._running(now))
        return tuple(
            SequenceState(str(sequence.id), sequence.name, sequence.id in running)
            for sequence in self._engine.sequences
        )

    def _remaining_ms(self, key: str, now: float) -> int | None:
        held = self._held.get(key)
        if held is None or held.until is None:
            return None
        return max(0, round((held.until - now) * MS_PER_S))

    def _notify(self) -> None:
        self._told_at = self._clock()
        self._ran = self._running(self._told_at)
        state = self.state()
        for listener in tuple(self._listeners):
            listener(state)


def _level_at(asked: Asked, motion: _Motion, at_ms: int) -> float:
    """The level a command of a sequence asks of its output at ``at_ms``: where it ends, or,
    while it moves there, as far along as its time is."""
    length = asked.command.duration_ms
    if motion.start is None or length == 0:
        return motion.end
    gone = min(1.0, max(0.0, (at_ms - asked.since_ms) / length))
    return motion.start + (motion.end - motion.start) * gone


def _refusal(variable: PackageVariable, value: Value) -> PrimumError | None:
    """Why a variable does not take a value, if it does not: ``variable.value_invalid``
    (``name``, ``type``) for one of another type or that is no number (NaN, an infinity),
    ``variable.value_out_of_range`` (``name``, ``value``, and the ``min`` and ``max`` it
    has) for a number outside its limits."""
    # NaN and the infinities are no values: NaN is neither under a minimum nor over a
    # maximum, so it would pass the limits and fail every command that read it.
    finite = not isinstance(value, float) or math.isfinite(value)
    if not fits(value, variable.type) or not finite:
        params = {"name": variable.name, "type": variable.type}
        return PrimumError(ErrorCode.VARIABLE_VALUE_INVALID, params)
    if variable.type in NUMERIC and not isinstance(value, bool | str):
        below = variable.min is not None and value < variable.min
        if below or (variable.max is not None and value > variable.max):
            limits = {"min": variable.min, "max": variable.max}
            given = {key: limit for key, limit in limits.items() if limit is not None}
            params = {"name": variable.name, "value": value, **given}
            return PrimumError(ErrorCode.VARIABLE_VALUE_OUT_OF_RANGE, params)
    return None


def _amount(value: Value | None) -> float | None:
    """How much an increment adds: the number the action carries, if it carries one."""
    if value is None or isinstance(value, bool | str):
        return None
    return value


def _ms(seconds: float) -> int:
    """A time of the controller's clock in the whole milliseconds the engine counts in."""
    return round(seconds * MS_PER_S)


def _over(held: _Held, now: float) -> bool:
    return held.until is not None and held.until <= now
