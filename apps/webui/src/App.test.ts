import { enableAutoUnmount, flushPromises, mount } from "@vue/test-utils";
import { afterEach, expect, test, vi } from "vitest";

import App from "@/App.vue";
import { openProjects, shownProject } from "@/openProjects";
import { createAppRouter } from "@/router";
import { board, json, state } from "@/testing/board";
import { issue, project, PROJECT_ID } from "@/testing/project";

enableAutoUnmount(afterEach);
afterEach(() => {
  vi.unstubAllGlobals();
  document.documentElement.classList.remove("studio");
  openProjects.splice(0);
  shownProject.value = null;
});

async function app() {
  const asked = board(state(), () => json({ ...state(), projects: [] }));
  const router = createAppRouter();
  await router.push("/");
  const view = mount(App, { global: { plugins: [router] } });
  await flushPromises();
  return { view, asked };
}

test("in a browser the screens are at the bottom and the bar holds no panic button", async () => {
  const { view } = await app();

  expect(view.find(".bar .tabs").exists()).toBe(false);
  expect(view.find(".tabs").exists()).toBe(true);
  expect(view.find(".bar-panic").exists()).toBe(false);
  expect(view.find(".workbench-side").exists()).toBe(false);
  expect(document.documentElement.classList.contains("studio")).toBe(false);
});

test("in Studio the bar holds the screens and the panic button, and the side the boards and the projects", async () => {
  vi.stubGlobal("__TAURI__", { core: { invoke: async () => [] } });
  const { view, asked } = await app();

  expect(view.findAll(".bar .tab").map((tab) => tab.text())).toEqual(["Control", "Activity", "Projects", "Board"]);
  expect(view.findAll(".tabs")).toHaveLength(1);
  expect(view.find(".workbench-side #boards-heading").exists()).toBe(true);
  expect(view.find(".workbench-side #tree-heading").exists()).toBe(true);
  expect(document.documentElement.classList.contains("studio")).toBe(true);

  const described = view.get(".bar-panic").attributes("aria-describedby");
  expect(view.get(`#${described}`).text()).toBe("Turns every output off and stops accepting commands.");

  await view.get(".bar-panic").trigger("click");
  await flushPromises();
  expect(asked).toContainEqual({ method: "POST", path: "/api/panic", body: undefined });
});

const OTHER_ID = "0b1c2d3e-4f50-4a6b-8c7d-9e0f1a2b3c4d";

// Studio with a board that keeps two projects, the first with a problem.
async function studio(path: string) {
  vi.stubGlobal("__TAURI__", { core: { invoke: async () => [] } });
  const asked = board(state());
  vi.stubGlobal("fetch", async (url: URL, init: RequestInit = {}) => {
    asked.push({ method: init.method ?? "GET", path: url.pathname, body: undefined });
    if (url.pathname === `/api/projects/${PROJECT_ID}`) return json(project({ valid: false, problems: [issue()] }));
    if (url.pathname === `/api/projects/${OTHER_ID}`) return json(project({ id: OTHER_ID, name: "Stage" }));
    return json({ ...state(), projects: [] });
  });
  const router = createAppRouter();
  await router.push(path);
  const view = mount(App, { global: { plugins: [router], stubs: { DeployPanel: true } } });
  await flushPromises();
  const go = async (to: string) => {
    await router.push(to);
    await flushPromises();
  };
  return { view, router, go };
}

const tabs = (view: Awaited<ReturnType<typeof studio>>["view"]) =>
  view.findAll(".open-link").map((link) => [link.text(), link.attributes("href"), link.attributes("aria-current")]);

test("in a browser a project opens no tab and no panel is under the screens", async () => {
  const { view } = await app();
  expect(view.find(".open-tabs").exists()).toBe(false);
  expect(view.find(".work-panel").exists()).toBe(false);
});

test("in Studio a project looked at stays open in a tab, left at the part it was seen in", async () => {
  const { view, go } = await studio(`/projects/${PROJECT_ID}/variables`);
  await go(`/projects/${OTHER_ID}`);
  await go("/");

  expect(tabs(view)).toEqual([
    ["Shop window", `#/projects/${PROJECT_ID}/variables`, undefined],
    ["Stage", `#/projects/${OTHER_ID}`, undefined],
  ]);

  await go(`/projects/${PROJECT_ID}/variables`);
  expect(tabs(view).map(([, , current]) => current)).toEqual(["page", undefined]);
});

test("what is typed in an open project is still there after a look at another screen", async () => {
  const { view, go } = await studio(`/projects/${PROJECT_ID}`);
  await view.get("[aria-labelledby=project-heading] input").setValue("Typed and not saved");

  await go("/");
  expect(view.find("#project-name").exists()).toBe(false);
  await go(`/projects/${PROJECT_ID}`);

  const field = view.get("[aria-labelledby=project-heading] input").element as HTMLInputElement;
  expect(field.value).toBe("Typed and not saved");
});

test("closing the tab in sight shows the next project, and the last one the list of projects", async () => {
  const { view, router, go } = await studio(`/projects/${PROJECT_ID}`);
  await go(`/projects/${OTHER_ID}`);
  await go(`/projects/${PROJECT_ID}`);

  await view.get(".open-tab.shown .open-close").trigger("click");
  await flushPromises();
  expect(router.currentRoute.value.params.id).toBe(OTHER_ID);
  expect(tabs(view).map(([name]) => name)).toEqual(["Stage"]);

  await view.get(".open-tab.shown .open-close").trigger("click");
  await flushPromises();
  expect(router.currentRoute.value.name).toBe("projects");
  expect(view.find(".open-tabs").exists()).toBe(false);
});

test("a project closed and opened again starts anew", async () => {
  const { view, go } = await studio(`/projects/${PROJECT_ID}`);
  await view.get("[aria-labelledby=project-heading] input").setValue("Typed and not saved");
  await view.get(".open-tab.shown .open-close").trigger("click");
  await flushPromises();

  await go(`/projects/${PROJECT_ID}`);

  const field = view.get("[aria-labelledby=project-heading] input").element as HTMLInputElement;
  expect(field.value).toBe("Shop window");
});

test("the panel under the screens says the problems of the project in sight, and none on another screen", async () => {
  const { view, go } = await studio(`/projects/${PROJECT_ID}/variables`);
  const [problems] = view.findAll(".work-panel-tab");

  expect(problems?.text()).toBe("Problems: 1");
  expect(view.find(".work-panel-body").exists()).toBe(false);
  await problems?.trigger("click");
  expect(view.get(".work-panel-body .issue").text()).toContain("shop.vars");

  await go("/");
  expect(view.findAll(".work-panel-tab")[0]?.text()).toBe("Problems: 0");
  expect(view.get(".work-panel-body").text()).toBe("No project is in sight.");

  await view.findAll(".work-panel-tab")[0]?.trigger("click");
  expect(view.find(".work-panel-body").exists()).toBe(false);
});

test("the panel shows what the board did when asked for", async () => {
  vi.stubGlobal("WebSocket", class extends EventTarget { close() {} });
  const { view } = await studio("/");

  await view.findAll(".work-panel-tab")[1]?.trigger("click");

  expect(view.get(".work-panel-tab[aria-expanded=true]").text()).toBe("What the board did");
  expect(view.get(".work-panel-body").text()).toBe("Asking the board for what it did…");
});
