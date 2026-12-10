"""The files of a project as the JSON documents they are: read whatever problems they have,
and written as Primum writes them. What the operations share (``primum_core.operations``,
``primum_core.file_operations``).
"""

import json
from collections.abc import Iterator, Mapping
from pathlib import PurePosixPath
from uuid import UUID

from primum_core.errors import CoreErrorCode, Issue, Location
from primum_core.formats import PROJECT_FILE_FORMATS, decode
from primum_core.json_values import JsonObject, as_list, as_object, is_array, is_object
from primum_core.pointers import Step

type Files = Mapping[PurePosixPath, bytes]
type Document = dict[str, object]

ID_FIELD = "id"
INDENT = 2


def json_object(path: PurePosixPath, content: bytes) -> Document | Issue:
    """The JSON object a file holds, or the issue that says it holds none."""
    location = Location(path)
    document = decode(content, location)
    if isinstance(document, Issue):
        return document
    if not is_object(document):
        return Issue(CoreErrorCode.FILE_NOT_AN_OBJECT, location=location)
    return document


def written(document: JsonObject) -> bytes:
    """A file as Primum writes it: UTF-8, two spaces, a line end at the end."""
    return (json.dumps(document, indent=INDENT, ensure_ascii=False) + "\n").encode()


def is_id(value: object, wanted: UUID) -> bool:
    """Whether a value of a document is that id, however it is written."""
    if not isinstance(value, str):
        return False
    try:
        return UUID(value) == wanted
    except ValueError:
        return False


def file_with_id(files: Files, wanted: UUID) -> PurePosixPath | tuple[Issue, ...]:
    """Where the project file with that id is, looked for in the JSON of every project file,
    whatever problems it has. One that is not a JSON object cannot be looked in: when the
    file is not found, its problem comes with the answer. An id that two files have names
    neither. The manifest is no file to move or take away: it is not looked in."""
    found: list[PurePosixPath] = []
    unsearched: list[Issue] = []
    for path in sorted(files):
        if path.suffix.lower() not in PROJECT_FILE_FORMATS:
            continue
        document = json_object(path, files[path])
        if isinstance(document, Issue):
            unsearched.append(document)
        elif is_id(document.get(ID_FIELD), wanted):
            found.append(path)
    if not found:
        return (Issue(CoreErrorCode.OPERATION_UNKNOWN_FILE, {"id": str(wanted)}), *unsearched)
    if len(found) > 1:
        return (Issue(CoreErrorCode.ID_DUPLICATE, {"id": str(wanted)}),)
    return found[0]


def documents(files: Files) -> Iterator[object]:
    """What every file of the project that reads as JSON holds, the manifest too."""
    for path in sorted(files):
        document = decode(files[path], Location(path))
        if not isinstance(document, Issue):
            yield document


def holds_id(document: object, wanted: UUID) -> bool:
    """Whether anything in ``document`` has that id, at any depth: a file, an element, a
    variable, a clip. Walked with a list of what is left: a file may be nested deep."""
    left = [document]
    while left:
        value = left.pop()
        if is_object(value):
            if is_id(value.get(ID_FIELD), wanted):
                return True
            left.extend(value.values())
        elif is_array(value):
            left.extend(value)
    return False


def at(document: object, steps: tuple[Step, ...]) -> object:
    """What ``document`` holds at ``steps``: the name of a field or the index of an item."""
    for step in steps:
        document = as_list(document)[step] if isinstance(step, int) else as_object(document)[step]
    return document


# The fields of an event and of an automation that name something by its id, and for a
# list of objects, the fields of each that do.
REFERENCES: Mapping[str, tuple[str, ...]] = {
    "element": (),
    "when": (),
    "during": (),
    "do": ("sequence",),
}


def with_ids_as_written(fields: JsonObject) -> JsonObject:
    """``fields`` with the ids they name in small letters, as Primum writes an id, so a file
    says the same whoever wrote the operation. What is no text is left for its schema."""
    return {
        name: _as_written(value, REFERENCES[name]) if name in REFERENCES else value
        for name, value in fields.items()
    }


def _as_written(value: object, inner: tuple[str, ...]) -> object:
    if isinstance(value, str):
        return value.lower()
    if is_array(value):
        return [_as_written(item, inner) for item in value]
    if is_object(value):
        return {
            name: item.lower() if name in inner and isinstance(item, str) else item
            for name, item in value.items()
        }
    return value
