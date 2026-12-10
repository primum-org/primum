"""The projects a board keeps: given as ``.primum`` files, read, and edited by operations
(decision 0038, ``docs/specs/projects-on-the-board.md``).

A project is what a person edits; a package is what the board runs. The two are kept apart:
storing or editing a project changes nothing that runs.

They are kept in ``projects/`` under the data directory, each as one file,
``<id>.primum``, named by the id of its manifest: a project given again replaces itself,
whatever it is called now. The file is the archive as ``primum_core.archive`` writes it, so
the same project is the same bytes, and the hash of those bytes is its **revision**: what a
device says it saw when it asks for a change, so that a change made over one it did not see
is refused instead of applied.

Every change writes the file whole and renames it into place: a power cut leaves the project
before or the project after. Nothing here edits a project: ``primum_core.operations`` does.

Everything here reads and writes files and checks whole projects, which takes time in
proportion to their size: it is called off the event loop. Changes are made one at a time,
from whatever thread they are asked.
"""

import hashlib
import json
import logging
import threading
import zoneinfo
from collections.abc import Mapping
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath
from uuid import UUID

from primum_core.archive import read_archive, write_archive
from primum_core.compiler import compile_package
from primum_core.errors import CoreErrorCode, Issue, Location, Severity
from primum_core.formats import decode, file_id, read_manifest
from primum_core.generated.model import BoardProfile, Driver
from primum_core.json_values import as_object, is_object
from primum_core.operations import apply_operation
from primum_core.preview import Preview, preview_sequence
from primum_core.scopes import Takeable
from primum_core.workspace import MANIFEST, folder_names, load_workspace, sequence_names
from primum_runtime.board import available_boards, load_profile
from primum_runtime.deployed import TEMPORARY_SUFFIX, write_whole
from primum_runtime.drivers import load_manifests
from primum_runtime.errors import ErrorCode, PrimumError

log = logging.getLogger(__name__)

DIRECTORY = "projects"
SUFFIX = ".primum"
NOTE_SUFFIX = ".changed"  # beside the file of a project: when it became the one it is
# What is taken of an upload before it is even read. Reading a zip costs time and memory in
# proportion to its list of entries, whatever they hold, so the size is what bounds it. The
# same as a package; projects with audio will ask for more.
MAX_BYTES = 8 * 1024 * 1024
# What its files may be together once unpacked: less than the format allows (64 MB), since
# a board holds a project in memory to check it, and a zip of zeros is a thousand times
# smaller than what it unpacks to.
MAX_UNPACKED_BYTES = 8 * 1024 * 1024
REVISION_PREFIX = "sha256:"

type Files = Mapping[PurePosixPath, bytes]


class Refused(PrimumError):  # noqa: N818 (a refusal, told like every error of the runtime)
    """Something asked of a project that ``core`` refuses, with the issues that say why:
    each has its own code, params and place, as ``primum validate`` gives them."""

    def __init__(self, code: ErrorCode, issues: tuple[Issue, ...]) -> None:
        super().__init__(code)
        self.issues = issues


@dataclass(frozen=True)
class Kept:
    """A project the board keeps, without its files: what a list of projects tells."""

    id: UUID
    name: str | None  # none when its manifest has no name that can be read
    revision: str
    # When it was last given or changed (ISO 8601, UTC), if the board knew the time then.
    changed_at: str | None = None


@dataclass(frozen=True)
class Project:
    """A project the board keeps, read: its files, and the problems it has as a whole."""

    kept: Kept
    files: Files
    problems: tuple[Issue, ...]
    # The names an argument of each sequence may take its value from, by the sequence's id.
    names: Mapping[UUID, tuple[Takeable, ...]]
    # The constants and variables a file of each folder sees: an automation names them.
    seen: Mapping[PurePosixPath, tuple[Takeable, ...]]

    @property
    def valid(self) -> bool:
        """Whether a package can be built from it: no problem is an error."""
        return all(problem.severity is not Severity.ERROR for problem in self.problems)


class Projects:
    """The projects kept in ``data_dir``, checked against the boards and the drivers this
    version of Primum has, and the time zones the system knows."""

    def __init__(
        self,
        data_dir: Path,
        profiles: Mapping[str, BoardProfile],
        drivers: Mapping[str, Driver],
        time_zones: frozenset[str] | None,
    ) -> None:
        self._directory = data_dir / DIRECTORY
        self._profiles = profiles
        self._drivers = drivers
        self._time_zones = time_zones
        # One change at a time, whoever asks and whatever becomes of the request that asked:
        # of two that cross, the second finds the project the first one left.
        self._changing = threading.Lock()

    def all(self) -> tuple[Kept, ...]:
        """Every project kept, by name, none of them checked: a list is asked for often. One
        whose file no longer reads is left out, and logged: it is still there to be
        replaced, by its id."""
        kept: list[Kept] = []
        for path in sorted(self._directory.glob("*" + SUFFIX)):
            try:
                kept.append(self._unpacked(path)[0])
            except PrimumError as error:
                log.warning("a project kept (%s) cannot be used: %s", path, error)
            except Exception:
                # A mistake of ours on one file: the others are still the board's to show.
                log.exception("a project kept (%s) could not be read", path)
        return tuple(sorted(kept, key=lambda project: (project.name or "", str(project.id))))

    def get(self, project: UUID) -> Project:
        """A project kept, read and checked again. ``project.unknown`` (``id``) for one the
        board does not keep; ``project.unreadable`` for a file that no longer reads."""
        return self._read(self._path(project))

    def archive(self, project: UUID) -> bytes:
        """The ``.primum`` file of a project kept, as it is on the card."""
        return self._content(self._path(project))

    def store(
        self, content: bytes, replace: str | None = None, at: datetime | None = None
    ) -> Project:
        """Keep the project of a ``.primum`` file. It may have problems: a project is kept to
        be worked on. Nothing that runs changes.

        A project the board already keeps (the same id) is only replaced by whoever says
        which revision it replaces: ``project.exists`` (``id``, ``revision``) otherwise, so
        that what was edited on the board is never lost unseen. ``project.too_large``
        (``max_bytes``); ``project.archive_refused``, with the issues, for a file that is
        no archive of a project with a manifest that says which project it is;
        ``project.unwritable``."""
        if len(content) > MAX_BYTES:
            raise PrimumError(ErrorCode.PROJECT_TOO_LARGE, {"max_bytes": MAX_BYTES})
        read = read_archive(content, MAX_UNPACKED_BYTES)
        if read.value is None:
            raise Refused(ErrorCode.PROJECT_ARCHIVE_REFUSED, read.issues)
        project = _identity(read.value)
        path = self._path(project)
        with self._changing:
            if path.exists():
                current = _revision(self._content(path))
                if replace != current:
                    params = {"id": str(project), "revision": current}
                    raise PrimumError(ErrorCode.PROJECT_EXISTS, params)
            return self._write(path, project, read.value, ErrorCode.PROJECT_ARCHIVE_REFUSED, at)

    def apply(
        self, project: UUID, revision: str, operation: object, at: datetime | None = None
    ) -> Project:
        """Apply an operation (``docs/specs/operations.md``) to a project kept, and keep the
        result. An operation that changes nothing writes nothing, and the revision stays.

        ``project.revision_stale`` (``revision``, the one there is) when the project is no
        longer the one the caller saw; ``project.operation_refused``, with the issues, when
        ``core`` refuses it; ``project.unknown``, ``project.unreadable``,
        ``project.unwritable``."""
        path = self._path(project)
        with self._changing:
            # Not checked as a project until it is known what to answer: a change made on
            # another revision is told so for the price of reading the file.
            before, files = self._unpacked(path)
            if revision != before.revision:
                raise PrimumError(ErrorCode.PROJECT_REVISION_STALE, {"revision": before.revision})
            applied = apply_operation(files, operation)
            if applied.value is None:
                raise Refused(ErrorCode.PROJECT_OPERATION_REFUSED, applied.issues)
            if applied.value is files:
                return self._checked(before, files)
            refusal = ErrorCode.PROJECT_OPERATION_REFUSED
            return self._write(path, project, applied.value, refusal, at)

    def preview(self, project: UUID, sequence: UUID) -> tuple[Kept, Preview]:
        """What a sequence of a project kept does started on its own, worked out by
        ``core`` and moving nothing, with the project it is of (its revision).

        ``project.preview_refused``, with the issues, when the project has errors (those
        are the issues) or the sequence has no preview (``preview.unknown_sequence``,
        ``preview.of_component``); ``project.unknown``, ``project.unreadable``."""
        kept, files = self._unpacked(self._path(project))
        loaded = load_workspace(files, self._profiles, self._drivers, self._time_zones)
        if loaded.value is None:
            raise Refused(ErrorCode.PROJECT_PREVIEW_REFUSED, _errors(loaded.issues))
        previewed = preview_sequence(loaded.value, sequence)
        if previewed.value is None:
            raise Refused(ErrorCode.PROJECT_PREVIEW_REFUSED, previewed.issues)
        return kept, previewed.value

    def build(self, project: UUID, revision: str) -> bytes:
        """The deployment package of a project kept, as ``primum build`` writes it,
        compiled by ``core`` from the project the caller saw. Nothing is kept or run here.

        ``project.revision_stale`` (``revision``, the one there is) when the project is no
        longer the one the caller saw; ``project.build_refused``, with the issues, when
        it has errors (those are the issues) or no package can be made of it;
        ``project.unknown``, ``project.unreadable``."""
        kept, files = self._unpacked(self._path(project))
        if revision != kept.revision:
            raise PrimumError(ErrorCode.PROJECT_REVISION_STALE, {"revision": kept.revision})
        loaded = load_workspace(files, self._profiles, self._drivers, self._time_zones)
        if loaded.value is None:
            raise Refused(ErrorCode.PROJECT_BUILD_REFUSED, _errors(loaded.issues))
        compiled = compile_package(loaded.value)
        if compiled.value is None:
            raise Refused(ErrorCode.PROJECT_BUILD_REFUSED, compiled.issues)
        return (json.dumps(compiled.value, indent=2, ensure_ascii=False) + "\n").encode()

    def settle(self) -> None:
        """Drop what a power cut left half written."""
        for file in self._directory.glob("*" + TEMPORARY_SUFFIX):
            file.unlink(missing_ok=True)

    def _write(
        self, path: Path, project: UUID, files: Files, refusal: ErrorCode, at: datetime | None
    ) -> Project:
        """Keep ``files`` as the project, or refuse (``refusal``) what could not be read back
        from the card: written and read with the same limits, so nothing kept is lost.
        ``at`` is the time, when the board knows it."""
        written = write_archive(files, MAX_UNPACKED_BYTES)
        if written.value is None:
            raise Refused(refusal, written.issues)
        # Checked before it is written: a project that cannot be checked is never kept.
        revision = _revision(written.value)
        checked = self._checked(Kept(project, _name(files), revision), files)
        try:
            self._directory.mkdir(parents=True, exist_ok=True)
            write_whole(path, written.value)
        except OSError as error:
            params = {"path": str(path), "detail": error.strerror or str(error)}
            raise PrimumError(ErrorCode.PROJECT_UNWRITABLE, params) from error
        changed_at = self._note(path, revision, at)
        return replace(checked, kept=replace(checked.kept, changed_at=changed_at))

    def _read(self, path: Path) -> Project:
        kept, files = self._unpacked(path)
        return self._checked(kept, files)

    def _unpacked(self, path: Path) -> tuple[Kept, Files]:
        """What a file kept says it is, and its files, not checked as a project."""
        content = self._content(path)
        read = read_archive(content, MAX_UNPACKED_BYTES)
        project = None if read.value is None else _stated_id(read.value)
        # Its name is how it is found: a file that holds another project is nobody's.
        if read.value is None or project is None or path != self._path(project):
            codes = ", ".join(issue.code for issue in read.issues) or "not the project it names"
            raise PrimumError(ErrorCode.PROJECT_UNREADABLE, {"path": str(path), "detail": codes})
        revision = _revision(content)
        kept = Kept(project, _name(read.value), revision, self._noted(path, revision))
        return kept, read.value

    def _note(self, path: Path, revision: str, at: datetime | None) -> str | None:
        """Write, beside the file of a project, when it became the one it is, and give that
        back as it will be read. The file cannot say it: the same project is the same
        bytes, whenever it was given.

        The project is kept by now, and the note is no part of it: one that cannot be
        written is logged, and the project has no date (the note there was is of another
        revision, and says nothing)."""
        changed_at = None if at is None else at.astimezone(UTC).isoformat()
        note = {"revision": revision, "changedAt": changed_at}
        try:
            write_whole(path.with_suffix(NOTE_SUFFIX), json.dumps(note).encode())
        except OSError as error:
            log.warning("when project %s changed could not be noted: %s", path.stem, error)
            return None
        return changed_at

    def _noted(self, path: Path, revision: str) -> str | None:
        """When the project of ``revision`` was last changed, if its note says so. A note
        of another revision (the power went between the two files) says nothing."""
        try:
            note = as_object(json.loads(path.with_suffix(NOTE_SUFFIX).read_bytes()))
        except (OSError, ValueError, TypeError, RecursionError):
            return None
        changed_at = note.get("changedAt")
        return (
            changed_at if note.get("revision") == revision and isinstance(changed_at, str) else None
        )

    def _content(self, path: Path) -> bytes:
        try:
            return path.read_bytes()
        except FileNotFoundError as error:
            raise PrimumError(ErrorCode.PROJECT_UNKNOWN, {"id": path.stem}) from error
        except OSError as error:
            params = {"path": str(path), "detail": error.strerror or str(error)}
            raise PrimumError(ErrorCode.PROJECT_UNREADABLE, params) from error

    def _checked(self, kept: Kept, files: Files) -> Project:
        loaded = load_workspace(files, self._profiles, self._drivers, self._time_zones)
        names, seen = sequence_names(files), folder_names(files)
        return Project(kept, files, loaded.issues, names, seen)

    def _path(self, project: UUID) -> Path:
        # A UUID written by us: nothing a client sends becomes a file name as it came.
        return self._directory / (str(project) + SUFFIX)


def open_projects(data_dir: Path) -> Projects:
    """The projects kept in ``data_dir``, checked against every board and driver that ships
    with this version, and the time zones this system knows (none known: not checked)."""
    profiles = {model: load_profile(model) for model in available_boards()}
    time_zones = frozenset(zoneinfo.available_timezones()) or None
    return Projects(data_dir, profiles, load_manifests(), time_zones)


def _errors(issues: tuple[Issue, ...]) -> tuple[Issue, ...]:
    return tuple(issue for issue in issues if issue.severity is Severity.ERROR)


def _revision(content: bytes) -> str:
    return REVISION_PREFIX + hashlib.sha256(content).hexdigest()


def _identity(files: Files) -> UUID:
    """The id of the project in ``files``, or the refusal that says why it has none: a
    manifest that is missing, is no JSON, or has no id."""
    project = _stated_id(files)
    if project is not None:
        return project
    if MANIFEST not in files:
        missing = Issue(CoreErrorCode.PROJECT_MANIFEST_MISSING, {}, Location(MANIFEST))
        raise Refused(ErrorCode.PROJECT_ARCHIVE_REFUSED, (missing,))
    raise Refused(
        ErrorCode.PROJECT_ARCHIVE_REFUSED, read_manifest(MANIFEST, files[MANIFEST]).issues
    )


def _stated_id(files: Files) -> UUID | None:
    return file_id(_manifest(files))


def _name(files: Files) -> str | None:
    manifest = _manifest(files)
    name = manifest.get("name") if is_object(manifest) else None
    return name if isinstance(name, str) and name else None


def _manifest(files: Files) -> object:
    if MANIFEST not in files:
        return None
    document = decode(files[MANIFEST], Location(MANIFEST))
    return None if isinstance(document, Issue) else document
