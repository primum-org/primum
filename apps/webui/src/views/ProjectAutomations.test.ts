// The Automations part of a project's page: the automations, the events and the
// schedules, each with its form, and the forms that make new ones.

import { enableAutoUnmount, flushPromises, mount, RouterLinkStub, type DOMWrapper } from "@vue/test-utils";
import { afterEach, expect, test, vi } from "vitest";

import { known } from "@/known";
import { automationFile, DOOR, eventFile, GREET, HOURS, LIMIT, PAUSED, scheduleFile, VISITS, WEEK } from "@/testing/automations";
import { board, json, state, type Asked } from "@/testing/board";
import { hardwareFile, KNOWN } from "@/testing/hardware";
import { file, issue, manifest, project, PROJECT_ID } from "@/testing/project";
import { sequenceFile, SHOW } from "@/testing/sequences";
import ProjectView from "@/views/ProjectView.vue";

type Over = Parameters<typeof project>[0];
type ProjectFile = ReturnType<typeof file>;
const SEEN = [{ folder: "", names: [LIMIT, PAUSED, VISITS] }];
const having = (files: ProjectFile[] = [eventFile(), scheduleFile(), automationFile()], over: Over = {}) =>
  project({
    files: [file("project.json", manifest({ timeZone: "Europe/Madrid" })), hardwareFile(), sequenceFile(), ...files],
    seen: SEEN,
    ...over,
  });

// A board that answers each question by what is asked; an operation, with `changes` in
// turn and then with the project as it was.
function boardWith(first: ReturnType<typeof project>, changes: Response[] = []) {
  const asked: Asked[] = board(state(), () => {
    const last = asked.at(-1);
    if (last?.path.endsWith("/hardware")) return json(KNOWN);
    if (last?.method === "POST") return changes.shift() ?? json(first);
    return json(first);
  });
  return asked;
}

async function show() {
  const view = mount(ProjectView, {
    props: { id: PROJECT_ID, part: "automations" },
    global: { stubs: { RouterLink: RouterLinkStub } },
  });
  await flushPromises();
  return view;
}
type View = Awaited<ReturnType<typeof show>>;
type Within = Omit<DOMWrapper<Element>, "exists">;

const section = (view: View, heading: string): Within => {
  const found = view.findAll("section").find((each) => each.find("h2").exists() && each.get("h2").text() === heading);
  if (found === undefined) throw new Error(`no section ${heading}`);
  return found;
};
const fold = (view: View, name: string): Within => {
  const found = view.findAll(".fold").find((each) => each.get("summary").text().startsWith(name));
  if (found === undefined) throw new Error(`no row ${name}`);
  return found;
};
const labelled = (form: Within, label: string): Within => {
  const found = form.findAll(".form-field").find((each) => each.get("span").text() === label);
  if (found === undefined) throw new Error(`no field ${label}`);
  return found;
};
const group = (form: Within, legend: string): Within => {
  const found = form.findAll("fieldset").find((each) => each.get("legend").text() === legend);
  if (found === undefined) throw new Error(`no group ${legend}`);
  return found;
};
const check = (within: Within, word: string): Omit<DOMWrapper<HTMLInputElement>, "exists"> => {
  const found = within.findAll("label.check").find((each) => each.get("span").text() === word);
  if (found === undefined) throw new Error(`no box ${word}`);
  return found.get<HTMLInputElement>("input");
};
const press = async (within: Within, word: string): Promise<void> => {
  const button = within.findAll("button").find((each) => each.text() === word);
  if (button === undefined) throw new Error(`no button ${word}`);
  await button.trigger("click");
  await flushPromises();
};
const save = async (form: Within): Promise<void> => {
  await form.get("form").trigger("submit");
  await flushPromises();
};
const submit = (form: Within) => form.get("button[type=submit]");
const options = (select: Within): string[] => select.findAll("option").map((each) => each.text());
const operations = (asked: Asked[]): unknown[] =>
  asked.filter((each) => each.method === "POST").map((each) => (each.body as { operation: unknown }).operation);
const UUID = /^[0-9a-f-]{36}$/;
// Chooses a folder that is not there yet, made inside the project's own.
async function inNewFolder(view: View, name: string): Promise<void> {
  const chooser = view.get(".chooser");
  await chooser.get('button[aria-label="New folder in Project"]').trigger("click");
  await chooser.get(".chooser-doing input").setValue(name);
  await chooser.get(".chooser-doing").trigger("submit");
}

enableAutoUnmount(afterEach);
afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
  known.value = null;
});

test("the automations, the events and the schedules of a project are listed, each with what it is", async () => {
  boardWith(having(undefined, { problems: [issue({ path: "greet.auto", pointer: "/if" })] }));
  const view = await show();
  const rows = (heading: string): string[] => section(view, heading).findAll(".folds > .fold > summary").map((each) => each.text());

  expect(rows("Automations")).toEqual(["GreetSteps: 2Problems: 1", "New automation"]);
  expect(rows("Events")).toEqual(["DoorAn element of the hardware", "New event"]);
  expect(rows("Schedules")).toEqual(["HoursTimes: 1 · Windows: 1", "New schedule"]);
});

test("a project with none says so, and a schedule without a time zone says where it is set", async () => {
  boardWith(project({ files: [file("project.json", manifest()), scheduleFile()] }));
  const view = await show();

  expect(section(view, "Automations").text()).toContain("This folder has no automations yet.");
  expect(section(view, "Events").text()).toContain("This folder has no events yet.");
  expect(section(view, "Schedules").get("[role=status]").text()).toContain("has no time zone");
  expect(section(view, "Schedules").getComponent(RouterLinkStub).props("to")).toMatchObject({ params: { part: "" } });
});

test("an event offers the inputs of the project, and with another source loses its element", async () => {
  const asked = boardWith(having());
  const view = await show();
  const form = fold(view, "Door");

  expect(options(labelled(form, "Element"))).toEqual(["Choose an element", "Sensor"]);
  await labelled(form, "Where it comes from").get("select").setValue("ui");
  // The last is of what moves it to another folder, not of what the event says.
  expect(form.findAll("label").map((each) => each.get("span").text())).toEqual(["Name", "Where it comes from", "Folder"]);
  await save(form);

  expect(operations(asked)).toEqual([{ op: "set_event", event: DOOR, source: "ui", clear: ["element", "trigger"] }]);
});

test("an event that names an element the project lacks shows it, and is still renamed", async () => {
  const asked = boardWith(having([eventFile({ element: "gone" })]));
  const view = await show();
  const form = fold(view, "Door");

  expect(options(labelled(form, "Element"))).toContain("An element the project does not have");
  await labelled(form, "Name").get("input").setValue("Back door");
  await save(form);

  expect(operations(asked)).toEqual([{ op: "set_event", event: DOOR, name: "Back door" }]);
});

test("a schedule gives its times whole when one is added, and is not saved while one lacks its hour", async () => {
  const asked = boardWith(having());
  const view = await show();
  const form = fold(view, "Hours");

  await press(form, "Add a time");
  expect(submit(form).attributes("disabled")).toBeDefined();
  expect(form.text()).toContain("needs at least one day and its hours");
  const added = group(form, "Time 2");
  await check(added, "Sat").setValue(false);
  await check(added, "Sun").setValue(false);
  await labelled(added, "At").get("input").setValue("09:15");
  await save(form);

  expect(operations(asked)).toEqual([
    {
      op: "set_schedule",
      schedule: HOURS,
      times: [
        { days: WEEK, at: "20:30" },
        { days: WEEK, at: "09:15" },
      ],
    },
  ]);
});

test("a schedule whose last window is removed has its windows taken away", async () => {
  const asked = boardWith(having());
  const view = await show();
  const form = fold(view, "Hours");

  await press(group(form, "Window 1"), "Remove");
  await save(form);

  expect(operations(asked)).toEqual([{ op: "set_schedule", schedule: HOURS, clear: ["windows"] }]);
});

test("an automation shows what starts it, its schedules, its condition and its steps", async () => {
  boardWith(having());
  const view = await show();
  const form = fold(view, "Greet");

  expect(check(group(form, "What starts it"), "Door").element.checked).toBe(true);
  expect(check(group(form, "What starts it"), "Hours").element.checked).toBe(false);
  expect(check(group(form, "Only while these schedules are open"), "Hours").element.checked).toBe(true);
  expect(labelled(form, "Only if").get<HTMLTextAreaElement>("textarea").element.value).toBe("visits < 10");
  expect(labelled(group(form, "Step 1"), "Sequence").get<HTMLSelectElement>("select").element.value).toBe(SHOW);
  expect(labelled(group(form, "Step 2"), "Variable").get<HTMLSelectElement>("select").element.value).toBe("visits");
  expect(submit(form).attributes("disabled")).toBeDefined();
});

test("a step moved up is saved with what the automation does given whole", async () => {
  const asked = boardWith(having());
  const view = await show();
  const form = fold(view, "Greet");

  await form.get("[aria-label='Move step 2 up']").trigger("click");
  expect(group(form, "Step 1").find("select").element).toHaveProperty("value", "increment_variable");
  await save(form);

  expect(operations(asked)).toEqual([
    {
      op: "set_automation",
      automation: GREET,
      do: [
        { action: "increment_variable", variable: "visits" },
        { action: "start_sequence", sequence: SHOW },
      ],
    },
  ]);
});

test("a step that sets a variable offers the variables it sees and a field of the variable's type", async () => {
  const asked = boardWith(having());
  const view = await show();
  const form = fold(view, "Greet");

  await press(form, "Add a step");
  const step = group(form, "Step 3");
  await labelled(step, "Action").get("select").setValue("set_variable");
  expect(options(labelled(step, "Variable"))).toEqual(["Choose a variable", "paused", "visits"]);
  expect(step.text()).toContain("It needs its sequence, or its variable and a value.");
  await labelled(step, "Variable").get("select").setValue("paused");
  await step.get("button.switch").trigger("click");
  await labelled(step, "Action").get("select").setValue("increment_variable");
  expect(options(labelled(step, "Variable"))).toEqual(["Choose a variable", "paused · not a variable it sees", "visits"]);
  await labelled(step, "Action").get("select").setValue("set_variable");
  await step.get("button.switch").trigger("click");
  await save(form);

  expect(operations(asked)).toEqual([
    {
      op: "set_automation",
      automation: GREET,
      do: [
        { action: "start_sequence", sequence: SHOW },
        { action: "increment_variable", variable: "visits" },
        { action: "set_variable", variable: "paused", value: true },
      ],
    },
  ]);
});

test("a name pressed is written in the condition, and what the board could not read shows under it", async () => {
  const unreadable = issue({ code: "expression.syntax", params: { position: 12, found: "" }, path: "greet.auto", pointer: "/if" });
  const refusal = json({ error: { code: "project.operation_refused", params: {} }, issues: [unreadable] }, 422);
  const asked = boardWith(having(undefined, { problems: [issue({ code: "name.unknown", params: { name: "visitors" }, path: "greet.auto", pointer: "/if" })] }), [refusal]);
  const view = await show();
  const form = fold(view, "Greet");
  const names = form.get(".chips");

  expect(names.findAll("button").map((each) => each.text())).toEqual(["limit", "paused", "visits"]);
  expect(form.findAll(".issues")).toHaveLength(1);
  await labelled(form, "Only if").get("textarea").setValue("visits <");
  await press(names, "limit");
  expect(labelled(form, "Only if").get<HTMLTextAreaElement>("textarea").element.value).toBe("visits < limit");
  await save(form);

  expect(operations(asked)).toEqual([{ op: "set_automation", automation: GREET, if: "visits < limit" }]);
  expect(form.findAll(".issues")).toHaveLength(2);
});

test("an automation is turned off and its schedules taken away in one change", async () => {
  const asked = boardWith(having());
  const view = await show();
  const form = fold(view, "Greet");

  await form.get("button.switch").trigger("click");
  await check(group(form, "Only while these schedules are open"), "Hours").setValue(false);
  await save(form);

  expect(operations(asked)).toEqual([{ op: "set_automation", automation: GREET, enabled: false, clear: ["during"] }]);
});

test("a new automation needs a name, something to start it and a step, and is made with all of it", async () => {
  const asked = boardWith(having());
  const view = await show();
  await inNewFolder(view, "night");
  const form = fold(view, "New automation");

  await labelled(form, "Name").get("input").setValue("Late");
  expect(submit(form).attributes("disabled")).toBeDefined();
  expect(group(form, "What starts it").text()).toContain("It needs at least one event or schedule to start it.");
  await check(group(form, "What starts it"), "Hours").setValue(true);
  expect(submit(form).attributes("disabled")).toBeDefined();
  await labelled(group(form, "Step 1"), "Sequence").get("select").setValue(SHOW);
  await labelled(form, "Only if").get("textarea").setValue("not paused");
  await save(form);

  expect(operations(asked)).toEqual([
    {
      op: "create_file",
      id: expect.stringMatching(UUID) as unknown,
      path: "night/Late.auto",
      name: "Late",
      when: [HOURS],
      do: [{ action: "start_sequence", sequence: SHOW }],
      if: "not paused",
    },
  ]);
  expect(labelled(form, "Name").get<HTMLInputElement>("input").element.value).toBe("");
  expect(form.get("[role=status]").text()).toBe("Saved in the project.");
});

test("what was being typed for a new automation, event or schedule is of the folder it was typed in: another folder starts clean", async () => {
  boardWith(having());
  const view = await show();
  for (const name of ["New automation", "New event", "New schedule"]) await labelled(fold(view, name), "Name").get("input").setValue("Late");

  await inNewFolder(view, "night");

  for (const name of ["New automation", "New event", "New schedule"]) {
    expect(labelled(fold(view, name), "Name").get<HTMLInputElement>("input").element.value).toBe("");
  }
});

test("what explains a section, a group or a field is no part of its name, open or not", async () => {
  boardWith(having());
  const view = await show();
  const named = (element: Element): string => {
    const by = element.getAttribute("aria-labelledby");
    return (by === null ? null : view.element.querySelector(`[id="${by}"]`))?.textContent ?? "";
  };
  const events = section(view, "Events");
  const form = fold(view, "New automation");
  const condition = labelled(form, "Only if");
  const during = group(form, "Only while these schedules are open");

  for (const each of [events, condition, during]) await each.get(".info-button").trigger("click");

  for (const each of [events, condition, during]) expect(each.find(".info-bubble").exists()).toBe(true);
  expect(named(events.element)).toBe("Events");
  expect(events.get("h2").find("button").exists()).toBe(false);
  expect([...condition.get<HTMLTextAreaElement>("textarea").element.labels].map((each) => each.textContent)).toEqual(["Only if"]);
  expect(named(during.element)).toBe("Only while these schedules are open");
});

test("the name of a field with help is the label of the field, not of the help", async () => {
  boardWith(having());
  const view = await show();
  const form = fold(view, "New automation");
  const name = form.findAll<HTMLLabelElement>("label").find((each) => each.text().startsWith("Only if"));
  if (name === undefined) throw new Error("no label Only if");
  const field = form.get<HTMLTextAreaElement>("textarea").element;

  name.element.click();
  await flushPromises();

  expect(name.element.control).toBe(field);
  expect([...field.labels]).toEqual([name.element]);
  expect(form.find(".info-bubble").exists()).toBe(false);
});

test("a new event and a new schedule are made with their name, where they are listed, in the folder chosen", async () => {
  const asked = boardWith(having());
  const view = await show();

  const event = fold(view, "New event");
  await labelled(event, "Name").get("input").setValue("Open");
  await save(event);
  await inNewFolder(view, "night");
  const schedule = fold(view, "New schedule");
  await labelled(schedule, "Name").get("input").setValue("Weekend");
  await save(schedule);

  expect(operations(asked)).toEqual([
    { op: "create_file", id: expect.stringMatching(UUID) as unknown, path: "Open.evt", name: "Open" },
    { op: "create_file", id: expect.stringMatching(UUID) as unknown, path: "night/Weekend.sched", name: "Weekend" },
  ]);
});

test("deleting an event is asked twice, and says which files seem to use it", async () => {
  const asked = boardWith(having());
  const view = await show();
  const form = fold(view, "Door");

  await press(form, "Delete");
  expect(form.get(".paths").findAll("li").map((each) => each.text())).toEqual(["greet.auto"]);
  await press(form, "Delete Door");

  expect(operations(asked)).toEqual([{ op: "delete_file", file: DOOR }]);
});

test("what the file names and the project lacks is shown, and stays unless it is taken away", async () => {
  const asked = boardWith(having([eventFile(), automationFile({ when: [DOOR, "gone"], during: undefined, do: [{ action: "stop_sequence", sequence: "lost" }] })]));
  const view = await show();
  const form = fold(view, "Greet");

  expect(check(group(form, "What starts it"), "Something the project does not have").element.checked).toBe(true);
  expect(options(labelled(group(form, "Step 1"), "Sequence"))).toContain("A sequence the project does not have");
  await labelled(form, "Name").get("input").setValue("Hello");
  await save(form);

  expect(operations(asked)).toEqual([{ op: "set_automation", automation: GREET, name: "Hello" }]);
});

test("while the board has not said what it knows, an event offers every element", async () => {
  const asked: Asked[] = board(state(), () => (asked.at(-1)?.path.endsWith("/hardware") ? json({}, 500) : json(having())));
  const view = await show();

  expect(options(labelled(fold(view, "Door"), "Element"))).toEqual(["Choose an element", "Window LED", "Sensor"]);
});

test("an event moved to another folder is still in sight, in the folder it went to, and says it was moved", async () => {
  const before = having([eventFile(), scheduleFile({}, "night/hours.sched")]);
  const after = having([eventFile({}, "night/door.evt"), scheduleFile({}, "night/hours.sched")], { revision: "sha256:two" });
  const asked = boardWith(before, [json(after)]);
  const view = await show();
  const form = fold(view, "Door");
  (form.element as HTMLDetailsElement).open = true;
  const move = form.findAll(".fold").find((each) => each.get("summary").text() === "Move to another folder");
  if (move === undefined) throw new Error("no way to move it");

  await move.get("select").setValue("night");
  await save(move);

  expect(operations(asked)).toEqual([{ op: "move_file", file: DOOR, path: "night/door.evt" }]);
  expect(view.get(".chooser summary .row-name").text()).toBe("night");
  const moved = fold(view, "Door");
  expect((moved.element as HTMLDetailsElement).open).toBe(true);
  expect(moved.get("[role=status]").text()).toBe("Moved. This is the folder it is in now.");
});
