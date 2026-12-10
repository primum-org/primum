// What the screens show of a project the board keeps, read from its files. A project is
// kept with its problems (docs/specs/projects-on-the-board.md), so a file may be anything:
// each field is taken only if it is what its format says, and what is not is left out for
// the project's problems to say. Nothing here changes a file: that is an operation's.

import type { IssueBody, ProjectBody } from "@/api/types";
import type { Operation, Variable } from "@/generated/formats";

export const MANIFEST_PATH = "project.json";
const VARIABLES_SUFFIX = ".vars";
const TYPES: readonly Variable["type"][] = ["number", "integer", "boolean", "text"];

export type Value = Variable["initial"];
export type Clearable = NonNullable<Operation["clear"]>[number];

/** What the manifest says, as a form shows it: a field it does not have is empty. */
export interface ManifestRead {
  readonly name: string;
  readonly description: string;
  readonly timeZone: string;
}

/** A variable of a `.vars` file and where it is: its file, and its place in it, which is
 * where the project's problems point. */
export interface VariableRead {
  readonly path: string;
  readonly pointer: string;
  readonly id: string;
  readonly name: string;
  readonly type: Variable["type"];
  // null for one that is not a value of its type: the form starts empty.
  readonly initial: Value | null;
  readonly label: string | null;
  readonly min: number | null;
  readonly max: number | null;
  readonly step: number | null;
  readonly persistent: boolean;
  readonly setting: boolean;
}

export type Json = Readonly<Record<string, unknown>>;

export const isObject = (value: unknown): value is Json =>
  typeof value === "object" && value !== null && !Array.isArray(value);
const text = (value: unknown): string | null => (typeof value === "string" ? value : null);
const number = (value: unknown): number | null =>
  typeof value === "number" && Number.isFinite(value) ? value : null;

// The JSON object a file holds; null for a file that is missing, is no text or no object.
export function objectAt(project: ProjectBody, path: string): Json | null {
  const content = project.files.find((file) => file.path === path)?.text;
  if (typeof content !== "string") return null;
  try {
    const parsed: unknown = JSON.parse(content);
    return isObject(parsed) ? parsed : null;
  } catch (failure) {
    // Not JSON: one of the project's problems says so, with its place.
    if (failure instanceof SyntaxError) return null;
    throw failure;
  }
}

/** The manifest of a project; null when it cannot be read, and so cannot be changed. */
export function manifestOf(project: ProjectBody): ManifestRead | null {
  const manifest = objectAt(project, MANIFEST_PATH);
  if (manifest === null) return null;
  return {
    name: text(manifest.name) ?? "",
    description: text(manifest.description) ?? "",
    timeZone: text(manifest.timeZone) ?? "",
  };
}

export const isType = (value: unknown): value is Variable["type"] => TYPES.some((type) => type === value);

function valueOf(type: Variable["type"], value: unknown): Value | null {
  if (type === "boolean") return typeof value === "boolean" ? value : null;
  if (type === "text") return text(value);
  return number(value);
}

// A variable an operation can name and a form can show: it has an id and a type. One
// without is left for the problems to say.
function variableAt(path: string, index: number, entry: unknown): VariableRead | null {
  if (!isObject(entry) || typeof entry.id !== "string" || !isType(entry.type)) return null;
  return {
    path,
    pointer: `/variables/${index}`,
    id: entry.id,
    name: text(entry.name) ?? "",
    type: entry.type,
    initial: valueOf(entry.type, entry.initial),
    label: text(entry.label),
    min: number(entry.min),
    max: number(entry.max),
    step: number(entry.step),
    persistent: entry.persistent === true,
    setting: entry.setting === true,
  };
}

/** A constant of a `.vars` file and where it is. */
export interface ConstantRead {
  readonly path: string;
  readonly pointer: string;
  readonly id: string;
  readonly name: string;
  readonly type: Variable["type"];
  // null for one that is not a value of its type: the form starts empty.
  readonly value: Value | null;
}

function constantAt(path: string, index: number, entry: unknown): ConstantRead | null {
  if (!isObject(entry) || typeof entry.id !== "string" || !isType(entry.type)) return null;
  return {
    path,
    pointer: `/constants/${index}`,
    id: entry.id,
    name: text(entry.name) ?? "",
    type: entry.type,
    value: valueOf(entry.type, entry.value),
  };
}

/** A `.vars` file: the variables and the constants a form can show, in its order. Its id
 * is what a new one names its file by; null for a file that has none to read, where
 * nothing can be created. */
export interface VarsFileRead {
  readonly path: string;
  readonly id: string | null;
  readonly variables: readonly VariableRead[];
  readonly constants: readonly ConstantRead[];
}

function entriesOf<T>(listed: unknown, read: (index: number, entry: unknown) => T | null): T[] {
  if (!Array.isArray(listed)) return [];
  return listed.flatMap((entry: unknown, index) => read(index, entry) ?? []);
}

/** The `.vars` files of a project, by path. */
export function varsFilesOf(project: ProjectBody): VarsFileRead[] {
  return project.files
    .filter((file) => file.path.endsWith(VARIABLES_SUFFIX))
    .map((file) => {
      const held = objectAt(project, file.path);
      return {
        path: file.path,
        id: text(held?.id),
        variables: entriesOf(held?.variables, (index, entry) => variableAt(file.path, index, entry)),
        constants: entriesOf(held?.constants, (index, entry) => constantAt(file.path, index, entry)),
      };
    });
}

const PLACE = new Set(["path", "pointer"]);

/** What something read from a file is, apart from where: the same while only its place in
 * its file changes, as when the one before it is deleted. */
export const whatIs = (read: { readonly path: string; readonly pointer: string }): string =>
  JSON.stringify(read, (key: string, value: unknown) => (PLACE.has(key) ? undefined : value));

/** The issues that are of one place of a file: the place itself, or anything inside it. */
export function issuesAt(issues: readonly IssueBody[], path: string, pointer = ""): IssueBody[] {
  return issues.filter(
    (issue) =>
      issue.path === path &&
      issue.pointer !== null &&
      (issue.pointer === pointer || issue.pointer.startsWith(`${pointer}/`)),
  );
}

/** How many of a project's problems are errors: what keeps a package from being built. */
export const errorsOf = (project: ProjectBody): number =>
  project.problems.filter((issue) => issue.severity === "error").length;

// --- From what a form holds to the operation that makes it so ---------------------------

export type Draft<T> = { -readonly [K in keyof T]: T[K] };
// A field for numbers gives a number, or "" when it is empty.
export type NumberField = number | "";

export interface VariableDraft {
  name: string;
  type: Variable["type"];
  label: string;
  initial: Value | "";
  min: NumberField;
  max: NumberField;
  step: NumberField;
  persistent: boolean;
  setting: boolean;
}

export const isNumeric = (type: Variable["type"]): boolean => type === "number" || type === "integer";

/** What a field for a value of `type` holds before anything is given: No, or nothing. */
export const emptyOf = (type: Variable["type"]): Value | "" => (type === "boolean" ? false : "");

/** What a field holds once its type is another: a number stays a number, and anything
 * else starts again, since a text is no number and a yes is neither. */
export const retyped = (value: Value | "", from: Variable["type"], to: Variable["type"]): Value | "" =>
  isNumeric(from) && isNumeric(to) ? value : emptyOf(to);

export const draftOfVariable = (variable: VariableRead): VariableDraft => ({
  name: variable.name,
  type: variable.type,
  label: variable.label ?? "",
  initial: variable.initial ?? emptyOf(variable.type),
  min: variable.min ?? "",
  max: variable.max ?? "",
  step: variable.step ?? "",
  persistent: variable.persistent,
  setting: variable.setting,
});

/** Whether a field holds a value of `type`: a number has none while its field is empty. */
export const isValue = (type: Variable["type"], value: Value | ""): value is Value =>
  !isNumeric(type) || typeof value === "number";

/** Whether a form holds an initial value of the type it says: without one there is no
 * operation to send. */
export const hasInitial = (draft: VariableDraft): boolean => isValue(draft.type, draft.initial);

const LIMITS = ["min", "max", "step"] as const;

/** The operation that leaves a variable as its form says, with only what differs from what
 * the project has; null when nothing does. An optional field left empty is taken away. A
 * type that is another goes with the value to start with, which must be one of it, and
 * one that is no number takes the limits and the step the variable had away
 * (docs/specs/operations.md). A name left empty is not a change: there is none to give. */
export function variableOperation(variable: VariableRead, draft: VariableDraft): Operation | null {
  const change: Draft<Operation> = { op: "set_variable", variable: variable.id };
  const clear: Clearable[] = [];
  const name = draft.name.trim();
  const typed = draft.type !== variable.type;
  if (name !== "" && name !== variable.name) change.name = name;
  if (typed) change.type = draft.type;
  if (draft.label === "") {
    if (variable.label !== null) clear.push("label");
  } else if (draft.label !== variable.label) change.label = draft.label;
  if ((typed || draft.initial !== variable.initial) && isValue(draft.type, draft.initial)) change.initial = draft.initial;
  for (const field of LIMITS) {
    const wanted = isNumeric(draft.type) ? draft[field] : "";
    if (typeof wanted === "number") {
      if (wanted !== variable[field]) change[field] = wanted;
    } else if (variable[field] !== null && (typed || isNumeric(variable.type))) clear.push(field);
  }
  if (draft.persistent !== variable.persistent) change.persistent = draft.persistent;
  if (draft.setting !== variable.setting) change.setting = draft.setting;
  return finished(change, clear);
}

/** The limits and the step a variable has that it would lose with the type its form says. */
export const lostWith = (variable: VariableRead, draft: VariableDraft): boolean =>
  !isNumeric(draft.type) && draft.type !== variable.type && LIMITS.some((field) => variable[field] !== null);

/** The operation that leaves the manifest as its form says; null when nothing differs. */
export function manifestOperation(manifest: ManifestRead, draft: ManifestRead): Operation | null {
  const change: Draft<Operation> = { op: "set_project" };
  const clear: Clearable[] = [];
  if (draft.name !== manifest.name) change.name = draft.name;
  for (const field of ["description", "timeZone"] as const) {
    if (draft[field] === manifest[field]) continue;
    if (draft[field] === "") clear.push(field);
    else change[field] = draft[field];
  }
  return finished(change, clear);
}

// The field of each operation that names what it changes, which is not a change. By
// operation: `board` names the board of `set_board`, and is a change in `set_element`.
const NAMING: Partial<Record<Operation["op"], keyof Operation>> = {
  set_variable: "variable",
  set_constant: "constant",
  set_board: "board",
  set_element: "element",
  set_sequence: "sequence",
  set_clip: "clip",
  set_event: "event",
  set_schedule: "schedule",
  set_automation: "automation",
};

export function finished(change: Draft<Operation>, clear: Clearable[]): Operation | null {
  if (clear.length > 0) change.clear = clear;
  const naming = NAMING[change.op];
  return Object.keys(change).some((field) => field !== "op" && field !== naming) ? change : null;
}
