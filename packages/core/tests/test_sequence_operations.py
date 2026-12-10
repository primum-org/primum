"""The operations that change what a ``.sec`` file says of its sequence, add a clip to it,
change one and take one away (``docs/specs/operations.md``)."""

import json
from pathlib import PurePosixPath
from uuid import UUID

from primum_core.errors import CoreErrorCode, Issue
from primum_core.json_values import as_list, as_object
from primum_core.operations import apply_operation

type Files = dict[PurePosixPath, bytes]
type Found = list[tuple[CoreErrorCode, dict[str, object], str | None]]

MANIFEST = PurePosixPath("project.json")
HARDWARE = PurePosixPath("hardware.hw")
SCENE = PurePosixPath("scenes/evening.sec")
PROJECT, HARDWARE_ID, SCENE_ID, LED, LAMP, RISE, STAY, GLOW, NEW = (
    str(UUID(int=n)) for n in range(1, 10)
)


def _file(kind: str, id_: str, **fields: object) -> bytes:
    return json.dumps({"id": id_, "kind": kind, "schemaVersion": 1, **fields}).encode()


def _project(**sequence: object) -> Files:
    """A sequence that fades the LED up and leaves it on, and turns the lamp on."""
    level = {"name": "to", "value": 80}
    rise = {"id": RISE, "atMs": 0, "durationMs": 2000, "action": "fade", "arguments": [level]}
    stay = {"id": STAY, "atMs": 2000, "durationMs": 0, "action": "on"}
    glow = {"id": GLOW, "atMs": 500, "durationMs": 0, "action": "on"}
    tracks = [{"element": LED, "clips": [rise, stay]}, {"element": LAMP, "clips": [glow]}]
    fields: dict[str, object] = {"name": "Evening", "priority": 10, "tracks": tracks, **sequence}
    return {
        MANIFEST: _file("project", PROJECT, name="Shop window"),
        HARDWARE: _file("hardware", HARDWARE_ID, boards=[], elements=[]),
        SCENE: _file("sequence", SCENE_ID, **fields),
    }


def _sequence(files: Files) -> dict[str, object]:
    return dict(as_object(json.loads(files[SCENE])))


def _tracks(files: Files) -> list[tuple[object, list[object]]]:
    """Each track as its element and the ids of its clips."""
    tracks = [as_object(track) for track in as_list(_sequence(files)["tracks"])]
    return [
        (track["element"], [as_object(clip)["id"] for clip in as_list(track["clips"])])
        for track in tracks
    ]


def _clip(files: Files, track: int, index: int) -> dict[str, object]:
    clips = as_list(as_object(as_list(_sequence(files)["tracks"])[track])["clips"])
    return dict(as_object(clips[index]))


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


def _new_clip(**fields: object) -> dict[str, object]:
    clip = {"element": LED, "atMs": 5000, "durationMs": 0, "action": "off"}
    return {"op": "create_clip", "file": SCENE_ID, "id": NEW, **clip, **fields}


def test_set_sequence_changes_what_the_sequence_says_of_itself_and_nothing_it_lists() -> None:
    before = _project()

    files = _applied(
        {"op": "set_sequence", "sequence": SCENE_ID, "name": "Night", "whenDone": "hold"}, before
    )

    after = _sequence(files)
    assert (after["name"], after["whenDone"], after["priority"]) == ("Night", "hold", 10)
    assert after["tracks"] == _sequence(before)["tracks"]
    assert list(after) == [
        "id",
        "kind",
        "schemaVersion",
        "name",
        "priority",
        "whenDone",
        "tracks",
    ]


def test_set_sequence_clearing_a_field_gives_it_back_its_own_value() -> None:
    files = _applied({"op": "set_sequence", "sequence": SCENE_ID, "clear": ["priority"]})

    assert "priority" not in _sequence(files)


def test_set_sequence_cannot_take_the_name_away() -> None:
    refused = _refused({"op": "set_sequence", "sequence": SCENE_ID, "clear": ["name"]})

    assert [code for code, _, _ in refused] == [CoreErrorCode.SCHEMA_NOT_ALLOWED]


def test_set_sequence_with_a_value_its_schema_does_not_take_is_refused() -> None:
    priority = _refused({"op": "set_sequence", "sequence": SCENE_ID, "priority": 500})
    done = _refused({"op": "set_sequence", "sequence": SCENE_ID, "whenDone": "loop"})

    assert [(place, params.get("field")) for _, params, place in priority] == [
        ("/priority", "priority")
    ]
    assert [(place, params.get("field")) for _, params, place in done] == [
        ("/whenDone", "whenDone")
    ]


def test_set_sequence_names_a_sequence_file_and_no_other() -> None:
    hardware = _refused({"op": "set_sequence", "sequence": HARDWARE_ID, "name": "Night"})
    nothing = _refused({"op": "set_sequence", "sequence": NEW, "name": "Night"})

    wrong = {"path": "hardware.hw", "extension": ".sec"}
    assert hardware == [(CoreErrorCode.OPERATION_WRONG_FILE_KIND, wrong, None)]
    assert nothing == [(CoreErrorCode.OPERATION_UNKNOWN_FILE, {"id": NEW}, None)]


def test_set_sequence_is_not_blamed_for_a_clip_that_already_had_a_problem() -> None:
    broken = {"id": GLOW, "atMs": -5, "durationMs": 0, "action": "on"}
    files = _project(tracks=[{"element": LAMP, "clips": [broken]}])

    after = _applied({"op": "set_sequence", "sequence": SCENE_ID, "priority": 20}, files)

    assert _sequence(after)["priority"] == 20


def test_set_sequence_that_changes_nothing_gives_back_the_files_it_was_given() -> None:
    files = _project()

    result = apply_operation(files, {"op": "set_sequence", "sequence": SCENE_ID, "priority": 10})

    assert result.value is files


def test_create_clip_goes_last_on_the_track_of_its_element() -> None:
    files = _applied(_new_clip(arguments=[{"name": "level", "valueOf": "brightness"}]))

    assert _tracks(files) == [(LED, [RISE, STAY, NEW]), (LAMP, [GLOW])]
    assert _clip(files, 0, 2) == {
        "id": NEW,
        "atMs": 5000,
        "durationMs": 0,
        "action": "off",
        "arguments": [{"name": "level", "valueOf": "brightness"}],
    }


def test_create_clip_for_an_element_with_no_track_makes_its_track_last() -> None:
    files = _applied(_new_clip(element=NEW, id=HARDWARE_ID.replace("2", "a")))

    assert _tracks(files)[2] == (NEW, [HARDWARE_ID.replace("2", "a")])
    assert len(_tracks(files)) == 3


def test_create_clip_in_a_sequence_with_no_tracks_makes_the_first() -> None:
    files = _applied(_new_clip(), _project(tracks=[]))

    assert _tracks(files) == [(LED, [NEW])]


def test_create_clip_needs_its_element_its_place_in_time_and_its_action() -> None:
    operation = {"op": "create_clip", "file": SCENE_ID, "id": NEW}

    refused = _refused(operation)

    assert [params["field"] for _, params, _ in refused] == [
        "action",
        "atMs",
        "durationMs",
        "element",
    ]


def test_create_clip_with_an_id_something_has_is_refused() -> None:
    assert _refused(_new_clip(id=GLOW)) == [(CoreErrorCode.ID_DUPLICATE, {"id": GLOW}, None)]


def test_create_clip_goes_in_a_sequence_file_and_no_other() -> None:
    wrong = {"path": "hardware.hw", "extension": ".sec"}

    assert _refused(_new_clip(file=HARDWARE_ID)) == [
        (CoreErrorCode.OPERATION_WRONG_FILE_KIND, wrong, None)
    ]


def test_create_clip_with_a_problem_of_its_own_is_refused_pointing_at_no_file() -> None:
    before = _refused(_new_clip(atMs=-1))
    named = _refused(_new_clip(action="Turn on!"))

    assert [(params["field"], place) for _, params, place in before] == [
        ("tracks[0].clips[2].atMs", None)
    ]
    assert [(params["field"], place) for _, params, place in named] == [
        ("tracks[0].clips[2].action", None)
    ]


def test_create_clip_over_another_of_its_track_is_taken_as_any_other() -> None:
    files = _applied(_new_clip(atMs=1000, durationMs=3000, action="on"))

    assert _tracks(files)[0] == (LED, [RISE, STAY, NEW])


def test_set_clip_changes_the_clip_with_that_id_and_leaves_the_others() -> None:
    before = _project()

    files = _applied({"op": "set_clip", "clip": STAY, "atMs": 2500, "action": "off"}, before)

    assert _clip(files, 0, 1) == {"id": STAY, "atMs": 2500, "durationMs": 0, "action": "off"}
    assert _clip(files, 0, 0) == _clip(before, 0, 0)
    assert _tracks(files) == _tracks(before)


def test_set_clip_gives_its_arguments_whole_and_takes_them_away() -> None:
    given = _applied({"op": "set_clip", "clip": RISE, "arguments": [{"name": "to", "value": 40}]})
    cleared = _applied({"op": "set_clip", "clip": RISE, "clear": ["arguments"]})

    assert _clip(given, 0, 0)["arguments"] == [{"name": "to", "value": 40}]
    assert "arguments" not in _clip(cleared, 0, 0)


def test_an_argument_is_a_value_or_the_name_of_one_not_both_and_not_neither() -> None:
    both = [{"name": "to", "value": 1, "valueOf": "brightness"}]
    neither = [{"name": "to", "value": 40}, {"name": "ms"}]

    created = _refused(_new_clip(arguments=both))
    changed = _refused({"op": "set_clip", "clip": RISE, "arguments": neither})

    unexpected = {"field": "tracks[0].clips[2].arguments[0].valueOf"}
    missing = {"field": "tracks[0].clips[0].arguments[1].value"}
    assert created == [(CoreErrorCode.SCHEMA_UNEXPECTED_FIELD, unexpected, None)]
    assert changed == [
        (CoreErrorCode.SCHEMA_MISSING_FIELD, missing, "/tracks/0/clips/0/arguments/1")
    ]


def test_an_argument_given_twice_is_refused_at_the_second() -> None:
    twice = [{"name": "to", "value": 1}, {"name": "ms", "value": 5}, {"name": "to", "value": 2}]

    created = _refused(_new_clip(arguments=twice))
    changed = _refused({"op": "set_clip", "clip": RISE, "arguments": twice})

    code = CoreErrorCode.OPERATION_ARGUMENT_REPEATED
    assert created == [(code, {"name": "to"}, None)]
    assert changed == [(code, {"name": "to"}, "/tracks/0/clips/0/arguments/2")]


def test_the_element_of_a_new_track_is_written_as_an_id_is() -> None:
    files = _applied(_new_clip(element=NEW.replace("9", "A"), id=NEW.replace("9", "B")))

    assert _tracks(files)[2] == (NEW.replace("9", "a"), [NEW.replace("9", "b")])


def test_a_clip_whose_argument_already_had_both_is_changed_and_is_fixed() -> None:
    both = {"name": "to", "value": 1, "valueOf": "brightness"}
    rise = {"id": RISE, "atMs": 0, "durationMs": 2000, "action": "fade", "arguments": [both]}
    files = _project(tracks=[{"element": LED, "clips": [rise]}])

    moved = _applied({"op": "set_clip", "clip": RISE, "atMs": 100}, files)
    one = [{"name": "to", "value": 1}]
    fixed = _applied({"op": "set_clip", "clip": RISE, "arguments": one}, files)

    assert _clip(moved, 0, 0)["arguments"] == [both]
    assert _clip(fixed, 0, 0)["arguments"] == one


def test_set_clip_does_not_move_a_clip_to_another_element() -> None:
    refused = _refused({"op": "set_clip", "clip": RISE, "element": LAMP})

    assert refused == [(CoreErrorCode.SCHEMA_UNEXPECTED_FIELD, {"field": "element"}, None)]


def test_set_clip_that_would_leave_the_clip_with_a_new_problem_is_refused() -> None:
    refused = _refused({"op": "set_clip", "clip": RISE, "durationMs": -1})

    assert [(params.get("field"), place) for _, params, place in refused] == [
        ("tracks[0].clips[0].durationMs", "/tracks/0/clips/0/durationMs")
    ]


def test_set_clip_with_an_id_no_clip_has_is_refused() -> None:
    assert _refused({"op": "set_clip", "clip": NEW, "atMs": 0}) == [
        (CoreErrorCode.OPERATION_UNKNOWN_CLIP, {"id": NEW}, None)
    ]


def test_a_clip_not_found_comes_with_the_problem_of_a_file_whose_tracks_are_no_list() -> None:
    refused = _refused({"op": "delete_clip", "clip": GLOW}, _project(tracks="none"))

    assert [(code, place) for code, _, place in refused] == [
        (CoreErrorCode.OPERATION_UNKNOWN_CLIP, None),
        (CoreErrorCode.SCHEMA_EXPECTED_LIST, "/tracks"),
    ]


def test_a_track_that_is_no_object_is_passed_over_when_looking_for_a_clip() -> None:
    glow = {"id": GLOW, "atMs": 500, "durationMs": 0, "action": "on"}
    files = _project(tracks=["what?", {"element": LAMP}, {"element": LAMP, "clips": [glow]}])

    after = _applied({"op": "set_clip", "clip": GLOW, "atMs": 700}, files)

    assert _clip(after, 2, 0)["atMs"] == 700


def test_delete_clip_takes_the_clip_away_and_keeps_its_track_while_it_has_another() -> None:
    files = _applied({"op": "delete_clip", "clip": RISE})

    assert _tracks(files) == [(LED, [STAY]), (LAMP, [GLOW])]


def test_delete_clip_of_the_last_clip_of_a_track_takes_the_track_away() -> None:
    files = _applied({"op": "delete_clip", "clip": GLOW})

    assert _tracks(files) == [(LED, [RISE, STAY])]


def test_a_new_clip_does_not_go_on_a_track_whose_clips_are_no_list() -> None:
    files = _project(tracks=[{"element": LED, "clips": "none"}])

    after = _applied(_new_clip(), files)

    tracks = as_list(_sequence(after)["tracks"])
    assert tracks[0] == {"element": LED, "clips": "none"}
    assert as_object(tracks[1])["element"] == LED


def test_arguments_given_whole_are_judged_as_new_whatever_the_ones_before_had() -> None:
    both = {"name": "to", "value": 1, "valueOf": "brightness"}
    rise = {"id": RISE, "atMs": 0, "durationMs": 2000, "action": "fade", "arguments": [both]}
    files = _project(tracks=[{"element": LED, "clips": [rise]}])
    other = [{"name": "level", "value": 2, "valueOf": "dim"}]

    issues = _refused({"op": "set_clip", "clip": RISE, "arguments": other}, files)

    unexpected = {"field": "tracks[0].clips[0].arguments[0].valueOf"}
    assert issues == [
        (CoreErrorCode.SCHEMA_UNEXPECTED_FIELD, unexpected, "/tracks/0/clips/0/arguments/0/valueOf")
    ]
