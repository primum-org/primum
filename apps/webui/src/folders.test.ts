import { effectScope, nextTick, ref } from "vue";
import { expect, test } from "vitest";

import type { ProjectBody } from "@/api/types";
import { useFolders, type Folders } from "@/folders";
import { file, project } from "@/testing/project";

const shop = (): ProjectBody => project({ files: [file("scenes/a.sec", { id: "a" }), file("top.sec", { id: "t" })] });
function folders(id = "one"): Folders {
  const made = effectScope().run(() => useFolders(ref<ProjectBody | null>(shop()), () => id));
  if (made === undefined) throw new Error("no scope to make the folders in");
  return made;
}

test("the folders are the ones files are in, the new ones and the ones above them; the one chosen is shown while it is there", () => {
  const { folders: all, folder, add, choose } = folders();

  add("shows/night");
  choose("shows/night");

  expect(all.value).toEqual(["scenes", "shows", "shows/night"]);
  expect(folder.value).toBe("shows/night");
  choose("gone/away");
  expect(folder.value).toBe("");
});

test("a new folder forgotten takes the new ones inside it, and one moved takes them and the choice along", () => {
  const { folders: all, folder, add, choose, drop, moved } = folders();
  add("p");
  add("p/q");
  choose("p/q");

  moved("p", "r");
  expect(all.value).toEqual(["scenes", "r", "r/q"]);
  expect(folder.value).toBe("r/q");

  drop("r");
  expect(all.value).toEqual(["scenes"]);
  expect(folder.value).toBe("");
});

test("a new folder inside one that was moved into another is under the name that one has, and is no second row", () => {
  const body = project({ files: [file("old/a.sec", { id: "a" }), file("Escenas/b.sec", { id: "b" })] });
  const shown = ref<ProjectBody | null>(body);
  const made = effectScope().run(() => useFolders(shown, () => "one"));
  if (made === undefined) throw new Error("no scope to make the folders in");
  made.add("old/nueva");
  made.choose("old/nueva");

  // The board joins the folder there is, under the name it has.
  shown.value = project({ files: [file("Escenas/a.sec", { id: "a" }), file("Escenas/b.sec", { id: "b" })] });
  made.moved("old", "escenas");

  expect(made.folders.value).toEqual(["Escenas", "Escenas/nueva"]);
  expect(made.folder.value).toBe("Escenas/nueva");

  made.drop("Escenas/nueva");
  expect(made.folders.value).toEqual(["Escenas"]);
});

test("a new folder named as one there is, but for its capitals, is not another", () => {
  const { folders: all, add, drop } = folders();

  add("Scenes");
  add("SCENES/night");

  expect(all.value).toEqual(["scenes", "scenes/night"]);
  drop("scenes/night");
  expect(all.value).toEqual(["scenes"]);
});

test("a file moved out of the folder shown is followed to its folder; any other change is not", () => {
  const { folder, choose, followMoved } = folders();
  choose("scenes");

  followMoved({ op: "move_file", file: "t", path: "x/top.sec" }, shop());
  expect(folder.value).toBe("scenes");
  followMoved({ op: "move_file", file: "a", path: "a.sec" }, shop());
  expect(folder.value).toBe("");
});

test("the new folders and the folder chosen are kept for the tab, by project: a page read again has them", async () => {
  const first = folders("one");
  first.add("shows");
  first.choose("shows");
  await nextTick();

  const again = folders("one");
  expect(again.folders.value).toEqual(["scenes", "shows"]);
  expect(again.folder.value).toBe("shows");
  expect(folders("two").folder.value).toBe("");

  again.drop("shows");
  again.choose("");
  await nextTick();
  expect(sessionStorage.length).toBe(0);
});

test("what the tab keeps that is not folders is nothing kept", () => {
  sessionStorage.setItem("primum.folders.one", '{"chosen": 3, "added": "x"}');
  expect(folders("one").folder.value).toBe("");
  sessionStorage.setItem("primum.folders.one", "{ not json");
  expect(folders("one").folders.value).toEqual(["scenes"]);
});
