import { afterEach, expect, test, vi } from "vitest";

import { api, ApiError, OfflineError, serviceAt } from "@/api/client";

const answer = (status: number, body: unknown): Response =>
  new Response(typeof body === "string" ? body : JSON.stringify(body), { status });

afterEach(() => vi.unstubAllGlobals());

test("a request goes to the API that is served next to the page", async () => {
  const fetched = vi.fn(async () => answer(200, { required: true, device: null }));
  vi.stubGlobal("fetch", fetched);
  document.head.innerHTML = '<base href="http://board.local:8080/">';

  expect(await api.pairing()).toEqual({ required: true, device: null });

  const [url, init] = fetched.mock.calls[0] as unknown as [URL, RequestInit];
  expect(String(url)).toBe("http://board.local:8080/api/pairing");
  expect(init.method).toBe("GET");
});

test("a body is sent as JSON", async () => {
  const fetched = vi.fn(async () => answer(200, { token: "t", device: { id: "1", name: "phone", current: true } }));
  vi.stubGlobal("fetch", fetched);

  await api.pair("123456", "phone");

  const [, init] = fetched.mock.calls[0] as unknown as [URL, RequestInit];
  expect(init.body).toBe('{"code":"123456","name":"phone"}');
  expect(init.headers).toEqual({ "Content-Type": "application/json" });
});

test("what the board refuses is raised with its code and params", async () => {
  vi.stubGlobal("fetch", async () => answer(403, { code: "pairing.code_wrong", params: { left: 4 } }));

  const refused = await api.pair("000000", "").catch((error: unknown) => error);

  expect(refused).toBeInstanceOf(ApiError);
  expect(refused).toMatchObject({ status: 403, code: "pairing.code_wrong", params: { left: 4 }, unpaired: false });
});

test("a device that is not paired is told apart", async () => {
  vi.stubGlobal("fetch", async () => answer(401, { code: "pairing.required", params: {} }));

  expect(await api.unpair().catch((error: unknown) => error)).toMatchObject({ unpaired: true });
});

test("a failure that is not JSON gets its HTTP status as its code", async () => {
  vi.stubGlobal("fetch", async () => answer(502, "<html>Bad Gateway</html>"));

  expect(await api.pairing().catch((error: unknown) => error)).toMatchObject({ code: "http.502", params: {} });
});

test("no answer at all is not an error of the board", async () => {
  vi.stubGlobal("fetch", async () => {
    throw new TypeError("Failed to fetch");
  });

  expect(await api.pairing().catch((error: unknown) => error)).toBeInstanceOf(OfflineError);
});

test("a refusal of a project comes with the issues that say why", async () => {
  const issue = { code: "archive.unreadable", params: {}, severity: "error", path: null, pointer: null, fileId: null };
  vi.stubGlobal("fetch", async () => answer(422, { code: "project.archive_refused", params: {}, issues: [issue] }));

  const refused = await api.storeProject(new Blob(["x"])).catch((error: unknown) => error);

  expect(refused).toMatchObject({ code: "project.archive_refused", issues: [issue] });
});

test("a project file is sent as it is, and names the revision it replaces", async () => {
  const fetched = vi.fn(async () => answer(200, {}));
  vi.stubGlobal("fetch", fetched);
  const file = new Blob(["zip"]);

  await api.storeProject(file, "sha256:kept");

  const [url, init] = fetched.mock.calls[0] as unknown as [URL, RequestInit];
  expect(url.pathname + url.search).toBe("/api/projects?replace=sha256%3Akept");
  expect(init).toMatchObject({ method: "PUT", body: file });
  expect(init.headers).toBeUndefined();
});

test("a service asked for by its address is the one its requests go to, whatever serves the page", async () => {
  const fetched = vi.fn(async () => answer(200, { projects: [] }));
  vi.stubGlobal("fetch", fetched);
  document.head.innerHTML = '<base href="http://board.local:8080/">';
  const local = serviceAt("http://127.0.0.1:49152");
  const shop = serviceAt("http://192.168.1.40:8080/primum/");

  await local.api.projects();
  await shop.api.projects();
  await api.projects();

  expect((fetched.mock.calls as unknown as [URL][]).map(([url]) => String(url))).toEqual([
    "http://127.0.0.1:49152/api/projects",
    "http://192.168.1.40:8080/primum/api/projects",
    "http://board.local:8080/api/projects",
  ]);
  expect(shop.projectArchive("a b")).toBe("http://192.168.1.40:8080/primum/api/projects/a%20b/archive");
});

test("the WebSockets of a service open at its address", () => {
  const opened: string[] = [];
  class Socket {
    constructor(url: URL) {
      opened.push(String(url));
    }
    addEventListener(): void {}
  }
  vi.stubGlobal("WebSocket", Socket);
  const shop = serviceAt("https://192.168.1.40:8443");

  shop.openStates(() => {}, () => {});
  shop.openTrace(7, () => {}, () => {});

  expect(opened).toEqual(["wss://192.168.1.40:8443/api/ws", "wss://192.168.1.40:8443/api/trace/ws?after=7"]);
});

test("a service that was given a token sends it with every request, as a program does", async () => {
  const fetched = vi.fn(async () => answer(200, {}));
  vi.stubGlobal("fetch", fetched);
  const shop = serviceAt("http://192.168.1.40:8080", "the-token");

  await shop.api.projects();
  await shop.api.panic();
  await shop.api.setVariable("v", 3);
  await shop.api.storeProject(new Blob(["x"]));

  const sent = (fetched.mock.calls as unknown as [URL, RequestInit][]).map(([, init]) => init.headers);
  expect(sent).toEqual([
    { Authorization: "Bearer the-token" },
    { Authorization: "Bearer the-token" },
    { "Content-Type": "application/json", Authorization: "Bearer the-token" },
    { Authorization: "Bearer the-token" },
  ]);
});

test("a WebSocket has no headers: the token is offered as one of its protocols", () => {
  const offered: (string[] | undefined)[] = [];
  class Socket {
    constructor(_url: URL, protocols?: string[]) {
      offered.push(protocols);
    }
    addEventListener(): void {}
  }
  vi.stubGlobal("WebSocket", Socket);

  serviceAt("http://192.168.1.40:8080", "the-token").openStates(() => {}, () => {});
  serviceAt("http://192.168.1.40:8080", "the-token").openTrace(0, () => {}, () => {});
  serviceAt("http://192.168.1.40:8080").openStates(() => {}, () => {});

  const withToken = ["primum", "primum.bearer.the-token"];
  expect(offered).toEqual([withToken, withToken, []]);
});

test("a board paired by a token gives a project file to a request, named as the board names it", async () => {
  const fetched = vi.fn(
    async () => new Response("zip", { headers: { "Content-Disposition": 'attachment; filename="p1.primum"' } }),
  );
  vi.stubGlobal("fetch", fetched);
  const shop = serviceAt("http://192.168.1.40:8080", "the-token");

  const file = await shop.projectFile("p1");

  expect(shop.archiveByLink).toBe(false);
  expect(serviceAt().archiveByLink).toBe(true);
  expect(file.name).toBe("p1.primum");
  expect(await file.text()).toBe("zip");
  const [url, init] = fetched.mock.calls[0] as unknown as [URL, RequestInit];
  expect(String(url)).toBe("http://192.168.1.40:8080/api/projects/p1/archive");
  expect(init.headers).toEqual({ Authorization: "Bearer the-token" });
});

test("a project file the board refuses is the refusal, not a file of it", async () => {
  vi.stubGlobal("fetch", async () => answer(404, { code: "project.unknown", params: {} }));

  const refused = await serviceAt("http://192.168.1.40:8080", "t").projectFile("p1").catch((error: unknown) => error);

  expect(refused).toBeInstanceOf(ApiError);
  expect(refused).toMatchObject({ status: 404, code: "project.unknown" });
});
