"""An independent check of the machine counts.

This runs a factory item by item, using only the game's rules: whole crafts, whole ingredients and
a dice roll for every product. It shares no code with the engine, so a mistake in how the engine
thinks about the loop shows up as a difference, not just a mistake in its arithmetic.
"""

from dataclasses import dataclass

import numpy as np
import pytest

from quality_calc.engine import machine_counts, output_for_machines, solve_loop


@dataclass(frozen=True)
class Setup:
    machine: float
    recycler: float
    productivity: float = 0
    target: int = 4
    highest: int = 4
    items: int = 1  # made per craft
    ingredients: int = 5  # used per craft
    time: float = 10
    machine_speed: float = 1.25
    recycler_speed: float = 0.5


SETUPS = [
    Setup(0.25, 0.25),
    Setup(0.10, 0.25, productivity=0.5),
    Setup(0.25, 0.248, target=2),
    Setup(0.40, 0.10, target=1, items=3, ingredients=2),
    Setup(0.16, 0.16, productivity=0.5, target=2, highest=2, items=2),
    Setup(0.30, 0.20, productivity=1.0, target=2, highest=3, time=0.5, machine_speed=2),
    Setup(0.30, 0, target=3, highest=3, time=3, recycler_speed=0.4),
    Setup(0, 0.25, target=2, items=10, ingredients=40, time=0.01),  # under the recycler's shortest time
]


def upgrade(rng, tiers, quality, highest):
    """Roll each item: `quality` to go up one tier, then 10% for each tier after that."""
    climbing = (tiers < highest) & (rng.random(len(tiers)) < quality)
    while climbing.any():
        tiers = tiers + climbing
        climbing &= (tiers < highest) & (rng.random(len(tiers)) < 0.1)
    return tiers


def sometimes(rng, amount, n):
    """`n` whole numbers that average `amount`."""
    return int(amount) + (rng.random(n) < amount % 1)


def run_factory(rng, s: Setup, crafts):
    """Feed in `crafts` worth of new normal ingredients and run until nothing is left to recycle.

    Returns machine seconds for new ingredients, then by tier: machine seconds, recycler seconds, items kept.
    """
    craft_time = s.time / s.machine_speed
    recycle_time = max(s.time / 16 / s.items, 0.0011) / s.recycler_speed
    machine, recycler, kept = np.zeros(5), np.zeros(5), np.zeros(5)
    stock = np.array([crafts * s.ingredients, 0, 0, 0, 0])
    while True:
        runs = stock // s.ingredients
        if not runs.any():
            break
        stock = stock - runs * s.ingredients
        machine += runs * craft_time
        made = np.repeat(np.arange(5), runs)
        made = np.repeat(made, s.items * (1 + sometimes(rng, s.productivity, len(made))))
        made = upgrade(rng, made, s.machine, s.highest)
        kept += np.bincount(made[made >= s.target], minlength=5)
        scrap = made[made < s.target]
        recycler += np.bincount(scrap, minlength=5) * recycle_time
        back = np.repeat(scrap, sometimes(rng, s.ingredients / 4 / s.items, len(scrap)))
        stock = stock + np.bincount(upgrade(rng, back, s.recycler, s.highest), minlength=5)
    return crafts * craft_time, machine, recycler, kept


@pytest.mark.parametrize("s", SETUPS, ids=str)
def test_machine_counts_match_a_factory_run_item_by_item(s):
    rng = np.random.default_rng(11)
    loop = solve_loop(s.machine, s.recycler, s.productivity, s.target, s.items, s.highest)
    rate = output_for_machines(loop, 10, s.time, s.machine_speed)
    counts = machine_counts(loop, rate, s.time, s.items, s.machine_speed, s.recycler_speed)

    # How long would 10 input machines take over the new ingredients? Everything else must fit in that time.
    batches = []
    for _ in range(25):
        new, machine, recycler, kept = run_factory(rng, s, 8000)
        seconds = new / 10
        batches.append(np.concatenate([machine / seconds, recycler / seconds, kept / seconds * 60]))
    mean = np.mean(batches, axis=0)
    error = np.std(batches, axis=0, ddof=1) / len(batches) ** 0.5
    expected = np.concatenate([counts.machines, counts.recyclers, counts.kept])

    assert counts.input_machines == pytest.approx(10)
    # Leftover ingredients too few for a craft cost up to one craft per tier and batch.
    spare = 2 * np.concatenate([np.full(5, 10 / 8000), np.full(5, 10 / 8000), np.full(5, rate / 8000 * 5)])
    assert (np.abs(mean - expected) <= 5 * error + spare).all(), np.c_[mean, expected, error]
    # The check has to be a sharp one to mean anything.
    assert error[0] < 0.01 * mean[0]


def test_the_factory_needs_more_than_the_input_machines():
    """The bug this file exists for: recycled normal items were squeezed into the input machines."""
    new, machine, _, _ = run_factory(np.random.default_rng(3), Setup(0.25, 0.25), 200_000)
    assert 10 * machine[0] / new == pytest.approx(11.64, abs=0.02)
