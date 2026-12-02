// What the board knows of hardware, for tests: the profiles and the manifests the
// repository ships, as `GET /api/hardware` gives them.

import rpi4b from "../../../../boards/rpi4b.json";
import digitalInput from "../../../../drivers/digital_input.json";
import digitalOutput from "../../../../drivers/digital_output.json";
import pwmOutput from "../../../../drivers/pwm_output.json";

import type { KnownHardware } from "@/api/types";
import { file } from "@/testing/project";

// Read as what their schema says they are: their tests, in `core`, check that they are.
export const KNOWN = { boards: [rpi4b], drivers: [digitalInput, digitalOutput, pwmOutput] } as unknown as KnownHardware;

export const MAIN_BOARD = "8dcf0ea7-1b21-4f87-b33c-213ece6b96da";
export const LED = "abe91183-5c31-49cb-8a09-78c78f8705f5";
export const SENSOR = "019556e9-6666-48d0-a08a-468b54b30c43";

export const mainBoard = (over: object = {}): object => ({ id: MAIN_BOARD, name: "Main board", model: "rpi4b", ...over });
export const led = (over: object = {}): object => ({
  id: LED,
  name: "Window LED",
  board: MAIN_BOARD,
  type: "pwm_output",
  pin: 18,
  config: [{ name: "frequencyHz", value: 500 }],
  ...over,
});
export const sensor = (over: object = {}): object => ({
  id: SENSOR,
  name: "Sensor",
  board: MAIN_BOARD,
  type: "digital_input",
  pin: 22,
  config: [{ name: "pull", value: "none" }],
  ...over,
});

export const hardwareFile = (boards: unknown[] = [mainBoard()], elements: unknown[] = [led(), sensor()], id: unknown = "h1") =>
  file("shop.hw", { id, kind: "hardware", schemaVersion: 1, boards, elements });
