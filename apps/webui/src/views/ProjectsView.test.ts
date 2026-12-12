import { enableAutoUnmount, flushPromises, mount, RouterLinkStub } from "@vue/test-utils";
import { afterEach, expect, test, vi } from "vitest";

import { MAX_PROJECT_BYTES } from "@/api/client";
import type { KeptProject } from "@/api/types";
import { mustPair, session } from "@/session";
import { board, json, state } from "@/testing/board";
import { issue, project, PROJECT_ID } from "@/testing/project";
import ProjectsView from "@/views/ProjectsView.vue";

const SHOP: KeptProject = { id: PROJECT_ID, name: "Shop window", revision: "sha256:one", changedAt: "2026-12-01T14:45:00+00:00" };
const NAMELESS: KeptProject = { id: "p2", name: null, revision: "sha256:two", changedAt: null };
const listed = (...projects: KeptProject[]) => json({ projects });

// A board whose answers to the requests the test gives, in order; then an empty list.
function boardWith(...answers: Response[]) {
  return board(state(), () => answers.shift() ?? listed());
}

const show = () => mount(ProjectsView, { global: { stubs: { RouterLink: RouterLinkStub } } });

// What a person does: choose a file in the picker the button opens.
async function choose(view: ReturnType<typeof show>, file: File): Promise<void> {
  const picker = view.get<HTMLInputElement>("input[type=file]");
  Object.defineProperty(picker.element, "files", { value: [file], configurable: true });
  await picker.trigger("change");
  await flushPromises();
}

const FILE = new File(["zip"], "shop.primum");

enableAutoUnmount(afterEach);
afterEach(() => vi.unstubAllGlobals());

test("the projects the board keeps, by name, each a link to it, with when it changed if known", async () => {
  const asked = boardWith(listed(SHOP, NAMELESS));
  const view = show();
  await flushPromises();

  expect(asked).toEqual([{ method: "GET", path: "/api/projects", body: undefined }]);
  const rows = view.findAll("li");
  expect(rows[0]?.text()).toContain("Shop window");
  expect(rows[0]?.text()).toContain("Changed");
  expect(rows[0]?.text()).toContain("2026");
  expect(rows[1]?.text()).toBe("A project with no name");
  expect(rows[0]?.getComponent(RouterLinkStub).props("to")).toEqual({ name: "project", params: { id: PROJECT_ID } });
});

test("a board that keeps none says so", async () => {
  boardWith(listed());
  const view = show();
  await flushPromises();

  expect(view.text()).toContain("The board keeps no project yet.");
});

test("the list is asked for again when the board says its projects changed", async () => {
  const asked = boardWith(listed(), listed(SHOP));
  const view = show();
  await flushPromises();

  session.state = state({ projects: 1 });
  await flushPromises();

  expect(asked).toHaveLength(2);
  expect(view.text()).toContain("Shop window");
});

test("the list is asked for again when the board is back: its count starts over with the service", async () => {
  const asked = boardWith(listed(), listed(SHOP));
  const view = show();
  await flushPromises();

  session.online = false;
  await flushPromises();
  session.online = true;
  await flushPromises();

  expect(asked).toHaveLength(2);
  expect(view.text()).toContain("Shop window");
});

test("a file is given to the board as it is, and the board is said to keep it", async () => {
  const sent: unknown[] = [];
  const asked = boardWith(listed(), json(project()), listed(SHOP));
  const view = show();
  await flushPromises();
  const fetched = fetch;
  vi.stubGlobal("fetch", (url: URL, init: RequestInit) => {
    sent.push(init.body);
    return fetched(url, init);
  });

  await choose(view, FILE);

  expect(asked[1]).toMatchObject({ method: "PUT", path: "/api/projects" });
  expect(sent[0]).toBe(FILE);
  expect(view.get("[role=status]").text()).toBe("The board now keeps Shop window.");
  expect(view.find("li").text()).toContain("Shop window");
});

test("a project the board already keeps is replaced only after saying so, naming its revision", async () => {
  const exists = json({ code: "project.exists", params: { id: PROJECT_ID, revision: "sha256:kept" } }, 409);
  const asked = boardWith(listed(SHOP), exists, listed(SHOP), json(project()), listed(SHOP));
  const view = show();
  await flushPromises();

  await choose(view, FILE);

  expect(view.get(".confirm").text()).toContain("The board already keeps Shop window.");
  expect(view.find("[role=alert]").exists()).toBe(false);
  expect(asked.filter((each) => each.method === "PUT")).toHaveLength(1);

  await view.get(".confirm button").trigger("click");
  await flushPromises();

  expect(asked[3]).toMatchObject({ method: "PUT", path: "/api/projects?replace=sha256%3Akept" });
  expect(view.find(".confirm").exists()).toBe(false);
  expect(view.get("[role=status]").text()).toBe("The board now keeps Shop window.");
});

test("replacing can be called off, and nothing is sent", async () => {
  const exists = json({ code: "project.exists", params: { id: PROJECT_ID, revision: "sha256:kept" } }, 409);
  const asked = boardWith(listed(SHOP), exists, listed(SHOP));
  const view = show();
  await flushPromises();
  await choose(view, FILE);

  await view.findAll(".confirm button")[1]?.trigger("click");

  expect(view.find(".confirm").exists()).toBe(false);
  expect(asked.filter((each) => each.method === "PUT")).toHaveLength(1);
});

test("a file the board does not take says why, with the problems of the file", async () => {
  const refusal = json(
    { code: "project.archive_refused", params: {}, issues: [issue({ code: "archive.unreadable", params: {}, path: null, pointer: null, fileId: null })] },
    422,
  );
  boardWith(listed(), refusal);
  const view = show();
  await flushPromises();

  await choose(view, FILE);

  expect(view.get("[role=alert]").text()).toContain("This file is not a project the board can keep.");
  expect(view.get(".issues").text()).toContain("it is damaged or it is not a .primum file");
});

test("a file larger than the board takes is not sent", async () => {
  const asked = boardWith(listed());
  const view = show();
  await flushPromises();
  const large = new File(["x"], "large.primum");
  Object.defineProperty(large, "size", { value: MAX_PROJECT_BYTES + 1 });

  await choose(view, large);

  expect(asked).toHaveLength(1);
  expect(view.get("[role=alert]").text()).toContain("The file is larger than a project can be.");
});

test("a device the board has forgotten is sent to pair again", async () => {
  boardWith(json({ code: "pairing.required", params: {} }, 401), json({ required: true, device: null }));
  show();
  await flushPromises();

  expect(mustPair()).toBe(true);
});

test("offline, no file can be given", async () => {
  boardWith(listed());
  const view = show();
  await flushPromises();

  session.online = false;
  await flushPromises();

  expect(view.get(".panel button.button").attributes("disabled")).toBeDefined();
});

test("a state that says nothing new of the projects asks for nothing: a show says several a second", async () => {
  const asked = boardWith(listed(SHOP));
  show();
  await flushPromises();

  for (let beat = 0; beat < 5; beat += 1) {
    session.state = state({ panic: beat % 2 === 0 });
    await flushPromises();
  }

  expect(asked).toHaveLength(1);
});

test("any file can be chosen: a phone knows no type for .primum and would grey it out", async () => {
  boardWith(listed());
  const view = show();
  await flushPromises();

  expect(view.get("input[type=file]").attributes("accept")).toBeUndefined();
});
