"""The operations on the files of a project: one created, moved or taken away."""

import json
import unicodedata
from pathlib import PurePosixPath

import pytest

from primum_core import paths
from primum_core.errors import CoreErrorCode, Issue, Severity
from primum_core.formats import PROJECT_FILE_FORMATS, read_project_file
from primum_core.generated.schemas import SCHEMAS
from primum_core.json_values import as_object
from primum_core.operations import apply_operation
from project_builder import Ids, Project

type Files = dict[PurePosixPath, bytes]
type Found = list[tuple[CoreErrorCode, dict[str, object]]]

HARDWARE = PurePosixPath("hardware.hw")
SCENE = PurePosixPath("scenes/welcome.sec")
VARS = PurePosixPath("shop.vars")
PROJECT_ID, HARDWARE_ID, BOARD, LED, BUTTON, SCENE_ID, VARS_ID, VISITS, AUTO_ID, EVENT_ID = range(
    1, 11
)
NEW = 99


@pytest.fixture
def shop(project: Project, ids: Ids) -> Project:
    """The project of every test here: hardware, a sequence in a folder that an automation
    starts when an event of the phone happens, and a variable."""
    visits = {"id": ids(VISITS), "name": "visits", "type": "integer", "initial": 0}
    return (
        project.add(str(SCENE), "sequence", ids(SCENE_ID), name="Welcome", tracks=[])
        .add(str(VARS), "variables", ids(VARS_ID), constants=[], variables=[visits])
        .add("open.evt", "event", ids(EVENT_ID), name="Open", source="ui")
        .add(
            "welcome.auto",
            "automation",
            ids(AUTO_ID),
            name="Welcome them",
            when=[ids(EVENT_ID)],
            do=[{"action": "start_sequence", "sequence": ids(SCENE_ID)}],
        )
    )


def _applied(shop: Project, operation: object) -> Files:
    result = apply_operation(shop.files, operation)
    assert result.value is not None, result.issues
    assert result.issues == ()
    return dict(result.value)


def _refused(shop: Project, operation: object) -> Found:
    result = apply_operation(shop.files, operation)
    assert result.value is None
    assert all(issue.location is None for issue in result.issues if _is_of_the_asking(issue))
    return [(issue.code, dict(issue.params)) for issue in result.issues]


def _is_of_the_asking(issue: Issue) -> bool:
    return issue.code.value.startswith(("operation.", "schema.", "id."))


def _create(ids: Ids, path: str, **fields: object) -> dict[str, object]:
    return {"op": "create_file", "id": ids(NEW), "path": path, **fields}


def _move(ids: Ids, file: int, path: str) -> dict[str, object]:
    return {"op": "move_file", "file": ids(file), "path": path}


# --- create_file ----------------------------------------------------------------------------


def test_create_file_adds_an_empty_file_written_as_primum_writes_one(
    shop: Project, ids: Ids
) -> None:
    files = _applied(shop, _create(ids, "scenes/night/close.sec", name="Close"))

    assert files[PurePosixPath("scenes/night/close.sec")] == (
        b"{\n"
        b'  "id": "00000000-0000-0000-0000-000000000063",\n'
        b'  "kind": "sequence",\n'
        b'  "schemaVersion": 1,\n'
        b'  "name": "Close",\n'
        b'  "tracks": []\n'
        b"}\n"
    )


@pytest.mark.parametrize(
    ("path", "fields", "kind"),
    [
        ("lights.hw", {}, "hardware"),
        ("lights.hw", {"name": "Lights"}, "hardware"),
        ("night/night.vars", {}, "variables"),
        ("close.sec", {"name": "Close"}, "sequence"),
        ("CLOSE.SEC", {"name": "Close"}, "sequence"),
        ("door.evt", {"name": "Door"}, "event"),
        ("evening.sched", {"name": "Evening"}, "schedule"),
    ],
)
def test_create_file_of_each_kind_gives_a_file_that_reads_and_a_project_as_valid_as_before(
    shop: Project, ids: Ids, path: str, fields: dict[str, object], kind: str
) -> None:
    shop.files = _applied(shop, _create(ids, path, **fields))

    read = read_project_file(PurePosixPath(path), shop.files[PurePosixPath(path)])
    assert read.issues == ()
    assert as_object(json.loads(shop.files[PurePosixPath(path)]))["kind"] == kind
    assert shop.is_valid()


def test_create_file_leaves_the_files_given_alone_and_gives_the_others_back_as_they_were(
    shop: Project, ids: Ids
) -> None:
    given = dict(shop.files)

    files = _applied(shop, _create(ids, "close.sec", name="Close"))

    assert shop.files == given
    assert all(files[path] is content for path, content in given.items())


def test_create_file_of_an_automation_is_refused_since_it_has_no_empty_form(
    shop: Project, ids: Ids
) -> None:
    assert _refused(shop, _create(ids, "close.auto", name="Close")) == [
        (CoreErrorCode.SCHEMA_TOO_FEW_ITEMS, {"field": "when", "min": 1}),
        (CoreErrorCode.SCHEMA_TOO_FEW_ITEMS, {"field": "do", "min": 1}),
    ]


@pytest.mark.parametrize("path", ["close.sec", "door.evt", "evening.sched"])
def test_create_file_without_a_name_for_a_kind_that_has_one_is_refused(
    shop: Project, ids: Ids, path: str
) -> None:
    assert _refused(shop, _create(ids, path)) == [
        (CoreErrorCode.SCHEMA_MISSING_FIELD, {"field": "name"})
    ]


def test_create_file_with_a_name_for_variables_which_have_none_is_refused(
    shop: Project, ids: Ids
) -> None:
    assert _refused(shop, _create(ids, "night.vars", name="Night")) == [
        (CoreErrorCode.SCHEMA_UNEXPECTED_FIELD, {"field": "name"})
    ]


@pytest.mark.parametrize(
    "path",
    ["notes.md", "project.json", "copy/project.json", "show.package.json", "scene", "sec", ".sec"],
)
def test_create_file_at_a_path_that_is_of_no_project_file_is_refused(
    shop: Project, ids: Ids, path: str
) -> None:
    assert _refused(shop, _create(ids, path, name="Close")) == [
        (CoreErrorCode.OPERATION_PATH_NOT_A_PROJECT_FILE, {"path": path})
    ]


UNSAFE = [
    "../close.sec",
    "/close.sec",
    "scenes//close.sec",
    "scenes/./close.sec",
    "scenes\\close.sec",
    "con.sec",
    "scenes/NUL/close.sec",
    "what?.sec",
    "scenes /close.sec",
    " close.sec",
    "scenes/.git/close.sec",
    ".hidden/close.sec",
    "tab\there.sec",
    "/".join(["deep"] * (paths.MAX_FOLDERS + 1)) + "/close.sec",
    "x" * paths.MAX_NAME_BYTES + ".sec",
]


@pytest.mark.parametrize("path", UNSAFE)
def test_create_file_at_a_path_no_system_or_no_project_could_hold_is_refused(
    shop: Project, ids: Ids, path: str
) -> None:
    assert _refused(shop, _create(ids, path, name="Close")) == [
        (CoreErrorCode.OPERATION_PATH_UNSAFE, {"path": path})
    ]


INVISIBLE = {
    "delete": "\u007f",
    "next line": "\u0085",
    "zero width space": "\u200b",
    "zero width joiner": "\u200d",
    "right-to-left override": "\u202e",
    "line separator": "\u2028",
    "byte order mark": "\ufeff",
    "no-break space": "\u00a0",
    "private use": "\ue000",
    "not a character": "\uffff",
    "variation selector": "\ufe0f",
    "variation selector of an ideograph": "\U000e0100",
    "mongolian variation selector": "\u180b",
    "combining grapheme joiner": "\u034f",
    "khmer inherent vowel": "\u17b4",
    "hangul filler": "\u3164",
    "halfwidth hangul filler": "\uffa0",
    "hangul first sound filler": "\u115f",
    "blank braille": "\u2800",
}


@pytest.mark.parametrize("char", INVISIBLE.values(), ids=INVISIBLE.keys())
@pytest.mark.parametrize("place", ["clo{}se.sec", "sce{}nes/close.sec"])
def test_a_name_with_a_character_nobody_sees_is_refused_two_files_would_look_the_same(
    shop: Project, ids: Ids, char: str, place: str
) -> None:
    path = place.format(char)

    assert _refused(shop, _create(ids, path, name="Close")) == [
        (CoreErrorCode.OPERATION_PATH_UNSAFE, {"path": path})
    ]
    assert _refused(shop, _move(ids, SCENE_ID, path)) == [
        (CoreErrorCode.OPERATION_PATH_UNSAFE, {"path": path})
    ]


@pytest.mark.parametrize(
    "name",
    [
        "señal de día.sec",
        "夜.sec",
        "close-2_final (1).sec",
        "été/nuit.sec",
        "cafe\u0301.sec",  # an accent written apart is a mark, and is seen
        "한글.sec",
        "⠓⠊.sec",
    ],
)
def test_a_name_in_any_script_with_spaces_and_signs_inside_is_taken(
    shop: Project, ids: Ids, name: str
) -> None:
    assert PurePosixPath(name) in _applied(shop, _create(ids, name, name="Close"))


@pytest.mark.parametrize("clear", [[], ["path"], ["description"]])
def test_clear_means_nothing_to_an_operation_on_a_file_and_is_refused(
    shop: Project, ids: Ids, clear: list[str]
) -> None:
    operations = [
        _create(ids, "close.sec", name="Close"),
        _move(ids, SCENE_ID, "night.sec"),
        {"op": "delete_file", "file": ids(SCENE_ID)},
    ]

    for operation in operations:
        assert _refused(shop, {**operation, "clear": clear}) == [
            (CoreErrorCode.SCHEMA_UNEXPECTED_FIELD, {"field": "clear"})
        ]


@pytest.mark.parametrize("extension", [".hw", ".vars", ".sec", ".evt", ".sched"])
def test_a_new_file_says_the_kind_and_the_version_its_schema_has(
    shop: Project, ids: Ids, extension: str
) -> None:
    named = {} if extension == ".vars" else {"name": "New"}
    schema = as_object(SCHEMAS[PROJECT_FILE_FORMATS[extension][0]]["properties"])

    files = _applied(shop, _create(ids, f"new{extension}", **named))

    document = as_object(json.loads(files[PurePosixPath(f"new{extension}")]))
    assert document["kind"] == as_object(schema["kind"])["const"]
    assert document["schemaVersion"] == as_object(schema["schemaVersion"])["const"]


def test_create_file_as_deep_as_a_project_may_be_is_taken(shop: Project, ids: Ids) -> None:
    path = "/".join(["deep"] * paths.MAX_FOLDERS) + "/close.sec"

    assert PurePosixPath(path) in _applied(shop, _create(ids, path, name="Close"))


@pytest.mark.parametrize(
    "path",
    [
        "scenes/welcome.sec",  # a file is there
        "Scenes/WELCOME.sec",  # a disk that ignores capitals would make them one
        "shop.vars/inner.sec",  # a file is where it needs a folder
        "scenes",  # of no project file, but said below
    ],
)
def test_create_file_where_something_is_already_is_refused(
    shop: Project, ids: Ids, path: str
) -> None:
    found = _refused(shop, _create(ids, path, name="Close"))

    expected = (
        CoreErrorCode.OPERATION_PATH_NOT_A_PROJECT_FILE
        if path == "scenes"
        else CoreErrorCode.OPERATION_PATH_TAKEN
    )
    assert found == [(expected, {"path": path})]


def test_create_file_named_as_a_folder_there_is_is_refused(shop: Project, ids: Ids) -> None:
    shop.add("night.sec/inner.sec", "sequence", ids(50), name="Inner", tracks=[])

    assert _refused(shop, _create(ids, "night.sec", name="Night")) == [
        (CoreErrorCode.OPERATION_PATH_TAKEN, {"path": "night.sec"})
    ]


def test_create_file_whose_name_differs_only_in_how_an_accent_is_written_is_refused(
    shop: Project, ids: Ids
) -> None:
    composed, decomposed = (unicodedata.normalize(form, "señal.sec") for form in ("NFC", "NFD"))
    shop.add(composed, "sequence", ids(50), name="Signal", tracks=[])

    assert _refused(shop, _create(ids, decomposed, name="Signal")) == [
        (CoreErrorCode.OPERATION_PATH_TAKEN, {"path": decomposed})
    ]


@pytest.mark.parametrize("taken", [PROJECT_ID, HARDWARE_ID, LED, VISITS, SCENE_ID])
def test_create_file_with_an_id_something_of_the_project_has_is_refused(
    shop: Project, ids: Ids, taken: int
) -> None:
    operation = {**_create(ids, "close.sec", name="Close"), "id": ids(taken)}

    assert _refused(shop, operation) == [(CoreErrorCode.ID_DUPLICATE, {"id": ids(taken)})]


def test_create_file_looks_for_its_id_in_files_that_do_not_validate_too(
    shop: Project, ids: Ids
) -> None:
    shop.add("broken.sec", "sequence", ids(50), tracks=[{"clips": [{"id": ids(NEW)}]}])

    assert _refused(shop, _create(ids, "close.sec", name="Close")) == [
        (CoreErrorCode.ID_DUPLICATE, {"id": ids(NEW)})
    ]


@pytest.mark.parametrize(
    ("operation", "issue"),
    [
        ({"op": "create_file", "path": "a.sec"}, (CoreErrorCode.SCHEMA_MISSING_FIELD, "id")),
        (
            {"op": "create_file", "id": str(PROJECT_ID)},
            (CoreErrorCode.SCHEMA_INVALID_ID, "id"),
        ),
        (
            {"op": "move_file", "path": "a.sec"},
            (CoreErrorCode.SCHEMA_MISSING_FIELD, "file"),
        ),
        (
            {"op": "delete_file", "file": "0-0", "path": "a.sec"},
            (CoreErrorCode.SCHEMA_INVALID_ID, "file"),
        ),
    ],
)
def test_a_file_operation_that_is_not_one_is_refused(
    shop: Project, operation: dict[str, object], issue: tuple[CoreErrorCode, str]
) -> None:
    code, field = issue

    found = _refused(shop, operation)

    assert (code, field) in [(code, params.get("field")) for code, params in found]


def test_a_file_operation_with_a_field_of_another_is_refused(shop: Project, ids: Ids) -> None:
    assert _refused(shop, {"op": "delete_file", "file": ids(SCENE_ID), "path": "a.sec"}) == [
        (CoreErrorCode.SCHEMA_UNEXPECTED_FIELD, {"field": "path"})
    ]
    assert _refused(shop, {"op": "move_file", "file": ids(SCENE_ID)}) == [
        (CoreErrorCode.SCHEMA_MISSING_FIELD, {"field": "path"})
    ]
    assert _refused(shop, {**_create(ids, "a.sec", name="A"), "file": ids(SCENE_ID)}) == [
        (CoreErrorCode.SCHEMA_UNEXPECTED_FIELD, {"field": "file"})
    ]


# --- move_file ------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "path",
    ["scenes/hello.sec", "welcome.sec", "night/late/welcome.sec", "scenes/Welcome.SEC"],
)
def test_move_file_puts_the_same_bytes_at_the_new_path_and_nothing_at_the_old(
    shop: Project, ids: Ids, path: str
) -> None:
    content = shop.files[SCENE]

    files = _applied(shop, _move(ids, SCENE_ID, path))

    assert files[PurePosixPath(path)] is content
    assert SCENE not in files
    assert len(files) == len(shop.files)


def test_move_file_breaks_no_reference_since_they_are_by_id(shop: Project, ids: Ids) -> None:
    shop.files = _applied(shop, _move(ids, SCENE_ID, "night/hello.sec"))

    assert shop.is_valid()


def test_move_file_to_where_it_is_changes_nothing(shop: Project, ids: Ids) -> None:
    result = apply_operation(shop.files, _move(ids, SCENE_ID, str(SCENE)))

    assert result.value is shop.files


def test_move_file_of_a_file_that_does_not_validate_moves_it_all_the_same(
    shop: Project, ids: Ids
) -> None:
    shop.add("broken.sec", "sequence", ids(50), tracks="none")

    files = _applied(shop, _move(ids, 50, "scenes/broken.sec"))

    assert PurePosixPath("scenes/broken.sec") in files


@pytest.mark.parametrize("path", ["scenes/welcome.vars", "scenes/welcome", "welcome.sec.md"])
def test_move_file_to_a_name_of_another_kind_is_refused(shop: Project, ids: Ids, path: str) -> None:
    assert _refused(shop, _move(ids, SCENE_ID, path)) == [
        (CoreErrorCode.OPERATION_PATH_CHANGES_TYPE, {"path": path, "extension": ".sec"})
    ]


@pytest.mark.parametrize("path", ["shop.vars/welcome.sec", "Welcome.auto/x.sec", "OPEN.EVT/a.sec"])
def test_move_file_to_where_something_is_already_is_refused(
    shop: Project, ids: Ids, path: str
) -> None:
    assert _refused(shop, _move(ids, SCENE_ID, path)) == [
        (CoreErrorCode.OPERATION_PATH_TAKEN, {"path": path})
    ]


def test_move_file_over_another_file_is_refused_and_both_stay(shop: Project, ids: Ids) -> None:
    shop.add("close.sec", "sequence", ids(50), name="Close", tracks=[])

    assert _refused(shop, _move(ids, SCENE_ID, "Close.sec")) == [
        (CoreErrorCode.OPERATION_PATH_TAKEN, {"path": "Close.sec"})
    ]


def test_move_file_into_a_folder_named_as_itself_is_taken(shop: Project, ids: Ids) -> None:
    files = _applied(shop, _move(ids, VARS_ID, "shop.vars/shop.vars"))

    assert PurePosixPath("shop.vars/shop.vars") in files


@pytest.mark.parametrize("path", [p for p in UNSAFE if p.endswith(".sec")])
def test_move_file_to_an_unsafe_path_is_refused(shop: Project, ids: Ids, path: str) -> None:
    assert _refused(shop, _move(ids, SCENE_ID, path)) == [
        (CoreErrorCode.OPERATION_PATH_UNSAFE, {"path": path})
    ]


@pytest.mark.parametrize("op", ["move_file", "delete_file"])
@pytest.mark.parametrize("named", [NEW, PROJECT_ID, LED, VISITS])
def test_a_file_that_is_not_one_of_the_project_cannot_be_moved_or_taken_away(
    shop: Project, ids: Ids, op: str, named: int
) -> None:
    operation = {"op": op, "file": ids(named), **({"path": "a.sec"} if op == "move_file" else {})}

    assert _refused(shop, operation) == [(CoreErrorCode.OPERATION_UNKNOWN_FILE, {"id": ids(named)})]


def test_a_file_that_is_not_found_comes_with_the_files_that_could_not_be_looked_in(
    shop: Project, ids: Ids
) -> None:
    shop.files[PurePosixPath("torn.sec")] = b'{"id": '
    shop.files[PurePosixPath("list.vars")] = b"[]"
    shop.files[PurePosixPath("notes.md")] = b"not looked in: no project file"

    result = apply_operation(shop.files, {"op": "delete_file", "file": ids(NEW)})

    assert [
        (issue.code, issue.location and str(issue.location.path)) for issue in result.issues
    ] == [
        (CoreErrorCode.OPERATION_UNKNOWN_FILE, None),
        (CoreErrorCode.FILE_NOT_AN_OBJECT, "list.vars"),
        (CoreErrorCode.FILE_INVALID_JSON, "torn.sec"),
    ]


def test_an_id_two_files_have_names_neither(shop: Project, ids: Ids) -> None:
    shop.add("copy.sec", "sequence", ids(SCENE_ID), name="Copy", tracks=[])

    assert _refused(shop, {"op": "delete_file", "file": ids(SCENE_ID)}) == [
        (CoreErrorCode.ID_DUPLICATE, {"id": ids(SCENE_ID)})
    ]


# --- delete_file ----------------------------------------------------------------------------


def test_delete_file_takes_the_file_away_and_leaves_the_others_as_they_were(
    shop: Project, ids: Ids
) -> None:
    given = dict(shop.files)

    files = _applied(shop, {"op": "delete_file", "file": ids(VARS_ID)})

    assert shop.files == given
    assert set(files) == set(given) - {VARS}
    assert all(files[path] is given[path] for path in files)


def test_delete_file_of_what_others_use_is_taken_and_leaves_them_with_a_problem_to_show(
    shop: Project, ids: Ids
) -> None:
    shop.files = _applied(shop, {"op": "delete_file", "file": ids(SCENE_ID)})

    assert [
        (code, path, pointer) for code, _, path, pointer in shop.found(severity=Severity.ERROR)
    ] == [(CoreErrorCode.REF_UNKNOWN, "welcome.auto", "/do/0/sequence")]


def test_a_file_created_can_be_moved_and_taken_away_by_its_id(shop: Project, ids: Ids) -> None:
    before = dict(shop.files)
    shop.files = _applied(shop, _create(ids, "close.sec", name="Close"))
    shop.files = _applied(shop, _move(ids, NEW, "night/close.sec"))

    shop.files = _applied(shop, {"op": "delete_file", "file": ids(NEW)})

    assert shop.files == before
