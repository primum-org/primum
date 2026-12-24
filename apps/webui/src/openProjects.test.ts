import { beforeEach, expect, test } from "vitest";

import { closed, named, openProjects, visited } from "@/openProjects";

beforeEach(() => openProjects.splice(0));

test("a project looked at is open, once, and left where it was last seen", () => {
  visited("p1", "/projects/p1");
  visited("p2", "/projects/p2");
  visited("p1", "/projects/p1/sequences");

  expect(openProjects).toEqual([
    { id: "p1", name: null, at: "/projects/p1/sequences" },
    { id: "p2", name: null, at: "/projects/p2" },
  ]);
});

test("an open project takes the name the board says", () => {
  visited("p1", "/projects/p1");
  named("p1", "Shop window");
  named("p2", "Not open");

  expect(openProjects.map((open) => open.name)).toEqual(["Shop window"]);
});

test("closing one gives the next to show, else the one before, else none", () => {
  for (const id of ["p1", "p2", "p3"]) visited(id, `/projects/${id}`);

  expect(closed("p2")?.id).toBe("p3");
  expect(closed("p3")?.id).toBe("p1");
  expect(closed("p1")).toBeNull();
  expect(closed("p1")).toBeNull();
});
