# primum-runtime

The service that runs on Linux boards. It executes deployment packages from `primum-core`.

- Talks to hardware only through the HAL (`primum_runtime.hal`, decision 0010): get one with
  `create_hal(simulate=..., board=...)` and keep it in a `with` block. A HAL drives one board
  (`board.load_board("rpi4b")`, from the profiles of `boards/`): it only hands out the GPIOs
  the profile lists, simulated or not. Everything is claimed at once (`hal.claim(Claim(...))`,
  decision 0015): one request per chip, inputs with edge events, PWM through sysfs. Every HAL
  has a simulated implementation, and tests use it; tests that need a real board are marked
  `@pytest.mark.hw`.
- `gpiod` is imported only by `hal/gpiod_hal.py` (`just arch` enforces it).
- The service runs a deployment package (`--package`, decision 0025): `package.load_package`
  reads it with `core` and checks it against the drivers and the board before anything is
  claimed, and refuses it whole. A package is never trusted for having a right hash. Elements
  are asked for by their id (`ElementConfig.key`), never by their name.
- Packages are stored and then activated through the API (decision 0033): `deployed` keeps
  them on disk, `api.deploy.Deployment` has what runs and swaps it (close everything, open a
  new HAL, a new `Controller`). Nothing keeps a controller across requests: ask
  `app.state.deployment.controller`. The trace and the broadcaster are the service's.
- Projects are kept apart from packages (decision 0038, `docs/specs/projects-on-the-board.md`):
  `projects.Projects` keeps each as one `.primum` file and changes it only through
  `primum_core.operations`; a change states the revision it saw. `api.projects.ProjectStore`
  calls it off the event loop, one change at a time. Nothing there touches what runs.
- Every JSON body is cut at 64 KiB before FastAPI parses it (`api.limits.BodyLimit`,
  decision 0039): a route that takes a file reads it with `api.uploads.read_body` and is
  listed in `UPLOADS` (`api/app.py`).
- Every route of the API asks for a paired device (decision 0034, `docs/specs/pairing.md`):
  `routes.router` has the dependency, so a new route there is behind it; a route anywhere
  else must ask for it too, and `test_pairing.py` lists them all. `pairing` keeps the code
  and the devices; say "pairing code", never PIN: a pin is where an element is wired.
- The controller is the arbiter of every output (decision 0026): panic, then what a person
  asked (manual control or a test), then the sequences, as `engine.Engine` says. The engine
  touches no hardware and reads no clock; a test holds it to `core`'s oracle. Nothing writes
  an output but `Controller._settle` and a person's command.
- Automations act when an input changes (`Controller.read_inputs`) or an event is fired
  (`fire_event`, decision 0029): `primum_core.automations` says which, the controller does
  their actions (sequences through the engine, variables). An automation never writes an
  output, and nothing acts while panic is on.
- Schedules happen by the time of day (decision 0030): the controller is given a clock
  (`wall`) that tells the time only when it can be trusted, looks once a minute from
  `expire`, and asks `primum_core.schedules` what happened since. Nothing else reads the
  time of day, and no duration uses it.
- Persistent variables (decision 0031): `stored` reads and writes their values in the data
  directory, for one project. The controller starts from them (`kept`) and never touches the
  disk; `api.saving.VariableSaver` writes a second after a change, off the event loop, and
  on shutdown.
- The controller notes what it decides in `Controller.trace` (decision 0032,
  `primum_runtime.trace`): a kind and params, never text, and the entry that led to it. A
  new kind of decision adds its entry, and its row in `docs/specs/trace.md`.
- Elements are driven through drivers (`primum_runtime.drivers`, decision 0019): one per
  element type, made from the element, its manifest (`drivers/`) and the limits of its board.
  The HAL's specs have no defaults: a driver gives every option. A new driver comes with its
  manifest and its tests against the simulated HAL.
- Layers: `cli` and `safe` → `api` → `config` → `projects` → `deployed` → `package` → `board` → `control` → `engine` → `drivers` →
  `declared` → `hal` → `systemd` → `errors`; each imports only
  the ones below it, and FastAPI, uvicorn and pydantic stay in `api` and `cli` (`just arch`,
  decision 0011).
  The API commands outputs through `control.Controller`, never through the HAL or a driver.
- API handlers are `async`: they all run on the event loop's thread, so `control` needs no locks.
- Never run `hw` tests or drive lines on a Pi that runs other GPIO software: the kernel does not
  see lines driven through `/dev/gpiomem`, so a "free" pin may have a relay on it (decision 0010).
- Errors are `PrimumError(ErrorCode.X, params)` (decision 0009), never text. System text (for
  example `strerror`) goes in a `detail` param. A new code goes in `ErrorCode` and in both
  catalogs in `i18n/` (`test_catalogs.py` checks it).
- The web UI (`apps/webui`, decision 0035) is the service's only page, served at `/` from
  `webui/`, where `just ui-build` puts it: not in the repository, and a service without it
  starts all the same, with its API and no page. A body of the API that changes changes
  `apps/webui/openapi.json` (`just gen`).
- `generated/boards/` and `generated/drivers/` are copies of the board profiles and the
  driver manifests, made by `just gen`: never edit them, edit the source and regenerate.
- Safety first: every output has a safe state applied on start, stop, crash and panic. A
  crash is covered from outside the process (decision 0020, `docs/specs/safety.md`): the
  service declares what it claims in its data directory before claiming it
  (`primum_runtime.declared`), and systemd runs `primum-safe` (`primum_runtime.safe`) after
  every stop. Anything new that the service claims must be declared.
- Measure durations with a monotonic clock. Wall-clock time only for schedules, and only
  when it is known to be reliable (the Pi 4 has no RTC).
- Writable paths are configurable and default to `/data` (the root filesystem becomes
  read-only in the Primum OS image).
- Only the hardware manager may write to `/boot/firmware`. The one exception, until it exists,
  is `enable_pwm` in `image/provision.sh` for the development Pi: not a precedent.
