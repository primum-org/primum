// The one place that talks to a board: requests, and the WebSockets of its state and its
// trace. A page talks to one board (`api` and the rest, below): the one that serves it,
// unless it is told another before it starts (`talkTo`), as Primum Studio does with a board
// of the network. Any other is asked by its address (`serviceAt`).

import type {
  DeviceBody,
  ErrorBody,
  IssueBody,
  KnownHardware,
  PackagesBody,
  PairedBody,
  PairingBody,
  PreviewBody,
  ProjectBody,
  ProjectsBody,
  RefusalBody,
  StateBody,
  TraceBody,
} from "@/api/types";
import type { Operation } from "@/generated/formats";

// The status of a request from a device that is not paired with the board.
const UNPAIRED = 401;
const JSON_HEADERS = { "Content-Type": "application/json" };
// What a WebSocket offers to send its token (docs/specs/pairing.md).
const WS_PROTOCOL = "primum";
const WS_BEARER = "primum.bearer.";

/** What the board answered instead of what was asked: a code and its params, never text.
 * A project or a change of one that was refused comes with the issues that say why. */
export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly code: string,
    readonly params: ErrorBody["params"],
    readonly issues: readonly IssueBody[] = [],
  ) {
    super(code);
  }

  get unpaired(): boolean {
    return this.status === UNPAIRED;
  }
}

/** The board did not answer at all: no network, or the service is stopped. */
export class OfflineError extends Error {}

/** The board took the request and did not answer in time: nobody knows whether it did
 * what was asked. A board that is frozen, or out of reach without the connection closing. */
export class UnansweredError extends Error {}

// How long the board is waited for. It answers in milliseconds: past this, a person must
// be told that nothing came back instead of being left looking at a screen that says nothing.
export const COMMAND_TIMEOUT_MS = 5000;
// Activating a package stops what runs, reads and checks the package again and starts it:
// about a second for a show of 3000 clips on a laptop, several on a Pi. Waited for longer,
// so that a slow activation is not said as an order nobody knows the end of.
export const ACTIVATION_TIMEOUT_MS = 30000;
// Building the package of a project reads and checks all of it and then the package made:
// seconds for a large show on a Pi.
export const BUILD_TIMEOUT_MS = 60000;
// A project file may be megabytes, sent over the Wi-Fi of a phone and then unpacked and
// checked by the board.
export const UPLOAD_TIMEOUT_MS = 60000;
// The largest project file the board takes (docs/specs/projects-on-the-board.md). A larger
// one is not sent: the board would cut the connection while it arrives, and all a phone
// would know is that its request was lost.
export const MAX_PROJECT_BYTES = 8 * 1024 * 1024;

type Arguments = Readonly<Record<string, number | boolean | string>>;
const id = encodeURIComponent;

async function reach(address: URL, init: RequestInit, timeoutMs: number): Promise<Response> {
  const waiting = new AbortController();
  let late = false;
  const timer = setTimeout(() => {
    late = true;
    waiting.abort();
  }, timeoutMs);
  init.signal = waiting.signal;
  try {
    return await fetch(address, init);
  } catch (cause) {
    if (late) throw new UnansweredError("the board did not answer in time", { cause });
    throw new OfflineError("the board did not answer", { cause });
  } finally {
    clearTimeout(timer);
  }
}

async function send<T>(address: URL, init: RequestInit, timeoutMs: number): Promise<T> {
  const response = await reach(address, init, timeoutMs);
  // An unexpected failure may not be JSON: its HTTP status stands in for the code.
  const payload: unknown = await response.json().catch(() => null);
  if (response.ok) return payload as T;
  throw refusal(response, payload);
}

function refusal(response: Response, payload: unknown): ApiError {
  const error = payload as Partial<RefusalBody> | null;
  return new ApiError(
    response.status,
    error?.code ?? `http.${response.status}`,
    error?.params ?? {},
    error?.issues ?? [],
  );
}

/** What a board is asked through. */
export type Service = ReturnType<typeof serviceAt>;

/** The service at `address`, where a board serves its page: its API is under it. With no
 * address, the service that serves this page, wherever it puts both.
 *
 * A page is paired with the board that serves it by a cookie the browser keeps and this
 * code never sees. With another board it pairs as a program does: `token` is what that
 * board gave it (`pair`), sent with every request and offered to every WebSocket. */
export function serviceAt(address?: string, token?: string) {
  // Read at each request, not once: a page says where it is served only when it is there.
  const base = (): string => (address === undefined ? document.baseURI : address.replace(/\/*$/, "/"));
  const url = (path: string): URL => new URL(`api/${path}`, base());

  const paired = token === undefined ? undefined : { Authorization: `Bearer ${token}` };
  // A browser gives a WebSocket no headers: the token goes as one of the protocols offered.
  const protocols = token === undefined ? [] : [WS_PROTOCOL, WS_BEARER + token];

  function request<T>(method: string, path: string, body?: unknown, timeoutMs = COMMAND_TIMEOUT_MS): Promise<T> {
    const init: RequestInit = { method };
    if (paired !== undefined) init.headers = paired;
    if (body !== undefined) {
      init.headers = { ...JSON_HEADERS, ...paired };
      init.body = JSON.stringify(body);
    }
    return send<T>(url(path), init, timeoutMs);
  }

  function projectsUrl(replace: string | null): URL {
    const address = url("projects");
    if (replace !== null) address.searchParams.set("replace", replace);
    return address;
  }

  const api = {
    pairing: () => request<PairingBody>("GET", "pairing"),
    pair: (code: string, name: string) => request<PairedBody>("POST", "pairing", { code, name }),
    unpair: () => request<PairingBody>("DELETE", "pairing"),
    packages: () => request<PackagesBody>("GET", "package"),
    /** Run a package the board keeps, by its hash: the staged one, or the previous one to go
     * back to it. Everything stops first. */
    activatePackage: (hash: string) =>
      request<PackagesBody>("POST", "package/activate", { hash }, ACTIVATION_TIMEOUT_MS),
    devices: () => request<DeviceBody[]>("GET", "pairing/devices"),
    /** Forget a paired device: its token is worth nothing from now on. Answers with those left. */
    forgetDevice: (device: string) => request<DeviceBody[]>("DELETE", `pairing/devices/${id(device)}`),
    // Every command answers with the board's whole state after it.
    /** Ask an output for one of the actions of its driver, with the arguments it takes by
     * name. With a duration it is a test: the output goes to rest on its own after it. */
    ask: (output: string, action: string, args: Arguments = {}, durationMs: number | null = null) =>
      request<StateBody>("PUT", `outputs/${id(output)}`, { action, arguments: args, durationMs }),
    /** Give an output a person holds back to the sequences. */
    release: (output: string) => request<StateBody>("DELETE", `outputs/${id(output)}`),
    startSequence: (sequence: string) => request<StateBody>("POST", `sequences/${id(sequence)}/start`),
    stopSequence: (sequence: string) => request<StateBody>("POST", `sequences/${id(sequence)}/stop`),
    /** Give a variable a value, of its type and within its limits: the board checks both. */
    setVariable: (variable: string, value: number | boolean | string) =>
      request<StateBody>("PUT", `variables/${id(variable)}`, { value }),
    /** Make an event happen by hand: its automations act. */
    fireEvent: (event: string) => request<StateBody>("POST", `events/${id(event)}/fire`),
    projects: () => request<ProjectsBody>("GET", "projects"),
    project: (project: string) => request<ProjectBody>("GET", `projects/${id(project)}`),
    /** Give the board a project file. One it already keeps is replaced only when `replace`
     * is the revision it has now: the board refuses it otherwise, saying that revision. */
    storeProject: (file: Blob, replace: string | null = null) =>
      send<ProjectBody>(projectsUrl(replace), { method: "PUT", body: file, ...(paired && { headers: paired }) }, UPLOAD_TIMEOUT_MS),
    /** Change a project with an operation, made on the revision this device saw. */
    operate: (project: string, revision: string, operation: Operation) =>
      request<ProjectBody>("POST", `projects/${id(project)}/operations`, { revision, operation }),
    /** Build the package of a project as this device saw it, and leave it on the board to
     * be activated. Nothing that runs changes. */
    buildPackage: (project: string, revision: string) =>
      request<PackagesBody>("POST", `projects/${id(project)}/package`, { revision }, BUILD_TIMEOUT_MS),
    /** What a sequence of a project does started on its own, worked out by the board and
     * moving nothing (docs/specs/preview.md). */
    preview: (project: string, sequence: string) =>
      request<PreviewBody>("GET", `projects/${id(project)}/sequences/${id(sequence)}/preview`),
    /** The board profiles and the driver manifests of the version of Primum the board has. */
    hardware: () => request<KnownHardware>("GET", "hardware"),
    panic: () => request<StateBody>("POST", "panic"),
    releasePanic: () => request<StateBody>("DELETE", "panic"),
  };

  /** Where the board gives a project as its `.primum` file: the address of a link, which the
   * browser downloads by itself. Only of a service with no token (`archiveByLink`): a link
   * sends none. */
  const projectArchive = (project: string): string => url(`projects/${id(project)}/archive`).href;
  const archiveByLink = token === undefined;

  /** A project as its `.primum` file, asked for as everything else is: what a page paired
   * by a token downloads, since a link would be answered that it is not paired. */
  async function projectFile(project: string): Promise<File> {
    const init: RequestInit = { method: "GET", ...(paired && { headers: paired }) };
    const response = await reach(url(`projects/${id(project)}/archive`), init, UPLOAD_TIMEOUT_MS);
    if (!response.ok) throw refusal(response, await response.json().catch(() => null));
    const named = /filename="([^"]+)"/.exec(response.headers.get("Content-Disposition") ?? "");
    return new File([await response.blob()], named?.[1] ?? `${project}.primum`);
  }

  /** The WebSocket of the board's state: the current one on connect, then every new one. */
  function openStates(onState: (state: StateBody) => void, onClose: () => void): WebSocket {
    return openSocket(url("ws"), protocols, onState, onClose);
  }

  /** The WebSocket of the board's trace: what it keeps above entry `after` on connect (also
   * when that is nothing), then each new entry or entries as they are noted. */
  function openTrace(after: number, onBody: (body: TraceBody) => void, onClose: () => void): WebSocket {
    const address = url("trace/ws");
    address.searchParams.set("after", String(after));
    return openSocket(address, protocols, onBody, onClose);
  }

  return { api, projectArchive, archiveByLink, projectFile, openStates, openTrace };
}

/** The board this page talks to: the one that serves it, until `talkTo` says another. */
export let { api, projectArchive, archiveByLink, projectFile, openStates, openTrace } = serviceAt();

/** Talk to the board at `address` from now on, paired with it by `token`. Called before the
 * app starts and never after: what a screen holds of a board must not be shown, or sent,
 * as another's. To change boards the page starts over (`board.ts`). */
export function talkTo(address: string, token: string): void {
  ({ api, projectArchive, archiveByLink, projectFile, openStates, openTrace } = serviceAt(address, token));
}

function openSocket<T>(
  address: URL,
  protocols: string[],
  onMessage: (body: T) => void,
  onClose: () => void,
): WebSocket {
  address.protocol = address.protocol === "https:" ? "wss:" : "ws:";
  const socket = new WebSocket(address, protocols);
  socket.addEventListener("message", (event: MessageEvent<string>) => {
    onMessage(JSON.parse(event.data) as T);
  });
  socket.addEventListener("close", onClose);
  return socket;
}
