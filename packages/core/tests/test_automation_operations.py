"""The operations that change what an ``.evt``, a ``.sched`` and an ``.auto`` file say, and
the one that creates an automation (``docs/specs/operations.md``)."""

import json
from pathlib import PurePosixPath
from uuid import UUID

from primum_core.errors import CoreErrorCode, Issue
from primum_core.json_values import as_object
from primum_core.operations import apply_operation

type Files = dict[PurePosixPath, bytes]
type Found = list[tuple[CoreErrorCode, dict[str, object], str | None]]

MANIFEST = PurePosixPath("project.json")
DOOR = PurePosixPath("door.evt")
HOURS = PurePosixPath("hours.sched")
GREET = PurePosixPath("greet.auto")
PROJECT, DOOR_ID, HOURS_ID, GREET_ID, SENSOR, SHOW, NEW = (str(UUID(int=n)) for n in range(1, 8))
WEEK = ["mon", "tue", "wed", "thu", "fri"]


def _file(kind: str, id_: str, **fields: object) -> bytes:
    return json.dumps({"id": id_, "kind": kind, "schemaVersion": 1, **fields}).encode()


def _project(**automation: object) -> Files:
    """An event of a sensor, a schedule with a time and a window, and an automation the
    event starts, during the schedule, that starts a sequence and counts the visit."""
    do = [
        {"action": "start_sequence", "sequence": SHOW},
        {"action": "increment_variable", "variable": "visits"},
    ]
    said: dict[str, object] = {"name": "Greet", "when": [DOOR_ID], "during": [HOURS_ID], "do": do}
    return {
        MANIFEST: _file("project", PROJECT, name="Shop window"),
        DOOR: _file("event", DOOR_ID, name="Door", source="element", element=SENSOR, trigger="on"),
        HOURS: _file(
            "schedule",
            HOURS_ID,
            name="Hours",
            times=[{"days": WEEK, "at": "20:30"}],
            windows=[{"days": WEEK, "from": "10:00", "to": "20:30"}],
        ),
        GREET: _file("automation", GREET_ID, **{**said, **automation}),
    }


def _read(files: Files, path: PurePosixPath) -> dict[str, object]:
    return dict(as_object(json.loads(files[path])))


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


def test_set_event_changes_what_the_event_says_and_leaves_the_other_files_as_they_were() -> None:
    before = _project()

    files = _applied({"op": "set_event", "event": DOOR_ID, "name": "Back door", "trigger": "off"})

    after = _read(files, DOOR)
    assert (after["name"], after["trigger"], after["element"]) == ("Back door", "off", SENSOR)
    assert list(after) == ["id", "kind", "schemaVersion", "name", "source", "element", "trigger"]
    assert all(files[path] == content for path, content in before.items() if path != DOOR)


def test_set_event_to_another_source_goes_with_what_that_source_takes() -> None:
    alone = _refused({"op": "set_event", "event": DOOR_ID, "source": "ui"})
    files = _applied(
        {"op": "set_event", "event": DOOR_ID, "source": "ui", "clear": ["element", "trigger"]}
    )
    back = _refused({"op": "set_event", "event": DOOR_ID, "source": "element"}, files)

    assert alone == [
        (CoreErrorCode.SCHEMA_UNEXPECTED_FIELD, {"field": "element"}, "/element"),
        (CoreErrorCode.SCHEMA_UNEXPECTED_FIELD, {"field": "trigger"}, "/trigger"),
    ]
    assert list(_read(files, DOOR)) == ["id", "kind", "schemaVersion", "name", "source"]
    assert back == [
        (CoreErrorCode.SCHEMA_MISSING_FIELD, {"field": "element"}, ""),
        (CoreErrorCode.SCHEMA_MISSING_FIELD, {"field": "trigger"}, ""),
    ]


def test_set_event_does_not_ask_whether_its_element_is_there() -> None:
    files = _applied({"op": "set_event", "event": DOOR_ID, "element": NEW})

    assert _read(files, DOOR)["element"] == NEW


def test_set_event_names_an_event_file_and_no_other() -> None:
    schedule = _refused({"op": "set_event", "event": HOURS_ID, "name": "Door"})
    nothing = _refused({"op": "set_event", "event": NEW, "name": "Door"})

    wrong = {"path": "hours.sched", "extension": ".evt"}
    assert schedule == [(CoreErrorCode.OPERATION_WRONG_FILE_KIND, wrong, None)]
    assert nothing == [(CoreErrorCode.OPERATION_UNKNOWN_FILE, {"id": NEW}, None)]


def test_set_schedule_gives_its_times_and_its_windows_whole() -> None:
    times = [{"days": ["sat"], "at": "09:00"}, {"days": ["sun"], "at": "11:00"}]

    files = _applied({"op": "set_schedule", "schedule": HOURS_ID, "times": times})

    after = _read(files, HOURS)
    assert after["times"] == times
    assert after["windows"] == [{"days": WEEK, "from": "10:00", "to": "20:30"}]


def test_set_schedule_takes_its_times_or_its_windows_away() -> None:
    files = _applied({"op": "set_schedule", "schedule": HOURS_ID, "clear": ["times", "windows"]})

    assert list(_read(files, HOURS)) == ["id", "kind", "schemaVersion", "name"]


def test_set_schedule_refuses_a_time_that_is_none_and_a_window_that_never_opens() -> None:
    late = _refused(
        {"op": "set_schedule", "schedule": HOURS_ID, "times": [{"days": ["sat"], "at": "25:00"}]}
    )
    no_days = _refused(
        {
            "op": "set_schedule",
            "schedule": HOURS_ID,
            "times": [{"days": list[str](), "at": "09:00"}],
        }
    )
    empty = _refused(
        {
            "op": "set_schedule",
            "schedule": HOURS_ID,
            "windows": [{"days": ["sat"], "from": "09:00", "to": "09:00"}],
        }
    )

    assert late == [(CoreErrorCode.SCHEMA_INVALID_VALUE, {"field": "times[0].at"}, None)]
    assert no_days == [
        (CoreErrorCode.SCHEMA_TOO_FEW_ITEMS, {"field": "times[0].days", "min": 1}, None)
    ]
    assert empty == [(CoreErrorCode.SCHEDULE_WINDOW_EMPTY, {"from": "09:00"}, "/windows/0")]


def test_set_schedule_is_not_blamed_for_a_window_that_was_already_empty() -> None:
    files = _project()
    files[HOURS] = _file(
        "schedule", HOURS_ID, name="Hours", windows=[{"days": WEEK, "from": "10:00", "to": "10:00"}]
    )

    after = _applied({"op": "set_schedule", "schedule": HOURS_ID, "name": "Opening hours"}, files)

    assert _read(after, HOURS)["name"] == "Opening hours"


def test_set_automation_changes_what_it_says_and_gives_what_it_does_whole() -> None:
    do = [{"action": "set_variable", "variable": "open", "value": True}]

    files = _applied(
        {
            "op": "set_automation",
            "automation": GREET_ID,
            "enabled": False,
            "if": "visits < 5 and not closed",
            "do": do,
        }
    )

    after = _read(files, GREET)
    assert (after["enabled"], after["if"], after["do"]) == (False, "visits < 5 and not closed", do)
    assert list(after) == [
        "id",
        "kind",
        "schemaVersion",
        "name",
        "enabled",
        "when",
        "during",
        "if",
        "do",
    ]


def test_set_automation_takes_away_its_condition_and_its_schedules_but_not_what_it_needs() -> None:
    files = _applied({"op": "set_automation", "automation": GREET_ID, "clear": ["during"]})
    needed = _refused({"op": "set_automation", "automation": GREET_ID, "clear": ["do"]})
    none = _refused({"op": "set_automation", "automation": GREET_ID, "when": []})

    assert "during" not in _read(files, GREET)
    assert [code for code, _, _ in needed] == [CoreErrorCode.SCHEMA_NOT_ALLOWED]
    assert [(code, place) for code, _, place in none] == [
        (CoreErrorCode.SCHEMA_TOO_FEW_ITEMS, "/when")
    ]


def test_set_automation_refuses_an_action_without_what_it_needs_or_with_what_it_does_not_take() -> (
    None
):
    bare = _refused(
        {"op": "set_automation", "automation": GREET_ID, "do": [{"action": "start_sequence"}]}
    )
    mixed = _refused(
        {
            "op": "set_automation",
            "automation": GREET_ID,
            "do": [{"action": "stop_sequence", "sequence": SHOW, "variable": "visits"}],
        }
    )

    assert bare == [(CoreErrorCode.SCHEMA_MISSING_FIELD, {"field": "do[0].sequence"}, "/do/0")]
    assert mixed == [
        (CoreErrorCode.SCHEMA_UNEXPECTED_FIELD, {"field": "do[0].variable"}, "/do/0/variable")
    ]


def test_set_automation_refuses_a_condition_that_cannot_be_read_and_takes_one_with_any_name() -> (
    None
):
    unread = _refused({"op": "set_automation", "automation": GREET_ID, "if": "visits <"})
    files = _applied({"op": "set_automation", "automation": GREET_ID, "if": "nobody_knows > 3"})

    assert [(code, place) for code, _, place in unread] == [
        (CoreErrorCode.EXPRESSION_SYNTAX, "/if")
    ]
    assert _read(files, GREET)["if"] == "nobody_knows > 3"


def test_set_automation_is_not_blamed_for_a_condition_that_was_already_unreadable() -> None:
    files = _project(**{"if": "visits <"})

    after = _applied({"op": "set_automation", "automation": GREET_ID, "name": "Welcome"}, files)

    assert _read(after, GREET)["name"] == "Welcome"


def test_create_file_makes_an_automation_with_what_starts_it_and_what_it_does() -> None:
    do = [{"action": "stop_sequence", "sequence": SHOW}]
    create = {"op": "create_file", "id": NEW, "path": "rules/close.auto", "name": "Close"}

    files = _applied({**create, "when": [HOURS_ID], "do": do})

    assert _read(files, PurePosixPath("rules/close.auto")) == {
        "id": NEW,
        "kind": "automation",
        "schemaVersion": 1,
        "name": "Close",
        "when": [HOURS_ID],
        "do": do,
    }


def test_create_file_of_an_automation_refuses_one_that_would_not_read_or_act() -> None:
    create = {"op": "create_file", "id": NEW, "path": "close.auto", "name": "Close"}
    stop = {"action": "stop_sequence", "sequence": SHOW}

    nothing = _refused({**create, "when": [], "do": [stop]})
    bare = _refused({**create, "when": [HOURS_ID], "do": [{"action": "stop_sequence"}]})

    assert [(code, params.get("field")) for code, params, _ in nothing] == [
        (CoreErrorCode.SCHEMA_TOO_FEW_ITEMS, "when")
    ]
    assert bare == [(CoreErrorCode.SCHEMA_MISSING_FIELD, {"field": "do[0].sequence"}, None)]


def test_create_file_of_another_kind_takes_neither_what_starts_it_nor_what_it_does() -> None:
    create = {"op": "create_file", "id": NEW, "path": "late.sched", "name": "Late"}

    refused = _refused({**create, "when": [DOOR_ID]})

    assert refused == [(CoreErrorCode.SCHEMA_UNEXPECTED_FIELD, {"field": "when"}, None)]


def test_a_list_given_whole_is_judged_as_new_whatever_the_one_it_replaces_had() -> None:
    files = _project(do=[{"action": "start_sequence"}])
    files[HOURS] = _file(
        "schedule", HOURS_ID, name="Hours", windows=[{"days": WEEK, "from": "10:00", "to": "10:00"}]
    )

    bare = _refused(
        {"op": "set_automation", "automation": GREET_ID, "do": [{"action": "stop_sequence"}]}, files
    )
    empty = _refused(
        {
            "op": "set_schedule",
            "schedule": HOURS_ID,
            "windows": [{"days": ["sat"], "from": "10:00", "to": "10:00"}],
        },
        files,
    )

    assert bare == [(CoreErrorCode.SCHEMA_MISSING_FIELD, {"field": "do[0].sequence"}, "/do/0")]
    assert empty == [(CoreErrorCode.SCHEDULE_WINDOW_EMPTY, {"from": "10:00"}, "/windows/0")]


def test_a_condition_too_long_is_said_once() -> None:
    long = " or ".join(["visits > 0"] * 40)

    issues = _refused({"op": "set_automation", "automation": GREET_ID, "if": long})

    assert [(code, place) for code, _, place in issues] == [(CoreErrorCode.SCHEMA_TOO_LONG, "/if")]


def test_a_list_given_empty_is_a_list_taken_away() -> None:
    files = _applied({"op": "set_schedule", "schedule": HOURS_ID, "times": [], "windows": []})

    assert list(_read(files, HOURS)) == ["id", "kind", "schemaVersion", "name"]


def test_what_is_named_is_written_as_an_id_is() -> None:
    upper = str.upper
    do = [{"action": "start_sequence", "sequence": upper(NEW)}]

    files = _applied({"op": "set_event", "event": DOOR_ID, "element": upper(NEW)})
    files = _applied(
        {
            "op": "set_automation",
            "automation": GREET_ID,
            "when": [upper(DOOR_ID)],
            "during": [upper(HOURS_ID)],
            "do": [*do, {"action": "stop_sequence", "sequence": upper(SHOW)}],
        },
        files,
    )
    made = _applied(
        {
            "op": "create_file",
            "id": NEW,
            "path": "late.auto",
            "name": "Late",
            "when": [upper(DOOR_ID)],
            "do": do,
        },
        files,
    )

    greet = _read(files, GREET)
    assert _read(files, DOOR)["element"] == NEW
    assert (greet["when"], greet["during"]) == ([DOOR_ID], [HOURS_ID])
    assert greet["do"] == [
        {"action": "start_sequence", "sequence": NEW},
        {"action": "stop_sequence", "sequence": SHOW},
    ]
    late = _read(made, PurePosixPath("late.auto"))
    assert (late["when"], late["do"]) == ([DOOR_ID], [{**do[0], "sequence": NEW}])


def test_create_file_makes_an_automation_with_all_it_may_say_from_the_start() -> None:
    files = _applied(
        {
            "op": "create_file",
            "id": NEW,
            "path": "late.auto",
            "name": "Late",
            "enabled": False,
            "when": [DOOR_ID],
            "during": [HOURS_ID],
            "if": "visits > 0",
            "do": [{"action": "start_sequence", "sequence": SHOW}],
        }
    )
    unreadable = _refused(
        {
            "op": "create_file",
            "id": NEW,
            "path": "late.auto",
            "name": "Late",
            "when": [DOOR_ID],
            "if": "visits >",
            "do": [{"action": "start_sequence", "sequence": SHOW}],
        }
    )
    other = _refused(
        {"op": "create_file", "id": NEW, "path": "late.sched", "name": "Late", "enabled": True}
    )

    late = _read(files, PurePosixPath("late.auto"))
    assert list(late) == [
        "id", "kind", "schemaVersion", "name", "enabled", "when", "during", "if", "do"
    ]  # fmt: skip
    assert (late["enabled"], late["during"], late["if"]) == (False, [HOURS_ID], "visits > 0")
    assert [code for code, _, _ in unreadable] == [CoreErrorCode.EXPRESSION_SYNTAX]
    assert other == [(CoreErrorCode.SCHEMA_UNEXPECTED_FIELD, {"field": "enabled"}, None)]


def test_create_file_takes_a_list_it_may_be_without_given_empty_as_not_given() -> None:
    files = _applied(
        {
            "op": "create_file",
            "id": NEW,
            "path": "late.auto",
            "name": "Late",
            "when": [DOOR_ID],
            "during": [],
            "do": [{"action": "start_sequence", "sequence": SHOW}],
        }
    )
    nothing_starts_it = _refused(
        {
            "op": "create_file",
            "id": NEW,
            "path": "late.auto",
            "name": "Late",
            "when": [],
            "do": [{"action": "start_sequence", "sequence": SHOW}],
        }
    )

    assert "during" not in _read(files, PurePosixPath("late.auto"))
    assert nothing_starts_it == [
        (CoreErrorCode.SCHEMA_TOO_FEW_ITEMS, {"field": "when", "min": 1}, None)
    ]


def test_a_condition_given_is_judged_as_new_whatever_the_one_before_had() -> None:
    files = _project(**{"if": "visits <"})

    issues = _refused({"op": "set_automation", "automation": GREET_ID, "if": "closed <"}, files)

    assert [(code, place) for code, _, place in issues] == [
        (CoreErrorCode.EXPRESSION_SYNTAX, "/if")
    ]
