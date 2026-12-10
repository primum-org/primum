"""Fields that depend on the case: what a schema without variants cannot say.

Some objects take different fields depending on one of them: an element on a GPIO needs a
``pin`` while an I2C device needs a ``bus`` and an ``address``; an event from an element needs
the element; an automation action that starts a sequence names it; only a numeric variable has
limits and a step; an argument of a clip is a value or the name of one. A missing field is
``schema.missing_field`` and a field that does not apply to the case
is ``schema.unexpected_field``, both pointing at it.

Constants and variables also carry a value of their declared type, a variable's initial
value lies within its limits and its step is one its type can take (``value.expected_*``,
``variable.*``).
"""

from collections.abc import Iterator, Mapping
from dataclasses import dataclass, replace

from primum_core.errors import CoreErrorCode, Issue, Location
from primum_core.generated.model import (
    Automation,
    AutomationAction,
    Element,
    Event,
    Hardware,
    Sequence,
    Variable,
    Variables,
)
from primum_core.pointers import Step, field_name, pointer
from primum_core.references import LocatedContent
from primum_core.values import NUMERIC, Value, as_written, check_value


@dataclass(frozen=True)
class _Case:
    """The fields one case needs, and the ones it must not have."""

    required: frozenset[str] = frozenset()
    unexpected: frozenset[str] = frozenset()


def _case(required: str = "", unexpected: str = "") -> _Case:
    return _Case(frozenset(required.split()), frozenset(unexpected.split()))


GPIO_ELEMENT = _case(required="pin", unexpected="bus address")
ELEMENT_CASES: Mapping[str, _Case] = {
    "digital_output": GPIO_ELEMENT,
    "digital_input": GPIO_ELEMENT,
    # Never active low: its driver writes the duty as it is, so wired that way the element
    # would rest fully on, in panic and in its safe state too. Until a driver can invert it.
    "pwm_output": _case(required="pin", unexpected="bus address activeLow"),
    "i2c_device": _case(required="bus address", unexpected="pin activeLow"),
}
EVENT_CASES: Mapping[str, _Case] = {
    "element": _case(required="element trigger"),
    "ui": _case(unexpected="element trigger"),
    "api": _case(unexpected="element trigger"),
}
ACTION_CASES: Mapping[str, _Case] = {
    "start_sequence": _case(required="sequence", unexpected="variable value"),
    "stop_sequence": _case(required="sequence", unexpected="variable value"),
    "set_variable": _case(required="variable value", unexpected="sequence"),
    # value is the amount, 1 when absent.
    "increment_variable": _case(required="variable", unexpected="sequence"),
}


def check_variants(file: LocatedContent) -> tuple[Issue, ...]:
    """Every field missing for its case, or present where the case does not use it."""
    content = file.content
    match content:
        case Hardware():
            return tuple(
                issue
                for index, element in enumerate(content.elements)
                for issue in _check(
                    ELEMENT_CASES[element.type],
                    _element_fields(element),
                    ("elements", index),
                    file.location,
                )
            )
        case Event():
            return tuple(
                _check(EVENT_CASES[content.source], _event_fields(content), (), file.location)
            )
        case Automation():
            return tuple(
                issue
                for index, action in enumerate(content.do)
                for issue in _check(
                    ACTION_CASES[action.action],
                    _action_fields(action),
                    ("do", index),
                    file.location,
                )
            )
        case Variables():
            return tuple(_variables_issues(content, file.location))
        case Sequence():
            return tuple(_clip_argument_issues(content, file.location))
        case _:
            return ()


def _clip_argument_issues(content: Sequence, location: Location) -> Iterator[Issue]:
    """An argument of a clip is a value or the name of one (``valueOf``): one of the two."""
    for track_index, track in enumerate(content.tracks):
        for clip_index, clip in enumerate(track.clips):
            for index, argument in enumerate(clip.arguments):
                steps = ("tracks", track_index, "clips", clip_index, "arguments", index)
                written, named = argument.value is not None, argument.value_of is not None
                yield from check_one_value(written, named, steps, location)


def check_one_value(
    written: bool, named: bool, steps: tuple[Step, ...], location: Location
) -> Iterator[Issue]:
    """What is wrong with an argument at ``steps`` that has a value written, the name of
    one, both or neither: it is one of the two."""
    if not written and not named:
        yield from _check(_case(required="value"), {"value": False}, steps, location)
    elif written and named:
        yield from _check(_case(unexpected="valueOf"), {"valueOf": True}, steps, location)


def _variables_issues(content: Variables, location: Location) -> Iterator[Issue]:
    for index, constant in enumerate(content.constants):
        steps: tuple[Step, ...] = ("constants", index, "value")
        if issue := check_value(constant.value, constant.type, steps, location):
            yield issue
    for index, variable in enumerate(content.variables):
        yield from check_variable_values(_values_of(variable), ("variables", index), location)


@dataclass(frozen=True)
class VariableValues:
    """What of a variable is checked against each other: its type, its initial value, its
    limits and its step, with its name to say whose they are. ``initial`` is ``None`` when
    the variable has none that can be judged, and so are a limit or a step: an operation may
    be fixing a variable whose file does not validate."""

    name: str
    type: str
    initial: Value | None
    min: float | None = None
    max: float | None = None
    step: float | None = None


def check_variable_values(
    values: VariableValues, steps: tuple[Step, ...], location: Location
) -> Iterator[Issue]:
    """What a schema cannot say of one variable, found at ``steps`` in its file: limits and a
    step only on a number, its initial value of its type and within its limits, its step one
    its type can take.

    Each check is made whatever the others found, and on whatever values there are, so that
    a problem already there never hides one an operation brings (``primum_core.operations``
    refuses by the problems that are new). Only the range waits for the rest: an initial
    value is judged against limits once it is a number and they are the right way round."""
    at = replace(location, pointer=pointer(steps))
    if values.type not in NUMERIC:
        of_numbers = {
            "min": values.min is not None,
            "max": values.max is not None,
            "step": values.step is not None,
        }
        yield from _check(_case(unexpected="min max step"), of_numbers, steps, location)
    elif values.step is not None and not is_a_step(values.step, values.type):
        params = {"name": values.name, "step": as_written(values.step)}
        yield Issue(CoreErrorCode.VARIABLE_STEP_INVALID, params, at)
    initial = values.initial
    of_another_type = (
        None
        if initial is None
        else check_value(initial, values.type, (*steps, "initial"), location)
    )
    if of_another_type:
        yield of_another_type
    turned_round = _limits_turned_round(values, at)
    if turned_round:
        yield turned_round
    if of_another_type or turned_round:
        return
    if isinstance(initial, int | float) and not isinstance(initial, bool):
        below = values.min is not None and initial < values.min
        above = values.max is not None and initial > values.max
        if below or above:
            params = {"name": values.name, "initial": initial}
            yield Issue(CoreErrorCode.VARIABLE_INITIAL_OUT_OF_RANGE, params, at)


def _values_of(variable: Variable) -> VariableValues:
    return VariableValues(
        variable.name,
        variable.type,
        variable.initial,
        variable.min,
        variable.max,
        variable.step,
    )


def _limits_turned_round(values: VariableValues, at: Location) -> Issue | None:
    if values.min is None or values.max is None or values.min <= values.max:
        return None
    params = {"name": values.name, "min": as_written(values.min), "max": as_written(values.max)}
    return Issue(CoreErrorCode.VARIABLE_LIMITS_INVALID, params, at)


def is_a_step(step: float, value_type: str) -> bool:
    """More than nothing, and whole for an integer, which no fraction can be added to."""
    return step > 0 and (value_type != "integer" or float(step).is_integer())


def _element_fields(element: Element) -> Mapping[str, bool]:
    return {
        "pin": element.pin is not None,
        "bus": element.bus is not None,
        "address": element.address is not None,
        # A default of false says nothing: only an active-low I2C device is a mistake.
        "activeLow": element.active_low,
    }


def check_element_case(
    element_type: str, present: Mapping[str, bool], steps: tuple[Step, ...], location: Location
) -> tuple[Issue, ...]:
    """What an element at ``steps`` lacks or has too much of for its type, given which of
    ``pin``, ``bus``, ``address`` and ``activeLow`` it has: for whoever judges one that is
    not read yet (``primum_core.own_problems``)."""
    return tuple(_check(ELEMENT_CASES[element_type], present, steps, location))


def check_event_case(
    source: str, present: Mapping[str, bool], location: Location
) -> tuple[Issue, ...]:
    """What an event lacks or has too much of for its source, given which of ``element`` and
    ``trigger`` it has: for whoever judges one that is not read yet."""
    return tuple(_check(EVENT_CASES[source], present, (), location))


def check_action_case(
    action: str, present: Mapping[str, bool], steps: tuple[Step, ...], location: Location
) -> tuple[Issue, ...]:
    """What an action of an automation at ``steps`` lacks or has too much of, given which of
    ``sequence``, ``variable`` and ``value`` it has: for whoever judges one not read yet."""
    return tuple(_check(ACTION_CASES[action], present, steps, location))


def _event_fields(event: Event) -> Mapping[str, bool]:
    return {"element": event.element is not None, "trigger": event.trigger is not None}


def _action_fields(action: AutomationAction) -> Mapping[str, bool]:
    return {
        "sequence": action.sequence is not None,
        "variable": action.variable is not None,
        "value": action.value is not None,
    }


def _check(
    case: _Case, present: Mapping[str, bool], steps: tuple[Step, ...], location: Location
) -> Iterator[Issue]:
    for name in sorted(case.required):
        if not present[name]:
            yield Issue(
                CoreErrorCode.SCHEMA_MISSING_FIELD,
                {"field": field_name((*steps, name))},
                replace(location, pointer=pointer(steps)),
            )
    for name in sorted(case.unexpected):
        if present[name]:
            yield Issue(
                CoreErrorCode.SCHEMA_UNEXPECTED_FIELD,
                {"field": field_name((*steps, name))},
                replace(location, pointer=pointer((*steps, name))),
            )
