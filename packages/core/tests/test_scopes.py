"""Names of constants and variables: visible by folder, exported and imported, used."""

from pathlib import PurePosixPath
from uuid import UUID

import pytest

from primum_core.errors import CoreErrorCode, Severity
from primum_core.workspace import folder_names, sequence_names
from project_builder import Ids, Project


def _variable(ids: Ids, number: int, name: str, **fields: object) -> dict[str, object]:
    return {"id": ids(number), "name": name, "type": "integer", "initial": 0, **fields}


def _automation(project: Project, ids: Ids, path: str, **fields: object) -> Project:
    project.add("start.evt", "event", ids(30), name="Start", source="ui")
    document: dict[str, object] = {
        "name": "Count",
        "when": [ids(30)],
        "do": [{"action": "increment_variable", "variable": "visits"}],
        **fields,
    }
    return project.add(path, "automation", ids(31), **document)


def test_a_file_sees_the_names_of_its_folder_and_of_the_folders_above(
    project: Project, ids: Ids
) -> None:
    project.add(
        "shop.vars", "variables", ids(10), constants=[], variables=[_variable(ids, 11, "visits")]
    )
    _automation(project, ids, "scenes/night/count.auto")

    assert project.found() == []


def test_a_file_never_sees_the_names_of_a_sibling_or_child_folder(
    project: Project, ids: Ids
) -> None:
    project.add(
        "scenes/scenes.vars",
        "variables",
        ids(10),
        constants=[],
        variables=[_variable(ids, 11, "visits")],
    )
    _automation(project, ids, "count.auto")

    assert project.found(severity=Severity.ERROR) == [
        (CoreErrorCode.NAME_UNKNOWN, {"name": "visits"}, "count.auto", "/do/0/variable")
    ]


def test_a_name_defined_again_in_an_inner_folder_is_an_error(project: Project, ids: Ids) -> None:
    project.add(
        "shop.vars", "variables", ids(10), constants=[], variables=[_variable(ids, 11, "visits")]
    )
    project.add(
        "scenes/scenes.vars",
        "variables",
        ids(12),
        constants=[],
        variables=[_variable(ids, 13, "visits")],
    )
    _automation(project, ids, "count.auto")

    assert project.found(severity=Severity.ERROR) == [
        (
            CoreErrorCode.NAME_REDEFINED,
            {"name": "visits", "other": "shop.vars"},
            "scenes/scenes.vars",
            "/variables/0",
        )
    ]


def test_a_name_defined_twice_in_the_same_folder_is_an_error(project: Project, ids: Ids) -> None:
    project.add(
        "a.vars", "variables", ids(10), constants=[], variables=[_variable(ids, 11, "visits")]
    )
    project.add(
        "b.vars",
        "variables",
        ids(12),
        constants=[{"id": ids(13), "name": "visits", "type": "text", "value": "x"}],
        variables=[],
    )
    _automation(project, ids, "count.auto")

    assert project.found(severity=Severity.ERROR) == [
        (
            CoreErrorCode.NAME_REDEFINED,
            {"name": "visits", "other": "a.vars"},
            "b.vars",
            "/constants/0",
        )
    ]


def test_an_exported_name_is_used_after_importing_it(project: Project, ids: Ids) -> None:
    project.add(
        "counters/counters.vars",
        "variables",
        ids(10),
        constants=[],
        variables=[_variable(ids, 11, "visits")],
        exports=["visits"],
    )
    project.add(
        "scenes/scenes.vars",
        "variables",
        ids(12),
        constants=[],
        variables=[],
        imports=[{"from": ids(10), "name": "visits"}],
    )
    _automation(project, ids, "scenes/count.auto")

    assert project.found() == []


def test_importing_a_name_the_file_does_not_export_is_an_error(project: Project, ids: Ids) -> None:
    project.add(
        "counters/counters.vars",
        "variables",
        ids(10),
        constants=[],
        variables=[_variable(ids, 11, "visits"), _variable(ids, 14, "hidden")],
        exports=["visits"],
    )
    project.add(
        "scenes/scenes.vars",
        "variables",
        ids(12),
        constants=[],
        variables=[],
        imports=[{"from": ids(10), "name": "hidden"}, {"from": ids(10), "name": "missing"}],
    )
    _automation(project, ids, "scenes/count.auto")

    errors = project.found(severity=Severity.ERROR)
    assert (
        CoreErrorCode.NAME_NOT_EXPORTED,
        {"name": "hidden"},
        "scenes/scenes.vars",
        "/imports/0/name",
    ) in errors
    assert (
        CoreErrorCode.NAME_UNKNOWN,
        {"name": "missing"},
        "scenes/scenes.vars",
        "/imports/1/name",
    ) in errors


def test_exporting_a_name_the_file_does_not_define_is_an_error(project: Project, ids: Ids) -> None:
    project.add(
        "shop.vars",
        "variables",
        ids(10),
        constants=[],
        variables=[_variable(ids, 11, "visits")],
        exports=["ghost"],
    )
    _automation(project, ids, "count.auto")

    assert project.found(severity=Severity.ERROR) == [
        (CoreErrorCode.NAME_UNKNOWN, {"name": "ghost"}, "shop.vars", "/exports/0")
    ]


def test_a_constant_cannot_be_changed(project: Project, ids: Ids) -> None:
    project.add(
        "shop.vars",
        "variables",
        ids(10),
        constants=[{"id": ids(11), "name": "visits", "type": "integer", "value": 1}],
        variables=[],
    )
    _automation(project, ids, "count.auto")

    assert project.found(severity=Severity.ERROR) == [
        (CoreErrorCode.NAME_NOT_A_VARIABLE, {"name": "visits"}, "count.auto", "/do/0/variable")
    ]


def test_only_a_numeric_variable_is_incremented(project: Project, ids: Ids) -> None:
    project.add(
        "shop.vars",
        "variables",
        ids(10),
        constants=[],
        variables=[_variable(ids, 11, "visits", type="text", initial="")],
    )
    _automation(project, ids, "count.auto")

    assert project.found(severity=Severity.ERROR) == [
        (CoreErrorCode.VARIABLE_NOT_NUMERIC, {"name": "visits"}, "count.auto", "/do/0/variable")
    ]


def test_the_value_set_or_added_is_of_the_variables_type(project: Project, ids: Ids) -> None:
    project.add(
        "shop.vars", "variables", ids(10), constants=[], variables=[_variable(ids, 11, "visits")]
    )
    _automation(
        project,
        ids,
        "count.auto",
        do=[
            {"action": "set_variable", "variable": "visits", "value": "many"},
            {"action": "increment_variable", "variable": "visits", "value": 0.5},
        ],
    )

    assert project.found(severity=Severity.ERROR) == [
        (
            CoreErrorCode.VALUE_EXPECTED_INTEGER,
            {"field": "do[0].value"},
            "count.auto",
            "/do/0/value",
        ),
        (
            CoreErrorCode.VALUE_EXPECTED_INTEGER,
            {"field": "do[1].value"},
            "count.auto",
            "/do/1/value",
        ),
    ]


def test_a_name_nothing_uses_is_a_warning(project: Project, ids: Ids) -> None:
    project.add(
        "shop.vars",
        "variables",
        ids(10),
        constants=[],
        variables=[_variable(ids, 11, "visits"), _variable(ids, 12, "idle")],
    )
    _automation(project, ids, "count.auto")

    assert project.found(severity=Severity.WARNING) == [
        (CoreErrorCode.NAME_UNUSED, {"name": "idle"}, "shop.vars", "/variables/1")
    ]
    assert project.is_valid()


def test_a_word_of_a_condition_an_export_or_a_setting_count_as_uses(
    project: Project, ids: Ids
) -> None:
    project.add(
        "shop.vars",
        "variables",
        ids(10),
        constants=[{"id": ids(13), "name": "limit", "type": "integer", "value": 100}],
        variables=[
            _variable(ids, 11, "visits"),
            _variable(ids, 12, "shared"),
            _variable(ids, 14, "brightness", setting=True),
        ],
        exports=["shared"],
    )
    _automation(project, ids, "count.auto", **{"if": "visits < limit"})

    assert project.found() == []


def _shop(project: Project, ids: Ids) -> Project:
    return project.add(
        "shop.vars",
        "variables",
        ids(10),
        constants=[
            {"id": ids(13), "name": "limit", "type": "integer", "value": 100},
            {"id": ids(15), "name": "none", "type": "integer", "value": 0},
        ],
        variables=[
            _variable(ids, 11, "visits", setting=True),
            {"id": ids(12), "name": "paused", "type": "boolean", "initial": False, "setting": True},
        ],
        exports=["limit", "none"],
    )


@pytest.mark.parametrize(
    ("condition", "code", "params"),
    [
        ("visits <", CoreErrorCode.EXPRESSION_SYNTAX, {"position": 9, "found": "end"}),
        ("", CoreErrorCode.EXPRESSION_SYNTAX, {"position": 1, "found": "end"}),
        ("visits + paused > 1", CoreErrorCode.EXPRESSION_EXPECTED_NUMBER, {"operator": "+"}),
        ("visits and paused", CoreErrorCode.EXPRESSION_EXPECTED_BOOLEAN, {"operator": "and"}),
        ("visits == paused", CoreErrorCode.EXPRESSION_NOT_COMPARABLE, {"operator": "=="}),
        ("limit / none > 1", CoreErrorCode.EXPRESSION_DIVISION_BY_ZERO, {"operator": "/"}),
        ("visits + 1", CoreErrorCode.EXPRESSION_NOT_A_CONDITION, {}),
        ("visits < max_visits", CoreErrorCode.NAME_UNKNOWN, {"name": "max_visits"}),
    ],
)
def test_a_condition_must_read_fit_its_names_and_say_yes_or_no(
    project: Project, ids: Ids, condition: str, code: CoreErrorCode, params: dict[str, object]
) -> None:
    _automation(_shop(project, ids), ids, "count.auto", **{"if": condition})

    assert project.found(severity=Severity.ERROR) == [(code, params, "count.auto", "/if")]


def test_every_unknown_name_of_a_condition_is_reported(project: Project, ids: Ids) -> None:
    _automation(_shop(project, ids), ids, "count.auto", **{"if": "a < b and visits < a"})

    assert project.found(severity=Severity.ERROR) == [
        (CoreErrorCode.NAME_UNKNOWN, {"name": "a"}, "count.auto", "/if"),
        (CoreErrorCode.NAME_UNKNOWN, {"name": "b"}, "count.auto", "/if"),
    ]


@pytest.mark.parametrize("word", ["true", "false", "and", "or", "not", "True", "AND"])
def test_a_word_of_the_condition_language_cannot_be_a_name(
    project: Project, ids: Ids, word: str
) -> None:
    constant = {"id": ids(13), "name": word, "type": "boolean", "value": False}
    variable = {"id": ids(11), "name": word, "type": "boolean", "initial": False}
    project.add("a/shop.vars", "variables", ids(10), constants=[constant], variables=[])
    project.add("b/shop.vars", "variables", ids(12), constants=[], variables=[variable])

    assert project.found(severity=Severity.ERROR) == [
        (CoreErrorCode.NAME_RESERVED, {"name": word}, "a/shop.vars", "/constants/0/name"),
        (CoreErrorCode.NAME_RESERVED, {"name": word}, "b/shop.vars", "/variables/0/name"),
    ]


def test_a_name_that_only_starts_like_a_word_of_the_language_is_fine(
    project: Project, ids: Ids
) -> None:
    variables = [
        _variable(ids, 11, "order", setting=True),
        _variable(ids, 12, "notable", setting=True),
    ]
    project.add("shop.vars", "variables", ids(10), constants=[], variables=variables)

    assert project.found() == []


def test_an_unknown_name_in_a_condition_does_not_make_the_known_ones_unused(
    project: Project, ids: Ids
) -> None:
    project.add(
        "shop.vars",
        "variables",
        ids(10),
        constants=[{"id": ids(13), "name": "limit", "type": "integer", "value": 100}],
        variables=[_variable(ids, 11, "visits")],
    )
    _automation(project, ids, "count.auto", **{"if": "visits < limit and nope"})

    assert project.found() == [(CoreErrorCode.NAME_UNKNOWN, {"name": "nope"}, "count.auto", "/if")]


def test_a_condition_that_cannot_be_read_still_uses_the_names_in_it(
    project: Project, ids: Ids
) -> None:
    project.add(
        "shop.vars",
        "variables",
        ids(10),
        constants=[{"id": ids(13), "name": "limit", "type": "integer", "value": 100}],
        variables=[_variable(ids, 11, "visits")],
    )
    _automation(project, ids, "count.auto", **{"if": "visits < (limit"})

    assert [code for code, *_ in project.found()] == [CoreErrorCode.EXPRESSION_SYNTAX]


def test_a_word_inside_a_text_of_a_condition_is_not_a_use(project: Project, ids: Ids) -> None:
    project.add(
        "shop.vars",
        "variables",
        ids(10),
        constants=[{"id": ids(13), "name": "mode", "type": "text", "value": "night"}],
        variables=[_variable(ids, 11, "visits"), _variable(ids, 12, "idle")],
    )
    _automation(project, ids, "count.auto", **{"if": 'mode == "idle"'})

    assert project.found() == [
        (CoreErrorCode.NAME_UNUSED, {"name": "idle"}, "shop.vars", "/variables/1")
    ]


def test_parameters_are_the_innermost_scope(project: Project, ids: Ids) -> None:
    project.add(
        "shop.vars",
        "variables",
        ids(10),
        constants=[],
        variables=[_variable(ids, 11, "visits", setting=True)],
    )
    project.add(
        "blink.sec",
        "sequence",
        ids(20),
        name="Blink",
        parameters=[
            {"id": ids(21), "name": "visits", "type": "integer"},
            {"id": ids(22), "name": "times", "type": "integer"},
            {"id": ids(23), "name": "times", "type": "number"},
        ],
        tracks=[],
    )

    assert project.found(severity=Severity.ERROR) == [
        (
            CoreErrorCode.NAME_REDEFINED,
            {"name": "visits", "other": "shop.vars"},
            "blink.sec",
            "/parameters/0",
        ),
        (
            CoreErrorCode.NAME_REDEFINED,
            {"name": "times", "other": "blink.sec"},
            "blink.sec",
            "/parameters/2",
        ),
    ]


def test_importing_a_name_into_a_folder_above_its_definition_is_allowed(
    project: Project, ids: Ids
) -> None:
    project.add(
        "counters/counters.vars",
        "variables",
        ids(10),
        constants=[],
        variables=[_variable(ids, 11, "visits")],
        exports=["visits"],
    )
    project.add(
        "shop.vars",
        "variables",
        ids(12),
        constants=[],
        variables=[],
        imports=[{"from": ids(10), "name": "visits"}],
    )
    _automation(project, ids, "count.auto")

    assert project.found() == []


def test_a_redefinition_names_the_file_that_defines_the_name_not_the_one_that_imports_it(
    project: Project, ids: Ids
) -> None:
    project.add(
        "counters/counters.vars",
        "variables",
        ids(10),
        constants=[],
        variables=[_variable(ids, 11, "visits")],
        exports=["visits"],
    )
    project.add(
        "shop.vars",
        "variables",
        ids(12),
        constants=[],
        variables=[],
        imports=[{"from": ids(10), "name": "visits"}],
    )
    project.add(
        "scenes/scenes.vars",
        "variables",
        ids(13),
        constants=[],
        variables=[_variable(ids, 14, "visits", setting=True)],
    )
    _automation(project, ids, "count.auto")

    assert project.found(severity=Severity.ERROR) == [
        (
            CoreErrorCode.NAME_REDEFINED,
            {"name": "visits", "other": "counters/counters.vars"},
            "scenes/scenes.vars",
            "/variables/0",
        )
    ]


def test_a_stray_variable_on_an_action_that_takes_none_is_reported_once(
    project: Project, ids: Ids
) -> None:
    project.add("blink.sec", "sequence", ids(20), name="Blink", tracks=[])
    project.add("start.evt", "event", ids(30), name="Start", source="ui")
    project.add(
        "count.auto",
        "automation",
        ids(31),
        name="Count",
        when=[ids(30)],
        do=[{"action": "start_sequence", "sequence": ids(20), "variable": "ghost"}],
    )

    assert project.found() == [
        (
            CoreErrorCode.SCHEMA_UNEXPECTED_FIELD,
            {"field": "do[0].variable"},
            "count.auto",
            "/do/0/variable",
        )
    ]


@pytest.mark.parametrize(("value", "refused"), [(100, False), (0, False), (101, True), (-1, True)])
def test_a_value_set_outside_the_limits_of_the_variable_is_refused(
    project: Project, ids: Ids, value: int, refused: bool
) -> None:
    limited = {**_variable(ids, 11, "brightness"), "min": 0, "max": 100}
    project.add("shop.vars", "variables", ids(10), constants=[], variables=[limited])
    do = [{"action": "set_variable", "variable": "brightness", "value": value}]
    _automation(project, ids, "dim.auto", do=do)

    expected = [
        (
            CoreErrorCode.VARIABLE_SET_OUT_OF_RANGE,
            {"name": "brightness", "value": value},
            "dim.auto",
            "/do/0/value",
        )
    ]
    assert project.found(severity=Severity.ERROR) == (expected if refused else [])


def test_a_value_set_on_a_variable_limited_on_one_side_is_held_to_that_side(
    project: Project, ids: Ids
) -> None:
    limited = {**_variable(ids, 11, "visits"), "min": 0}
    project.add("shop.vars", "variables", ids(10), constants=[], variables=[limited])
    do = [
        {"action": "set_variable", "variable": "visits", "value": 10_000},
        {"action": "set_variable", "variable": "visits", "value": -1},
    ]
    _automation(project, ids, "count.auto", do=do)

    assert [pointer for _, _, _, pointer in project.found(severity=Severity.ERROR)] == [
        "/do/1/value"
    ]


def _names(project: Project, ids: Ids, sequence: int) -> list[tuple[str, str, str]]:
    taken = sequence_names(project.files)[UUID(ids(sequence))]
    return [(each.name, each.kind, each.value_type) for each in taken]


def _component(project: Project, ids: Ids, path: str, number: int) -> Project:
    parameters = [
        {"id": ids(number + 1), "name": "target", "type": "element"},
        {"id": ids(number + 2), "name": "level", "type": "number"},
    ]
    return project.add(path, "sequence", ids(number), name="Dim", parameters=parameters, tracks=[])


def test_a_sequence_may_take_its_parameters_and_the_names_its_folder_sees(
    project: Project, ids: Ids
) -> None:
    top = {"id": ids(12), "name": "top", "type": "number", "value": 80}
    project.add(
        "shop.vars",
        "variables",
        ids(10),
        constants=[top],
        variables=[_variable(ids, 11, "visits")],
    )
    hidden = _variable(ids, 21, "hidden")
    project.add("other/other.vars", "variables", ids(20), constants=[], variables=[hidden])
    _component(project, ids, "scenes/dim.sec", 40)
    project.add("show.sec", "sequence", ids(50), name="Show", tracks=[])

    assert _names(project, ids, 40) == [
        ("level", "parameter", "number"),
        ("top", "constant", "number"),
        ("visits", "variable", "integer"),
    ]
    assert _names(project, ids, 50) == [
        ("top", "constant", "number"),
        ("visits", "variable", "integer"),
    ]


def test_the_names_to_take_are_given_whatever_is_wrong_with_the_project(
    project: Project, ids: Ids
) -> None:
    project.add(
        "shop.vars", "variables", ids(10), constants=[], variables=[_variable(ids, 11, "visits")]
    )
    project.files[PurePosixPath("broken.vars")] = b"{"
    clip = {"id": ids(51), "atMs": 0, "durationMs": 0, "action": "on"}
    tracks = [{"element": ids(99), "clips": [clip]}]
    project.add("show.sec", "sequence", ids(50), name="Show", tracks=tracks)

    assert not project.is_valid()
    assert _names(project, ids, 50) == [("visits", "variable", "integer")]


def test_a_name_of_the_folder_that_an_element_parameter_has_is_not_one_to_take(
    project: Project, ids: Ids
) -> None:
    target = {"id": ids(12), "name": "target", "type": "number", "value": 80}
    project.add("shop.vars", "variables", ids(10), constants=[target], variables=[])
    _component(project, ids, "dim.sec", 40)

    # The parameter is the innermost scope: `target` is the element, never the constant.
    assert _names(project, ids, 40) == [("level", "parameter", "number")]


def test_each_folder_says_the_names_a_file_in_it_sees_whatever_is_wrong(
    project: Project, ids: Ids
) -> None:
    top = {"id": ids(12), "name": "top", "type": "number", "value": 80}
    project.add(
        "shop.vars",
        "variables",
        ids(10),
        constants=[top],
        variables=[_variable(ids, 11, "visits")],
    )
    inner = _variable(ids, 21, "inner")
    project.add("night/night.vars", "variables", ids(20), constants=[], variables=[inner])
    project.files[PurePosixPath("broken.vars")] = b"{"
    _automation(project, ids, "night/late/count.auto", **{"if": "unknown > 0"})

    seen = {
        folder.as_posix(): [(each.name, each.kind, each.value_type) for each in names]
        for folder, names in folder_names(project.files).items()
    }

    assert not project.is_valid()
    outer = [("top", "constant", "number"), ("visits", "variable", "integer")]
    assert seen == {".": outer, "night": [("inner", "variable", "integer"), *outer]}
