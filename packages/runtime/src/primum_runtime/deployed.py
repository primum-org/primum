"""The packages a board has been given, and which of them it runs (decision 0033).

A package gets to a board in two steps, on purpose: it is **stored** (checked, written,
nothing else changes), and then it is **activated** (it becomes what the board runs). The
one that was active stays, as the **previous** one, so that it can be put back.

They are kept in ``packages/`` under the data directory:

- ``<hash>.package.json``: a package, named by its own hash. At most three: the active one,
  the previous one and the one stored and not activated yet (``staged``).
- ``state.json``: which is which, and the name and the id of the project of each, and the
  revision of the project one was built from on the board, so that saying what the board
  keeps never costs reading a package. Written whole and renamed into place: a
  power cut leaves the pointers before or the pointers after.

Checking a package takes time in proportion to its size (a second for a large show), and
only reads: ``check`` may run off the event loop. What writes (``keep``, ``activate``,
``restore``, ``settle``) is asked for by one caller at a time.

Nothing here runs anything: whoever runs packages asks which is active, and says when
another one is.
"""

import json
import logging
import os
import re
from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from pathlib import Path

from primum_core.generated.model import Driver
from primum_core.json_values import as_object
from primum_runtime.errors import ErrorCode, PrimumError
from primum_runtime.package import LoadedPackage, check_content

log = logging.getLogger(__name__)

DIRECTORY = "packages"
STATE_NAME = "state.json"
SUFFIX = ".package.json"
TEMPORARY_SUFFIX = ".tmp"
VERSION = 1
# A package is a few hundred kilobytes at most; this is what is taken before it is even read.
MAX_BYTES = 8 * 1024 * 1024
_HASH = re.compile(r"sha256:[0-9a-f]{64}")


@dataclass(frozen=True)
class Pointers:
    """Which package is which, each by its hash; ``None`` where there is none."""

    active: str | None = None
    previous: str | None = None
    staged: str | None = None
    # The name of the project of each, by its hash: told without reading the package.
    projects: Mapping[str, str] = field(default_factory=dict[str, str], compare=False)
    # When each was stored (ISO 8601, UTC), by its hash, for those stored while the board
    # knew the time: a board without a clock of its own does not always.
    stored: Mapping[str, str] = field(default_factory=dict[str, str], compare=False)
    # The id of the project of each, by its hash, for those stored since it is kept.
    owners: Mapping[str, str] = field(default_factory=dict[str, str], compare=False)
    # The revision of the project each was built from, by its hash, for those the board
    # built itself from a project it keeps: one given from outside does not say.
    built: Mapping[str, str] = field(default_factory=dict[str, str], compare=False)

    def __contains__(self, package: object) -> bool:
        return package is not None and package in (self.active, self.previous, self.staged)


class Deployed:
    """The packages kept in ``data_dir``.

    Its files are read and written off the event loop, one change at a time: whoever
    calls it keeps two changes from running together (``Deployment`` has a lock)."""

    def __init__(self, data_dir: Path, manifests: Mapping[str, Driver], model: str) -> None:
        """``model`` is the board the service drives: a package for another is not for it,
        whatever profiles there are."""
        self._directory = data_dir / DIRECTORY
        self._manifests = manifests
        self._model = model

    def pointers(self) -> Pointers:
        """Which package is active, previous and staged. A state that is not there, or
        cannot be read, is no package at all: logged, never raised."""
        path = self._directory / STATE_NAME
        try:
            fields = as_object(json.loads(path.read_bytes().decode("utf-8")))
            if fields["version"] != VERSION:
                raise ValueError(f"not of version {VERSION}")
            names = {name: fields.get(name) for name in ("active", "previous", "staged")}
            wrong = [
                name for name, value in names.items() if value is not None and not _is_hash(value)
            ]
            if wrong:
                raise ValueError(f"not a hash: {', '.join(wrong)}")
            projects = _texts(fields.get("projects", {}))
            stored = _texts(fields.get("stored", {}))
            owners = _texts(fields.get("owners", {}))
            built = _texts(fields.get("built", {}))
        except FileNotFoundError:
            return Pointers()
        except (OSError, ValueError, KeyError, TypeError, RecursionError) as error:
            log.warning("the state of the packages (%s) cannot be used: %s", path, error)
            return Pointers()
        hashes = {name: value for name, value in names.items() if isinstance(value, str)}
        return Pointers(**hashes, projects=projects, stored=stored, owners=owners, built=built)

    def check(self, content: bytes) -> LoadedPackage:
        """A package given to the board, checked and nothing else: it only reads, so it may
        run off the event loop, however long the package makes it.

        Fails with ``package.too_large`` (``max_bytes``), what ``primum_runtime.package``
        reports for one this board cannot run, and ``package.board_unsupported`` for one
        made for another board than the service's.
        """
        if len(content) > MAX_BYTES:
            raise PrimumError(ErrorCode.PACKAGE_TOO_LARGE, {"max_bytes": MAX_BYTES})
        return self._checked(content, Path("uploaded" + SUFFIX))

    def keep(
        self,
        loaded: LoadedPackage,
        content: bytes,
        at: datetime | None = None,
        revision: str | None = None,
    ) -> None:
        """Keep a package that was checked as the staged one, replacing the one staged
        before. Nothing that runs changes. ``at`` is the time, when the board knows it:
        kept as when the package was stored. ``revision`` is the one of the project it was
        built from, for a package the board built. ``package.unwritable`` (``path``,
        ``detail``), and then nothing is kept."""
        package = loaded.package.hash
        path = self._path(package)
        try:
            self._directory.mkdir(parents=True, exist_ok=True)
            write_whole(path, content)
        except OSError as error:
            raise _unwritable(path, error) from error
        before = self.pointers()
        projects = {**before.projects, package: loaded.package.project.name}
        # Stored again, it is stored now: at a time that is not known, if it is not.
        stored = {p: time for p, time in before.stored.items() if p != package}
        if at is not None:
            stored[package] = at.astimezone(UTC).isoformat()
        owners = {**before.owners, package: str(loaded.package.project.id)}
        # Given again from outside, nothing says which revision it is of any more.
        built = {p: source for p, source in before.built.items() if p != package}
        if revision is not None:
            built[package] = revision
        self._point(
            replace(
                before,
                staged=package,
                projects=projects,
                stored=stored,
                owners=owners,
                built=built,
            )
        )
        self.settle()

    def store(
        self, content: bytes, at: datetime | None = None, revision: str | None = None
    ) -> LoadedPackage:
        """``check`` and ``keep``, one after the other."""
        loaded = self.check(content)
        self.keep(loaded, content, at, revision)
        return loaded

    def load(self, package: str) -> LoadedPackage:
        """A package that is kept, read and checked again: a file is never trusted for
        having been checked once. ``package.not_stored`` (``hash``) for one that is not
        active, previous or staged; what ``load_package`` reports for one that no longer
        reads or that this board cannot run."""
        if package not in self.pointers():
            raise PrimumError(ErrorCode.PACKAGE_NOT_STORED, {"hash": package})
        path = self._path(package)
        try:
            content = path.read_bytes()
        except OSError as error:
            params = {"path": str(path), "detail": error.strerror or str(error)}
            raise PrimumError(ErrorCode.PACKAGE_UNREADABLE, params) from error
        return self._checked(content, path)

    def activate(self, package: str) -> Pointers:
        """Say that ``package`` is the one that runs now. The one that was becomes the
        previous one; activating the previous one swaps the two (a package put back can be
        undone again). The pointers as they are after.

        No package is dropped yet: until whoever runs packages says it went well
        (``settle``), the pointers can be put back as they were (``restore``).
        ``package.unwritable`` when they cannot be written, and then nothing changed."""
        before = self.pointers()
        if package not in before:
            raise PrimumError(ErrorCode.PACKAGE_NOT_STORED, {"hash": package})
        if package == before.active:
            return before
        staged = None if package == before.staged else before.staged
        after = replace(before, active=package, previous=before.active, staged=staged)
        self._point(after)
        return after

    def restore(self, pointers: Pointers) -> None:
        """Put the pointers back as they were before an ``activate`` that did not go."""
        self._point(pointers)

    def settle(self) -> None:
        """Drop the packages no pointer names: what an activation that went well, or a
        package staged over another, leaves behind. Also what a power cut left half
        written, which is up to the size of a package each time."""
        pointers = self.pointers()
        named = (pointers.active, pointers.previous, pointers.staged)
        kept = {self._path(package).name for package in named if package}
        for file in self._directory.glob("*" + SUFFIX):
            if file.name not in kept:
                file.unlink(missing_ok=True)
        for file in self._directory.glob("*" + TEMPORARY_SUFFIX):
            file.unlink(missing_ok=True)

    def _checked(self, content: bytes, path: Path) -> LoadedPackage:
        loaded = check_content(content, path, self._manifests)
        model = loaded.package.board.model
        if model != self._model:
            params = {"board": model, "available": (self._model,)}
            raise PrimumError(ErrorCode.PACKAGE_BOARD_UNSUPPORTED, params)
        return loaded

    def _point(self, pointers: Pointers) -> None:
        """Write the pointers, with the names of the projects of the packages they name."""
        path = self._directory / STATE_NAME
        named = [p for p in (pointers.active, pointers.previous, pointers.staged) if p]
        document = {
            "version": VERSION,
            "active": pointers.active,
            "previous": pointers.previous,
            "staged": pointers.staged,
            "projects": {p: pointers.projects[p] for p in named if p in pointers.projects},
            "stored": {p: pointers.stored[p] for p in named if p in pointers.stored},
            "owners": {p: pointers.owners[p] for p in named if p in pointers.owners},
            "built": {p: pointers.built[p] for p in named if p in pointers.built},
        }
        try:
            self._directory.mkdir(parents=True, exist_ok=True)
            write_whole(path, json.dumps(document).encode())
        except OSError as error:
            raise _unwritable(path, error) from error

    def _path(self, package: str) -> Path:
        if not _is_hash(package):  # it becomes a file name: nothing but a hash gets there
            raise PrimumError(ErrorCode.PACKAGE_NOT_STORED, {"hash": package})
        return self._directory / (package.removeprefix("sha256:") + SUFFIX)


def _is_hash(value: object) -> bool:
    return isinstance(value, str) and _HASH.fullmatch(value) is not None


def _texts(value: object) -> dict[str, str]:
    return {key: text for key, text in as_object(value).items() if isinstance(text, str)}


def write_whole(path: Path, content: bytes) -> None:
    """A file written whole, on the card, then renamed into place, and the name on the card too."""
    temporary = path.with_suffix(TEMPORARY_SUFFIX)
    with temporary.open("wb") as file:
        file.write(content)
        file.flush()
        os.fsync(file.fileno())
    temporary.replace(path)
    if os.name == "nt":  # no directory can be opened there, and its names need no asking
        return
    descriptor = os.open(path.parent, os.O_RDONLY)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def _unwritable(path: Path, error: OSError) -> PrimumError:
    params = {"path": str(path), "detail": error.strerror or str(error)}
    return PrimumError(ErrorCode.PACKAGE_UNWRITABLE, params)
