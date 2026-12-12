"""The operations on a folder of a project: every file of it moved, or taken away, at once.

A project has no folders of its own (``docs/specs/operations.md``): one is there while a
file is inside it, so a folder is named by its path, which is all it has, and told from
another as a disk tells it (``primum_core.paths``): ``Scenes`` and ``scenes`` are one. Its
files are every file under it, whatever they are; none is read.

Either all of it is done or nothing is: the file that cannot go where it would refuses the
whole move. What it means for the rest of the project is not judged here, as with a file
(decision 0037): the files of a folder moved see the names of other folders.
"""

from pathlib import PurePosixPath

from primum_core.documents import Files
from primum_core.errors import CoreErrorCode, Issue
from primum_core.formats import Parsed
from primum_core.json_values import JsonObject
from primum_core.paths import Taken, has_unseen_characters, is_safe_name, place

FOLDER_FIELD, PATH_FIELD = "folder", "path"
HIDDEN = "."
SEPARATOR = "/"

type Parts = tuple[str, ...]


def move_folder(files: Files, operation: JsonObject) -> Parsed[Files]:
    """The project with every file of a folder under another path, each as deep inside as
    it was. A folder there already is joined, under the name it has."""
    folder, path = str(operation[FOLDER_FIELD]), str(operation[PATH_FIELD])
    inside = _inside(files, folder)
    if not inside:
        return _refused(CoreErrorCode.OPERATION_UNKNOWN_FOLDER, folder=folder)
    if path == folder:
        return Parsed(files)
    hidden = any(part.startswith(HIDDEN) for part in path.split(SEPARATOR))
    if not is_safe_name(path) or hidden or has_unseen_characters(path):
        return _refused(CoreErrorCode.OPERATION_PATH_UNSAFE, path=path)
    others = {file: content for file, content in files.items() if file not in inside}
    depth = len(folder.split(SEPARATOR))
    moved = _landed(others, {file: files[file] for file in inside}, depth, path)
    refusal = _landing_issue(others, moved)
    if refusal is not None:
        return Parsed(None, (refusal,))
    return Parsed({**others, **moved})


def delete_folder(files: Files, operation: JsonObject) -> Parsed[Files]:
    """The project without the files of a folder. Whoever referred to one of them, or to
    what it defined, is left with a problem to show."""
    folder = str(operation[FOLDER_FIELD])
    inside = _inside(files, folder)
    if not inside:
        return _refused(CoreErrorCode.OPERATION_UNKNOWN_FOLDER, folder=folder)
    return Parsed({file: content for file, content in files.items() if file not in inside})


def _refused(code: CoreErrorCode, **params: str) -> Parsed[Files]:
    return Parsed(None, (Issue(code, params),))


def _places(parts: Parts) -> Parts:
    return tuple(place(part) for part in parts)


def _inside(files: Files, folder: str) -> frozenset[PurePosixPath]:
    """The files under ``folder``, told as a disk tells a folder. A file is not a folder."""
    wanted = _places(tuple(folder.split(SEPARATOR)))
    depth = len(wanted)
    return frozenset(
        file for file in files if len(file.parts) > depth and _places(file.parts[:depth]) == wanted
    )


def _landed(others: Files, inside: Files, depth: int, path: str) -> Files:
    """The files of a folder ``depth`` names down, where each goes under ``path``. Every
    folder on the way that is already there keeps the name it has, however deep: a folder
    joined is one folder, not two that differ in their capitals, which only a disk would
    tell are the same. The ones that land first name the folders for the ones after."""
    to = tuple(path.split(SEPARATOR))
    names: dict[Parts, Parts] = {}
    for file in sorted(others):
        _name(names, file.parts[:-1])
    landed: dict[PurePosixPath, bytes] = {}
    for file in sorted(inside):
        folders = _name(names, (*to, *file.parts[depth:-1]))
        landed[PurePosixPath(*folders, file.name)] = inside[file]
    return landed


def _name(names: dict[Parts, Parts], folders: Parts) -> Parts:
    """``folders`` as they are named in ``names``, which holds every folder seen by its
    place, and takes the ones that are new as they come."""
    named: Parts = ()
    for part in folders:
        named = names.setdefault(_places((*named, part)), (*named, part))
    return named


def _landing_issue(others: Files, moved: Files) -> Issue | None:
    """Why the files moved cannot all go where they would: one would be deeper than a file
    may be, or where something is."""
    taken = Taken()
    for other in others:
        taken.add(other, other.as_posix())
    for landing in moved:
        text = landing.as_posix()
        if not is_safe_name(text):
            return Issue(CoreErrorCode.OPERATION_PATH_UNSAFE, {"path": text})
        if taken.add(landing, text) is not None:
            return Issue(CoreErrorCode.OPERATION_PATH_TAKEN, {"path": text})
    return None
