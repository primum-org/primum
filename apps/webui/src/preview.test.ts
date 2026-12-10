import { describe, expect, it } from "vitest";

import type { PreviewBody, PreviewElement } from "@/api/types";
import { cursorAt, levelAt, lineOf, played } from "@/preview";

const piece = (startMs: number, endMs: number | null, startLevel: number, endLevel: number, clip: string | null = "c1") => ({
  startMs,
  endMs,
  startLevel,
  endLevel,
  clip,
});

// At rest for a second, up to 80 in two, and there for one more.
const lamp: PreviewElement = {
  element: "lamp",
  restLevel: 0,
  segments: [piece(0, 1000, 0, 0, null), piece(1000, 3000, 0, 80), piece(3000, 4000, 80, 80)],
};

const preview = (over: Partial<PreviewBody> = {}): PreviewBody => ({
  sequence: "s1",
  revision: "sha256:one",
  durationMs: 4000,
  holds: false,
  elements: [lamp],
  variables: [],
  ...over,
});

describe("levelAt", () => {
  it("is the level of the piece the instant is in, a straight line from its start to its end", () => {
    expect([0, 999, 1000, 2000, 3000, 3500].map((ms) => levelAt(lamp, ms))).toEqual([0, 0, 0, 40, 80, 80]);
  });

  it("is back at rest once a sequence that does not hold is over", () => {
    expect([3999, 4000].map((ms) => Math.round(levelAt(lamp, ms)))).toEqual([80, 0]);
  });

  it("is where it stays when the sequence holds", () => {
    const held: PreviewElement = { ...lamp, segments: [...lamp.segments, piece(4000, null, 80, 80)] };

    expect(levelAt(held, 9000)).toBe(80);
  });

  it("is its level at rest when it has no pieces", () => {
    expect(levelAt({ element: "lamp", restLevel: 100, segments: [] }, 0)).toBe(100);
  });
});

describe("lineOf", () => {
  it("goes through the start and the end of each piece, time across and level up", () => {
    expect(lineOf(lamp, 4000)).toBe("0,100 250,100 250,100 750,20 750,20 1000,20");
  });

  it("leaves out the piece without an end a sequence that holds stays in", () => {
    const held: PreviewElement = { ...lamp, segments: [...lamp.segments, piece(4000, null, 80, 80)] };

    expect(lineOf(held, 4000)).toBe(lineOf(lamp, 4000));
  });

  it("is flat at the level it stays at when the sequence lasts no time", () => {
    const on: PreviewElement = { element: "lamp", restLevel: 0, segments: [piece(0, null, 100, 100)] };

    expect(lineOf(on, 0)).toBe("0,0 1000,0");
  });
});

describe("cursorAt", () => {
  it("is across the drawing as far as the instant is into the sequence, and never past its end", () => {
    expect([0, 1000, 4000, 5000].map((ms) => cursorAt(ms, 4000))).toEqual([0, 250, 1000, 1000]);
    expect(cursorAt(0, 0)).toBe(0);
  });
});

describe("played", () => {
  it("goes on at the speed of the clock and ends at the end of the sequence", () => {
    expect(played(preview(), 1000, 500)).toEqual({ atMs: 1500, ended: false });
    expect(played(preview(), 3900, 500)).toEqual({ atMs: 4000, ended: true });
  });
});
