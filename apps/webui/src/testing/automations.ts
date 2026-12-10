// An event, a schedule and an automation for tests: the sensor (testing/hardware.ts)
// starts the show (testing/sequences.ts) during opening hours and counts the visit.

import { SENSOR } from "@/testing/hardware";
import { file } from "@/testing/project";
import { SHOW } from "@/testing/sequences";

export const DOOR = "0c4d1a6e-21f5-4d0b-9a36-5e9d1f7b8a01";
export const HOURS = "6a2b9e0d-7c13-4f58-8b21-3d4e5f6a7b02";
export const GREET = "e7f8a9b0-c1d2-4e3f-9a4b-5c6d7e8f9a03";
export const WEEK = ["mon", "tue", "wed", "thu", "fri"];

export const eventFile = (over: object = {}, path = "door.evt") =>
  file(path, { id: DOOR, kind: "event", schemaVersion: 1, name: "Door", source: "element", element: SENSOR, trigger: "on", ...over });

export const scheduleFile = (over: object = {}, path = "hours.sched") =>
  file(path, {
    id: HOURS,
    kind: "schedule",
    schemaVersion: 1,
    name: "Hours",
    times: [{ days: WEEK, at: "20:30" }],
    windows: [{ days: WEEK, from: "10:00", to: "20:30" }],
    ...over,
  });

export const automationFile = (over: object = {}, path = "greet.auto") =>
  file(path, {
    id: GREET,
    kind: "automation",
    schemaVersion: 1,
    name: "Greet",
    when: [DOOR],
    during: [HOURS],
    if: "visits < 10",
    do: [
      { action: "start_sequence", sequence: SHOW },
      { action: "increment_variable", variable: "visits" },
    ],
    ...over,
  });

export const VISITS = { name: "visits", kind: "variable" as const, type: "integer" };
export const PAUSED = { name: "paused", kind: "variable" as const, type: "boolean" };
export const LIMIT = { name: "limit", kind: "constant" as const, type: "integer" };
