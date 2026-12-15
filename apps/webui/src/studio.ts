// Primum Studio, when this page is shown in it: the shell around the page of its local
// board keeps the boards of the network it is paired with, and their tokens in the
// system's keychain (decision 0060). A page served to a phone or a browser has no shell.
//
// The shapes are the shell's, not the board's, so they are written here: the shell lives
// in its own repository (primum-studio) and this is the one place that asks it.

/** A board of the network Studio is paired with. Its token is asked for apart. */
export interface Connection {
  readonly id: string;
  readonly name: string;
  /** Where the board serves its page, as `http://primum.local:8080`. */
  readonly address: string;
}

/** Why the shell did not do what it was asked: a code, and the system's words apart. */
export class ShellRefusal extends Error {
  constructor(
    readonly code: string,
    readonly detail: string,
  ) {
    super(code);
  }
}

/** What the page asks the shell. */
export interface Shell {
  connections(): Promise<Connection[]>;
  /** Keep a board this page has just paired with, and the token it gave. A board kept at
   * the same address is the same connection, paired again. */
  add(name: string, address: string, token: string): Promise<Connection>;
  /** The token of a connection; null if the keychain no longer has it. */
  token(id: string): Promise<string | null>;
  /** Forget a connection and its token. Answers with those left. */
  forget(id: string): Promise<Connection[]>;
}

type Invoke = (command: string, args?: Record<string, unknown>) => Promise<unknown>;
interface TauriWindow {
  readonly __TAURI__?: { readonly core?: { readonly invoke?: Invoke } };
}

/** The shell this page is shown in, or null in a browser. The shell lets the page of its
 * local board ask, and no other: a board of the network shown in a browser finds none. */
export function studioShell(): Shell | null {
  const invoke = (window as TauriWindow).__TAURI__?.core?.invoke;
  return invoke === undefined ? null : shellOf(invoke);
}

export function shellOf(invoke: Invoke): Shell {
  async function ask<T>(command: string, args?: Record<string, unknown>): Promise<T> {
    try {
      return (await invoke(command, args)) as T;
    } catch (failure) {
      throw refusalOf(failure);
    }
  }
  return {
    connections: () => ask<Connection[]>("connections"),
    add: (name, address, token) => ask<Connection>("connection_add", { name, address, token }),
    token: (id) => ask<string | null>("connection_token", { id }),
    forget: (id) => ask<Connection[]>("connection_forget", { id }),
  };
}

// The shell refuses with `{code, detail}`; anything else (a command it does not have, a
// page it does not let in) is said with the words it came with.
function refusalOf(failure: unknown): ShellRefusal {
  if (typeof failure === "object" && failure !== null && "code" in failure) {
    const { code, detail } = failure as { code: unknown; detail?: unknown };
    return new ShellRefusal(String(code), typeof detail === "string" ? detail : "");
  }
  return new ShellRefusal("connection.shell_failed", String(failure));
}
