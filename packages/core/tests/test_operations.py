"""Editing a project: what an operation changes, and what refuses it."""

import itertools
import json
from pathlib import PurePosixPath
from uuid import UUID

import pytest

from primum_core.errors import CoreErrorCode, Issue
from primum_core.formats import MAX_DEPTH
from primum_core.generated.schemas import SCHEMAS
from primum_core.json_values import as_list, as_object
from primum_core.operations import KINDS, apply_operation

type Files = dict[PurePosixPath, bytes]
type Found = list[tuple[CoreErrorCode, dict[str, object], str | None]]

# The operations there are, as their schema lists them.
OPS = tuple(
    str(op)
    for op in as_list(
        as_object(as_object(SCHEMAS["operation.schema.json"]["properties"])["op"])["enum"]
    )
)
MANIFEST = PurePosixPath("project.json")
VARS = PurePosixPath("shop.vars")
INNER_VARS = PurePosixPath("night/night.vars")
PROJECT, VARS_ID, INNER_ID, BRIGHTNESS, GREETING, VISITS = (str(UUID(int=n)) for n in range(1, 7))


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
    visits = {"id": VISITS, "name": "visits", "type": "number", "initial": 0}
    return {
        MANIFEST: _file("project", PROJECT, name="Shop window", description="The shop"),
        VARS: _file("variables", VARS_ID, constants=[], variables=[brightness, greeting]),
        INNER_VARS: _file("variables", INNER_ID, constants=[], variables=[visits]),
    }


def _document(files: Files | None, path: PurePosixPath) -> dict[str, object]:
    assert files is not None
    return dict(as_object(json.loads(files[path])))


def _variable(files: Files | None, path: PurePosixPath, index: int) -> dict[str, object]:
    return dict(as_object(as_list(_document(files, path)["variables"])[index]))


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


def test_set_project_with_a_name_changes_the_name_in_the_manifest() -> None:
    files = _applied({"op": "set_project", "name": "Window"})

    assert _document(files, MANIFEST)["name"] == "Window"


def test_set_project_keeps_the_fields_it_does_not_name() -> None:
    files = _applied({"op": "set_project", "timeZone": "Europe/Madrid"})

    assert _document(files, MANIFEST) == {
        "id": PROJECT,
        "kind": "project",
        "schemaVersion": 1,
        "name": "Shop window",
        "description": "The shop",
        "timeZone": "Europe/Madrid",
    }


def test_set_project_clearing_the_description_takes_it_away() -> None:
    files = _applied({"op": "set_project", "clear": ["description"]})

    assert "description" not in _document(files, MANIFEST)


def test_an_operation_does_not_change_the_files_it_was_given() -> None:
    files = _project()
    given = dict(files)

    apply_operation(files, {"op": "set_project", "name": "Window"})

    assert files == given


def test_an_operation_gives_back_the_other_files_as_they_were() -> None:
    before = _project()

    after = _applied({"op": "set_project", "name": "Window"}, before)

    assert after[VARS] is before[VARS]
    assert after[INNER_VARS] is before[INNER_VARS]


def test_a_changed_file_is_written_with_its_fields_in_the_order_of_the_schema() -> None:
    files = _applied({"op": "set_variable", "variable": BRIGHTNESS, "label": "Brightness"})

    written = list(_variable(files, VARS, 0))
    assert written == ["id", "name", "type", "initial", "label", "min", "max"]


def test_a_changed_file_is_written_as_utf8_with_a_line_end() -> None:
    files = _applied({"op": "set_project", "name": "Señal ☀"})

    assert "Señal ☀".encode() in files[MANIFEST]
    assert files[MANIFEST].endswith(b"}\n")


def test_set_variable_changes_the_variable_with_that_id_wherever_its_file_is() -> None:
    files = _applied({"op": "set_variable", "variable": VISITS, "initial": 5, "persistent": True})

    visits = _variable(files, INNER_VARS, 0)
    assert (visits["initial"], visits["persistent"]) == (5, True)


def test_set_variable_leaves_the_other_variables_of_the_file_alone() -> None:
    before = _project()

    files = _applied({"op": "set_variable", "variable": BRIGHTNESS, "max": 90, "step": 5}, before)

    assert _variable(files, VARS, 1) == _variable(before, VARS, 1)
    assert _variable(files, VARS, 0)["max"] == 90
    assert _variable(files, VARS, 0)["step"] == 5


def test_set_variable_can_move_both_limits_and_the_initial_value_at_once() -> None:
    operation = {"op": "set_variable", "variable": BRIGHTNESS, "min": 200, "max": 300}

    files = _applied({**operation, "initial": 250})

    assert _variable(files, VARS, 0)["initial"] == 250


def test_set_variable_clearing_a_limit_takes_it_away() -> None:
    files = _applied({"op": "set_variable", "variable": BRIGHTNESS, "clear": ["max"]})

    assert "max" not in _variable(files, VARS, 0)


def test_set_variable_with_the_id_in_capitals_finds_the_variable() -> None:
    files = _applied({"op": "set_variable", "variable": VISITS.upper(), "initial": 1})

    assert _variable(files, INNER_VARS, 0)["initial"] == 1


NO_PARAMS: dict[str, object] = {}
WRONG_SHAPES: list[tuple[object, tuple[CoreErrorCode, dict[str, object], None]]] = [
    ("set_project", (CoreErrorCode.FILE_NOT_AN_OBJECT, NO_PARAMS, None)),
    (NO_PARAMS, (CoreErrorCode.SCHEMA_MISSING_FIELD, {"field": "op"}, None)),
    (
        {"op": "delete_everything"},
        (
            CoreErrorCode.SCHEMA_NOT_ALLOWED,
            {
                "field": "op",
                "allowed": OPS,
            },
            None,
        ),
    ),
    (
        {"op": "set_project", "name": ""},
        (CoreErrorCode.SCHEMA_TOO_SHORT, {"field": "name", "min": 1}, None),
    ),
    (
        {"op": "set_project", "colour": "red"},
        (CoreErrorCode.SCHEMA_UNKNOWN_FIELD, {"field": "colour"}, None),
    ),
    (
        {"op": "set_project", "name": "half \ud83d"},
        (CoreErrorCode.OPERATION_INVALID_TEXT, NO_PARAMS, None),
    ),
]


@pytest.mark.parametrize(("operation", "expected"), WRONG_SHAPES)
def test_an_operation_of_the_wrong_shape_is_refused_pointing_at_no_file(
    operation: object, expected: tuple[CoreErrorCode, dict[str, object], None]
) -> None:
    assert _refused(operation) == [expected]


@pytest.mark.parametrize(
    "number",
    [10**400, -(10**400), float("nan"), float("inf")],
    ids=["huge", "huge below zero", "nan", "infinity"],
)
def test_a_number_no_variable_can_hold_is_refused_as_the_operation_s_problem(
    number: float,
) -> None:
    """They raised (an ``OverflowError`` for the integer) or were blamed on the file."""
    found = _refused({"op": "set_variable", "variable": BRIGHTNESS, "max": number})

    assert found == [(CoreErrorCode.SCHEMA_EXPECTED_NUMBER, {"field": "max"}, None)]


def test_an_id_that_two_variables_have_is_refused_and_changes_neither() -> None:
    files = _project()
    twin = {"id": VISITS, "name": "twin", "type": "number", "initial": 0}
    document = _document(files, VARS)
    files[VARS] = json.dumps({**document, "variables": [twin]}).encode()

    found = _refused({"op": "set_variable", "variable": VISITS, "initial": 1}, files)

    assert found == [(CoreErrorCode.ID_DUPLICATE, {"id": VISITS}, None)]


def test_a_huge_limit_in_an_issue_is_not_written_out_as_hundreds_of_digits() -> None:
    operation = {"op": "set_variable", "variable": BRIGHTNESS, "min": 1e300}

    result = apply_operation(_project(), operation)

    (issue,) = result.issues
    assert issue.params["min"] == 1e300
    assert type(issue.params["min"]) is float


def test_the_limits_of_an_issue_are_written_as_the_person_wrote_them() -> None:
    result = apply_operation(_project(), {"op": "set_variable", "variable": BRIGHTNESS, "min": 200})

    (issue,) = result.issues
    assert [type(issue.params[name]) for name in ("min", "max")] == [int, int]


def test_a_field_of_another_op_is_refused() -> None:
    found = _refused({"op": "set_project", "name": "Window", "step": 2})

    assert found == [(CoreErrorCode.SCHEMA_UNEXPECTED_FIELD, {"field": "step"}, None)]


def test_set_variable_without_the_variable_is_refused() -> None:
    found = _refused({"op": "set_variable", "initial": 3})

    assert found == [(CoreErrorCode.SCHEMA_MISSING_FIELD, {"field": "variable"}, None)]


def test_clearing_a_field_the_op_cannot_clear_is_refused() -> None:
    found = _refused({"op": "set_variable", "variable": VISITS, "clear": ["description"]})

    assert found == [(CoreErrorCode.SCHEMA_UNEXPECTED_FIELD, {"field": "clear[0]"}, None)]


def test_a_field_both_set_and_cleared_is_refused() -> None:
    found = _refused({"op": "set_variable", "variable": VISITS, "max": 9, "clear": ["max"]})

    assert found == [(CoreErrorCode.OPERATION_SET_AND_CLEARED, {"field": "max"}, None)]


def test_set_variable_with_an_id_that_is_not_in_the_project_is_refused() -> None:
    missing = str(UUID(int=99))

    found = _refused({"op": "set_variable", "variable": missing, "initial": 1})

    assert found == [(CoreErrorCode.OPERATION_UNKNOWN_VARIABLE, {"id": missing}, None)]


def test_a_variable_not_found_comes_with_the_problem_of_the_file_it_could_not_look_in() -> None:
    files = _project()
    files[INNER_VARS] = b"{ not json"

    found = _refused({"op": "set_variable", "variable": VISITS, "initial": 1}, files)

    assert found == [
        (CoreErrorCode.OPERATION_UNKNOWN_VARIABLE, {"id": VISITS}, None),
        (CoreErrorCode.FILE_INVALID_JSON, {"line": 1, "column": 3}, ""),
    ]


def _with_visits(**fields: object) -> Files:
    """The project with ``visits`` in ``shop.vars``, beside ``brightness``, as ``fields``
    say: a file with a problem, as one uploaded from elsewhere may be."""
    files = _project()
    visits = {"id": VISITS, "name": "visits", "type": "number", "initial": 0, **fields}
    document = _document(files, VARS)
    variables = [*as_list(document["variables"]), visits]
    files[VARS] = json.dumps({**document, "variables": variables}, indent=4).encode()
    del files[INNER_VARS]
    return files


def test_an_operation_fixes_a_variable_whose_file_does_not_validate() -> None:
    """The file did not read, so it was taken for one with no variables: unknown_variable."""
    files = _with_visits(min="zero")

    after = _applied({"op": "set_variable", "variable": VISITS, "min": 0}, files)

    assert _variable(after, VARS, 2)["min"] == 0


def test_another_variable_of_a_file_that_does_not_validate_can_be_changed() -> None:
    files = _with_visits(min="zero")

    after = _applied({"op": "set_variable", "variable": BRIGHTNESS, "label": "Light"}, files)

    assert _variable(after, VARS, 0)["label"] == "Light"
    assert _variable(after, VARS, 2)["min"] == "zero"


def test_a_problem_elsewhere_in_the_file_does_not_hide_the_one_an_operation_gives() -> None:
    files = _with_visits(min="zero")

    found = _refused({"op": "set_variable", "variable": BRIGHTNESS, "min": 200}, files)

    assert found == [
        (
            CoreErrorCode.VARIABLE_LIMITS_INVALID,
            {"name": "brightness", "min": 200, "max": 100},
            "/variables/0",
        )
    ]


def test_a_fix_that_lets_the_file_validate_is_not_blamed_for_its_other_problems() -> None:
    files = _with_visits(min="zero")
    document = _document(files, VARS)
    loud = {**_variable(files, VARS, 0), "initial": 500}
    others = as_list(document["variables"])[1:]
    files[VARS] = json.dumps({**document, "variables": [loud, *others]}).encode()

    after = _applied({"op": "set_variable", "variable": VISITS, "min": 0}, files)

    assert _variable(after, VARS, 2)["min"] == 0


def test_a_field_the_schema_does_not_know_is_kept_when_its_variable_is_changed() -> None:
    files = _with_visits(mni=0)

    after = _applied({"op": "set_variable", "variable": VISITS, "label": "Visits"}, files)

    assert list(_variable(after, VARS, 2)) == ["id", "name", "type", "initial", "label", "mni"]


def test_a_number_json_does_not_have_is_replaced_by_an_operation_on_it() -> None:
    files = _with_visits(max=float("nan"))

    after = _applied({"op": "set_variable", "variable": VISITS, "max": 9}, files)

    assert _variable(after, VARS, 2)["max"] == 9


def test_a_file_left_with_a_number_json_does_not_have_is_not_written() -> None:
    files = _with_visits(max=float("inf"))

    found = _refused({"op": "set_variable", "variable": BRIGHTNESS, "label": "Light"}, files)

    expected = (
        CoreErrorCode.SCHEMA_EXPECTED_NUMBER,
        {"field": "variables[2].max"},
        "/variables/2/max",
    )
    assert found == [expected]


def test_an_operation_that_changes_nothing_gives_back_the_files_it_was_given() -> None:
    files = _with_visits(persistent=True)

    result = apply_operation(files, {"op": "set_variable", "variable": VISITS, "persistent": True})

    assert result.value is files


def test_an_operation_with_no_field_gives_back_the_files_it_was_given() -> None:
    files = _with_visits()

    result = apply_operation(files, {"op": "set_variable", "variable": VISITS})

    assert result.value is files


def test_a_true_where_a_one_was_is_not_taken_for_no_change() -> None:
    files = _with_visits(initial=1)

    found = _refused({"op": "set_variable", "variable": VISITS, "initial": True}, files)

    expected = (
        CoreErrorCode.VALUE_EXPECTED_NUMBER,
        {"field": "variables[2].initial"},
        "/variables/2/initial",
    )
    assert found == [expected]


def test_a_whole_number_given_with_a_fraction_is_written_as_reading_takes_it() -> None:
    files = _applied({"op": "set_variable", "variable": BRIGHTNESS, "max": 90.0})

    assert type(_variable(files, VARS, 0)["max"]) is int


def test_set_project_without_a_manifest_is_refused() -> None:
    files = _project()
    del files[MANIFEST]

    found = _refused({"op": "set_project", "name": "Window"}, files)

    assert found == [(CoreErrorCode.PROJECT_MANIFEST_MISSING, {}, "")]


def test_set_project_gives_a_name_to_a_manifest_that_had_none() -> None:
    files = _project()
    files[MANIFEST] = _file("project", PROJECT)

    after = _applied({"op": "set_project", "name": "Window"}, files)

    assert _document(after, MANIFEST)["name"] == "Window"


@pytest.mark.parametrize(
    ("content", "expected"),
    [
        (b"{ not json", (CoreErrorCode.FILE_INVALID_JSON, {"line": 1, "column": 3}, "")),
        (b"[]", (CoreErrorCode.FILE_NOT_AN_OBJECT, NO_PARAMS, "")),
    ],
)
def test_set_project_on_a_manifest_that_is_no_json_object_is_refused_with_its_problem(
    content: bytes, expected: tuple[CoreErrorCode, dict[str, object], str]
) -> None:
    files = _project()
    files[MANIFEST] = content

    assert _refused({"op": "set_project", "name": "Window"}, files) == [expected]


@pytest.mark.parametrize(
    ("change", "expected"),
    [
        (
            {"min": 200},
            (
                CoreErrorCode.VARIABLE_LIMITS_INVALID,
                {"name": "brightness", "min": 200, "max": 100},
                "/variables/0",
            ),
        ),
        (
            {"initial": 101},
            (
                CoreErrorCode.VARIABLE_INITIAL_OUT_OF_RANGE,
                {"name": "brightness", "initial": 101},
                "/variables/0",
            ),
        ),
        (
            {"initial": "bright"},
            (
                CoreErrorCode.VALUE_EXPECTED_INTEGER,
                {"field": "variables[0].initial"},
                "/variables/0/initial",
            ),
        ),
        (
            {"step": 0},
            (
                CoreErrorCode.VARIABLE_STEP_INVALID,
                {"name": "brightness", "step": 0},
                "/variables/0",
            ),
        ),
        (
            {"step": 0.5},
            (
                CoreErrorCode.VARIABLE_STEP_INVALID,
                {"name": "brightness", "step": 0.5},
                "/variables/0",
            ),
        ),
    ],
)
def test_set_variable_that_would_leave_its_file_with_a_new_problem_is_refused(
    change: dict[str, object], expected: tuple[CoreErrorCode, dict[str, object], str]
) -> None:
    assert _refused({"op": "set_variable", "variable": BRIGHTNESS, **change}) == [expected]


def test_set_variable_with_a_limit_on_a_text_is_refused() -> None:
    found = _refused({"op": "set_variable", "variable": GREETING, "max": 3})

    expected = (
        CoreErrorCode.SCHEMA_UNEXPECTED_FIELD,
        {"field": "variables[1].max"},
        "/variables/1/max",
    )
    assert found == [expected]


def test_a_problem_the_file_already_had_does_not_refuse_an_operation_on_it() -> None:
    files = _project()
    backwards = {"id": VISITS, "name": "visits", "type": "number", "initial": 5, "min": 9, "max": 1}
    files[INNER_VARS] = _file("variables", INNER_ID, constants=[], variables=[backwards])

    after = _applied({"op": "set_variable", "variable": VISITS, "label": "Visits"}, files)

    assert _variable(after, INNER_VARS, 0)["label"] == "Visits"


def test_an_operation_may_leave_the_project_with_a_problem_outside_its_file() -> None:
    """A time zone no board knows is for ``load_workspace`` to say, not a reason to refuse."""
    files = _applied({"op": "set_project", "timeZone": "Mars/Olympus"})

    assert _document(files, MANIFEST)["timeZone"] == "Mars/Olympus"


@pytest.mark.parametrize(
    ("change", "code"),
    [
        ({"min": 100, "max": 0}, CoreErrorCode.VARIABLE_LIMITS_INVALID),
        ({"step": 0}, CoreErrorCode.VARIABLE_STEP_INVALID),
    ],
    ids=["limits the wrong way round", "a step of nothing"],
)
def test_a_variable_with_a_field_the_schema_does_not_know_still_has_its_values_checked(
    change: dict[str, object], code: CoreErrorCode
) -> None:
    """The schema refused the variable, so its values went unchecked: a project from a newer
    Primum, with a field this one does not know, took any limits."""
    files = _with_visits(unit="%")

    found = _refused({"op": "set_variable", "variable": VISITS, **change}, files)

    assert [found_code for found_code, _, _ in found] == [code]


def test_a_variable_with_a_field_of_the_wrong_type_still_has_its_other_values_checked() -> None:
    files = _with_visits(min="zero")

    found = _refused({"op": "set_variable", "variable": VISITS, "step": 0}, files)

    expected = (CoreErrorCode.VARIABLE_STEP_INVALID, {"name": "visits", "step": 0}, "/variables/2")
    assert found == [expected]


def test_a_variable_with_a_field_the_schema_does_not_know_can_be_changed() -> None:
    files = _with_visits(unit="%")

    after = _applied({"op": "set_variable", "variable": VISITS, "max": 9}, files)

    assert _variable(after, VARS, 2)["unit"] == "%"


@pytest.mark.parametrize(
    ("variables", "expected"),
    [
        ({}, (CoreErrorCode.SCHEMA_EXPECTED_LIST, {"field": "variables"}, "/variables")),
        (None, (CoreErrorCode.SCHEMA_MISSING_FIELD, {"field": "variables"}, "")),
    ],
    ids=["an object", "missing"],
)
def test_a_variable_not_found_comes_with_the_problem_of_a_file_whose_variables_are_no_list(
    variables: object, expected: tuple[CoreErrorCode, dict[str, object], str]
) -> None:
    files = _project()
    document = _document(files, INNER_VARS)
    del document["variables"]
    if variables is not None:
        document["variables"] = variables
    files[INNER_VARS] = json.dumps(document).encode()

    found = _refused({"op": "set_variable", "variable": VISITS, "initial": 1}, files)

    assert found == [(CoreErrorCode.OPERATION_UNKNOWN_VARIABLE, {"id": VISITS}, None), expected]


def test_limits_the_wrong_way_round_are_refused_beside_an_initial_of_another_type() -> None:
    """The check of the limits came after an early return on the initial value, so a problem
    already there hid the one the operation gave."""
    files = _with_visits(type="integer", initial="x")

    found = _refused({"op": "set_variable", "variable": VISITS, "min": 100, "max": 0}, files)

    expected = (
        CoreErrorCode.VARIABLE_LIMITS_INVALID,
        {"name": "visits", "min": 100, "max": 0},
        "/variables/2",
    )
    assert found == [expected]


def test_fixing_the_type_of_the_initial_value_is_not_blamed_for_limits_already_wrong() -> None:
    files = _with_visits(type="integer", initial="x", min=100, max=0)

    after = _applied({"op": "set_variable", "variable": VISITS, "initial": 5}, files)

    assert _variable(after, VARS, 2)["initial"] == 5


def test_an_initial_value_is_judged_against_limits_once_they_are_the_right_way_round() -> None:
    """With the minimum above the maximum there is no range to be in, so a new initial value
    is not judged; the operation that turns the limits round is, and is refused if the
    initial value then lies outside them."""
    files = _with_visits(type="integer", initial=5, min=100, max=0)
    after = _applied({"op": "set_variable", "variable": VISITS, "initial": 1e9}, files)

    found = _refused({"op": "set_variable", "variable": VISITS, "min": 0, "max": 10}, after)

    expected = (
        CoreErrorCode.VARIABLE_INITIAL_OUT_OF_RANGE,
        {"name": "visits", "initial": 1_000_000_000},
        "/variables/2",
    )
    assert found == [expected]


@pytest.mark.parametrize(
    ("broken", "change", "code"),
    [
        ({"initial": [1]}, {"min": 100, "max": 0}, CoreErrorCode.VARIABLE_LIMITS_INVALID),
        ({"initial": None}, {"step": 0}, CoreErrorCode.VARIABLE_STEP_INVALID),
        ({"name": ""}, {"min": 100, "max": 0}, CoreErrorCode.VARIABLE_LIMITS_INVALID),
    ],
    ids=["initial a list", "initial null", "name empty"],
)
def test_a_variable_whose_required_field_is_faulty_still_has_its_values_checked(
    broken: dict[str, object], change: dict[str, object], code: CoreErrorCode
) -> None:
    """Without the faulty field the rest was no variable (a required field missing), so its
    values went unchecked."""
    files = _with_visits(type="integer", min=0, max=10, **broken)

    found = _refused({"op": "set_variable", "variable": VISITS, **change}, files)

    assert [found_code for found_code, _, _ in found] == [code]


def test_a_variable_without_an_initial_value_is_fixed_by_giving_it_one() -> None:
    files = _with_visits(type="integer", min=0, max=10, initial=None)

    after = _applied({"op": "set_variable", "variable": VISITS, "initial": 5}, files)

    assert _variable(after, VARS, 2)["initial"] == 5


def test_a_variable_of_no_known_type_has_no_values_to_judge() -> None:
    """Whether a step or limits fit depends on the type: with none, they are judged by the
    operation that gives it one."""
    files = _with_visits(type="colour")

    after = _applied({"op": "set_variable", "variable": VISITS, "step": -1}, files)

    assert _variable(after, VARS, 2)["step"] == -1


ABSENT = object()
STATES_OF_A_VARIABLE = {
    "type": ["integer", "text", "colour"],
    "initial": [5, 500, "x", None, ABSENT],
    "min": [ABSENT, 0, 100, "zero"],
    "max": [ABSENT, 10, 0],
    "step": [ABSENT, 0, "s"],
    "faulty elsewhere": [{}, {"name": ""}, {"unit": "%"}],
}
CHANGES: list[dict[str, object]] = [
    {"initial": 5},
    {"initial": "x"},
    {"min": 100, "max": 0},
    {"min": 0, "max": 10},
    {"step": 0},
    {"clear": ["min"]},
]


def _number(value: object) -> float | None:
    return value if isinstance(value, int | float) and not isinstance(value, bool) else None


def _flat_problems(variable: dict[str, object]) -> dict[str, str | None]:
    """The problems among a variable's values, each looked for on its own and in the plainest
    way: what must be found whatever else is wrong with the variable. Only a type that is
    none leaves nothing to look for; the range needs limits the right way round. Each with
    the field it is the fault of, when it is of one alone."""
    value_type = variable.get("type")
    if value_type not in ("integer", "text"):
        return {}
    low, high, step = (_number(variable.get(name)) for name in ("min", "max", "step"))
    found: dict[str, str | None] = {}
    if value_type == "text":
        given = {"min": low, "max": high, "step": step}
        found |= {f"{name} on a text": name for name, value in given.items() if value is not None}
    elif step is not None and step <= 0:
        found["step"] = "step"
    turned_round = low is not None and high is not None and low > high
    if turned_round:
        found[f"limits {low} {high}"] = None
    initial = variable.get("initial")
    is_text = isinstance(initial, str)
    outside = isinstance(initial, int) and (
        (low is not None and initial < low) or (high is not None and initial > high)
    )
    if isinstance(initial, str | int) and is_text != (value_type == "text"):
        found["initial of another type"] = "initial"
    elif outside and not turned_round:
        found[f"initial {initial} out of range"] = None
    return found


def _brought(variable: dict[str, object], after: dict[str, object]) -> set[str]:
    """The problems a change brings: the ones that were not there, and the ones of a field
    it gives another value, which is judged as new."""
    had = _flat_problems(variable)
    return {
        problem
        for problem, field in _flat_problems(after).items()
        if problem not in had or (field is not None and variable.get(field) != after.get(field))
    }


def _changed(variable: dict[str, object], change: dict[str, object]) -> dict[str, object]:
    cleared = as_list(change.get("clear", []))
    merged = {**variable, **{name: value for name, value in change.items() if name != "clear"}}
    return {name: value for name, value in merged.items() if name not in cleared}


def test_no_state_of_a_variable_hides_a_problem_a_change_brings() -> None:
    """Every state of a variable, sound or not, against every change: the change is refused
    when, and only when, it brings a problem that was not there, or leaves a field it gives
    another value with the problem it had. Three reviews found a state
    that hid one (a field the schema does not know, an early return, a required field
    missing); this walks all of them."""
    wrong: list[tuple[dict[str, object], dict[str, object], bool]] = []
    names = [name for name in STATES_OF_A_VARIABLE if name != "faulty elsewhere"]
    for *values, elsewhere in itertools.product(*STATES_OF_A_VARIABLE.values()):
        fields = {name: value for name, value in zip(names, values, strict=True)}
        variable = {"id": VISITS, "name": "visits", **fields, **as_object(elsewhere)}
        variable = {name: value for name, value in variable.items() if value is not ABSENT}
        files = {VARS: _file("variables", VARS_ID, constants=[], variables=[variable])}
        for change in CHANGES:
            brings = _brought(variable, _changed(variable, change))
            operation = {"op": "set_variable", "variable": VISITS, **change}
            refused = apply_operation(files, operation).value is None
            if refused != bool(brings):
                wrong.append((variable, change, refused))

    assert wrong == []


def test_an_operation_nested_deeper_than_any_is_refused_and_not_walked() -> None:
    name: object = "Window"
    for _ in range(600):
        name = [name]

    refused = _refused({"op": "set_project", "name": name})

    assert refused == [(CoreErrorCode.OPERATION_TOO_NESTED, {"max": MAX_DEPTH}, None)]


def test_every_op_of_the_schema_is_one_core_applies_and_no_other() -> None:
    assert tuple(KINDS) == OPS


def test_a_value_is_another_when_it_is_written_another_way() -> None:
    """``1`` and ``true`` are the same to Python and not to a file: one bad value for the
    other is still a field given another value, judged as new."""
    files = _with_visits(type="text", initial=1)

    issues = _refused({"op": "set_variable", "variable": VISITS, "initial": True}, files)

    assert [(code, place) for code, _, place in issues] == [
        (CoreErrorCode.VALUE_EXPECTED_TEXT, "/variables/2/initial")
    ]
