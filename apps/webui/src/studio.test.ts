import { afterEach, expect, test, vi } from "vitest";

import { shellOf, ShellRefusal, studioShell } from "@/studio";

afterEach(() => vi.unstubAllGlobals());

test("a page with no shell around it is not in Studio", () => {
  expect(studioShell()).toBeNull();
});

test("the shell is asked by its commands, with their arguments by name", async () => {
  const invoke = vi.fn(async () => ({ id: "c1", name: "Shop", address: "http://primum.local" }));
  const shell = shellOf(invoke);

  await shell.add("Shop", "http://primum.local", "t");
  await shell.token("c1");
  await shell.forget("c1");
  await shell.connections();

  expect(invoke.mock.calls).toEqual([
    ["connection_add", { name: "Shop", address: "http://primum.local", token: "t" }],
    ["connection_token", { id: "c1" }],
    ["connection_forget", { id: "c1" }],
    ["connections", undefined],
  ]);
});

test("what the shell refuses keeps its code and the system's words", async () => {
  const shell = shellOf(async () => {
    throw { code: "connection.keychain_failed", detail: "locked" };
  });
  await expect(shell.connections()).rejects.toEqual(new ShellRefusal("connection.keychain_failed", "locked"));
});

test("a refusal that is not the shell's own is said with the words it came with", async () => {
  const shell = shellOf(async () => {
    throw "command connections not allowed";
  });
  const refused = await shell.connections().catch((failure: unknown) => failure);
  expect(refused).toMatchObject({ code: "connection.shell_failed", detail: "command connections not allowed" });
});

test("a window with Tauri's global is in Studio", () => {
  vi.stubGlobal("__TAURI__", { core: { invoke: async () => [] } });
  expect(studioShell()).not.toBeNull();
});
