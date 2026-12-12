"""The operations on a folder of a project: all of its files moved, or taken away, at once."""

from pathlib import PurePosixPath

import pytest

from primum_core.errors import CoreErrorCode
from primum_core.operations import apply_operation
from project_builder import Ids, Project

type Files = dict[PurePosixPath, bytes]
type Found = list[tuple[CoreErrorCode, dict[str, object]]]

OPEN, CLOSE, NIGHT, VARS, TOP = range(11, 16)
DEEPEST = 16


@pytest.fixture
def shop(project: Project, ids: Ids) -> Project:
    """Two sequences and the variables of a folder, one of them a folder further in, a file
    that is no project file next to them, and a sequence outside."""
    project.add("scenes/open.sec", "sequence", ids(OPEN), name="Open", tracks=[])
    project.add("scenes/close.sec", "sequence", ids(CLOSE), name="Close", tracks=[])
    project.add("scenes/night/late.sec", "sequence", ids(NIGHT), name="Late", tracks=[])
    project.add("scenes/variables.vars", "variables", ids(VARS), constants=[], variables=[])
    project.add("top.sec", "sequence", ids(TOP), name="Top", tracks=[])
    project.files[PurePosixPath("scenes/bell.wav")] = b"RIFF"
    return project


def _applied(shop: Project, operation: object) -> Files:
    result = apply_operation(shop.files, operation)
    assert result.value is not None, result.issues
    assert result.issues == ()
    return dict(result.value)


def _refused(shop: Project, operation: object) -> Found:
    result = apply_operation(shop.files, operation)
    assert result.value is None
    assert all(issue.location is None for issue in result.issues)
    return [(issue.code, dict(issue.params)) for issue in result.issues]


def _move(folder: str, path: str) -> dict[str, object]:
    return {"op": "move_folder", "folder": folder, "path": path}


def _paths(files: Files) -> set[str]:
    return {path.as_posix() for path in files}


def _inside(files: Files, folder: str) -> set[str]:
    return {path for path in _paths(files) if path.startswith(folder + "/")}


def test_move_folder_puts_every_file_of_it_as_deep_as_it_was_and_leaves_the_rest(
    shop: Project,
) -> None:
    before = dict(shop.files)

    files = _applied(shop, _move("scenes", "shows/2026"))

    assert _inside(files, "shows/2026") == {
        "shows/2026/open.sec",
        "shows/2026/close.sec",
        "shows/2026/night/late.sec",
        "shows/2026/variables.vars",
        "shows/2026/bell.wav",
    }
    assert _inside(files, "scenes") == set()
    assert files[PurePosixPath("shows/2026/bell.wav")] is before[PurePosixPath("scenes/bell.wav")]
    assert files[PurePosixPath("top.sec")] is before[PurePosixPath("top.sec")]
    assert len(files) == len(before)


def test_move_folder_of_a_folder_inside_another_takes_only_what_is_in_it(shop: Project) -> None:
    files = _applied(shop, _move("scenes/night", "night"))

    assert "night/late.sec" in _paths(files)
    assert "scenes/open.sec" in _paths(files)


def test_move_folder_inside_itself_is_taken(shop: Project) -> None:
    files = _applied(shop, _move("scenes", "scenes/old"))

    assert _inside(files, "scenes") == _inside(files, "scenes/old")
    assert "scenes/old/night/late.sec" in _paths(files)


def test_move_folder_to_where_it_is_changes_nothing(shop: Project) -> None:
    assert _applied(shop, _move("scenes", "scenes")) == shop.files


def test_a_folder_is_named_as_a_disk_tells_it_and_its_capitals_can_be_changed(
    shop: Project,
) -> None:
    files = _applied(shop, _move("SCENES", "Scenes"))

    assert "Scenes/night/late.sec" in _paths(files)
    assert _inside(files, "scenes") == set()


def test_move_folder_into_a_folder_there_is_joins_it_under_the_name_it_has(
    shop: Project, ids: Ids
) -> None:
    shop.add("Shows/Late/x.sec", "sequence", ids(60), name="X", tracks=[])

    files = _applied(shop, _move("scenes/night", "shows/late"))

    assert _inside(files, "Shows/Late") == {"Shows/Late/x.sec", "Shows/Late/late.sec"}
    assert _inside(files, "shows") == set()


def test_move_folder_joins_the_folders_inside_the_one_it_goes_to_under_the_names_they_have(
    shop: Project, ids: Ids
) -> None:
    shop.add("Shows/Night/Deep/y.sec", "sequence", ids(60), name="Y", tracks=[])
    shop.add("scenes/NIGHT/deep/z.sec", "sequence", ids(61), name="Z", tracks=[])
    shop.add("scenes/NIGHT/New/w.sec", "sequence", ids(62), name="W", tracks=[])

    files = _applied(shop, _move("scenes", "shows"))

    assert _inside(files, "Shows/Night") == {
        "Shows/Night/Deep/y.sec",
        "Shows/Night/Deep/z.sec",
        "Shows/Night/late.sec",
        "Shows/Night/New/w.sec",
    }
    assert {path.split("/")[0] for path in _paths(files) if "/" in path} == {"Shows"}


def test_move_folder_where_one_of_its_files_would_land_on_another_moves_nothing(
    shop: Project, ids: Ids
) -> None:
    shop.add("Shows/Variables.vars", "variables", ids(60), constants=[], variables=[])
    before = dict(shop.files)

    assert _refused(shop, _move("scenes", "shows")) == [
        (CoreErrorCode.OPERATION_PATH_TAKEN, {"path": "Shows/variables.vars"})
    ]
    assert shop.files == before


def test_move_folder_onto_a_file_is_refused(shop: Project) -> None:
    assert _refused(shop, _move("scenes/night", "top.sec")) == [
        (CoreErrorCode.OPERATION_PATH_TAKEN, {"path": "top.sec/late.sec"})
    ]


@pytest.mark.parametrize("path", ["a//b", ".hidden", "a/..", "con", "night.", "a​b", "a:b"])
def test_move_folder_to_a_path_no_system_or_no_project_could_hold_is_refused(
    shop: Project, path: str
) -> None:
    assert _refused(shop, _move("scenes", path)) == [
        (CoreErrorCode.OPERATION_PATH_UNSAFE, {"path": path})
    ]


def test_move_folder_deeper_than_a_file_may_be_is_refused_and_as_deep_is_taken(
    shop: Project,
) -> None:
    # `late.sec` is one folder inside the folder moved.
    fits = "/".join(f"f{level}" for level in range(DEEPEST - 1))
    too_deep = f"{fits}/more"

    assert f"{fits}/night/late.sec" in _paths(_applied(shop, _move("scenes", fits)))
    assert _refused(shop, _move("scenes", too_deep)) == [
        (CoreErrorCode.OPERATION_PATH_UNSAFE, {"path": f"{too_deep}/night/late.sec"})
    ]


@pytest.mark.parametrize("folder", ["nowhere", "scenes/open.sec", "scen", ".", "scenes/"])
def test_a_folder_no_file_is_inside_is_not_one(shop: Project, folder: str) -> None:
    unknown = [(CoreErrorCode.OPERATION_UNKNOWN_FOLDER, {"folder": folder})]

    assert _refused(shop, _move(folder, "x")) == unknown
    assert _refused(shop, {"op": "delete_folder", "folder": folder}) == unknown


def test_delete_folder_takes_every_file_of_it_away_and_leaves_the_rest(shop: Project) -> None:
    files = _applied(shop, {"op": "delete_folder", "folder": "Scenes"})

    assert _paths(files) == {"project.json", "hardware.hw", "top.sec"}


@pytest.mark.parametrize(
    ("operation", "field"),
    [
        ({"op": "move_folder", "folder": "scenes"}, "path"),
        ({"op": "move_folder", "path": "x"}, "folder"),
        ({"op": "delete_folder"}, "folder"),
    ],
)
def test_a_folder_operation_without_what_it_needs_is_refused(
    shop: Project, operation: dict[str, object], field: str
) -> None:
    assert _refused(shop, operation) == [(CoreErrorCode.SCHEMA_MISSING_FIELD, {"field": field})]


def test_a_folder_operation_with_a_field_of_another_is_refused(shop: Project) -> None:
    operation = {"op": "delete_folder", "folder": "scenes", "path": "x"}

    assert _refused(shop, operation) == [(CoreErrorCode.SCHEMA_UNEXPECTED_FIELD, {"field": "path"})]
