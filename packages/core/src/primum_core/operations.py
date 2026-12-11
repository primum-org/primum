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
    at,
    documents,
    file_with_id,
    holds_id,
    is_id,
    json_object,
    with_ids_as_written,
    written,
)
from primum_core.errors import CoreErrorCode, Issue, Location
from primum_core.file_operations import create_file, delete_file, move_file
from primum_core.folder_operations import FOLDER_FIELD, delete_folder, move_folder
from primum_core.formats import (
    MAX_DEPTH,
    Parsed,
    file_id,
    has_half_a_character,
    is_too_nested,
)
from primum_core.generated.model import parse_operation
from primum_core.generated.schemas import SCHEMAS
from primum_core.json_values import JsonObject, as_list, as_object, is_array, is_object
from primum_core.own_problems import (
    IssuesOf,
    automation_issues,
    board_issues,
    clip_issues,
    constant_issues,
    element_issues,
    event_issues,
    manifest_issues,
    schedule_issues,
    sequence_issues,
    variable_issues,
)
from primum_core.pointers import Step, field_name, pointer
from primum_core.schema_validation import validate
from primum_core.workspace import MANIFEST

OPERATION_SCHEMA = "operation.schema.json"
PROJECT_SCHEMA = "project.schema.json"
FILE_FIELD = "file"
NAME_FIELD = "name"
OP_FIELD = "op"
CLEAR_FIELD = "clear"
# Issues of an operation point at no file: this place is only for reading it, and is dropped.
NOWHERE = Location(PurePosixPath())


SET, CREATE, DELETE = "set", "create", "delete"


@dataclass(frozen=True)
class _Grouped:
    """How a file lists things in groups: each item of its list holds its own list of them
    (``items``), and is the group of what one of its fields names (``by``). The clips of a
    sequence, by the tracks of their elements."""

    by: str
    items: str


@dataclass(frozen=True)
class _Listed:
    """A kind of thing a project file lists, each with its id: the extension and the schema
    of the files that list them, the field that lists them, their definition in the schema,
    the code that says none has the id asked for, and the problems one has on its own, at its
    place in its file. With ``grouped``, the field lists groups of them."""

    suffix: str
    schema: str
    field: str
    definition: str
    unknown: CoreErrorCode
    issues_of: Callable[[PurePosixPath, tuple[Step, ...]], IssuesOf]
    grouped: _Grouped | None = None


@dataclass(frozen=True)
class _Whole:
    """A kind of file an operation changes the own fields of, named by its id: its extension,
    its schema and the problems those fields have."""

    suffix: str
    schema: str
    issues_of: Callable[[PurePosixPath], IssuesOf]


@dataclass(frozen=True)
class _Kind:
    """What an ``op`` takes: the field that names what it changes, if it names something
    there is, the fields it may give, the ones it may take away and the ones it must give.
    And what it does: change what the manifest, a file (``whole``) or a listed thing says,
    add one to the list of a file (named by ``target``), or take one away."""

    target: str | None
    settable: frozenset[str]
    clearable: frozenset[str] = frozenset()
    required: frozenset[str] = frozenset()
    listed: _Listed | None = None
    verb: str = SET
    whole: _Whole | None = None


def _kind(
    target: str | None,
    settable: str,
    clearable: str = "",
    required: str = "",
    *,
    listed: _Listed | None = None,
    verb: str = SET,
    whole: _Whole | None = None,
) -> _Kind:
    sets = (frozenset(names.split()) for names in (settable, clearable, required))
    return _Kind(target, *sets, listed=listed, verb=verb, whole=whole)


# The operations on whole files: each takes the project's files and the operation, checked.
FILE_OPERATIONS: Mapping[str, Callable[[Files, JsonObject], Parsed[Files]]] = {
    "create_file": create_file,
    "move_file": move_file,
    "delete_file": delete_file,
    "move_folder": move_folder,
    "delete_folder": delete_folder,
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
    operation = _as_read(operation)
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
        return _written(files, target, _deleted(target, kind))
    before = target.document
    after = as_object(_changed(before, target.steps, target.field_order, kind, document))
    if not _holds_only_json(after):
        return Parsed(None, _unwritable(target, after))
    if _holds_only_json(before) and _dumped(before) == _dumped(after):
        return Parsed(files)
    had = _kept(target.issues_of(before), target.steps, before, after)
    added = _added(had, target.issues_of(after), NAME_FIELD in document)
    if added:
        return Parsed(None, tuple(sorted(added, key=_by_place)))
    return Parsed({**files, target.path: written(after)})


def _as_read(operation: object) -> object:
    """``operation`` with its numbers as reading a file takes them: ``2.0`` is the integer
    ``2`` (``formats``), also inside a list or an object. Done once, before anything judges
    it: the schema takes ``12.0`` for an integer, and whoever reads the operation after it
    must find one. One nested too deep is left as it is, to be turned away as such."""
    return operation if is_too_nested(operation) else _as_json_means(operation)


def _as_json_means(value: object) -> object:
    if is_object(value):
        return {name: _as_json_means(item) for name, item in value.items()}
    if is_array(value):
        return [_as_json_means(item) for item in value]
    return int(value) if isinstance(value, float) and value.is_integer() else value


def _added(before: frozenset[Issue], after: frozenset[Issue], renamed: bool) -> frozenset[Issue]:
    """The problems the object has now and did not have. An issue says whose it is by name
    (``variable.initial_out_of_range`` of *brightness*): under another name the problem it
    had is the same one, not a new one, so an operation that gives a name compares them
    without it. What is refused is said with the name the operation gives."""
    if not renamed:
        return after - before
    had = {_unnamed(issue) for issue in before}
    return frozenset(issue for issue in after if _unnamed(issue) not in had)


def _kept(
    before: frozenset[Issue], steps: tuple[Step, ...], was: object, now: object
) -> frozenset[Issue]:
    """The problems the object had in what the operation leaves as it was. A field given
    another value is replaced: nothing of the old value is left, so what is wrong in the
    new one is new, even where the old one had the same fault at the same place (a
    condition that could not be read, given again unreadable; a list with a bad first
    item, given whole with another bad first item)."""
    old, new = as_object(at(was, steps)), as_object(at(now, steps))
    replaced = tuple(
        pointer((*steps, name))
        for name, value in new.items()
        if name in old and _is_another(old[name], value)
    )
    return frozenset(issue for issue in before if not _is_under(issue, replaced))


def _is_another(was: object, now: object) -> bool:
    """Whether a field has another value, as a file tells values apart: ``1`` is not
    ``true``, though Python says they are equal. ``now`` is to be written, so it holds only
    JSON; a value that does not is another."""
    return not _holds_only_json(was) or _dumped({"": was}) != _dumped({"": now})


def _is_under(issue: Issue, places: tuple[str, ...]) -> bool:
    place = issue.location.pointer if issue.location else None
    if place is None:
        return False
    return any(place == given or place.startswith(f"{given}/") for given in places)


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
    for steps, value in _values_in(operation, ()):
        if isinstance(value, int | float) and not _is_finite(value):
            yield Issue(CoreErrorCode.SCHEMA_EXPECTED_NUMBER, {"field": field_name(steps)})


def _values_in(value: object, steps: tuple[Step, ...]) -> Iterator[tuple[tuple[Step, ...], object]]:
    """Every value that is no list and no object, with where it is: an operation may carry
    one inside another (the configuration of an element). Never deeper than ``MAX_DEPTH``:
    what is nested further was turned away before."""
    if is_object(value):
        for name, item in value.items():
            yield from _values_in(item, (*steps, name))
    elif is_array(value):
        for index, item in enumerate(value):
            yield from _values_in(item, (*steps, index))
    else:
        yield steps, value


def _is_finite(value: float) -> bool:
    try:
        return math.isfinite(value)
    except OverflowError:  # an integer too large for any float
        return False


def _target(files: Files, kind: _Kind, operation: JsonObject) -> _Target | tuple[Issue, ...]:
    """What ``operation`` changes, or the issues that say it cannot be found."""
    if kind.target is None:
        return _manifest_target(files)
    wanted = UUID(str(operation[kind.target]))
    if kind.whole is not None:
        return _whole_target(files, kind.whole, wanted)
    if kind.listed is None:
        raise ValueError(f"{operation[OP_FIELD]} names nothing this can find")
    return _listed_target(files, kind.listed, wanted)


def _whole_target(files: Files, whole: _Whole, wanted: UUID) -> _Target | tuple[Issue, ...]:
    """The file with that id, if it is of the kind asked for: its own fields are what
    changes, so one that does not validate can still be fixed."""
    path = file_with_id(files, wanted)
    if not isinstance(path, PurePosixPath):
        return path
    if path.suffix.lower() != whole.suffix:
        return (_wrong_kind(path, whole.suffix),)
    document = json_object(path, files[path])
    if isinstance(document, Issue):
        return (document,)
    order = _field_order(SCHEMAS[whole.schema])
    return _Target(path, document, whole.schema, (), order, whole.issues_of(path))


def _wrong_kind(path: PurePosixPath, suffix: str) -> Issue:
    wrong = {"path": path.as_posix(), "extension": suffix}
    return Issue(CoreErrorCode.OPERATION_WRONG_FILE_KIND, wrong)


def _manifest_target(files: Files) -> _Target | tuple[Issue, ...]:
    """The manifest, if it is a JSON object: one that does not validate can still be fixed."""
    if MANIFEST not in files:
        return (Issue(CoreErrorCode.PROJECT_MANIFEST_MISSING, {}, Location(MANIFEST)),)
    document = json_object(MANIFEST, files[MANIFEST])
    if isinstance(document, Issue):
        return (document,)
    order = _field_order(SCHEMAS[PROJECT_SCHEMA])
    return _Target(MANIFEST, document, PROJECT_SCHEMA, (), order, manifest_issues)


def _listed_target(files: Files, listed: _Listed, wanted: UUID) -> _Target | tuple[Issue, ...]:
    """The variable or the constant with that id, looked for in the JSON of every ``.vars``
    file, whatever problems the file has. A file that is not a JSON object cannot be looked
    in: when the thing is not found, its problem comes with the answer. An id that two have
    names neither: changing the first found could be changing the one the person is not
    looking at."""
    found: list[_Target] = []
    unsearched: list[Issue] = []
    for path in sorted(files):
        if path.suffix.lower() != listed.suffix:
            continue
        document = json_object(path, files[path])
        if isinstance(document, Issue):
            unsearched.append(document)
            continue
        if not is_array(document.get(listed.field)):
            unsearched += _list_problem(path, document, listed)
            continue
        for steps in _places_with_id(document, listed, wanted):
            found.append(_target_at(path, document, listed, steps))
    if not found:
        return (Issue(listed.unknown, {"id": str(wanted)}), *unsearched)
    if len(found) > 1:
        return (Issue(CoreErrorCode.ID_DUPLICATE, {"id": str(wanted)}),)
    return found[0]


def _places_with_id(
    document: JsonObject, listed: _Listed, wanted: UUID
) -> Iterator[tuple[Step, ...]]:
    """Where in ``document`` the listed things with that id are: in its list, or in the list
    of each of its groups. A group that is no object, or has no list, holds none to find."""
    items = document.get(listed.field)
    if listed.grouped is None:
        yield from ((listed.field, index) for index in _indices_with_id(items, wanted))
        return
    for group_index, group in enumerate(as_list(items) if is_array(items) else []):
        if not is_object(group):
            continue
        for index in _indices_with_id(group.get(listed.grouped.items), wanted):
            yield (listed.field, group_index, listed.grouped.items, index)


def _target_at(
    path: PurePosixPath, document: Document, listed: _Listed, steps: tuple[Step, ...]
) -> _Target:
    order = _field_order(_definition(listed.schema, listed.definition))
    return _Target(path, document, listed.schema, steps, order, listed.issues_of(path, steps))


def _list_problem(path: PurePosixPath, document: JsonObject, listed: _Listed) -> tuple[Issue, ...]:
    """Why a ``.vars`` file has no list to look in or to add to, as reading it says."""
    issues = validate(listed.schema, document, Location(path, file_id=file_id(document)))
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
    if path.suffix.lower() != listed.suffix:
        return Parsed(None, (_wrong_kind(path, listed.suffix),))
    document = json_object(path, files[path])
    if isinstance(document, Issue):
        return Parsed(None, (document,))
    items = document.get(listed.field)
    if not is_array(items):
        return Parsed(None, _list_problem(path, document, listed))
    id_ = UUID(str(operation[ID_FIELD]))
    if any(holds_id(each, id_) for each in documents(files)):
        return Parsed(None, (Issue(CoreErrorCode.ID_DUPLICATE, {"id": str(id_)}),))
    steps = _place_for_new(items, listed, operation)
    target = _target_at(path, document, listed, steps)
    item = _edited({}, target.field_order, kind, {**operation, ID_FIELD: str(id_)})
    if listed.grouped is not None:
        # What names its group is said once, by the group.
        item = {name: value for name, value in item.items() if name != listed.grouped.by}
    after = _with_new(document, steps, item, listed, operation)
    issues = target.issues_of(after) if _holds_only_json(after) else frozenset[Issue]()
    if issues:
        # They are of what was asked for: there is no place in a file for them to point at.
        # Put in order while they still have the place they would be at: without it, two of
        # one code have nothing to tell them apart, and a set gives them in any order.
        in_order = sorted(issues, key=_by_place)
        return Parsed(None, tuple(replace(issue, location=None) for issue in in_order))
    return _written(files, target, after)


def _place_for_new(
    items: Sequence[object], listed: _Listed, operation: JsonObject
) -> tuple[Step, ...]:
    """Where a new thing goes: last in the list or, for one listed in groups, last in the
    first group of what the operation names, which is a new one, last, when there is none."""
    grouped = listed.grouped
    if grouped is None:
        return (listed.field, len(items))
    for index, group in enumerate(items):
        if _is_group_of(group, grouped, operation):
            held = as_list(as_object(group)[grouped.items])
            return (listed.field, index, grouped.items, len(held))
    return (listed.field, len(items), grouped.items, 0)


def _is_group_of(group: object, grouped: _Grouped, operation: JsonObject) -> bool:
    if not is_object(group) or not is_array(group.get(grouped.items)):
        return False
    return is_id(group.get(grouped.by), UUID(str(operation[grouped.by])))


def _with_new(
    document: JsonObject,
    steps: tuple[Step, ...],
    item: JsonObject,
    listed: _Listed,
    operation: JsonObject,
) -> JsonObject:
    """``document`` with ``item`` at ``steps``, the place ``_place_for_new`` gave it: after
    the last of a list there is, or the first of a group made for it."""
    grouped = listed.grouped
    groups = as_list(document[listed.field])
    if grouped is None:
        return {**document, listed.field: [*groups, item]}
    index = int(steps[1])
    if index == len(groups):
        # Written as an id is, whatever letters it came in.
        named = str(UUID(str(operation[grouped.by])))
        group: JsonObject = {grouped.by: named, grouped.items: [item]}
        return {**document, listed.field: [*groups, group]}
    old = as_object(groups[index])
    group = {**old, grouped.items: [*as_list(old[grouped.items]), item]}
    return {**document, listed.field: [*groups[:index], group, *groups[index + 1 :]]}


def _deleted(target: _Target, kind: _Kind) -> JsonObject:
    """The file of ``target`` without it. A group left with none goes with its last one: a
    track is the clips of an element, and there is none of no clips."""
    after = _without(target.document, target.steps)
    grouped = kind.listed.grouped if kind.listed is not None else None
    if grouped is not None and not as_list(at(after, target.steps[:-1])):
        after = _without(after, target.steps[:-2])
    return as_object(after)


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
        kept = [_without(items[step], tuple(rest))] if rest else []
        return [*items[:step], *kept, *items[step + 1 :]]
    fields = as_object(document)
    return {**fields, step: _without(fields[step], tuple(rest))}


def _indices_with_id(items: object, wanted: UUID) -> Iterator[int]:
    if not is_array(items):
        return
    for index, item in enumerate(items):
        if is_object(item) and is_id(item.get(ID_FIELD), wanted):
            yield index


def _definition(schema: str, definition: str) -> JsonObject:
    return as_object(as_object(SCHEMAS[schema]["$defs"])[definition])


def _field_order(schema: JsonObject) -> Sequence[str]:
    return tuple(as_object(schema["properties"]))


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
    given = {name: value for name, value in operation.items() if name in kind.settable}
    emptied = [name for name, value in given.items() if _is_taken_away(kind, value, name)]
    cleared = [*as_list(operation.get(CLEAR_FIELD, [])), *emptied]
    set_ = with_ids_as_written(given) if kind.whole is not None else given
    merged = {**fields, **set_}
    known = [name for name in order if name in merged]
    unknown = [name for name in merged if name not in order]
    return {name: merged[name] for name in (*known, *unknown) if name not in cleared}


def _is_taken_away(kind: _Kind, value: object, name: str) -> bool:
    """Whether giving ``value`` takes the field away: a list with nothing in it, of a field
    that may be cleared, is that field cleared, so a file says it in one way only."""
    return name in kind.clearable and is_array(value) and len(value) == 0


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


def _by_place(issue: Issue) -> tuple[str, str, str]:
    """Where an issue is, then what it is and of which field: two fields an object lacks are
    the same code at the same place, and must still come in one order every run."""
    place = issue.location.pointer if issue.location else ""
    return (place, issue.code, str(issue.params.get("field", "")))


VARIABLES_FILE = (".vars", "variables.schema.json")
HARDWARE_FILE = (".hw", "hardware.schema.json")
VARIABLES = _Listed(
    *VARIABLES_FILE,
    "variables",
    "variable",
    CoreErrorCode.OPERATION_UNKNOWN_VARIABLE,
    variable_issues,
)
CONSTANTS = _Listed(
    *VARIABLES_FILE,
    "constants",
    "constant",
    CoreErrorCode.OPERATION_UNKNOWN_CONSTANT,
    constant_issues,
)
BOARDS = _Listed(
    *HARDWARE_FILE, "boards", "hardwareBoard", CoreErrorCode.OPERATION_UNKNOWN_BOARD, board_issues
)
ELEMENTS = _Listed(
    *HARDWARE_FILE, "elements", "element", CoreErrorCode.OPERATION_UNKNOWN_ELEMENT, element_issues
)
SEQUENCE_FILE = (".sec", "sequence.schema.json")
SEQUENCES = _Whole(*SEQUENCE_FILE, sequence_issues)
CLIPS = _Listed(
    *SEQUENCE_FILE,
    "tracks",
    "clip",
    CoreErrorCode.OPERATION_UNKNOWN_CLIP,
    clip_issues,
    _Grouped(by="element", items="clips"),
)
EVENTS = _Whole(".evt", "event.schema.json", event_issues)
SCHEDULES = _Whole(".sched", "schedule.schema.json", schedule_issues)
AUTOMATIONS = _Whole(".auto", "automation.schema.json", automation_issues)
SEQUENCE_FIELDS = "name description priority exclusiveGroup whenDone whenStartedAgain"
CLIP_FIELDS = "atMs durationMs action arguments"
BOARD_FIELDS = "name model"
ELEMENT_FIELDS = "name board type pin activeLow bus address config"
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
    "create_board": _kind(
        FILE_FIELD, f"id {BOARD_FIELDS}", required="id name model", listed=BOARDS, verb=CREATE
    ),
    "set_board": _kind("board", BOARD_FIELDS, listed=BOARDS),
    "delete_board": _kind("board", "", listed=BOARDS, verb=DELETE),
    "create_element": _kind(
        FILE_FIELD,
        f"id {ELEMENT_FIELDS}",
        required="id name board type",
        listed=ELEMENTS,
        verb=CREATE,
    ),
    "set_element": _kind(
        "element", ELEMENT_FIELDS, "pin activeLow bus address config", listed=ELEMENTS
    ),
    "delete_element": _kind("element", "", listed=ELEMENTS, verb=DELETE),
    "set_sequence": _kind(
        "sequence",
        SEQUENCE_FIELDS,
        "description priority exclusiveGroup whenDone whenStartedAgain",
        whole=SEQUENCES,
    ),
    "create_clip": _kind(
        FILE_FIELD,
        f"id element {CLIP_FIELDS}",
        required="id element atMs durationMs action",
        listed=CLIPS,
        verb=CREATE,
    ),
    "set_clip": _kind("clip", CLIP_FIELDS, "arguments", listed=CLIPS),
    "delete_clip": _kind("clip", "", listed=CLIPS, verb=DELETE),
    "set_event": _kind("event", "name source element trigger", "element trigger", whole=EVENTS),
    "set_schedule": _kind("schedule", "name times windows", "times windows", whole=SCHEDULES),
    "set_automation": _kind(
        "automation", "name enabled when during if do", "enabled during if", whole=AUTOMATIONS
    ),
    "create_file": _kind(None, "id path name enabled when during if do", required="id path"),
    "move_file": _kind(FILE_FIELD, "path", required="path"),
    "delete_file": _kind(FILE_FIELD, ""),
    "move_folder": _kind(FOLDER_FIELD, "path", required="path"),
    "delete_folder": _kind(FOLDER_FIELD, ""),
}
