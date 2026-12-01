import { enableAutoUnmount, flushPromises, mount, type DOMWrapper } from "@vue/test-utils";
import { afterEach, expect, test, vi } from "vitest";

import type { ProjectBody } from "@/api/types";
import FileExplorer from "@/components/FileExplorer.vue";
import type { Operation } from "@/generated/formats";
import type { Outcome } from "@/saving";
import { session } from "@/session";
import { board, state } from "@/testing/board";
import { file, issue, project } from "@/testing/project";

const SCENE = "0b6f7d2e-58a0-4d0f-9a36-4a1d7c0a1e11";
const LAMP = "7c9e6679-7425-40de-944b-e07fc1f90ae7";
const MADE: Outcome = { problem: null, issues: [] };

const shop = (over: Partial<ProjectBody> = {}, ...more: ReturnType<typeof file>[]): ProjectBody =>
  project({
    files: [
      file("project.json", { id: "p" }),
      file("hardware.hw", { id: "h", elements: [{ id: LAMP, name: "lamp" }] }),
      file("scenes/close.sec", { id: SCENE, tracks: [{ element: LAMP }] }),
      ...more,
    ],
    ...over,
  });

// The explorer over a board that is there, and the operations it asked for.
function show(shown: ProjectBody = shop(), answer: Outcome = MADE) {
  board(state());
  const asked: Operation[] = [];
  const change = vi.fn((operation: Operation) => {
    asked.push(operation);
    return Promise.resolve(answer);
  });
  const view = mount(FileExplorer, { props: { project: shown, change }, attachTo: document.body });
  return { view, asked };
}
type View = ReturnType<typeof show>["view"];

const row = (view: View, name: string): DOMWrapper<Element> => {
  const found = view.findAll(".fold").find((each) => each.get("summary").text().startsWith(name));
  if (found === undefined) throw new Error(`no row ${name}`);
  return found;
};
const button = (within: DOMWrapper<Element>, text: string): DOMWrapper<Element> => {
  const found = within.findAll("button").find((each) => each.text() === text);
  if (found === undefined) throw new Error(`no button ${text}`);
  return found;
};
const submit = async (within: DOMWrapper<Element>): Promise<void> => {
  await within.get("form").trigger("submit");
  await flushPromises();
};

enableAutoUnmount(afterEach);
afterEach(() => vi.unstubAllGlobals());

test("the files as a tree: each with its kind, a folder with what is inside it", () => {
  const { view } = show();

  const summaries = view.findAll(".fold > summary").map((each) => each.text());
  expect(summaries).toEqual([
    "hardware.hwHardware",
    "scenes/",
    "close.secSequence",
    "Rename, move or delete scenes/",
    "New file",
  ]);
  expect(view.get(".folder").findAll(".fold").map((each) => each.get("summary").text())).toEqual([
    "close.secSequence",
    "Rename, move or delete scenes/",
  ]);
  expect(view.text()).not.toContain("project.json");
});

test("a project with only its own file says it has no files, and can be given one", () => {
  const { view } = show(project({ files: [file("project.json", { id: "p" })] }));

  expect(view.text()).toContain("This project has no files yet.");
  expect(row(view, "New file").find("form").exists()).toBe(true);
});

test("a file says how many problems it has, and lists them when opened", () => {
  const problems = [issue({ path: "scenes/close.sec", pointer: "/tracks/0", code: "ref.unknown", params: { id: LAMP } })];
  const { view } = show(shop({ problems }));

  expect(row(view, "close.sec").get("summary").text()).toContain("Problems: 1");
  expect(row(view, "close.sec").findAll(".issue")).toHaveLength(1);
  expect(row(view, "hardware.hw").find(".issue").exists()).toBe(false);
});

test("creating a file sends one operation with the kind chosen, the name and the folder, and empties the name", async () => {
  const { view, asked } = show();
  const form = row(view, "New file");

  expect(form.get("button[type=submit]").attributes("disabled")).toBeDefined();
  await form.get("select").setValue("event");
  const [name, folder] = form.findAll("input");
  await name?.setValue("open");
  await folder?.setValue("scenes");
  await submit(form);

  expect(asked).toEqual([{ op: "create_file", id: asked[0]?.id, path: "scenes/open.evt", name: "open" }]);
  expect((name?.element as HTMLInputElement).value).toBe("");
  expect((folder?.element as HTMLInputElement).value).toBe("scenes");
  expect(form.text()).toContain("Saved in the project.");
});

test("an automation is not among the kinds a file can be created of", () => {
  const { view } = show();

  const offered = row(view, "New file").findAll("option").map((each) => each.text());
  expect(offered).toEqual(["Hardware", "Variables", "Sequence", "Event", "Schedule"]);
});

test("a file the project refuses to create says why under the form, and keeps what was typed", async () => {
  const refusal = issue({ code: "operation.path_taken", params: { path: "scenes/close.sec" }, path: null, pointer: null });
  const { view } = show(shop(), { problem: "unsent", issues: [refusal] });
  const form = row(view, "New file");
  const name = form.findAll("input")[0];
  await name?.setValue("close");
  await submit(form);

  expect(form.text()).toContain("There is already something at scenes/close.sec");
  expect((name?.element as HTMLInputElement).value).toBe("close");
});

test("renaming and moving a file is one operation: its new path, with its extension", async () => {
  const { view, asked } = show();
  const form = row(view, "close.sec");
  const [name, folder] = form.findAll("input");

  expect((name?.element as HTMLInputElement).value).toBe("close");
  expect((folder?.element as HTMLInputElement).value).toBe("scenes");
  expect(form.get("button[type=submit]").attributes("disabled")).toBeDefined();
  await name?.setValue("goodnight");
  await folder?.setValue("scenes/night");
  await submit(form);

  expect(asked).toEqual([{ op: "move_file", file: SCENE, path: "scenes/night/goodnight.sec" }]);
});

test("a file renamed from elsewhere is the same row: it stays open and shows its name now", async () => {
  const { view } = show();
  (row(view, "close.sec").element as HTMLDetailsElement).open = true;

  await view.setProps({
    project: shop({ files: [file("project.json", { id: "p" }), file("scenes/bye.sec", { id: SCENE, tracks: [] })] }),
  });

  const renamed = row(view, "bye.sec");
  expect((renamed.element as HTMLDetailsElement).open).toBe(true);
  expect(renamed.findAll("input").map((each) => (each.element as HTMLInputElement).value)).toEqual(["bye", "scenes"]);
});

test("deleting is asked for twice, says nothing is kept and which files use it, and sends one operation", async () => {
  const { view, asked } = show();
  const hardware = row(view, "hardware.hw");

  await button(hardware, "Delete").trigger("click");
  expect(asked).toEqual([]);
  expect(hardware.get(".confirm").text()).toContain("hardware.hw will be taken out of the project. Nothing is kept of it");
  expect(hardware.findAll(".paths li").map((each) => each.text())).toEqual(["scenes/close.sec"]);
  expect(document.activeElement?.textContent).toContain("Delete hardware.hw");

  await button(hardware, "Delete hardware.hw").trigger("click");
  await flushPromises();
  expect(asked).toEqual([{ op: "delete_file", file: "h" }]);
});

test("a deletion called off sends nothing, and the button that asked has the focus again", async () => {
  const { view, asked } = show();
  const scene = row(view, "close.sec");

  await button(scene, "Delete").trigger("click");
  expect(scene.find(".paths").exists()).toBe(false);
  await button(scene, "Cancel").trigger("click");

  expect(asked).toEqual([]);
  expect(scene.find(".confirm").exists()).toBe(false);
  expect(document.activeElement?.getAttribute("aria-label")).toBe("Delete close.sec");
});

test("a deletion that was not made says why, and the file can be deleted again", async () => {
  const { view } = show(shop(), { problem: "unsent", issues: [] });
  const scene = row(view, "close.sec");

  await button(scene, "Delete").trigger("click");
  await button(scene, "Delete close.sec").trigger("click");
  await flushPromises();

  expect(scene.find(".confirm").exists()).toBe(false);
  expect(scene.find(".notice").exists()).toBe(true);
  expect(button(scene, "Delete").attributes("disabled")).toBeUndefined();
});

test("a file no operation can name is shown with why nothing can be done with it, and no form", () => {
  const { view } = show(shop({}, file("bell.wav", "RIFF"), file("anon.sec", { tracks: [] })));

  for (const name of ["bell.wav", "anon.sec"]) {
    expect(row(view, name).text()).toContain("cannot be renamed, moved or deleted from here");
    expect(row(view, name).find("form").exists()).toBe(false);
    expect(row(view, name).find("button").exists()).toBe(false);
  }
  expect(row(view, "bell.wav").get("summary").text()).toContain("Not a project file");
});

const NIGHT = "5a0e7c1d-2b3f-4c6a-8d9e-1f2a3b4c5d6e";
const scenes = (...more: ReturnType<typeof file>[]): ProjectBody =>
  shop({}, file("scenes/night/bye.sec", { id: NIGHT, tracks: [] }), ...more);
// What is done with the whole of the folder `name` is the last thing inside it.
const folderForm = (view: View, name: string): DOMWrapper<Element> => {
  const found = row(view, name).findAll(":scope > .folder-form")[0];
  if (found === undefined) throw new Error(`no form of the folder ${name}`);
  return found;
};

test("renaming a folder moves each of its files in turn, as deep inside as it was", async () => {
  const { view, asked } = show(scenes());
  const form = folderForm(view, "scenes/");

  expect((form.get("input").element as HTMLInputElement).value).toBe("scenes");
  expect(form.get("button[type=submit]").attributes("disabled")).toBeDefined();
  await form.get("input").setValue("shows");
  await submit(form);

  expect(asked).toEqual([
    { op: "move_file", file: SCENE, path: "shows/close.sec" },
    { op: "move_file", file: NIGHT, path: "shows/night/bye.sec" },
  ]);
  expect(form.find(".notice").exists()).toBe(false);
});

test("a folder whose move the project stops part of the way says how far it got and why", async () => {
  board(state());
  const refusal = issue({ code: "operation.path_taken", params: { path: "shows/night/bye.sec" }, path: null, pointer: null });
  const answers: Outcome[] = [MADE, { problem: "unsent", issues: [refusal] }];
  const asked: Operation[] = [];
  const change = (operation: Operation) => {
    asked.push(operation);
    return Promise.resolve(answers.shift() ?? MADE);
  };
  const view = mount(FileExplorer, { props: { project: scenes(), change } });
  const form = folderForm(view, "scenes/");
  await form.get("input").setValue("shows");
  await submit(form);

  expect(asked).toHaveLength(2);
  expect(form.text()).toContain("It stopped part of the way: 1 of 2 files were done. The rest are as they were.");
  expect(form.text()).toContain("There is already something at shows/night/bye.sec");
});

test("deleting a folder is asked for twice, says how many files go, and deletes each in turn", async () => {
  const { view, asked } = show(scenes());
  const form = folderForm(view, "scenes/");

  await button(form, "Delete").trigger("click");
  expect(asked).toEqual([]);
  expect(form.get(".confirm").text()).toContain("The files in scenes/ (2) will be taken out of the project, one after another.");
  await button(form, "Delete scenes/").trigger("click");
  await flushPromises();

  expect(asked).toEqual([
    { op: "delete_file", file: SCENE },
    { op: "delete_file", file: NIGHT },
  ]);
});

test("a folder says which of its files will stay: the ones no operation can name", async () => {
  const { view, asked } = show(scenes(file("scenes/bell.wav", "RIFF")));
  const form = folderForm(view, "scenes/");

  expect(form.text()).toContain("1 of its files cannot be moved or deleted from here");
  await form.get("input").setValue("shows");
  await submit(form);
  expect(asked.map((each) => each.file)).toEqual([SCENE, NIGHT]);
});

test("a folder inside another is changed by itself", async () => {
  const { view, asked } = show(scenes());
  const form = folderForm(view, "night/");

  await form.get("input").setValue("late");
  await submit(form);

  expect(asked).toEqual([{ op: "move_file", file: NIGHT, path: "late/bye.sec" }]);
});

test("with the board out of reach nothing can be created, moved or deleted", async () => {
  const { view } = show();
  session.online = false;
  await flushPromises();

  const controls = view.findAll("input, select, button");
  expect(controls.length).toBeGreaterThan(0);
  expect(controls.every((each) => each.attributes("disabled") !== undefined)).toBe(true);
});

test("a name emptied after a rename does not say it was saved", async () => {
  const { view } = show();
  const form = row(view, "close.sec");
  const name = form.findAll("input")[0];
  await name?.setValue("bye");
  await submit(form);
  await view.setProps({
    project: shop({ files: [file("project.json", { id: "p" }), file("scenes/bye.sec", { id: SCENE, tracks: [] })] }),
  });
  expect(row(view, "bye.sec").text()).toContain("Saved in the project.");

  await row(view, "bye.sec").findAll("input")[0]?.setValue("");

  expect(row(view, "bye.sec").text()).not.toContain("Saved in the project.");
});

test("a name typed and emptied again after creating a file does not say it was saved", async () => {
  const { view } = show();
  const form = row(view, "New file");
  const name = form.findAll("input")[0];
  await name?.setValue("open");
  await submit(form);
  expect(form.text()).toContain("Saved in the project.");

  await name?.setValue("x");
  await name?.setValue("");

  expect(form.text()).not.toContain("Saved in the project.");
});

test("two files with one id are two rows, and neither offers what the board would refuse", () => {
  const warn = vi.spyOn(console, "warn").mockImplementation(() => undefined);
  const { view } = show(shop({}, file("scenes/copy.sec", { id: SCENE.toUpperCase(), tracks: [] })));

  expect(warn).not.toHaveBeenCalled();
  for (const name of ["close.sec", "copy.sec"]) {
    expect(row(view, name).text()).toContain("Another file has the same id");
    expect(row(view, name).find("button").exists()).toBe(false);
  }
  expect(folderForm(view, "scenes/").text()).toContain("2 of its files cannot be moved or deleted from here");
  warn.mockRestore();
});

test("a folder stopped by an order nobody knows the end of does not say the rest is as it was", async () => {
  board(state());
  const answers: Outcome[] = [MADE, { problem: "unanswered", issues: [] }];
  const change = () => Promise.resolve(answers.shift() ?? MADE);
  const view = mount(FileExplorer, { props: { project: scenes(), change } });
  const form = folderForm(view, "scenes/");
  await form.get("input").setValue("shows");
  await submit(form);

  expect(form.text()).not.toContain("The rest are as they were");
  expect(form.text()).toContain("1 of 2 files were done, and nobody knows whether the next one was");
});

test("each folder's form says which folder it is of", () => {
  const { view } = show(scenes());

  const forms = view.findAll(".folder-form > summary").map((each) => each.text());
  expect(forms).toEqual(["Rename, move or delete night/", "Rename, move or delete scenes/"]);
});

test("a file about to go to another folder says that changes the names it sees", async () => {
  const { view } = show();
  const form = row(view, "close.sec");
  const [name, folder] = form.findAll("input");

  await name?.setValue("bye");
  expect(form.text()).not.toContain("it may see other variables");
  await folder?.setValue("night");
  expect(form.text()).toContain("it may see other variables");
});
