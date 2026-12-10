import { expect, test } from "vitest";

import {
  createOperation,
  deleteOperation,
  filesIn,
  filesOf,
  folderDeletions,
  folderMoves,
  foldersOf,
  moveOperation,
  newId,
  stemFor,
  treeOf,
  usersOf,
} from "@/files";
import { file, project } from "@/testing/project";

const SCENE = "0b6f7d2e-58a0-4d0f-9a36-4a1d7c0a1e11";
const LAMP = "7c9e6679-7425-40de-944b-e07fc1f90ae7";
const UUID_4 = /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/;

const shop = (...more: ReturnType<typeof file>[]) =>
  project({
    files: [
      file("project.json", { id: "p" }),
      file("hardware.hw", { id: "h", elements: [{ id: LAMP, name: "lamp" }] }),
      file("scenes/night/close.sec", { id: SCENE, tracks: [{ element: LAMP }] }),
      file("scenes/Welcome.SEC", { id: "w", tracks: [] }),
      ...more,
    ],
  });

const at = (files: ReturnType<typeof filesOf>, path: string) => {
  const found = files.find((each) => each.path === path);
  if (found === undefined) throw new Error(`no file ${path}`);
  return found;
};

test("the files of a project: where each is, its kind by its extension in any case, and its id", () => {
  const files = filesOf(shop());

  expect(files.map((each) => each.path)).toEqual(["hardware.hw", "scenes/night/close.sec", "scenes/Welcome.SEC"]);
  expect(at(files, "scenes/night/close.sec")).toEqual({
    path: "scenes/night/close.sec",
    folder: "scenes/night",
    stem: "close",
    extension: ".sec",
    kind: "sequence",
    id: SCENE,
    twin: false,
  });
  expect(at(files, "scenes/Welcome.SEC")).toMatchObject({ stem: "Welcome", extension: ".SEC", kind: "sequence" });
  expect(at(files, "hardware.hw")).toMatchObject({ folder: "", kind: "hardware", id: "h" });
});

test("the project's own file and hidden files and folders are not among them", () => {
  const files = filesOf(shop(file(".trash/old.sec", { id: "o" }), file("scenes/.draft.sec", { id: "d" })));

  expect(files.map((each) => each.path)).not.toContain("project.json");
  expect(files.some((each) => each.path.includes("/.") || each.path.startsWith("."))).toBe(false);
});

test("a file no operation can name has no id: not a project file, not JSON, or with none to read", () => {
  const files = filesOf(
    shop(file("bell.wav", "RIFF"), file("broken.sec", "{ not json"), file("anon.sec", { tracks: [] }), file("odd.sec", { id: 7 })),
  );

  expect(at(files, "bell.wav")).toMatchObject({ kind: null, id: null, stem: "bell.wav", extension: "" });
  expect(at(files, "broken.sec")).toMatchObject({ kind: "sequence", id: null });
  expect(at(files, "anon.sec").id).toBeNull();
  expect(at(files, "odd.sec").id).toBeNull();
});

test("the folders there are include the ones that only hold folders", () => {
  expect(foldersOf(filesOf(shop()))).toEqual(["scenes", "scenes/night"]);
});

test("the tree: each folder with its files and the folders inside it", () => {
  const tree = treeOf(filesOf(shop()));

  expect(tree.files.map((each) => each.path)).toEqual(["hardware.hw"]);
  expect(tree.folders.map((each) => [each.name, each.path])).toEqual([["scenes", "scenes"]]);
  const scenes = tree.folders[0];
  expect(scenes?.files.map((each) => each.path)).toEqual(["scenes/Welcome.SEC"]);
  expect(scenes?.folders.map((each) => [each.name, each.path])).toEqual([["night", "scenes/night"]]);
  expect(scenes?.folders[0]?.files.map((each) => each.path)).toEqual(["scenes/night/close.sec"]);
});

test("a new id is a random UUID, another each time, made without crypto.randomUUID", () => {
  expect(newId()).toMatch(UUID_4);
  expect(newId()).not.toBe(newId());
});

test("creating a file: its path from the folder and the name, its kind's extension, and an id made here", () => {
  const operation = createOperation("sequence", " scenes/night/ ", " Close up ");

  expect(operation).toEqual({ op: "create_file", id: operation.id, path: "scenes/night/Close up.sec", name: "Close up" });
  expect(operation.id).toMatch(UUID_4);
  expect(createOperation("event", "", "open")).toMatchObject({ path: "open.evt", name: "open" });
});

test("the file of something named with what no file name holds is named without it, and the name is kept", () => {
  expect(createOperation("event", "", "Lights on/off")).toMatchObject({ path: "Lights on off.evt", name: "Lights on/off" });
  expect(createOperation("schedule", "night", "Door: open")).toMatchObject({ path: "night/Door open.sched", name: "Door: open" });
  expect(createOperation("sequence", "", "¿Qué hora es?")).toMatchObject({ path: "¿Qué hora es.sec", name: "¿Qué hora es?" });
});

test("a file name made from a name is never hidden, a device, empty or longer than a system holds", () => {
  expect(stemFor("event", " ..hidden")).toBe("hidden");
  expect(stemFor("event", "CON")).toBe("CON_");
  expect(stemFor("event", "nul.old")).toBe("nul_.old");
  expect(stemFor("event", "a\u200b\u00a0\tb\u2800c")).toBe("a b c");
  expect(stemFor("automation", "???")).toBe("automation");
  expect(new TextEncoder().encode(stemFor("event", "ñ".repeat(300)) + ".evt").length).toBeLessThanOrEqual(255);
});

test("a file with no name of its own is named as typed: the board says what it does not take", () => {
  expect(createOperation("variables", "", "a:b")).toMatchObject({ path: "a:b.vars" });
});

test("a hardware or a variables file is created with no name: the second has none", () => {
  expect(createOperation("variables", "", "shop")).not.toHaveProperty("name");
  expect(createOperation("hardware", "", "board")).not.toHaveProperty("name");
});

test("moving a file names it by its id and keeps its extension as it is written", () => {
  const files = filesOf(shop());

  expect(moveOperation(at(files, "scenes/Welcome.SEC"), "", "hello")).toEqual({ op: "move_file", file: "w", path: "hello.SEC" });
  expect(moveOperation(at(files, "scenes/night/close.sec"), "scenes", "close")).toEqual({
    op: "move_file",
    file: SCENE,
    path: "scenes/close.sec",
  });
});

test("a file left where it is, or one with no id, has no operation to move it", () => {
  const files = filesOf(shop(file("anon.sec", { tracks: [] })));

  expect(moveOperation(at(files, "scenes/night/close.sec"), "scenes/night/", "close")).toBeNull();
  expect(moveOperation(at(files, "anon.sec"), "scenes", "anon")).toBeNull();
});

test("deleting a file names it by its id", () => {
  expect(deleteOperation(SCENE)).toEqual({ op: "delete_file", file: SCENE });
});

test("the files that use something a file defines, however deep its id is", () => {
  const files = filesOf(shop());

  expect(usersOf(shop(), at(files, "hardware.hw"))).toEqual(["scenes/night/close.sec"]);
  expect(usersOf(shop(), at(files, "scenes/night/close.sec"))).toEqual([]);
});

test("a file that cannot be read is used by none that can be told", () => {
  const broken = shop(file("broken.sec", "{ not json"));

  expect(usersOf(broken, at(filesOf(broken), "broken.sec"))).toEqual([]);
});

test("the files in a folder are its own and those of the folders inside it, not of one that starts the same", () => {
  const files = filesOf(shop(file("scenes2/other.sec", { id: "o" })));

  expect(filesIn(files, "scenes").map((each) => each.path)).toEqual(["scenes/night/close.sec", "scenes/Welcome.SEC"]);
  expect(filesIn(files, "scenes/night").map((each) => each.path)).toEqual(["scenes/night/close.sec"]);
});

test("moving a folder moves each file that can be named, as deep inside as it was", () => {
  const files = filesOf(shop(file("scenes/bell.wav", "RIFF")));

  expect(folderMoves(files, "scenes", " shows/2026/ ")).toEqual([
    { op: "move_file", file: "w", path: "shows/2026/Welcome.SEC" },
    { op: "move_file", file: SCENE, path: "shows/2026/night/close.sec" },
  ]);
  expect(folderMoves(files, "scenes/night", "")).toEqual([{ op: "move_file", file: SCENE, path: "close.sec" }]);
});

test("a folder left where it is has nothing to move", () => {
  expect(folderMoves(filesOf(shop()), "scenes", "scenes/")).toEqual([]);
});

test("deleting a folder deletes each file that can be named", () => {
  const files = filesOf(shop(file("scenes/bell.wav", "RIFF")));

  expect(folderDeletions(files, "scenes")).toEqual([
    { op: "delete_file", file: SCENE },
    { op: "delete_file", file: "w" },
  ]);
});

test("a folder taken a level up moves first what is least deep, so that no file goes where one still is", () => {
  const nested = project({
    files: [file("a/a/x.sec", { id: "deep" }), file("a/x.sec", { id: "shallow" })],
  });

  expect(folderMoves(filesOf(nested), "a", "")).toEqual([
    { op: "move_file", file: "shallow", path: "x.sec" },
    { op: "move_file", file: "deep", path: "a/x.sec" },
  ]);
});

test("a folder taken inside itself moves first what is deepest", () => {
  const nested = project({
    files: [file("a/a/x.sec", { id: "deep" }), file("a/x.sec", { id: "shallow" })],
  });

  expect(folderMoves(filesOf(nested), "a", "a/a")).toEqual([
    { op: "move_file", file: "deep", path: "a/a/a/x.sec" },
    { op: "move_file", file: "shallow", path: "a/a/x.sec" },
  ]);
});

test("an id two project files have names neither: both are left with none, and say so", () => {
  const files = filesOf(shop(file("copy.sec", { id: SCENE.toUpperCase(), tracks: [] })));

  expect(at(files, "copy.sec")).toMatchObject({ id: null, twin: true });
  expect(at(files, "scenes/night/close.sec")).toMatchObject({ id: null, twin: true });
  expect(at(files, "hardware.hw")).toMatchObject({ id: "h", twin: false });
});

test("who uses a file is told only among the files the explorer shows", () => {
  const hidden = shop(file(".trash/old.sec", { id: "o", tracks: [{ element: LAMP }] }), file("project.json2", "x"));
  const withManifest = project({
    files: [file("project.json", { id: "p", note: LAMP }), file("hardware.hw", { id: "h", elements: [{ id: LAMP }] })],
  });

  expect(usersOf(hidden, at(filesOf(hidden), "hardware.hw"))).toEqual(["scenes/night/close.sec"]);
  expect(usersOf(withManifest, at(filesOf(withManifest), "hardware.hw"))).toEqual([]);
});
