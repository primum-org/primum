"""The operations that add a board or an element to a ``.hw`` file, change one and take one
away (``docs/specs/operations.md``)."""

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
HARDWARE = PurePosixPath("hardware.hw")
VARS = PurePosixPath("shop.vars")
SCENE = PurePosixPath("on.sec")
PROJECT, HARDWARE_ID, VARS_ID, SCENE_ID, PI, LED, SENSOR, CLIP, NEW = (
    str(UUID(int=n)) for n in range(1, 10)
)


def _file(kind: str, id_: str, **fields: object) -> bytes:
    return json.dumps({"id": id_, "kind": kind, "schemaVersion": 1, **fields}).encode()


def _project() -> Files:
    """A Pi with an LED that dims on pin 18 and a sensor on pin 22, and a sequence that
    turns the LED on."""
    board = {"id": PI, "name": "Pi", "model": "rpi4b"}
    frequency = {"name": "frequencyHz", "value": 500}
    led = {
        "id": LED,
        "name": "LED",
        "board": PI,
        "type": "pwm_output",
        "pin": 18,
        "config": [frequency],
    }
    sensor = {
        "id": SENSOR,
        "name": "Sensor",
        "board": PI,
        "type": "digital_input",
        "pin": 22,
        "config": [{"name": "pull", "value": "none"}],
    }
    clip = {"id": CLIP, "atMs": 0, "durationMs": 0, "action": "on"}
    track = {"element": LED, "clips": [clip]}
    return {
        MANIFEST: _file("project", PROJECT, name="Shop window"),
        HARDWARE: _file("hardware", HARDWARE_ID, boards=[board], elements=[led, sensor]),
        VARS: _file("variables", VARS_ID, constants=[], variables=[]),
        SCENE: _file("sequence", SCENE_ID, name="On", tracks=[track]),
    }


def _listed(files: Files, field: str) -> list[dict[str, object]]:
    document = as_object(json.loads(files[HARDWARE]))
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


def _create_board(**fields: object) -> dict[str, object]:
    given = {"name": "Second Pi", "model": "rpi4b", **fields}
    return {"op": "create_board", "file": HARDWARE_ID, "id": NEW, **given}


def _create_element(**fields: object) -> dict[str, object]:
    given = {"name": "Relay", "board": PI, "type": "digital_output", "pin": 27, **fields}
    return {"op": "create_element", "file": HARDWARE_ID, "id": NEW, **given}


def _set_element(element: str = LED, **fields: object) -> dict[str, object]:
    return {"op": "set_element", "element": element, **fields}


def test_the_project_of_these_tests_has_no_problem() -> None:
    assert _errors(_project()) == []


# --- Creating ------------------------------------------------------------------------------


def test_a_board_created_is_the_last_of_its_file() -> None:
    files = _applied(_create_board())

    assert _listed(files, "boards") == [
        {"id": PI, "name": "Pi", "model": "rpi4b"},
        {"id": NEW, "name": "Second Pi", "model": "rpi4b"},
    ]
    assert _listed(files, "elements") == _listed(_project(), "elements")


def test_an_element_created_is_the_last_of_its_file_its_fields_in_the_schema_order() -> None:
    pull = {"name": "pull", "value": "up"}
    files = _applied(_create_element(type="digital_input", config=[pull], activeLow=True))

    assert list(_listed(files, "elements")[-1].items()) == [
        ("id", NEW),
        ("name", "Relay"),
        ("board", PI),
        ("type", "digital_input"),
        ("pin", 27),
        ("activeLow", True),
        ("config", [pull]),
    ]


@pytest.mark.parametrize("create", [_create_board, _create_element])
def test_creating_leaves_the_project_valid_and_the_other_files_as_they_were(
    create: Create,
) -> None:
    before = _project()

    files = _applied(create())

    assert _errors(files) == []
    others = (MANIFEST, VARS, SCENE)
    assert {path: files[path] for path in others} == {path: before[path] for path in others}


@pytest.mark.parametrize(
    ("create", "missing"),
    [
        (_create_board, "file"),
        (_create_board, "id"),
        (_create_board, "name"),
        (_create_board, "model"),
        (_create_element, "file"),
        (_create_element, "id"),
        (_create_element, "name"),
        (_create_element, "board"),
        (_create_element, "type"),
    ],
)
def test_creating_without_what_the_new_thing_must_have_is_refused(
    create: Create, missing: str
) -> None:
    operation = {name: value for name, value in create().items() if name != missing}

    assert _refused(operation) == [(CoreErrorCode.SCHEMA_MISSING_FIELD, {"field": missing}, None)]


@pytest.mark.parametrize(
    ("operation", "field"),
    [
        (_create_board(pin=4), "pin"),
        (_create_board(type="digital_output"), "type"),
        (_create_board(board=PI), "board"),
        (_create_element(model="rpi4b"), "model"),
        (_create_element(initial=1), "initial"),
        (_create_element(element=LED), "element"),
    ],
)
def test_creating_with_a_field_of_another_operation_is_refused(
    operation: dict[str, object], field: str
) -> None:
    assert _refused(operation) == [(CoreErrorCode.SCHEMA_UNEXPECTED_FIELD, {"field": field}, None)]


@pytest.mark.parametrize("create", [_create_board, _create_element])
@pytest.mark.parametrize("taken", [PROJECT, HARDWARE_ID, PI, LED, CLIP])
def test_creating_with_an_id_anything_in_the_project_has_is_refused(
    create: Create, taken: str
) -> None:
    assert _refused({**create(), "id": taken}) == [
        (CoreErrorCode.ID_DUPLICATE, {"id": taken}, None)
    ]


@pytest.mark.parametrize("create", [_create_board, _create_element])
def test_creating_in_a_file_that_is_not_of_hardware_is_refused(create: Create) -> None:
    assert _refused({**create(), "file": VARS_ID}) == [
        (CoreErrorCode.OPERATION_WRONG_FILE_KIND, {"path": "shop.vars", "extension": ".hw"}, None)
    ]
    assert _refused({**create(), "file": NEW}) == [
        (CoreErrorCode.OPERATION_UNKNOWN_FILE, {"id": NEW}, None)
    ]


@pytest.mark.parametrize(
    ("operation", "expected"),
    [
        (_create_board(model="Raspberry Pi 4"), [("schema.invalid_value", "boards[1].model")]),
        (_create_element(type="text"), [("schema.not_allowed", "elements[2].type")]),
        (_create_element(pin=-1), [("schema.below_minimum", "elements[2].pin")]),
        (
            {name: value for name, value in _create_element().items() if name != "pin"},
            [("schema.missing_field", "elements[2].pin")],
        ),
        (_create_element(bus="i2c1"), [("schema.unexpected_field", "elements[2].bus")]),
        (
            _create_element(type="pwm_output", activeLow=True),
            [("schema.unexpected_field", "elements[2].activeLow")],
        ),
        (
            _create_element(type="i2c_device"),
            [
                ("schema.missing_field", "elements[2].address"),
                ("schema.missing_field", "elements[2].bus"),
                ("schema.unexpected_field", "elements[2].pin"),
            ],
        ),
        (
            _create_element(config=[{"name": "pull"}]),
            [("schema.missing_field", "config[0].value")],
        ),
    ],
)
def test_a_new_thing_with_a_problem_of_its_own_is_refused_pointing_at_no_file(
    operation: dict[str, object], expected: list[tuple[str, str]]
) -> None:
    result = apply_operation(_project(), operation)

    assert result.value is None
    assert [(issue.code.value, issue.params.get("field")) for issue in result.issues] == expected
    assert {issue.location for issue in result.issues} == {None}


@pytest.mark.parametrize(
    "operation",
    [
        _create_board(model="unknown-board"),
        _create_element(pin=18),
        _create_element(pin=999),
        _create_element(board=NEW),
        _create_element(type="pwm_output", pin=12, config=[{"name": "frequencyHz", "value": 0}]),
    ],
    ids=["no profile", "pin taken", "no such pin", "no such board", "outside the driver"],
)
def test_what_depends_on_the_rest_of_the_project_is_created_and_the_project_says_so(
    operation: dict[str, object],
) -> None:
    assert _errors(_applied(operation)) != []


def test_an_i2c_device_is_created_with_its_bus_and_its_address() -> None:
    device = {"name": "Expander", "board": PI, "type": "i2c_device", "bus": "i2c1", "address": 32}

    files = _applied({"op": "create_element", "file": HARDWARE_ID, "id": NEW, **device})

    assert _listed(files, "elements")[-1] == {"id": NEW, **device}


# --- Changing ------------------------------------------------------------------------------


def test_a_board_is_renamed_and_given_another_model() -> None:
    files = _applied({"op": "set_board", "board": PI, "name": "Main", "model": "rpi5"})

    assert _listed(files, "boards") == [{"id": PI, "name": "Main", "model": "rpi5"}]


def test_a_board_takes_no_field_of_an_element_and_has_nothing_to_clear() -> None:
    assert _refused({"op": "set_board", "board": PI, "pin": 4}) == [
        (CoreErrorCode.SCHEMA_UNEXPECTED_FIELD, {"field": "pin"}, None)
    ]
    assert _refused({"op": "set_board", "board": PI, "clear": []}) == [
        (CoreErrorCode.SCHEMA_UNEXPECTED_FIELD, {"field": "clear"}, None)
    ]


def test_an_element_is_renamed_moved_to_another_pin_and_nothing_else_changes() -> None:
    files = _applied(_set_element(name="Window", pin=12))

    assert _listed(files, "elements")[0] == {
        "id": LED,
        "name": "Window",
        "board": PI,
        "type": "pwm_output",
        "pin": 12,
        "config": [{"name": "frequencyHz", "value": 500}],
    }
    assert _listed(files, "elements")[1] == _listed(_project(), "elements")[1]


def test_a_configuration_given_replaces_the_one_the_element_had_whole() -> None:
    files = _applied(_set_element(SENSOR, config=[{"name": "debounceMs", "value": 50.0}]))
    again = _applied(_set_element(SENSOR, config=[{"name": "pull", "value": "up"}]), files)

    assert _listed(files, "elements")[1]["config"] == [{"name": "debounceMs", "value": 50}]
    assert _listed(again, "elements")[1]["config"] == [{"name": "pull", "value": "up"}]
    assert b"50.0" not in files[HARDWARE]


def test_a_configuration_is_taken_away_with_clear() -> None:
    files = _applied(_set_element(clear=["config"]))

    assert "config" not in _listed(files, "elements")[0]


def test_an_element_wired_to_a_board_there_is_not_is_taken_and_the_project_says_so() -> None:
    files = _applied(_set_element(board=NEW))

    assert _listed(files, "elements")[0]["board"] == NEW
    assert _errors(files) != []


def test_a_type_changed_alone_is_refused_when_the_element_has_what_the_new_one_does_not_take() -> (
    None
):
    found = _refused(_set_element(SENSOR, type="i2c_device"))

    assert [(code.value, params["field"]) for code, params, _ in found] == [
        ("schema.missing_field", "elements[1].address"),
        ("schema.missing_field", "elements[1].bus"),
        ("schema.unexpected_field", "elements[1].pin"),
    ]


def test_a_type_changed_with_what_it_needs_and_without_what_it_does_not_take_keeps_the_id() -> None:
    change = _set_element(
        SENSOR, type="i2c_device", bus="i2c1", address=32, clear=["pin", "config"]
    )

    files = _applied(change)

    assert _listed(files, "elements")[1] == {
        "id": SENSOR,
        "name": "Sensor",
        "board": PI,
        "type": "i2c_device",
        "bus": "i2c1",
        "address": 32,
    }


def test_a_type_between_two_that_take_the_same_fields_is_changed_alone() -> None:
    files = _applied(_set_element(SENSOR, type="digital_output"))

    assert _listed(files, "elements")[1]["type"] == "digital_output"


def test_a_type_of_a_variable_is_no_type_of_an_element() -> None:
    found = _refused(_set_element(type="integer"))

    assert [(code.value, pointer) for code, _, pointer in found] == [
        ("schema.not_allowed", "/elements/0/type")
    ]


def test_an_element_with_a_problem_of_its_own_is_changed_in_what_is_not_the_problem() -> None:
    files = _project()
    odd = {"id": LED, "name": "LED", "board": PI, "type": "pwm_output", "pin": 18, "bus": "i2c1"}
    files[HARDWARE] = _file("hardware", HARDWARE_ID, boards=[], elements=[odd])

    renamed = _applied(_set_element(name="Window"), files)
    fixed = _applied(_set_element(clear=["bus"]), renamed)

    assert _listed(fixed, "elements") == [
        {"id": LED, "name": "Window", "board": PI, "type": "pwm_output", "pin": 18}
    ]


@pytest.mark.parametrize("field", ["name", "board", "type"])
def test_what_an_element_must_have_cannot_be_cleared(field: str) -> None:
    found = _refused(_set_element(clear=[field]))

    assert [code for code, _, _ in found] in (
        [CoreErrorCode.SCHEMA_UNEXPECTED_FIELD],
        [CoreErrorCode.SCHEMA_NOT_ALLOWED],
    )


def test_a_number_json_does_not_have_inside_a_configuration_is_refused_saying_where() -> None:
    config = [{"name": "frequencyHz", "value": float("nan")}]

    assert _refused(_set_element(config=config)) == [
        (CoreErrorCode.SCHEMA_EXPECTED_NUMBER, {"field": "config[0].value"}, None)
    ]


def test_an_element_left_as_it_is_gives_back_the_files_it_was_given() -> None:
    files = _project()

    result = apply_operation(files, _set_element(pin=18))

    assert result.value is files


def test_a_board_is_no_element_and_an_element_no_board() -> None:
    assert _refused({"op": "set_element", "element": PI, "name": "x"}) == [
        (CoreErrorCode.OPERATION_UNKNOWN_ELEMENT, {"id": PI}, None)
    ]
    assert _refused({"op": "delete_board", "board": LED}) == [
        (CoreErrorCode.OPERATION_UNKNOWN_BOARD, {"id": LED}, None)
    ]


# --- Deleting ------------------------------------------------------------------------------


def test_an_element_nothing_uses_is_deleted_and_the_project_stays_valid() -> None:
    files = _applied({"op": "delete_element", "element": SENSOR})

    assert [element["id"] for element in _listed(files, "elements")] == [LED]
    assert _errors(files) == []


def test_an_element_a_sequence_uses_is_deleted_and_the_project_is_left_with_the_problem() -> None:
    files = _applied({"op": "delete_element", "element": LED})

    assert [element["id"] for element in _listed(files, "elements")] == [SENSOR]
    assert _errors(files) != []


def test_a_board_with_elements_is_deleted_and_they_are_left_wired_to_none() -> None:
    files = _applied({"op": "delete_board", "board": PI})

    assert _listed(files, "boards") == []
    assert len(_listed(files, "elements")) == 2
    assert _errors(files) != []


@pytest.mark.parametrize(
    "operation",
    [
        {"op": "delete_board", "board": PI, "name": "x"},
        {"op": "delete_element", "element": LED, "clear": []},
        {"op": "delete_element", "element": LED, "pin": 1},
    ],
)
def test_deleting_takes_no_other_field(operation: dict[str, object]) -> None:
    assert [code for code, _, _ in _refused(operation)] == [CoreErrorCode.SCHEMA_UNEXPECTED_FIELD]


def test_a_hardware_file_with_no_list_of_elements_takes_none_and_says_what_it_lacks() -> None:
    files = _project()
    files[HARDWARE] = _file("hardware", HARDWARE_ID, boards=[])

    found = _refused(_create_element(), files)

    assert [(code.value, params.get("field")) for code, params, _ in found] == [
        ("schema.missing_field", "elements")
    ]


def test_a_whole_number_given_with_a_fraction_is_the_integer_it_means() -> None:
    moved = _applied(_set_element(pin=12.0))
    created = _applied(_create_element(pin=27.0))
    device = _set_element(SENSOR, type="i2c_device", bus="i2c1", address=32.0)
    wired = _applied({**device, "clear": ["pin", "config"]})

    assert _listed(moved, "elements")[0]["pin"] == 12
    assert _listed(created, "elements")[-1]["pin"] == 27
    assert _listed(wired, "elements")[1]["address"] == 32
    assert all(b".0" not in files[HARDWARE] for files in (moved, created, wired))


def test_a_pin_that_is_no_whole_number_is_refused_as_not_an_operation() -> None:
    assert _refused(_set_element(pin=12.5)) == [
        (CoreErrorCode.SCHEMA_EXPECTED_INTEGER, {"field": "pin"}, None)
    ]
