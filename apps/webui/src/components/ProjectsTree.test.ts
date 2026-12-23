import { enableAutoUnmount, flushPromises, mount } from "@vue/test-utils";
import { afterEach, expect, test, vi } from "vitest";

import en from "@i18n/en.json";

import type { KeptProject } from "@/api/types";
import ProjectsTree from "@/components/ProjectsTree.vue";
import { Catalog, useCatalog } from "@/i18n";
import { createAppRouter } from "@/router";
import { session } from "@/session";
import { board, json, state } from "@/testing/board";

const SHOP: KeptProject = { id: "p1", name: "Shop window", revision: "sha256:one", changedAt: null };
const NAMELESS: KeptProject = { id: "p2", name: null, revision: "sha256:two", changedAt: null };

enableAutoUnmount(afterEach);
afterEach(() => vi.unstubAllGlobals());

async function treeAt(path: string, ...kept: KeptProject[]) {
  let projects = kept;
  const asked = board(state(), () => json({ projects }));
  const router = createAppRouter();
  await router.push(path);
  const view = mount(ProjectsTree, { global: { plugins: [router] } });
  await flushPromises();
  return { view, asked, router, keep: (...now: KeptProject[]) => (projects = now) };
}

test("the projects of the board, each a link to it, the one open marked", async () => {
  const { view, asked } = await treeAt("/projects/p1", SHOP, NAMELESS);

  expect(asked.filter((each) => each.path === "/api/projects")).toHaveLength(1);
  const links = view.findAll("a");
  expect(links.map((link) => [link.text(), link.attributes("href"), link.attributes("aria-current")])).toEqual([
    ["Shop window", "#/projects/p1", "page"],
    ["A project with no name", "#/projects/p2", undefined],
  ]);
});

test("on a screen that is no project, none is marked", async () => {
  const { view } = await treeAt("/", SHOP);
  expect(view.get("a").attributes("aria-current")).toBeUndefined();
});

test("a board that keeps none says so", async () => {
  const { view } = await treeAt("/");
  expect(view.text()).toContain("The board keeps no project yet.");
});

test("asked again when the board says its projects changed, and not for a state that says the same", async () => {
  const { view, asked, keep } = await treeAt("/", SHOP);
  const times = () => asked.filter((each) => each.path === "/api/projects").length;

  session.state = state({ projects: 0 });
  await flushPromises();
  expect(times()).toBe(1);

  keep(SHOP, NAMELESS);
  session.state = state({ projects: 1 });
  await flushPromises();
  expect(times()).toBe(2);
  expect(view.findAll("a")).toHaveLength(2);
});

test("a board that does not answer leaves the list as it was", async () => {
  const { view } = await treeAt("/", SHOP);
  vi.stubGlobal("fetch", async () => {
    throw new TypeError("unreachable");
  });
  session.state = state({ projects: 5 });
  await flushPromises();
  expect(view.findAll("a")).toHaveLength(1);
});

test("an answer that comes after a later one is dropped", async () => {
  const { view } = await treeAt("/", SHOP);
  const answers: ((kept: KeptProject[]) => void)[] = [];
  vi.stubGlobal(
    "fetch",
    () => new Promise<Response>((answer) => answers.push((kept) => answer(json({ projects: kept })))),
  );

  session.state = state({ projects: 2 });
  await flushPromises();
  session.state = state({ projects: 3 });
  await flushPromises();
  const [earlier, later] = answers;
  later?.([SHOP, NAMELESS]);
  await flushPromises();
  earlier?.([SHOP]);
  await flushPromises();

  expect(answers).toHaveLength(2);
  expect(view.findAll("a")).toHaveLength(2);
});

test("a board that has forgotten this device is said so", async () => {
  await treeAt("/", SHOP);
  vi.stubGlobal("fetch", async (input: RequestInfo | URL) =>
    String(input).endsWith("/api/pairing")
      ? json({ required: true, device: null })
      : json({ code: "pairing.required", params: {} }, 401),
  );

  session.state = state({ projects: 4 });
  await flushPromises();

  expect(session.refused).toBe("unpaired");
});

test("a board that answers with an error is not said to be asked still", async () => {
  useCatalog(new Catalog("en", en));
  Object.assign(session, { online: true, state: state() });
  vi.stubGlobal("fetch", async () => json({ code: "internal.error", params: {} }, 500));
  const router = createAppRouter();
  await router.push("/");
  const view = mount(ProjectsTree, { global: { plugins: [router] } });
  await flushPromises();

  expect(view.text()).not.toContain("Asking the board for its projects");
  expect(view.find("[role=alert]").exists()).toBe(true);
});
