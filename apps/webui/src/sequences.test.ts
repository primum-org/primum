import { describe, expect, it } from "vitest";

import type { DriverAction } from "@/generated/formats";
import { driverOf } from "@/hardware";
import {
  actionOf,
  argumentsOf,
  argumentsToGive,
  clipOperation,
  createClip,
  deleteClip,
  draftOfClip,
  draftOfSequence,
  isClipComplete,
  missingArguments,
  msOf,
  namesFor,
  secondsOf,
  sequenceOperation,
  sequencesOf,
  withAction,
  writtenEnd,
  type ClipRead,
  type SequenceRead,
} from "@/sequences";
import { KNOWN, LED } from "@/testing/hardware";
import { file, manifest, project } from "@/testing/project";
import { FADE_UP, fadeUp, sequenceFile, SHOW } from "@/testing/sequences";

const PWM = driverOf(KNOWN, "pwm_output");

function action(name: string): DriverAction {
  const found = actionOf(PWM, name);
  if (found === null) throw new Error(`pwm_output has no action ${name}`);
  return found;
}

const withFiles = (...files: ReturnType<typeof file>[]) => project({ files: [file("project.json", manifest()), ...files] });

function show(over: object = {}, clips: unknown[] = [fadeUp()]): SequenceRead {
  const [read] = sequencesOf(withFiles(sequenceFile(over, clips)));
  if (read === undefined) throw new Error("the sequence did not read");
  return read;
}

function onlyClip(over: object = {}): ClipRead {
  const read = show({}, [fadeUp(over)]).tracks[0]?.clips[0];
  if (read === undefined) throw new Error("the clip did not read");
  return read;
}

describe("sequencesOf", () => {
  it("reads each .sec file: what the sequence says, its tracks and their clips with their place", () => {
    const read = show({ description: "Opens the shop", priority: 2, whenDone: "hold" });

    expect(read).toMatchObject({ path: "show.sec", id: SHOW, name: "Show", description: "Opens the shop", priority: 2 });
    expect(read.whenDone).toBe("hold");
    expect(read.tracks).toEqual([
      {
        element: LED,
        clips: [
          {
            path: "show.sec",
            pointer: "/tracks/0/clips/0",
            id: FADE_UP,
            element: LED,
            atMs: 1000,
            durationMs: 2000,
            action: "fade",
            arguments: [
              { name: "from", value: 0, valueOf: null },
              { name: "to", value: 80, valueOf: null },
            ],
          },
        ],
      },
    ]);
  });

  it("reads the name an argument takes its value from", () => {
    const clip = onlyClip({ arguments: [{ name: "to", valueOf: "brightness" }] });

    expect(clip.arguments).toEqual([{ name: "to", value: null, valueOf: "brightness" }]);
  });

  it("reads the parameters and the blocks of a sequence", () => {
    const read = show({
      parameters: [{ id: "p1", name: "level", type: "number" }],
      blocks: [{ id: "b1", sequence: "other", atMs: 500, arguments: [] }],
    });

    expect(read.parameters).toEqual([{ id: "p1", name: "level", type: "number" }]);
    expect(read.blocks).toEqual([{ id: "b1", sequence: "other", atMs: 500 }]);
  });

  it("leaves out a file that is not JSON or does not say its id, and a clip without one", () => {
    const files = withFiles(file("broken.sec", "{"), file("unnamed.sec", { kind: "sequence", tracks: [] }), sequenceFile({}, [{ atMs: 0 }]));

    expect(sequencesOf(files).map((each) => [each.path, each.tracks[0]?.clips])).toEqual([["show.sec", []]]);
  });

  it("reads a clip that lacks what it should say with nothing in its place", () => {
    expect(onlyClip({ atMs: "soon", durationMs: undefined, action: 3, arguments: undefined })).toMatchObject({
      atMs: null,
      durationMs: null,
      action: "",
      arguments: null,
    });
  });
});

describe("namesFor", () => {
  it("gives the names the board says an argument of the sequence may take", () => {
    const names = [{ name: "brightness", kind: "variable" as const, type: "integer" }];

    expect(namesFor(project({ names: [{ sequence: SHOW, names }] }), SHOW)).toEqual(names);
    expect(namesFor(project(), SHOW)).toEqual([]);
  });
});

describe("times", () => {
  it("are written in seconds and kept in whole milliseconds", () => {
    expect(secondsOf(1500)).toBe(1.5);
    expect(msOf(0.1 + 0.2)).toBe(300);
    expect(msOf(2.0004)).toBe(2000);
  });

  it("the last clip written says when a sequence ends", () => {
    expect(writtenEnd(show())).toBe(3000);
    expect(writtenEnd(show({}, []))).toBe(0);
  });
});

describe("sequenceOperation", () => {
  it("is nothing when the form says what the sequence says", () => {
    const read = show({ description: "Opens the shop", priority: 2, exclusiveGroup: "window", whenDone: "hold" });

    expect(sequenceOperation(read, draftOfSequence(read))).toBeNull();
  });

  it("sends only what differs", () => {
    const read = show();
    const draft = { ...draftOfSequence(read), name: " Opening ", priority: 3 as const, holds: true, goesOn: true };

    expect(sequenceOperation(read, draft)).toEqual({
      op: "set_sequence",
      sequence: SHOW,
      name: "Opening",
      priority: 3,
      whenDone: "hold",
      whenStartedAgain: "ignore",
    });
  });

  it("takes away what the form empties, and writes the other way a switch turned back", () => {
    const read = show({ description: "Opens", priority: 2, exclusiveGroup: "window", whenDone: "hold", whenStartedAgain: "ignore" });
    const draft = { ...draftOfSequence(read), description: "", priority: "" as const, exclusiveGroup: " ", holds: false, goesOn: false };

    expect(sequenceOperation(read, draft)).toEqual({
      op: "set_sequence",
      sequence: SHOW,
      whenDone: "end",
      whenStartedAgain: "restart",
      clear: ["description", "priority", "exclusiveGroup"],
    });
  });

  it("does not take a name left empty as a change", () => {
    const read = show();

    expect(sequenceOperation(read, { ...draftOfSequence(read), name: " " })).toBeNull();
  });
});

describe("draftOfClip", () => {
  it("holds the times in seconds, the values written and the names taken", () => {
    const clip = onlyClip({ arguments: [{ name: "from", value: 10 }, { name: "to", valueOf: "brightness" }] });

    expect(draftOfClip(clip)).toEqual({
      element: LED,
      start: 1,
      length: 2,
      action: "fade",
      values: { from: 10 },
      names: { to: "brightness" },
    });
  });

  it("starts a new clip at the beginning, and its arguments again with another action", () => {
    const fresh = draftOfClip(null, LED);

    expect(fresh).toEqual({ element: LED, start: 0, length: 0, action: "", values: {}, names: {} });
    expect(withAction({ ...fresh, values: { to: 5 }, names: { from: "top" } }, "set")).toMatchObject({ action: "set", values: {}, names: {} });
  });
});

describe("argumentsOf", () => {
  it("gives a value written or the name chosen, one of the two for each parameter", () => {
    const draft = { ...draftOfClip(null, LED), action: "fade", values: { from: 10, to: 30 }, names: { to: "brightness" } };

    expect(argumentsOf(draft, action("fade"))).toEqual<unknown>([
      { name: "from", value: 10 },
      { name: "to", valueOf: "brightness" },
    ]);
  });

  it("keeps the order the file gave, and what the action does not list as it was", () => {
    const clip = onlyClip({ arguments: [{ name: "to", value: 80 }, { name: "curve", value: "soft" }] });
    const draft = { ...draftOfClip(clip), values: { to: 60, from: 5 } };

    expect(argumentsOf(draft, action("fade"), clip.arguments ?? [])).toEqual([
      { name: "to", value: 60 },
      { name: "curve", value: "soft" },
      { name: "from", value: 5 },
    ]);
  });

  it("gives once what the file gave twice", () => {
    const clip = onlyClip({ arguments: [{ name: "to", value: 80 }, { name: "to", value: 20 }] });

    expect(argumentsOf(draftOfClip(clip), action("fade"), clip.arguments ?? [])).toEqual([{ name: "to", value: 20 }]);
  });

  it("goes back to a written value when the name is taken away", () => {
    const clip = onlyClip({ arguments: [{ name: "to", valueOf: "brightness" }] });
    const draft = { ...draftOfClip(clip), names: { to: "" }, values: { to: 40 } };

    expect(argumentsOf(draft, action("fade"), clip.arguments ?? [])).toEqual([{ name: "to", value: 40 }]);
  });

  it("keeps a number the file wrote as text only while the form still holds it", () => {
    const clip = onlyClip({ arguments: [{ name: "to", value: "80" }] });

    expect(argumentsOf(draftOfClip(clip), action("fade"), clip.arguments ?? [])).toEqual([{ name: "to", value: "80" }]);
    expect(argumentsOf({ ...draftOfClip(clip), values: { to: "90" } }, action("fade"), clip.arguments ?? [])).toEqual([]);
  });
});

describe("what a clip lacks", () => {
  it("is each parameter that must be given and has neither a value nor a name", () => {
    const draft = { ...draftOfClip(null, LED), action: "fade" };

    expect(missingArguments(draft, action("fade"))).toEqual(["to"]);
    expect(missingArguments({ ...draft, names: { to: "brightness" } }, action("fade"))).toEqual([]);
    expect(isClipComplete({ ...draft, values: { to: 5 } }, action("fade"))).toBe(true);
    expect(isClipComplete({ ...draft, values: { to: 5 }, length: "" }, action("fade"))).toBe(false);
  });

  it("keeps a change from being sent only when the form takes it away", () => {
    const lacking = onlyClip({ arguments: [{ name: "from", value: 0 }] });
    const whole = onlyClip();

    expect(argumentsToGive(lacking, draftOfClip(lacking), action("fade"))).toEqual([]);
    expect(argumentsToGive(whole, { ...draftOfClip(whole), values: { from: 0, to: "" } }, action("fade"))).toEqual(["to"]);
    expect(argumentsToGive(whole, withAction(draftOfClip(whole), "set"), action("set"))).toEqual(["level"]);
  });
});

describe("clipOperation", () => {
  it("is nothing when the form says what the clip says", () => {
    const clip = onlyClip();

    expect(clipOperation(clip, draftOfClip(clip), action("fade"))).toBeNull();
  });

  it("sends the times that differ, in milliseconds", () => {
    const clip = onlyClip();

    expect(clipOperation(clip, { ...draftOfClip(clip), start: 1.5, length: 0.25 }, action("fade"))).toEqual({
      op: "set_clip",
      clip: FADE_UP,
      atMs: 1500,
      durationMs: 250,
    });
  });

  it("gives the arguments whole when one differs, a name in place of a value included", () => {
    const clip = onlyClip();
    const draft = { ...draftOfClip(clip), names: { to: "brightness" } };

    expect(clipOperation(clip, draft, action("fade"))).toEqual<unknown>({
      op: "set_clip",
      clip: FADE_UP,
      arguments: [
        { name: "from", value: 0 },
        { name: "to", valueOf: "brightness" },
      ],
    });
  });

  it("goes with its own arguments to another action, and takes them away when it has none", () => {
    const clip = onlyClip();

    expect(clipOperation(clip, { ...withAction(draftOfClip(clip), "set"), values: { level: 50 } }, action("set"))).toEqual({
      op: "set_clip",
      clip: FADE_UP,
      action: "set",
      arguments: [{ name: "level", value: 50 }],
    });
    expect(clipOperation(clip, withAction(draftOfClip(clip), "on"), action("on"))).toEqual({
      op: "set_clip",
      clip: FADE_UP,
      action: "on",
      clear: ["arguments"],
    });
  });

  it("changes only the times of a clip whose actions are not known", () => {
    const clip = onlyClip();

    expect(clipOperation(clip, { ...draftOfClip(clip), start: 2, values: {} }, null)).toEqual({ op: "set_clip", clip: FADE_UP, atMs: 2000 });
  });
});

describe("createClip and deleteClip", () => {
  it("makes a clip with a new id once the form says enough", () => {
    const draft = { ...draftOfClip(null, LED), action: "fade", start: 0.5, length: 2, names: { to: "brightness" } };
    const made = createClip(SHOW, draft, action("fade"));

    expect(made).toMatchObject({
      op: "create_clip",
      file: SHOW,
      element: LED,
      atMs: 500,
      durationMs: 2000,
      action: "fade",
      arguments: [{ name: "to", valueOf: "brightness" }],
    });
    expect(made?.id).toMatch(/^[0-9a-f-]{36}$/);
    expect(createClip(SHOW, { ...draft, names: {} }, action("fade"))).toBeNull();
  });

  it("gives no arguments to an action that takes none", () => {
    const made = createClip(SHOW, { ...draftOfClip(null, LED), action: "on" }, action("on"));

    expect(made).not.toHaveProperty("arguments");
  });

  it("names the clip to delete", () => {
    expect(deleteClip(FADE_UP)).toEqual({ op: "delete_clip", clip: FADE_UP });
  });
});
