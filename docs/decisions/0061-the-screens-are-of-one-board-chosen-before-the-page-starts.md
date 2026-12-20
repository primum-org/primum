# 0061. In Studio the screens are of one board, chosen before the page starts

- Status: Accepted
- Date: 2026-12-20

## Context
Decision 0060 lists the boards of Primum Studio beside the screens. Open: how a board of
the network is opened in them. The screens are the web UI of this repository, served by
Studio's local board; they ask a board through one module (`src/api/client.ts`) and keep
what they know of it in a few others (the session and its WebSocket, the trace, what the
board knows of hardware, and what each screen holds while a person types).

The screens give orders: start a sequence, hold an output, stop everything. An order must
go to the board a person is looking at, and what is shown must be of that board.

## Decision
- **The page talks to one board at a time.** The board that serves it, unless it is told
  another before the app starts (`talkTo`), with the token that board gave Studio. It does
  not change while the page runs.
- **Opening another board starts the page over**, at its first screen. Nothing held of
  one board, a state, a project half typed, a connection, a request on its way, outlives
  the change: there is no state to carry and none to forget to clear. The address of a
  project of one board says nothing of another, so the address starts over too.
- **The window keeps which board, never its token.** The id of the connection, in the
  window's own storage, gone with the window: Studio opens on its local board. The token
  is asked of the shell at each start. A board the shell no longer keeps, or whose token
  it cannot give, is not opened, and stops being the one chosen.
- **Which board the screens are of is always in sight**, in the bar above them, and its
  row in the list of boards says so.
- **Only a board that has just said it knows Studio is opened.** One to be paired again or
  out of reach has no button to open it.
- **A board of the network is never paired from the pairing screen.** When the board the
  screens are of forgets Studio, the page goes back to the local board; the list of boards
  says "pair it again", and pairing there is what keeps the new token (decision 0060).
- **A project is downloaded by a request**, not by a link, from a board the page is
  paired with by a token: a link sends none. The file is handed to the browser as a
  download, named as the board names it.

## Alternatives considered
- **Each screen is given its service**, and the session is made anew when the board
  changes, with no reload. Every module that keeps something of a board would have to
  clear it, and one that did not would show, or send, to the wrong board. Right for
  showing two boards side by side, which the layout does not do yet.
- **A window per board.** Nothing to clear either, but the shell would give its capability
  to several windows and the list of boards would be in each.
- **The token in the address of the download link.** It would stay in the history of the
  browser and in the board's log.

## Consequences
- The screens need no change to show a board of the network: they import what they
  always did from the client.
- Changing boards costs a reload, a fraction of a second from the local board.
- Tabs with several boards open at once are a later step, and will need the screens to be
  given their service.
- What a person was typing in a project is lost when another board is opened, as when the
  page is reloaded.
