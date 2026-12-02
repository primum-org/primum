import { expect, test } from "vitest";

import {
  boardOperation,
  configOf,
  createBoard,
  createElement,
  draftOfBoard,
  draftOfElement,
  driverOf,
  elementOperation,
  hardwareFilesOf,
  holdersOf,
  isElementComplete,
  limitsOf,
  missingOptions,
  offeredTypes,
  pinChoices,
  plainElementOperation,
  profileOf,
  retypedElement,
  type ElementRead,
} from "@/hardware";
import { hardwareFile, KNOWN, led, LED, MAIN_BOARD, mainBoard, sensor, SENSOR } from "@/testing/hardware";
import { file, manifest, project } from "@/testing/project";

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/;
const reading = (elements: unknown[], boards: unknown[] = [mainBoard()]) => {
  const [read] = hardwareFilesOf(project({ files: [hardwareFile(boards, elements)] }));
  if (read === undefined) throw new Error("no .hw file");
  return read;
};
const element = (written: unknown): ElementRead => {
  const [read] = reading([written]).elements;
  if (read === undefined) throw new Error("the element does not read");
  return read;
};
const driver = (type: string) => {
  const found = driverOf(KNOWN, type);
  if (found === null) throw new Error(`no driver for ${type}`);
  return found;
};
const rpi = () => {
  const found = profileOf(KNOWN, "rpi4b");
  if (found === null) throw new Error("no profile");
  return found;
};

test("a .hw file is read with its id, its boards and its elements, each with its place", () => {
  const read = reading([led(), { name: "no id" }, "nothing", sensor({ pin: "x", activeLow: true, config: 7 })]);

  expect(read).toMatchObject({ path: "shop.hw", id: "h1" });
  expect(read.boards).toEqual([{ path: "shop.hw", pointer: "/boards/0", id: MAIN_BOARD, name: "Main board", model: "rpi4b" }]);
  expect(read.elements).toEqual([
    { path: "shop.hw", pointer: "/elements/0", id: LED, name: "Window LED", type: "pwm_output", board: MAIN_BOARD, pin: 18, activeLow: null, config: [{ name: "frequencyHz", value: 500 }] },
    // What is not what its format says is null, and the others keep their place.
    { path: "shop.hw", pointer: "/elements/3", id: SENSOR, name: "Sensor", type: "digital_input", board: MAIN_BOARD, pin: null, activeLow: true, config: null },
  ]);
  expect(hardwareFilesOf(project({ files: [file("a.hw", "{ not json")] }))).toEqual([{ path: "a.hw", id: null, boards: [], elements: [] }]);
});

test("the types offered are the ones wired to a pin that the board has a driver for", () => {
  expect(offeredTypes(KNOWN)).toEqual(["digital_output", "digital_input", "pwm_output"]);
  expect(offeredTypes({ ...KNOWN, drivers: KNOWN.drivers.filter((each) => each.elementType !== "pwm_output") })).toEqual(["digital_output", "digital_input"]);
  expect(offeredTypes(null)).toEqual([]);
});

test("the pins offered are the GPIOs of the board, with who uses each and what the board keeps it for", () => {
  const others = reading([led(), sensor(), sensor({ id: "e3", name: "Door", pin: 22 })]).elements;
  const pins = pinChoices(rpi(), "digital_output", others);
  const at = (gpio: number) => pins.find((pin) => pin.gpio === gpio);

  expect(pins.map((pin) => pin.gpio)).toEqual(Array.from({ length: 28 }, (_, gpio) => gpio));
  expect(at(17)).toEqual({ gpio: 17, physical: 11, takenBy: [], reserved: null, bus: null });
  expect(at(22)?.takenBy).toEqual(["Sensor", "Door"]);
  expect(at(0)?.reserved).toBe("hat_eeprom");
  expect(at(2)?.bus).toBe("i2c1");
});

test("a PWM output is offered only the pins with a PWM channel", () => {
  expect(pinChoices(rpi(), "pwm_output", []).map((pin) => pin.gpio)).toEqual([12, 13, 18, 19]);
});

test("the limits of an option are the manifest's, narrowed by the board's", () => {
  const [pull, debounce] = driver("digital_input").config;
  const [frequency] = driver("pwm_output").config;
  if (pull === undefined || debounce === undefined || frequency === undefined) throw new Error("the manifests changed");

  expect(limitsOf(debounce, "digital_input", rpi())).toEqual({ min: 0, max: 10000 });
  expect(limitsOf(frequency, "pwm_output", rpi())).toEqual({ min: 1, max: 100000 });
  expect(limitsOf(frequency, "pwm_output", null)).toEqual({ min: null, max: null });
  expect(limitsOf(pull, "digital_input", rpi())).toEqual({ min: null, max: null });
});

test("a new board names its file and brings an id made here; a board changed sends what differs", () => {
  const [board] = reading([]).boards;
  if (board === undefined) throw new Error("no board");

  expect(createBoard("h1", { name: " Second ", model: "rpi4b" })).toEqual({ op: "create_board", file: "h1", id: expect.stringMatching(UUID), name: "Second", model: "rpi4b" });
  expect(createBoard("h1", { name: "Second", model: "" })).toBeNull();
  expect(createBoard("h1", { name: " ", model: "rpi4b" })).toBeNull();
  expect(boardOperation(board, draftOfBoard(board))).toBeNull();
  expect(boardOperation(board, { name: "Pi by the door", model: "rpi4b" })).toEqual({ op: "set_board", board: MAIN_BOARD, name: "Pi by the door" });
  expect(boardOperation(board, { name: "", model: "rpi5" })).toEqual({ op: "set_board", board: MAIN_BOARD, model: "rpi5" });
});

test("a new input cannot be made without the option its driver needs, and is made with it", () => {
  const input = driver("digital_input");
  const draft = { ...draftOfElement(null, "digital_input"), name: "Button", board: MAIN_BOARD, pin: 22 as const };

  expect(missingOptions(draft, input)).toEqual(["pull"]);
  expect(isElementComplete(draft, input)).toBe(false);
  expect(createElement("h1", draft, input)).toBeNull();
  expect(createElement("h1", { ...draft, activeLow: true, options: { pull: "up", debounceMs: "" } }, input)).toEqual({
    op: "create_element",
    file: "h1",
    id: expect.stringMatching(UUID),
    name: "Button",
    board: MAIN_BOARD,
    type: "digital_input",
    pin: 22,
    activeLow: true,
    config: [{ name: "pull", value: "up" }],
  });
});

test("a new output with nothing to say of its options or its wiring says neither", () => {
  const draft = { ...draftOfElement(null, "digital_output"), name: "Relay", board: MAIN_BOARD, pin: 27 as const };

  expect(createElement("h1", draft, driver("digital_output"))).toEqual({
    op: "create_element",
    file: "h1",
    id: expect.stringMatching(UUID),
    name: "Relay",
    board: MAIN_BOARD,
    type: "digital_output",
    pin: 27,
  });
  // A PWM output is never wired the other way round, whatever the form held.
  const dimmer = { ...draft, type: "pwm_output", pin: 18 as const, activeLow: true };
  expect(createElement("h1", dimmer, driver("pwm_output"))).not.toHaveProperty("activeLow");
  expect(createElement("h1", { ...draft, pin: "" }, driver("digital_output"))).toBeNull();
});

test("an element changed sends only what differs, and its options whole", () => {
  const read = element(sensor());
  const input = driver("digital_input");
  const draft = draftOfElement(read);

  expect(elementOperation(read, draft, input)).toBeNull();
  expect(elementOperation(read, { ...draft, name: " Door ", pin: 23 }, input)).toEqual({ op: "set_element", element: SENSOR, name: "Door", pin: 23 });
  expect(elementOperation(read, { ...draft, activeLow: true }, input)).toEqual({ op: "set_element", element: SENSOR, activeLow: true });
  expect(elementOperation(read, { ...draft, options: { ...draft.options, debounceMs: 100 } }, input)).toEqual({
    op: "set_element",
    element: SENSOR,
    config: [{ name: "pull", value: "none" }, { name: "debounceMs", value: 100 }],
  });
});

test("options all left empty take the configuration away; ones the driver does not know are kept", () => {
  const read = element(led({ config: [{ name: "frequencyHz", value: 500 }, { name: "gamma", value: 2.2 }] }));
  const pwm = driver("pwm_output");
  const draft = draftOfElement(read);

  expect(elementOperation(read, { ...draft, options: { ...draft.options, frequencyHz: 200 } }, pwm)).toEqual({
    op: "set_element",
    element: LED,
    config: [{ name: "frequencyHz", value: 200 }, { name: "gamma", value: 2.2 }],
  });
  const plain = element(led());
  expect(elementOperation(plain, { ...draftOfElement(plain), options: { frequencyHz: "" } }, pwm)).toEqual({ op: "set_element", element: LED, clear: ["config"] });
  expect(configOf({ ...draft, options: { frequencyHz: "" } }, pwm)).toEqual([]);
});

test("a type that is another goes with the options of its driver, and a PWM output loses its activeLow", () => {
  const relay = element({ id: "e9", name: "Relay", board: MAIN_BOARD, type: "digital_output", pin: 18, activeLow: true });
  const draft = retypedElement(draftOfElement(relay), "pwm_output");

  expect(draft).toMatchObject({ type: "pwm_output", activeLow: false, options: {}, pin: 18 });
  expect(elementOperation(relay, draft, driver("pwm_output"))).toEqual({ op: "set_element", element: "e9", type: "pwm_output", clear: ["activeLow"] });

  const input = retypedElement(draftOfElement(element(led())), "digital_input");
  // The form sends nothing until the option the new driver needs is given.
  expect(isElementComplete(input, driver("digital_input"))).toBe(false);
  expect(elementOperation(element(led()), { ...input, options: { pull: "down" } }, driver("digital_input"))).toEqual({
    op: "set_element",
    element: LED,
    type: "digital_input",
    config: [{ name: "pull", value: "down" }],
  });
});

test("an element this screen does not rewire changes its name and its board, nothing else", () => {
  const device = element({ id: "e7", name: "Thermometer", board: MAIN_BOARD, type: "i2c_device", bus: "i2c1", address: 118 });
  const draft = draftOfElement(device);

  expect(plainElementOperation(device, draft)).toBeNull();
  expect(plainElementOperation(device, { ...draft, name: "Outside", board: "b2", pin: 4, activeLow: true })).toEqual({ op: "set_element", element: "e7", name: "Outside", board: "b2" });
  // Its board alone is a change: `board` names what `set_board` changes, not this.
  expect(plainElementOperation(device, { ...draft, board: "b2" })).toEqual({ op: "set_element", element: "e7", board: "b2" });
  expect(elementOperation(element(sensor()), { ...draftOfElement(element(sensor())), board: "b2" }, driver("digital_input"))).toEqual({ op: "set_element", element: SENSOR, board: "b2" });
});

test("who seems to use an element: the files that hold its id, not its own", () => {
  const files = [
    file("project.json", manifest()),
    hardwareFile(),
    file("scenes/fade.sec", { id: "s1", tracks: [{ element: LED }] }),
    file("presence.evt", { id: "e1", element: SENSOR }),
    file(".cache/x", LED),
  ];

  expect(holdersOf(project({ files }), "shop.hw", LED)).toEqual(["scenes/fade.sec"]);
  expect(holdersOf(project({ files }), "shop.hw", "nobody")).toEqual([]);
});
