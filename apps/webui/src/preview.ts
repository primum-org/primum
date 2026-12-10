// The preview of a sequence (docs/specs/preview.md) as its screen draws it: the level of
// an element at an instant, and the line its level makes over the time the sequence
// lasts. The board works the preview out; nothing here does more than read its pieces.

import type { PreviewBody, PreviewElement, PreviewSegment } from "@/api/types";

// The drawing of an element, in the units of its `viewBox`: time across, level up.
export const CHART_WIDTH = 1000;
export const CHART_HEIGHT = 100;
const FULL_LEVEL = 100;
// Room above and below, so that a line at the top or at the bottom is drawn whole.
const CHART_MARGIN = 4;
export const CHART_BOX = `0 ${-CHART_MARGIN} ${CHART_WIDTH} ${CHART_HEIGHT + 2 * CHART_MARGIN}`;

const isAt = (segment: PreviewSegment, ms: number): boolean =>
  segment.startMs <= ms && (segment.endMs === null || ms < segment.endMs);

function levelIn(segment: PreviewSegment, ms: number): number {
  if (segment.endMs === null || segment.endMs === segment.startMs) return segment.startLevel;
  const done = (ms - segment.startMs) / (segment.endMs - segment.startMs);
  return segment.startLevel + (segment.endLevel - segment.startLevel) * done;
}

/** The level (0 to 100) an element is at `ms` after the sequence starts. Once the sequence
 * is over it is where it stays, when the sequence holds; otherwise it goes back to what
 * was under the sequence, which a preview of it alone shows as its level at rest. */
export function levelAt(element: PreviewElement, ms: number): number {
  const piece = element.segments.find((segment) => isAt(segment, ms));
  return piece === undefined ? element.restLevel : levelIn(piece, ms);
}

const across = (ms: number, durationMs: number): number => (durationMs === 0 ? 0 : (ms / durationMs) * CHART_WIDTH);
const up = (level: number): number => CHART_HEIGHT - (level / FULL_LEVEL) * CHART_HEIGHT;
const point = (x: number, level: number): string => `${round(x)},${round(up(level))}`;
const round = (value: number): number => Math.round(value * 100) / 100;

/** The points of the line an element's level makes from the start of the sequence to its
 * end, for a `polyline`. A sequence that lasts no time (one command that holds) is a flat
 * line at the level it stays at. */
export function lineOf(element: PreviewElement, durationMs: number): string {
  if (durationMs === 0) {
    const level = levelAt(element, 0);
    return `${point(0, level)} ${point(CHART_WIDTH, level)}`;
  }
  return element.segments
    .flatMap((segment) =>
      segment.endMs === null
        ? []
        : [point(across(segment.startMs, durationMs), segment.startLevel), point(across(segment.endMs, durationMs), segment.endLevel)],
    )
    .join(" ");
}

/** Where the cursor is across the drawing at `ms`. */
export const cursorAt = (ms: number, durationMs: number): number => round(across(Math.min(ms, durationMs), durationMs));

/** The instant playing reaches after `elapsedMs` more, and whether the sequence ended
 * there: it plays at the speed of the clock and stops at its end. */
export function played(preview: PreviewBody, fromMs: number, elapsedMs: number): { atMs: number; ended: boolean } {
  const atMs = Math.min(preview.durationMs, fromMs + elapsedMs);
  return { atMs, ended: atMs >= preview.durationMs };
}
