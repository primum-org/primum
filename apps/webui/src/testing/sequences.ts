// A sequence for tests: the window LED (testing/hardware.ts) fading up, as a `.sec` file.

import type { PreviewBody } from "@/api/types";
import { LED } from "@/testing/hardware";
import { file } from "@/testing/project";

export const SHOW = "5b0f3c52-6a1d-4f7e-8f0a-2f6f1d2c9a10";
export const FADE_UP = "c1d0a8e4-9b77-4e0c-a5a1-0d3b6f1e2a33";

export const fadeUp = (over: object = {}): object => ({
  id: FADE_UP,
  atMs: 1000,
  durationMs: 2000,
  action: "fade",
  arguments: [
    { name: "from", value: 0 },
    { name: "to", value: 80 },
  ],
  ...over,
});

export const sequenceFile = (over: object = {}, clips: unknown[] = [fadeUp()], path = "show.sec") =>
  file(path, { id: SHOW, kind: "sequence", schemaVersion: 1, name: "Show", tracks: [{ element: LED, clips }], ...over });

/** What the board works out for the sequence above: at rest, up to 80 in two seconds. */
export const preview = (over: Partial<PreviewBody> = {}): PreviewBody => ({
  sequence: SHOW,
  revision: "sha256:one",
  durationMs: 3000,
  holds: false,
  elements: [
    {
      element: LED,
      restLevel: 0,
      segments: [
        { startMs: 0, endMs: 1000, startLevel: 0, endLevel: 0, clip: null },
        { startMs: 1000, endMs: 3000, startLevel: 0, endLevel: 80, clip: FADE_UP },
      ],
    },
  ],
  variables: [],
  ...over,
});
