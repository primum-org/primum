// The folders of the project that is shown, and the one that is chosen among them. A
// project has no folders of its own: one is there while a file is inside it. So a new one
// is kept here, as a place to put things, until something is made in it; and with it the
// folder chosen, which is not in the address. Both are kept for the tab too, by project,
// so that reloading the page loses neither: the board is told of neither.

import { computed, ref, watch, type ComputedRef, type Ref } from "vue";

import type { ProjectBody } from "@/api/types";
import { filesOf, folderOf, followed, foldersAbove, foldersOf, isWithin, namedAs, ROOT, shownFolder, type FileRead } from "@/files";
import type { Operation } from "@/generated/formats";

interface Kept {
  chosen: string;
  added: string[];
}

const NOTHING: Kept = { chosen: ROOT, added: [] };
const keyOf = (id: string): string => `primum.folders.${id}`;

const isKept = (value: unknown): value is Kept =>
  typeof value === "object" &&
  value !== null &&
  typeof (value as Kept).chosen === "string" &&
  Array.isArray((value as Kept).added) &&
  (value as Kept).added.every((each) => typeof each === "string");

// What the tab keeps can be anything, or out of reach (a browser may refuse it): what
// cannot be read is nothing kept, and the folders are then of the page alone, as they
// are where nothing can be written.
function kept(id: string): Kept {
  try {
    const value: unknown = JSON.parse(sessionStorage.getItem(keyOf(id)) ?? "null");
    return isKept(value) ? value : NOTHING;
  } catch {
    return NOTHING;
  }
}

function keep(id: string, value: Kept): void {
  try {
    if (value.chosen === ROOT && value.added.length === 0) sessionStorage.removeItem(keyOf(id));
    else sessionStorage.setItem(keyOf(id), JSON.stringify(value));
  } catch {
    // Kept by the page alone, then: see `kept`.
  }
}

export interface Folders {
  files: ComputedRef<FileRead[]>;
  /** Every folder there is: the ones files are in, the new ones, and the ones above them. */
  folders: ComputedRef<string[]>;
  /** The folder shown: the one chosen while it is there, the nearest above it once gone. */
  folder: ComputedRef<string>;
  choose: (folder: string) => void;
  add: (folder: string) => void;
  drop: (folder: string) => void;
  moved: (from: string, to: string) => void;
  followMoved: (operation: Operation, before: ProjectBody) => void;
}

export function useFolders(project: Ref<ProjectBody | null>, id: () => string): Folders {
  const chosen = ref(ROOT);
  const added = ref<string[]>([]);
  // Another project has its own: the ones of the project that was left stay kept for it.
  watch(
    id,
    (now) => {
      const start = kept(now);
      chosen.value = start.chosen;
      added.value = start.added;
    },
    { immediate: true },
  );
  watch([chosen, added], () => keep(id(), { chosen: chosen.value, added: added.value }));

  const files = computed(() => (project.value === null ? [] : filesOf(project.value)));
  // The folders above a new one are folders too, even once their last file is elsewhere:
  // the tree draws them, so they are ones to choose.
  // Each is named as the folders there are name what is on its way: one inside a folder
  // the board named otherwise (a folder moved into another joins it) is inside that one.
  const folders = computed(() => {
    const all = foldersOf(files.value);
    for (const each of added.value.flatMap((path) => [...foldersAbove(path).reverse(), path])) {
      const named = namedAs(all, each);
      if (named !== ROOT && !all.includes(named)) all.push(named);
    }
    return all;
  });
  const folder = computed(() => shownFolder(folders.value, chosen.value));
  // A folder as the tree names it: what is kept may be as it was typed.
  const named = (path: string): string => namedAs(foldersOf(files.value), path);

  return {
    files,
    folders,
    folder,
    choose(path) {
      chosen.value = path;
    },
    add(path) {
      if (!folders.value.includes(namedAs(folders.value, path))) added.value = [...added.value, path];
    },
    // The new folders inside it are forgotten with it: one left would keep it in the tree.
    drop(path) {
      added.value = added.value.filter((each) => !isWithin(named(each), path));
    },
    // A folder that was moved takes along whoever was looking at it, or inside it, and the
    // new folders inside it that the board knows nothing of.
    moved(from, to) {
      chosen.value = named(followed(chosen.value, from, to));
      added.value = added.value.map((each) => named(followed(each, from, to)));
    },
    // A file taken out of the folder that is shown is followed to where it went: what was
    // moved stays in sight, in its form, and the folder above the parts says where it is.
    followMoved(operation, before) {
      if (operation.op !== "move_file" || operation.path === undefined) return;
      const was = filesOf(before).find((each) => each.id === operation.file);
      if (was !== undefined && was.folder === folder.value) chosen.value = folderOf(operation.path);
    },
  };
}
