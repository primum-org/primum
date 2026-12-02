import { expect, test } from "vitest";

import { partOf } from "@/parts";
import { createAppRouter } from "@/router";
import { board, state } from "@/testing/board";

test("the word after a project is its part; none, or one that is no part, is the first", () => {
  expect(["files", "variables", "hardware"].map(partOf)).toEqual(["files", "variables", "hardware"]);
  expect([undefined, "", "summary", "sequences", ["files"]].map(partOf)).toEqual(Array(5).fill("summary"));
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
