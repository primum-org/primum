// What the screens show of the hardware of a project: the boards and the elements its
// `.hw` files list, read as leniently as the rest of a project (project.ts), and what this
// version of Primum says of each board (its profile), which the board gives (known.ts).

import type { KnownHardware, ProjectBody } from "@/api/types";
import type { BoardProfile } from "@/generated/formats";
import { isObject, objectAt } from "@/project";

const HARDWARE_SUFFIX = ".hw";

/** A board of a `.hw` file and where it is, which is where the project's problems point. */
export interface BoardRead {
  readonly path: string;
  readonly pointer: string;
  readonly id: string;
  readonly name: string;
  readonly model: string;
}

/** An element of a `.hw` file. What it does not say, or says with another kind of value,
 * is null: the problems say so. */
export interface ElementRead {
  readonly path: string;
  readonly pointer: string;
  readonly id: string;
  readonly name: string;
  readonly type: string;
  readonly board: string | null;
  readonly pin: number | null;
}

const text = (value: unknown): string | null => (typeof value === "string" ? value : null);

// Every entry of a list of the project's `.hw` files that `read` can make something of,
// by file and in the order of each.
function listed<T>(
  project: ProjectBody,
  list: "boards" | "elements",
  read: (path: string, pointer: string, entry: Readonly<Record<string, unknown>>) => T | null,
): T[] {
  return project.files
    .filter((file) => file.path.endsWith(HARDWARE_SUFFIX))
    .flatMap((file) => {
      const entries = objectAt(project, file.path)?.[list];
      if (!Array.isArray(entries)) return [];
      return entries.flatMap((entry: unknown, index) =>
        isObject(entry) ? (read(file.path, `/${list}/${index}`, entry) ?? []) : [],
      );
    });
}

/** The boards of a project. One without an id cannot be named by an operation, and is
 * left for the problems to say. */
export const boardsOf = (project: ProjectBody): BoardRead[] =>
  listed(project, "boards", (path, pointer, entry) =>
    typeof entry.id !== "string"
      ? null
      : { path, pointer, id: entry.id, name: text(entry.name) ?? "", model: text(entry.model) ?? "" },
  );

/** The elements of a project, with the same rule. */
export const elementsOf = (project: ProjectBody): ElementRead[] =>
  listed(project, "elements", (path, pointer, entry) =>
    typeof entry.id !== "string"
      ? null
      : {
          path,
          pointer,
          id: entry.id,
          name: text(entry.name) ?? "",
          type: text(entry.type) ?? "",
          board: text(entry.board),
          pin: typeof entry.pin === "number" ? entry.pin : null,
        },
  );

/** The profile of a model; null for one this version has none of, or while the board has
 * not said which it knows. */
export const profileOf = (known: KnownHardware | null, model: string): BoardProfile | null =>
  known?.boards.find((profile) => profile.model === model) ?? null;

/** The pin of the header a GPIO is on, as it is numbered on the board; null when the
 * profile has no such GPIO. */
export const headerPinOf = (profile: BoardProfile, gpio: number): number | null =>
  profile.pins.find((pin) => pin.gpio === gpio)?.physical ?? null;
