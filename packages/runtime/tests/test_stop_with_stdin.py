"""A service started with ``--stop-with-stdin`` stops when its standard input is closed: by
who started it, or by the system when that program dies. As a real process, on every system.
"""

import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from collections.abc import Iterator
from pathlib import Path

import pytest

from primum_runtime import cli
from primum_runtime.config import parse_config

TIMEOUT_S = 15
STOPPED = "Application shutdown complete"
CLOSED = "standard input is closed"


def _free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port: int = probe.getsockname()[1]
        return port


def _answers(port: int) -> bool:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/status", timeout=1):
            return True
    except (urllib.error.URLError, OSError):
        return False


def _start(tmp_path: Path, *options: str) -> tuple[subprocess.Popen[bytes], int, Path]:
    port = _free_port()
    log = tmp_path / "log.txt"
    command = [sys.executable, "-m", "primum_runtime", "--simulate", "--no-pairing"]
    with log.open("wb") as written:
        process = subprocess.Popen(  # noqa: S603 (fixed command, this interpreter)
            [*command, "--port", str(port), "--data-dir", str(tmp_path / "data"), *options],
            stdin=subprocess.PIPE,
            stdout=written,
            stderr=written,
        )
    deadline = time.monotonic() + TIMEOUT_S
    while not _answers(port):
        if process.poll() is not None or time.monotonic() > deadline:
            process.kill()
            pytest.fail(f"the service did not start: {log.read_text()}")
        time.sleep(0.05)
    return process, port, log


@pytest.fixture
def started(tmp_path: Path) -> Iterator[tuple[subprocess.Popen[bytes], int, Path]]:
    process, port, log = _start(tmp_path, "--stop-with-stdin")
    try:
        yield process, port, log
    finally:
        process.kill()
        process.wait(TIMEOUT_S)


def test_the_option_is_off_unless_asked_for() -> None:
    assert parse_config(["--simulate"], {}).stop_with_stdin is False
    assert parse_config(["--simulate", "--stop-with-stdin"], {}).stop_with_stdin is True
    assert parse_config(["--simulate"], {"PRIMUM_STOP_WITH_STDIN": "1"}).stop_with_stdin is True
    assert parse_config(["--pin", "17", "--stop-with-stdin"], {}).stop_with_stdin is True


def test_closing_standard_input_stops_the_service_as_it_should(
    started: tuple[subprocess.Popen[bytes], int, Path],
) -> None:
    process, port, log = started
    assert process.stdin is not None

    process.stdin.close()

    assert process.wait(TIMEOUT_S) == 0  # stopped by itself, with everything safe
    assert not _answers(port)
    said = log.read_text()
    assert CLOSED in said
    assert STOPPED in said


def test_what_is_written_to_standard_input_does_not_stop_it(
    started: tuple[subprocess.Popen[bytes], int, Path],
) -> None:
    process, port, _ = started
    assert process.stdin is not None

    process.stdin.write(b"anything\n")
    process.stdin.flush()
    time.sleep(0.5)

    assert process.poll() is None
    assert _answers(port)


def test_without_the_option_a_closed_standard_input_stops_nothing(tmp_path: Path) -> None:
    process, port, _ = _start(tmp_path)
    try:
        assert process.stdin is not None
        process.stdin.close()
        time.sleep(0.5)

        assert process.poll() is None
        assert _answers(port)
    finally:
        process.kill()
        process.wait(TIMEOUT_S)


class _Server:
    should_exit = False


class _Closed:
    """A standard input with nothing more to read."""

    def __init__(self) -> None:
        self.buffer = self

    def read(self, size: int) -> bytes:
        return b""


@pytest.mark.parametrize("stdin", [_Closed(), None])
def test_a_service_that_does_not_stop_in_time_is_ended_as_it_is(
    monkeypatch: pytest.MonkeyPatch, stdin: _Closed | None
) -> None:
    ended = threading.Event()
    monkeypatch.setattr(sys, "stdin", stdin)  # none at all is one that is closed
    monkeypatch.setattr(cli, "_end_as_it_is", ended.set)
    server = _Server()

    cli._watch_stdin(server, 0.01)  # pyright: ignore[reportPrivateUsage, reportArgumentType]

    assert server.should_exit is True  # asked to stop as it should, first
    assert ended.wait(TIMEOUT_S)
