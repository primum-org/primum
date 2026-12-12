import { expect, test } from "vitest";

import { itemOf, partOf } from "@/parts";
import { createAppRouter } from "@/router";
import { board, state } from "@/testing/board";

test("the word after a project is its part; none, or one that is no part, is the first", () => {
  const parts = ["variables", "hardware", "sequences", "automations"];
  expect(parts.map(partOf)).toEqual(parts);
  expect([undefined, "", "summary", "deploy", "files", ["variables"]].map(partOf)).toEqual(Array(6).fill("summary"));
});

test("the address of a project names the part it shows", () => {
  board(state());
  const router = createAppRouter();
  const partAt = (path: string): unknown => partOf(router.resolve(path).params.part);

  expect(partAt("/projects/p1")).toBe("summary");
  expect(partAt("/projects/p1/hardware")).toBe("hardware");
  expect(router.resolve({ name: "project", params: { id: "p1", part: "" } }).path).toBe("/projects/p1");
  expect(router.resolve("/projects/p1/hardware").name).toBe("project");
});

test("a sequence has an address of its own, after the part it is in", () => {
  board(state());
  const router = createAppRouter();
  const at = router.resolve({ name: "project", params: { id: "p1", part: "sequences", item: "s1" } });

  expect(at.path).toBe("/projects/p1/sequences/s1");
  expect(itemOf(router.resolve("/projects/p1/sequences/s1").params.item)).toBe("s1");
  expect([undefined, "", ["s1"]].map(itemOf)).toEqual([null, null, null]);
});
