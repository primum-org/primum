import { enableAutoUnmount, flushPromises, mount } from "@vue/test-utils";
import { afterEach, expect, test, vi } from "vitest";

import type { PackageBody, PackagesBody } from "@/api/types";
import DeployPanel from "@/components/DeployPanel.vue";
import { session } from "@/session";
import { board, json, state } from "@/testing/board";
import { issue, project, PROJECT_ID } from "@/testing/project";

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
const OLD = kept({ hash: "sha256:0000", revision: "sha256:zero" });
const BUILD = `/api/projects/${PROJECT_ID}/package`;

// A board whose answers to the requests the test gives, in order.
function boardWith(...answers: Response[]) {
  return board(state(), () => answers.shift() ?? json(packages()));
}
const show = (shop = project()) => mount(DeployPanel, { props: { project: shop } });
const press = async (view: ReturnType<typeof show>): Promise<void> => {
  await view.get("button").trigger("click");
  await flushPromises();
};

// A panel left mounted would go on asking for the packages in the tests after it.
enableAutoUnmount(afterEach);
afterEach(() => {
  vi.unstubAllGlobals();
});

test("a board that runs nothing says so, and the project can be prepared", async () => {
  const asked = boardWith(json(packages()));
  const view = show();
  await flushPromises();

  expect(asked).toEqual([{ method: "GET", path: "/api/package", body: undefined }]);
  expect(view.text()).toContain("The board runs nothing.");
  expect(view.get("button").text()).toBe("Prepare");
});

test("what the board runs is told against the project: as it is, as it was, or another", async () => {
  const texts: string[] = [];
  for (const running of [kept(), OLD, kept({ projectId: "another", project: "Evening lights" })]) {
    boardWith(json(packages({ running, active: running })));
    const view = show();
    await flushPromises();
    texts.push(view.get(".panel p").text());
    view.unmount();
  }

  expect(texts).toEqual([
    "The board runs this project as it is now.",
    "The board runs this project as it was before the last changes.",
    "The board runs another project: Evening lights.",
  ]);
});

test("a project the board runs as it is has nothing to prepare", async () => {
  boardWith(json(packages({ running: kept(), active: kept() })));
  const view = show();
  await flushPromises();

  expect(view.find("button").exists()).toBe(false);
});

test("preparing asks the board for the package of the revision shown, and nothing runs yet", async () => {
  const asked = boardWith(json(packages({ running: OLD, active: OLD })), json(packages({ running: OLD, active: OLD, staged: kept() })));
  const view = show();
  await flushPromises();
  await press(view);

  expect(asked[1]).toEqual({ method: "POST", path: BUILD, body: { revision: "sha256:one" } });
  expect(view.text()).toContain("The board runs this project as it was before the last changes.");
  expect(view.text()).toContain("It is ready with the last changes.");
});

test("activating says first what stops, beside its button, and asks for the package prepared", async () => {
  const after = packages({ running: kept(), active: kept(), previous: OLD });
  const asked = boardWith(json(packages({ running: OLD, active: OLD, staged: kept() })), json(after));
  const view = show();
  await flushPromises();

  expect(view.text()).toContain("every output will go to its safe state");
  expect(view.get("button").text()).toBe("Activate Shop window");
  await press(view);

  expect(asked[1]).toEqual({ method: "POST", path: "/api/package/activate", body: { hash: "sha256:aaaa" } });
  expect(view.get("[role=status]").text()).toBe("The board now runs this project as it is.");
  expect(view.find("button").exists()).toBe(false);
});

test("prepared again with nothing that changes the package, the board runs it already", async () => {
  const same = kept({ revision: "sha256:one" });
  const before = kept({ revision: "sha256:zero" });
  boardWith(json(packages({ running: before, active: before })), json(packages({ running: same, active: same, staged: same })));
  const view = show();
  await flushPromises();
  await press(view);

  expect(view.text()).toContain("The board runs this project as it is now.");
  expect(view.find("button").exists()).toBe(false);
});

test("a project with errors is not prepared, and says why", async () => {
  const asked = boardWith(json(packages()));
  const view = show(project({ valid: false, problems: [issue()] }));
  await flushPromises();

  expect(view.get("button").attributes("disabled")).toBeDefined();
  expect(view.text()).toContain("It cannot be prepared until its problems are fixed.");
  expect(asked).toHaveLength(1);
});

test("a project the board refuses to build says what the board says, with its problems", async () => {
  const refusal = { code: "project.build_refused", params: {}, issues: [issue({ code: "package.no_board", params: {}, path: "project.json" })] };
  boardWith(json(packages()), json(refusal, 422));
  const view = show();
  await flushPromises();
  await press(view);

  expect(view.get("[role=alert]").text()).toContain("The project cannot be prepared for the board.");
  expect(view.get(".issues").text()).toContain("The project has no board");
  expect(view.emitted("stale")).toBeUndefined();
});

test("a project that changed meanwhile is not prepared, and is asked for again", async () => {
  boardWith(json(packages()), json({ code: "project.revision_stale", params: { revision: "sha256:two" } }, 409));
  const view = show();
  await flushPromises();
  await press(view);

  expect(view.emitted("stale")).toHaveLength(1);
});

test("nothing is activated in panic, nor asked for out of reach", async () => {
  boardWith(json(packages({ staged: kept() })));
  session.state = state({ panic: true });
  const view = show();
  await flushPromises();

  expect(view.get("button").attributes("disabled")).toBeDefined();
  expect(view.text()).toContain("A project can be activated once panic is released.");

  session.state = state();
  session.online = false;
  await flushPromises();
  expect(view.get("button").attributes("disabled")).toBeDefined();
});

test("a board that runs what its service was started with takes no project", async () => {
  boardWith(json(packages({ fixed: true })));
  const view = show();
  await flushPromises();

  expect(view.find("button").exists()).toBe(false);
  expect(view.text()).toContain("it cannot be changed from here");
});

test("a project changed while it is shown is told again against what the board runs", async () => {
  const runs = packages({ running: kept(), active: kept() });
  const asked = boardWith(json(runs), json(runs));
  const view = show();
  await flushPromises();
  await view.setProps({ project: project({ revision: "sha256:two" }) });
  await flushPromises();

  expect(asked.map((each) => each.path)).toEqual(["/api/package", "/api/package"]);
  expect(view.text()).toContain("The board runs this project as it was before the last changes.");
});
