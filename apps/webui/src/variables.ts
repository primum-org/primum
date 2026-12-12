// What the forms of a `.vars` file send beyond changing a variable (project.ts): a new
// variable or constant, a constant changed, either deleted; and who seems to write a name,
// said before it is changed or taken away.

import type { ProjectBody } from "@/api/types";
import { filesOf, folderOf, foldersAbove, newId } from "@/files";
import type { Operation, Variable } from "@/generated/formats";
import {
  emptyOf,
  finished,
  isObject,
  isValue,
  objectAt,
  type ConstantRead,
  type Draft,
  type Value,
  type VarsFileRead,
} from "@/project";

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

// What a name may be made of: next to one of these, a word is part of a longer one.
const NAME_CHARACTER = /[\p{L}\p{N}_]/u;
const joins = (character: string | undefined): boolean => character !== undefined && NAME_CHARACTER.test(character);

// Whether `text` holds `word` whole. Looked for by hand, not with a pattern: one that looks
// behind is not understood by Safari before 16.4, where it would break the whole screen.
function holdsWord(text: string, word: string): boolean {
  for (let at = text.indexOf(word); at >= 0; at = text.indexOf(word, at + 1)) {
    // By code point: a letter outside the basic plane is two units, and half of one is no letter.
    const before = Array.from(text.slice(Math.max(0, at - 2), at)).at(-1);
    const after = Array.from(text.slice(at + word.length, at + word.length + 2)).at(0);
    if (!joins(before) && !joins(after)) return true;
  }
  return false;
}

// Every text a file holds as a value, at any depth: not the names of its fields, which are
// the words of the formats (`name`, `id`, `type`, `value`, `on`) and say nothing of a use.
function textsIn(value: unknown): string[] {
  if (typeof value === "string") return [value];
  if (Array.isArray(value)) return value.flatMap(textsIn);
  return isObject(value) ? Object.values(value).flatMap(textsIn) : [];
}

/** The files that seem to write `name`, by path: conditions, actions and imports name a
 * variable or a constant by its name, so they would be left with a problem were it renamed
 * or taken away. Found as a whole word in the texts a file holds as values, so a file that
 * only happens to hold it is listed too, and one that sees another thing of that name as
 * well: it is a warning, not what the board will say. Not the file that defines it, and
 * only among the files the explorer shows. It reads every file: asked for when it is about
 * to be said, not while a form is only shown. */
export function writersOf(project: ProjectBody, path: string, name: string): string[] {
  if (name === "") return [];
  return filesOf(project)
    .filter((file) => file.path !== path)
    .filter((file) => textsIn(objectAt(project, file.path)).some((text) => holdsWord(text, name)))
    .map((file) => file.path)
    .sort((one, other) => one.localeCompare(other));
}

// --- What a folder sees that is of another ----------------------------------------------

/** A variable or a constant of another folder that the folder looked at sees: one of a
 * folder above it, or one it imports, or a folder above it does. */
export interface SeenFromOutside {
  readonly id: string;
  readonly name: string;
  readonly type: ValueType;
  readonly constant: boolean;
  // The folder that defines it, and whether it is seen by an import.
  readonly folder: string;
  readonly imported: boolean;
}

const definitionsOf = (file: VarsFileRead, imported = false): SeenFromOutside[] => {
  const folder = folderOf(file.path);
  return [
    ...file.variables.map((each) => ({ id: each.id, name: each.name, type: each.type, constant: false, folder, imported })),
    ...file.constants.map((each) => ({ id: each.id, name: each.name, type: each.type, constant: true, folder, imported })),
  ];
};

// What a `.vars` file imports: the id of the file that defines it, and the name.
function importsOf(project: ProjectBody, file: VarsFileRead): { from: string; name: string }[] {
  const listed = objectAt(project, file.path)?.imports;
  if (!Array.isArray(listed)) return [];
  return listed.flatMap((each: unknown) =>
    isObject(each) && typeof each.from === "string" && typeof each.name === "string" ? [{ from: each.from, name: each.name }] : [],
  );
}

/** The variables and the constants of other folders that a file in `folder` sees
 * (`docs/specs/variables-and-scopes.md`): every one of the folders above, the nearest
 * first, and the ones `folder` or a folder above imports, while `seen`, what the board
 * says the folder sees, has their name. No name hides another: two of one name in sight
 * are a problem of the project, and both are listed so that the one in the way is found. */
export function seenFromOutside(
  project: ProjectBody,
  files: readonly VarsFileRead[],
  folder: string,
  seen: readonly { readonly name: string }[],
): SeenFromOutside[] {
  const filesIn = (at: string): VarsFileRead[] => files.filter((file) => folderOf(file.path) === at);
  const above = foldersAbove(folder).flatMap((at) => filesIn(at).flatMap((file) => definitionsOf(file)));
  const inSight = new Set([...above, ...filesIn(folder).flatMap((file) => definitionsOf(file))].map((each) => each.id));
  const imported = [folder, ...foldersAbove(folder)]
    .flatMap(filesIn)
    .flatMap((file) => importsOf(project, file))
    .flatMap(({ from, name }) => {
      const source = files.find((file) => file.id === from);
      return source === undefined ? [] : definitionsOf(source, true).filter((each) => each.name === name);
    })
    // One already in sight is no import, and one the board does not say is seen (not
    // exported, most likely) is not seen.
    .filter((each, at, all) => !inSight.has(each.id) && all.findIndex((other) => other.id === each.id) === at)
    .filter((each) => seen.some((name) => name.name === each.name));
  return [...above, ...imported];
}
