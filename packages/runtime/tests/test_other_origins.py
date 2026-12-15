"""Pages of another origin: one of the computer its browser runs on may use the API, as
the program it is; a page of any other site is told nothing."""

from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from primum_runtime.api import create_app
from primum_runtime.api.origins import of_this_computer
from primum_runtime.api.pairing import COOKIE
from primum_runtime.config import parse_config
from primum_runtime.pairing import Pairing

PIN = 17
STUDIO = "http://127.0.0.1:49152"  # the page of a local board, as Primum Studio shows it
ELSEWHERE = "https://example.com"


@contextmanager
def _service(data_dir: Path, *options: str) -> Generator[TestClient]:
    arguments = ["--simulate", "--pin", str(PIN), "--data-dir", str(data_dir), *options]
    with TestClient(create_app(parse_config(arguments, {}))) as client:
        yield client


def _pair(client: TestClient, data_dir: Path, origin: str | None = None) -> str:
    """Pair with the board's code, as a page of ``origin`` would: the token, from the body."""
    code = Pairing(data_dir, lambda: 0.0).code()
    headers = {} if origin is None else {"Origin": origin}
    response = client.post("/api/pairing", json={"code": code, "name": "studio"}, headers=headers)
    assert response.status_code == 200
    token: str = response.json()["token"]
    client.cookies.clear()  # a browser keeps no cookie of another origin's answer
    return token


@pytest.mark.parametrize(
    ("origin", "local"),
    [
        ("http://127.0.0.1:49152", True),
        ("http://127.0.0.1", True),
        ("http://127.8.9.10:1", True),
        ("http://localhost:5173", True),
        ("http://[::1]:8080", True),
        ("tauri://localhost", True),
        ("http://tauri.localhost", True),
        ("https://example.com", False),
        ("http://192.168.1.20:8080", False),
        ("http://primum.local:8080", False),
        ("http://localhost.example.com", False),
        ("http://127.0.0.1.example.com", False),
        ("http://notlocalhost", False),
        ("null", False),
        ("", False),
        ("http://[not-an-address", False),
    ],
)
def test_a_page_is_of_this_computer_by_the_host_of_its_origin(origin: str, local: bool) -> None:
    assert of_this_computer(origin) is local


def test_a_browser_is_given_leave_for_a_page_of_this_computer(tmp_path: Path) -> None:
    asking = {
        "Origin": STUDIO,
        "Access-Control-Request-Method": "PUT",
        "Access-Control-Request-Headers": "authorization,content-type",
    }
    with _service(tmp_path) as client:
        leave = client.options("/api/outputs/led", headers=asking)

    assert leave.status_code == 204
    assert leave.headers["access-control-allow-origin"] == STUDIO
    assert "PUT" in leave.headers["access-control-allow-methods"]
    assert leave.headers["access-control-allow-headers"] == "Authorization, Content-Type"
    assert leave.headers["vary"] == "Origin"
    # The cookie never crosses origins, and a site of the internet is never let reach in.
    assert "access-control-allow-credentials" not in leave.headers
    assert "access-control-allow-private-network" not in leave.headers


@pytest.mark.parametrize("origin", [ELSEWHERE, "http://192.168.1.20:8080", "null"])
def test_a_browser_is_given_no_leave_for_a_page_of_any_other_site(
    tmp_path: Path, origin: str
) -> None:
    asking = {"Origin": origin, "Access-Control-Request-Method": "POST"}
    with _service(tmp_path) as client:
        leave = client.options("/api/panic", headers=asking)
        asked = client.get("/api/pairing", headers={"Origin": origin})

    assert leave.status_code == 405
    assert "access-control-allow-origin" not in leave.headers
    assert "access-control-allow-origin" not in asked.headers


def test_a_page_of_this_computer_pairs_and_commands_with_the_token_it_sends(
    tmp_path: Path,
) -> None:
    with _service(tmp_path) as client:
        token = _pair(client, tmp_path, STUDIO)
        sent = {"Origin": STUDIO, "Authorization": f"Bearer {token}"}
        panic = client.post("/api/panic", headers=sent)
        unpaired = client.get("/api/status", headers={"Origin": STUDIO})

    assert panic.status_code == 200
    assert panic.headers["access-control-allow-origin"] == STUDIO
    # What is refused is marked too: the page reads why.
    assert (unpaired.status_code, unpaired.json()["code"]) == (401, "pairing.required")
    assert unpaired.headers["access-control-allow-origin"] == STUDIO


def test_the_cookie_of_a_paired_browser_is_no_use_to_a_page_of_this_computer(
    tmp_path: Path,
) -> None:
    """Another program of the computer cannot ride on the browser's pairing: it pairs."""
    with _service(tmp_path) as client:
        client.cookies.set(COOKIE, _pair(client, tmp_path))
        own = client.post("/api/panic")
        other = client.post("/api/panic", headers={"Origin": STUDIO})

    assert own.status_code == 200
    assert (other.status_code, other.json()["code"]) == (403, "request.origin_refused")


def test_a_page_of_any_other_site_is_refused_even_with_a_token(tmp_path: Path) -> None:
    with _service(tmp_path) as client:
        token = _pair(client, tmp_path)
        sent = {"Origin": ELSEWHERE, "Authorization": f"Bearer {token}"}
        panic = client.post("/api/panic", headers=sent)

    assert (panic.status_code, panic.json()["code"]) == (403, "request.origin_refused")
    assert "access-control-allow-origin" not in panic.headers


def _opens(client: TestClient, origin: str, protocols: list[str]) -> str | None:
    """The protocol a WebSocket of a page of ``origin`` is opened with; ``"refused"`` when
    it is not opened."""
    try:
        with client.websocket_connect(
            "/api/ws", headers={"Origin": origin}, subprotocols=protocols
        ) as ws:
            ws.receive_json()
            accepted: str | None = ws.accepted_subprotocol
            return accepted
    except WebSocketDisconnect:
        return "refused"


def test_a_websocket_of_a_page_of_this_computer_sends_its_token_as_a_protocol(
    tmp_path: Path,
) -> None:
    with _service(tmp_path) as client:
        token = _pair(client, tmp_path, STUDIO)
        offered = ["primum", f"primum.bearer.{token}"]

        assert _opens(client, STUDIO, offered) == "primum"
        assert _opens(client, STUDIO, ["primum"]) == "refused"
        assert _opens(client, STUDIO, ["primum", f"primum.bearer.{token}x"]) == "refused"
        assert _opens(client, ELSEWHERE, offered) == "refused"
        client.cookies.set(COOKIE, token)
        assert _opens(client, STUDIO, ["primum"]) == "refused"


def test_a_websocket_that_offers_no_protocol_is_opened_with_none(tmp_path: Path) -> None:
    with _service(tmp_path, "--no-pairing") as client, client.websocket_connect("/api/ws") as ws:
        ws.receive_json()

        assert ws.accepted_subprotocol is None


def test_the_page_and_the_service_s_own_requests_are_answered_as_ever(tmp_path: Path) -> None:
    with _service(tmp_path, "--no-pairing") as client:
        own = client.get("/api/status", headers={"Origin": "http://testserver"})
        program = client.get("/api/status")
        page = client.get("/", headers={"Origin": STUDIO})

    assert (own.status_code, program.status_code) == (200, 200)
    for answer in (own, program, page):
        assert "access-control-allow-origin" not in answer.headers
