// What this page makes or tells of a path, held to the cases `primum_core.paths` is held
// to as well (packages/core/tests/test_path_cases.py): the two cannot drift apart unseen.
import { expect, test } from "vitest";

import { folderNameFor, holdsFolders, samePlace } from "@/files";

import cases from "../../../packages/core/tests/cases/paths.json";

test.each(cases.folderNames)("the name of a folder made from $typed", ({ typed, name }) => {
  expect(folderNameFor(typed)).toBe(name);
});

test.each(cases.samePlace)("$one and $other are one place, or not, as the board says", ({ one, other, same }) => {
  expect(samePlace(one, other)).toBe(same);
});

test("a folder holds another while a file could still be made in that one", () => {
  expect(holdsFolders(cases.deepestFolderThatHoldsOne)).toBe(true);
  expect(holdsFolders(cases.deepestFolder)).toBe(false);
});
