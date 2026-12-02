"""The operations that add a variable or a constant to a ``.vars`` file, change what one is
called and is, and take one away (``docs/specs/operations.md``)."""

import json
from collections.abc import Callable
from pathlib import PurePosixPath
from uuid import UUID

import pytest

from primum_core.errors import CoreErrorCode, Issue, Severity
from primum_core.json_values import as_list, as_object
from primum_core.operations import apply_operation
from primum_core.workspace import load_workspace
from project_builder import DRIVERS, PROFILES

type Files = dict[PurePosixPath, bytes]
type Create = Callable[[], dict[str, object]]
type Found = list[tuple[CoreErrorCode, dict[str, object], str | None]]

MANIFEST = PurePosixPath("project.json")
VARS = PurePosixPath("shop.vars")
SCENE = PurePosixPath("close.sec")
PROJECT, VARS_ID, SCENE_ID, BRIGHTNESS, GREETING, OPENING, NEW = (
    str(UUID(int=n)) for n in range(1, 8)
)


def _file(kind: str, id_: str, **fields: object) -> bytes:
    return json.dumps({"id": id_, "kind": kind, "schemaVersion": 1, **fields}).encode()


def _project() -> Files:
    brightness = {
        "id": BRIGHTNESS,
        "name": "brightness",
        "type": "integer",
        "initial": 80,
        "min": 0,
        "max": 100,
    }
    greeting = {"id": GREETING, "name": "greeting", "type": "text", "initial": "hello"}
    opening = {"id": OPENING, "name": "opening", "type": "integer", "value": 9}
    return {
        MANIFEST: _file("project", PROJECT, name="Shop window"),
        VARS: _file("variables", VARS_ID, constants=[opening], variables=[brightness, greeting]),
        SCENE: _file("sequence", SCENE_ID, name="Close", tracks=[]),
    }


def _listed(files: Files, field: str) -> list[dict[str, object]]:
    document = as_object(json.loads(files[VARS]))
    return [dict(as_object(item)) for item in as_list(document[field])]


def _applied(operation: object, files: Files | None = None) -> Files:
    result = apply_operation(files or _project(), operation)
    assert result.value is not None, result.issues
    assert result.issues == ()
    return dict(result.value)


def _refused(operation: object, files: Files | None = None) -> Found:
    result = apply_operation(files or _project(), operation)
    assert result.value is None
    return [_flat(issue) for issue in result.issues]


def _flat(issue: Issue) -> tuple[CoreErrorCode, dict[str, object], str | None]:
    return (issue.code, dict(issue.params), issue.location and issue.location.pointer)


def _errors(files: Files) -> list[CoreErrorCode]:
    issues = load_workspace(files, PROFILES, DRIVERS).issues
    return [issue.code for issue in issues if issue.severity is Severity.ERROR]


def _create_variable(**fields: object) -> dict[str, object]:
    given = {"name": "visits", "type": "integer", "initial": 0, **fields}
    return {"op": "create_variable", "file": VARS_ID, "id": NEW, **given}


def _create_constant(**fields: object) -> dict[str, object]:
    given = {"name": "closing", "type": "integer", "value": 21, **fields}
    return {"op": "create_constant", "file": VARS_ID, "id": NEW, **given}


# --- Creating ------------------------------------------------------------------------------


def test_a_variable_created_is_the_last_of_its_file_its_fields_in_the_schema_order() -> None:
    files = _applied(_create_variable(setting=True, max=10, label="Visits", min=0))

    variables = _listed(files, "variables")
    assert [variable["name"] for variable in variables] == ["brightness", "greeting", "visits"]
    assert list(variables[-1].items()) == [
        ("id", NEW),
        ("name", "visits"),
        ("type", "integer"),
        ("initial", 0),
        ("label", "Visits"),
        ("min", 0),
        ("max", 10),
        ("setting", True),
    ]


def test_a_constant_created_is_the_last_of_its_file() -> None:
    files = _applied(_create_constant())

    assert _listed(files, "constants")[-1] == {
        "id": NEW,
        "name": "closing",
        "type": "integer",
        "value": 21,
    }
    assert _listed(files, "variables") == _listed(_project(), "variables")


@pytest.mark.parametrize("create", [_create_variable, _create_constant])
def test_creating_leaves_the_project_as_valid_as_it_was_and_the_other_files_as_they_were(
    create: Create,
) -> None:
    before = _project()

    files = _applied(create())

    assert _errors(files) == _errors(before) == []
    assert {path: files[path] for path in (MANIFEST, SCENE)} == {
        path: before[path] for path in (MANIFEST, SCENE)
    }


@pytest.mark.parametrize(
    ("operation", "missing"),
    [
        ({"op": "create_variable", "id": NEW, "name": "v", "type": "text", "initial": ""}, "file"),
        (
            {"op": "create_variable", "file": VARS_ID, "name": "v", "type": "text", "initial": ""},
            "id",
        ),
        (
            {"op": "create_variable", "file": VARS_ID, "id": NEW, "type": "text", "initial": ""},
            "name",
        ),
        ({"op": "create_variable", "file": VARS_ID, "id": NEW, "name": "v", "initial": ""}, "type"),
        (
            {"op": "create_variable", "file": VARS_ID, "id": NEW, "name": "v", "type": "text"},
            "initial",
        ),
        (
            {"op": "create_constant", "file": VARS_ID, "id": NEW, "name": "c", "type": "text"},
            "value",
        ),
    ],
)
def test_creating_without_what_the_new_thing_must_have_is_refused(
    operation: dict[str, object], missing: str
) -> None:
    assert _refused(operation) == [(CoreErrorCode.SCHEMA_MISSING_FIELD, {"field": missing}, None)]


@pytest.mark.parametrize(
    ("operation", "field"),
    [
        (_create_variable(value=3), "value"),
        (_create_variable(variable=BRIGHTNESS), "variable"),
        (_create_constant(initial=3), "initial"),
        (_create_constant(label="Closing"), "label"),
        (_create_constant(path="x.vars"), "path"),
    ],
)
def test_creating_with_a_field_of_another_operation_is_refused(
    operation: dict[str, object], field: str
) -> None:
    assert _refused(operation) == [(CoreErrorCode.SCHEMA_UNEXPECTED_FIELD, {"field": field}, None)]


@pytest.mark.parametrize("create", [_create_variable, _create_constant])
@pytest.mark.parametrize("taken", [PROJECT, VARS_ID, SCENE_ID, BRIGHTNESS, OPENING])
def test_creating_with_an_id_anything_in_the_project_has_is_refused(
    create: Create, taken: str
) -> None:
    assert _refused({**create(), "id": taken.upper()}) == [
        (CoreErrorCode.ID_DUPLICATE, {"id": taken}, None)
    ]


@pytest.mark.parametrize("create", [_create_variable, _create_constant])
def test_creating_in_a_file_the_project_does_not_have_is_refused(create: Create) -> None:
    assert _refused({**create(), "file": NEW}) == [
        (CoreErrorCode.OPERATION_UNKNOWN_FILE, {"id": NEW}, None)
    ]


@pytest.mark.parametrize("create", [_create_variable, _create_constant])
def test_creating_in_a_file_that_is_not_of_variables_is_refused(create: Create) -> None:
    assert _refused({**create(), "file": SCENE_ID}) == [
        (
            CoreErrorCode.OPERATION_WRONG_FILE_KIND,
            {"path": "close.sec", "extension": ".vars"},
            None,
        )
    ]


@pytest.mark.parametrize(
    ("operation", "expected"),
    [
        (
            _create_variable(name="3 visits"),
            (CoreErrorCode.SCHEMA_INVALID_VALUE, "variables[2].name"),
        ),
        (
            _create_variable(initial="many"),
            (CoreErrorCode.VALUE_EXPECTED_INTEGER, "variables[2].initial"),
        ),
        (
            _create_variable(min=5, max=1),
            (CoreErrorCode.VARIABLE_LIMITS_INVALID, None),
        ),
        (
            _create_constant(name="closing time"),
            (CoreErrorCode.SCHEMA_INVALID_VALUE, "constants[1].name"),
        ),
        (
            _create_constant(type="boolean"),
            (CoreErrorCode.VALUE_EXPECTED_BOOLEAN, "constants[1].value"),
        ),
    ],
)
def test_a_new_thing_with_a_problem_of_its_own_is_refused_pointing_at_no_file(
    operation: dict[str, object], expected: tuple[CoreErrorCode, str | None]
) -> None:
    result = apply_operation(_project(), operation)

    assert result.value is None
    assert [(issue.code, issue.params.get("field")) for issue in result.issues] == [expected]
    assert [issue.location for issue in result.issues] == [None]


def test_a_new_variable_with_the_name_of_another_is_created_and_the_project_says_so() -> None:
    files = _applied(_create_variable(name="brightness"))

    assert len(_listed(files, "variables")) == 3
    assert _errors(files) != []


def test_creating_in_a_file_with_no_list_to_add_to_is_refused_with_what_the_file_lacks() -> None:
    files = _project()
    files[VARS] = _file("variables", VARS_ID, constants=[], variables="none")

    found = _refused(_create_variable(), files)

    assert [(code, params.get("field")) for code, params, _ in found] == [
        (CoreErrorCode.SCHEMA_EXPECTED_LIST, "variables")
    ]


def test_creating_in_a_file_with_other_problems_is_done_they_are_not_of_the_new_thing() -> None:
    files = _project()
    broken = {"id": GREETING, "name": "greeting", "type": "text", "initial": 7}
    files[VARS] = _file("variables", VARS_ID, constants=[], variables=[broken])

    assert _listed(_applied(_create_variable(), files), "variables")[-1]["id"] == NEW


# --- A name and a type ---------------------------------------------------------------------


def test_a_variable_renamed_has_the_new_name_and_nothing_else_changes() -> None:
    files = _applied({"op": "set_variable", "variable": BRIGHTNESS, "name": "level"})

    assert _listed(files, "variables")[0] == {
        "id": BRIGHTNESS,
        "name": "level",
        "type": "integer",
        "initial": 80,
        "min": 0,
        "max": 100,
    }


def test_a_variable_renamed_to_what_is_no_name_is_refused() -> None:
    found = _refused({"op": "set_variable", "variable": BRIGHTNESS, "name": "the level"})

    assert found == [
        (
            CoreErrorCode.SCHEMA_INVALID_VALUE,
            {"field": "variables[0].name"},
            "/variables/0/name",
        )
    ]


def test_a_type_changed_alone_is_refused_when_the_value_it_starts_with_is_not_of_it() -> None:
    found = _refused({"op": "set_variable", "variable": GREETING, "type": "integer"})

    assert [code for code, _, _ in found] == [CoreErrorCode.VALUE_EXPECTED_INTEGER]


def test_a_type_changed_with_a_value_of_it_is_taken() -> None:
    operation = {"op": "set_variable", "variable": GREETING, "type": "integer", "initial": 3}

    assert _listed(_applied(operation), "variables")[1] == {
        "id": GREETING,
        "name": "greeting",
        "type": "integer",
        "initial": 3,
    }


def test_a_type_with_no_limits_is_refused_while_the_variable_has_them_and_taken_without() -> None:
    change = {"op": "set_variable", "variable": BRIGHTNESS, "type": "text", "initial": "high"}

    assert _refused(change) != []
    files = _applied({**change, "clear": ["min", "max"]})
    assert _listed(files, "variables")[0] == {
        "id": BRIGHTNESS,
        "name": "brightness",
        "type": "text",
        "initial": "high",
    }
    assert _errors(files) == []


def test_a_type_that_is_none_is_refused_as_not_an_operation() -> None:
    found = _refused({"op": "set_variable", "variable": BRIGHTNESS, "type": "colour"})

    assert [(code, params["field"]) for code, params, _ in found] == [
        (CoreErrorCode.SCHEMA_NOT_ALLOWED, "type")
    ]


def test_a_constant_is_changed_in_its_name_its_type_and_its_value() -> None:
    operation = {"op": "set_constant", "constant": OPENING, "name": "open_at", "type": "text"}

    files = _applied({**operation, "value": "nine"})

    assert _listed(files, "constants") == [
        {"id": OPENING, "name": "open_at", "type": "text", "value": "nine"}
    ]


def test_a_constant_given_a_value_that_is_not_of_its_type_is_refused() -> None:
    found = _refused({"op": "set_constant", "constant": OPENING, "value": "nine"})

    assert found == [
        (
            CoreErrorCode.VALUE_EXPECTED_INTEGER,
            {"field": "constants[0].value"},
            "/constants/0/value",
        )
    ]


@pytest.mark.parametrize(
    ("field", "value"),
    [("initial", 1), ("label", "x"), ("min", 1), ("setting", True), ("variable", BRIGHTNESS)],
)
def test_a_constant_takes_no_field_of_a_variable(field: str, value: object) -> None:
    operation = {"op": "set_constant", "constant": OPENING, field: value}

    assert _refused(operation) == [(CoreErrorCode.SCHEMA_UNEXPECTED_FIELD, {"field": field}, None)]


def test_a_constant_has_nothing_to_clear() -> None:
    found = _refused({"op": "set_constant", "constant": OPENING, "clear": []})

    assert found == [(CoreErrorCode.SCHEMA_UNEXPECTED_FIELD, {"field": "clear"}, None)]


def test_a_constant_left_as_it_is_gives_back_the_files_it_was_given() -> None:
    files = _project()

    result = apply_operation(files, {"op": "set_constant", "constant": OPENING, "value": 9})

    assert result.value is files


def test_a_constant_the_project_does_not_have_is_refused_and_a_variable_is_none() -> None:
    for unknown in (NEW, BRIGHTNESS):
        assert _refused({"op": "set_constant", "constant": unknown, "value": 1}) == [
            (CoreErrorCode.OPERATION_UNKNOWN_CONSTANT, {"id": unknown}, None)
        ]
    assert _refused({"op": "delete_variable", "variable": OPENING}) == [
        (CoreErrorCode.OPERATION_UNKNOWN_VARIABLE, {"id": OPENING}, None)
    ]


# --- Deleting ------------------------------------------------------------------------------


def test_a_variable_deleted_is_gone_and_the_rest_of_its_file_is_as_it_was() -> None:
    files = _applied({"op": "delete_variable", "variable": BRIGHTNESS})

    assert [variable["id"] for variable in _listed(files, "variables")] == [GREETING]
    assert _listed(files, "constants") == _listed(_project(), "constants")


def test_a_constant_deleted_is_gone() -> None:
    files = _applied({"op": "delete_constant", "constant": OPENING})

    assert _listed(files, "constants") == []
    assert len(_listed(files, "variables")) == 2


@pytest.mark.parametrize(
    "operation",
    [
        {"op": "delete_variable", "variable": BRIGHTNESS, "name": "x"},
        {"op": "delete_variable", "variable": BRIGHTNESS, "clear": []},
        {"op": "delete_constant", "constant": OPENING, "value": 1},
    ],
)
def test_deleting_takes_no_other_field(operation: dict[str, object]) -> None:
    assert [code for code, _, _ in _refused(operation)] == [CoreErrorCode.SCHEMA_UNEXPECTED_FIELD]


def test_a_variable_with_problems_is_deleted_all_the_same() -> None:
    files = _project()
    broken = {"id": GREETING, "name": 7, "type": "colour"}
    files[VARS] = _file("variables", VARS_ID, constants=[], variables=[broken])

    after = _applied({"op": "delete_variable", "variable": GREETING}, files)

    assert _listed(after, "variables") == []


def test_a_variable_two_have_the_id_of_is_not_deleted_the_id_names_neither() -> None:
    files = _project()
    twin = {"id": GREETING, "name": "greeting", "type": "text", "initial": "hello"}
    files[VARS] = _file("variables", VARS_ID, constants=[], variables=[twin, twin])

    assert _refused({"op": "delete_variable", "variable": GREETING}, files) == [
        (CoreErrorCode.ID_DUPLICATE, {"id": GREETING}, None)
    ]


def test_a_variable_an_automation_sets_is_deleted_and_the_project_is_left_with_the_problem() -> (
    None
):
    files = _project()
    event = str(UUID(int=21))
    files[PurePosixPath("open.evt")] = _file("event", event, name="Open", source="ui")
    files[PurePosixPath("bright.auto")] = _file(
        "automation",
        str(UUID(int=20)),
        name="Bright",
        when=[event],
        do=[{"action": "set_variable", "variable": "brightness", "value": 100}],
    )
    assert _errors(files) == []

    after = _applied({"op": "delete_variable", "variable": BRIGHTNESS}, files)

    assert _errors(after) != []


def test_a_variable_an_automation_sets_is_renamed_and_the_project_is_left_with_the_problem() -> (
    None
):
    files = _project()
    event = str(UUID(int=21))
    files[PurePosixPath("open.evt")] = _file("event", event, name="Open", source="ui")
    files[PurePosixPath("bright.auto")] = _file(
        "automation",
        str(UUID(int=20)),
        name="Bright",
        when=[event],
        do=[{"action": "set_variable", "variable": "brightness", "value": 100}],
    )

    after = _applied({"op": "set_variable", "variable": BRIGHTNESS, "name": "level"}, files)

    assert _errors(after) != []


def test_the_problems_of_a_new_thing_come_in_the_order_of_their_place_whatever_the_run() -> None:
    limited = _create_variable(type="text", initial="", min=0, max=1, step=1)

    found = _refused(limited)

    assert [(code, params["field"]) for code, params, _ in found] == [
        (CoreErrorCode.SCHEMA_UNEXPECTED_FIELD, "variables[2].max"),
        (CoreErrorCode.SCHEMA_UNEXPECTED_FIELD, "variables[2].min"),
        (CoreErrorCode.SCHEMA_UNEXPECTED_FIELD, "variables[2].step"),
    ]


def _out_of_range() -> Files:
    files = _project()
    loud = {"id": BRIGHTNESS, "name": "brightness", "type": "integer", "initial": 500, "max": 100}
    files[VARS] = _file("variables", VARS_ID, constants=[], variables=[loud])
    return files


def test_a_variable_with_a_problem_is_renamed_the_problem_it_had_is_not_a_new_one() -> None:
    rename = {"op": "set_variable", "variable": BRIGHTNESS, "name": "level"}

    after = _applied(rename, _out_of_range())

    assert _listed(after, "variables")[0]["name"] == "level"


def test_a_rename_that_brings_a_problem_of_its_own_is_still_refused_by_its_new_name() -> None:
    worse = {"op": "set_variable", "variable": BRIGHTNESS, "name": "level", "min": 200}

    found = _refused(worse, _out_of_range())

    assert [(code, params["name"]) for code, params, _ in found] == [
        (CoreErrorCode.VARIABLE_LIMITS_INVALID, "level")
    ]
