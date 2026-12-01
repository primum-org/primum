"""The paths of a project's files, as any system can hold them.

A project is a folder that travels: packed on a laptop, kept on a board, opened on another
laptop. A path is taken only if Linux, macOS and Windows would all put the same file in the
same place: every name one a Windows folder can hold, no two files that a disk that ignores
capitals or the way an accent is written would make one, no file where a folder is. The
``.primum`` file is read and written with these rules (``primum_core.archive``), and so is
every operation that names a path (``primum_core.file_operations``).
"""

import unicodedata
from pathlib import PurePosixPath

from primum_core.errors import CoreErrorCode, Issue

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


class Taken:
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


def is_safe_name(name: str) -> bool:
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


def unsafe(name: str) -> Issue:
    return Issue(CoreErrorCode.ARCHIVE_UNSAFE_PATH, {"path": name})


# Unicode's categories of what is not drawn, or is drawn as nothing: controls, formatting
# marks (zero width, direction), halves of a character, private use and unassigned.
UNSEEN_CATEGORY = "C"
LINE_BREAKS = frozenset({"Zl", "Zp"})
SPACES = "Zs"
SPACE = " "
# What Unicode says is not drawn (``Default_Ignorable_Code_Point``) and has a category of
# what is: a mark, a letter. ``unicodedata`` does not tell which they are, so they are
# written here, first and last of each run.
IGNORABLE_MARKS_AND_LETTERS = (
    ("\u034f", "\u034f"),  # combining grapheme joiner
    ("\u115f", "\u1160"),  # hangul fillers
    ("\u17b4", "\u17b5"),  # khmer inherent vowels
    ("\u180b", "\u180f"),  # mongolian variation selectors
    ("\u3164", "\u3164"),  # hangul filler
    ("\ufe00", "\ufe0f"),  # variation selectors
    ("\uffa0", "\uffa0"),  # halfwidth hangul filler
    ("\U000e0100", "\U000e01ef"),  # variation selectors of ideographs
)
# Drawn, as nothing: the braille pattern with no dot.
BLANKS = frozenset({"\u2800"})


def has_unseen_characters(name: str) -> bool:
    """Whether a path has a character a person would not see, or would take for a plain
    space: with one, two names can look the same on a screen and be two files. A ``.primum``
    file is still read with them (it comes written); a name a person gives is not taken.

    Which characters are unassigned is what the Unicode tables of the Python that runs this
    say: one Unicode has given a meaning since is refused by an older Python and taken by a
    newer one."""
    return any(_is_unseen(char) for char in name)


def _is_unseen(char: str) -> bool:
    category = unicodedata.category(char)
    if category.startswith(UNSEEN_CATEGORY) or category in LINE_BREAKS:
        return True
    if category == SPACES:
        return char != SPACE
    return char in BLANKS or any(
        first <= char <= last for first, last in IGNORABLE_MARKS_AND_LETTERS
    )
