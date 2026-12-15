# 0058. Primum Studio is a Tauri window around the simulated service, free, with a licence notice

- Status: Accepted
- Date: 2026-12-15

## Context
The desktop app has been foreseen since the start: the glossary names it, the architecture
puts `primum-core` in it "as a sidecar" and the web UI "inside Tauri", decision 0001 keeps
Rust for its native side, and decision 0034 made the token a program sends with it in mind.
Nothing said how it is put together, what it runs when no board is at hand, how it is paid
for, or where its code lives, given that decision 0002 keeps paid things out of this
repository.

What a person wants from it is what a database client gives: the boards on the left, as
connections; the projects on the disk of the computer; a project open in tabs; and a
project sent to a board when it is ready. And to make and try a project with no board.

The largest risk was tried first: whether the service, simulated, runs on Windows as a
board would. It did not (it started, and could keep no project), for three small reasons
that are fixed (#70). With them it stores a project, builds its package, activates it and
runs it, and finds all of it again after being killed.

## Decision
- **Studio is a window made with Tauri v2**, with three parts:
  - a **native shell** in Rust, kept thin: the window, menus, file dialogs, the system's
    keychain, the licence and the updates. It is the only new native code;
  - the **service of this repository, simulated**, as a process the shell starts
    (a Tauri sidecar): `primum-runtime --simulate` with `primum-core`, frozen into one
    program per platform. It listens on `127.0.0.1` only, on a port the shell chooses,
    and keeps its data in a folder of the user (`--data-dir`);
  - the **web UI of this repository** (`apps/webui`), built into the installer, in a
    layout for a wide screen.
- **The simulated service is a board like any other**: "the local simulator", always
  there. The web UI talks to it through the same API as to a Pi, so a screen written for
  the phone works in Studio, and what is simulated is what a board would do. Nothing of
  the engine is written twice.
- **A board is a connection**, as a database is in such a client. Studio pairs with a
  board as a program does (decision 0034): the code once, then a token as
  `Authorization: Bearer`, kept in the system's keychain and nowhere else.
- **The web UI is told which service it talks to**, one per connection, in place of
  taking it from the address of its page.
- **A project gets to a board as decision 0053 says**: given to the board naming its
  revision (0038), prepared there, and activated by a press. Studio adds no second way,
  and nothing moves hardware without that press.
- **The shell lives in a repository of its own, `primum-studio`, and is not Apache-2.0.**
  Everything else Studio is made of stays here and stays Apache-2.0: `core`, the runtime,
  the web UI, the CLI, the boards and the drivers.
- **Studio is whole and free, and says at each start that it has no licence.** The notice
  is closed with one press, at once: no countdown, nothing held back. The title of the
  window says "(unlicensed)". Use by a company or for paid work asks for a licence, one
  per seat; that is said by the terms of use, not enforced by the program. With a licence
  the notice is gone and the window says who it is registered to. Nothing else changes.
- **A licence is a file, signed with Ed25519, checked with no network**: the public key
  is in the shell. It says who holds it, how many seats, and until when updates are
  included. Studio sends nothing anywhere to find out who uses it.
- **The service on a board and its web UI are free and show no notice, ever.** The
  licence is of Studio only.
- **Studio is installed from signed installers and updates itself** with Tauri's updater,
  from the releases of its repository. The sidecar is updated with it, never apart.
- **One board per project still.** A project of several boards waits for the compiler to
  split it (`package.several_boards` today) and for the runtimes of microcontrollers,
  which stay after version 1.
- **Studio stays out of version 1** (`docs/vision.md`). Its first step, a window that
  opens an example and simulates it on Windows, needs nothing of phases 6 to 8 and is
  made beside them.

Not decided here, and each a note of its own when it is: who counts as a company and
what a seat costs; whether the shell is closed or only readable; which platforms the first
release is for; and who sells the licence.

## Alternatives considered
- **Electron**: one browser on every platform, against three WebViews to try. It brings
  its own Chromium, some 80 to 100 MB before Python, and Tauri was already chosen
  (0001). It would win only if WebKitGTK made the web UI unusable on Linux.
- **A sidecar with `core` alone and an API written for Studio**: a second API to keep
  equal to the board's, and a simulator that is no longer the engine. It was the way out
  had the service not run on Windows.
- **A Python carried whole, with an environment, in place of a frozen program**: plainer
  to look into, and hundreds of files to sign one by one.
- **`core` rewritten in Rust or TypeScript for the desktop**: two implementations of the
  rules of a project, which is what `core` exists to prevent.
- **Paid features, or a trial that ends**: a person at home meets a wall, and with the
  rest of Studio under Apache-2.0 the wall is one build away from gone. What a company
  pays for is being in order and an invoice, which a notice asks for as well as a lock.
- **A licence checked online, or an account**: Primum works with no Internet, and that
  is a principle (`docs/vision.md`). Counting seats online can come later, by choice.
- **The shell in this repository**: decision 0002 says what is paid for is not hidden
  here, and under Apache-2.0 the notice would be anyone's to remove and ship under the
  same name.

## Consequences
- `primum-runtime`, simulated, must go on working on Windows and macOS: it is part of a
  product there now, not only of a Raspberry Pi. Its tests do not run on Windows yet (52
  of them fail there, none of what Studio uses), and macOS is not tried.
- The architecture said the runtime did not run in Studio. It does, simulated; its table
  says so now.
- The local service is started with `--no-pairing`, so whoever reaches its port on the
  computer commands it. It is simulated and listens on the computer only, but it holds
  the person's projects: the shell is to give it a secret made for each run, which the
  service must learn to ask for. Pairing as boards do it does not work on Windows
  (it asks who owns the file, as Linux tells it).
- `apps/webui/src/api/client.ts` changes to take the address of a service; that also
  serves whoever puts the web UI in front of several boards.
- Anyone may build a Studio with no notice from what is public here and a shell of their
  own. That is accepted: the name is what is kept, so "Primum" is to be registered, and
  a fork cannot be called Primum Studio.
- When others contribute to this repository, what decision 0002 says of a CLA matters
  sooner, since a product that is sold is built on it.
- Three WebViews (WebView2, WKWebView, WebKitGTK) show a web UI tried in browsers. They
  are to be tried from the first build, WebKitGTK above all.
- A frozen Python is what antivirus programs on Windows take for a threat most often.
  Installers are signed, which costs a certificate for Windows and a developer account
  for macOS; Nuitka is the second try if signing is not enough.
- The key that signs updates cannot be lost: a Studio already installed takes updates
  signed by no other. It is kept outside GitHub too.
- Until traffic to a board is encrypted, Studio connects to boards on the local network
  only, as a phone does: decision 0034 says what can be read on the way.
