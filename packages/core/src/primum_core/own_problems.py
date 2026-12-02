"""The problems an object of a project has on its own: the ones ``primum validate`` gives
about it alone, whatever the rest of its file has.

An operation is refused when the object it changes would have one it did not have
(``primum_core.operations``, decision 0037). The object is judged as the JSON it is, at its
place in its file, so one whose file does not validate is judged too: a problem elsewhere in
the file neither hides its own nor counts against an operation on it.
"""

from collections.abc import Callable, Iterator
from dataclasses import replace
from pathlib import PurePosixPath

from primum_core.documents import at, written
from primum_core.errors import CoreErrorCode, Issue, Location
from primum_core.formats import file_id, read_manifest
from primum_core.json_values import JsonObject, is_array, is_object
from primum_core.pointers import Step, pointer
from primum_core.schema_validation import validate, validate_definition
from primum_core.values import EXPECTED, check_value
from primum_core.variants import (
    ELEMENT_CASES,
    VariableValues,
    check_element_case,
    check_one_value,
    check_variable_values,
)
from primum_core.workspace import MANIFEST

type IssuesOf = Callable[[JsonObject], frozenset[Issue]]

VARIABLES_SCHEMA = "variables.schema.json"
HARDWARE_SCHEMA = "hardware.schema.json"
SEQUENCE_SCHEMA = "sequence.schema.json"
# What a sequence lists: each has problems of its own, which are not the sequence's.
SEQUENCE_LISTS = ("parameters", "tracks", "blocks")


def manifest_issues(document: JsonObject) -> frozenset[Issue]:
    return frozenset(read_manifest(MANIFEST, written(document)).issues)


def variable_issues(path: PurePosixPath, steps: tuple[Step, ...]) -> IssuesOf:
    """The problems of the variable at ``steps``, on its own: the ones ``primum validate``
    gives about it, whatever the rest of its file has. A problem elsewhere in the file does
    not hide this variable's, nor does it count against an operation on it.

    Nor does a field the schema finds fault with hide the rest: the values are checked on
    whatever of them can be judged (``_values_to_judge``)."""

    def issues_of(document: JsonObject) -> frozenset[Issue]:
        location = Location(path, file_id=file_id(document))
        variable = at(document, steps)
        malformed = frozenset(
            validate_definition(VARIABLES_SCHEMA, "variable", variable, location, steps)
        )
        values = _values_to_judge(variable)
        if values is None:
            return malformed
        return malformed | frozenset(check_variable_values(values, steps, location))

    return issues_of


def constant_issues(path: PurePosixPath, steps: tuple[Step, ...]) -> IssuesOf:
    """The problems of the constant at ``steps``, on its own: what its schema says, and its
    value against its type when both can be judged."""

    def issues_of(document: JsonObject) -> frozenset[Issue]:
        location = Location(path, file_id=file_id(document))
        constant = at(document, steps)
        malformed = frozenset(
            validate_definition(VARIABLES_SCHEMA, "constant", constant, location, steps)
        )
        if not is_object(constant):
            return malformed
        value_type, value = constant.get("type"), constant.get("value")
        if not isinstance(value_type, str) or value_type not in EXPECTED:
            return malformed
        if not isinstance(value, str | int | float | bool):
            return malformed
        wrong = check_value(value, value_type, (*steps, "value"), location)
        return malformed if wrong is None else malformed | {wrong}

    return issues_of


def _values_to_judge(variable: object) -> VariableValues | None:
    """The values of a variable as its JSON has them, each one taken if it is what its schema
    asks and left out if not: a field the schema does not know (a newer Primum's), a limit
    that is a text, an initial value that is missing, ``null`` or a list. What is left is
    checked as ever. A name that is none is no reason to check nothing: the issues then name
    no one, and point at the variable all the same.

    Only a type that is not one leaves nothing to judge: whether limits, a step or an initial
    value fit depends on it, so they are judged once the variable has one, which
    ``set_variable`` can give it."""
    if not is_object(variable):
        return None
    value_type = variable.get("type")
    if not isinstance(value_type, str) or value_type not in EXPECTED:
        return None
    name, initial = variable.get("name"), variable.get("initial")
    return VariableValues(
        name=name if isinstance(name, str) else "",
        type=value_type,
        initial=initial if isinstance(initial, str | int | float | bool) else None,
        min=_number(variable.get("min")),
        max=_number(variable.get("max")),
        step=_number(variable.get("step")),
    )


def _number(value: object) -> float | None:
    """A JSON number as the model reads it, a float; ``None`` for anything else."""
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    return float(value)


def board_issues(path: PurePosixPath, steps: tuple[Step, ...]) -> IssuesOf:
    """The problems of the board at ``steps``, on its own: what its schema says. Whether
    there is a profile for its model is the project's to say, with the profiles it is given."""

    def issues_of(document: JsonObject) -> frozenset[Issue]:
        location = Location(path, file_id=file_id(document))
        board = at(document, steps)
        return frozenset(
            validate_definition(HARDWARE_SCHEMA, "hardwareBoard", board, location, steps)
        )

    return issues_of


def element_issues(path: PurePosixPath, steps: tuple[Step, ...]) -> IssuesOf:
    """The problems of the element at ``steps``, on its own: what its schema says, and the
    fields its type needs and the ones it does not take (a pin for an LED, a bus and an
    address for an I2C device). Whether its board is there, has that pin and has it free, and
    whether its driver takes its configuration, depend on the rest of the project and on the
    profiles and drivers: ``load_workspace`` says so, an operation does not."""

    def issues_of(document: JsonObject) -> frozenset[Issue]:
        location = Location(path, file_id=file_id(document))
        element = at(document, steps)
        malformed = frozenset(
            validate_definition(HARDWARE_SCHEMA, "element", element, location, steps)
        )
        if not is_object(element):
            return malformed
        element_type = element.get("type")
        if not isinstance(element_type, str) or element_type not in ELEMENT_CASES:
            return malformed
        present = {
            "pin": "pin" in element,
            "bus": "bus" in element,
            "address": "address" in element,
            # A false says nothing, as reading takes it: only one that is true is active low.
            "activeLow": element.get("activeLow") is True,
        }
        return malformed | frozenset(check_element_case(element_type, present, steps, location))

    return issues_of


def sequence_issues(path: PurePosixPath) -> IssuesOf:
    """The problems of what a sequence says of itself: what its schema says of its own
    fields. What it lists (its parameters, its tracks and their clips, its blocks) has
    problems of its own, which neither hide these nor count against an operation on them.
    What its priority and its exclusive group mean beside other sequences is the project's
    to say."""

    def issues_of(document: JsonObject) -> frozenset[Issue]:
        location = Location(path, file_id=file_id(document))
        return frozenset(
            issue for issue in validate(SEQUENCE_SCHEMA, document, location) if _is_own(issue)
        )

    return issues_of


def _is_own(issue: Issue) -> bool:
    place = issue.location.pointer if issue.location else ""
    return not any(place == f"/{name}" or place.startswith(f"/{name}/") for name in SEQUENCE_LISTS)


def clip_issues(path: PurePosixPath, steps: tuple[Step, ...]) -> IssuesOf:
    """The problems of the clip at ``steps``, on its own: what its schema says, and each of
    its arguments being a value or the name of one, not both and not neither. Whether its
    element is there and has that action, whether the action takes those arguments and
    whether another clip of its track is in its way depend on the rest of the project and on
    the drivers: ``load_workspace`` says so, an operation does not."""

    def issues_of(document: JsonObject) -> frozenset[Issue]:
        location = Location(path, file_id=file_id(document))
        clip = at(document, steps)
        malformed = frozenset(validate_definition(SEQUENCE_SCHEMA, "clip", clip, location, steps))
        return malformed | frozenset(_argument_issues(clip, steps, location))

    return issues_of


def _argument_issues(clip: object, steps: tuple[Step, ...], location: Location) -> Iterator[Issue]:
    """Each argument of a clip that reads as one, judged as reading the project judges it. A
    ``null`` says nothing, as reading takes it. And a name given twice, said at the second:
    reading says it too, once it knows the action (``action.param_duplicate``), but which
    of the two stands is no question of the driver's."""
    arguments = clip.get("arguments") if is_object(clip) else None
    seen: set[str] = set()
    for index, argument in enumerate(arguments if is_array(arguments) else ()):
        if not is_object(argument):
            continue
        place = (*steps, "arguments", index)
        written, named = argument.get("value") is not None, argument.get("valueOf") is not None
        yield from check_one_value(written, named, place, location)
        name = argument.get("name")
        if not isinstance(name, str):
            continue
        if name in seen:
            code = CoreErrorCode.OPERATION_ARGUMENT_REPEATED
            yield Issue(code, {"name": name}, replace(location, pointer=pointer(place)))
        seen.add(name)
