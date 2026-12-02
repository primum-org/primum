"""The boards and the drivers this version knows, as the API gives them to whoever edits the
hardware of a project."""

import json
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from primum_runtime.api import create_app
from primum_runtime.board import available_boards
from primum_runtime.config import parse_config
from primum_runtime.drivers import load_manifests

ROOT = Path(__file__).resolve().parents[3]
CONFIG = parse_config(["--simulate", "--no-pairing"], {})


def _written(folder: str) -> list[object]:
    return [json.loads(path.read_bytes()) for path in sorted((ROOT / folder).glob("*.json"))]


@pytest.fixture
def client() -> Iterator[TestClient]:
    with TestClient(create_app(CONFIG)) as client:
        yield client


def test_the_profiles_and_the_manifests_are_given_as_their_files_are(client: TestClient) -> None:
    answer = client.get("/api/hardware")

    assert answer.status_code == 200
    assert answer.json() == {"boards": _written("boards"), "drivers": _written("drivers")}


def test_what_is_given_is_what_the_projects_of_the_board_are_checked_against(
    client: TestClient,
) -> None:
    known = client.get("/api/hardware").json()

    assert [board["model"] for board in known["boards"]] == list(available_boards())
    assert [driver["elementType"] for driver in known["drivers"]] == sorted(load_manifests())
