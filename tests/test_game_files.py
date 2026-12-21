"""Compares the calculator's values with the installed game, so a game update that changes them is noticed.

Skipped where Factorio isn't installed in the usual Steam folder.
"""

import re
from pathlib import Path

import pytest

from quality_calc import data

GAME = Path(r"C:\Program Files (x86)\Steam\steamapps\common\Factorio\data")
pytestmark = pytest.mark.skipif(not (GAME / "recycler" / "recycling.lua").exists(), reason="Factorio is not installed here")


def lua(*path):
    return GAME.joinpath(*path).read_text(encoding="utf-8")


def after(text, name):
    return text[text.index(f'name = "{name}"'):]


def test_quality_tiers():
    tiers = lua("base", "prototypes", "categories", "quality.lua") + lua("quality", "prototypes", "quality.lua")
    for i, name in enumerate(data.TIERS):
        entry = after(tiers, name).split('type = "quality"')[0]
        following = re.search(r'next = "([\w-]+)"', entry)
        if i == data.LEGENDARY:
            assert following is None
            continue
        if i == 0:  # the quality mod adds normal's own link separately
            following = re.search(r'normal\.next = "(\w+)"', lua("quality", "prototypes", "base-data-updates.lua"))
        assert following[1] == data.TIERS[i + 1]
        assert float(re.search(r"next_probability = ([\d.]+)", entry)[1]) == 1
        assert float(re.search(r"chain_probability = ([\d.]+)", entry)[1]) == data.CHAIN_PROBABILITY


def test_quality_modules():
    items = lua("quality", "prototypes", "item.lua")
    for level, name in ((1, "quality-module"), (2, "quality-module-2"), (3, "quality-module-3")):
        quality, speed = re.search(r"effect = \{ quality = ([\d.]+), speed = (-[\d.]+) \}", after(items, name)).groups()
        assert float(quality) * 10_000 == pytest.approx(data.MODULE_QUALITY[level])
        assert float(speed) * 100 == pytest.approx(-data.MODULE_SPEED_PENALTY)


def test_research():
    unlocks = [re.findall(r'quality = "(\w+)"', effects) for effects in lua("quality", "prototypes", "technology.lua").split("effects =")]
    best = [data.TIERS.index(found[-1]) for found in unlocks if found]
    assert tuple(best) == data.RESEARCH_TIERS


def test_recycler():
    entity = after(lua("recycler", "data.lua"), "recycler")
    assert float(re.search(r"crafting_speed = ([\d.]+)", entity)[1]) == data.RECYCLER_SPEED
    assert int(re.search(r"module_slots = (\d+)", entity)[1]) == data.RECYCLER_MODULES
    assert "productivity" not in re.search(r"allowed_effects = \{(.*?)\}", entity)[1]


def test_recycling_recipes():
    rules = lua("recycler", "recycling.lua")
    divisor, shortest = re.search(r"energy_required or 0\.5\) / (\d+) / result_count, ([\d.]+)\)", rules).groups()
    assert int(divisor) == data.RECYCLER_TIME_DIVISOR
    assert float(shortest) == data.RECYCLER_MIN_TIME
    assert 1 / int(re.search(r"final_probability = (\d+) \* result_count", rules)[1]) == data.RECYCLER_RETURN
