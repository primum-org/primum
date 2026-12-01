"""The files of a project as the JSON documents they are: read whatever problems they have,
and written as Primum writes them. What the operations share (``primum_core.operations``,
``primum_core.file_operations``).
"""

import json
from collections.abc import Mapping
from pathlib import PurePosixPath
from uuid import UUID

from primum_core.errors import CoreErrorCode, Issue, Location
from primum_core.formats import decode
from primum_core.json_values import JsonObject, is_object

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
