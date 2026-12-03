"""What a sequence does to its elements over time, started on its own (decision 0049)."""

from uuid import UUID

from primum_core.errors import CoreErrorCode
from primum_core.preview import Preview, preview_sequence
from project_builder import Ids, Project

LED, LAMP = 4, 9
SHOW, DIM = 20, 30
TARGET, LEVEL = 31, 32
BRIGHTNESS = 40

type Piece = tuple[int, int | None, float, float, int | None]


def _clip(
    ids: Ids, number: int, at_ms: int, duration_ms: int, action: str, **given: object
) -> dict[str, object]:
    arguments = [
        {"name": name.rstrip("_"), **(value if isinstance(value, dict) else {"value": value})}
        for name, value in given.items()
    ]
    clip: dict[str, object] = {"id": ids(number), "atMs": at_ms, "durationMs": duration_ms}
    return {**clip, "action": action, "arguments": arguments}


def _lamp(project: Project, ids: Ids) -> Project:
    lamp = {"id": ids(LAMP), "name": "Lamp", "board": ids(3), "type": "pwm_output", "pin": 18}
    return project.add("lamp.hw", "hardware", ids(8), boards=[], elements=[lamp])


def _show(project: Project, ids: Ids, *clips: dict[str, object], **fields: object) -> Project:
    _lamp(project, ids)
    tracks = [{"element": ids(LAMP), "clips": list(clips)}]
    return project.add("show.sec", "sequence", ids(SHOW), name="Show", tracks=tracks, **fields)


def _preview(project: Project, ids: Ids, sequence: int = SHOW) -> Preview:
    parsed = preview_sequence(project.loaded(), UUID(ids(sequence)))
    assert parsed.value is not None, parsed.issues
    return parsed.value


def _pieces(preview: Preview, element: int = LAMP) -> list[Piece]:
    """The pieces of an element: start, end, the level at each, and its clip by number."""
    [found] = [each for each in preview.elements if each.element.int == element]
    return [
        (
            segment.start_ms,
            segment.end_ms,
            segment.start_level,
            segment.end_level,
            None if segment.clip is None else segment.clip.int,
        )
        for segment in found.segments
    ]


def test_an_instant_command_stands_under_the_clips_with_a_length(
    project: Project, ids: Ids
) -> None:
    on = _clip(ids, 21, 0, 0, "on")
    low = _clip(ids, 22, 1000, 1000, "set", level=30)
    half = _clip(ids, 23, 4000, 1000, "set", level=50)
    _show(project, ids, on, low, half)

    preview = _preview(project, ids)

    assert (preview.duration_ms, preview.holds) == (5000, False)
    assert _pieces(preview) == [
        (0, 1000, 100, 100, 21),
        (1000, 2000, 30, 30, 22),
        (2000, 4000, 100, 100, 21),
        (4000, 5000, 50, 50, 23),
    ]


def test_a_fade_goes_in_a_straight_line_and_the_element_rests_when_nothing_commands_it(
    project: Project, ids: Ids
) -> None:
    rise = _clip(ids, 21, 0, 2000, "fade", from_=0, to=80)
    _show(project, ids, rise, _clip(ids, 22, 3000, 1000, "set", level=20))

    preview = _preview(project, ids)

    assert preview.elements[0].rest_level == 0
    assert _pieces(preview) == [
        (0, 2000, 0, 80, 21),
        (2000, 3000, 0, 0, None),
        (3000, 4000, 20, 20, 22),
    ]


def test_a_fade_with_no_start_of_its_own_starts_from_where_the_element_is(
    project: Project, ids: Ids
) -> None:
    _show(project, ids, _clip(ids, 21, 0, 0, "on"), _clip(ids, 22, 1000, 1000, "fade", to=20))

    assert _pieces(_preview(project, ids)) == [(0, 1000, 100, 100, 21), (1000, 2000, 100, 20, 22)]


def test_the_first_fade_with_no_start_of_its_own_starts_from_the_safe_state(
    project: Project, ids: Ids
) -> None:
    _show(project, ids, _clip(ids, 21, 500, 1000, "fade", to=60))

    assert _pieces(_preview(project, ids)) == [(0, 500, 0, 0, None), (500, 1500, 0, 60, 21)]


def test_a_fade_cut_by_an_instant_command_stops_where_it_had_got_to(
    project: Project, ids: Ids
) -> None:
    rise = _clip(ids, 21, 0, 2000, "fade", from_=0, to=100)
    _show(project, ids, rise, _clip(ids, 22, 1000, 0, "off"))

    assert _pieces(_preview(project, ids)) == [(0, 1000, 0, 50, 21), (1000, 2000, 0, 0, 22)]


def test_a_sequence_that_holds_stays_in_its_last_instant_with_no_end(
    project: Project, ids: Ids
) -> None:
    _show(project, ids, _clip(ids, 21, 0, 1000, "fade", from_=0, to=40), whenDone="hold")

    preview = _preview(project, ids)

    assert preview.holds
    assert _pieces(preview) == [(0, 1000, 0, 40, 21), (1000, None, 40, 40, 21)]


def test_an_argument_read_from_a_variable_takes_its_initial_value_and_says_so(
    project: Project, ids: Ids
) -> None:
    brightness = {"id": ids(BRIGHTNESS), "name": "brightness", "type": "integer", "initial": 70}
    limits = {"min": 0, "max": 100}
    project.add("shop.vars", "variables", ids(41), constants=[], variables=[brightness | limits])
    _show(project, ids, _clip(ids, 21, 0, 1000, "set", level={"valueOf": "brightness"}))

    preview = _preview(project, ids)

    assert _pieces(preview) == [(0, 1000, 70, 70, 21)]
    assert [(read.id.int, read.name, read.value) for read in preview.variables] == [
        (BRIGHTNESS, "brightness", 70)
    ]


def test_a_block_is_previewed_at_its_place_on_the_element_it_is_given(
    project: Project, ids: Ids
) -> None:
    _lamp(project, ids)
    target = {"id": ids(TARGET), "name": "target", "type": "element"}
    level = {"id": ids(LEVEL), "name": "level", "type": "number"}
    dim = _clip(ids, 33, 0, 500, "set", level={"valueOf": "level"})
    project.add(
        "dim.sec",
        "sequence",
        ids(DIM),
        name="Dim",
        parameters=[target, level],
        tracks=[{"element": ids(TARGET), "clips": [dim]}],
    )
    given = [
        {"parameter": ids(TARGET), "element": ids(LAMP)},
        {"parameter": ids(LEVEL), "value": 25},
    ]
    block = {"id": ids(24), "sequence": ids(DIM), "atMs": 2000, "arguments": given}
    led = {"element": ids(LED), "clips": [_clip(ids, 21, 0, 500, "on")]}
    project.add("show.sec", "sequence", ids(SHOW), name="Show", tracks=[led], blocks=[block])

    preview = _preview(project, ids)

    assert preview.duration_ms == 2500
    assert _pieces(preview, LED) == [(0, 500, 100, 100, 21), (500, 2500, 0, 0, None)]
    assert _pieces(preview) == [(0, 2000, 0, 0, None), (2000, 2500, 25, 25, 33)]
    assert preview.variables == ()


def _rise_twice(
    project: Project,
    ids: Ids,
    *own: dict[str, object],
    starts: tuple[int, int] | None = None,
) -> None:
    """*Show* includes the component *Rise* (a fade of the lamp to 80, a second long) at 0
    and at 3 s, and has ``own`` clips. With ``starts``, each block gives the fade where to
    start from; without, it starts from where the lamp is."""
    _lamp(project, ids)
    target = {"id": ids(TARGET), "name": "target", "type": "element"}
    start = {"id": ids(LEVEL), "name": "start", "type": "number"}
    fade = _clip(ids, 33, 0, 1000, "fade", to=80)
    if starts is not None:
        fade = _clip(ids, 33, 0, 1000, "fade", to=80, from_={"valueOf": "start"})
    project.add(
        "rise.sec",
        "sequence",
        ids(DIM),
        name="Rise",
        parameters=[target] if starts is None else [target, start],
        tracks=[{"element": ids(TARGET), "clips": [fade]}],
    )
    blocks: list[dict[str, object]] = []
    for index, at_ms in enumerate((0, 3000)):
        given: list[dict[str, object]] = [{"parameter": ids(TARGET), "element": ids(LAMP)}]
        if starts is not None:
            given.append({"parameter": ids(LEVEL), "value": starts[index]})
        block = {"id": ids(24 + index), "sequence": ids(DIM), "atMs": at_ms}
        blocks.append({**block, "arguments": given})
    tracks = [{"element": ids(LAMP), "clips": list(own)}]
    project.add("show.sec", "sequence", ids(SHOW), name="Show", tracks=tracks, blocks=blocks)


def test_a_component_included_twice_starts_each_fade_from_where_the_element_is_then(
    project: Project, ids: Ids
) -> None:
    _rise_twice(project, ids, _clip(ids, 21, 2000, 0, "set", level=20))

    assert _pieces(_preview(project, ids)) == [
        (0, 1000, 0, 80, 33),
        (1000, 2000, 0, 0, None),
        (2000, 3000, 20, 20, 21),
        (3000, 4000, 20, 80, 33),
    ]


def test_a_component_included_twice_starts_each_fade_from_what_its_block_gives(
    project: Project, ids: Ids
) -> None:
    _rise_twice(project, ids, starts=(10, 50))

    assert _pieces(_preview(project, ids)) == [
        (0, 1000, 10, 80, 33),
        (1000, 3000, 0, 0, None),
        (3000, 4000, 50, 80, 33),
    ]


def test_a_clip_years_in_is_as_many_pieces_as_one_a_second_in(project: Project, ids: Ids) -> None:
    years = 10**12
    _show(project, ids, _clip(ids, 21, years, 1000, "fade", from_=0, to=100))

    assert _pieces(_preview(project, ids)) == [
        (0, years, 0, 0, None),
        (years, years + 1000, 0, 100, 21),
    ]


def test_a_sequence_with_no_clips_lasts_nothing_and_commands_nothing(
    project: Project, ids: Ids
) -> None:
    project.add("show.sec", "sequence", ids(SHOW), name="Show", tracks=[])

    preview = _preview(project, ids)

    assert (preview.duration_ms, preview.elements) == (0, ())


def test_a_component_and_an_id_that_is_no_sequence_have_no_preview(
    project: Project, ids: Ids
) -> None:
    level = {"id": ids(LEVEL), "name": "level", "type": "number"}
    project.add("dim.sec", "sequence", ids(DIM), name="Dim", parameters=[level], tracks=[])
    workspace = project.loaded()

    component = preview_sequence(workspace, UUID(ids(DIM)))
    nothing = preview_sequence(workspace, UUID(ids(LED)))

    assert [(issue.code, dict(issue.params)) for issue in component.issues] == [
        (CoreErrorCode.PREVIEW_OF_COMPONENT, {"sequence": "Dim"})
    ]
    assert [(issue.code, dict(issue.params)) for issue in nothing.issues] == [
        (CoreErrorCode.PREVIEW_UNKNOWN_SEQUENCE, {"id": ids(LED)})
    ]
    assert component.value is None
    assert nothing.value is None
