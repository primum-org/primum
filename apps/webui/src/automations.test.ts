import { describe, expect, it } from "vitest";

import {
  automationOperation,
  automationsOf,
  createAutomation,
  draftOfAutomation,
  draftOfEvent,
  draftOfSchedule,
  emptyAutomation,
  eventOperation,
  eventsOf,
  isActionComplete,
  isAutomationComplete,
  isScheduleComplete,
  moved,
  namesSeenIn,
  newAction,
  scheduleOperation,
  schedulesOf,
  valueTypeOf,
  withKind,
  withVariable,
  type AutomationRead,
  type EventRead,
  type ScheduleRead,
} from "@/automations";
import { SENSOR } from "@/testing/hardware";
import { automationFile, DOOR, eventFile, GREET, HOURS, LIMIT, PAUSED, scheduleFile, VISITS, WEEK } from "@/testing/automations";
import { file, manifest, project } from "@/testing/project";
import { SHOW } from "@/testing/sequences";

const withFiles = (...files: ReturnType<typeof file>[]) => project({ files: [file("project.json", manifest()), ...files] });
const first = <T>(all: T[]): T => {
  const [one] = all;
  if (one === undefined) throw new Error("nothing was read");
  return one;
};
const door = (over: object = {}): EventRead => first(eventsOf(withFiles(eventFile(over))));
const hours = (over: object = {}): ScheduleRead => first(schedulesOf(withFiles(scheduleFile(over))));
const greet = (over: object = {}): AutomationRead => first(automationsOf(withFiles(automationFile(over))));
const UUID = /^[0-9a-f-]{36}$/;

describe("reading", () => {
  it("reads what each file says, and leaves out a file whose id cannot be read", () => {
    const read = withFiles(eventFile(), scheduleFile(), automationFile(), file("odd.evt", { name: "Odd" }), file("bad.auto", "{"));

    expect(eventsOf(read)).toEqual([{ path: "door.evt", id: DOOR, name: "Door", source: "element", element: SENSOR, trigger: "on" }]);
    expect(schedulesOf(read)).toEqual([
      { path: "hours.sched", id: HOURS, name: "Hours", times: [{ days: WEEK, at: "20:30" }], windows: [{ days: WEEK, from: "10:00", to: "20:30" }] },
    ]);
    expect(automationsOf(read)).toEqual([
      {
        path: "greet.auto",
        id: GREET,
        name: "Greet",
        enabled: true,
        when: [DOOR],
        during: [HOURS],
        condition: "visits < 10",
        actions: [
          { action: "start_sequence", sequence: SHOW, variable: null, value: null },
          { action: "increment_variable", sequence: null, variable: "visits", value: null },
        ],
      },
    ]);
  });

  it("takes only what is of the kind its format says", () => {
    expect(door({ source: "moon", element: 7, trigger: "up" })).toMatchObject({ source: null, element: null, trigger: null });
    expect(hours({ times: [{ days: ["mon", "someday"], at: 9 }, "noon"], windows: "all" })).toMatchObject({
      times: [{ days: ["mon"], at: "" }],
      windows: [],
    });
    expect(greet({ enabled: false, when: [DOOR, 7], during: null, if: 5, do: [{ action: "dance" }, 3] })).toMatchObject({
      enabled: false,
      when: [DOOR],
      during: [],
      condition: "",
      actions: [{ action: null, sequence: null, variable: null, value: null }],
    });
  });

  it("gives the names a folder sees: the ones of the nearest folder the board lists", () => {
    const seen = [
      { folder: "", names: [VISITS] },
      { folder: "night", names: [PAUSED, VISITS] },
    ];
    const read = project({ seen });

    expect(namesSeenIn(read, "")).toEqual([VISITS]);
    expect(namesSeenIn(read, "night")).toEqual([PAUSED, VISITS]);
    expect(namesSeenIn(read, "night/late")).toEqual([PAUSED, VISITS]);
    expect(namesSeenIn(read, "day/early")).toEqual([VISITS]);
    expect(namesSeenIn(project(), "night")).toEqual([]);
  });
});

describe("an event", () => {
  it("sends only what differs, and nothing when nothing does", () => {
    const event = door();

    expect(eventOperation(event, draftOfEvent(event))).toBeNull();
    expect(eventOperation(event, { ...draftOfEvent(event), name: " Back door ", trigger: "off" })).toEqual({
      op: "set_event",
      event: DOOR,
      name: "Back door",
      trigger: "off",
    });
  });

  it("with another source takes away the element and the trigger it had, in the same change", () => {
    const event = door();

    expect(eventOperation(event, { ...draftOfEvent(event), source: "ui" })).toEqual({
      op: "set_event",
      event: DOOR,
      source: "ui",
      clear: ["element", "trigger"],
    });
  });

  it("of the phone that becomes one of an element gives its element and its trigger", () => {
    const event = door({ source: "ui", element: undefined, trigger: undefined });

    expect(eventOperation(event, { ...draftOfEvent(event), source: "element", element: SENSOR })).toEqual({
      op: "set_event",
      event: DOOR,
      source: "element",
      element: SENSOR,
      trigger: "on",
    });
  });
});

describe("a schedule", () => {
  it("gives a list whole when anything in it differs, with its days in the week's order", () => {
    const schedule = hours();
    const draft = draftOfSchedule(schedule);
    draft.times.push({ days: ["sun", "sat"], at: "09:00" });

    expect(scheduleOperation(schedule, draftOfSchedule(schedule))).toBeNull();
    expect(scheduleOperation(schedule, draft)).toEqual({
      op: "set_schedule",
      schedule: HOURS,
      times: [
        { days: WEEK, at: "20:30" },
        { days: ["sat", "sun"], at: "09:00" },
      ],
    });
  });

  it("takes a list away when the form leaves none", () => {
    const schedule = hours();

    expect(scheduleOperation(schedule, { ...draftOfSchedule(schedule), windows: [] })).toEqual({
      op: "set_schedule",
      schedule: HOURS,
      clear: ["windows"],
    });
  });

  it("is not complete while a time or a window lacks a day or an hour", () => {
    const draft = draftOfSchedule(hours());

    expect(isScheduleComplete(draft)).toBe(true);
    expect(isScheduleComplete({ ...draft, times: [{ days: [], at: "09:00" }] })).toBe(false);
    expect(isScheduleComplete({ ...draft, windows: [{ days: ["mon"], from: "09:00", to: "" }] })).toBe(false);
  });
});

describe("an automation", () => {
  it("sends nothing when its form says what it has", () => {
    const automation = greet();

    expect(automationOperation(automation, draftOfAutomation(automation))).toBeNull();
  });

  it("gives what it does whole when a step differs, each with the fields of its kind", () => {
    const automation = greet();
    const draft = draftOfAutomation(automation);
    draft.actions = [...moved(draft.actions, 0, 1), { ...newAction(), action: "set_variable", variable: "paused", value: true, sequence: SHOW }];

    expect(automationOperation(automation, draft)).toEqual({
      op: "set_automation",
      automation: GREET,
      do: [
        { action: "increment_variable", variable: "visits" },
        { action: "start_sequence", sequence: SHOW },
        { action: "set_variable", variable: "paused", value: true },
      ],
    });
  });

  it("takes its schedules and its condition away when left empty, and says when it is not in use", () => {
    const automation = greet();

    expect(automationOperation(automation, { ...draftOfAutomation(automation), enabled: false, during: [], condition: "  " })).toEqual({
      op: "set_automation",
      automation: GREET,
      enabled: false,
      clear: ["during", "if"],
    });
  });

  it("is complete with something to start it and every step said whole", () => {
    const draft = draftOfAutomation(greet());
    const step = newAction();

    expect(isAutomationComplete(draft)).toBe(true);
    expect(isAutomationComplete({ ...draft, when: [] })).toBe(false);
    expect(isAutomationComplete({ ...draft, actions: [] })).toBe(false);
    expect(isActionComplete(step)).toBe(false);
    expect(isActionComplete({ ...step, sequence: SHOW })).toBe(true);
    expect(isActionComplete({ ...step, action: "set_variable", variable: "paused" })).toBe(false);
    expect(isActionComplete({ ...step, action: "set_variable", variable: "paused", value: false })).toBe(true);
    expect(isActionComplete({ ...step, action: "increment_variable", variable: "visits" })).toBe(true);
  });

  it("is made with all its form says, in a file named from its name", () => {
    const draft = { ...emptyAutomation(), name: " Late ", when: [DOOR] };
    draft.actions = [{ ...newAction(), sequence: SHOW }];

    expect(createAutomation("night/", { ...draft, name: "" })).toBeNull();
    expect(createAutomation("night/", draft)).toEqual({
      op: "create_file",
      id: expect.stringMatching(UUID) as unknown,
      path: "night/Late.auto",
      name: "Late",
      when: [DOOR],
      do: [{ action: "start_sequence", sequence: SHOW }],
    });
    expect(createAutomation("", { ...draft, enabled: false, during: [HOURS], condition: "visits < limit" })).toMatchObject({
      path: "Late.auto",
      enabled: false,
      during: [HOURS],
      if: "visits < limit",
    });
  });

  it("is made in its folder whatever its name has, and keeps the name as written", () => {
    const draft = { ...emptyAutomation(), name: "Lights on/off", when: [DOOR] };
    draft.actions = [{ ...newAction(), sequence: SHOW }];

    expect(createAutomation("night", draft)).toMatchObject({ path: "night/Lights on off.auto", name: "Lights on/off" });
    expect(createAutomation("", { ...draft, name: "Door: open?" })).toMatchObject({ path: "Door open.auto", name: "Door: open?" });
  });

  it("gives a variable a value of its type, which starts again when the type is another", () => {
    const names = [VISITS, PAUSED, LIMIT];
    const step = { ...newAction(), action: "set_variable" as const, variable: "visits", value: 3 };

    expect(valueTypeOf(names, step)).toBe("integer");
    expect(valueTypeOf(names, { ...step, variable: "gone" })).toBe("number");
    expect(valueTypeOf(names, { ...step, variable: "gone", value: "x" })).toBe("text");
    expect(withVariable(names, step, "paused")).toMatchObject({ variable: "paused", value: false });
    expect(withVariable(names, step, "limit")).toMatchObject({ variable: "limit", value: 3 });
    expect(withKind(names, { ...step, value: true }, "increment_variable")).toMatchObject({ action: "increment_variable", value: "" });
    expect(withKind(names, step, "increment_variable")).toMatchObject({ value: 3 });
    expect(withKind(names, { ...step, action: "increment_variable", variable: "paused", value: "" }, "set_variable")).toMatchObject({ value: false });
  });

  it("moves a step one place, and leaves the list as it is at its ends", () => {
    expect(moved(["a", "b", "c"], 0, 1)).toEqual(["b", "a", "c"]);
    expect(moved(["a", "b", "c"], 2, -1)).toEqual(["a", "c", "b"]);
    expect(moved(["a", "b", "c"], 0, -1)).toEqual(["a", "b", "c"]);
    expect(moved(["a", "b", "c"], 2, 1)).toEqual(["a", "b", "c"]);
  });
});
