import { enableAutoUnmount, flushPromises, mount } from "@vue/test-utils";
import { afterEach, expect, test, vi } from "vitest";

import App from "@/App.vue";
import { createAppRouter } from "@/router";
import { board, json, state } from "@/testing/board";

enableAutoUnmount(afterEach);
afterEach(() => {
  vi.unstubAllGlobals();
  document.documentElement.classList.remove("studio");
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
