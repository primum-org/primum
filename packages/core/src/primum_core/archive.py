"""The ``.primum`` file: a whole project as one zip of its folder (``docs/specs/workspace.md``).

A project is saved, shared and sent to a board as one file. Here it is bytes in, files out,
and back: nothing is read from or written to a disk, the zip is made and read in memory
(decision 0037 says why ``io`` is allowed in this module alone).

Writing does not depend on the day, the machine's settings or the order the files come in:
the same files give the same bytes wherever the same zlib compresses them. Reading trusts
nothing: an archive comes from
a phone, a mail or the Internet. It has limits of size and number, and a path that would leave
the project's folder, or that two systems would read differently, refuses the whole archive.
What the files say is for ``load_workspace``.
"""

import stat
import unicodedata
import zipfile
from collections.abc import Generator, Iterator, Mapping
from contextlib import contextmanager
from io import BytesIO
from pathlib import PurePosixPath

from primum_core.errors import CoreErrorCode, Issue
from primum_core.formats import Parsed

type Files = Mapping[PurePosixPath, bytes]

MANIFEST_NAME = "project.json"
# What macOS adds to a zip made from the Finder, and to every folder it shows.
MAC_FOLDER, MAC_FOLDER_SETTINGS = "__MACOSX", ".DS_Store"
MAX_FILES = 2000
MAX_BYTES = 64 * 1024 * 1024  # of every file together, unpacked; audio will ask for more
BYTES_PER_MB = 1024 * 1024
# What every entry is written with, so the bytes do not depend on who writes them.
EPOCH = (1980, 1, 1, 0, 0, 0)  # the first date a zip can hold
UNIX = 3
FILE_MODE = (stat.S_IFREG | 0o644) << 16
ENCRYPTED = 0x1
FORBIDDEN_IN_A_NAME = frozenset('\\:*?"<>|')  # no Windows folder can hold them
FIRST_PRINTABLE = " "
FIRST_SURROGATE, LAST_SURROGATE = "\ud800", "\udfff"  # half a character: no UTF-8 for it
MAX_NAME_BYTES = 255  # of a file or folder name in UTF-8: ext4 and APFS hold no more
# Folders a file may be inside of. Each name has its limit, so this is what bounds a path,
# and with it what telling duplicates apart costs: every folder above every file is kept.
MAX_FOLDERS = 16
# Devices to Windows, with any extension, in any case and with spaces before the dot:
# CON, nul.vars, Com1.sec, NUL .vars.
DEVICE_NAMES = frozenset(
    {"con", "prn", "aux", "nul", "conin$", "conout$"}
    | {
        f"{port}{n}"
        for port in ("com", "lpt")
        for n in (*"0123456789", "\u00b9", "\u00b2", "\u00b3")
    }
)


class _RefusedError(Exception):
    """An archive that is not taken, with the issue that says why."""

    def __init__(self, issue: Issue) -> None:
        super().__init__(issue.code)
        self.issue = issue


def write_archive(files: Files, max_bytes: int | None = None) -> Parsed[bytes]:
    """The ``.primum`` file of a project: its files, by path, in one zip. A project that
    ``read_archive`` could not read back is not written: every issue that says why comes back
    instead (a folder that reads on Linux may hold ``Lights.vars`` and ``lights.vars``).
    Whoever reads with a limit of its own (``max_bytes``) writes with the same one."""
    issues = _writing_issues(files, _limit(max_bytes))
    if issues:
        return Parsed(None, issues)
    content = BytesIO()
    with zipfile.ZipFile(content, "w") as archive:
        for path in sorted(files):
            archive.writestr(_entry(path), files[path])
    return Parsed(content.getvalue())


def _limit(max_bytes: int | None) -> int:
    return MAX_BYTES if max_bytes is None else min(max_bytes, MAX_BYTES)


def _writing_issues(files: Files, max_bytes: int) -> tuple[Issue, ...]:
    """What reading the archive of ``files`` would refuse, all of it: who writes it has every
    file to rename at once."""
    issues: list[Issue] = []
    if len(files) > MAX_FILES:
        issues.append(Issue(CoreErrorCode.ARCHIVE_TOO_MANY_FILES, {"max": MAX_FILES}))
    if sum(len(content) for content in files.values()) > max_bytes:
        issues.append(_too_large(max_bytes))
    taken = _Taken()
    for path in sorted(files):
        name = path.as_posix()
        if not _is_safe_name(name):
            issues.append(_unsafe(name))
        elif issue := taken.add(path, name):
            issues.append(issue)
    return tuple(issues)


def _entry(path: PurePosixPath) -> zipfile.ZipInfo:
    entry = zipfile.ZipInfo(path.as_posix(), EPOCH)
    entry.compress_type = zipfile.ZIP_DEFLATED
    entry.create_system = UNIX
    entry.external_attr = FILE_MODE
    return entry


def read_archive(content: bytes, max_bytes: int | None = None) -> Parsed[Files]:
    """The files of a ``.primum`` file, by path, or the issue that refuses it. ``max_bytes``
    is what its files may be together, unpacked, for a reader with less room than the format
    allows (a board); ``MAX_BYTES`` unless given. No more than that is ever unpacked."""
    try:
        return Parsed(_as_packed_by_hand(dict(_files(content, _limit(max_bytes)))))
    except _RefusedError as refused:
        return Parsed(None, (refused.issue,))


def _as_packed_by_hand(files: dict[PurePosixPath, bytes]) -> Files:
    """The project inside an archive a person made by compressing its folder, which is not
    how Primum writes one: what the system added is left out (``__MACOSX/``, ``.DS_Store``),
    and when every file hangs from one folder that holds the ``project.json``, that folder
    is the project. Anything less clear is left as it is, for the loader to say."""
    kept = {path: content for path, content in files.items() if not _is_of_the_system(path)}
    tops = {path.parts[0] for path in kept}
    if MANIFEST_NAME in tops or len(tops) != 1:
        return kept
    (top,) = tops
    if PurePosixPath(top, MANIFEST_NAME) not in kept:
        return kept
    return {path.relative_to(top): content for path, content in kept.items()}


def _is_of_the_system(path: PurePosixPath) -> bool:
    return path.parts[0] == MAC_FOLDER or path.name == MAC_FOLDER_SETTINGS


@contextmanager
def _unpacking() -> Generator[None]:
    """Whatever the zip library raises on bytes that are not a sound zip becomes
    ``archive.unreadable``. It raises many things (a damaged zip is a ``ValueError`` from a
    seek, a ``UnicodeDecodeError`` from a name, a ``zlib.error``...) and what it raises changes
    with its version, so none is named. Only calls to the library go in here: a mistake of
    ours must not be taken for a damaged file."""
    try:
        yield
    except _RefusedError:
        raise
    except Exception as damaged:
        raise _RefusedError(Issue(CoreErrorCode.ARCHIVE_UNREADABLE)) from damaged


def _files(content: bytes, max_bytes: int) -> Iterator[tuple[PurePosixPath, bytes]]:
    with _unpacking():
        archive = zipfile.ZipFile(BytesIO(content))
        entries = [entry for entry in archive.infolist() if not entry.is_dir()]
    if len(entries) > MAX_FILES:
        raise _RefusedError(Issue(CoreErrorCode.ARCHIVE_TOO_MANY_FILES, {"max": MAX_FILES}))
    taken = _Taken()
    left = max_bytes
    for entry in entries:
        path = _safe_path(entry)
        if issue := taken.add(path, entry.filename):
            raise _RefusedError(issue)
        with _unpacking():
            data = _read(archive, entry, left, max_bytes)
        left -= len(data)
        yield path, data


class _Taken:
    """The places the files read so far take on a disk, on any system: a second file cannot
    go where one is, nor where a folder is, nor inside what is a file.

    Kept as the tree they make, a name at each step: what it holds grows with the names
    there are, not with how far down each file is times how long its path is."""

    def __init__(self) -> None:
        self._root = _Folder()

    def add(self, path: PurePosixPath, name: str) -> Issue | None:
        """Take the place of ``path``, or say why it is taken already."""
        *above, last = (_place(part) for part in path.parts)
        folder = self._root
        for part in above:
            inside = folder.holds.setdefault(part, _Folder())
            if inside is None:  # a file is where this path needs a folder
                return _duplicate(name)
            folder = inside
        if last in folder.holds:
            return _duplicate(name)
        folder.holds[last] = None
        return None


class _Folder:
    """What a folder holds, by name: folders, and files (``None``)."""

    def __init__(self) -> None:
        self.holds: dict[str, _Folder | None] = {}


def _duplicate(name: str) -> Issue:
    return Issue(CoreErrorCode.ARCHIVE_DUPLICATE_PATH, {"path": name})


def _place(part: str) -> str:
    """How a name is told from another on a disk that tells neither capitals apart (Windows,
    macOS) nor the two ways of writing an accent (macOS): ``Señal.vars`` is one file however
    written. Capitals one by one, as those disks compare them: ``casefold`` would make
    ``Straße`` and ``Strasse`` one, and no disk does."""
    return unicodedata.normalize("NFC", part).lower()


def _safe_path(entry: zipfile.ZipInfo) -> PurePosixPath:
    """The path of an entry inside the project's folder, on any system: relative, with no
    ``..``, no name a Windows folder cannot hold, and a plain file, not a link."""
    name = entry.filename
    # No type at all is what a program that knows nothing of Unix writes: a plain file.
    plain = stat.S_IFMT(entry.external_attr >> 16) in {stat.S_IFREG, 0}
    if not plain or entry.flag_bits & ENCRYPTED or not _is_safe_name(name):
        raise _RefusedError(_unsafe(name))
    return PurePosixPath(*name.split("/"))


def _unsafe(name: str) -> Issue:
    return Issue(CoreErrorCode.ARCHIVE_UNSAFE_PATH, {"path": name})


def _is_safe_name(name: str) -> bool:
    """Whether every part of a path, ``/`` between them, is a name any system can hold, and
    the file is no more than ``MAX_FOLDERS`` folders down. Counted on the text, before
    anything is made of its parts: a path may come with thousands."""
    if name.count("/") > MAX_FOLDERS:
        return False
    return all(_is_a_name(part) for part in name.split("/"))


def _is_a_name(part: str) -> bool:
    if part in {"", ".", ".."} or part != part.strip() or part.endswith("."):
        return False
    if part.split(".")[0].rstrip(" ").lower() in DEVICE_NAMES:
        return False
    if any(_is_forbidden(char) for char in part):
        return False
    return len(part.encode()) <= MAX_NAME_BYTES


def _is_forbidden(char: str) -> bool:
    return (
        char in FORBIDDEN_IN_A_NAME
        or char < FIRST_PRINTABLE
        or FIRST_SURROGATE <= char <= LAST_SURROGATE
    )


def _read(archive: zipfile.ZipFile, entry: zipfile.ZipInfo, left: int, max_bytes: int) -> bytes:
    """The content of an entry, never unpacking more than ``left`` bytes: the size an entry
    declares is whatever its writer wanted to say."""
    with archive.open(entry) as packed:
        data = packed.read(left + 1)
    if len(data) > left:
        raise _RefusedError(_too_large(max_bytes))
    return data


def _too_large(max_bytes: int) -> Issue:
    return Issue(CoreErrorCode.ARCHIVE_TOO_LARGE, {"max_mb": max_bytes // BYTES_PER_MB})
