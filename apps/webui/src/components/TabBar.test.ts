import en from "@i18n/en.json";
import { mount } from "@vue/test-utils";
import { expect, test } from "vitest";

import TabBar from "@/components/TabBar.vue";
import { Catalog, useCatalog } from "@/i18n";
import { createAppRouter } from "@/router";
import { session } from "@/session";

async function tabsAt(path: string) {
  useCatalog(new Catalog("en", en));
  session.pairing = { required: false, device: null };
  const router = createAppRouter();
  await router.push(path);
  const view = mount(TabBar, { global: { plugins: [router] } });
  return view.findAll(".tab").map((tab) => [tab.text(), tab.attributes("aria-current")]);
}

test("the four screens, the one shown marked", async () => {
  expect(await tabsAt("/projects")).toEqual([
    ["Control", undefined],
    ["Activity", undefined],
    ["Projects", "page"],
    ["Board", undefined],
  ]);
});

test("a project that is open is under Projects", async () => {
  expect(await tabsAt("/projects/abc")).toContainEqual(["Projects", "page"]);
  expect(await tabsAt("/")).toContainEqual(["Projects", undefined]);
});
