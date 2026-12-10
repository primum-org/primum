// The files of a project the board keeps, as the explorer shows them: a tree of folders,
// each file with its kind and the id an operation names it by. A project has no folders of
// its own: one is there while a file is inside it (docs/specs/operations.md). Nothing here
// judges a path: the board does, and says why it takes none. A file made with the name a
// person reads is given a file name made from it, so that name can be any text.

import type { ProjectBody, ProjectFile } from "@/api/types";
import type { Operation } from "@/generated/formats";
import { isObject, MANIFEST_PATH, objectAt } from "@/project";

export const KINDS = ["hardware", "variables", "sequence", "event", "schedule", "automation"] as const;
export type Kind = (typeof KINDS)[number];

const EXTENSIONS: Record<Kind, string> = {
  hardware: ".hw",
  variables: ".vars",
  sequence: ".sec",
  event: ".evt",
  schedule: ".sched",
  automation: ".auto",
};
// A new file of these kinds is given the name a person reads; a hardware file may have
// one and a variables file has none, so neither is given one.
const NAMED: ReadonlySet<Kind> = new Set<Kind>(["sequence", "event", "schedule"]);
/** The kinds a file can be created of. An automation has no empty form: it is made where
 * what starts it and what it does are chosen. */
export const CREATABLE: readonly Kind[] = KINDS.filter((kind) => kind !== "automation");

const SEPARATOR = "/";
const HIDDEN = ".";

/** A file of a project. `kind` is null for one that is no project file (a sound, a note),
 * and `id` for one no operation can name: it is not one, its id cannot be read, or another
 * file has it too (`twin`): an id two files have names neither. */
export interface FileRead {
  readonly path: string;
  readonly folder: string;
  // Its name without the extension that says its kind, and that extension.
  readonly stem: string;
  readonly extension: string;
  readonly kind: Kind | null;
  readonly id: string | null;
  readonly twin: boolean;
}

export interface Folder {
  readonly name: string;
  readonly path: string;
  readonly folders: readonly Folder[];
  readonly files: readonly FileRead[];
}

function kindOf(name: string): Kind | null {
  const lower = name.toLowerCase();
  return KINDS.find((kind) => lower.endsWith(EXTENSIONS[kind])) ?? null;
}

function read(project: ProjectBody, file: ProjectFile): FileRead {
  const cut = file.path.lastIndexOf(SEPARATOR);
  const name = file.path.slice(cut + 1);
  const kind = kindOf(name);
  const extension = kind === null ? "" : name.slice(-EXTENSIONS[kind].length);
  const id = kind === null ? undefined : objectAt(project, file.path)?.id;
  return {
    path: file.path,
    folder: cut < 0 ? "" : file.path.slice(0, cut),
    stem: name.slice(0, name.length - extension.length),
    extension,
    kind,
    id: typeof id === "string" ? id : null,
    twin: false,
  };
}

const isHidden = (path: string): boolean => path.split(SEPARATOR).some((part) => part.startsWith(HIDDEN));

/** The files the explorer shows, by path: not the project's own file, which the project's
 * form changes, nor hidden ones, which are no part of a project. */
export function filesOf(project: ProjectBody): FileRead[] {
  const files = project.files
    .filter((file) => file.path !== MANIFEST_PATH && !isHidden(file.path))
    .map((file) => read(project, file))
    .sort((one, other) => one.path.localeCompare(other.path));
  const times = new Map<string, number>();
  for (const file of files) if (file.id !== null) times.set(same(file.id), (times.get(same(file.id)) ?? 0) + 1);
  return files.map((file) =>
    file.id !== null && (times.get(same(file.id)) ?? 0) > 1 ? { ...file, id: null, twin: true } : file,
  );
}

// An id is the same however its letters are written, as the board compares them.
const same = (id: string): string => id.toLowerCase();

/** The folders `files` are in, and the ones above them, by path. */
export function foldersOf(files: readonly FileRead[]): string[] {
  const found = new Set<string>();
  for (const file of files) {
    const parts = file.folder === "" ? [] : file.folder.split(SEPARATOR);
    parts.forEach((_, index) => found.add(parts.slice(0, index + 1).join(SEPARATOR)));
  }
  return [...found].sort((one, other) => one.localeCompare(other));
}

/** The tree `files` make: the folder at `path` ("" is the project's own). */
export function treeOf(files: readonly FileRead[], path = ""): Folder {
  const inside = path === "" ? "" : path + SEPARATOR;
  const below = foldersOf(files).filter(
    (folder) => folder.startsWith(inside) && !folder.slice(inside.length).includes(SEPARATOR),
  );
  return {
    name: path.slice(path.lastIndexOf(SEPARATOR) + 1),
    path,
    folders: below.map((folder) => treeOf(files, folder)),
    files: files.filter((file) => file.folder === path),
  };
}

// --- Ids ---------------------------------------------------------------------------------

const ID_BYTES = 16;
const HEX = 16;
// Where a UUID says its version (4: random) and its variant, and what it says there.
const VERSION_BYTE = 6;
const VERSION_KEPT = 0x0f;
const VERSION_FOUR = 0x40;
const VARIANT_BYTE = 8;
const VARIANT_KEPT = 0x3f;
const VARIANT_RFC = 0x80;
const GROUPS = [8, 4, 4, 4, 12];

/** A new id for a file. Not `crypto.randomUUID`: the board is reached without HTTPS, where
 * a browser does not have it. */
export function newId(): string {
  const bytes = crypto.getRandomValues(new Uint8Array(ID_BYTES));
  bytes[VERSION_BYTE] = ((bytes[VERSION_BYTE] ?? 0) & VERSION_KEPT) | VERSION_FOUR;
  bytes[VARIANT_BYTE] = ((bytes[VARIANT_BYTE] ?? 0) & VARIANT_KEPT) | VARIANT_RFC;
  const digits = [...bytes].map((byte) => byte.toString(HEX).padStart(2, "0")).join("");
  let taken = 0;
  return GROUPS.map((length) => digits.slice(taken, (taken += length))).join("-");
}

// --- From what a form holds to the operation that makes it so ----------------------------

/** A folder as typed, without the bars a person may put around it: "scenes/" is "scenes". */
export const tidy = (folder: string): string => folder.trim().replace(/^\/+|\/+$/g, "");

/** The path of a file named `stem`, of the kind `extension` says, in `folder`. */
export const pathIn = (folder: string, stem: string, extension: string): string => {
  const above = tidy(folder);
  return (above === "" ? "" : above + SEPARATOR) + stem.trim() + extension;
};

// What no file name holds on some system, or a person would not see in one, as the board
// judges a path (`primum_core.paths`): the bar is here too, so a name is never a folder.
const NOT_IN_A_FILE_NAME = /[\\/:*?"<>|\p{C}\p{Z}\p{Default_Ignorable_Code_Point}\u2800]+/gu;
// A file that starts with a dot is hidden, and no part of a project.
const DOTS_AND_SPACES_FIRST = /^[. ]+/;
// Devices to Windows, whatever follows their first dot: CON, nul.txt, Com1.
const DEVICE = /^(con|prn|aux|nul|conin\$|conout\$|(com|lpt)[0-9\u00b9\u00b2\u00b3])$/i;
const NOT_A_DEVICE = "_";
const MAX_NAME_BYTES = 255;
const bytesOf = (text: string): number => new TextEncoder().encode(text).length;

function cutTo(text: string, bytes: number): string {
  let kept = "";
  for (const char of text) {
    if (bytesOf(kept + char) > bytes) break;
    kept += char;
  }
  return kept;
}

/** The name of the file of something a person named `name`, without its extension: the
 * name with a space where it has what no file name holds, and `kind` when that leaves
 * nothing. The name itself is kept as written, in the file. */
export function stemFor(kind: Kind, name: string): string {
  const plain = name.replace(NOT_IN_A_FILE_NAME, " ").replace(DOTS_AND_SPACES_FIRST, "");
  const fitting = cutTo(plain, MAX_NAME_BYTES - bytesOf(EXTENSIONS[kind]) - bytesOf(NOT_A_DEVICE)).trim();
  if (fitting === "") return kind;
  const first = (fitting.split(".")[0] ?? "").trimEnd();
  return DEVICE.test(first) ? first + NOT_A_DEVICE + fitting.slice(first.length) : fitting;
}

/** The path of the new file of something of `kind` a person named `name`, in `folder`. */
export const pathFor = (kind: Kind, folder: string, name: string): string =>
  pathIn(folder, stemFor(kind, name), EXTENSIONS[kind]);

/** The operation that makes a new, empty file of `kind`, with an id made here. One of a
 * kind that has a name is given `stem` as its name, and a file name made from it. */
export function createOperation(kind: Kind, folder: string, stem: string): Operation {
  if (!NAMED.has(kind)) return { op: "create_file", id: newId(), path: pathIn(folder, stem, EXTENSIONS[kind]) };
  return { op: "create_file", id: newId(), path: pathFor(kind, folder, stem), name: stem.trim() };
}

/** The operation that leaves a file with the name and in the folder its form says; null
 * when it is there already, or no operation can name it. */
export function moveOperation(file: FileRead, folder: string, stem: string): Operation | null {
  const path = pathIn(folder, stem, file.extension);
  if (file.id === null || path === file.path) return null;
  return { op: "move_file", file: file.id, path };
}

export const deleteOperation = (id: string): Operation => ({ op: "delete_file", file: id });

// --- A whole folder ----------------------------------------------------------------------
// There is no operation on a folder: it is moved or deleted file by file, each a change of
// the project by itself. One that is refused leaves the ones before it made.

/** The files in a folder and in the folders inside it. */
export const filesIn = (files: readonly FileRead[], folder: string): FileRead[] =>
  files.filter((file) => file.folder === folder || file.folder.startsWith(folder + SEPARATOR));

const named = (file: FileRead): file is FileRead & { id: string } => file.id !== null;

/** The operations that leave the files of `folder` in `to`, each as deep inside as it was;
 * none when that is where they are. A file no operation can name stays. */
export function folderMoves(files: readonly FileRead[], folder: string, to: string): Operation[] {
  const target = tidy(to);
  if (target === folder) return [];
  const inside = (path: string): string => (target === "" ? "" : target + SEPARATOR) + path.slice(folder.length + 1);
  // No file goes where one of the folder still is: taken deeper inside itself, the deepest
  // go first and leave their place; taken anywhere else, the least deep do.
  const deeper = target.startsWith(folder + SEPARATOR) ? -1 : 1;
  return filesIn(files, folder)
    .filter(named)
    .sort((one, other) => deeper * (depth(one) - depth(other)))
    .map((file) => ({ op: "move_file", file: file.id, path: inside(file.path) }));
}

const depth = (file: FileRead): number => file.path.split(SEPARATOR).length;

/** The operations that take away the files of `folder`. A file no operation can name stays. */
export const folderDeletions = (files: readonly FileRead[], folder: string): Operation[] =>
  filesIn(files, folder)
    .filter(named)
    .map((file) => deleteOperation(file.id));

// --- What a deletion would leave ---------------------------------------------------------

const ID_FIELD = "id";

// Every id a document gives: its own and those of what it defines, however deep.
function idsIn(value: unknown): string[] {
  if (Array.isArray(value)) return value.flatMap(idsIn);
  if (!isObject(value)) return [];
  const own = typeof value[ID_FIELD] === "string" ? [value[ID_FIELD]] : [];
  return [...own, ...Object.values(value).flatMap(idsIn)];
}

/** The files that name something `file` defines, by path: they would be left with a problem
 * were it taken away. Found by the ids in their text, so a file that only happens to hold
 * one is listed too: it is a warning before deleting, not what the board will say. Only
 * among the files the explorer shows: a path the person cannot find there tells nothing. */
export function usersOf(project: ProjectBody, file: FileRead): string[] {
  const ids = idsIn(objectAt(project, file.path));
  if (ids.length === 0) return [];
  const shown = new Set(filesOf(project).map((other) => other.path));
  return project.files
    .filter((other) => other.path !== file.path && shown.has(other.path))
    .filter((other) => ids.some((id) => other.text?.includes(id)))
    .map((other) => other.path)
    .sort((one, other) => one.localeCompare(other));
}
