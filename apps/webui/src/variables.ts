// What the forms of a `.vars` file send beyond changing a variable (project.ts): a new
// variable or constant, a constant changed, either deleted; and who seems to write a name,
// said before it is changed or taken away.

import type { ProjectBody } from "@/api/types";
import { filesOf, newId } from "@/files";
import type { Operation, Variable } from "@/generated/formats";
import { emptyOf, finished, isValue, type ConstantRead, type Draft, type Value } from "@/project";

export type ValueType = Variable["type"];
export const VALUE_TYPES: readonly ValueType[] = ["number", "integer", "boolean", "text"];

/** What a form for a new variable or constant, or for a constant there is, holds. */
export interface ValueDraft {
  name: string;
  type: ValueType;
  value: Value | "";
}

export const emptyDraft = (type: ValueType = "number"): ValueDraft => ({ name: "", type, value: emptyOf(type) });

export const draftOfConstant = (constant: ConstantRead): ValueDraft => ({
  name: constant.name,
  type: constant.type,
  value: constant.value ?? emptyOf(constant.type),
});

/** Whether a form says enough to make something: a name, and a value of its type. */
export const isComplete = (draft: ValueDraft): boolean => draft.name.trim() !== "" && isValue(draft.type, draft.value);

// What a new variable or constant is made of; none while the form lacks its name or value.
function made(draft: ValueDraft): { id: string; name: string; type: ValueType; value: Value } | null {
  if (!isValue(draft.type, draft.value) || draft.name.trim() === "") return null;
  return { id: newId(), name: draft.name.trim(), type: draft.type, value: draft.value };
}

/** The operation that adds a variable to the `.vars` file of id `file`, its id made here.
 * It starts with what a variable must have; the rest is given once it is there. */
export function createVariable(file: string, draft: ValueDraft): Operation | null {
  const fresh = made(draft);
  if (fresh === null) return null;
  const { value, ...rest } = fresh;
  return { op: "create_variable", file, ...rest, initial: value };
}

export function createConstant(file: string, draft: ValueDraft): Operation | null {
  const fresh = made(draft);
  return fresh === null ? null : { op: "create_constant", file, ...fresh };
}

/** The operation that leaves a constant as its form says, with only what differs; null
 * when nothing does. A type that is another goes with its value, which must be one of it. */
export function constantOperation(constant: ConstantRead, draft: ValueDraft): Operation | null {
  const change: Draft<Operation> = { op: "set_constant", constant: constant.id };
  const name = draft.name.trim();
  const typed = draft.type !== constant.type;
  if (name !== "" && name !== constant.name) change.name = name;
  if (typed) change.type = draft.type;
  if ((typed || draft.value !== constant.value) && isValue(draft.type, draft.value)) change.value = draft.value;
  return finished(change, []);
}

export const deleteVariable = (id: string): Operation => ({ op: "delete_variable", variable: id });
export const deleteConstant = (id: string): Operation => ({ op: "delete_constant", constant: id });

const escaped = (word: string): string => word.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");

/** The files that seem to write `name`, by path: conditions, actions and imports name a
 * variable or a constant by its name, so they would be left with a problem were it renamed
 * or taken away. Found by the word in their text, so a file that only happens to hold it
 * is listed too, and one that sees another thing of that name as well: it is a warning,
 * not what the board will say. Not the file that defines it, and only among the files the
 * explorer shows. */
export function writersOf(project: ProjectBody, path: string, name: string): string[] {
  if (name === "") return [];
  const word = new RegExp(`(?<![\\p{L}\\p{N}_])${escaped(name)}(?![\\p{L}\\p{N}_])`, "u");
  const shown = new Set(filesOf(project).map((file) => file.path));
  return project.files
    .filter((file) => file.path !== path && shown.has(file.path))
    .filter((file) => typeof file.text === "string" && word.test(file.text))
    .map((file) => file.path)
    .sort((one, other) => one.localeCompare(other));
}
