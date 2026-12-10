// The events, the schedules and the automations of a project as their screen shows and
// changes them: what each `.evt`, `.sched` and `.auto` file says, read as leniently as the
// rest of a project (project.ts), and the operations a form sends
// (docs/specs/operations.md). Nothing here judges what is written: the board says what is
// wrong with it, and gives with the project the names each automation sees.

import type { ProjectBody, TakeableName } from "@/api/types";
import { newId, pathFor } from "@/files";
import type { AutomationAction, Operation, ScheduleTime, ScheduleWindow } from "@/generated/formats";
import { finished, isNumeric, isObject, objectAt, type Clearable, type Draft, type Json, type Value } from "@/project";
import type { ValueType } from "@/variables";

const EVENT_SUFFIX = ".evt";
const SCHEDULE_SUFFIX = ".sched";
const AUTOMATION_SUFFIX = ".auto";

export type Day = ScheduleTime["days"][number];
export const DAYS: readonly Day[] = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"];
export type Source = NonNullable<Operation["source"]>;
export const SOURCES: readonly Source[] = ["element", "ui", "api"];
export type Trigger = NonNullable<Operation["trigger"]>;
export const TRIGGERS: readonly Trigger[] = ["on", "off"];
export type ActionKind = AutomationAction["action"];
export const ACTION_KINDS: readonly ActionKind[] = ["start_sequence", "stop_sequence", "set_variable", "increment_variable"];

const text = (value: unknown): string | null => (typeof value === "string" ? value : null);
const listed = (value: unknown): unknown[] => (Array.isArray(value) ? value : []);
const texts = (value: unknown): string[] => listed(value).filter((each): each is string => typeof each === "string");
const isDay = (value: unknown): value is Day => DAYS.some((day) => day === value);
const isSource = (value: unknown): value is Source => SOURCES.some((source) => source === value);
const isTrigger = (value: unknown): value is Trigger => TRIGGERS.some((trigger) => trigger === value);
const isActionKind = (value: unknown): value is ActionKind => ACTION_KINDS.some((kind) => kind === value);
const isValue = (value: unknown): value is Value =>
  typeof value === "string" || typeof value === "boolean" || (typeof value === "number" && Number.isFinite(value));
const same = (one: unknown, other: unknown): boolean => JSON.stringify(one) === JSON.stringify(other);

// The files of one kind that say their id: one that does not cannot be named by an
// operation, and is left for the explorer to show and the problems to explain.
function filesOfKind<T>(project: ProjectBody, suffix: string, read: (path: string, id: string, held: Json) => T): T[] {
  return project.files
    .filter((file) => file.path.toLowerCase().endsWith(suffix))
    .flatMap(({ path }) => {
      const held = objectAt(project, path);
      return held === null || typeof held.id !== "string" ? [] : [read(path, held.id, held)];
    });
}

// --- Events ------------------------------------------------------------------------------

/** An `.evt` file. What it does not say, or says with another kind of value, is null. */
export interface EventRead {
  readonly path: string;
  readonly id: string;
  readonly name: string;
  readonly source: Source | null;
  readonly element: string | null;
  readonly trigger: Trigger | null;
}

export const eventsOf = (project: ProjectBody): EventRead[] =>
  filesOfKind(project, EVENT_SUFFIX, (path, id, held) => ({
    path,
    id,
    name: text(held.name) ?? "",
    source: isSource(held.source) ? held.source : null,
    element: text(held.element),
    trigger: isTrigger(held.trigger) ? held.trigger : null,
  }));

export interface EventDraft {
  name: string;
  source: Source;
  element: string;
  trigger: Trigger;
}

export const draftOfEvent = (event: EventRead): EventDraft => ({
  name: event.name,
  source: event.source ?? "ui",
  element: event.element ?? "",
  trigger: event.trigger ?? "on",
});

/** Whether a form says enough of an event: one of an element says which. */
export const isEventComplete = (draft: EventDraft): boolean => draft.source !== "element" || draft.element !== "";

/** The operation that leaves an event as its form says, with only what differs; null when
 * nothing does. Only an event of an element has an element and a trigger: with another
 * source, the ones it had are taken away in the same change. */
export function eventOperation(event: EventRead, draft: EventDraft): Operation | null {
  const change: Draft<Operation> = { op: "set_event", event: event.id };
  const clear: Clearable[] = [];
  const name = draft.name.trim();
  if (name !== "" && name !== event.name) change.name = name;
  if (draft.source !== event.source) change.source = draft.source;
  if (draft.source === "element") {
    if (draft.element !== "" && draft.element !== event.element) change.element = draft.element;
    if (draft.trigger !== event.trigger) change.trigger = draft.trigger;
  } else {
    if (event.element !== null) clear.push("element");
    if (event.trigger !== null) clear.push("trigger");
  }
  return finished(change, clear);
}

// --- Schedules ---------------------------------------------------------------------------

export interface TimeRead {
  readonly days: readonly Day[];
  readonly at: string;
}

export interface WindowRead {
  readonly days: readonly Day[];
  readonly from: string;
  readonly to: string;
}

/** A `.sched` file: the times and the windows that read, in its order. */
export interface ScheduleRead {
  readonly path: string;
  readonly id: string;
  readonly name: string;
  readonly times: readonly TimeRead[];
  readonly windows: readonly WindowRead[];
}

const daysIn = (held: Json): Day[] => listed(held.days).filter(isDay);

export const schedulesOf = (project: ProjectBody): ScheduleRead[] =>
  filesOfKind(project, SCHEDULE_SUFFIX, (path, id, held) => ({
    path,
    id,
    name: text(held.name) ?? "",
    times: listed(held.times).flatMap((each: unknown) =>
      isObject(each) ? [{ days: daysIn(each), at: text(each.at) ?? "" }] : [],
    ),
    windows: listed(held.windows).flatMap((each: unknown) =>
      isObject(each) ? [{ days: daysIn(each), from: text(each.from) ?? "", to: text(each.to) ?? "" }] : [],
    ),
  }));

export interface TimeDraft {
  days: Day[];
  at: string;
}

export interface WindowDraft {
  days: Day[];
  from: string;
  to: string;
}

export interface ScheduleDraft {
  name: string;
  times: TimeDraft[];
  windows: WindowDraft[];
}

export const draftOfSchedule = (schedule: ScheduleRead): ScheduleDraft => ({
  name: schedule.name,
  times: schedule.times.map((each) => ({ days: [...each.days], at: each.at })),
  windows: schedule.windows.map((each) => ({ days: [...each.days], from: each.from, to: each.to })),
});

export const newTime = (): TimeDraft => ({ days: [...DAYS], at: "" });
export const newWindow = (): WindowDraft => ({ days: [...DAYS], from: "", to: "" });

// The days of a draft in the order of the week, whatever order they were pressed in.
const inWeek = (days: readonly Day[]): Day[] => DAYS.filter((day) => days.includes(day));
const timeOf = (draft: TimeDraft): ScheduleTime => ({ days: inWeek(draft.days), at: draft.at });
const windowOf = (draft: WindowDraft): ScheduleWindow => ({ days: inWeek(draft.days), from: draft.from, to: draft.to });

export const isTimeComplete = (time: TimeDraft): boolean => time.days.length > 0 && time.at !== "";
export const isWindowComplete = (window: WindowDraft): boolean =>
  window.days.length > 0 && window.from !== "" && window.to !== "";

/** Whether every time and window of a form says its days and its hours: one that does not
 * is no time to send. */
export const isScheduleComplete = (draft: ScheduleDraft): boolean =>
  draft.times.every(isTimeComplete) && draft.windows.every(isWindowComplete);

/** The operation that leaves a schedule as its form says; null when nothing differs. Its
 * times and its windows have no id: each list is given whole when anything in it differs,
 * and taken away when the form leaves none. */
export function scheduleOperation(schedule: ScheduleRead, draft: ScheduleDraft): Operation | null {
  const change: Draft<Operation> = { op: "set_schedule", schedule: schedule.id };
  const clear: Clearable[] = [];
  const name = draft.name.trim();
  if (name !== "" && name !== schedule.name) change.name = name;
  const times = draft.times.map(timeOf);
  const windows = draft.windows.map(windowOf);
  if (!same(times, schedule.times)) {
    if (times.length === 0) clear.push("times");
    else change.times = times;
  }
  if (!same(windows, schedule.windows)) {
    if (windows.length === 0) clear.push("windows");
    else change.windows = windows;
  }
  return finished(change, clear);
}

// --- Automations -------------------------------------------------------------------------

/** One thing an automation does. What it does not say is null. */
export interface ActionRead {
  readonly action: ActionKind | null;
  readonly sequence: string | null;
  readonly variable: string | null;
  readonly value: Value | null;
}

/** An `.auto` file: what starts it, when it may act, its condition and what it does. */
export interface AutomationRead {
  readonly path: string;
  readonly id: string;
  readonly name: string;
  // Without the field it is in use.
  readonly enabled: boolean;
  readonly when: readonly string[];
  readonly during: readonly string[];
  readonly condition: string;
  readonly actions: readonly ActionRead[];
}

const actionIn = (each: unknown): ActionRead[] =>
  isObject(each)
    ? [
        {
          action: isActionKind(each.action) ? each.action : null,
          sequence: text(each.sequence),
          variable: text(each.variable),
          value: isValue(each.value) ? each.value : null,
        },
      ]
    : [];

export const automationsOf = (project: ProjectBody): AutomationRead[] =>
  filesOfKind(project, AUTOMATION_SUFFIX, (path, id, held) => ({
    path,
    id,
    name: text(held.name) ?? "",
    enabled: held.enabled !== false,
    when: texts(held.when),
    during: texts(held.during),
    condition: text(held.if) ?? "",
    actions: listed(held.do).flatMap(actionIn),
  }));

/** The folder a file is in; "" for the project's own. */
export const folderOf = (path: string): string => path.slice(0, Math.max(0, path.lastIndexOf("/")));

/** The constants and the variables a file in `folder` sees, as the board gives them with
 * the project: the ones of the nearest folder it lists, at `folder` or above it. An
 * automation names them in its condition and its actions, also one not made yet. */
export function namesSeenIn(project: ProjectBody, folder: string): readonly TakeableName[] {
  const steps = folder === "" ? [] : folder.split("/");
  for (let depth = steps.length; depth >= 0; depth -= 1) {
    const above = steps.slice(0, depth).join("/");
    const listed = project.seen.find((each) => each.folder === above);
    if (listed !== undefined) return listed.names;
  }
  return [];
}

export interface ActionDraft {
  // What tells one action of a form from another while they are moved: never sent.
  key: number;
  action: ActionKind;
  sequence: string;
  variable: string;
  value: Value | "";
}

export interface AutomationDraft {
  name: string;
  enabled: boolean;
  when: string[];
  during: string[];
  condition: string;
  actions: ActionDraft[];
}

let made = 0;
const nextKey = (): number => (made += 1);

export const newAction = (): ActionDraft => ({ key: nextKey(), action: "start_sequence", sequence: "", variable: "", value: "" });

export const emptyAutomation = (): AutomationDraft => ({
  name: "",
  enabled: true,
  when: [],
  during: [],
  condition: "",
  actions: [newAction()],
});

export const draftOfAutomation = (automation: AutomationRead): AutomationDraft => ({
  name: automation.name,
  enabled: automation.enabled,
  when: [...automation.when],
  during: [...automation.during],
  condition: automation.condition,
  actions: automation.actions.map((each) => ({
    key: nextKey(),
    action: each.action ?? "start_sequence",
    sequence: each.sequence ?? "",
    variable: each.variable ?? "",
    value: each.value ?? "",
  })),
});

export const usesSequence = (kind: ActionKind): boolean => kind === "start_sequence" || kind === "stop_sequence";

/** The type of the value an action gives a variable: the variable's, as the board says
 * it; for one it does not see, the type of what is written, so that it can still be read. */
export function valueTypeOf(names: readonly TakeableName[], action: ActionDraft): ValueType {
  const seen = names.find((each) => each.name === action.variable)?.type;
  if (seen === "number" || seen === "integer" || seen === "boolean" || seen === "text") return seen;
  if (typeof action.value === "number") return "number";
  return typeof action.value === "boolean" ? "boolean" : "text";
}

/** An action whose variable is now `variable`: a value of another kind than it takes
 * starts again, as a yes is no number. */
export function withVariable(names: readonly TakeableName[], action: ActionDraft, variable: string): ActionDraft {
  const type = valueTypeOf(names, { ...action, variable, value: "" });
  const known = names.some((each) => each.name === variable);
  return { ...action, variable, value: !known || isOf(type, action.value) ? action.value : startOf(type) };
}

// What a value starts as for a variable of `type`: No for a yes or no, nothing otherwise.
const startOf = (type: ValueType): Value | "" => (type === "boolean" ? false : "");
const isOf = (type: ValueType, value: Value | ""): boolean =>
  type === "boolean" ? typeof value === "boolean" : isNumeric(type) ? typeof value === "number" : typeof value === "string";

/** An action that is now of another kind. How much to add is a number, and what a
 * variable is set to is a value of its type: one that is neither starts again. */
export function withKind(names: readonly TakeableName[], action: ActionDraft, kind: ActionKind): ActionDraft {
  const next = { ...action, action: kind };
  if (kind === "increment_variable") return { ...next, value: typeof action.value === "number" ? action.value : "" };
  if (kind !== "set_variable" || action.variable === "") return next;
  const type = valueTypeOf(names, { ...next, value: "" });
  return { ...next, value: isOf(type, action.value) ? action.value : startOf(type) };
}

/** Whether an action says what it needs: its sequence, or its variable and, to set it, a
 * value. How much to add may be left out: it is one. */
export function isActionComplete(action: ActionDraft): boolean {
  if (usesSequence(action.action)) return action.sequence !== "";
  if (action.variable === "") return false;
  return action.action === "increment_variable" || action.value !== "";
}

// An action as its file writes it: only the fields its kind has.
function actionOf(draft: ActionDraft): AutomationAction {
  if (usesSequence(draft.action)) return { action: draft.action, sequence: draft.sequence };
  const named = { action: draft.action, variable: draft.variable };
  return draft.value === "" ? named : { ...named, value: draft.value };
}

// An action the file had, as it would be written again: what the form is compared with.
function actionHad(read: ActionRead): Json {
  const had: Record<string, unknown> = { action: read.action };
  if (read.sequence !== null) had.sequence = read.sequence;
  if (read.variable !== null) had.variable = read.variable;
  if (read.value !== null) had.value = read.value;
  return had;
}

/** Whether a form says enough of an automation: something starts it, and it does at least
 * one thing, each said whole. */
export const isAutomationComplete = (draft: AutomationDraft): boolean =>
  draft.when.length > 0 && draft.actions.length > 0 && draft.actions.every(isActionComplete);

/** The operation that leaves an automation as its form says; null when nothing differs.
 * What starts it, its schedules and what it does have no id: each list is given whole when
 * anything in it differs. Its schedules and its condition are taken away when left empty. */
export function automationOperation(automation: AutomationRead, draft: AutomationDraft): Operation | null {
  const change: Draft<Operation> = { op: "set_automation", automation: automation.id };
  const clear: Clearable[] = [];
  const name = draft.name.trim();
  const condition = draft.condition.trim();
  if (name !== "" && name !== automation.name) change.name = name;
  if (draft.enabled !== automation.enabled) change.enabled = draft.enabled;
  if (draft.when.length > 0 && !same(draft.when, automation.when)) change.when = [...draft.when];
  if (!same(draft.during, automation.during)) {
    if (draft.during.length === 0) clear.push("during");
    else change.during = [...draft.during];
  }
  if (condition !== automation.condition) {
    if (condition === "") clear.push("if");
    else change.if = condition;
  }
  const actions = draft.actions.map(actionOf);
  if (actions.length > 0 && !same(actions, automation.actions.map(actionHad))) change.do = actions;
  return finished(change, clear);
}

/** The operation that makes a new automation, its id made here, in `folder` and in a file
 * named from its name: an automation has no empty form, so it is made with all the form says. */
export function createAutomation(folder: string, draft: AutomationDraft): Operation | null {
  const name = draft.name.trim();
  if (name === "" || !isAutomationComplete(draft)) return null;
  const operation: Draft<Operation> = {
    op: "create_file",
    id: newId(),
    path: pathFor("automation", folder, name),
    name,
    when: [...draft.when],
    do: draft.actions.map(actionOf),
  };
  if (!draft.enabled) operation.enabled = false;
  if (draft.during.length > 0) operation.during = [...draft.during];
  if (draft.condition.trim() !== "") operation.if = draft.condition.trim();
  return operation;
}

/** `list` with the item at `index` one place earlier (`-1`) or later (`1`); as it is when
 * there is no such place. */
export function moved<T>(list: readonly T[], index: number, by: -1 | 1): T[] {
  const to = index + by;
  const one = list[index];
  const other = list[to];
  if (one === undefined || other === undefined) return [...list];
  const result = [...list];
  result[index] = other;
  result[to] = one;
  return result;
}
