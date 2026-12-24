// In Primum Studio, the projects that are open, each in a tab (decision 0063): which they
// are, where each was left, and which one is in sight with its problems. Kept by this
// page alone: they are of the board the screens are of, and go with the page.

import { reactive, ref } from "vue";

import type { IssueBody } from "@/api/types";

export interface OpenProject {
  readonly id: string;
  // What the board says the project is called, once it has said; null for none.
  name: string | null;
  // The address it was last seen at: its tab goes back to that part, not to the first.
  at: string;
}

/** In the order they were opened. */
export const openProjects = reactive<OpenProject[]>([]);

/** The project in sight, for what is shown of it outside its screen; null on a screen
 * that is no project, or before the board has said what the project is. */
export const shownProject = ref<{ readonly id: string; readonly problems: readonly IssueBody[] } | null>(null);

/** A project was looked at, at an address: opened if it was not, and left there. */
export function visited(id: string, at: string): void {
  const open = openProjects.find((each) => each.id === id);
  if (open === undefined) openProjects.push({ id, name: null, at });
  else open.at = at;
}

/** The board said what a project is called. */
export function named(id: string, name: string | null): void {
  const open = openProjects.find((each) => each.id === id);
  if (open !== undefined) open.name = name;
}

/** Close a project. Returns the one to show in its place, the next or else the one
 * before; null when it was the last. */
export function closed(id: string): OpenProject | null {
  const index = openProjects.findIndex((each) => each.id === id);
  if (index < 0) return null;
  openProjects.splice(index, 1);
  return openProjects[index] ?? openProjects[index - 1] ?? null;
}
