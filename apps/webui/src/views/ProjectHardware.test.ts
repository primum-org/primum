// The Hardware part of a project's page: boards and elements made, changed and deleted.

import { enableAutoUnmount, flushPromises, mount, RouterLinkStub, type DOMWrapper } from "@vue/test-utils";
import { afterEach, expect, test, vi } from "vitest";

import { known } from "@/known";
import { board, json, state } from "@/testing/board";
import { hardwareFile, KNOWN, led, LED, MAIN_BOARD, mainBoard, sensor, SENSOR } from "@/testing/hardware";
import { file, manifest, project, PROJECT_ID } from "@/testing/project";
import ProjectView from "@/views/ProjectView.vue";

type Files = Parameters<typeof project>[0];
const having = (hardware = hardwareFile(), over: Files = {}, others: ReturnType<typeof file>[] = []) =>
  project({ files: [file("project.json", manifest()), hardware, ...others], ...over });

// A board that answers the project, then what it knows, then the answers the test gives.
function boardWith(first: ReturnType<typeof project>, ...answers: Response[]) {
  const queue = [json(first), json(KNOWN), ...answers];
  return board(state(), () => queue.shift() ?? json(first));
}

async function show() {
  const view = mount(ProjectView, { props: { id: PROJECT_ID, part: "hardware" }, global: { stubs: { RouterLink: RouterLinkStub } } });
  await flushPromises();
  return view;
}
type View = Awaited<ReturnType<typeof show>>;

const fold = (view: View, name: string): DOMWrapper<Element> => {
  const found = view.findAll(".fold").find((each) => each.get("summary").text().startsWith(name));
  if (found === undefined) throw new Error(`no row ${name}`);
  return found;
};
// A field of a form, by what its label says.
const labelled = (form: DOMWrapper<Element>, label: string): DOMWrapper<Element> => {
  const found = form.findAll("label").find((each) => each.get("span").text() === label);
  if (found === undefined) throw new Error(`no field ${label}`);
  return found;
};
const choices = (form: DOMWrapper<Element>, label: string): string[] =>
  labelled(form, label).findAll("option").map((each) => each.text());
const save = async (form: DOMWrapper<Element>): Promise<void> => {
  await form.get("form").trigger("submit");
  await flushPromises();
};
const press = async (within: DOMWrapper<Element>, word: string): Promise<void> => {
  const button = within.findAll("button").find((each) => each.text() === word);
  if (button === undefined) throw new Error(`no button ${word}`);
  await button.trigger("click");
  await flushPromises();
};
const submit = (form: DOMWrapper<Element>) => form.get("button[type=submit]");
const operations = (asked: { method: string; body: unknown }[]): unknown[] =>
  asked.filter((each) => each.method === "POST").map((each) => (each.body as { operation: unknown }).operation);
const UUID = /^[0-9a-f-]{36}$/;

enableAutoUnmount(afterEach);
afterEach(() => {
  vi.unstubAllGlobals();
  known.value = null;
});

test("a file of hardware is a section with its boards, its elements and a form to make each", async () => {
  boardWith(having());
  const view = await show();

  const section = view.findAll("section").find((each) => each.find(".file-heading").exists() && each.get("h2").text() === "shop.hw");

  expect(section?.findAll("h3").map((each) => each.text())).toEqual(["Boards", "Elements"]);
  expect(section?.findAll(".fold summary").map((each) => each.text())).toEqual([
    "Main boardRaspberry Pi 4 Model B",
    "New board",
    "Window LEDLevel output (dimmable LED)GPIO 18, pin 12 of the header",
    "SensorOn/off input (button, sensor)GPIO 22, pin 15 of the header",
    "New element",
  ]);
});

test("a new board has a name and one of the models the board knows", async () => {
  const asked = boardWith(having());
  const view = await show();
  const form = fold(view, "New board");

  expect(choices(form, "Model")).toEqual(["Choose a model", "Raspberry Pi 4 Model B"]);
  await labelled(form, "Name").get("input").setValue("Pi by the door");
  expect(submit(form).attributes("disabled")).toBeDefined();
  await labelled(form, "Model").get("select").setValue("rpi4b");
  await save(form);

  expect(operations(asked)).toEqual([{ op: "create_board", file: "h1", id: expect.stringMatching(UUID), name: "Pi by the door", model: "rpi4b" }]);
  expect(form.get("[role=status]").text()).toBe("Saved in the project.");
});

test("a board is renamed; a model this version does not know stays as the file writes it", async () => {
  const asked = boardWith(having(hardwareFile([mainBoard({ model: "rpi9" })], [])));
  const view = await show();
  const form = fold(view, "Main board");

  expect(form.get("summary").text()).toBe("Main boardrpi9");
  expect(choices(form, "Model")).toEqual(["rpi9", "Raspberry Pi 4 Model B"]);
  await labelled(form, "Name").get("input").setValue("Old Pi");
  await save(form);

  expect(operations(asked)).toEqual([{ op: "set_board", board: MAIN_BOARD, name: "Old Pi" }]);
});

test("deleting a board is asked for twice, saying which elements are wired to it", async () => {
  const asked = boardWith(having());
  const view = await show();
  const form = fold(view, "Main board");

  await press(form, "Delete");
  expect(form.text()).toContain("These elements are wired to it, and would be left with no board:");
  expect(form.findAll(".paths li").map((each) => each.text())).toEqual(["Window LED", "Sensor"]);
  await press(form, "Delete Main board");

  expect(operations(asked)).toEqual([{ op: "delete_board", board: MAIN_BOARD }]);
});

test("a new input needs a board, a pin and the option its driver needs, and says who else uses the pin", async () => {
  const asked = boardWith(having());
  const view = await show();
  const form = fold(view, "New element");

  expect(choices(form, "Type")).toEqual(["On/off output (relay, LED)", "On/off input (button, sensor)", "Level output (dimmable LED)"]);
  await labelled(form, "Name").get("input").setValue("Door");
  await labelled(form, "Type").get("select").setValue("digital_input");
  expect(form.text()).toContain("Choose a board to see its pins.");
  await labelled(form, "Board it is wired to").get("select").setValue(MAIN_BOARD);

  const pins = choices(form, "Pin");
  expect(pins).toHaveLength(29);
  expect(pins.slice(0, 4)).toEqual(["Choose a pin", "GPIO 0, pin 27 of the header · reserved", "GPIO 1, pin 28 of the header · reserved", "GPIO 2, pin 3 of the header · i2c1"]);
  expect(pins).toContain("GPIO 17, pin 11 of the header");
  expect(pins).toContain("GPIO 22, pin 15 of the header · in use");

  await labelled(form, "Pin").get("select").setValue(22);
  expect(labelled(form, "Pin").text()).toContain("Already used by: Sensor.");
  expect(choices(form, "pull")).toEqual(["Choose one", "up", "down", "none"]);
  // Nothing is chosen yet, and the list says so with its first word.
  expect(labelled(form, "pull").get<HTMLSelectElement>("select").element.selectedIndex).toBe(0);
  expect(labelled(form, "debounceMs").text()).toContain("Between 0 and 10000. Left empty, it is 20.");
  expect(submit(form).attributes("disabled")).toBeDefined();

  await labelled(form, "pull").get("select").setValue("up");
  await save(form);

  expect(operations(asked)).toEqual([
    { op: "create_element", file: "h1", id: expect.stringMatching(UUID), name: "Door", board: MAIN_BOARD, type: "digital_input", pin: 22, config: [{ name: "pull", value: "up" }] },
  ]);
  // Ready for another of the same type on the same board.
  expect(labelled(form, "Name").get<HTMLInputElement>("input").element.value).toBe("");
  expect(labelled(form, "Type").get<HTMLSelectElement>("select").element.value).toBe("digital_input");
  expect(labelled(form, "Board it is wired to").get<HTMLSelectElement>("select").element.value).toBe(MAIN_BOARD);
});

test("a pin the board keeps for something, or that is a signal of a bus, says so when chosen", async () => {
  boardWith(having());
  const view = await show();
  const form = fold(view, "New element");
  await labelled(form, "Board it is wired to").get("select").setValue(MAIN_BOARD);

  await labelled(form, "Pin").get("select").setValue(0);
  expect(labelled(form, "Pin").text()).toContain("The board keeps this pin for the memory of an add-on board (HAT).");
  await labelled(form, "Pin").get("select").setValue(2);
  expect(labelled(form, "Pin").text()).toContain("This pin is also a signal of the bus i2c1");
  await labelled(form, "Pin").get("select").setValue(17);
  expect(labelled(form, "Pin").findAll("span")).toHaveLength(1);
});

test("a level output is offered only the pins with PWM, has no switch for its wiring, and its limits are the board's", async () => {
  boardWith(having());
  const view = await show();
  const form = fold(view, "New element");
  await labelled(form, "Board it is wired to").get("select").setValue(MAIN_BOARD);
  expect(form.find(".switch").exists()).toBe(true);

  await labelled(form, "Type").get("select").setValue("pwm_output");

  expect(choices(form, "Pin")).toEqual([
    "Choose a pin",
    "GPIO 12, pin 32 of the header · PWM channel in use",
    "GPIO 13, pin 33 of the header",
    "GPIO 18, pin 12 of the header · in use",
    "GPIO 19, pin 35 of the header",
  ]);
  expect(form.find(".switch").exists()).toBe(false);
  expect(labelled(form, "frequencyHz").text()).toContain("Between 1 and 100000. Left empty, it is 1000.");
});

test("an element changed sends one operation with what differs, its options whole", async () => {
  const asked = boardWith(having());
  const view = await show();
  const form = fold(view, "Sensor");

  expect(form.get("summary").text()).toBe("SensorOn/off input (button, sensor)GPIO 22, pin 15 of the header");
  expect(submit(form).attributes("disabled")).toBeDefined();
  await labelled(form, "Pin").get("select").setValue(23);
  await labelled(form, "debounceMs").get("input").setValue("100");
  await form.get(".switch").trigger("click");
  await save(form);

  expect(operations(asked)).toEqual([
    { op: "set_element", element: SENSOR, pin: 23, activeLow: true, config: [{ name: "pull", value: "none" }, { name: "debounceMs", value: 100 }] },
  ]);
});

test("an option emptied goes back to its driver's own value: the configuration is taken away", async () => {
  const asked = boardWith(having());
  const view = await show();
  const form = fold(view, "Window LED");

  expect(labelled(form, "frequencyHz").get<HTMLInputElement>("input").element.value).toBe("500");
  await labelled(form, "frequencyHz").get("input").setValue("");
  await save(form);

  expect(operations(asked)).toEqual([{ op: "set_element", element: LED, clear: ["config"] }]);
});

test("a type that is another starts its options again, and keeps a pin the new type is not offered in sight", async () => {
  const asked = boardWith(having());
  const view = await show();
  const form = fold(view, "Sensor");

  await labelled(form, "Type").get("select").setValue("pwm_output");

  expect(labelled(form, "Type").text()).toContain("With another type its options start again.");
  expect(choices(form, "Pin")[1]).toBe("GPIO 22 · not one this board offers for this type");
  expect(form.findAll("label").map((each) => each.get("span").text())).toEqual(["Name", "Type", "Board it is wired to", "Pin", "frequencyHz"]);
  await labelled(form, "Pin").get("select").setValue(12);
  await save(form);

  expect(operations(asked)).toEqual([{ op: "set_element", element: SENSOR, type: "pwm_output", pin: 12, clear: ["config"] }]);
});

test("an input made of another type cannot be saved until the option the new driver needs is given", async () => {
  boardWith(having());
  const view = await show();
  const form = fold(view, "Window LED");

  await labelled(form, "Type").get("select").setValue("digital_input");
  expect(submit(form).attributes("disabled")).toBeDefined();
  await labelled(form, "pull").get("select").setValue("down");
  expect(submit(form).attributes("disabled")).toBeUndefined();
});

test("a level output says who has the other pin of its PWM channel, in the list and once chosen", async () => {
  const asked = boardWith(having());
  const view = await show();
  const form = fold(view, "New element");
  await labelled(form, "Name").get("input").setValue("Lamp");
  await labelled(form, "Board it is wired to").get("select").setValue(MAIN_BOARD);
  await labelled(form, "Type").get("select").setValue("pwm_output");

  expect(choices(form, "Pin")).toContain("GPIO 12, pin 32 of the header · PWM channel in use");
  await labelled(form, "Pin").get("select").setValue(13);
  expect(labelled(form, "Pin").findAll("span")).toHaveLength(1);
  await labelled(form, "Pin").get("select").setValue(12);
  expect(labelled(form, "Pin").text()).toContain("Shares its PWM channel with: Window LED.");
  // Said, not refused.
  await save(form);
  expect(operations(asked)).toEqual([
    { op: "create_element", file: "h1", id: expect.stringMatching(UUID), name: "Lamp", board: MAIN_BOARD, type: "pwm_output", pin: 12 },
  ]);
});

test("an input whose file lacks the option its driver needs is renamed all the same, and says what it lacks", async () => {
  const asked = boardWith(having(hardwareFile([mainBoard()], [sensor({ config: undefined })])));
  const view = await show();
  const form = fold(view, "Sensor");

  expect(labelled(form, "pull").text()).toContain("This type needs it.");
  expect(submit(form).attributes("disabled")).toBeDefined();
  await labelled(form, "Name").get("input").setValue("Door");
  expect(submit(form).attributes("disabled")).toBeUndefined();
  await save(form);

  expect(operations(asked)).toEqual([{ op: "set_element", element: SENSOR, name: "Door" }]);
});

test("an option the file wrote by hand is shown as it is: a choice no list offers, a number given as text", async () => {
  const asked = boardWith(
    having(hardwareFile([mainBoard()], [sensor({ config: [{ name: "pull", value: "sideways" }] }), led({ config: [{ name: "frequencyHz", value: "1000" }] })])),
  );
  const view = await show();
  const input = fold(view, "Sensor");
  const output = fold(view, "Window LED");

  expect(choices(input, "pull")).toEqual(["Choose one", "sideways · not one this type offers", "up", "down", "none"]);
  expect(labelled(input, "pull").get<HTMLSelectElement>("select").element.selectedIndex).toBe(1);
  expect(labelled(input, "pull").text()).not.toContain("This type needs it.");
  expect(labelled(output, "frequencyHz").text()).toContain("The file gives it as text, not as a number.");
  await labelled(output, "Name").get("input").setValue("Lamp");
  await save(output);

  expect(operations(asked)).toEqual([{ op: "set_element", element: LED, name: "Lamp" }]);
});

test("an I2C device is shown, renamed and deleted, and not rewired from here", async () => {
  const device = { id: "e7", name: "Thermometer", board: MAIN_BOARD, type: "i2c_device", bus: "i2c1", address: 118 };
  const asked = boardWith(having(hardwareFile([mainBoard()], [device])));
  const view = await show();
  const form = fold(view, "Thermometer");

  expect(form.get("summary").text()).toBe("ThermometerI2C device");
  expect(form.text()).toContain("cannot be changed from here yet");
  expect(form.findAll("label").map((each) => each.get("span").text())).toEqual(["Name", "Board it is wired to"]);
  await labelled(form, "Name").get("input").setValue("Outside");
  await save(form);
  await press(form, "Delete");
  await press(form, "Delete Thermometer");

  expect(operations(asked)).toEqual([{ op: "set_element", element: "e7", name: "Outside" }, { op: "delete_element", element: "e7" }]);
});

test("an element on a board of a model this version does not know takes its pin as a number", async () => {
  const asked = boardWith(having(hardwareFile([mainBoard({ model: "rpi9" })], [sensor()])));
  const view = await show();
  const form = fold(view, "Sensor");

  expect(form.get("summary").text()).toBe("SensorOn/off input (button, sensor)GPIO 22");
  expect(labelled(form, "GPIO number").text()).toContain("This version knows no board of that model");
  await labelled(form, "GPIO number").get("input").setValue("5");
  await save(form);

  expect(operations(asked)).toEqual([{ op: "set_element", element: SENSOR, pin: 5 }]);
});

test("an element is wired to a board of another file by choosing it", async () => {
  const second = file("garden/garden.hw", { id: "h2", boards: [{ id: "b2", name: "Garden Pi", model: "rpi4b" }], elements: [{ id: "e5", name: "Pump", board: "b2", type: "digital_output", pin: 22 }] });
  const asked = boardWith(having(hardwareFile(), {}, [second]));
  const view = await show();
  const form = fold(view, "Sensor");

  expect(choices(form, "Board it is wired to")).toEqual(["Choose a board", "Main board", "Garden Pi"]);
  await labelled(form, "Board it is wired to").get("select").setValue("b2");
  // The pins say who uses them on the board chosen, not on the one it was on.
  expect(labelled(form, "Pin").text()).toContain("Already used by: Pump.");
  await save(form);

  expect(operations(asked)).toEqual([{ op: "set_element", element: SENSOR, board: "b2" }]);
});

test("deleting an element is asked for twice, saying which files seem to use it", async () => {
  const fade = file("scenes/fade.sec", { id: "s1", tracks: [{ element: LED }] });
  const asked = boardWith(having(hardwareFile(), {}, [fade]));
  const view = await show();
  const form = fold(view, "Window LED");

  await press(form, "Delete");
  expect(form.text()).toContain("These files seem to use it");
  expect(form.findAll(".paths li").map((each) => each.text())).toEqual(["scenes/fade.sec"]);
  await press(form, "Delete Window LED");

  expect(operations(asked)).toEqual([{ op: "delete_element", element: LED }]);
});

test("an element deleted leaves the next one as it was: its pin, its options, nothing to save, and closed", async () => {
  boardWith(having(), json(having(hardwareFile([mainBoard()], [sensor()]), { revision: "sha256:two" })));
  const view = await show();
  const first = fold(view, "Window LED");
  (first.element as HTMLDetailsElement).open = true;

  await press(first, "Delete");
  await press(first, "Delete Window LED");
  const next = fold(view, "Sensor");

  expect(labelled(next, "Type").get<HTMLSelectElement>("select").element.value).toBe("digital_input");
  expect(labelled(next, "Pin").get<HTMLSelectElement>("select").element.value).toBe("22");
  expect(labelled(next, "pull").get<HTMLSelectElement>("select").element.value).toBe("none");
  expect(submit(next).attributes("disabled")).toBeDefined();
  expect((next.element as HTMLDetailsElement).open).toBe(false);
});

test("a file of hardware whose id cannot be read shows what it holds and takes nothing new", async () => {
  boardWith(having(hardwareFile([mainBoard()], [sensor()], 7)));
  const view = await show();

  expect(fold(view, "Sensor").exists()).toBe(true);
  expect(view.text()).not.toContain("New element");
  expect(view.text()).toContain("its id cannot be read");
});
