import { enableAutoUnmount, flushPromises, mount, RouterLinkStub, type DOMWrapper } from "@vue/test-utils";
import { afterEach, expect, test, vi } from "vitest";

import { known } from "@/known";
import type { Part } from "@/parts";
import { mustPair, session } from "@/session";
import { board, json, state } from "@/testing/board";
import { hardwareFile, KNOWN, led, MAIN_BOARD, mainBoard } from "@/testing/hardware";
import { BRIGHTNESS, brightness, file, greeting, issue, manifest, project, PROJECT_ID } from "@/testing/project";
import ProjectView from "@/views/ProjectView.vue";

// A board whose answers to the requests the test gives, in order; then the project.
function boardWith(...answers: Response[]) {
  return board(state(), () => answers.shift() ?? json(project()));
}

// How the project stands on the board has tests of its own (DeployPanel.test.ts): here it
// asks the board for nothing.
const show = (part: Part = "summary") =>
  mount(ProjectView, {
    props: { id: PROJECT_ID, part },
    global: { stubs: { RouterLink: RouterLinkStub, DeployPanel: true } },
  });
type View = ReturnType<typeof show>;

const OPERATIONS = `/api/projects/${PROJECT_ID}/operations`;
const fold = (view: View, name: string): DOMWrapper<Element> => {
  const found = view.findAll(".fold").find((each) => each.get("summary").text().startsWith(name));
  if (found === undefined) throw new Error(`no variable ${name}`);
  return found;
};
// The fields of a variable's form, in the order they are shown.
const NAME = 0;
const LABEL = 1;
const INITIAL = 2;
const MIN = 3;
const MAX = 4;
const field = (form: DOMWrapper<Element>, index: number) => {
  const found = form.findAll("input")[index];
  if (found === undefined) throw new Error(`no field ${index}`);
  return found;
};
const save = async (form: DOMWrapper<Element>): Promise<void> => {
  await form.get("form").trigger("submit");
  await flushPromises();
};

enableAutoUnmount(afterEach);
afterEach(() => {
  vi.unstubAllGlobals();
  known.value = null;
});

test("a project: its name, that it has no problems, where to download it, and its variables", async () => {
  const asked = boardWith(json(project()));
  const view = show();
  await flushPromises();

  expect(asked).toEqual([{ method: "GET", path: `/api/projects/${PROJECT_ID}`, body: undefined }]);
  expect(view.get(".title").text()).toBe("Shop window");
  expect(view.text()).toContain("It has no problems.");
  const download = view.get("a[download]");
  expect(download.attributes("href")).toContain(`/api/projects/${PROJECT_ID}/archive`);
  const folds = (heading: string): string[] | undefined =>
    view
      .findAll("section")
      .find((each) => each.get("h2").text() === heading)
      ?.findAll(".fold summary")
      .map((each) => each.text());
  expect(folds("Files")).toEqual(["shop.varsVariables", "New file"]);
  expect(folds("shop.vars")).toEqual(["brightnessWhole number", "greetingText", "New variable", "New constant"]);
});

test("a project with problems says how many keep it from running, and lists them all with their file", async () => {
  const problems = [issue(), issue({ severity: "warning", code: "project.time_zone_unknown", params: { timeZone: "Mars/Olympus" }, path: "project.json", pointer: "/timeZone" })];
  boardWith(json(project({ valid: false, problems })));
  const view = show();
  await flushPromises();

  expect(view.get(".notice-warning").text()).toContain("(1)");
  const all = view.findAll("section").find((each) => each.get("h2").text() === "Problems");
  expect(all?.findAll(".issue").map((each) => each.classes())).toEqual([["issue", "issue-error"], ["issue", "issue-warning"]]);
  expect(all?.text()).toContain("Error: The limits of brightness are the wrong way round");
  expect(all?.text()).toContain("Warning: Mars/Olympus is not a time zone.");
  expect(all?.text()).toContain("shop.vars");
  // The variable's own problem is said with it too.
  expect(fold(view, "brightness").get("summary").text()).toContain("Problems: 1");
  expect(fold(view, "greeting").find(".issue").exists()).toBe(false);
});

test("saving the project's own data sends one operation, on the revision this device saw", async () => {
  const after = project({ revision: "sha256:two", name: "Shop" }, undefined, manifest({ name: "Shop" }));
  const asked = boardWith(json(project()), json(after));
  const view = show();
  await flushPromises();
  const form = view.get("form");

  expect(form.get("button[type=submit]").attributes("disabled")).toBeDefined();
  await form.get("input").setValue("Shop");
  await form.get("textarea").setValue("");
  await form.trigger("submit");
  await flushPromises();

  expect(asked[1]).toEqual({
    method: "POST",
    path: OPERATIONS,
    body: { revision: "sha256:one", operation: { op: "set_project", name: "Shop", clear: ["description"] } },
  });
  expect(view.get(".title").text()).toBe("Shop");
});

test("a variable saved says so, and the next change is made on the new revision", async () => {
  const second = project({ revision: "sha256:two" }, [brightness({ max: 255 }), greeting()]);
  const asked = boardWith(json(project()), json(second), json(project({ revision: "sha256:three" })));
  const view = show();
  await flushPromises();
  const form = fold(view, "brightness");

  await field(form, MAX).setValue("255");
  await save(form);

  expect(asked[1]?.body).toEqual({ revision: "sha256:one", operation: { op: "set_variable", variable: BRIGHTNESS, max: 255 } });
  expect(form.get("[role=status]").text()).toBe("Saved in the project.");

  await field(form, LABEL).setValue("Brightness");
  expect(form.find("[role=status]").exists()).toBe(false);
  await save(form);

  expect(asked[2]?.body).toMatchObject({ revision: "sha256:two", operation: { label: "Brightness" } });
});

test("a change the project refuses says why under its form, and what was typed stays", async () => {
  const refusal = json({ code: "project.operation_refused", params: {}, issues: [issue()] }, 422);
  const asked = boardWith(json(project()), refusal);
  const view = show();
  await flushPromises();
  const form = fold(view, "brightness");

  await field(form, MIN).setValue("90");
  await field(form, MAX).setValue("10");
  await save(form);

  expect(form.get("[role=alert]").text()).toContain("The change was not made");
  expect(form.get(".issue").text()).toContain("the minimum (90) is above the maximum (10)");
  expect(field(form, MIN).element.value).toBe("90");
  expect(asked).toHaveLength(2);
  expect(fold(view, "greeting").find(".issue").exists()).toBe(false);
});

test("a change on a project another device changed is not made: the project is read again", async () => {
  const stale = json({ code: "project.revision_stale", params: { revision: "sha256:other" } }, 409);
  const theirs = project({ revision: "sha256:other" }, [brightness({ min: 10 }), greeting()]);
  const asked = boardWith(json(project()), stale, json(theirs));
  const view = show();
  await flushPromises();
  const form = fold(view, "brightness");

  await field(form, MAX).setValue("50");
  await save(form);

  expect(asked[2]).toMatchObject({ method: "GET", path: `/api/projects/${PROJECT_ID}` });
  expect(form.get("[role=alert]").text()).toContain("The project changed on the board after you opened it.");
  // What the other device left is what is shown: nothing typed here goes over it unseen.
  expect(field(form, MIN).element.value).toBe("10");
  expect(field(form, MAX).element.value).toBe("100");
});

test("a change to one variable leaves what is being typed in another alone", async () => {
  const after = project({ revision: "sha256:two" }, [brightness({ max: 255 }), greeting()]);
  boardWith(json(project()), json(after));
  const view = show();
  await flushPromises();

  await field(fold(view, "greeting"), INITIAL).setValue("Good evening");
  await field(fold(view, "brightness"), MAX).setValue("255");
  await save(fold(view, "brightness"));

  expect(field(fold(view, "greeting"), INITIAL).element.value).toBe("Good evening");
});

test("the project is read again when the board says its projects changed", async () => {
  const asked = boardWith(json(project()), json(project({ revision: "sha256:two", name: "Renamed" })));
  const view = show();
  await flushPromises();

  session.state = state({ projects: 1 });
  await flushPromises();

  expect(asked).toHaveLength(2);
  expect(view.get(".title").text()).toBe("Renamed");
});

test("a number whose field is emptied has no value to start with, and cannot be saved", async () => {
  boardWith(json(project()));
  const view = show();
  await flushPromises();
  const form = fold(view, "brightness");

  await field(form, INITIAL).setValue("");

  expect(form.text()).toContain("It needs a value to start with.");
  expect(form.get("button[type=submit]").attributes("disabled")).toBeDefined();
});

test("a yes or no starts with a switch, and a text has no limits", async () => {
  const asked = boardWith(json(project({}, [{ id: "b1", name: "open", type: "boolean", initial: false }, greeting()])));
  const view = show();
  await flushPromises();
  const form = fold(view, "open");

  expect(fold(view, "greeting").findAll("input")).toHaveLength(3);
  await form.get(".switch").trigger("click");
  await save(form);

  expect(asked[1]?.body).toMatchObject({ operation: { op: "set_variable", variable: "b1", initial: true } });
});

test("a manifest that cannot be read is not changed from here, and says so", async () => {
  boardWith(json(project({ valid: false, name: null }, [], "{ not json")));
  const view = show();
  await flushPromises();

  expect(view.get(".title").text()).toBe("A project with no name");
  expect(view.text()).toContain("project.json, cannot be read");
  expect(view.text()).toContain("This file has no variables.");
});

test("a project the board does not keep says so", async () => {
  boardWith(json({ code: "project.unknown", params: { id: PROJECT_ID } }, 404));
  const view = show();
  await flushPromises();

  expect(view.get("[role=alert]").text()).toContain("The board does not keep that project.");
  expect(view.find(".title").exists()).toBe(false);
});

test("an order the board no longer takes from this device sends it to pair again", async () => {
  boardWith(json(project()), json({ code: "pairing.required", params: {} }, 401), json({ required: true, device: null }));
  const view = show();
  await flushPromises();
  const form = fold(view, "brightness");

  await field(form, MAX).setValue("50");
  await save(form);

  expect(mustPair()).toBe(true);
});

test("offline nothing can be saved", async () => {
  boardWith(json(project()));
  const view = show();
  await flushPromises();
  await field(fold(view, "brightness"), MAX).setValue("50");

  session.online = false;
  await flushPromises();

  expect(fold(view, "brightness").get("button[type=submit]").attributes("disabled")).toBeDefined();
});

test("a change to a variable leaves what is being typed of the project itself alone", async () => {
  const after = project({ revision: "sha256:two" }, [brightness({ max: 255 }), greeting()]);
  boardWith(json(project()), json(after));
  const view = show();
  await flushPromises();
  const name = view.get<HTMLInputElement>("form input");

  await name.setValue("Shop at night");
  await field(fold(view, "brightness"), MAX).setValue("255");
  await save(fold(view, "brightness"));

  expect(name.element.value).toBe("Shop at night");
});

test("a project read again and found the same leaves what is being typed alone", async () => {
  boardWith(json(project()), json(project()));
  const view = show();
  await flushPromises();
  const name = view.get<HTMLInputElement>("form input");
  await name.setValue("Shop at night");
  await field(fold(view, "greeting"), INITIAL).setValue("Good evening");

  // The connection went and came back: the project is asked for again.
  session.online = false;
  await flushPromises();
  session.online = true;
  await flushPromises();

  expect(name.element.value).toBe("Shop at night");
  expect(field(fold(view, "greeting"), INITIAL).element.value).toBe("Good evening");
});

test("another project asked for takes the one shown away at once: nothing of one is saved on the other", async () => {
  boardWith(json(project()));
  const view = show();
  await flushPromises();
  // The board takes its time to answer for the other one.
  vi.stubGlobal("fetch", () => new Promise<Response>(() => undefined));

  await view.setProps({ id: "another" });

  expect(view.find(".title").exists()).toBe(false);
  expect(view.find("form").exists()).toBe(false);
  expect(view.text()).toContain("Asking the board for the project");
});

test("a value to start with that is none of the variable's type is said, and saving gives it the one shown", async () => {
  const asked = boardWith(json(project({ valid: false }, [greeting({ initial: 7 }), brightness()])));
  const view = show();
  await flushPromises();
  const form = fold(view, "greeting");

  expect(form.text()).toContain("The value it starts with is not one of its type");
  expect(fold(view, "brightness").text()).not.toContain("not one of its type");
  await save(form);

  expect(asked[1]?.body).toMatchObject({ operation: { op: "set_variable", initial: "" } });
});

test("a state that says nothing new of the projects asks for nothing: a show says several a second", async () => {
  const asked = boardWith(json(project()));
  show();
  await flushPromises();

  for (let beat = 0; beat < 5; beat += 1) {
    session.state = state({ panic: beat % 2 === 0 });
    await flushPromises();
  }

  expect(asked).toHaveLength(1);
});

test("the answer to a change of one project is not shown as another, opened meanwhile", async () => {
  boardWith(json(project()));
  const view = show();
  await flushPromises();
  const other = project({ id: "another", name: "Evening lights", revision: "sha256:theirs" });
  let answerChange: (answer: Response) => void = () => undefined;
  vi.stubGlobal("fetch", (_: URL, init: RequestInit) =>
    init.method === "POST"
      ? new Promise<Response>((resolve) => {
          answerChange = resolve;
        })
      : Promise.resolve(json(other)),
  );
  const form = fold(view, "brightness");
  await field(form, MAX).setValue("255");
  await form.get("form").trigger("submit");

  await view.setProps({ id: "another" });
  await flushPromises();
  answerChange(json(project({ revision: "sha256:two" })));
  await flushPromises();

  expect(view.get(".title").text()).toBe("Evening lights");
});

test("a folder renamed sends one operation for each file, each on the revision the one before left", async () => {
  const [first, second] = ["0b6f7d2e-58a0-4d0f-9a36-4a1d7c0a1e11", "5a0e7c1d-2b3f-4c6a-8d9e-1f2a3b4c5d6e"];
  const files = (one: string, other: string) => [
    { path: "project.json", bytes: 2, text: JSON.stringify(manifest()) },
    { path: one, bytes: 2, text: JSON.stringify({ id: first }) },
    { path: other, bytes: 2, text: JSON.stringify({ id: second }) },
  ];
  const asked = boardWith(
    json(project({ files: files("scenes/a.sec", "scenes/b.sec") })),
    json(project({ revision: "sha256:two", files: files("shows/a.sec", "scenes/b.sec") })),
    json(project({ revision: "sha256:three", files: files("shows/a.sec", "shows/b.sec") })),
  );
  const view = show();
  await flushPromises();
  const form = view.get(".folder > .folder-form");

  await form.get("input").setValue("shows");
  await form.get("form").trigger("submit");
  await flushPromises();

  expect(asked.slice(1)).toEqual([
    { method: "POST", path: OPERATIONS, body: { revision: "sha256:one", operation: { op: "move_file", file: first, path: "shows/a.sec" } } },
    { method: "POST", path: OPERATIONS, body: { revision: "sha256:two", operation: { op: "move_file", file: second, path: "shows/b.sec" } } },
  ]);
  expect(view.findAll(".folder > summary").map((each) => each.text())).toEqual(["shows/"]);
});

test("two changes asked at once are made one after the other, the second on the revision the first left", async () => {
  const asked = boardWith(
    json(project()),
    json(project({ revision: "sha256:two" }, [brightness({ label: "Light" }), greeting()])),
    json(project({ revision: "sha256:three" }, [brightness({ label: "Light" }), greeting({ label: "Hello" })])),
  );
  const view = show();
  await flushPromises();
  await field(fold(view, "brightness"), LABEL).setValue("Light");
  await field(fold(view, "greeting"), LABEL).setValue("Hello");

  void fold(view, "brightness").get("form").trigger("submit");
  void fold(view, "greeting").get("form").trigger("submit");
  await flushPromises();

  expect(asked.slice(1).map((each) => (each.body as { revision: string }).revision)).toEqual(["sha256:one", "sha256:two"]);
});

// --- The parts of a project ------------------------------------------------------------------

const wired = () =>
  project({
    files: [
      file("project.json", manifest()),
      hardwareFile([mainBoard()], [led(), { id: "e2", name: "Probe", board: MAIN_BOARD, type: "thermometer", pin: 99 }]),
    ],
  });
const shownHeadings = (view: View): string[] =>
  view
    .findAll("h2")
    .filter((each) => each.element.closest('[style*="display: none"]') === null)
    .map((each) => each.text());
// What the rows of the hardware say, folded.
const rows = (view: View): string[][] =>
  view
    .findAll(".fold summary")
    .filter((each) => each.find(".row-name").exists() && each.element.closest("section")?.querySelector(".file-heading")?.textContent === "shop.hw")
    .map((row) => row.findAll("span").map((each) => each.text()));

test("a project is shown a part at a time, and the links to the parts say which one is open", async () => {
  boardWith(json(project({ valid: false, problems: [issue()] })));
  const view = show();
  await flushPromises();
  const links = view.findAllComponents(RouterLinkStub).filter((link) => link.classes("part"));

  expect(links.map((link) => link.text())).toEqual(["Summary", "Files", "Variables", "Hardware", "Sequences", "Automations"]);
  // Each names no item: the address of a part does not keep the sequence that was open.
  expect(links.map((link): unknown => link.props("to"))).toEqual(
    ["", "files", "variables", "hardware", "sequences", "automations"].map((part) => ({ name: "project", params: { id: PROJECT_ID, part, item: "" } })),
  );
  expect(links.map((link) => link.attributes("aria-current"))).toEqual(["page", undefined, undefined, undefined, undefined, undefined]);
  expect(shownHeadings(view)).toEqual(["Shop window", "Project", "Problems"]);

  await view.setProps({ part: "files" });
  expect(shownHeadings(view)).toEqual(["Shop window", "Files"]);
  await view.setProps({ part: "variables" });
  expect(shownHeadings(view)).toEqual(["Shop window", "shop.vars"]);
  await view.setProps({ part: "hardware" });
  expect(shownHeadings(view)).toEqual(["Shop window", "Hardware"]);
  expect(view.get("nav").findAll("[aria-current=page]").map((link) => link.text())).toEqual(["Hardware"]);
  await view.setProps({ part: "sequences" });
  expect(shownHeadings(view)).toEqual(["Shop window", "Sequences"]);
  await view.setProps({ part: "automations" });
  expect(shownHeadings(view)).toEqual(["Shop window", "Automations", "Events", "Schedules"]);
});

test("what is being typed in one part is still there after a look at another", async () => {
  boardWith(json(project()));
  const view = show("variables");
  await flushPromises();
  await field(fold(view, "greeting"), INITIAL).setValue("Good evening");

  await view.setProps({ part: "files" });
  await view.setProps({ part: "variables" });

  expect(field(fold(view, "greeting"), INITIAL).element.value).toBe("Good evening");
});

test("the hardware is said with what the board knows of it: the name of the model, and the pin of the header", async () => {
  const asked = boardWith(json(wired()), json(KNOWN));
  const view = show("hardware");
  await flushPromises();

  expect(asked.map((each) => each.path)).toEqual([`/api/projects/${PROJECT_ID}`, "/api/hardware"]);
  expect(rows(view)).toEqual([
    ["Main board", "Raspberry Pi 4 Model B"],
    ["Window LED", "Level output (dimmable LED)", "GPIO 18, pin 12 of the header"],
    // A type and a pin this version knows nothing of are said as the file writes them.
    ["Probe", "thermometer", "GPIO 99"],
  ]);
});

test("what the board knows is asked for only by the part that shows it, and once", async () => {
  const asked = boardWith(json(wired()), json(KNOWN));
  const view = show();
  await flushPromises();
  expect(asked).toHaveLength(1);

  await view.setProps({ part: "hardware" });
  await flushPromises();
  await view.setProps({ part: "files" });
  await view.setProps({ part: "hardware" });
  await flushPromises();

  expect(asked.map((each) => each.path)).toEqual([`/api/projects/${PROJECT_ID}`, "/api/hardware"]);
});

test("a board that does not say what it knows leaves the hardware as the project writes it, and is asked again when it is back", async () => {
  const asked = boardWith(json(wired()), json({ code: "http.500", params: {} }, 500), json(wired()), json(KNOWN));
  const view = show("hardware");
  await flushPromises();

  expect(rows(view)[0]).toEqual(["Main board", "rpi4b"]);
  expect(rows(view)[1]).toEqual(["Window LED", "Level output (dimmable LED)", "GPIO 18"]);
  // Nothing new is made, and nothing is rewired, with what the board has not said.
  expect(view.text()).toContain("The board has not said which boards and drivers it knows.");
  expect(view.text()).not.toContain("New element");
  expect(view.text()).not.toContain("New board");

  session.online = false;
  await flushPromises();
  session.online = true;
  await flushPromises();

  expect(asked).toHaveLength(4);
  expect(rows(view)[0]).toEqual(["Main board", "Raspberry Pi 4 Model B"]);
  expect(view.text()).toContain("New element");
});

test("a project with no hardware file says where one is made", async () => {
  boardWith(json(project()), json(KNOWN));
  const view = show("hardware");
  await flushPromises();
  const part = view.findAll("section").find((each) => each.find("h2").text() === "Hardware");

  expect(part?.text()).toContain("this project has none yet");
  expect(part?.findComponent(RouterLinkStub).props("to")).toEqual({ name: "project", params: { id: PROJECT_ID, part: "files" } });
});

// --- Variables and constants -----------------------------------------------------------------

const CLOSING = { id: "c1", name: "CLOSING", type: "text", value: "20:00" };
const vars = (variables: unknown[], constants: unknown[] = [], id: unknown = "f1") =>
  file("shop.vars", { id, kind: "variables", schemaVersion: 1, constants, variables });
// A project whose sequence writes the name of a variable and of a constant.
const used = (over: Partial<ReturnType<typeof project>> = {}) =>
  project({
    files: [
      file("project.json", manifest()),
      vars([brightness(), greeting()], [CLOSING]),
      file("scenes/open.sec", { id: "s1", when: "brightness > 10 and CLOSING" }),
    ],
    ...over,
  });
const UUID = /^[0-9a-f-]{36}$/;
// What the sections of the `.vars` files list, in order.
const listed = (view: View): string[] =>
  view
    .findAll("section")
    .filter((each) => each.find(".file-heading").exists())
    .flatMap((each) => each.findAll(".fold summary").map((summary) => summary.text()));
const operationOf = (asked: { body: unknown } | undefined): unknown => (asked?.body as { operation: unknown }).operation;
const press = async (within: DOMWrapper<Element>, word: string): Promise<void> => {
  const button = within.findAll("button").find((each) => each.text() === word);
  if (button === undefined) throw new Error(`no button ${word}`);
  await button.trigger("click");
  await flushPromises();
};

test("a new variable is made in its file with an id made here, and the form is ready for another", async () => {
  const after = project({ revision: "sha256:two" }, [brightness(), greeting(), { id: "v3", name: "speed", type: "number", initial: 2.5 }]);
  const asked = boardWith(json(project()), json(after));
  const view = show("variables");
  await flushPromises();
  const form = fold(view, "New variable");

  expect(form.get("button[type=submit]").attributes("disabled")).toBeDefined();
  await form.get("input[type=text]").setValue("speed");
  expect(form.text()).toContain("It needs a value.");
  await form.get("input[type=number]").setValue("2.5");
  await save(form);

  expect(operationOf(asked[1])).toEqual({ op: "create_variable", file: "f1", id: expect.stringMatching(UUID), name: "speed", type: "number", initial: 2.5 });
  expect(form.get("[role=status]").text()).toBe("Saved in the project.");
  expect(form.get<HTMLInputElement>("input[type=text]").element.value).toBe("");
  expect(fold(view, "speed").exists()).toBe(true);
});

test("a new variable the project refuses says why, and what was typed stays", async () => {
  const twice = issue({ code: "name.duplicate", params: { name: "brightness" }, path: null, pointer: null, fileId: null });
  boardWith(json(project()), json({ code: "project.operation_refused", params: {}, issues: [twice] }, 422));
  const view = show("variables");
  await flushPromises();
  const form = fold(view, "New variable");

  await form.get("select").setValue("text");
  await form.get("input[type=text]").setValue("brightness");
  await save(form);

  expect(form.find(".issue").exists()).toBe(true);
  expect(form.get<HTMLInputElement>("input[type=text]").element.value).toBe("brightness");
});

test("a variable renamed says who seems to write the old name before it is saved", async () => {
  const asked = boardWith(json(used()));
  const view = show("variables");
  await flushPromises();
  const form = fold(view, "brightness");

  expect(form.find(".paths").exists()).toBe(false);
  await field(form, NAME).setValue("light");

  expect(form.text()).toContain("These files seem to use the name brightness.");
  expect(form.findAll(".paths li").map((each) => each.text())).toEqual(["scenes/open.sec"]);
  await save(form);
  expect(operationOf(asked[1])).toEqual({ op: "set_variable", variable: BRIGHTNESS, name: "light" });
});

test("a variable with no name to give cannot be saved", async () => {
  boardWith(json(project()));
  const view = show("variables");
  await flushPromises();
  const form = fold(view, "brightness");

  await field(form, NAME).setValue(" ");

  expect(form.text()).toContain("It needs a name.");
  expect(form.get("button[type=submit]").attributes("disabled")).toBeDefined();
});

test("a number made a text says what it loses, starts from an empty value and is sent as one change", async () => {
  const asked = boardWith(json(project()));
  const view = show("variables");
  await flushPromises();
  const form = fold(view, "brightness");

  await form.get("select").setValue("text");

  expect(form.text()).toContain("Its smallest and largest value and its step will be taken away");
  expect(form.findAll("input[type=number]")).toHaveLength(0);
  await save(form);
  expect(operationOf(asked[1])).toEqual({ op: "set_variable", variable: BRIGHTNESS, type: "text", initial: "", clear: ["min", "max"] });
});

test("a text made a number needs a value to start with before it can be saved", async () => {
  const asked = boardWith(json(project()));
  const view = show("variables");
  await flushPromises();
  const form = fold(view, "greeting");

  await form.get("select").setValue("number");
  expect(form.text()).toContain("It needs a value to start with.");
  expect(form.get("button[type=submit]").attributes("disabled")).toBeDefined();

  await form.get("input[type=number]").setValue("4");
  await save(form);
  expect(operationOf(asked[1])).toMatchObject({ op: "set_variable", type: "number", initial: 4 });
});

test("a type put back is no change, and the value it had is not sent as another", async () => {
  boardWith(json(project()));
  const view = show("variables");
  await flushPromises();
  const form = fold(view, "brightness");

  await form.get("select").setValue("number");
  await form.get("select").setValue("integer");

  expect(form.get("button[type=submit]").attributes("disabled")).toBeDefined();
});

test("deleting a variable is asked for twice, saying who seems to use it", async () => {
  const asked = boardWith(json(used()), json(used({ revision: "sha256:two" })));
  const view = show("variables");
  await flushPromises();
  const form = fold(view, "brightness");

  await press(form, "Delete");
  expect(asked).toHaveLength(1);
  expect(form.text()).toContain("brightness will be taken out of the project.");
  expect(form.text()).toContain("These files seem to use its name");
  expect(form.findAll(".paths li").map((each) => each.text())).toEqual(["scenes/open.sec"]);

  await press(form, "Cancel");
  expect(form.find(".paths").exists()).toBe(false);
  await press(form, "Delete");
  await press(form, "Delete brightness");
  expect(operationOf(asked[1])).toEqual({ op: "delete_variable", variable: BRIGHTNESS });
});

test("the constants of a file are under its variables, and one is changed as one operation", async () => {
  const asked = boardWith(json(used()));
  const view = show("variables");
  await flushPromises();
  const form = fold(view, "CLOSING");

  expect(view.findAll("h3").map((each) => each.text())).toEqual(["Variables", "Constants"]);
  expect(form.get("summary").text()).toBe("CLOSINGText");
  const [name, value] = form.findAll("input[type=text]");
  await value?.setValue("21:00");
  await name?.setValue("CLOSES");
  expect(form.findAll(".paths li").map((each) => each.text())).toEqual(["scenes/open.sec"]);
  await save(form);

  expect(operationOf(asked[1])).toEqual({ op: "set_constant", constant: "c1", name: "CLOSES", value: "21:00" });
});

test("a new constant and a constant deleted are one operation each", async () => {
  const asked = boardWith(json(used()), json(used({ revision: "sha256:two" })), json(used({ revision: "sha256:three" })));
  const view = show("variables");
  await flushPromises();
  const create = fold(view, "New constant");

  await create.get("select").setValue("boolean");
  await create.get("input[type=text]").setValue("OPEN");
  await create.get(".switch").trigger("click");
  await save(create);
  expect(operationOf(asked[1])).toEqual({ op: "create_constant", file: "f1", id: expect.stringMatching(UUID), name: "OPEN", type: "boolean", value: true });

  await press(fold(view, "CLOSING"), "Delete");
  await press(fold(view, "CLOSING"), "Delete CLOSING");
  expect(asked[2]?.body).toEqual({ revision: "sha256:two", operation: { op: "delete_constant", constant: "c1" } });
});

test("a project with no file of variables says where one is made", async () => {
  boardWith(json(project({ files: [file("project.json", manifest())] })));
  const view = show("variables");
  await flushPromises();
  const part = view.findAll("section").find((each) => each.find("h2").text() === "Variables");

  expect(part?.text()).toContain("this project has none yet");
  expect(part?.findComponent(RouterLinkStub).props("to")).toEqual({ name: "project", params: { id: PROJECT_ID, part: "files" } });
});

test("each file of variables is a section with what it holds; one whose id cannot be read takes nothing new", async () => {
  const files = [
    file("project.json", manifest()),
    file("night/extra.vars", { id: "f2", constants: [CLOSING], variables: [] }),
    vars([brightness()], [], 7),
  ];
  boardWith(json(project({ files })));
  const view = show("variables");
  await flushPromises();
  const [night, shop] = view.findAll("section").filter((each) => each.find(".file-heading").exists());

  expect([night?.get("h2").text(), shop?.get("h2").text()]).toEqual(["night/extra.vars", "shop.vars"]);
  expect(night?.findAll(".fold summary").map((each) => each.text())).toEqual(["New variable", "CLOSINGText", "New constant"]);
  expect(night?.text()).toContain("This file has no variables.");
  expect(shop?.findAll(".fold summary").map((each) => each.text())).toEqual(["brightnessWhole number"]);
  expect(shop?.text()).toContain("its id cannot be read");
});

test("a variable deleted leaves the next one as it was: its value, nothing to save, and closed", async () => {
  boardWith(json(project()), json(project({ revision: "sha256:two" }, [greeting()])));
  const view = show("variables");
  await flushPromises();
  const first = fold(view, "brightness");
  (first.element as HTMLDetailsElement).open = true;

  await press(first, "Delete");
  await press(first, "Delete brightness");
  const next = fold(view, "greeting");

  expect(listed(view)).toEqual(["greetingText", "New variable", "New constant"]);
  expect(field(next, INITIAL).element.value).toBe("Hello");
  expect(next.get("select").element.value).toBe("text");
  expect(next.get("button[type=submit]").attributes("disabled")).toBeDefined();
  expect((next.element as HTMLDetailsElement).open).toBe(false);
  expect(next.find("[role=status]").exists()).toBe(false);
});

test("a variable deleted leaves what is being typed in the ones after it", async () => {
  const third = { id: "v3", name: "speed", type: "number", initial: 2 };
  boardWith(json(project({}, [brightness(), greeting(), third])), json(project({ revision: "sha256:two" }, [greeting(), third])));
  const view = show("variables");
  await flushPromises();
  await field(fold(view, "speed"), LABEL).setValue("Speed of the fan");

  await press(fold(view, "brightness"), "Delete");
  await press(fold(view, "brightness"), "Delete brightness");

  expect(field(fold(view, "speed"), LABEL).element.value).toBe("Speed of the fan");
  expect(field(fold(view, "greeting"), LABEL).element.value).toBe("");
});

test("a constant deleted leaves the next one as it was", async () => {
  const limit = { id: "c2", name: "LIMIT", type: "integer", value: 500 };
  const having = (constants: unknown[], revision: string) =>
    project({ revision, files: [file("project.json", manifest()), vars([], constants)] });
  boardWith(json(having([CLOSING, limit], "sha256:one")), json(having([limit], "sha256:two")));
  const view = show("variables");
  await flushPromises();

  await press(fold(view, "CLOSING"), "Delete");
  await press(fold(view, "CLOSING"), "Delete CLOSING");
  const next = fold(view, "LIMIT");

  expect(next.get<HTMLInputElement>("input[type=number]").element.value).toBe("500");
  expect(next.get("button[type=submit]").attributes("disabled")).toBeDefined();
});

test("a variable another device gave another type is shown with the value it has now", async () => {
  boardWith(json(project()), json(project({ revision: "sha256:two" }, [brightness({ type: "text", initial: "dim", min: undefined, max: undefined }), greeting()])));
  const view = show("variables");
  await flushPromises();

  session.state = state({ projects: 1 });
  await flushPromises();
  const form = fold(view, "brightness");

  expect(form.get("select").element.value).toBe("text");
  expect(field(form, INITIAL).element.value).toBe("dim");
  expect(form.get("button[type=submit]").attributes("disabled")).toBeDefined();
});

test("two variables with one id are two rows all the same", async () => {
  boardWith(json(project({ valid: false }, [brightness(), brightness({ name: "copy" })])));
  const view = show("variables");
  await flushPromises();

  expect(listed(view).slice(0, 2)).toEqual(["brightnessWhole number", "copyWhole number"]);
});

test("a constant whose value is none of its type says why it can be saved untouched", async () => {
  const broken = { id: "c2", name: "LIMIT", type: "text", value: 500 };
  const asked = boardWith(json(project({ valid: false, files: [file("project.json", manifest()), vars([], [CLOSING, broken])] })));
  const view = show("variables");
  await flushPromises();
  const form = fold(view, "LIMIT");

  expect(form.text()).toContain("Its value is not one of its type");
  expect(fold(view, "CLOSING").text()).not.toContain("not one of its type");
  await save(form);
  expect(operationOf(asked[1])).toEqual({ op: "set_constant", constant: "c2", value: "" });
});

test("who seems to use a name is looked for only when it is about to be said", async () => {
  const parse = vi.spyOn(JSON, "parse");
  const parsedToShow = async (variables: unknown[]): Promise<number> => {
    parse.mockClear();
    boardWith(json(project({}, variables)));
    const view = show("variables");
    await flushPromises();
    view.unmount();
    return parse.mock.calls.length;
  };

  // Showing more variables reads the files no more times: none looks for who uses it.
  expect(await parsedToShow([brightness(), greeting(), { id: "v3", name: "speed", type: "number", initial: 2 }])).toBe(
    await parsedToShow([brightness()]),
  );

  boardWith(json(used()));
  const view = show("variables");
  await flushPromises();
  parse.mockClear();
  await press(fold(view, "brightness"), "Delete");
  expect(parse.mock.calls.length).toBeGreaterThan(0);
  expect(fold(view, "brightness").findAll(".paths li").map((each) => each.text())).toEqual(["scenes/open.sec"]);
  parse.mockRestore();
});

test("how the project stands on the board is said with what it says of itself, and nowhere else", async () => {
  boardWith(json(project()));
  const view = show();
  await flushPromises();

  expect(view.findComponent({ name: "DeployPanel" }).exists()).toBe(true);
  await view.setProps({ part: "files" });
  expect(view.findComponent({ name: "DeployPanel" }).exists()).toBe(false);
});

test("a package asked of a project that changed meanwhile has the project read again", async () => {
  const asked = boardWith(json(project()), json(project({ revision: "sha256:two" })));
  const view = show();
  await flushPromises();

  view.findComponent({ name: "DeployPanel" }).vm.$emit("stale");
  await flushPromises();

  expect(asked.map((each) => each.path)).toEqual([`/api/projects/${PROJECT_ID}`, `/api/projects/${PROJECT_ID}`]);
});

test("the row that makes a new one is told from the rows of what there is, and what deletes from what saves", async () => {
  boardWith(json(project()));
  const view = show("variables");
  await flushPromises();

  const made = [fold(view, "New variable"), fold(view, "New constant")];
  expect(made.every((row) => row.classes("fold-new") && row.find("summary .icon").exists())).toBe(true);
  expect(fold(view, "brightness").classes("fold-new")).toBe(false);
  const remove = fold(view, "brightness").findAll("button").filter((button) => button.classes("button-danger"));
  expect(remove.map((button) => button.text())).toEqual(["Delete"]);
});
