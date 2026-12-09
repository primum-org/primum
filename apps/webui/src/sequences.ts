// The sequences of a project as their screen shows and changes them: what each `.sec`
// file says of its sequence, its tracks and their clips, read as leniently as the rest of
// a project (project.ts), and the operations a form sends (docs/specs/operations.md).
// Nothing here judges a clip: the actions and their parameters come from the manifest of
// the element's type, the names an argument may take its value from come from the board
// with the project, and the board says what is wrong with what was written.

import type { ProjectBody, TakeableName } from "@/api/types";
import { newId } from "@/files";
import type { ClipArgument, Driver, DriverAction, DriverParameter, Operation } from "@/generated/formats";
import { isRequired } from "@/hardware";
import { catalog } from "@/i18n";
import {
  finished,
  isObject,
  objectAt,
  type Clearable,
  type Draft,
  type Json,
  type NumberField,
  type Value,
} from "@/project";

const SEQUENCE_SUFFIX = ".sec";
const MS_IN_A_SECOND = 1000;
const MS_DIGITS = 3;
const TRACK_COLORS = 12;
const HOLD = "hold";
const IGNORE = "ignore";

/** An argument of a clip: a value written, or the name it is taken from. */
export interface ArgumentRead {
  readonly name: string;
  readonly value: Value | null;
  readonly valueOf: string | null;
}

/** A clip of a `.sec` file and where it is, which is where the project's problems point.
 * What it does not say, or says with another kind of value, is null. */
export interface ClipRead {
  readonly path: string;
  readonly pointer: string;
  readonly id: string;
  // The element of its track: an element of the project, or a parameter of the sequence.
  readonly element: string;
  readonly atMs: number | null;
  readonly durationMs: number | null;
  readonly action: string;
  // The arguments that read; null when it gives none.
  readonly arguments: readonly ArgumentRead[] | null;
}

export interface TrackRead {
  readonly element: string;
  readonly clips: readonly ClipRead[];
}

/** Another sequence a sequence includes, and when. */
export interface BlockRead {
  readonly id: string;
  readonly sequence: string | null;
  readonly atMs: number | null;
}

export interface ParameterRead {
  readonly id: string;
  readonly name: string;
  readonly type: string;
}

/** A `.sec` file. Its id is the sequence's, which its operations and its address name. */
export interface SequenceRead {
  readonly path: string;
  readonly id: string;
  readonly name: string;
  readonly description: string;
  readonly priority: number | null;
  readonly exclusiveGroup: string;
  readonly whenDone: string | null;
  readonly whenStartedAgain: string | null;
  readonly parameters: readonly ParameterRead[];
  readonly tracks: readonly TrackRead[];
  readonly blocks: readonly BlockRead[];
}

const text = (value: unknown): string | null => (typeof value === "string" ? value : null);
const whole = (value: unknown): number | null => (typeof value === "number" && Number.isFinite(value) ? value : null);
const isValue = (value: unknown): value is Value =>
  typeof value === "string" || typeof value === "boolean" || (typeof value === "number" && Number.isFinite(value));
const listed = (value: unknown): unknown[] => (Array.isArray(value) ? value : []);

function argumentsIn(given: unknown): ArgumentRead[] | null {
  if (!Array.isArray(given)) return null;
  return given.flatMap((entry: unknown) =>
    isObject(entry) && typeof entry.name === "string"
      ? [{ name: entry.name, value: isValue(entry.value) ? entry.value : null, valueOf: text(entry.valueOf) }]
      : [],
  );
}

// The clips of a track that have an id: one without cannot be named by an operation, and
// is left for the problems to say.
function clipsIn(path: string, track: Json, index: number, element: string): ClipRead[] {
  return listed(track.clips).flatMap((clip: unknown, place) => {
    if (!isObject(clip) || typeof clip.id !== "string") return [];
    return [
      {
        path,
        pointer: `/tracks/${index}/clips/${place}`,
        id: clip.id,
        element,
        atMs: whole(clip.atMs),
        durationMs: whole(clip.durationMs),
        action: text(clip.action) ?? "",
        arguments: argumentsIn(clip.arguments),
      },
    ];
  });
}

function tracksIn(path: string, held: Json): TrackRead[] {
  return listed(held.tracks).flatMap((track: unknown, index) => {
    if (!isObject(track) || typeof track.element !== "string") return [];
    return [{ element: track.element, clips: clipsIn(path, track, index, track.element) }];
  });
}

const blocksIn = (held: Json): BlockRead[] =>
  listed(held.blocks).flatMap((block: unknown) =>
    isObject(block) && typeof block.id === "string"
      ? [{ id: block.id, sequence: text(block.sequence), atMs: whole(block.atMs) }]
      : [],
  );

const parametersIn = (held: Json): ParameterRead[] =>
  listed(held.parameters).flatMap((parameter: unknown) =>
    isObject(parameter) && typeof parameter.id === "string"
      ? [{ id: parameter.id, name: text(parameter.name) ?? "", type: text(parameter.type) ?? "" }]
      : [],
  );

/** The sequences of a project, by path: its `.sec` files that say their id. One that does
 * not cannot be opened or changed from here; the explorer shows it and the problems say why. */
export function sequencesOf(project: ProjectBody): SequenceRead[] {
  return project.files
    .filter((file) => file.path.endsWith(SEQUENCE_SUFFIX))
    .flatMap(({ path }) => {
      const held = objectAt(project, path);
      if (held === null || typeof held.id !== "string") return [];
      return [
        {
          path,
          id: held.id,
          name: text(held.name) ?? "",
          description: text(held.description) ?? "",
          priority: whole(held.priority),
          exclusiveGroup: text(held.exclusiveGroup) ?? "",
          whenDone: text(held.whenDone),
          whenStartedAgain: text(held.whenStartedAgain),
          parameters: parametersIn(held),
          tracks: tracksIn(path, held),
          blocks: blocksIn(held),
        },
      ];
    });
}

/** The names an argument of a sequence may take its value from instead of writing it, as
 * the board gives them with the project: its parameters that are not elements, and the
 * constants and variables its folder sees. */
export const namesFor = (project: ProjectBody, sequence: string): readonly TakeableName[] =>
  project.names.find((each) => each.sequence === sequence)?.names ?? [];

/** When the last clip a sequence writes ends, in milliseconds: its own clips, not what its
 * blocks add, which the preview knows. */
export const writtenEnd = (sequence: SequenceRead): number =>
  Math.max(0, ...sequence.tracks.flatMap((track) => track.clips.map((clip) => (clip.atMs ?? 0) + (clip.durationMs ?? 0))));

// --- Time: written in seconds, kept in milliseconds --------------------------------------

export const secondsOf = (ms: number): number => ms / MS_IN_A_SECOND;
// To the millisecond: 0.1 + 0.2 seconds are 300 ms, not 300.00000000000006.
export const msOf = (seconds: number): number => Math.round(seconds * MS_IN_A_SECOND);

/** A time as a person reads it, in seconds: `1.5` for 1500 ms, as the language writes it,
 * to the millisecond unless fewer `digits` are asked for. */
export const secondsText = (ms: number, digits = MS_DIGITS): string =>
  new Intl.NumberFormat(catalog().language, { maximumFractionDigits: digits }).format(secondsOf(ms));

/** The colour of a track by its place, from the ones the brand keeps for tracks; after
 * the last, they start again. */
export const trackColor = (index: number): string => `var(--color-track-${(index % TRACK_COLORS) + 1})`;

// --- What a sequence says of itself ------------------------------------------------------

export interface SequenceDraft {
  name: string;
  description: string;
  priority: NumberField;
  exclusiveGroup: string;
  // Stays as it is in its last instant until it is stopped, instead of ending.
  holds: boolean;
  // Started while it runs, it goes on instead of starting again.
  goesOn: boolean;
}

export const draftOfSequence = (sequence: SequenceRead): SequenceDraft => ({
  name: sequence.name,
  description: sequence.description,
  priority: sequence.priority ?? "",
  exclusiveGroup: sequence.exclusiveGroup,
  holds: sequence.whenDone === HOLD,
  goesOn: sequence.whenStartedAgain === IGNORE,
});

/** The operation that leaves a sequence saying what its form says, with only what
 * differs; null when nothing does. A field emptied is taken away, and the sequence has
 * its own value for it again; a name left empty is not a change. */
export function sequenceOperation(sequence: SequenceRead, draft: SequenceDraft): Operation | null {
  const change: Draft<Operation> = { op: "set_sequence", sequence: sequence.id };
  const clear: Clearable[] = [];
  const name = draft.name.trim();
  const description = draft.description.trim();
  const group = draft.exclusiveGroup.trim();
  if (name !== "" && name !== sequence.name) change.name = name;
  if (description === "" && sequence.description !== "") clear.push("description");
  else if (description !== sequence.description) change.description = description;
  if (draft.priority === "" && sequence.priority !== null) clear.push("priority");
  else if (draft.priority !== "" && draft.priority !== sequence.priority) change.priority = draft.priority;
  if (group === "" && sequence.exclusiveGroup !== "") clear.push("exclusiveGroup");
  else if (group !== sequence.exclusiveGroup) change.exclusiveGroup = group;
  if (draft.holds !== (sequence.whenDone === HOLD)) change.whenDone = draft.holds ? HOLD : "end";
  if (draft.goesOn !== (sequence.whenStartedAgain === IGNORE)) change.whenStartedAgain = draft.goesOn ? IGNORE : "restart";
  return finished(change, clear);
}

// --- Clips -------------------------------------------------------------------------------

/** What a form for a clip holds: its element, when it starts and how long it lasts, in
 * seconds, its action and, for each parameter the form shows, the value written (""
 * when none is) or the name it is taken from instead ("" when it is written). */
export interface ClipDraft {
  element: string;
  start: NumberField;
  length: NumberField;
  action: string;
  values: Record<string, Value | "">;
  names: Record<string, string>;
}

const writtenValues = (given: readonly ArgumentRead[]): Record<string, Value | ""> =>
  Object.fromEntries(given.flatMap((each) => (each.value === null || each.valueOf !== null ? [] : [[each.name, each.value]])));
const takenNames = (given: readonly ArgumentRead[]): Record<string, string> =>
  Object.fromEntries(given.flatMap((each) => (each.valueOf === null ? [] : [[each.name, each.valueOf]])));
const seconds = (ms: number | null): NumberField => (ms === null ? "" : secondsOf(ms));

/** The form of a clip; with none, the one that makes a new clip, at the start and with no
 * length, on `element`. */
export function draftOfClip(clip: ClipRead | null, element = ""): ClipDraft {
  if (clip === null) return { element, start: 0, length: 0, action: "", values: {}, names: {} };
  const given = clip.arguments ?? [];
  return {
    element: clip.element,
    start: seconds(clip.atMs),
    length: seconds(clip.durationMs),
    action: clip.action,
    values: writtenValues(given),
    names: takenNames(given),
  };
}

/** A form whose action is now `action`: its arguments start again, since they are another
 * action's. */
export const withAction = (draft: ClipDraft, action: string): ClipDraft => ({ ...draft, action, values: {}, names: {} });

export const actionOf = (driver: Driver | null, name: string): DriverAction | null =>
  driver?.actions.find((action) => action.name === name) ?? null;

const isNumber = (parameter: DriverParameter): boolean => parameter.type === "number" || parameter.type === "integer";

/** Whether what a form holds for a parameter is of another kind than it takes: only what
 * the file wrote by hand can be, since a field gives the kind of its parameter. */
export const isOfAnotherKind = (parameter: DriverParameter, value: Value | "" | undefined): boolean =>
  value !== undefined && value !== "" && isNumber(parameter) && typeof value !== "number";

// An argument that writes its value, and one that takes it from a name. Every object has
// a `valueOf` of its own, which the type takes for the field: one that writes its value is
// made with the field and left without it.
function writing(name: string, value: Value): ClipArgument {
  const argument: Draft<ClipArgument> = { name, value, valueOf: "" };
  delete argument.valueOf;
  return argument;
}
const taking = (name: string, from: string): ClipArgument => ({ name, valueOf: from });

// What a form gives for a parameter: the name chosen for it, or what its field holds, or
// nothing. A value of another kind is given only while it is the one the clip had: the
// form shows it, and leaves it for the project to say.
function givenFor(parameter: DriverParameter, draft: ClipDraft, had: readonly ArgumentRead[]): ClipArgument | null {
  const name = parameter.name;
  const taken = draft.names[name] ?? "";
  if (taken !== "") return taking(name, taken);
  const value = draft.values[name];
  if (value === undefined || value === "") return null;
  if (!isOfAnotherKind(parameter, value)) return writing(name, value);
  return had.some((each) => each.name === name && each.value === value) ? writing(name, value) : null;
}

const written = (each: ArgumentRead): ClipArgument[] => {
  if (each.valueOf !== null) return [taking(each.name, each.valueOf)];
  return each.value === null ? [] : [writing(each.name, each.value)];
};

/** The arguments a form gives, as a clip's `arguments`: for each parameter, the name it
 * is taken from or the value written. With `had`, the ones the clip had for the same
 * action: one the action does not list stays as it was, and all keep the order the file
 * gave them, so that what did not change reads the same. New ones follow, in the
 * manifest's order. */
export function argumentsOf(draft: ClipDraft, action: DriverAction, had: readonly ArgumentRead[] = []): ClipArgument[] {
  const parameters = new Map(action.parameters.map((parameter) => [parameter.name, parameter]));
  const placed = new Set<string>();
  const asBefore = had.flatMap((each): ClipArgument[] => {
    const parameter = parameters.get(each.name);
    if (parameter === undefined) return written(each);
    // Given twice by the file: the form holds one, which goes where the first was.
    if (placed.has(each.name)) return [];
    placed.add(each.name);
    const given = givenFor(parameter, draft, had);
    return given === null ? [] : [given];
  });
  const added = action.parameters.flatMap((parameter): ClipArgument[] => {
    const given = placed.has(parameter.name) ? null : givenFor(parameter, draft, had);
    return given === null ? [] : [given];
  });
  return [...asBefore, ...added];
}

/** The parameters of `action` that must be given and that the form gives neither a value
 * nor a name for. */
export const missingArguments = (draft: ClipDraft, action: DriverAction, had: readonly ArgumentRead[] = []): string[] =>
  action.parameters
    .filter((parameter) => isRequired(parameter) && givenFor(parameter, draft, had) === null)
    .map((parameter) => parameter.name);

/** The parameters that keep a change to `clip` from being sent: the ones its action needs
 * that the form takes away or, with another action, does not give. One the file already
 * lacked keeps nothing: the clip can be moved, and the project goes on saying what it lacks. */
export function argumentsToGive(clip: ClipRead, draft: ClipDraft, action: DriverAction): string[] {
  const another = draft.action !== clip.action;
  const had = clip.arguments ?? [];
  return missingArguments(draft, action, another ? [] : had).filter(
    (name) => another || had.some((each) => each.name === name),
  );
}

/** Whether a form says enough for a new clip: an element, when it starts, how long it
 * lasts and every argument its action needs. */
export const isClipComplete = (draft: ClipDraft, action: DriverAction): boolean =>
  draft.element !== "" && draft.start !== "" && draft.length !== "" && missingArguments(draft, action).length === 0;

export function createClip(file: string, draft: ClipDraft, action: DriverAction): Operation | null {
  if (!isClipComplete(draft, action) || draft.start === "" || draft.length === "") return null;
  const operation: Draft<Operation> = {
    op: "create_clip",
    file,
    id: newId(),
    element: draft.element,
    atMs: msOf(draft.start),
    durationMs: msOf(draft.length),
    action: action.name,
  };
  const given = argumentsOf(draft, action);
  if (given.length > 0) operation.arguments = given;
  return operation;
}

const same = (one: readonly ClipArgument[], other: readonly ClipArgument[]): boolean =>
  JSON.stringify(one) === JSON.stringify(other);

/** The operation that leaves a clip as its form says, with only what differs; null when
 * nothing does. Its arguments are given whole, as `arguments` is replaced whole, and taken
 * away when none is left; an action that is another goes with its own arguments. Without
 * `action` (an element this screen does not know the actions of), only its times change. */
export function clipOperation(clip: ClipRead, draft: ClipDraft, action: DriverAction | null): Operation | null {
  const change: Draft<Operation> = { op: "set_clip", clip: clip.id };
  const clear: Clearable[] = [];
  if (draft.start !== "" && msOf(draft.start) !== clip.atMs) change.atMs = msOf(draft.start);
  if (draft.length !== "" && msOf(draft.length) !== clip.durationMs) change.durationMs = msOf(draft.length);
  if (action === null) return finished(change, clear);
  const another = action.name !== clip.action;
  if (another) change.action = action.name;
  const had = (clip.arguments ?? []).flatMap(written);
  const given = argumentsOf(draft, action, another ? [] : (clip.arguments ?? []));
  if (given.length === 0) {
    if (clip.arguments !== null) clear.push("arguments");
  } else if (!same(given, had)) change.arguments = given;
  return finished(change, clear);
}

export const deleteClip = (id: string): Operation => ({ op: "delete_clip", clip: id });
