"""The operations on the files of a project: one created, moved or taken away.

A project is its files, by path (``docs/specs/operations.md``), and has no folders of its
own: a folder is there while a file is inside it. A file is named by its id, never by where
it is, and only the place it goes to is a path. That path must be one any system can hold
(``primum_core.paths``), free, and of a project file: its extension says what the file is.

What a move or a deletion means for the rest of the project is not judged here (decision
0037): a ``.vars`` file moved to another folder changes who sees its names, and a file
taken away leaves whoever referred to it with a problem ``load_workspace`` lists.
"""

from collections.abc import Iterator, Mapping
from dataclasses import replace
from pathlib import PurePosixPath
from uuid import UUID

from primum_core.documents import (
    ID_FIELD,
    Files,
    documents,
    file_with_id,
    holds_id,
    with_ids_as_written,
    written,
)
from primum_core.errors import CoreErrorCode, Issue
from primum_core.formats import PROJECT_FILE_FORMATS, Parsed, read_project_file
from primum_core.generated.schemas import SCHEMAS
from primum_core.json_values import JsonObject, as_object, is_array
from primum_core.own_problems import automation_issues
from primum_core.paths import Taken, has_unseen_characters, is_safe_name

FILE_FIELD, PATH_FIELD, NAME_FIELD = "file", "path", "name"
HIDDEN = "."
# What a new file of each kind holds besides its id, its kind, its version and its name
# (the first three as its schema has them): the least its schema takes. An automation has
# no least: it needs what starts it and what it does, which whoever creates it gives.
EMPTY: Mapping[str, JsonObject] = {
    ".hw": {"boards": [], "elements": []},
    ".vars": {"constants": [], "variables": []},
    ".sec": {"tracks": []},
    ".evt": {"source": "ui"},
    ".sched": {},
    ".auto": {},
}
# The fields a new file of a kind is given besides its name: the ones it must have, and the
# ones it may. A file of another kind takes none of them.
NEEDED: Mapping[str, tuple[str, ...]] = {".auto": ("when", "do")}
GIVEN: Mapping[str, tuple[str, ...]] = {".auto": ("enabled", "when", "during", "if", "do")}
GIVEN_FIELDS = tuple(field for fields in GIVEN.values() for field in fields)
# The kinds that have a name, and whether they must: a `.vars` file has none.
NAMED: Mapping[str, bool] = {
    ".hw": False,
    ".sec": True,
    ".evt": True,
    ".sched": True,
    ".auto": True,
}
KIND_FIELD, VERSION_FIELD = "kind", "schemaVersion"


def create_file(files: Files, operation: JsonObject) -> Parsed[Files]:
    """The project with a new file of the kind its path says, with the id given: empty, or,
    for an automation, with what starts it and what it does."""
    path_text, id_ = str(operation[PATH_FIELD]), UUID(str(operation[ID_FIELD]))
    extension = _extension(path_text)
    if extension not in PROJECT_FILE_FORMATS:
        return _refused(CoreErrorCode.OPERATION_PATH_NOT_A_PROJECT_FILE, path=path_text)
    issues = (
        *_name_issues(extension, operation),
        *_given_issues(extension, operation),
        *_path_issues(files, path_text),
    )
    if issues:
        return Parsed(None, issues)
    if any(holds_id(document, id_) for document in documents(files)):
        return _refused(CoreErrorCode.ID_DUPLICATE, id=str(id_))
    path = PurePosixPath(path_text)
    document = _new(extension, id_, operation)
    content = written(document)
    # What its schema says comes first; only a file that reads is asked for the rest.
    unreadable = read_project_file(path, content).issues or _own_issues(path, document)
    if unreadable:
        # They are of what was asked for: there is no file for them to point at.
        return Parsed(None, tuple(replace(issue, location=None) for issue in unreadable))
    return Parsed({**files, path: content})


def move_file(files: Files, operation: JsonObject) -> Parsed[Files]:
    """The project with a file at another path: another name, another folder or both. The
    file is the same bytes; it keeps its extension, which is what says its kind."""
    found = file_with_id(files, UUID(str(operation[FILE_FIELD])))
    if not isinstance(found, PurePosixPath):
        return Parsed(None, found)
    path_text = str(operation[PATH_FIELD])
    if path_text == found.as_posix():
        return Parsed(files)
    if _extension(path_text) != found.suffix.lower():
        return _refused(
            CoreErrorCode.OPERATION_PATH_CHANGES_TYPE, path=path_text, extension=found.suffix
        )
    others = {path: content for path, content in files.items() if path != found}
    issues = _path_issues(others, path_text)
    if issues:
        return Parsed(None, issues)
    return Parsed({**others, PurePosixPath(path_text): files[found]})


def delete_file(files: Files, operation: JsonObject) -> Parsed[Files]:
    """The project without a file. Whoever referred to it, or to what it defined, is left
    with a problem to show."""
    found = file_with_id(files, UUID(str(operation[FILE_FIELD])))
    if not isinstance(found, PurePosixPath):
        return Parsed(None, found)
    return Parsed({path: content for path, content in files.items() if path != found})


def _refused(code: CoreErrorCode, **params: str) -> Parsed[Files]:
    return Parsed(None, (Issue(code, params),))


def _extension(path: str) -> str:
    return PurePosixPath(path).suffix.lower()


def _name_issues(extension: str, operation: JsonObject) -> Iterator[Issue]:
    """A name where the kind has none, or none where it must have one."""
    given = NAME_FIELD in operation
    if extension not in NAMED and given:
        yield Issue(CoreErrorCode.SCHEMA_UNEXPECTED_FIELD, {"field": NAME_FIELD})
    if NAMED.get(extension, False) and not given:
        yield Issue(CoreErrorCode.SCHEMA_MISSING_FIELD, {"field": NAME_FIELD})


def _given_issues(extension: str, operation: JsonObject) -> Iterator[Issue]:
    """A field a new file of this kind must be given and is not, or one it does not take."""
    needed, taken = NEEDED.get(extension, ()), GIVEN.get(extension, ())
    for field in GIVEN_FIELDS:
        if field in needed and field not in operation:
            yield Issue(CoreErrorCode.SCHEMA_MISSING_FIELD, {"field": field})
        if field not in taken and field in operation:
            yield Issue(CoreErrorCode.SCHEMA_UNEXPECTED_FIELD, {"field": field})


def _own_issues(path: PurePosixPath, document: JsonObject) -> tuple[Issue, ...]:
    """What reading a new file does not say and is still a problem of its own: an action of
    a new automation with a field it does not take or without one it needs, a condition
    that cannot be read."""
    if path.suffix.lower() not in GIVEN:
        return ()
    return tuple(sorted(automation_issues(path)(document), key=_by_place))


def _by_place(issue: Issue) -> tuple[str, str]:
    return (issue.location.pointer if issue.location else "", issue.code)


def _path_issues(files: Files, path: str) -> tuple[Issue, ...]:
    """Why a file cannot go to ``path`` among ``files``: no system could hold it, it would
    not be read (a hidden file or folder is no part of a project), a person could not tell
    it from another by eye, or the place is taken, by a file, by a folder, or by a name a
    disk would not tell from it."""
    hidden = any(part.startswith(HIDDEN) for part in path.split("/"))
    if not is_safe_name(path) or hidden or has_unseen_characters(path):
        return (Issue(CoreErrorCode.OPERATION_PATH_UNSAFE, {"path": path}),)
    taken = Taken()
    for other in files:
        taken.add(other, other.as_posix())
    if taken.add(PurePosixPath(path), path) is not None:
        return (Issue(CoreErrorCode.OPERATION_PATH_TAKEN, {"path": path}),)
    return ()


def _is_empty_list(value: object) -> bool:
    """A list with nothing in it, which for a field a file may be without is the field not
    given, as an operation that changes the file takes it."""
    return is_array(value) and len(value) == 0


def _new(extension: str, id_: UUID, operation: JsonObject) -> JsonObject:
    """A new file's document, its fields in the order of every format: id, kind, version,
    name, and then what the kind holds or is given."""
    schema, _ = PROJECT_FILE_FORMATS[extension]
    fixed = as_object(SCHEMAS[schema]["properties"])
    said = {field: as_object(fixed[field])["const"] for field in (KIND_FIELD, VERSION_FIELD)}
    named = {NAME_FIELD: operation[NAME_FIELD]} if NAME_FIELD in operation else {}
    needed = NEEDED.get(extension, ())
    given = {
        field: operation[field]
        for field in GIVEN.get(extension, ())
        if field in operation and (field in needed or not _is_empty_list(operation[field]))
    }
    return {ID_FIELD: str(id_), **said, **named, **EMPTY[extension], **with_ids_as_written(given)}
