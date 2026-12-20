# Pairing

Who may use the API of a board. Decision 0034.

A board has a **pairing code**: six digits, made at random the first time the service or
`primum-pairing` asks for it. A device that gives the code is **paired**: it gets a token and
sends it with every request from then on. A device that is not paired is shown nothing and
commands nothing, panic included.

It is called a pairing code, not a PIN, in the API, the code and the texts: a pin is where
an element is wired.

## What is asked of whom

| Request | Without pairing |
|---|---|
| The page and its files (`/`) | Served: it is where the code is typed |
| `GET /api/pairing`, `POST /api/pairing` | Answered |
| Every other route under `/api`, whatever it does | `pairing.required` (401) |
| The WebSockets (`/api/ws`, `/api/trace/ws`) | Not opened: closed with 1008 before anything is sent |

A device says who it is in one of two ways, and the service takes either:

- the cookie `primum_session`, which a browser keeps: `HttpOnly` (the page's code never
  reads it), `SameSite=Strict` (a page of another site cannot make the browser send it, in a
  request or in a WebSocket), kept 400 days and given again each time the page asks
  `GET /api/pairing`, so a device in use never runs out;
- `Authorization: Bearer <token>`, for a program. It wins over the cookie.

A request that says where it comes from (`Origin`, which a browser sends with every request
to another origin and with every WebSocket) must come from the service's own page:
`request.origin_refused` (403), or a WebSocket that is not opened. `SameSite` tells sites
apart, not ports, so without it a page served from another port of the board could use the
cookie of a paired browser. A program sends no `Origin`.

## A page of this computer

One page of another origin is let in (decision 0059): a page served by the computer its
browser runs on. Its origin has `127.0.0.1` or another loopback address, `localhost` or a
name under it, as its host, with any scheme and port: the window of Primum Studio, a
development server. It is a program of that computer and pairs as one.

- It gives the code to `POST /api/pairing` and takes its token from the answer. The
  browser keeps no cookie of it.
- It sends the token with every request, `Authorization: Bearer <token>`.
- It opens a WebSocket offering two protocols, `primum` and `primum.bearer.<token>`: a
  browser gives a WebSocket no headers. The service opens it with `primum`. One that
  offers no token, or a wrong one, is not opened.
- The cookie of a paired browser is no use to it: a request of that origin that comes
  with the cookie alone is refused, `request.origin_refused`.

The service tells the browser so, for requests under `/api/` that name such an origin: it
answers the leave a browser asks before a request (`OPTIONS`, 204) and marks its answers,
refusals included, with `Access-Control-Allow-Origin: <that origin>`. It allows the methods
of the API and the headers `Authorization` and `Content-Type`, lets `Content-Disposition`
be read, and never sends `Access-Control-Allow-Credentials` nor
`Access-Control-Allow-Private-Network`.

A page of any other origin is told nothing and refused as above, with or without a token:
a browser does not let it read an answer, nor send a token or a JSON body.

The service does not describe its API: FastAPI's `/docs`, `/redoc` and `/openapi.json` are
off. An error never says where the board keeps its files: the path is logged, not answered.

A token does not expire: a device stays paired until it is forgotten or the code is renewed.
What a forgotten device has open is closed, with 1008: both WebSockets at once when it is
forgotten through the API, and within 2 s (a beat of the state) when the code is renewed
from the board, which this service only learns by looking: it looks every beat by the
clock, however many states are said meanwhile.
A board has no clock to trust for an expiry (the Pi 4 has no RTC), and an installation
touched once a year should not ask for the code again.

## The API

| Request | Does | Refused |
|---|---|---|
| `GET /api/pairing` | `{required, device}`: whether the service asks for pairing, and the device that asks (`{id, name, current}`) or `null` | |
| `POST /api/pairing` with `{"code": "123456", "name": "…"}` | Pairs: `{token, device}`, and the cookie. The token is told this once. `name` (optional, 64 characters) is what the device calls itself | `pairing.code_wrong` (403, `left`); `pairing.locked` (429, `seconds`); `pairing.unwritable`, `pairing.unreadable` (500) |
| `DELETE /api/pairing` | Forgets the device that asks | |
| `GET /api/pairing/devices` | The paired devices | |
| `DELETE /api/pairing/devices/{id}` | Forgets one: its token is worth nothing from now on. Answers with those left | `pairing.device_unknown` (404, `id`) |

## Wrong codes

After 5 wrong codes in a row no code is taken for 5 minutes, the right one neither
(`pairing.locked`, with the seconds left). Each such wait in a row is twice the one before
(5, 10, 20 minutes…) up to a day; a right code sets the tries and the wait back. A wait
that did not grow would let a patient program try every code in under two years, and the
code does not change by itself. As it is, the first day gives it some 40 tries and each day
after 5: half the codes take some 270 years. The count is the service's, in memory, for
everyone at once:

- whoever reaches the port can keep new devices from pairing by sending wrong codes, for up
  to a day at a time. Paired devices are not affected;
- restarting the service sets the count back, which takes being on the board.

## On the board

Everything is one file in the data directory, `pairing.json`, that only its owner reads:
the code (the board has to show it) and, of each device, its id, its name and the SHA-256
of its token. Whoever reads the file learns the code, but cannot pass for a paired device.
It is written whole and renamed into place.

`primum-pairing` shows the code; `primum-pairing --renew` makes a new one and forgets every
device (a board that changes hands, a device lost with nobody left to forget it from). Run
as root, it hands the file to the owner of the data directory, so the service still reads
it. The service reads the file at every question: a renewed code unpairs a running service
at once.

A file that does not say what it should pairs nobody, and the board gets a new code. A file
that is there and cannot be read (its permissions, the card) is left as it is, and every
request that needs it is answered `pairing.unreadable` (500): taking it for missing would
let anyone, with any wrong code, forget every device and change the code.

Run without the right to read the data, `primum-pairing` says so and to run it as root.

On Windows, where the simulated service runs on a person's computer, there are no such
owners and no root: the file is read by whoever may read the folder it is in, and nothing
is handed to anyone. A data directory there is to be a folder of the person's own.

## Without pairing

`--no-pairing` (`PRIMUM_NO_PAIRING=1`) starts a service that asks for nothing: for a laptop
with a simulated HAL, and for tests. It says so when it starts, `GET /api/pairing` answers
`required: false`, and pairing with it is refused (`pairing.off`, 409). A board is never
run like that: `provision.sh` does not write it.

## With a session token

A service started with `PRIMUM_SESSION_TOKEN` in its environment is a part of the program
that started it, on a person's computer: Primum Studio and its local board. It has no code
and keeps no devices. It lets in whoever sends that token, as a paired device sends its
own (the `primum_session` cookie, or `Authorization: Bearer`), and nobody else; a request
that says where it comes from must still come from the service's own page.

- The token is made at random by the program for each run, at least 32 characters; a
  shorter one is refused when the service starts. It is told in the environment and has no
  option: a command line is read by every user of the computer.
- `GET /api/pairing` answers `required: false` to its holder and `required: true` to anyone
  else, who cannot pair: `pairing.off` (409), as are the routes of devices.
- It takes the place of pairing, with or without `--no-pairing`, and `pairing.json` is
  neither read nor written.

## Not yet

- The traffic is plain HTTP on the local network: whoever listens to it reads the code as it
  is typed and the token after. HTTPS on a board with no name of its own is not solved here.
- Showing the code without a shell on the board (a screen, a label, the first-boot wizard):
  phase 7.
- Roles: every paired device may do everything.
