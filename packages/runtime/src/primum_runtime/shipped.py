"""The board profiles and the driver manifests this version ships, as they are written.

Whoever edits a project needs them to offer what the project is checked against: the pins
of a board, the options of an element type. They are given as the JSON of their files
(``schemas/board-profile.schema.json``, ``schemas/driver.schema.json``), which is what the
tests of Primum check; the runtime itself reads them through ``core`` (``board``, ``drivers``).
"""

import json
from dataclasses import dataclass
from pathlib import Path

from primum_core.json_values import JsonObject, as_object
from primum_runtime.board import PROFILES
from primum_runtime.drivers import MANIFESTS


@dataclass(frozen=True)
class Shipped:
    boards: tuple[JsonObject, ...]  # by model
    drivers: tuple[JsonObject, ...]  # by element type


def read_shipped() -> Shipped:
    """Every profile and manifest of this version. Their file is named after the model or
    the element type, so they come in that order."""
    return Shipped(boards=_documents(PROFILES), drivers=_documents(MANIFESTS))


def _documents(directory: Path) -> tuple[JsonObject, ...]:
    return tuple(
        as_object(json.loads(path.read_bytes())) for path in sorted(directory.glob("*.json"))
    )
