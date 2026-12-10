import { describe, expect, it } from "vitest";

import type { PackageBody, PackagesBody } from "@/api/types";
import { readyOf, standingOf } from "@/deploy";
import { project, PROJECT_ID } from "@/testing/project";

const kept = (over: Partial<PackageBody> = {}): PackageBody => ({
  hash: "sha256:aaaa",
  project: "Shop window",
  storedAt: null,
  projectId: PROJECT_ID,
  revision: "sha256:one",
  ...over,
});
const packages = (over: Partial<PackagesBody> = {}): PackagesBody => ({
  running: null,
  active: null,
  previous: null,
  staged: null,
  problem: null,
  fixed: false,
  ...over,
});

describe("how a project stands on the board", () => {
  it("is what the board runs, told against the project as it is now", () => {
    const shop = project();

    expect(standingOf(packages(), shop)).toBe("idle");
    expect(standingOf(packages({ running: kept() }), shop)).toBe("current");
    expect(standingOf(packages({ running: kept({ revision: "sha256:zero" }) }), shop)).toBe("behind");
    expect(standingOf(packages({ running: kept({ projectId: "another" }) }), shop)).toBe("other");
  });

  it("is behind for a package given from outside, which says no revision", () => {
    expect(standingOf(packages({ running: kept({ revision: null }) }), project())).toBe("behind");
  });

  it("says a board that runs nothing though a package is active, and one that takes none", () => {
    const problem = { code: "package.invalid", params: {} };

    expect(standingOf(packages({ active: kept(), problem }), project())).toBe("stopped");
    expect(standingOf(packages({ running: kept(), fixed: true }), project())).toBe("fixed");
  });
});

describe("the package ready to be activated", () => {
  it("is the staged one when it is this project as it is now", () => {
    const staged = kept({ hash: "sha256:bbbb" });

    expect(readyOf(packages({ staged }), project())).toEqual(staged);
    expect(readyOf(packages({ staged, running: kept({ revision: "sha256:zero" }) }), project())).toEqual(staged);
    expect(readyOf(packages(), project())).toBeNull();
  });

  it("is none for another project, another revision or one given from outside", () => {
    const shop = project();

    expect(readyOf(packages({ staged: kept({ projectId: "another" }) }), shop)).toBeNull();
    expect(readyOf(packages({ staged: kept({ revision: "sha256:zero" }) }), shop)).toBeNull();
    expect(readyOf(packages({ staged: kept({ revision: null }) }), shop)).toBeNull();
  });

  it("is none when the board runs it already: built again, the package came out the same", () => {
    expect(readyOf(packages({ staged: kept(), running: kept(), active: kept() }), project())).toBeNull();
  });

  it("is the active one that does not run, to be tried again", () => {
    const problem = { code: "hal.chip_not_found", params: {} };

    expect(readyOf(packages({ staged: kept(), active: kept(), problem }), project())).toEqual(kept());
  });
});
