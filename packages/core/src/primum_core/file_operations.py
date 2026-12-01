"""The operations on the files of a project: one created, moved or taken away.

A project is its files, by path (``docs/specs/operations.md``), and has no folders of its
own: a folder is there while a file is inside it. A file is named by its id, never by where
it is, and only the place it goes to is a path. That path must be one any system can hold
(``primum_core.paths``), free, and of a project file: its extension says what the file is.

What a move or a deletion means for the rest of the project is not judged here (decision
0037): a ``.vars`` file moved to another folder changes who sees its names, and a file
taken away leaves whoever referred to it with a problem ``load_workspace`` lists.
"""

import json
from collections.abc import Iterator, Mapping
from dataclasses import replace
from pathlib import PurePosixPath
from uuid import UUID

from primum_core.errors import CoreErrorCode, Issue, Location
from primum_core.formats import PROJECT_FILE_FORMATS, Parsed, decode, read_project_file
from primum_core.json_values import JsonObject, is_array, is_object
from primum_core.paths import Taken, is_safe_name

type Files = Mapping[PurePosixPath, bytes]

FILE_FIELD, ID_FIELD, PATH_FIELD, NAME_FIELD = "file", "id", "path", "name"
HIDDEN = "."
INDENT = 2
# What a new file of each kind holds besides its id, its kind and its name: the least its
# schema takes. An automation has no least: it needs what starts it and what it does.
EMPTY: Mapping[str, JsonObject] = {
    ".hw": {"kind": "hardware", "boards": [], "elements": []},
    ".vars": {"kind": "variables", "constants": [], "variables": []},
    ".sec": {"kind": "sequence", "tracks": []},
    ".evt": {"kind": "event", "source": "ui"},
    ".sched": {"kind": "schedule"},
    ".auto": {"kind": "automation", "when": [], "do": []},
}
# The kinds that have a name, and whether they must: a `.vars` file has none.
NAMED: Mapping[str, bool] = {
    ".hw": False,
    ".sec": True,
    ".evt": True,
    ".sched": True,
    ".auto": True,
}
SCHEMA_VERSION = 1


def create_file(files: Files, operation: JsonObject) -> Parsed[Files]:
    """The project with a new, empty file of the kind its path says, with the id given."""
    path_text, id_ = str(operation[PATH_FIELD]), UUID(str(operation[ID_FIELD]))
    extension = _extension(path_text)
    if extension not in PROJECT_FILE_FORMATS:
        return _refused(CoreErrorCode.OPERATION_PATH_NOT_A_PROJECT_FILE, path=path_text)
    issues = (*_name_issues(extension, operation), *_path_issues(files, path_text))
    if issues:
        return Parsed(None, issues)
    if any(_holds_id(document, id_) for document in _documents(files)):
        return _refused(CoreErrorCode.ID_DUPLICATE, id=str(id_))
    path = PurePosixPath(path_text)
    content = _written(_new(extension, id_, operation.get(NAME_FIELD)))
    unreadable = read_project_file(path, content).issues
    if unreadable:
        # They are of what was asked for: there is no file for them to point at.
        return Parsed(None, tuple(replace(issue, location=None) for issue in unreadable))
    return Parsed({**files, path: content})


def move_file(files: Files, operation: JsonObject) -> Parsed[Files]:
    """The project with a file at another path: another name, another folder or both. The
    file is the same bytes; it keeps its extension, which is what says its kind."""
    found = _file(files, UUID(str(operation[FILE_FIELD])))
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
    found = _file(files, UUID(str(operation[FILE_FIELD])))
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


def _path_issues(files: Files, path: str) -> tuple[Issue, ...]:
    """Why a file cannot go to ``path`` among ``files``: no system could hold it, it would
    not be read (a hidden file or folder is no part of a project), or the place is taken,
    by a file, by a folder, or by a name a disk would not tell from it."""
    if not is_safe_name(path) or any(part.startswith(HIDDEN) for part in path.split("/")):
        return (Issue(CoreErrorCode.OPERATION_PATH_UNSAFE, {"path": path}),)
    taken = Taken()
    for other in files:
        taken.add(other, other.as_posix())
    if taken.add(PurePosixPath(path), path) is not None:
        return (Issue(CoreErrorCode.OPERATION_PATH_TAKEN, {"path": path}),)
    return ()


def _new(extension: str, id_: UUID, name: object) -> JsonObject:
    """A new file's document, its fields in the order of every format: id, kind, version,
    name, and then what the kind holds."""
    kind, *rest = EMPTY[extension].items()
    named = {} if name is None else {NAME_FIELD: name}
    return {
        ID_FIELD: str(id_),
        **dict([kind]),
        "schemaVersion": SCHEMA_VERSION,
        **named,
        **dict(rest),
    }


def _written(document: JsonObject) -> bytes:
    """A file as Primum writes it: UTF-8, two spaces, a line end at the end."""
    return (json.dumps(document, indent=INDENT, ensure_ascii=False) + "\n").encode()


def _file(files: Files, wanted: UUID) -> PurePosixPath | tuple[Issue, ...]:
    """Where the project file with that id is, looked for in the JSON of every project file,
    whatever problems it has. One that is not a JSON object cannot be looked in: when the
    file is not found, its problem comes with the answer. An id that two files have names
    neither. The manifest is no file to move or take away: it is not looked in."""
    found: list[PurePosixPath] = []
    unsearched: list[Issue] = []
    for path in sorted(files):
        if path.suffix.lower() not in PROJECT_FILE_FORMATS:
            continue
        document = decode(files[path], Location(path))
        if isinstance(document, Issue):
            unsearched.append(document)
        elif not is_object(document):
            unsearched.append(Issue(CoreErrorCode.FILE_NOT_AN_OBJECT, location=Location(path)))
        elif _is_id(document.get(ID_FIELD), wanted):
            found.append(path)
    if not found:
        return (Issue(CoreErrorCode.OPERATION_UNKNOWN_FILE, {"id": str(wanted)}), *unsearched)
    if len(found) > 1:
        return (Issue(CoreErrorCode.ID_DUPLICATE, {"id": str(wanted)}),)
    return found[0]


def _documents(files: Files) -> Iterator[object]:
    """What every file of the project that reads as JSON holds, the manifest too."""
    for path in sorted(files):
        document = decode(files[path], Location(path))
        if not isinstance(document, Issue):
            yield document


def _holds_id(document: object, wanted: UUID) -> bool:
    """Whether anything in ``document`` has that id, at any depth: a file, an element, a
    variable, a clip. Walked with a list of what is left: a file may be nested deep."""
    left = [document]
    while left:
        value = left.pop()
        if is_object(value):
            if _is_id(value.get(ID_FIELD), wanted):
                return True
            left.extend(value.values())
        elif is_array(value):
            left.extend(value)
    return False


def _is_id(value: object, wanted: UUID) -> bool:
    if not isinstance(value, str):
        return False
    try:
        return UUID(value) == wanted
    except ValueError:
        return False
