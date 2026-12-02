"""Editing a project: an operation in, the project's files with the change or why not out.

Every edit of a project, from the web UI, Primum Studio or the MCP server, is an operation
applied here (``docs/specs/operations.md``, decision 0037). A project is its files, as
``load_workspace`` takes them: path relative to the project's folder → content. The files that
come back are new; the ones given are never changed.

An operation is refused when it is not one (its shape, the fields of its ``op``), when what it
names is not in the project, or when the object it changes would have a problem of its own
that it did not have before: a name too long, a minimum above the maximum. What the change
means for the rest of the project is not judged here: a project may be left with problems, as
one being built is, and ``load_workspace`` lists them.

A file is edited as the JSON document it is, so a file with problems can be edited too: an
uploaded project that does not validate is fixed with the same operations.
"""

import json
import math
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import PurePosixPath
from uuid import UUID

from primum_core.documents import (
    ID_FIELD,
    Document,
    Files,
    documents,
    file_with_id,
    holds_id,
    is_id,
    json_object,
    written,
)
from primum_core.errors import CoreErrorCode, Issue, Location
from primum_core.file_operations import create_file, delete_file, move_file
from primum_core.formats import (
    MAX_DEPTH,
    Parsed,
    file_id,
    has_half_a_character,
    is_too_nested,
    read_manifest,
)
from primum_core.generated.model import parse_operation
from primum_core.generated.schemas import SCHEMAS
from primum_core.json_values import JsonObject, as_list, as_object, is_array, is_object
from primum_core.pointers import Step, field_name, pointer
from primum_core.schema_validation import validate, validate_definition
from primum_core.values import EXPECTED, check_value
from primum_core.variants import VariableValues, check_variable_values
from primum_core.workspace import MANIFEST

type IssuesOf = Callable[[JsonObject], frozenset[Issue]]

OPERATION_SCHEMA = "operation.schema.json"
PROJECT_SCHEMA = "project.schema.json"
VARIABLES_SCHEMA = "variables.schema.json"
VARIABLES_SUFFIX = ".vars"
FILE_FIELD = "file"
NAME_FIELD = "name"
OP_FIELD = "op"
CLEAR_FIELD = "clear"
# Issues of an operation point at no file: this place is only for reading it, and is dropped.
NOWHERE = Location(PurePosixPath())


SET, CREATE, DELETE = "set", "create", "delete"


@dataclass(frozen=True)
class _Listed:
    """A kind of thing a ``.vars`` file lists, each with its id: the field that lists them,
    their definition in the schema, the code that says none has the id asked for, and the
    problems one has on its own, at its place in its file."""

    field: str
    definition: str
    unknown: CoreErrorCode
    issues_of: Callable[[PurePosixPath, tuple[Step, ...]], IssuesOf]


@dataclass(frozen=True)
class _Kind:
    """What an ``op`` takes: the field that names what it changes, if it names something
    there is, the fields it may give, the ones it may take away and the ones it must give.
    And what it does: change what the manifest says or a listed thing is, add one to the
    list of a file (named by ``target``), or take one away."""

    target: str | None
    settable: frozenset[str]
    clearable: frozenset[str] = frozenset()
    required: frozenset[str] = frozenset()
    listed: _Listed | None = None
    verb: str = SET


def _kind(
    target: str | None,
    settable: str,
    clearable: str = "",
    required: str = "",
    *,
    listed: _Listed | None = None,
    verb: str = SET,
) -> _Kind:
    sets = (frozenset(names.split()) for names in (settable, clearable, required))
    return _Kind(target, *sets, listed=listed, verb=verb)


# The operations on whole files: each takes the project's files and the operation, checked.
FILE_OPERATIONS: Mapping[str, Callable[[Files, JsonObject], Parsed[Files]]] = {
    "create_file": create_file,
    "move_file": move_file,
    "delete_file": delete_file,
}


@dataclass(frozen=True)
class _Target:
    """The object an operation changes: its file, decoded, and the schema of the file, where
    it is inside it, the order its fields are written in (the one of its schema) and the
    problems it has on its own."""

    path: PurePosixPath
    document: Document
    schema: str
    steps: tuple[Step, ...]
    field_order: Sequence[str]
    issues_of: IssuesOf


def apply_operation(files: Files, operation: object) -> Parsed[Files]:
    """The project's files with ``operation`` (a decoded JSON document) applied, or the issues
    that refuse it. Only the file it changes is new; it is written again whole. An operation
    that changes nothing gives back the files it was given."""
    issues = tuple(_operation_issues(operation))
    if issues:
        return Parsed(None, issues)
    document = as_object(operation)
    op = parse_operation(document).op
    if op in FILE_OPERATIONS:
        return FILE_OPERATIONS[op](files, document)
    kind = KINDS[op]
    if kind.verb == CREATE:
        return _created(files, kind, document)
    target = _target(files, kind, document)
    if not isinstance(target, _Target):
        return Parsed(None, target)
    if kind.verb == DELETE:
        return _written(files, target, as_object(_without(target.document, target.steps)))
    before = target.document
    after = as_object(_changed(before, target.steps, target.field_order, kind, document))
    if not _holds_only_json(after):
        return Parsed(None, _unwritable(target, after))
    if _holds_only_json(before) and _dumped(before) == _dumped(after):
        return Parsed(files)
    added = _added(target.issues_of(before), target.issues_of(after), NAME_FIELD in document)
    if added:
        return Parsed(None, tuple(sorted(added, key=_by_place)))
    return Parsed({**files, target.path: written(after)})


def _added(before: frozenset[Issue], after: frozenset[Issue], renamed: bool) -> frozenset[Issue]:
    """The problems the object has now and did not have. An issue says whose it is by name
    (``variable.initial_out_of_range`` of *brightness*): under another name the problem it
    had is the same one, not a new one, so an operation that gives a name compares them
    without it. What is refused is said with the name the operation gives."""
    if not renamed:
        return after - before
    had = {_unnamed(issue) for issue in before}
    return frozenset(issue for issue in after if _unnamed(issue) not in had)


def _unnamed(issue: Issue) -> Issue:
    params = {name: value for name, value in issue.params.items() if name != NAME_FIELD}
    return replace(issue, params=params)


def _operation_issues(operation: object) -> Iterator[Issue]:
    """What makes ``operation`` not one: its shape, then the fields of its ``op``."""
    if is_too_nested(operation):
        yield Issue(CoreErrorCode.OPERATION_TOO_NESTED, {"max": MAX_DEPTH})
        return
    if has_half_a_character(operation):
        yield Issue(CoreErrorCode.OPERATION_INVALID_TEXT)
        return
    not_numbers = tuple(_not_a_number_issues(operation))
    if not_numbers:
        yield from not_numbers
        return
    if _clears_where_nothing_can_be(operation):
        yield Issue(CoreErrorCode.SCHEMA_UNEXPECTED_FIELD, {"field": CLEAR_FIELD})
        return
    malformed = validate(OPERATION_SCHEMA, operation, NOWHERE)
    if malformed:
        yield from (replace(issue, location=None) for issue in malformed)
        return
    document = as_object(operation)
    kind = KINDS[parse_operation(document).op]
    cleared = [str(name) for name in as_list(document.get(CLEAR_FIELD, []))]
    for name in (kind.target, *sorted(kind.required)):
        if name is not None and name not in document:
            yield Issue(CoreErrorCode.SCHEMA_MISSING_FIELD, {"field": name})
    for name in document:
        if name not in {OP_FIELD, CLEAR_FIELD, kind.target} | kind.settable:
            yield Issue(CoreErrorCode.SCHEMA_UNEXPECTED_FIELD, {"field": name})
    for index, name in enumerate(cleared):
        if name not in kind.clearable:
            field = field_name((CLEAR_FIELD, index))
            yield Issue(CoreErrorCode.SCHEMA_UNEXPECTED_FIELD, {"field": field})
        elif name in document:
            yield Issue(CoreErrorCode.OPERATION_SET_AND_CLEARED, {"field": name})


def _clears_where_nothing_can_be(operation: object) -> bool:
    """Whether ``operation`` has ``clear`` and its ``op`` has no field to take away. Said
    before the schema is asked: it would answer with the fields other operations clear."""
    if not is_object(operation) or CLEAR_FIELD not in operation:
        return False
    op = operation.get(OP_FIELD)
    return isinstance(op, str) and op in KINDS and not KINDS[op].clearable


def _not_a_number_issues(operation: object) -> Iterator[Issue]:
    """Numbers JSON does not have and no float can hold: ``NaN``, an infinity, an integer of
    hundreds of digits. Reading a file turns them away (``primum_core.formats``); an operation
    arrives already decoded, by whoever calls, so they are turned away here, before they reach
    a file and are blamed on it."""
    if not is_object(operation):
        return
    for name, value in operation.items():
        if isinstance(value, int | float) and not _is_finite(value):
            yield Issue(CoreErrorCode.SCHEMA_EXPECTED_NUMBER, {"field": name})


def _is_finite(value: float) -> bool:
    try:
        return math.isfinite(value)
    except OverflowError:  # an integer too large for any float
        return False


def _target(files: Files, kind: _Kind, operation: JsonObject) -> _Target | tuple[Issue, ...]:
    """What ``operation`` changes, or the issues that say it cannot be found."""
    if kind.listed is None or kind.target is None:
        return _manifest_target(files)
    return _listed_target(files, kind.listed, UUID(str(operation[kind.target])))


def _manifest_target(files: Files) -> _Target | tuple[Issue, ...]:
    """The manifest, if it is a JSON object: one that does not validate can still be fixed."""
    if MANIFEST not in files:
        return (Issue(CoreErrorCode.PROJECT_MANIFEST_MISSING, {}, Location(MANIFEST)),)
    document = json_object(MANIFEST, files[MANIFEST])
    if isinstance(document, Issue):
        return (document,)
    order = _field_order(SCHEMAS[PROJECT_SCHEMA])
    return _Target(MANIFEST, document, PROJECT_SCHEMA, (), order, _manifest_issues)


def _manifest_issues(document: JsonObject) -> frozenset[Issue]:
    return frozenset(read_manifest(MANIFEST, written(document)).issues)


def _listed_target(files: Files, listed: _Listed, wanted: UUID) -> _Target | tuple[Issue, ...]:
    """The variable or the constant with that id, looked for in the JSON of every ``.vars``
    file, whatever problems the file has. A file that is not a JSON object cannot be looked
    in: when the thing is not found, its problem comes with the answer. An id that two have
    names neither: changing the first found could be changing the one the person is not
    looking at."""
    found: list[_Target] = []
    unsearched: list[Issue] = []
    for path in sorted(files):
        if path.suffix.lower() != VARIABLES_SUFFIX:
            continue
        document = json_object(path, files[path])
        if isinstance(document, Issue):
            unsearched.append(document)
            continue
        if not is_array(document.get(listed.field)):
            unsearched += _list_problem(path, document, listed)
            continue
        for index in _indices_with_id(document.get(listed.field), wanted):
            found.append(_target_at(path, document, listed, index))
    if not found:
        return (Issue(listed.unknown, {"id": str(wanted)}), *unsearched)
    if len(found) > 1:
        return (Issue(CoreErrorCode.ID_DUPLICATE, {"id": str(wanted)}),)
    return found[0]


def _target_at(path: PurePosixPath, document: Document, listed: _Listed, index: int) -> _Target:
    steps: tuple[Step, ...] = (listed.field, index)
    order = _field_order(_definition(VARIABLES_SCHEMA, listed.definition))
    return _Target(path, document, VARIABLES_SCHEMA, steps, order, listed.issues_of(path, steps))


def _list_problem(path: PurePosixPath, document: JsonObject, listed: _Listed) -> tuple[Issue, ...]:
    """Why a ``.vars`` file has no list to look in or to add to, as reading it says."""
    issues = validate(VARIABLES_SCHEMA, document, Location(path, file_id=file_id(document)))
    return tuple(issue for issue in issues if issue.params.get("field") == listed.field)


def _created(files: Files, kind: _Kind, operation: JsonObject) -> Parsed[Files]:
    """The project with a new variable or constant, last in the list of the ``.vars`` file
    the operation names, with the id it gives. Refused when anything in the project has that
    id, and when the new thing has a problem of its own: there is no state before it to have
    had it."""
    listed = kind.listed
    if listed is None or kind.target is None:
        raise ValueError(f"nothing is created by {operation[OP_FIELD]}")
    path = file_with_id(files, UUID(str(operation[kind.target])))
    if not isinstance(path, PurePosixPath):
        return Parsed(None, path)
    if path.suffix.lower() != VARIABLES_SUFFIX:
        wrong = {"path": path.as_posix(), "extension": VARIABLES_SUFFIX}
        return Parsed(None, (Issue(CoreErrorCode.OPERATION_WRONG_FILE_KIND, wrong),))
    document = json_object(path, files[path])
    if isinstance(document, Issue):
        return Parsed(None, (document,))
    items = document.get(listed.field)
    if not is_array(items):
        return Parsed(None, _list_problem(path, document, listed))
    id_ = UUID(str(operation[ID_FIELD]))
    if any(holds_id(each, id_) for each in documents(files)):
        return Parsed(None, (Issue(CoreErrorCode.ID_DUPLICATE, {"id": str(id_)}),))
    target = _target_at(path, document, listed, len(items))
    item = _edited({}, target.field_order, kind, {**operation, ID_FIELD: str(id_)})
    after = {**document, listed.field: [*items, item]}
    issues = target.issues_of(after) if _holds_only_json(after) else frozenset[Issue]()
    if issues:
        # They are of what was asked for: there is no place in a file for them to point at.
        # Put in order while they still have the place they would be at: without it, two of
        # one code have nothing to tell them apart, and a set gives them in any order.
        in_order = sorted(issues, key=_by_place)
        return Parsed(None, tuple(replace(issue, location=None) for issue in in_order))
    return _written(files, target, after)


def _written(files: Files, target: _Target, after: JsonObject) -> Parsed[Files]:
    """The project with the file of ``target`` holding ``after``, if it can be written."""
    if not _holds_only_json(after):
        return Parsed(None, _unwritable(target, after))
    return Parsed({**files, target.path: written(after)})


def _without(document: object, steps: tuple[Step, ...]) -> object:
    """``document`` without the item of a list at ``steps``."""
    step, *rest = steps
    if isinstance(step, int):
        items = as_list(document)
        return [*items[:step], *items[step + 1 :]]
    fields = as_object(document)
    return {**fields, step: _without(fields[step], tuple(rest))}


def _indices_with_id(items: object, wanted: UUID) -> Iterator[int]:
    if not is_array(items):
        return
    for index, item in enumerate(items):
        if is_object(item) and is_id(item.get(ID_FIELD), wanted):
            yield index


def _variable_issues(path: PurePosixPath, steps: tuple[Step, ...]) -> IssuesOf:
    """The problems of the variable at ``steps``, on its own: the ones ``primum validate``
    gives about it, whatever the rest of its file has. A problem elsewhere in the file does
    not hide this variable's, nor does it count against an operation on it.

    Nor does a field the schema finds fault with hide the rest: the values are checked on
    whatever of them can be judged (``_values_to_judge``)."""

    def issues_of(document: JsonObject) -> frozenset[Issue]:
        location = Location(path, file_id=file_id(document))
        variable = _at(document, steps)
        malformed = frozenset(
            validate_definition(VARIABLES_SCHEMA, "variable", variable, location, steps)
        )
        values = _values_to_judge(variable)
        if values is None:
            return malformed
        return malformed | frozenset(check_variable_values(values, steps, location))

    return issues_of


def _constant_issues(path: PurePosixPath, steps: tuple[Step, ...]) -> IssuesOf:
    """The problems of the constant at ``steps``, on its own: what its schema says, and its
    value against its type when both can be judged."""

    def issues_of(document: JsonObject) -> frozenset[Issue]:
        location = Location(path, file_id=file_id(document))
        constant = _at(document, steps)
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


def _definition(schema: str, definition: str) -> JsonObject:
    return as_object(as_object(SCHEMAS[schema]["$defs"])[definition])


def _field_order(schema: JsonObject) -> Sequence[str]:
    return tuple(as_object(schema["properties"]))


def _at(document: object, steps: tuple[Step, ...]) -> object:
    for step in steps:
        document = as_list(document)[step] if isinstance(step, int) else as_object(document)[step]
    return document


def _changed(
    document: object,
    steps: tuple[Step, ...],
    order: Sequence[str],
    kind: _Kind,
    operation: JsonObject,
) -> object:
    """``document`` with the object at ``steps`` changed as ``operation`` says."""
    if not steps:
        return _edited(as_object(document), order, kind, operation)
    step, *rest = steps
    if isinstance(step, int):
        items = as_list(document)
        changed = _changed(items[step], tuple(rest), order, kind, operation)
        return [*items[:step], changed, *items[step + 1 :]]
    fields = as_object(document)
    return {**fields, step: _changed(fields[step], tuple(rest), order, kind, operation)}


def _edited(
    fields: JsonObject, order: Sequence[str], kind: _Kind, operation: JsonObject
) -> JsonObject:
    """The fields the operation sets, set, and the ones it clears, gone; written in the order
    of the schema, so a file reads the same whoever edited it. A field the schema does not
    know (a misspelling) is kept, after the others: it is a problem to show, not to lose."""
    cleared = as_list(operation.get(CLEAR_FIELD, []))
    set_ = {
        name: _as_json_means(value) for name, value in operation.items() if name in kind.settable
    }
    merged = {**fields, **set_}
    known = [name for name in order if name in merged]
    unknown = [name for name in merged if name not in order]
    return {name: merged[name] for name in (*known, *unknown) if name not in cleared}


def _as_json_means(value: object) -> object:
    """A number as reading a file takes it: ``2.0`` is the integer ``2`` (``formats``)."""
    return int(value) if isinstance(value, float) and value.is_integer() else value


def _holds_only_json(value: object) -> bool:
    """Whether ``value`` can be written as JSON. Reading a file keeps a number JSON does not
    have (``NaN``, ``1e999``) as a marker, so that its schema reports it; there is no text to
    write it back as."""
    if is_object(value):
        return all(_holds_only_json(item) for item in value.values())
    if is_array(value):
        return all(_holds_only_json(item) for item in value)
    return value is None or isinstance(value, str | int | float | bool)


def _unwritable(target: _Target, after: JsonObject) -> tuple[Issue, ...]:
    """Why a file left with a number JSON does not have cannot be written again: what its
    schema says where those numbers are. An operation that replaces them is taken."""
    location = Location(target.path, file_id=file_id(after))
    issues = validate(target.schema, after, location)
    places = {pointer(steps) for steps in _not_json_at(after, ())}
    there = tuple(issue for issue in issues if issue.location and issue.location.pointer in places)
    return tuple(sorted(there or issues, key=_by_place))


def _not_json_at(value: object, steps: tuple[Step, ...]) -> Iterator[tuple[Step, ...]]:
    if is_object(value):
        for name, item in value.items():
            yield from _not_json_at(item, (*steps, name))
    elif is_array(value):
        for index, item in enumerate(value):
            yield from _not_json_at(item, (*steps, index))
    elif not _holds_only_json(value):
        yield steps


def _dumped(document: JsonObject) -> str:
    """A document as text that does not depend on the order of its fields: two documents with
    the same text say the same, ``1``, ``1.0`` and ``true`` told apart."""
    return json.dumps(document, sort_keys=True, ensure_ascii=False)


def _by_place(issue: Issue) -> tuple[str, str]:
    return (issue.location.pointer if issue.location else "", issue.code)


VARIABLES = _Listed(
    "variables", "variable", CoreErrorCode.OPERATION_UNKNOWN_VARIABLE, _variable_issues
)
CONSTANTS = _Listed(
    "constants", "constant", CoreErrorCode.OPERATION_UNKNOWN_CONSTANT, _constant_issues
)
VARIABLE_FIELDS = "name type initial label min max step persistent setting"
CONSTANT_FIELDS = "name type value"
KINDS: Mapping[str, _Kind] = {
    "set_project": _kind(None, "name description timeZone", "description timeZone"),
    "create_variable": _kind(
        FILE_FIELD,
        f"id {VARIABLE_FIELDS}",
        required="id name type initial",
        listed=VARIABLES,
        verb=CREATE,
    ),
    "set_variable": _kind("variable", VARIABLE_FIELDS, "label min max step", listed=VARIABLES),
    "delete_variable": _kind("variable", "", listed=VARIABLES, verb=DELETE),
    "create_constant": _kind(
        FILE_FIELD,
        f"id {CONSTANT_FIELDS}",
        required="id name type value",
        listed=CONSTANTS,
        verb=CREATE,
    ),
    "set_constant": _kind("constant", CONSTANT_FIELDS, listed=CONSTANTS),
    "delete_constant": _kind("constant", "", listed=CONSTANTS, verb=DELETE),
    "create_file": _kind(None, "id path name", required="id path"),
    "move_file": _kind(FILE_FIELD, "path", required="path"),
    "delete_file": _kind(FILE_FIELD, ""),
}
