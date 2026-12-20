// Which board the screens are of, in Primum Studio: its local board, which serves this
// page, or a board of the network it is paired with (decision 0061). It is chosen before
// the app starts and does not change while it runs: to open another the page starts over,
// so that nothing a screen holds of one board is shown, or sent, as another's.

import { talkTo } from "@/api/client";
import type { Connection, Shell } from "@/studio";

// The id of the connection, for this window and no longer. Never its token: the shell is
// asked for it at each start.
const KEY = "primum.studio.board";

let shown: Connection | null = null;

/** The board of the network the screens are of; null for the board that serves the page. */
export const opened = (): Connection | null => shown;

/** Before the app starts: talk to the board chosen for this window, if the shell still
 * keeps it and its token. Otherwise the screens are of the board that serves the page. */
export async function openChosen(shell: Shell | null): Promise<void> {
  const chosen = sessionStorage.getItem(KEY);
  if (shell === null || chosen === null) return;
  try {
    const connection = (await shell.connections()).find((each) => each.id === chosen);
    const token = connection === undefined ? null : await shell.token(connection.id);
    if (connection !== undefined && token !== null) {
      talkTo(connection.address, token);
      shown = connection;
      return;
    }
  } catch {
    // The shell would not say: the board cannot be opened, and the list of boards says why.
  }
  sessionStorage.removeItem(KEY);
}

/** Show the screens of a connection, or of the local board with null: the page starts
 * over, at its first screen, since an address of a project of one board says nothing of
 * another. */
export function open(connection: string | null, restart: () => void = startOver): void {
  if (connection === null) sessionStorage.removeItem(KEY);
  else sessionStorage.setItem(KEY, connection);
  restart();
}

/** Go back to the local board if the screens are of a board of the network, and say
 * whether they were: a board that no longer knows Studio is paired again from the list of
 * boards, where its token is kept, not from the pairing screen. */
export function leave(restart: () => void = startOver): boolean {
  if (shown === null) return false;
  open(null, restart);
  return true;
}

function startOver(): void {
  history.replaceState(null, "", `${location.pathname}${location.search}#/`);
  location.reload();
}

/** For tests: as a page that has just started. */
export function forgetOpened(): void {
  shown = null;
}
