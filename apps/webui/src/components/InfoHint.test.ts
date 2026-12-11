import en from "@i18n/en.json";
import { enableAutoUnmount, mount } from "@vue/test-utils";
import { afterEach, beforeEach, expect, test } from "vitest";

import InfoHint from "@/components/InfoHint.vue";
import { Catalog, useCatalog } from "@/i18n";

enableAutoUnmount(afterEach);
beforeEach(() => useCatalog(new Catalog("en", en)));

const show = () =>
  mount(InfoHint, { props: { about: "Priority", text: "The higher number wins." }, attachTo: document.body });
const bubble = (view: ReturnType<typeof show>) => view.find("[role=tooltip]");

test("what explains a thing is out of sight until its icon is pressed, and is named for who does not see the icon", () => {
  const view = show();

  expect(bubble(view).exists()).toBe(false);
  expect(view.text()).toBe("");
  expect(view.get("button").attributes("aria-label")).toBe("About Priority");
  expect(view.get("button").attributes("aria-expanded")).toBe("false");
});

test("pressed, it says its text in a bubble the icon is described by; pressed again, it goes", async () => {
  const view = show();

  await view.get("button").trigger("click");
  expect(bubble(view).text()).toBe("The higher number wins.");
  expect(view.get("button").attributes("aria-describedby")).toBe(bubble(view).attributes("id"));
  expect(view.get("button").attributes("aria-expanded")).toBe("true");

  await view.get("button").trigger("click");
  expect(bubble(view).exists()).toBe(false);
});

test("pointed at, it is there while the pointer is", async () => {
  const view = show();

  await view.trigger("mouseenter");
  expect(bubble(view).exists()).toBe(true);
  await view.trigger("mouseleave");
  expect(bubble(view).exists()).toBe(false);
});

test("pressed open, it goes with Escape, with a press on it or elsewhere, and when the keyboard leaves it", async () => {
  const view = show();
  const open = async (): Promise<void> => {
    await view.get("button").trigger("click");
    expect(bubble(view).exists()).toBe(true);
  };

  await open();
  await view.get("button").trigger("keydown", { key: "Escape" });
  expect(bubble(view).exists()).toBe(false);

  await open();
  document.body.dispatchEvent(new Event("pointerdown", { bubbles: true }));
  await view.vm.$nextTick();
  expect(bubble(view).exists()).toBe(false);

  await open();
  await bubble(view).trigger("click");
  expect(bubble(view).exists()).toBe(false);

  await open();
  await view.get("button").trigger("blur");
  expect(bubble(view).exists()).toBe(false);
});

test("a press on the icon of a field's name does not go on to the field", async () => {
  const view = mount(
    { components: { InfoHint }, template: '<label><span>Name<InfoHint about="Name" text="Any text." /></span><input type="checkbox"></label>' },
    { attachTo: document.body },
  );

  view.get<HTMLButtonElement>("button").element.click();
  await view.vm.$nextTick();

  expect(view.get<HTMLInputElement>("input").element.checked).toBe(false);
  expect(view.find("[role=tooltip]").exists()).toBe(true);
});
