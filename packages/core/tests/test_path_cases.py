"""What the web UI makes or tells of a path, held to what ``primum_core.paths`` says.

The web UI gives a folder a name made from what a person typed, and tells two folders that
have no file yet apart, before the board is asked anything. ``cases/paths.json`` says what
it answers, and its own tests hold it to that file (``paths.parity.test.ts``); here the
same answers are held to the rules: a name it makes is one a path may have, and two
folders are one place when a disk would say so.
"""

import json
from pathlib import Path

import pytest

from primum_core import paths

CASES = json.loads((Path(__file__).parent / "cases" / "paths.json").read_text(encoding="utf-8"))
NAMES = [case["name"] for case in CASES["folderNames"] if case["name"]]
HIDDEN = "."


@pytest.mark.parametrize("name", NAMES)
def test_a_folder_name_the_web_ui_makes_is_one_a_path_may_have(name: str) -> None:
    assert "/" not in name
    assert paths.is_safe_name(name)
    assert not name.startswith(HIDDEN)
    assert not paths.has_unseen_characters(name)


@pytest.mark.parametrize("case", CASES["samePlace"])
def test_two_folders_are_one_place_when_a_disk_would_say_so(case: dict[str, object]) -> None:
    one, other = (
        [paths.place(part) for part in str(case[side]).split("/")] for side in ("one", "other")
    )

    assert (one == other) is case["same"]


def test_a_file_fits_in_the_deepest_folder_and_in_none_inside_it() -> None:
    deepest = CASES["deepestFolder"]

    assert CASES["deepestFolderThatHoldsOne"].count("/") + 1 == paths.MAX_FOLDERS - 1
    assert paths.is_safe_name(f"{deepest}/a.sec")
    assert not paths.is_safe_name(f"{deepest}/more/a.sec")
