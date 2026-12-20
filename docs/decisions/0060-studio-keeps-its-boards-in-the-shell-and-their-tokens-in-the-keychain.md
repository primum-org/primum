# 0060. Studio keeps its boards in the shell and their tokens in the keychain, and only the page of its local board may ask for them

- Status: Accepted
- Date: 2026-12-15

## Context
Decision 0058 makes a board a connection of Primum Studio, paired as a program pairs and
with its token in the system's keychain; decision 0059 lets the page Studio shows, served
by its local board, use a board of the network with that token. Open: who keeps the list
of boards, who keeps their tokens, who may ask for them, and where a person sees them.

The page is the web UI of this repository, served by the local board at
`http://127.0.0.1:<port>`, a port chosen at each run. The keychain is reachable only from
the native shell, in its own repository (`primum-studio`). Until now the shell let no page
of a board ask it anything.

## Decision
- **The shell keeps the connections**: a file in the data folder of the app with the id,
  the name and the address of each board; and the token of each in the system's keychain
  (Credential Manager, Keychain, Secret Service), under the id of its connection. The
  token is never written to the file, so a copy of the data folder is no way into a board.
- **The page pairs; the shell keeps.** The page asks the board with the code as a program
  does (decision 0059) and gives the shell the address, a name and the token. A board
  already kept at the same address is the same connection, paired again: it keeps its id
  and takes the new token. The token goes to the keychain before the connection is
  written: no connection is ever kept with no token.
- **The shell lets in the page of its local board, and no other.** Once the local board
  answers, the shell gives the window a capability for that board's exact origin,
  `http://127.0.0.1:<port of this run>`, with the four commands of the connections:
  list, add, token, forget. Every other page, another port of the computer, `localhost`, a
  board of the network, may ask nothing. The page of the shell itself may ask only how the
  local board is doing.
- **An address is written one way**: `http` or `https`, a host, a port if any, nothing
  after it (`http://primum.local:8080`). What a person types with no scheme is plain HTTP,
  as a board speaks.
- **The shell refuses with a code and the system's words apart**
  (`connection.address_invalid`, `connection.unknown`, `connection.store_failed`,
  `connection.keychain_failed`). They are the shell's, not the board's: the web UI says
  them from its own section of the catalogs, not from `errors`.
- **The boards are beside the screens**, as a database client shows its connections: the
  local simulator first, always there, then each board with whether it still knows
  Studio, is to be paired again (the board forgot it, or the keychain lost the token), or
  is out of reach. A board is connected and forgotten there. In a browser there is no
  shell and nothing changes.
- **Forgetting a board is Studio's alone.** The board keeps Studio among its paired
  devices until it is forgotten there; the confirmation says so.

## Alternatives considered
- **The shell pairs, the page never sees a token.** The token would stay native, but the
  page needs it all the same to talk to the board (decision 0059), and the shell would
  need an HTTP client of its own for one request the web UI already makes.
- **Tokens in the file, or in the page's storage.** One copy of a folder, or a script of
  the page, and a board is someone else's. The keychain is what the system offers for it.
- **A capability for any page of `127.0.0.1`.** Any program of the computer that serves a
  page could then read the tokens of every board, if the window were ever sent there. The
  port of this run is known when the board answers, and is the one let in.
- **The page of the shell hosts the layout and shows the board's screens in a frame.** One
  page more to keep, and the screens of the web UI would live in a frame of another origin.

## Consequences
- The web UI has a module that asks the shell (`src/studio.ts`) beside the one that asks
  the board, with shapes written by hand: the shell lives in another repository.
- Opening a board of the network from the list, with its projects in the screens, is the
  next step: the screens still use the board that serves the page.
- A board that forgot Studio is said "pair it again"; pairing again keeps its place.
- On Linux the keychain is the desktop's Secret Service: a computer with none keeps no
  board, and says so.
