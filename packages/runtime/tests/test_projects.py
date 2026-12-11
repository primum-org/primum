"""Projects on a board: given as ``.primum`` files, read, and changed by operations
(decision 0038, ``docs/specs/projects-on-the-board.md``)."""

import json
import threading
import zipfile
from collections.abc import Generator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import UTC, datetime
from io import BytesIO
from pathlib import Path, PurePosixPath
from typing import Any
from uuid import UUID

import pytest
from fastapi.testclient import TestClient

from primum_core.archive import read_archive, write_archive
from primum_core.errors import CoreErrorCode
from primum_runtime import projects
from primum_runtime.api import create_app
from primum_runtime.api.limits import MAX_JSON_BYTES
from primum_runtime.api.models import MAX_TEXT_BYTES
from primum_runtime.config import parse_config
from primum_runtime.deployed import TEMPORARY_SUFFIX, write_whole
from primum_runtime.errors import ErrorCode, PrimumError
from primum_runtime.projects import (
    DIRECTORY,
    MAX_BYTES,
    MAX_UNPACKED_BYTES,
    NOTE_SUFFIX,
    SUFFIX,
    Projects,
    Refused,
    open_projects,
)
from show_service import compiled, make_file, make_id, make_sequence

SHOP, VISITS = UUID(make_id(1)), make_id(61)


def _files(name: str = "Shop", project: int = 1, pin: int = 17) -> dict[str, bytes]:
    """A Pi with an LED on ``pin``, the sequence *On* and a counter of visits up to 10."""
    board = {"id": make_id(3), "name": "Pi", "model": "rpi4b"}
    led = {"id": make_id(4), "name": "LED", "type": "digital_output", "pin": pin}
    visits = {"id": VISITS, "name": "visits", "type": "integer", "initial": 0, "min": 0, "max": 10}
    on: dict[str, object] = {"atMs": 0, "durationMs": 0, "action": "on"}
    return {
        "project.json": make_file("project", project, name=name),
        "hardware.hw": make_file(
            "hardware", 2, boards=[board], elements=[{**led, "board": make_id(3)}]
        ),
        "shop.vars": make_file("variables", 60, constants=[], variables=[visits]),
        "on.sec": make_sequence(30, "On", 4, on, whenDone="hold"),
    }


def _with_a_problem() -> dict[str, bytes]:
    """The project, with *On* on an element there is not: no package can be built from it."""
    on: dict[str, object] = {"atMs": 0, "durationMs": 0, "action": "on"}
    return _files() | {"on.sec": make_sequence(30, "On", 99, on)}


def _primum(files: dict[str, bytes]) -> bytes:
    written = write_archive({PurePosixPath(path): content for path, content in files.items()})
    assert written.value is not None
    return written.value


def _zip(entries: dict[str, bytes]) -> bytes:
    content = BytesIO()
    with zipfile.ZipFile(content, "w") as packed:
        for name, data in entries.items():
            packed.writestr(name, data)
    return content.getvalue()


def _rename(name: str) -> dict[str, object]:
    return {"op": "set_project", "name": name}


def _limit(maximum: int) -> dict[str, object]:
    return {"op": "set_variable", "variable": VISITS, "max": maximum}


def _codes(refusal: pytest.ExceptionInfo[Refused]) -> list[str]:
    return [issue.code.value for issue in refusal.value.issues]


# --- the projects a board keeps --------------------------------------------------------------


@pytest.fixture
def kept(tmp_path: Path) -> Projects:
    return open_projects(tmp_path)


def test_a_board_starts_with_no_projects(kept: Projects) -> None:
    assert kept.all() == ()


def test_a_project_given_is_kept_and_read_back_with_its_files(kept: Projects) -> None:
    stored = kept.store(_primum(_files()))

    read = kept.get(SHOP)
    assert stored == read
    assert (read.kept.id, read.kept.name, read.valid) == (SHOP, "Shop", True)
    assert read.files[PurePosixPath("project.json")] == _files()["project.json"]
    assert kept.all() == (read.kept,)


def test_the_revision_is_the_hash_of_the_file_kept_and_the_same_for_the_same_project(
    kept: Projects, tmp_path: Path
) -> None:
    stored = kept.store(_primum(_files()))

    again = open_projects(tmp_path / "other").store(_primum(dict(reversed(_files().items()))))
    assert stored.kept.revision == again.kept.revision
    assert kept.archive(SHOP) == _primum(_files())
    assert stored.kept.revision.startswith("sha256:")


def test_a_project_with_problems_is_kept_with_them(kept: Projects) -> None:
    files = _with_a_problem()

    stored = kept.store(_primum(files))

    assert not stored.valid
    assert CoreErrorCode.REF_UNKNOWN in {problem.code for problem in stored.problems}


def test_a_time_zone_this_board_does_not_know_is_a_problem_of_the_project(kept: Projects) -> None:
    manifest = make_file("project", 1, name="Shop", timeZone="Mars/Olympus")

    stored = kept.store(_primum(_files() | {"project.json": manifest}))

    assert not stored.valid
    assert CoreErrorCode.PROJECT_TIME_ZONE_UNKNOWN in {problem.code for problem in stored.problems}


def test_projects_are_listed_by_name(kept: Projects) -> None:
    for name, number in (("Window", 1), ("Attic", 7), ("Kitchen", 8)):
        kept.store(_primum(_files(name, number)))

    assert [project.name for project in kept.all()] == ["Attic", "Kitchen", "Window"]


def test_a_zip_made_by_hand_of_the_project_folder_is_taken(kept: Projects) -> None:
    entries = {f"My shop/{path}": content for path, content in _files().items()}
    entries |= {"__MACOSX/My shop/._project.json": b"\x00", "My shop/.DS_Store": b"\x00"}

    stored = kept.store(_zip(entries))

    assert sorted(map(str, stored.files)) == sorted(_files())
    assert stored.kept.revision == kept.store(_primum(_files()), stored.kept.revision).kept.revision


@pytest.mark.parametrize(
    ("content", "code"),
    [
        (b"not a zip", CoreErrorCode.ARCHIVE_UNREADABLE),
        (_zip({"hardware.hw": b"{}"}), CoreErrorCode.PROJECT_MANIFEST_MISSING),
        (_zip({"project.json": b"{"}), CoreErrorCode.FILE_INVALID_JSON),
        (_zip({"project.json": b'{"name": "No id"}'}), CoreErrorCode.SCHEMA_MISSING_FIELD),
        (_zip({"project.json": b"{}", "../up.sec": b"{}"}), CoreErrorCode.ARCHIVE_UNSAFE_PATH),
    ],
)
def test_a_file_that_is_no_project_is_refused_with_the_reason_and_nothing_is_kept(
    kept: Projects, content: bytes, code: CoreErrorCode
) -> None:
    with pytest.raises(Refused) as refusal:
        kept.store(content)

    assert refusal.value.code is ErrorCode.PROJECT_ARCHIVE_REFUSED
    assert code.value in _codes(refusal)
    assert kept.all() == ()


def test_a_file_larger_than_a_project_may_be_is_refused_before_it_is_read(kept: Projects) -> None:
    with pytest.raises(PrimumError) as refusal:
        kept.store(b"\x00" * (MAX_BYTES + 1))

    assert refusal.value.code is ErrorCode.PROJECT_TOO_LARGE
    assert refusal.value.params == {"max_bytes": MAX_BYTES}


def test_a_project_the_board_keeps_is_not_replaced_unseen(kept: Projects) -> None:
    first = kept.store(_primum(_files("First")))

    with pytest.raises(PrimumError) as unseen:
        kept.store(_primum(_files("Second")))
    with pytest.raises(PrimumError) as stale:
        kept.store(_primum(_files("Second")), "sha256:" + "0" * 64)

    told = {"id": str(SHOP), "revision": first.kept.revision}
    assert (unseen.value.code, unseen.value.params) == (ErrorCode.PROJECT_EXISTS, told)
    assert (stale.value.code, stale.value.params) == (ErrorCode.PROJECT_EXISTS, told)
    assert kept.get(SHOP) == first


def test_a_project_is_replaced_by_whoever_says_which_revision_it_replaces(kept: Projects) -> None:
    first = kept.store(_primum(_files("First")))

    second = kept.store(_primum(_files("Second")), first.kept.revision)

    assert kept.get(SHOP) == second
    assert [project.name for project in kept.all()] == ["Second"]


def test_a_project_not_kept_is_unknown(kept: Projects) -> None:
    def change(project: UUID) -> object:
        return kept.apply(project, "", _rename("x"))

    for ask in (kept.get, kept.archive, change):
        with pytest.raises(PrimumError) as unknown:
            ask(SHOP)

        assert unknown.value.code is ErrorCode.PROJECT_UNKNOWN
        assert unknown.value.params == {"id": str(SHOP)}


# --- operations --------------------------------------------------------------------------------


def test_an_operation_changes_the_project_kept_and_its_revision(
    kept: Projects, tmp_path: Path
) -> None:
    stored = kept.store(_primum(_files()))

    changed = kept.apply(SHOP, stored.kept.revision, _rename("Window"))

    assert changed.kept.name == "Window"
    assert changed.kept.revision != stored.kept.revision
    assert open_projects(tmp_path).get(SHOP) == changed


def test_an_operation_on_a_revision_that_is_no_longer_the_one_is_refused(kept: Projects) -> None:
    seen = kept.store(_primum(_files())).kept.revision
    now = kept.apply(SHOP, seen, _rename("Window"))

    with pytest.raises(PrimumError) as late:
        kept.apply(SHOP, seen, _rename("Attic"))

    assert late.value.code is ErrorCode.PROJECT_REVISION_STALE
    assert late.value.params == {"revision": now.kept.revision}
    assert kept.get(SHOP) == now


def test_an_operation_core_refuses_changes_nothing_and_says_why(kept: Projects) -> None:
    stored = kept.store(_primum(_files()))

    with pytest.raises(Refused) as refusal:
        kept.apply(SHOP, stored.kept.revision, _limit(-1))

    assert refusal.value.code is ErrorCode.PROJECT_OPERATION_REFUSED
    assert _codes(refusal) == [CoreErrorCode.VARIABLE_LIMITS_INVALID]
    assert kept.get(SHOP) == stored


def test_an_operation_that_changes_nothing_writes_nothing(kept: Projects, tmp_path: Path) -> None:
    stored = kept.store(_primum(_files()))
    file = tmp_path / DIRECTORY / (str(SHOP) + SUFFIX)
    written = file.stat().st_mtime_ns

    same = kept.apply(SHOP, stored.kept.revision, _rename("Shop"))

    assert same == stored
    assert file.stat().st_mtime_ns == written


def test_an_operation_may_leave_the_project_with_the_problems_it_had(kept: Projects) -> None:
    files = _with_a_problem()
    stored = kept.store(_primum(files))

    changed = kept.apply(SHOP, stored.kept.revision, _limit(20))

    assert not changed.valid
    assert changed.problems == stored.problems


def test_operations_on_files_change_which_files_the_project_kept_has(
    kept: Projects, tmp_path: Path
) -> None:
    stored = kept.store(_primum(_files()))
    create = {"op": "create_file", "id": make_id(70), "path": "night/close.sec", "name": "Close"}
    move = {"op": "move_file", "file": make_id(70), "path": "scenes/close.sec"}

    created = kept.apply(SHOP, stored.kept.revision, create)
    moved = kept.apply(SHOP, created.kept.revision, move)
    deleted = kept.apply(SHOP, moved.kept.revision, {"op": "delete_file", "file": make_id(70)})

    assert set(created.files) - set(stored.files) == {PurePosixPath("night/close.sec")}
    assert set(moved.files) - set(stored.files) == {PurePosixPath("scenes/close.sec")}
    assert open_projects(tmp_path).get(SHOP) == deleted
    assert deleted.files == stored.files
    assert deleted.kept.revision == stored.kept.revision


def test_operations_on_a_folder_change_every_file_of_it_in_one_revision(kept: Projects) -> None:
    stored = kept.store(_primum(_files()))
    create = {"op": "create_file", "id": make_id(70), "path": "night/close.sec", "name": "Close"}
    created = kept.apply(SHOP, stored.kept.revision, create)

    moved = kept.apply(SHOP, created.kept.revision, _folder("move_folder", path="late/shows"))
    deleted = kept.apply(SHOP, moved.kept.revision, _folder("delete_folder", folder="late"))

    assert set(moved.files) - set(stored.files) == {PurePosixPath("late/shows/close.sec")}
    assert deleted.files == stored.files


def _folder(op: str, folder: str = "night", **fields: str) -> dict[str, object]:
    return {"op": op, "folder": folder, **fields}


def test_operations_on_variables_and_constants_change_what_a_vars_file_lists(
    kept: Projects, tmp_path: Path
) -> None:
    stored = kept.store(_primum(_files()))
    variable = {"op": "create_variable", "file": make_id(60), "id": make_id(70)}
    constant = {"op": "create_constant", "file": make_id(60), "id": make_id(71)}

    one = kept.apply(
        SHOP, stored.kept.revision, {**variable, "name": "mode", "type": "text", "initial": "day"}
    )
    two = kept.apply(
        SHOP, one.kept.revision, {**constant, "name": "limit", "type": "integer", "value": 5}
    )
    renamed = kept.apply(
        SHOP, two.kept.revision, {"op": "set_constant", "constant": make_id(71), "name": "top"}
    )
    less = kept.apply(
        SHOP, renamed.kept.revision, {"op": "delete_constant", "constant": make_id(71)}
    )
    back = kept.apply(SHOP, less.kept.revision, {"op": "delete_variable", "variable": make_id(70)})

    assert b'"mode"' in one.files[PurePosixPath("shop.vars")]
    assert b'"top"' in renamed.files[PurePosixPath("shop.vars")]
    assert open_projects(tmp_path).get(SHOP) == back
    assert json.loads(back.files[PurePosixPath("shop.vars")]) == json.loads(
        stored.files[PurePosixPath("shop.vars")]
    )


def test_operations_on_boards_and_elements_change_what_a_hardware_file_lists(
    kept: Projects, tmp_path: Path
) -> None:
    stored = kept.store(_primum(_files()))
    relay = {"name": "Relay", "board": make_id(3), "type": "digital_output", "pin": 27}
    create = {"op": "create_element", "file": make_id(2), "id": make_id(70), **relay}

    created = kept.apply(SHOP, stored.kept.revision, create)
    moved = kept.apply(
        SHOP, created.kept.revision, {"op": "set_element", "element": make_id(70), "pin": 22}
    )
    back = kept.apply(SHOP, moved.kept.revision, {"op": "delete_element", "element": make_id(70)})

    assert created.valid
    assert b'"pin": 22' in moved.files[PurePosixPath("hardware.hw")]
    assert open_projects(tmp_path).get(SHOP) == back
    assert json.loads(back.files[PurePosixPath("hardware.hw")]) == json.loads(
        stored.files[PurePosixPath("hardware.hw")]
    )


def test_a_file_operation_core_refuses_changes_nothing_and_says_why(kept: Projects) -> None:
    stored = kept.store(_primum(_files()))
    create = {"op": "create_file", "id": make_id(70), "path": "../close.sec", "name": "Close"}

    with pytest.raises(Refused) as refusal:
        kept.apply(SHOP, stored.kept.revision, create)

    assert _codes(refusal) == ["operation.path_unsafe"]
    assert kept.get(SHOP) == stored


# --- what the card may do to them --------------------------------------------------------------


def test_what_a_power_cut_left_half_written_is_dropped_and_the_project_is_the_one_before(
    kept: Projects, tmp_path: Path
) -> None:
    stored = kept.store(_primum(_files()))
    half = tmp_path / DIRECTORY / (str(SHOP) + TEMPORARY_SUFFIX)
    half.write_bytes(_primum(_files("Window"))[:100])

    kept.settle()

    assert not half.exists()
    assert kept.get(SHOP) == stored


def test_a_change_that_cannot_be_written_leaves_the_project_as_it_was(
    kept: Projects, monkeypatch: pytest.MonkeyPatch
) -> None:
    stored = kept.store(_primum(_files()))

    def full(_path: Path, _content: bytes) -> None:
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(projects, "write_whole", full)
    with pytest.raises(PrimumError) as unwritable:
        kept.apply(SHOP, stored.kept.revision, _rename("Window"))

    assert unwritable.value.code is ErrorCode.PROJECT_UNWRITABLE
    assert unwritable.value.params["detail"] == "No space left on device"
    assert kept.get(SHOP) == stored


def test_a_file_that_no_longer_reads_is_unreadable_left_out_of_the_list_and_replaceable(
    kept: Projects, tmp_path: Path
) -> None:
    kept.store(_primum(_files()))
    other = kept.store(_primum(_files("Attic", 7)))
    (tmp_path / DIRECTORY / (str(SHOP) + SUFFIX)).write_bytes(b"worn out")

    with pytest.raises(PrimumError) as unreadable:
        kept.get(SHOP)
    with pytest.raises(PrimumError) as exists:
        kept.store(_primum(_files()))
    replaced = kept.store(_primum(_files()), str(exists.value.params["revision"]))

    assert unreadable.value.code is ErrorCode.PROJECT_UNREADABLE
    assert kept.all() == (other.kept, replaced.kept)


def test_a_file_that_holds_another_project_than_its_name_says_is_not_read(
    kept: Projects, tmp_path: Path
) -> None:
    kept.store(_primum(_files()))
    (tmp_path / DIRECTORY / ("someone" + SUFFIX)).write_bytes(_primum(_files()))
    (tmp_path / DIRECTORY / (make_id(7) + SUFFIX)).write_bytes(_primum(_files()))

    assert [project.id for project in kept.all()] == [SHOP]
    with pytest.raises(PrimumError) as unreadable:
        kept.get(UUID(make_id(7)))
    assert unreadable.value.code is ErrorCode.PROJECT_UNREADABLE


# --- when it was changed -----------------------------------------------------------------------

NOON = datetime(2026, 11, 30, 12, 0, tzinfo=UTC)
LATER = "2026-11-30T13:30:00+00:00"


def test_a_project_is_kept_with_when_it_was_given_and_changed_if_the_time_is_known(
    kept: Projects, tmp_path: Path
) -> None:
    stored = kept.store(_primum(_files()), at=NOON)
    changed = kept.apply(
        SHOP, stored.kept.revision, _rename("Window"), datetime.fromisoformat(LATER)
    )

    assert stored.kept.changed_at == "2026-11-30T12:00:00+00:00"
    assert changed.kept.changed_at == LATER
    assert open_projects(tmp_path).get(SHOP) == changed
    assert [project.changed_at for project in kept.all()] == [LATER]


def test_a_change_at_a_time_the_board_does_not_know_has_no_date(kept: Projects) -> None:
    stored = kept.store(_primum(_files()), at=NOON)

    changed = kept.apply(SHOP, stored.kept.revision, _rename("Window"))

    assert changed.kept.changed_at is None
    assert kept.get(SHOP).kept.changed_at is None


def test_an_operation_that_changes_nothing_leaves_the_date(kept: Projects) -> None:
    stored = kept.store(_primum(_files()), at=NOON)

    same = kept.apply(SHOP, stored.kept.revision, _rename("Shop"), datetime.fromisoformat(LATER))

    assert same.kept.changed_at == "2026-11-30T12:00:00+00:00"


@pytest.mark.parametrize("note", [b"", b"[]", b'{"revision": "sha256:0", "changedAt": "x"}'])
def test_a_note_that_is_not_of_the_project_as_it_is_says_no_date(
    kept: Projects, tmp_path: Path, note: bytes
) -> None:
    """The power went between the project and its note, or the card wore the note out."""
    stored = kept.store(_primum(_files()), at=NOON)
    (tmp_path / DIRECTORY / (str(SHOP) + NOTE_SUFFIX)).write_bytes(note)

    read = kept.get(SHOP)

    assert read.kept.changed_at is None
    assert read.files == stored.files


def test_a_change_whose_date_cannot_be_noted_is_made_all_the_same(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The project was kept and the answer said it was not, so nobody was told of it."""

    def no_room_for_notes(path: Path, content: bytes) -> None:
        if path.suffix == NOTE_SUFFIX:
            raise OSError(28, "No space left on device")
        write_whole(path, content)

    config = parse_config(["--simulate", "--no-pairing", "--data-dir", str(tmp_path)], {})
    with TestClient(create_app(config, wall=lambda: NOON)) as client:
        stored = client.put("/api/projects", content=_primum(_files())).json()
        before = client.get("/api/status").json()["projects"]
        monkeypatch.setattr(projects, "write_whole", no_room_for_notes)
        url = f"/api/projects/{SHOP}/operations"
        asked = {"revision": stored["revision"], "operation": _rename("Window")}
        changed = client.post(url, json=asked)
        read = client.get(f"/api/projects/{SHOP}").json()
        after = client.get("/api/status").json()["projects"]

    assert changed.status_code == 200, changed.text
    assert (changed.json()["name"], changed.json()["changedAt"]) == ("Window", None)
    assert read == changed.json()
    assert after == before + 1


def test_the_api_says_when_a_project_was_changed(tmp_path: Path) -> None:
    config = parse_config(["--simulate", "--no-pairing", "--data-dir", str(tmp_path)], {})
    with TestClient(create_app(config, wall=lambda: NOON)) as client:
        stored = client.put("/api/projects", content=_primum(_files())).json()
        listed = client.get("/api/projects").json()["projects"]

    assert stored["changedAt"] == "2026-11-30T12:00:00+00:00"
    assert [project["changedAt"] for project in listed] == [stored["changedAt"]]


# --- files made to cost ------------------------------------------------------------------------


def _nested(levels: int) -> bytes:
    return b"[" * levels + b"]" * levels


@pytest.mark.parametrize("levels", [200, 600, 100_000])
def test_a_file_nested_past_any_use_is_a_problem_of_the_project_not_a_crash(
    kept: Projects, levels: int
) -> None:
    stored = kept.store(_primum(_files() | {"deep.sec": _nested(levels)}))

    assert CoreErrorCode.FILE_TOO_NESTED in {problem.code for problem in stored.problems}
    assert kept.get(SHOP) == stored
    assert kept.all() == (stored.kept,)


def test_a_project_that_cannot_be_checked_is_not_kept(
    kept: Projects, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(*_arguments: object) -> None:
        raise RecursionError

    monkeypatch.setattr(projects, "load_workspace", broken)
    with pytest.raises(RecursionError):
        kept.store(_primum(_files()))

    monkeypatch.undo()
    assert kept.all() == ()


def test_a_project_that_breaks_the_reading_of_it_does_not_hide_the_others(
    kept: Projects, monkeypatch: pytest.MonkeyPatch
) -> None:
    shop = kept.archive(kept.store(_primum(_files())).kept.id)
    attic = kept.store(_primum(_files("Attic", 7)))

    def broken(content: bytes, max_bytes: int) -> object:
        if content == shop:
            raise RecursionError
        return read_archive(content, max_bytes)

    monkeypatch.setattr(projects, "read_archive", broken)

    assert kept.all() == (attic.kept,)


def test_an_operation_nested_past_any_use_is_refused_as_any_other(kept: Projects) -> None:
    stored = kept.store(_primum(_files()))
    name: object = "Window"
    for _ in range(600):
        name = [name]

    with pytest.raises(Refused) as refusal:
        kept.apply(SHOP, stored.kept.revision, {"op": "set_project", "name": name})

    assert _codes(refusal) == [CoreErrorCode.OPERATION_TOO_NESTED]


def test_a_small_file_that_unpacks_to_more_than_the_board_takes_is_refused(
    kept: Projects,
) -> None:
    packed = BytesIO()
    with zipfile.ZipFile(packed, "w", zipfile.ZIP_DEFLATED) as archive:
        for path, content in _files().items():
            archive.writestr(path, content)
        archive.writestr("zeros.bin", b"\x00" * (MAX_UNPACKED_BYTES + 1))
    assert len(packed.getvalue()) < 64 * 1024

    with pytest.raises(Refused) as refusal:
        kept.store(packed.getvalue())

    assert _codes(refusal) == [CoreErrorCode.ARCHIVE_TOO_LARGE]
    assert refusal.value.issues[0].params == {"max_mb": MAX_UNPACKED_BYTES // (1024 * 1024)}
    assert kept.all() == ()


def test_an_operation_that_would_make_the_project_larger_than_is_read_is_refused(
    kept: Projects,
) -> None:
    """It was written, and then could not be read again: gone, with no way to delete it."""
    files = _files()
    room = MAX_UNPACKED_BYTES - sum(len(content) for content in files.values())
    stored = kept.store(_primum(files | {"notes.txt": b"a" * (room - 100)}))

    with pytest.raises(Refused) as refusal:
        kept.apply(SHOP, stored.kept.revision, {"op": "set_project", "description": "d" * 2000})

    assert refusal.value.code is ErrorCode.PROJECT_OPERATION_REFUSED
    assert _codes(refusal) == [CoreErrorCode.ARCHIVE_TOO_LARGE]
    assert kept.get(SHOP) == stored
    assert kept.all() == (stored.kept,)


def test_whatever_an_operation_leaves_kept_reads_back(kept: Projects) -> None:
    files = _files()
    room = MAX_UNPACKED_BYTES - sum(len(content) for content in files.values())
    stored = kept.store(_primum(files | {"notes.txt": b"a" * (room - 100)}))

    changed = kept.apply(SHOP, stored.kept.revision, {"op": "set_project", "description": "d"})

    assert kept.get(SHOP) == changed


def test_a_change_made_on_another_revision_is_told_so_without_checking_the_project(
    kept: Projects, monkeypatch: pytest.MonkeyPatch
) -> None:
    kept.store(_primum(_files()))
    checks: list[object] = []

    def check(*arguments: object) -> None:
        checks.append(arguments)

    monkeypatch.setattr(projects, "load_workspace", check)

    with pytest.raises(PrimumError) as late:
        kept.apply(SHOP, "sha256:" + "0" * 64, _rename("Window"))

    assert late.value.code is ErrorCode.PROJECT_REVISION_STALE
    assert checks == []


def test_changes_from_several_threads_are_made_one_at_a_time(kept: Projects) -> None:
    """The store itself keeps them apart: every one saw the same revision, so one is made."""
    seen = kept.store(_primum(_files())).kept.revision
    together = threading.Barrier(4)

    def ask(maximum: int) -> str:
        together.wait()
        try:
            kept.apply(SHOP, seen, _limit(maximum))
        except PrimumError as refused:
            return refused.code.value
        return "made"

    with ThreadPoolExecutor(4) as pool:
        answers = sorted(pool.map(ask, (20, 30, 40, 50)))

    assert answers == ["made"] + ["project.revision_stale"] * 3


# --- over the API ------------------------------------------------------------------------------


@contextmanager
def _service(data_dir: Path, *options: str) -> Generator[TestClient]:
    config = parse_config(["--simulate", "--no-pairing", "--data-dir", str(data_dir), *options], {})
    with TestClient(create_app(config)) as client:
        yield client


def test_a_project_is_given_listed_read_and_taken_back(tmp_path: Path) -> None:
    with _service(tmp_path) as client:
        empty = client.get("/api/projects").json()
        stored = client.put("/api/projects", content=_primum(_files()))
        listed = client.get("/api/projects").json()
        read = client.get(f"/api/projects/{SHOP}")
        archive = client.get(f"/api/projects/{SHOP}/archive")

    assert empty == {"projects": []}
    assert stored.status_code == 200, stored.text
    body = stored.json()
    kept = {"id": str(SHOP), "name": "Shop", "revision": body["revision"], "changedAt": None}
    assert listed == {"projects": [kept]}
    assert read.json() == body
    assert body["valid"] is True
    assert [(item["code"], item["severity"]) for item in body["problems"]] == [
        ("name.unused", "warning")
    ]
    texts = {file["path"]: file["text"] for file in body["files"]}
    assert texts == {path: content.decode() for path, content in _files().items()}
    assert archive.content == _primum(_files())
    assert archive.headers["content-type"] == "application/zip"
    assert archive.headers["content-disposition"] == f'attachment; filename="{SHOP}.primum"'


def test_giving_a_project_changes_nothing_that_runs(tmp_path: Path) -> None:
    with _service(tmp_path) as client:
        before = client.get("/api/status").json() | {"revision": None, "projects": None}
        client.put("/api/projects", content=_primum(_files()))
        after = client.get("/api/status").json() | {"revision": None, "projects": None}
        packages = client.get("/api/package").json()

    assert after == before
    assert (packages["running"], packages["staged"]) == (None, None)


def test_the_problems_of_a_project_say_where_they_are(tmp_path: Path) -> None:
    files = _with_a_problem()
    with _service(tmp_path) as client:
        body = client.put("/api/projects", content=_primum(files)).json()

    assert body["valid"] is False
    problem = next(item for item in body["problems"] if item["code"] == "ref.unknown")
    assert (problem["severity"], problem["path"]) == ("error", "on.sec")
    assert (problem["pointer"], problem["fileId"]) == ("/tracks/0/element", make_id(30))


def test_a_refusal_answers_with_the_issues_of_core(tmp_path: Path) -> None:
    with _service(tmp_path) as client:
        no_project = client.put("/api/projects", content=b"not a zip")
        revision = client.put("/api/projects", content=_primum(_files())).json()["revision"]
        asked = {"revision": revision, "operation": {**_limit(-1), "color": "red"}}
        refused = client.post(f"/api/projects/{SHOP}/operations", json=asked)
        after = client.get(f"/api/projects/{SHOP}").json()

    assert no_project.status_code == 422
    assert no_project.json() == {
        "code": "project.archive_refused",
        "params": {},
        "issues": [
            {
                "code": "archive.unreadable",
                "params": {},
                "severity": "error",
                "path": None,
                "pointer": None,
                "fileId": None,
            }
        ],
    }
    assert refused.status_code == 422
    assert refused.json()["code"] == "project.operation_refused"
    assert [issue["code"] for issue in refused.json()["issues"]] == ["schema.unknown_field"]
    assert after["revision"] == revision


def test_an_operation_answers_with_the_project_after_it(tmp_path: Path) -> None:
    with _service(tmp_path) as client:
        revision = client.put("/api/projects", content=_primum(_files())).json()["revision"]
        asked = {"revision": revision, "operation": _limit(20)}
        changed = client.post(f"/api/projects/{SHOP}/operations", json=asked)
        read = client.get(f"/api/projects/{SHOP}").json()

    assert changed.status_code == 200, changed.text
    assert changed.json() == read
    assert read["revision"] != revision
    variables = next(file["text"] for file in read["files"] if file["path"] == "shop.vars")
    assert json.loads(variables)["variables"][0]["max"] == 20


def test_of_two_devices_that_change_what_they_both_saw_the_late_one_is_told(
    tmp_path: Path,
) -> None:
    with _service(tmp_path) as client:
        seen = client.put("/api/projects", content=_primum(_files())).json()["revision"]
        url = f"/api/projects/{SHOP}/operations"
        first = client.post(url, json={"revision": seen, "operation": _limit(20)})
        late = client.post(url, json={"revision": seen, "operation": _limit(30)})
        again = client.post(
            url, json={"revision": late.json()["params"]["revision"], "operation": _limit(30)}
        )

    assert late.status_code == 409
    assert late.json() == {
        "code": "project.revision_stale",
        "params": {"revision": first.json()["revision"]},
    }
    assert again.status_code == 200


def test_changes_asked_at_the_same_time_are_made_one_at_a_time(tmp_path: Path) -> None:
    """Every one was made on the revision they all saw: one is applied, the others are told."""
    with _service(tmp_path) as client:
        seen = client.put("/api/projects", content=_primum(_files())).json()["revision"]
        together = threading.Barrier(4)

        def ask(maximum: int) -> int:
            together.wait()
            asked = {"revision": seen, "operation": _limit(maximum)}
            return client.post(f"/api/projects/{SHOP}/operations", json=asked).status_code

        with ThreadPoolExecutor(4) as pool:
            answers = sorted(pool.map(ask, (20, 30, 40, 50)))
        read = client.get(f"/api/projects/{SHOP}").json()

    assert answers == [200, 409, 409, 409]
    assert read["valid"] is True


def test_replacing_a_project_takes_the_revision_it_has(tmp_path: Path) -> None:
    with _service(tmp_path) as client:
        first = client.put("/api/projects", content=_primum(_files("First"))).json()
        unseen = client.put("/api/projects", content=_primum(_files("Second")))
        replaced = client.put(
            "/api/projects",
            content=_primum(_files("Second")),
            params={"replace": first["revision"]},
        )

    assert unseen.status_code == 409
    assert unseen.json() == {
        "code": "project.exists",
        "params": {"id": str(SHOP), "revision": first["revision"]},
    }
    assert replaced.status_code == 200
    assert replaced.json()["name"] == "Second"


def test_a_large_file_of_a_project_is_told_by_its_size_and_not_sent(tmp_path: Path) -> None:
    large, sound = b"{" + b" " * MAX_TEXT_BYTES + b"}", b"\xff\xfe"
    files = _files() | {"notes.txt": large, "chime.wav": sound}
    with _service(tmp_path) as client:
        body = client.put("/api/projects", content=_primum(files)).json()

    told = {file["path"]: (file["bytes"], file["text"]) for file in body["files"]}
    assert told["notes.txt"] == (len(large), None)
    assert told["chime.wav"] == (2, None)
    assert told["project.json"] == (len(files["project.json"]), files["project.json"].decode())


def test_what_is_asked_wrong_has_its_own_code(tmp_path: Path) -> None:
    with _service(tmp_path) as client:
        unknown = client.get(f"/api/projects/{SHOP}")
        no_id = client.get("/api/projects/shop")
        no_revision = client.post(f"/api/projects/{SHOP}/operations", json={"operation": {}})
        large = client.put("/api/projects", content=b"\x00" * (MAX_BYTES + 1))

    assert (unknown.status_code, unknown.json()["code"]) == (404, "project.unknown")
    assert (no_id.status_code, no_id.json()["code"]) == (422, "request.invalid")
    assert (no_revision.status_code, no_revision.json()["code"]) == (422, "request.invalid")
    assert (large.status_code, large.json()["code"]) == (413, "project.too_large")


def test_whoever_listens_to_the_state_is_told_that_the_projects_changed(tmp_path: Path) -> None:
    with _service(tmp_path) as client, client.websocket_connect("/api/ws") as listening:
        first = listening.receive_json()["projects"]
        stored = client.put("/api/projects", content=_primum(_files())).json()
        after_storing = listening.receive_json()["projects"]
        url = f"/api/projects/{SHOP}/operations"
        client.post(url, json={"revision": stored["revision"], "operation": _rename("Window")})
        after_changing = listening.receive_json()["projects"]

    assert len({first, after_storing, after_changing}) == 3


def test_what_changes_no_project_does_not_say_the_projects_changed(tmp_path: Path) -> None:
    with _service(tmp_path) as client:
        stored = client.put("/api/projects", content=_primum(_files())).json()
        before = client.get("/api/status").json()["projects"]
        url = f"/api/projects/{SHOP}/operations"
        client.post(url, json={"revision": stored["revision"], "operation": _rename("Shop")})
        client.post(url, json={"revision": stored["revision"], "operation": _limit(-1)})
        client.put("/api/projects", content=_primum(_files("Other")))
        client.get(f"/api/projects/{SHOP}")
        after = client.get("/api/status").json()["projects"]

    assert after == before


def _deep(levels: int) -> bytes:
    return b'{"revision": "", "operation": ' + b"[" * levels + b"]" * levels + b"}"


def test_the_body_of_an_operation_is_cut_at_what_a_request_may_be(tmp_path: Path) -> None:
    """It was read and parsed whole, on the event loop: 60 MB took 0.9 s and 171 MB."""
    large = b'{"revision": "", "operation": {"op": "set_project", "name": "%s"}}'
    with _service(tmp_path) as client:
        client.put("/api/projects", content=_primum(_files()))
        url, json_body = f"/api/projects/{SHOP}/operations", {"content-type": "application/json"}
        over = client.post(url, content=large % (b"a" * MAX_JSON_BYTES), headers=json_body)
        nested = client.post(url, content=_deep(20_000), headers=json_body)

    assert (over.status_code, over.json()) == (
        413,
        {"code": "request.too_large", "params": {"max_bytes": MAX_JSON_BYTES}},
    )
    assert (nested.status_code, nested.json()["code"]) == (422, "request.invalid")


def test_every_json_body_has_the_limit_and_a_file_given_has_its_own(tmp_path: Path) -> None:
    large = b'{"code": "%s"}' % (b"1" * MAX_JSON_BYTES)
    with _service(tmp_path) as client:
        pairing = client.post(
            "/api/pairing", content=large, headers={"content-type": "application/json"}
        )
        project = client.put("/api/projects", content=_zip(_files() | {"n.txt": b"\x00" * 10**6}))
        without_length = client.put("/api/variables/x", content=iter([large[:10], large[10:]]))

    assert (pairing.status_code, pairing.json()["code"]) == (413, "request.too_large")
    assert project.status_code == 200
    assert (without_length.status_code, without_length.json()["code"]) == (
        413,
        "request.too_large",
    )


def test_an_answer_never_says_where_the_board_keeps_its_files(tmp_path: Path) -> None:
    with _service(tmp_path) as client:
        client.put("/api/projects", content=_primum(_files()))
        (tmp_path / DIRECTORY / (str(SHOP) + SUFFIX)).write_bytes(b"worn out")
        unreadable = client.get(f"/api/projects/{SHOP}")

    assert unreadable.status_code == 500
    assert unreadable.json()["code"] == "project.unreadable"
    assert str(tmp_path) not in unreadable.text


def test_the_projects_stay_across_a_restart_and_with_a_fixed_package(tmp_path: Path) -> None:
    with _service(tmp_path) as client:
        stored = client.put("/api/projects", content=_primum(_files())).json()
    with _service(tmp_path, "--pin", "17") as client:
        read = client.get(f"/api/projects/{SHOP}").json()

    assert read == stored


def test_a_sequence_of_a_project_is_previewed_and_nothing_changes(tmp_path: Path) -> None:
    blink: dict[str, object] = {"atMs": 1000, "durationMs": 500, "action": "on"}
    files = _files() | {"blink.sec": make_sequence(40, "Blink", 4, blink)}
    with _service(tmp_path) as client:
        revision = client.put("/api/projects", content=_primum(files)).json()["revision"]
        blinked = client.get(f"/api/projects/{SHOP}/sequences/{make_id(40)}/preview")
        held = client.get(f"/api/projects/{SHOP}/sequences/{make_id(30)}/preview")
        after = client.get(f"/api/projects/{SHOP}").json()

    assert blinked.status_code == 200, blinked.text
    rest = {"startMs": 0, "endMs": 1000, "startLevel": 0, "endLevel": 0, "clip": None}
    on = {"startMs": 1000, "endMs": 1500, "startLevel": 100, "endLevel": 100, "clip": make_id(41)}
    assert blinked.json() == {
        "sequence": make_id(40),
        "revision": revision,
        "durationMs": 1500,
        "holds": False,
        "elements": [{"element": make_id(4), "restLevel": 0, "segments": [rest, on]}],
        "variables": [],
    }
    stays = {"startMs": 0, "endMs": None, "startLevel": 100, "endLevel": 100, "clip": make_id(31)}
    assert (held.json()["holds"], held.json()["elements"][0]["segments"]) == (True, [stays])
    assert after["revision"] == revision


def test_a_project_read_says_the_names_each_sequence_may_take_even_with_errors(
    tmp_path: Path,
) -> None:
    with _service(tmp_path) as client:
        read = client.put("/api/projects", content=_primum(_with_a_problem())).json()

    assert read["valid"] is False
    visits = {"name": "visits", "kind": "variable", "type": "integer"}
    assert read["names"] == [{"sequence": make_id(30), "names": [visits]}]


def test_a_project_read_says_the_names_a_file_of_each_folder_sees(tmp_path: Path) -> None:
    inner = {"id": make_id(81), "name": "inner", "type": "boolean", "initial": False}
    files = _files() | {
        "night/night.vars": make_file("variables", 80, constants=[], variables=[inner]),
    }
    with _service(tmp_path) as client:
        read = client.put("/api/projects", content=_primum(files)).json()

    visits = {"name": "visits", "kind": "variable", "type": "integer"}
    hidden = {"name": "inner", "kind": "variable", "type": "boolean"}
    assert read["seen"] == [
        {"folder": "", "names": [visits]},
        {"folder": "night", "names": [hidden, visits]},
    ]


def test_a_project_with_errors_has_no_preview_and_says_which(tmp_path: Path) -> None:
    with _service(tmp_path) as client:
        client.put("/api/projects", content=_primum(_with_a_problem()))
        refused = client.get(f"/api/projects/{SHOP}/sequences/{make_id(30)}/preview")

    assert refused.status_code == 422
    assert refused.json()["code"] == "project.preview_refused"
    assert [(issue["code"], issue["severity"]) for issue in refused.json()["issues"]] == [
        ("ref.unknown", "error")
    ]


def test_what_is_no_sequence_of_the_project_has_no_preview(tmp_path: Path) -> None:
    with _service(tmp_path) as client:
        client.put("/api/projects", content=_primum(_files()))
        no_sequence = client.get(f"/api/projects/{SHOP}/sequences/{make_id(4)}/preview")
        no_project = client.get(f"/api/projects/{make_id(9)}/sequences/{make_id(30)}/preview")
        no_id = client.get(f"/api/projects/{SHOP}/sequences/on/preview")

    assert (no_sequence.status_code, no_sequence.json()["code"]) == (422, "project.preview_refused")
    assert [issue["code"] for issue in no_sequence.json()["issues"]] == ["preview.unknown_sequence"]
    assert (no_project.status_code, no_project.json()["code"]) == (404, "project.unknown")
    assert no_id.status_code == 422


# --- the package of a project ----------------------------------------------------------------


def _build(client: TestClient, revision: str) -> dict[str, Any]:
    built = client.post(f"/api/projects/{SHOP}/package", json={"revision": revision})
    assert built.status_code == 200, built.text
    packages: dict[str, Any] = built.json()
    return packages


def test_the_package_of_a_project_is_built_and_stored_and_nothing_runs(tmp_path: Path) -> None:
    with _service(tmp_path) as client:
        revision = client.put("/api/projects", content=_primum(_files())).json()["revision"]
        packages = _build(client, revision)
        state = client.get("/api/status").json()

    staged = packages["staged"]
    assert (staged["project"], staged["projectId"], staged["revision"]) == (
        "Shop",
        str(SHOP),
        revision,
    )
    assert (packages["active"], packages["running"]) == (None, None)
    assert (state["package"], state["outputs"]) == (None, [])


def test_the_package_built_is_the_one_primum_build_writes_and_runs_when_activated(
    tmp_path: Path,
) -> None:
    with _service(tmp_path) as client:
        revision = client.put("/api/projects", content=_primum(_files())).json()["revision"]
        staged = _build(client, revision)["staged"]
        activated = client.post("/api/package/activate", json={"hash": staged["hash"]})
        client.post(f"/api/sequences/{make_id(30)}/start")
        outputs = client.get("/api/status").json()["outputs"]

    assert staged["hash"] == compiled(_files())["hash"]
    running = activated.json()["running"]
    assert (running["projectId"], running["revision"]) == (str(SHOP), revision)
    assert [(output["name"], output["on"]) for output in outputs] == [("LED", True)]


def test_a_project_with_errors_is_not_built_and_says_which(tmp_path: Path) -> None:
    with _service(tmp_path) as client:
        stored = client.put("/api/projects", content=_primum(_with_a_problem())).json()
        refused = client.post(
            f"/api/projects/{SHOP}/package", json={"revision": stored["revision"]}
        )
        packages = client.get("/api/package").json()

    assert (refused.status_code, refused.json()["code"]) == (422, "project.build_refused")
    assert [(issue["code"], issue["severity"]) for issue in refused.json()["issues"]] == [
        ("ref.unknown", "error")
    ]
    assert packages["staged"] is None


def test_a_project_with_no_board_is_not_built(tmp_path: Path) -> None:
    files = {p: content for p, content in _files().items() if p not in ("hardware.hw", "on.sec")}
    with _service(tmp_path) as client:
        stored = client.put("/api/projects", content=_primum(files)).json()
        refused = client.post(
            f"/api/projects/{SHOP}/package", json={"revision": stored["revision"]}
        )

    assert (refused.status_code, refused.json()["code"]) == (422, "project.build_refused")
    assert "package.no_board" in [issue["code"] for issue in refused.json()["issues"]]


def test_a_package_is_not_built_of_a_project_that_changed_since_it_was_seen(
    tmp_path: Path,
) -> None:
    with _service(tmp_path) as client:
        seen = client.put("/api/projects", content=_primum(_files())).json()["revision"]
        operation = {"revision": seen, "operation": _rename("Shop window")}
        now = client.post(f"/api/projects/{SHOP}/operations", json=operation).json()["revision"]
        stale = client.post(f"/api/projects/{SHOP}/package", json={"revision": seen})
        unknown = client.post(f"/api/projects/{make_id(9)}/package", json={"revision": seen})
        packages = client.get("/api/package").json()

    assert (stale.status_code, stale.json()["code"]) == (409, "project.revision_stale")
    assert stale.json()["params"] == {"revision": now}
    assert (unknown.status_code, unknown.json()["code"]) == (404, "project.unknown")
    assert packages["staged"] is None


def test_built_again_after_a_change_that_leaves_the_package_as_it_was_it_says_the_new_revision(
    tmp_path: Path,
) -> None:
    move = {"op": "move_file", "file": make_id(30), "path": "scenes/on.sec"}
    with _service(tmp_path) as client:
        first = client.put("/api/projects", content=_primum(_files())).json()["revision"]
        built = _build(client, first)["staged"]
        client.post("/api/package/activate", json={"hash": built["hash"]})
        moved = client.post(
            f"/api/projects/{SHOP}/operations", json={"revision": first, "operation": move}
        ).json()["revision"]
        before = client.get("/api/package").json()["running"]
        after = _build(client, moved)["running"]

    assert moved != first
    assert (before["hash"], before["revision"]) == (built["hash"], first)
    assert (after["hash"], after["revision"]) == (built["hash"], moved)


def test_a_service_told_what_to_drive_builds_no_package(tmp_path: Path) -> None:
    with _service(tmp_path, "--pin", "17") as client:
        revision = client.put("/api/projects", content=_primum(_files())).json()["revision"]
        refused = client.post(f"/api/projects/{SHOP}/package", json={"revision": revision})

    assert (refused.status_code, refused.json()["code"]) == (409, "package.fixed")
