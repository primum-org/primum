"""The preview ``core`` works out says what the engine does: every sequence of the show,
started on its own on a simulated board, is where its preview says at every instant asked."""

from pathlib import PurePosixPath
from uuid import UUID

import pytest

from primum_core.preview import ElementPreview, Preview, preview_sequence
from primum_core.workspace import load_workspace
from show_service import LAMP_PIN, LED_PIN, MANIFESTS, PROFILE, Service, make_id, show_files

FULL = 100
LED, LAMP = UUID(make_id(4)), UUID(make_id(5))
SEQUENCES = [20, 30, 40, 50, 70, 80, 90, 110, 120, 130, 140]
# How long a sequence that holds is watched after its last clip.
HELD_MS = 3000
# Instants asked of each piece, as parts of its length: never its very ends, where the
# engine and the preview may each be a step of the clock on one side of a change.
PARTS = (0.1, 0.5, 0.9)


def _previewed(sequence: int) -> Preview:
    files = {PurePosixPath(path): content for path, content in show_files().items()}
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
        service = Service()
        service.controller.start_sequence(make_id(sequence))
        now = 0.0
        for at, level in _instants(element):
            service.after((at - now) / 1000)
            now = at
            assert _level(service, element.element) == pytest.approx(level, abs=0.01), at
