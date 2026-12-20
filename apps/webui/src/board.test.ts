import { afterEach, expect, test, vi } from "vitest";

import { api } from "@/api/client";
import { forgetOpened, leave, open, openChosen, opened } from "@/board";
import type { Connection, Shell } from "@/studio";
import { json } from "@/testing/board";

const SHOP: Connection = { id: "c1", name: "Shop window", address: "http://primum.local:8080" };

function shellWith(kept: Connection[], tokens: Record<string, string>): Shell {
  return {
    connections: async () => kept,
    add: async () => SHOP,
    token: async (id) => tokens[id] ?? null,
    forget: async () => [],
  };
}

/** What the board the page talks to is asked: its address and what it is paired by. */
async function asked(): Promise<{ url: string; authorization: string | undefined }> {
  const fetched = vi.fn(async () => json({ projects: [] }));
  vi.stubGlobal("fetch", fetched);
  await api.projects();
  const [url, init] = fetched.mock.calls[0] as unknown as [URL, RequestInit];
  return { url: url.href, authorization: (init.headers as Record<string, string> | undefined)?.Authorization };
}

afterEach(() => {
  vi.unstubAllGlobals();
  forgetOpened();
});

test("with no board chosen, the screens are of the board that serves the page", async () => {
  await openChosen(shellWith([SHOP], { c1: "t1" }));

  expect(opened()).toBeNull();
});

test("a board chosen is talked to with its token, asked of the shell at each start", async () => {
  const restart = vi.fn();
  open("c1", restart);
  expect(restart).toHaveBeenCalledOnce();

  await openChosen(shellWith([SHOP], { c1: "t1" }));

  expect(opened()).toEqual(SHOP);
  expect(await asked()).toEqual({ url: "http://primum.local:8080/api/projects", authorization: "Bearer t1" });
  // The token is the keychain's: the window keeps only which board.
  expect(JSON.stringify({ ...sessionStorage })).not.toContain("t1");
});

test.each([
  ["the shell no longer keeps", shellWith([], {})],
  ["the keychain lost the token of", shellWith([SHOP], {})],
  [
    "the shell cannot say",
    { ...shellWith([SHOP], { c1: "t1" }), connections: () => Promise.reject(new Error("no")) },
  ],
])("a board chosen that %s is not opened, and is not chosen at the next start", async (_why, shell) => {
  open("c1", () => {});

  await openChosen(shell);
  expect(opened()).toBeNull();

  // Even if the shell keeps it again: nobody chose it since.
  await openChosen(shellWith([SHOP], { c1: "t1" }));
  expect(opened()).toBeNull();
});

test("in a browser there is no shell, and nothing kept by the window opens a board", async () => {
  open("c1", () => {});

  await openChosen(null);

  expect(opened()).toBeNull();
});

test("leaving a board of the network starts over at the local one; the local one is not left", async () => {
  const restart = vi.fn();
  expect(leave(restart)).toBe(false);
  expect(restart).not.toHaveBeenCalled();

  open("c1", () => {});
  await openChosen(shellWith([SHOP], { c1: "t1" }));
  expect(leave(restart)).toBe(true);
  expect(restart).toHaveBeenCalledOnce();

  forgetOpened();
  await openChosen(shellWith([SHOP], { c1: "t1" }));
  expect(opened()).toBeNull();
});
