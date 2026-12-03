"""The preview ``core`` works out says what the engine does: every sequence of the show,
and two that include one component twice, started on its own on a simulated board, is where
its preview says at every instant asked."""

from pathlib import PurePosixPath
from uuid import UUID

import pytest

from primum_core.preview import ElementPreview, Preview, preview_sequence
from primum_core.workspace import load_workspace
from show_service import (
    LAMP_PIN,
    LED_PIN,
    MANIFESTS,
    PROFILE,
    Service,
    compiled,
    make_file,
    make_id,
    package,
    show_files,
)

FULL = 100
LED, LAMP = UUID(make_id(4)), UUID(make_id(5))
CLIMB, TWICE, CLIMB_FROM, TWICE_FROM = 150, 160, 170, 180
SEQUENCES = [20, 30, 40, 50, 70, 80, 90, 110, 120, 130, 140, TWICE, TWICE_FROM]
# How long a sequence that holds is watched after its last clip.
HELD_MS = 3000
# Instants asked of each piece, as parts of its length: never its very ends, where the
# engine and the preview may each be a step of the clock on one side of a change.
PARTS = (0.1, 0.5, 0.9)


def _component(number: int, name: str, *, takes_start: bool) -> bytes:
    """A fade of the element it is given to 80, a second long: from where the element is,
    or from the level it is given."""
    target = {"id": make_id(number + 1), "name": "target", "type": "element"}
    start = {"id": make_id(number + 2), "name": "start", "type": "number"}
    arguments: list[dict[str, object]] = [{"name": "to", "value": 80}]
    if takes_start:
        arguments.append({"name": "from", "valueOf": "start"})
    fade = {"id": make_id(number + 3), "atMs": 0, "durationMs": 1000, "action": "fade"}
    return make_file(
        "sequence",
        number,
        name=name,
        parameters=[target, start] if takes_start else [target],
        tracks=[{"element": make_id(number + 1), "clips": [{**fade, "arguments": arguments}]}],
    )


def _twice(number: int, name: str, component: int, starts: tuple[int, int] | None) -> bytes:
    """The component at 0 and at 3 s on the lamp, and the lamp set to 20 at 2 s."""
    blocks = [
        {
            "id": make_id(number + 1 + index),
            "sequence": make_id(component),
            "atMs": at_ms,
            "arguments": [
                {"parameter": make_id(component + 1), "element": make_id(5)},
                *(
                    []
                    if starts is None
                    else [{"parameter": make_id(component + 2), "value": starts[index]}]
                ),
            ],
        }
        for index, at_ms in enumerate((0, 3000))
    ]
    low = {"id": make_id(number + 5), "atMs": 2000, "durationMs": 0, "action": "set"}
    clips = [{**low, "arguments": [{"name": "level", "value": 20}]}]
    tracks = [{"element": make_id(5), "clips": clips}]
    return make_file("sequence", number, name=name, tracks=tracks, blocks=blocks)


def _files() -> dict[str, bytes]:
    """The show, and two sequences that include a component twice: none of the show does,
    and each time a component is included its clips come again with the same ids."""
    return show_files() | {
        "climb.sec": _component(CLIMB, "Climb", takes_start=False),
        "twice.sec": _twice(TWICE, "Twice", CLIMB, None),
        "climb-from.sec": _component(CLIMB_FROM, "Climb from", takes_start=True),
        "twice-from.sec": _twice(TWICE_FROM, "Twice from", CLIMB_FROM, (10, 50)),
    }


def _previewed(sequence: int) -> Preview:
    files = {PurePosixPath(path): content for path, content in _files().items()}
    loaded = load_workspace(files, {"rpi4b": PROFILE}, MANIFESTS)
    assert loaded.value is not None, loaded.issues
    preview = preview_sequence(loaded.value, UUID(make_id(sequence))).value
    assert preview is not None
    return preview


def _instants(element: ElementPreview) -> list[tuple[float, float]]:
    """Instants inside the pieces of an element, in order, each with the level it says."""
    asked: list[tuple[float, float]] = []
    for segment in element.segments:
        end = segment.start_ms + HELD_MS if segment.end_ms is None else segment.end_ms
        for part in PARTS:
            at = segment.start_ms + (end - segment.start_ms) * part
            level = segment.start_level + (segment.end_level - segment.start_level) * part
            asked.append((at, level if segment.end_ms is not None else segment.end_level))
    return asked


def _level(service: Service, element: UUID) -> float:
    if element == LED:
        return FULL if service.hal.lines[LED_PIN].active else 0
    return service.hal.pwm_lines[LAMP_PIN].duty * FULL


@pytest.mark.parametrize("sequence", SEQUENCES)
def test_a_sequence_started_alone_is_where_its_preview_says(sequence: int) -> None:
    preview = _previewed(sequence)
    assert preview.elements, "a sequence of the show commands something"

    for element in preview.elements:
        service = Service(package(compiled(_files())))
        service.controller.start_sequence(make_id(sequence))
        now = 0.0
        for at, level in _instants(element):
            service.after((at - now) / 1000)
            now = at
            assert _level(service, element.element) == pytest.approx(level, abs=0.01), at
