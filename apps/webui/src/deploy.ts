// How a project stands on the board that keeps it: what the board runs, told against the
// project as it is now. The board says of each package which project it is of and, for one
// it built itself, the revision of the project it was built from; nothing here compares
// what a project and a package hold.

import type { PackageBody, PackagesBody, ProjectBody } from "@/api/types";

/** What the board runs, seen from a project: this project as it is (`current`) or as it
 * was (`behind`: built from another revision, or given from outside, which says none),
 * another project, nothing, nothing though a package is active (`stopped`), or what its
 * service was started with (`fixed`). */
export type Standing = "current" | "behind" | "other" | "idle" | "stopped" | "fixed";

export function standingOf(packages: PackagesBody, project: ProjectBody): Standing {
  if (packages.fixed) return "fixed";
  const running = packages.running;
  if (running === null) return packages.problem === null ? "idle" : "stopped";
  if (running.projectId !== project.id) return "other";
  return running.revision === project.revision ? "current" : "behind";
}

/** The package kept to be activated that is this project as it is now, when the board does
 * not run it already. */
export function readyOf(packages: PackagesBody, project: ProjectBody): PackageBody | null {
  const staged = packages.staged;
  if (packages.fixed || staged === null) return null;
  if (staged.projectId !== project.id || staged.revision !== project.revision) return null;
  return staged.hash === packages.running?.hash ? null : staged;
}
