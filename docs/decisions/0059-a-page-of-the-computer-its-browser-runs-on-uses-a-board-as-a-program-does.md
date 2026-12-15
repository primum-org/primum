# 0059. A page of the computer its browser runs on uses a board as a program does

- Status: Accepted
- Date: 2026-12-15

## Context
Primum Studio shows a board as a connection (decision 0058). Its window is a web view on
the page of its local board, served from `http://127.0.0.1:<port>`: to that page, a board
on the network is another origin.

A browser lets a page read only what its own origin serves, unless the service says
otherwise, and the service said nothing: an answer could not be read, and a request with a
JSON body or a token was not even sent. With pairing on, a request that names another
origin is refused besides (`request.origin_refused`, decision 0034), and a WebSocket opened
from a page cannot send `Authorization: Bearer`. So Studio could reach its local board and
no other.

Both refusals are there for a reason. The cookie of a paired browser is sent by the
browser, not by the page: a page of another origin must not be able to use it. And a page
of any site a person visits must not reach a board on their network at all, not to command
it and not to try codes against it.

## Decision
- **A page served by the computer its browser runs on is a program of that computer.**
  Its origin says so: `127.0.0.1` and the other loopback addresses, `localhost` and the
  names under it, whatever the scheme and the port. `Origin` is written by the browser,
  never by the page, and `null` (a file, a sandboxed frame) is nobody's.
- **Such a page uses the API as a program does**: it pairs with the code and gets its
  token in the answer, and sends it with every request as `Authorization: Bearer`. The
  browser is told it may (the headers of CORS, for that origin).
- **The cookie never crosses origins.** The browser is not told to send it
  (no `Access-Control-Allow-Credentials`), and a request of another origin that comes with
  the cookie alone is refused as before.
- **A WebSocket sends the token as one of the protocols it offers**: `primum`, which the
  service opens it with, and `primum.bearer.<token>`. It is the one place a page can put
  it: a browser gives a WebSocket no headers.
- **A page of any other origin is told nothing and is refused, as before**, token or no
  token: a site of the internet, another computer of the network, another port of the
  board. The service does not answer a browser's question about reaching into a private
  network either (`Access-Control-Allow-Private-Network`).
- **It is so for every service**, paired, with a session token or with nothing asked: the
  rule is about who the page is, not about what the service asks of it.

## Alternatives considered
- **Any origin, with a token** (`Access-Control-Allow-Origin: *`). A token is not sent by
  the browser on its own, so nothing rides on a pairing. But any site a person visits
  could then give wrong codes to the boards of their network and keep everyone from
  pairing for up to a day, and read from a service run without pairing. A page of the
  computer itself can do nothing a program there could not already do.
- **A list of origins the board is told to allow.** The page of Studio is served from a
  port chosen at each start; and a person would have to set it on every board.
- **Studio's shell makes the requests, not its page.** Nothing changes on the board, but
  the web UI would talk through the shell to a network board and directly to the local
  one: two ways to do one thing, and every request and both WebSockets carried through
  commands of the shell.
- **The token in the address of the WebSocket.** Addresses are written to logs.
- **A ticket for each WebSocket**, asked for with the token and used once. One more route
  and something to keep, for what a protocol name does.

## Consequences
- Studio can pair with a board of the network and use it from its window. The web UI's
  client takes the token of a board (`serviceAt(address, token)`); its screens still use
  the one service of the page, until Studio's layout gives each connection its own.
- A program of the computer that serves a page (a development server on `localhost`) can
  use a board the same way, if a person gives it the code. It could before, without the
  page.
- Whoever can run a program on a person's computer could always pair with a board given
  its code. Now a page served there can too; a page that is only opened there cannot.
- The link that downloads a project file sends no token: from another origin it is
  refused. Studio's layout must ask for the file with the token and save it itself.
- Decision 0034's "a browser's request must come from the service's own page" now has
  this one exception, and its reason stands: the cookie is for that page only.
