import en from "@i18n/en.json";
import { enableAutoUnmount, flushPromises, mount } from "@vue/test-utils";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import { forgetOpened, open, openChosen } from "@/board";
import BoardsPanel from "@/components/BoardsPanel.vue";
import { Catalog, useCatalog } from "@/i18n";
import { ShellRefusal, type Connection, type Shell } from "@/studio";
import { json } from "@/testing/board";

const SHOP: Connection = { id: "c1", name: "Shop window", address: "http://primum.local:8080" };
const NATIVITY: Connection = { id: "c2", name: "Nativity", address: "http://192.168.1.50:8080" };

enableAutoUnmount(afterEach);
beforeEach(() => useCatalog(new Catalog("en", en)));
afterEach(() => {
  vi.unstubAllGlobals();
  forgetOpened();
});

interface Asked {
  readonly url: string;
  readonly method: string;
  readonly authorization: string | null;
  readonly body: unknown;
}

/** A shell that keeps connections in memory, with the tokens apart. */
function shellWith(kept: Connection[], tokens: Record<string, string> = {}): Shell & { kept: Connection[] } {
  const shell = {
    kept: [...kept],
    connections: vi.fn(async () => [...shell.kept]),
    add: vi.fn(async (name: string, address: string, token: string) => {
      const connection = { id: `c${shell.kept.length + 1}`, name: name || address, address };
      shell.kept.push(connection);
      tokens[connection.id] = token;
      return connection;
    }),
    token: vi.fn(async (id: string) => tokens[id] ?? null),
    forget: vi.fn(async (id: string) => {
      shell.kept = shell.kept.filter((connection) => connection.id !== id);
      return [...shell.kept];
    }),
  };
  return shell;
}

/** Boards of the network, answering by address. Returns what each was asked. */
function network(answer: (url: URL) => Response | Error): Asked[] {
  const asked: Asked[] = [];
  vi.stubGlobal("fetch", async (url: URL, init: RequestInit) => {
    const headers = (init.headers ?? {}) as Record<string, string>;
    asked.push({
      url: url.href,
      method: init.method ?? "GET",
      authorization: headers.Authorization ?? null,
      body: typeof init.body === "string" ? JSON.parse(init.body) : undefined,
    });
    const answered = answer(url);
    if (answered instanceof Error) throw answered;
    return answered;
  });
  return asked;
}

// Made anew for each answer: a body is read once.
const knows = (): Response =>
  json({ required: true, device: { id: "d1", name: "Primum Studio", current: true } });
const forgot = (): Response => json({ required: true, device: null });

test("the local simulator first, then each board with whether it still knows Studio", async () => {
  const asked = network((url) => (url.host === "primum.local:8080" ? knows() : new TypeError("unreachable")));
  const view = mount(BoardsPanel, { props: { shell: shellWith([SHOP, NATIVITY], { c1: "t1", c2: "t2" }) } });
  await flushPromises();

  const rows = view.findAll("li");
  expect(rows.map((row) => row.find(".row-name").text())).toEqual([
    "Local simulator",
    "Shop window http://primum.local:8080",
    "Nativity http://192.168.1.50:8080",
  ]);
  expect(rows[1]?.find(".row-state").text()).toBe("Paired");
  expect(rows[2]?.find(".row-state").text()).toBe("Out of reach");
  expect(asked.find((each) => each.url.startsWith(SHOP.address))).toMatchObject({
    url: "http://primum.local:8080/api/pairing",
    authorization: "Bearer t1",
  });
});

test("a board that forgot Studio, or whose token the keychain lost, is to be paired again", async () => {
  const asked = network(() => forgot());
  const view = mount(BoardsPanel, { props: { shell: shellWith([SHOP, NATIVITY], { c1: "t1" }) } });
  await flushPromises();

  const states = view.findAll("li .row-state").slice(1).map((state) => state.text());
  expect(states).toEqual(["Pair it again", "Pair it again"]);
  // With no token there is nothing to ask the board.
  expect(asked.map((each) => each.url)).toEqual(["http://primum.local:8080/api/pairing"]);
});

test("a board is connected by pairing with its code, and the shell keeps its token", async () => {
  const asked = network((url) =>
    url.pathname === "/api/pairing" && asked.at(-1)?.method === "POST"
      ? json({ token: "new-token", device: { id: "d1", name: "Primum Studio", current: true } })
      : knows(),
  );
  const shell = shellWith([]);
  const view = mount(BoardsPanel, { props: { shell } });
  await flushPromises();

  await view.get("button").trigger("click");
  await view.get("#board-address").setValue(" primum.local:8080 ");
  await view.get("#board-code").setValue("123456");
  await view.get("#board-name").setValue("Shop window");
  await view.get("form").trigger("submit");
  await flushPromises();

  expect(asked[0]).toEqual({
    url: "http://primum.local:8080/api/pairing",
    method: "POST",
    authorization: null,
    body: { code: "123456", name: "Primum Studio" },
  });
  expect(shell.add).toHaveBeenCalledWith("Shop window", "http://primum.local:8080", "new-token");
  expect(view.find("form").exists()).toBe(false);
  const row = view.findAll("li")[1];
  expect(row?.find(".row-name").text()).toContain("Shop window");
  expect(row?.find(".row-state").text()).toBe("Paired");
});

test("what is no address of a board is said, and nothing is asked", async () => {
  const asked = network(() => knows());
  const shell = shellWith([]);
  const view = mount(BoardsPanel, { props: { shell } });
  await flushPromises();

  await view.get("button").trigger("click");
  await view.get("#board-address").setValue("primum.local/app");
  await view.get("#board-code").setValue("123456");
  await view.get("form").trigger("submit");
  await flushPromises();

  expect(view.get("form [role=alert]").text()).toContain("That is not the address of a board");
  expect(view.get("#board-address").attributes("aria-invalid")).toBe("true");
  expect(asked).toEqual([]);
  expect(shell.add).not.toHaveBeenCalled();
});

test("a wrong code is said as the board says it, and nothing is kept", async () => {
  network(() => json({ code: "pairing.code_wrong", params: { left: 4 } }, 403));
  const shell = shellWith([]);
  const view = mount(BoardsPanel, { props: { shell } });
  await flushPromises();

  await view.get("button").trigger("click");
  await view.get("#board-address").setValue("primum.local:8080");
  await view.get("#board-code").setValue("000000");
  await view.get("form").trigger("submit");
  await flushPromises();

  expect(view.find("form [role=alert]").exists()).toBe(true);
  expect(shell.add).not.toHaveBeenCalled();
  expect(view.find("form").exists()).toBe(true);
});

test("a keychain that keeps nothing is said with the system's words apart", async () => {
  network(() => json({ token: "t", device: { id: "d1", name: "Primum Studio", current: true } }));
  const shell = shellWith([]);
  shell.add = vi.fn(async () => {
    throw new ShellRefusal("connection.keychain_failed", "locked");
  });
  const view = mount(BoardsPanel, { props: { shell } });
  await flushPromises();

  await view.get("button").trigger("click");
  await view.get("#board-address").setValue("primum.local:8080");
  await view.get("#board-code").setValue("123456");
  await view.get("form").trigger("submit");
  await flushPromises();

  const notice = view.get("form [role=alert]");
  expect(notice.text()).toContain("The system's keychain did not keep or give the board's token");
  expect(notice.get("pre").text()).toBe("locked");
});

test("forgetting a board asks first, saying the board still knows Studio, then the shell forgets it", async () => {
  network(() => knows());
  const shell = shellWith([SHOP, NATIVITY], { c1: "t1", c2: "t2" });
  const view = mount(BoardsPanel, { props: { shell } });
  await flushPromises();

  await view.get('[aria-label="Forget Shop window"]').trigger("click");
  expect(shell.forget).not.toHaveBeenCalled();
  expect(view.get(".confirm").text()).toContain("The board keeps this computer in its paired devices");

  await view.get(".confirm .button-primary").trigger("click");
  await flushPromises();

  expect(shell.forget).toHaveBeenCalledWith("c1");
  expect(view.findAll("li").map((row) => row.find(".row-name").text())).toEqual([
    "Local simulator",
    "Nativity http://192.168.1.50:8080",
  ]);
});

test("a list the shell cannot read is said, and the local simulator is still there", async () => {
  network(() => knows());
  const shell = shellWith([]);
  shell.connections = vi.fn(async () => {
    throw new ShellRefusal("connection.store_failed", "connections.json: expected value");
  });
  const view = mount(BoardsPanel, { props: { shell } });
  await flushPromises();

  expect(view.get("[role=alert]").text()).toContain("could not read or write its list of boards");
  expect(view.findAll("li")).toHaveLength(1);
});

test("a board that knows Studio is opened from its row; one that does not, or is out of reach, is not", async () => {
  network((url) => (url.host === "primum.local:8080" ? knows() : new TypeError("unreachable")));
  const view = mount(BoardsPanel, { props: { shell: shellWith([SHOP, NATIVITY], { c1: "t1", c2: "t2" }) } });
  await flushPromises();

  const rows = view.findAll("li");
  // The screens are of the local board: it says so and has nothing to open.
  expect(rows[0]?.attributes("aria-current")).toBe("true");
  expect(rows[0]?.find("button").exists()).toBe(false);
  expect(view.get('[aria-label="Open Nativity"]').attributes("disabled")).toBeDefined();
  expect(view.get('[aria-label="Open Shop window"]').attributes("disabled")).toBeUndefined();
  // Opening starts the page over, which a test cannot: what it would do is in board.test.ts.
});

test("with a board of the network in the screens, its row says so and the local one is opened from its own", async () => {
  network(() => knows());
  const shell = shellWith([SHOP, NATIVITY], { c1: "t1", c2: "t2" });
  open("c1", () => {});
  await openChosen(shell);
  const view = mount(BoardsPanel, { props: { shell } });
  await flushPromises();

  const rows = view.findAll("li");
  expect(rows.map((row) => row.attributes("aria-current"))).toEqual([undefined, "true", undefined]);
  expect(rows[1]?.text()).toContain("In the screens");
  expect(view.find('[aria-label="Open Shop window"]').exists()).toBe(false);
  expect(view.find('[aria-label="Open Local simulator"]').exists()).toBe(true);
});
