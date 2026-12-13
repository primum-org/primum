// The Sequences part of a project's page: the list, and the page of one sequence with
// its preview, what it says of itself and its clips.

import { enableAutoUnmount, flushPromises, mount, RouterLinkStub, type DOMWrapper } from "@vue/test-utils";
import { afterEach, expect, test, vi } from "vitest";

import { known } from "@/known";
import { board, json, state, type Asked } from "@/testing/board";
import { hardwareFile, KNOWN, LED, led } from "@/testing/hardware";
import { file, issue, manifest, project, PROJECT_ID } from "@/testing/project";
import { FADE_UP, fadeUp, preview, sequenceFile, SHOW } from "@/testing/sequences";
import ProjectView from "@/views/ProjectView.vue";

type Files = Parameters<typeof project>[0];
type ProjectFile = ReturnType<typeof file>;
const having = (sequences: ProjectFile[] = [sequenceFile()], over: Files = {}) =>
  project({ files: [file("project.json", manifest()), hardwareFile(), ...sequences], ...over });

interface Answers {
  // What the board answers each time the preview is asked for; the last one, from then on.
  previews?: Response[];
  // What it answers each operation; the project as it was, when none is left.
  changes?: Response[];
  hardware?: Response;
}

// A board that answers each question by what is asked, whatever the order.
function boardWith(first: ReturnType<typeof project>, { previews = [json(preview())], changes = [], hardware = json(KNOWN) }: Answers = {}) {
  const asked: Asked[] = board(state(), () => {
    const last = asked.at(-1);
    if (last?.path.endsWith("/preview")) return (previews.length > 1 ? previews.shift() : previews[0]?.clone()) ?? json(preview());
    if (last?.path.endsWith("/hardware")) return hardware.clone();
    if (last?.method === "POST") return changes.shift() ?? json(first);
    return json(first);
  });
  return asked;
}

async function show(item: string | null = SHOW) {
  const view = mount(ProjectView, {
    props: { id: PROJECT_ID, part: "sequences", item },
    global: { stubs: { RouterLink: RouterLinkStub } },
  });
  await flushPromises();
  return view;
}
type View = Awaited<ReturnType<typeof show>>;

const section = (view: View, heading: string): DOMWrapper<Element> => {
  const found = view.findAll("section").find((each) => each.find("h2").exists() && each.get("h2").text() === heading);
  if (found === undefined) throw new Error(`no section ${heading}`);
  return found;
};
const fold = (view: View, name: string): DOMWrapper<Element> => {
  const found = view.findAll(".fold").find((each) => each.get("summary").text().startsWith(name));
  if (found === undefined) throw new Error(`no row ${name}`);
  return found;
};
const labelled = (form: DOMWrapper<Element>, label: string): DOMWrapper<Element> => {
  const found = form.findAll(".form-field").find((each) => each.get("span").text() === label);
  if (found === undefined) throw new Error(`no field ${label}`);
  return found;
};
const argument = (form: DOMWrapper<Element>, name: string): DOMWrapper<Element> => {
  const found = form.findAll("fieldset").find((each) => each.get("legend").text() === name);
  if (found === undefined) throw new Error(`no parameter ${name}`);
  return found;
};
const save = async (form: DOMWrapper<Element>): Promise<void> => {
  await form.get("form").trigger("submit");
  await flushPromises();
};
const press = async (within: DOMWrapper<Element>, word: string): Promise<void> => {
  const button = within.findAll("button").find((each) => each.text() === word);
  if (button === undefined) throw new Error(`no button ${word}`);
  await button.trigger("click");
  await flushPromises();
};
const submit = (form: DOMWrapper<Element>) => form.get("button[type=submit]");
const operations = (asked: Asked[]): unknown[] =>
  asked.filter((each) => each.method === "POST").map((each) => (each.body as { operation: unknown }).operation);
const previewsAsked = (asked: Asked[]): number => asked.filter((each) => each.path.endsWith("/preview")).length;
const linkTo = (link: { props(name: string): unknown }): unknown => (link.props("to") as { params: unknown }).params;
const UUID = /^[0-9a-f-]{36}$/;
const BRIGHTNESS = { name: "brightness", kind: "variable" as const, type: "integer" };

enableAutoUnmount(afterEach);
afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
  known.value = null;
});

test("the sequences of a project are listed, each a link to its own address", async () => {
  const dim = sequenceFile({ id: "s2", name: "Dim", parameters: [{ id: "p1", name: "level", type: "number" }] }, [], "dim.sec");
  const asked = boardWith(having([sequenceFile(), dim], { problems: [issue({ path: "show.sec", pointer: "/tracks/0" })] }));
  const view = await show(null);

  const rows = section(view, "Sequences").findAll("li");
  expect(rows.map((row) => row.text())).toEqual(["ShowClips: 1Problems: 1", "DimComponent: other sequences include it"]);
  expect(rows.map((row) => linkTo(row.getComponent(RouterLinkStub)))).toEqual([
    { id: PROJECT_ID, part: "sequences", item: SHOW },
    { id: PROJECT_ID, part: "sequences", item: "s2" },
  ]);
  expect(previewsAsked(asked)).toBe(0);
});

test("a project without sequences says so, and makes one where they are listed", async () => {
  const asked = boardWith(having([]));
  const view = await show(null);
  const part = section(view, "Sequences");

  expect(part.text()).toContain("This folder has no sequences yet.");
  const form = part.get(".fold-new");
  await form.get("input").setValue("Opening");
  await form.get("form").trigger("submit");
  await flushPromises();

  expect(asked.filter((each) => each.method === "POST").map((each) => (each.body as { operation: unknown }).operation)).toEqual([
    { op: "create_file", id: expect.stringMatching(/^[0-9a-f-]{36}$/) as unknown, path: "Opening.sec", name: "Opening" },
  ]);
});

test("a sequence is deleted from its page, once it is said again, and the list says nothing of the address it had", async () => {
  const asked = boardWith(having([sequenceFile()]), { changes: [json(having([]))] });
  const view = await show(SHOW);
  const about = section(view, "What it says of itself");

  await about.findAll("button").find((each) => each.text() === "Delete")?.trigger("click");
  await about.findAll("button").find((each) => each.text() === "Delete Show")?.trigger("click");
  await flushPromises();

  expect(asked.filter((each) => each.method === "POST").map((each) => (each.body as { operation: unknown }).operation)).toEqual([{ op: "delete_file", file: SHOW }]);
  expect(section(view, "Sequences").find("[role=status]").exists()).toBe(false);
  expect(section(view, "Sequences").text()).toContain("This folder has no sequences yet.");
});

test("an address that names no sequence of the project says so above the ones it has", async () => {
  boardWith(having());
  const view = await show("gone");

  expect(section(view, "Sequences").get("[role=status]").text()).toBe("This project has no sequence at that address. These are the ones it has.");
  expect(section(view, "Sequences").findAll("li")).toHaveLength(1);
});

test("a sequence has a page with its preview drawn, what it says of itself and its clips by track", async () => {
  const asked = boardWith(having());
  const view = await show();

  expect(view.get("#sequence-name").text()).toBe("Show");
  expect(asked.map((each) => each.path)).toContain(`/api/projects/${PROJECT_ID}/sequences/${SHOW}/preview`);
  const drawn = section(view, "Preview");
  expect(drawn.get(".preview-name").text()).toBe("Window LED0 %");
  expect(drawn.get(".preview-chart").attributes("aria-label")).toBe("Level of Window LED over time");
  expect(drawn.get("polyline").attributes("points")).toBe("0,100 333.33,100 333.33,100 1000,20");
  expect(drawn.get(".transport-time").text()).toBe("0 s of 3 s");
  expect(drawn.text()).toContain("goes back to what it was doing before");
  const clips = section(view, "Clips");
  expect(clips.get(".track-heading").text()).toBe("1Window LED");
  expect(clips.findAll(".fold summary").map((each) => each.text())).toEqual(["fadeAt 1 s, for 2 s", "New clip"]);
});

test("the preview plays at the speed of the clock, stops at its end and follows the cursor", async () => {
  const frames: ((now: number) => void)[] = [];
  vi.stubGlobal("requestAnimationFrame", (frame: (now: number) => void) => frames.push(frame));
  vi.stubGlobal("cancelAnimationFrame", () => undefined);
  const clock = vi.spyOn(performance, "now").mockReturnValue(10_000);
  boardWith(having());
  const view = await show();
  const drawn = section(view, "Preview");
  const pass = async (ms: number): Promise<void> => {
    clock.mockReturnValue(clock.getMockImplementation()?.() ?? 0);
    frames.pop()?.(10_000 + ms);
    await flushPromises();
  };

  await press(drawn, "Play");
  await pass(2000);

  expect(drawn.get(".transport-time").text()).toBe("2 s of 3 s");
  expect(drawn.get(".preview-name").text()).toBe("Window LED40 %");
  expect(drawn.get(".preview-cursor").attributes("x1")).toBe("666.67");
  expect(drawn.findAll("button").map((each) => each.text())).toEqual(["Pause"]);

  await pass(5000);

  // Over, and it does not hold: the LED is back at rest, as the words under it say.
  expect(drawn.get(".transport-time").text()).toBe("3 s of 3 s");
  expect(drawn.get(".preview-name").text()).toBe("Window LED0 %");
  expect(drawn.findAll("button").map((each) => each.text())).toEqual(["Play"]);
  expect(frames).toHaveLength(0);

  await drawn.get("input[type=range]").setValue(1500);

  expect(drawn.get(".transport-time").text()).toBe("1.5 s of 3 s");
  expect(drawn.get(".preview-name").text()).toBe("Window LED20 %");
});

test("a sequence that holds says so, and the variables the preview read say their value", async () => {
  const held = preview({ holds: true, variables: [{ id: "v1", name: "brightness", value: 80 }] });
  boardWith(having(), { previews: [json(held)] });
  const view = await show();

  expect(section(view, "Preview").text()).toContain("At its end it stays as it is until it is stopped.");
  expect(section(view, "Preview").text()).toContain("It reads brightness, taken here with the value it starts with: 80.");
});

test("a project with errors has no preview: it is not asked for, and its problems are a link away", async () => {
  const wrong = issue({ code: "ref.unknown", path: "show.sec", pointer: "/tracks/0/clips/0/action", params: {} });
  const asked = boardWith(having([sequenceFile()], { valid: false, problems: [wrong] }));
  const view = await show();

  expect(previewsAsked(asked)).toBe(0);
  expect(section(view, "Preview").get("[role=status]").text()).toBe(
    "The preview is worked out only for a project without errors, and this one has some.",
  );
  expect(linkTo(section(view, "Preview").getComponent(RouterLinkStub))).toMatchObject({ part: "" });
  expect(fold(view, "fade").get("summary").text()).toContain("Problems: 1");
});

test("a component has no preview and shows what it takes", async () => {
  const parameters = [
    { id: "p1", name: "target", type: "element" },
    { id: "p2", name: "level", type: "number" },
  ];
  const asked = boardWith(having([sequenceFile({ parameters, tracks: [{ element: "p1", clips: [fadeUp()] }] })]));
  const view = await show();

  expect(previewsAsked(asked)).toBe(0);
  expect(section(view, "Preview").text()).toContain("A component has no preview of its own");
  expect(section(view, "What it takes").findAll("li").map((row) => row.text())).toEqual(["targetElement", "levelNumber"]);
  expect(section(view, "Clips").get(".track-heading").text()).toBe("1target");
});

test("a preview the board refuses says why", async () => {
  const refusal = { code: "project.preview_refused", params: {}, issues: [issue({ code: "preview.unknown_sequence", params: { id: SHOW }, path: null, pointer: null })] };
  boardWith(having(), { previews: [json(refusal, 422)] });
  const view = await show();

  expect(section(view, "Preview").find(".preview-chart").exists()).toBe(false);
  expect(section(view, "Preview").findAll(".issue")).toHaveLength(1);
});

test("the preview is asked for again after a change is saved", async () => {
  const after = having([sequenceFile({}, [fadeUp({ atMs: 0 })])], { revision: "sha256:two" });
  const sooner = preview({ revision: "sha256:two", durationMs: 2000 });
  const asked = boardWith(having(), { previews: [json(preview()), json(sooner)], changes: [json(after)] });
  const view = await show();
  const form = fold(view, "fade");

  await labelled(form, "Starts at (seconds)").get("input").setValue(0);
  await save(form);

  expect(operations(asked)).toEqual([{ op: "set_clip", clip: FADE_UP, atMs: 0 }]);
  expect(previewsAsked(asked)).toBe(2);
  expect(section(view, "Preview").get(".transport-time").text()).toBe("0 s of 2 s");
  expect(form.get("[role=status]").text()).toBe("Saved in the project.");
});

test("what a sequence says of itself is saved as one change", async () => {
  const asked = boardWith(having());
  const view = await show();
  const about = section(view, "What it says of itself");

  expect(submit(about).attributes("disabled")).toBeDefined();
  await labelled(about, "Name").get("input").setValue("Opening");
  await labelled(about, "Priority").get("input").setValue(2);
  await press(about, "No");
  await save(about);

  expect(operations(asked)).toEqual([{ op: "set_sequence", sequence: SHOW, name: "Opening", priority: 2, whenDone: "hold" }]);
});

test("a clip takes a value written or a name the sequence sees, as the board gives them", async () => {
  const asked = boardWith(having([sequenceFile()], { names: [{ sequence: SHOW, names: [BRIGHTNESS] }] }));
  const view = await show();
  const to = argument(fold(view, "fade"), "to");

  expect(labelled(to, "Where its value comes from").findAll("option").map((each) => each.text())).toEqual([
    "Written here",
    "brightness · variable, Whole number",
  ]);
  expect((labelled(to, "Value").get("input").element as HTMLInputElement).value).toBe("80");
  await labelled(to, "Where its value comes from").get("select").setValue("brightness");
  expect(to.findAll("label")).toHaveLength(1);
  await save(fold(view, "fade"));

  expect(operations(asked)).toEqual<unknown>([
    {
      op: "set_clip",
      clip: FADE_UP,
      arguments: [
        { name: "from", value: 0 },
        { name: "to", valueOf: "brightness" },
      ],
    },
  ]);
});

test("a name the clip takes that the sequence does not see is shown as it is", async () => {
  boardWith(having([sequenceFile({}, [fadeUp({ arguments: [{ name: "to", valueOf: "gone" }] })])]));
  const view = await show();
  const to = argument(fold(view, "fade"), "to");

  expect(labelled(to, "Where its value comes from").findAll("option").map((each) => each.text())).toEqual([
    "Written here",
    "gone · not a name this sequence sees",
  ]);
  expect(argument(fold(view, "fade"), "from").findAll("label").map((each) => each.get("span").text())).toEqual(["Value"]);
});

test("a clip that would lose a value its action needs is not saved, and says which", async () => {
  boardWith(having());
  const view = await show();
  const form = fold(view, "fade");

  await labelled(argument(form, "to"), "Value").get("input").setValue("");
  await labelled(argument(form, "from"), "Value").get("input").setValue("");

  expect(argument(form, "to").text()).toContain("This action needs it");
  expect(argument(form, "from").text()).toContain("It can be left empty.");
  expect(submit(form).attributes("disabled")).toBeDefined();
});

test("another action starts the values again and goes with its own", async () => {
  const asked = boardWith(having());
  const view = await show();
  const form = fold(view, "fade");

  expect(labelled(form, "What it does").findAll("option").map((each) => each.text())).toEqual(["on", "off", "set", "fade"]);
  await labelled(form, "What it does").get("select").setValue("set");
  expect(form.findAll("legend").map((each) => each.text())).toEqual(["level"]);
  expect(submit(form).attributes("disabled")).toBeDefined();
  await labelled(argument(form, "level"), "Value").get("input").setValue(50);
  await save(form);

  expect(operations(asked)).toEqual([{ op: "set_clip", clip: FADE_UP, action: "set", arguments: [{ name: "level", value: 50 }] }]);
});

test("a new clip is made on an element the sequence can command, with the actions of its type", async () => {
  const asked = boardWith(having());
  const view = await show();
  const form = fold(view, "New clip");

  expect(labelled(form, "Element").findAll("option").map((each) => each.text())).toEqual(["Choose an element", "Window LED"]);
  expect(submit(form).attributes("disabled")).toBeDefined();
  await labelled(form, "Element").get("select").setValue(LED);
  await labelled(form, "What it does").get("select").setValue("set");
  await labelled(form, "Starts at (seconds)").get("input").setValue(3.5);
  await labelled(form, "Lasts (seconds)").get("input").setValue(0.25);
  await labelled(argument(form, "level"), "Value").get("input").setValue(10);
  await save(form);

  expect(operations(asked)).toEqual([
    {
      op: "create_clip",
      file: SHOW,
      id: expect.stringMatching(UUID),
      element: LED,
      atMs: 3500,
      durationMs: 250,
      action: "set",
      arguments: [{ name: "level", value: 10 }],
    },
  ]);
  expect((labelled(form, "Starts at (seconds)").get("input").element as HTMLInputElement).value).toBe("3.75");
});

test("a clip is deleted after asking twice", async () => {
  const asked = boardWith(having());
  const view = await show();
  const form = fold(view, "fade");

  await press(form, "Delete");
  expect(operations(asked)).toEqual([]);
  await press(form, "Delete fade at 1 s");

  expect(operations(asked)).toEqual([{ op: "delete_clip", clip: FADE_UP }]);
});

test("a clip whose actions are not known has its times and its button", async () => {
  const asked = boardWith(having([sequenceFile()]), { hardware: json({ boards: [], drivers: [] }) });
  const view = await show();
  const form = fold(view, "fade");

  expect(form.text()).toContain("What it does and its values cannot be changed from here");
  expect(form.findAll("fieldset")).toHaveLength(0);
  await labelled(form, "Lasts (seconds)").get("input").setValue(4);
  await save(form);

  expect(operations(asked)).toEqual([{ op: "set_clip", clip: FADE_UP, durationMs: 4000 }]);
});

test("what a sequence includes is shown with a link to it", async () => {
  const dim = sequenceFile({ id: "s2", name: "Dim" }, [], "dim.sec");
  boardWith(having([sequenceFile({ blocks: [{ id: "b1", sequence: "s2", atMs: 500 }] }), dim, file("extra.hw", { id: "h2", boards: [], elements: [led({ id: "x" })] })]));
  const view = await show();
  const blocks = section(view, "Sequences it includes");

  expect(blocks.findAll("li").map((row) => row.text())).toEqual(["DimStarts at 0.5 s"]);
  expect(linkTo(blocks.getComponent(RouterLinkStub))).toEqual({ id: PROJECT_ID, part: "sequences", item: "s2" });
});

test("a clip being changed keeps what was typed, and stays open, when one before it is deleted", async () => {
  const LATER = "d2e1b9f5-0c88-4f1d-b6b2-1e4c7a2f3b44";
  const OTHER = "e3f2cab6-1d99-4a2e-87c3-2f5d8b3a4c55";
  const relay = { id: "relay", name: "Relay", board: "b", type: "digital_output", pin: 5 };
  const hardware = hardwareFile(undefined, [led(), relay]);
  const later = fadeUp({ id: LATER, atMs: 4000 });
  const other = { id: OTHER, atMs: 0, durationMs: 1000, action: "on" };
  const files = (first: unknown[]) => [
    file("project.json", manifest()),
    hardware,
    sequenceFile({ tracks: [...first, { element: "relay", clips: [other] }] }),
  ];
  // The LED's track with both clips, then with the first deleted, then gone with its last.
  const before = project({ files: files([{ element: LED, clips: [fadeUp(), later] }]) });
  const without = project({ files: files([{ element: LED, clips: [later] }]), revision: "sha256:two" });
  const gone = project({ files: files([]), revision: "sha256:three" });
  boardWith(before, { changes: [json(without), json(gone)] });
  const view = await show();
  const opened = (name: string) => fold(view, name).element as HTMLDetailsElement;
  const typed = (name: string, label: string) => (labelled(fold(view, name), label).get("input").element as HTMLInputElement).value;

  opened("fadeAt 4 s").open = true;
  await labelled(fold(view, "fadeAt 4 s"), "Lasts (seconds)").get("input").setValue(7);
  opened("on").open = true;
  await labelled(fold(view, "on"), "Lasts (seconds)").get("input").setValue(9);

  await press(fold(view, "fadeAt 1 s"), "Delete");
  await press(fold(view, "fadeAt 1 s"), "Delete fade at 1 s");

  expect(section(view, "Clips").findAll(".fold summary").map((each) => each.text())).toEqual(["fadeAt 4 s, for 2 s", "onAt 0 s, for 1 s", "New clip"]);
  expect([opened("fadeAt 4 s").open, typed("fadeAt 4 s", "Lasts (seconds)")]).toEqual([true, "7"]);

  await press(fold(view, "fadeAt 4 s"), "Delete");
  await press(fold(view, "fadeAt 4 s"), "Delete fade at 4 s");

  expect(section(view, "Clips").findAll(".fold summary").map((each) => each.text())).toEqual(["onAt 0 s, for 1 s", "New clip"]);
  expect([opened("on").open, typed("on", "Lasts (seconds)")]).toEqual([true, "9"]);
});

test("two clips with one id, in a file made by hand, are each a form of its own", async () => {
  boardWith(having([sequenceFile({}, [fadeUp(), fadeUp({ atMs: 4000 })])]));
  const view = await show();

  expect(section(view, "Clips").findAll(".fold summary").map((each) => each.text())).toEqual(["fadeAt 1 s, for 2 s", "fadeAt 4 s, for 2 s", "New clip"]);
});

test("two tracks of one element, in a file made by hand, are each shown with its clips", async () => {
  const warned = vi.spyOn(console, "warn").mockImplementation(() => undefined);
  const later = fadeUp({ id: "d2e1b9f5-0c88-4f1d-b6b2-1e4c7a2f3b44", atMs: 4000 });
  const tracks = [
    { element: LED, clips: [fadeUp()] },
    { element: LED, clips: [later] },
  ];
  // The first clip moved: the list of tracks is drawn again, which is when Vue tells
  // two of them apart.
  const moved = [{ element: LED, clips: [fadeUp({ atMs: 0 })] }, tracks[1]];
  const after = having([sequenceFile({ tracks: moved })], { revision: "sha256:two" });
  boardWith(having([sequenceFile({ tracks })]), { changes: [json(after)] });
  const view = await show();
  const clips = section(view, "Clips");

  expect(clips.findAll(".track-heading").map((each) => each.text())).toEqual(["1Window LED", "2Window LED"]);
  await labelled(fold(view, "fadeAt 1 s"), "Starts at (seconds)").get("input").setValue(0);
  await save(fold(view, "fadeAt 1 s"));

  expect(clips.findAll(".fold summary").map((each) => each.text())).toEqual(["fadeAt 0 s, for 2 s", "fadeAt 4 s, for 2 s", "New clip"]);
  expect(warned.mock.calls.filter(([message]) => String(message).includes("Duplicate keys"))).toEqual([]);
});

test("what is typed in a clip is still there after a look at another part, and the Sequences link leads back to it", async () => {
  boardWith(having());
  const view = await show();
  const lasts = () => labelled(fold(view, "fade"), "Lasts (seconds)").get("input");
  const sequencesLink = () => {
    const found = view.findAllComponents(RouterLinkStub).find((link) => link.classes("part") && link.text() === "Sequences");
    if (found === undefined) throw new Error("no link to Sequences");
    return linkTo(found);
  };

  (fold(view, "fade").element as HTMLDetailsElement).open = true;
  await lasts().setValue(7);
  await view.setProps({ part: "variables", item: null });

  expect(sequencesLink()).toEqual({ id: PROJECT_ID, part: "sequences", item: SHOW });

  await view.setProps({ part: "sequences", item: SHOW });

  expect([(fold(view, "fade").element as HTMLDetailsElement).open, (lasts().element as HTMLInputElement).value]).toEqual([true, "7"]);

  // The list is asked for by name: from then on the link leads to the list.
  await view.setProps({ part: "sequences", item: null });

  expect(view.find("#sequence-name").exists()).toBe(false);
  expect(sequencesLink()).toEqual({ id: PROJECT_ID, part: "sequences", item: "" });
});

test("going back to the action a clip has brings back the values it has", async () => {
  const asked = boardWith(having());
  const view = await show();
  const form = fold(view, "fade");
  const value = (name: string) => (labelled(argument(form, name), "Value").get("input").element as HTMLInputElement).value;

  await labelled(form, "Lasts (seconds)").get("input").setValue(7);
  await labelled(form, "What it does").get("select").setValue("set");
  await labelled(form, "What it does").get("select").setValue("fade");

  expect([value("from"), value("to")]).toEqual(["0", "80"]);
  await save(form);
  expect(operations(asked)).toEqual([{ op: "set_clip", clip: FADE_UP, durationMs: 7000 }]);
});
