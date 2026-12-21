import random

import numpy as np
import pytest

from quality_calc import data
from quality_calc.engine import (
    MAX_PASSES, OK, RUNAWAY, UNREACHABLE,
    machine_counts, module_quality, output_for_machines, quality_matrix, simulate_passes, solve_loop,
)

NORMAL, UNCOMMON, RARE, EPIC, LEGENDARY = range(5)


# --- quality roll ---
def test_split_matches_the_notes():
    assert quality_matrix(1)[NORMAL] == pytest.approx([0, 0.9, 0.09, 0.009, 0.001])


def test_split_stops_at_legendary():
    assert quality_matrix(1)[RARE] == pytest.approx([0, 0, 0, 0.9, 0.1])
    assert quality_matrix(1)[EPIC] == pytest.approx([0, 0, 0, 0, 1])
    assert quality_matrix(0.5)[LEGENDARY] == pytest.approx([0, 0, 0, 0, 1])


@pytest.mark.parametrize("highest", [RARE, EPIC, LEGENDARY])
@pytest.mark.parametrize("q", [0, 0.1, 0.248, 1])
def test_rows_sum_to_one(q, highest):
    assert [sum(row) for row in quality_matrix(q, highest)] == pytest.approx([1] * 5)


@pytest.mark.parametrize("highest, split", [
    (RARE, [0, 0.9, 0.1, 0, 0]),
    (EPIC, [0, 0.9, 0.09, 0.01, 0]),
    (LEGENDARY, [0, 0.9, 0.09, 0.009, 0.001]),
])
def test_split_stops_at_the_researched_tier(highest, split):
    assert quality_matrix(1, highest)[NORMAL] == pytest.approx(split)


@pytest.mark.parametrize("q", [-0.1, 1.1])
def test_quality_out_of_range(q):
    with pytest.raises(ValueError):
        quality_matrix(q)


# --- loop ---
@pytest.mark.parametrize("machine, recycler, productivity, target, cost", [
    (0.10, 0.10, 0, LEGENDARY, 1211.72),
    (0.25, 0.25, 0, LEGENDARY, 151.84),
    (0.248, 0.248, 0, LEGENDARY, 154.72),
    (0.25, 0.25, 0.5, LEGENDARY, 40.04),
    (0.25, 0.25, 0, RARE, 11.79),
])
def test_cost_matches_the_plan(machine, recycler, productivity, target, cost):
    assert solve_loop(machine, recycler, productivity, target).cost == pytest.approx(cost, abs=0.005)


def test_cost_by_hand():
    # Target uncommon, no recycler quality: each pass keeps 10% and returns 90% x 25%.
    assert solve_loop(0.1, 0, 0, UNCOMMON).kept_total == pytest.approx(0.1 / (1 - 0.9 * 0.25))


def test_matches_a_random_simulation():
    """An independent check: follow individual items with dice rolls."""
    rng = np.random.default_rng(7)
    items = 1_000_000

    def roll(tiers, q):
        up = (tiers < LEGENDARY) & (rng.random(len(tiers)) < q)
        tiers = tiers + up
        while up.any():
            up &= (tiers < LEGENDARY) & (rng.random(len(tiers)) < 0.1)
            tiers = tiers + up
        return tiers

    tiers, kept = np.zeros(items, int), 0
    while len(tiers):
        tiers = roll(tiers, 0.25)
        kept += (tiers >= RARE).sum()
        tiers = tiers[tiers < RARE]
        tiers = roll(tiers[rng.random(len(tiers)) < 0.25], 0.25)
    expected = solve_loop(0.25, 0.25, 0, RARE).kept_total
    error = (expected * (1 - expected) / items) ** 0.5
    assert abs(kept / items - expected) < 4 * error


def test_no_quality_never_reaches_the_target():
    assert solve_loop(0, 0).status == UNREACHABLE


def test_quality_in_only_one_machine_is_enough():
    assert solve_loop(0.25, 0).status == OK
    assert solve_loop(0, 0.25).status == OK


def test_high_productivity():
    # At +300% the recycler's loss is cancelled, so every item gets there in the end.
    assert solve_loop(0.25, 0.25, 3.0).kept_total == pytest.approx(4)
    # The loop only grows forever once productivity also outweighs the items leaving it.
    assert solve_loop(0.25, 0.25, 5.0).status == OK
    assert solve_loop(0.25, 0.25, 7.0).status == RUNAWAY


@pytest.mark.parametrize("highest", [RARE, EPIC])
def test_research_caps_everything_in_the_loop(highest):
    for target in range(UNCOMMON, highest + 1):
        capped, free = solve_loop(0.25, 0.25, 0.5, target, highest=highest), solve_loop(0.25, 0.25, 0.5, target)
        for amounts in (capped.kept, capped.crafts, capped.recycled):
            assert not any(amounts[highest + 1:])
        # Items that would have gone higher stop at the cap, so just as many are kept.
        assert capped.kept_total == pytest.approx(free.kept_total)
        assert capped.kept[highest] == pytest.approx(sum(free.kept[highest:]))


def test_target_above_the_research():
    with pytest.raises(ValueError):
        solve_loop(0.25, 0.25, target=EPIC, highest=RARE)


def test_items_per_craft_scales_output_only():
    one, two = solve_loop(0.25, 0.25), solve_loop(0.25, 0.25, items_per_craft=2)
    assert two.kept_total == pytest.approx(2 * one.kept_total)
    assert two.crafts == pytest.approx(one.crafts)


@pytest.mark.parametrize("target", [NORMAL, 5])
def test_bad_target(target):
    with pytest.raises(ValueError):
        solve_loop(0.25, 0.25, target=target)


# --- passes ---
@pytest.mark.parametrize("args", [
    (0.25, 0.25, 0, LEGENDARY, 1), (0.1, 0.2, 0.5, RARE, 2), (0, 0.25, 0, UNCOMMON, 1), (0.25, 0.25, 3.0, LEGENDARY, 1),
    (0.25, 0.25, 0, RARE, 1, RARE), (0.2, 0.1, 0.5, UNCOMMON, 1, EPIC),
])
def test_passes_add_up_to_the_solver(args):
    passes, exact = simulate_passes(*args, stop_below=1e-12), solve_loop(*args)
    assert passes[-1].kept_so_far == pytest.approx(exact.kept_total, rel=1e-6)
    assert sum(p.crafts for p in passes) == pytest.approx(sum(exact.crafts), rel=1e-6)
    target = args[3]
    assert np.sum([p.made for p in passes], axis=0)[:target] == pytest.approx(exact.recycled[:target], rel=1e-6)
    assert not any(exact.recycled[target:]) and not any(exact.kept[:target])


def test_first_pass():
    first = simulate_passes(0.25, 0.25, start=1000)[0]
    assert first.made == pytest.approx([750, 225, 22.5, 2.25, 0.25])
    assert (first.crafts, first.kept) == pytest.approx((1000, 0.25))


def test_passes_always_stop():
    assert len(simulate_passes(0.25, 0.25, 7.0, max_passes=50)) == 50


# --- machine counts ---
def test_machine_counts_match_the_plan():
    counts = machine_counts(solve_loop(0.25, 0.25), 1, 10, 1, 1.25, 0.5)
    assert sum(counts.machines) == pytest.approx(26.95, abs=0.005)
    assert sum(counts.recyclers) == pytest.approx(4.19, abs=0.005)
    assert counts.started == pytest.approx(151.84, abs=0.005)


def test_recycling_has_a_minimum_time():
    result = solve_loop(0.25, 0.25)
    counts = machine_counts(result, 1, 0.001, 1, 1, 0.5)
    assert counts.recyclers == pytest.approx([n * data.RECYCLER_MIN_TIME / 0.5 / 60 for n in counts.recycled])


def test_machine_counts_need_a_working_loop():
    with pytest.raises(ValueError):
        machine_counts(solve_loop(0, 0), 1, 10, 1, 1, 0.5)
    with pytest.raises(ValueError):
        output_for_machines(solve_loop(0, 0), 10, 10, 1)


@pytest.mark.parametrize("target", [RARE, LEGENDARY])
def test_machines_by_tier_match_a_step_by_step_loop(target):
    """Follow the crafts at each tier by hand, then turn them into machine time."""
    crafts, every_craft, every_item = np.eye(5)[0], np.zeros(5), np.zeros(5)
    for _ in range(200):
        every_craft += crafts
        items = 1.5 * crafts @ quality_matrix(0.2)
        items[target:] = 0
        every_item += items
        crafts = items @ quality_matrix(0.1) * 0.25
    result = solve_loop(0.2, 0.1, 0.5, target)
    counts = machine_counts(result, 6, 8, 1, 2, 0.5)
    started = 6 * result.cost  # per minute
    assert counts.machines == pytest.approx(started * every_craft * 8 / 2 / 60)
    assert counts.recyclers == pytest.approx(started * every_item * (8 / 16) / 0.5 / 60)
    assert sum(counts.kept) == pytest.approx(6)


def test_recycled_ingredients_above_the_target_still_need_machines():
    # Recycling can lift ingredients past the target, and those still have to be crafted.
    counts = machine_counts(solve_loop(0.25, 0.25, target=UNCOMMON), 1, 10, 1, 1, 0.5)
    assert all(n > 0 for n in counts.machines)
    assert [n > 0 for n in counts.recyclers] == [True, False, False, False, False]


@pytest.mark.parametrize("items", [1, 3])
def test_input_machines_and_output_agree(items):
    result = solve_loop(0.25, 0.25, 0.5, items_per_craft=items)
    rate = output_for_machines(result, 12, 10, 1.25)
    assert machine_counts(result, rate, 10, items, 1.25, 0.5).input_machines == pytest.approx(12)


def test_recycled_normal_items_need_machines_on_top_of_the_input_machines():
    """Keep 10 machines fed with new ingredients, minute by minute, until the loop settles."""
    new = 10 * 1.25 * 60 / 10  # crafts per minute
    crafts, kept = np.zeros(5), 0
    for _ in range(200):
        crafts[0] += new
        items = crafts @ quality_matrix(0.25)
        kept = items[LEGENDARY]
        items[LEGENDARY] = 0
        busy, crafts = crafts, items @ quality_matrix(0.25) * 0.25
    result = solve_loop(0.25, 0.25)
    rate = output_for_machines(result, 10, 10, 1.25)
    counts = machine_counts(result, rate, 10, 1, 1.25, 0.5)
    assert rate == pytest.approx(kept)
    assert counts.input_machines == pytest.approx(10)
    assert counts.machines == pytest.approx(busy * 10 / 1.25 / 60)
    # 75% stay normal in the machine, 75% of those in the recycler, and 25% come back.
    assert counts.machines[NORMAL] == pytest.approx(10 / (1 - 0.75 * 0.75 * 0.25))


# --- modules ---
@pytest.mark.parametrize("level, percents", [
    (1, [1.0, 1.3, 1.6, 1.9, 2.5]),
    (2, [2.0, 2.6, 3.2, 3.8, 5.0]),
    (3, [2.5, 3.25, 4.0, 4.75, 6.25]),
])
def test_every_module_matches_the_game(level, percents):
    for count in range(1, 9):
        for tier, value in enumerate(percents):
            assert module_quality(level, tier, count)[0] == pytest.approx(value * count / 100, rel=1e-12)


def test_four_legendary_modules():
    assert module_quality(3, LEGENDARY, 4) == (0.25, 0.8)


def test_no_modules():
    assert module_quality(3, LEGENDARY, 0) == (0, 1)


# --- rules that must hold for any setup ---
def setups(n=300):
    rng = random.Random(5)
    for _ in range(n):
        highest = rng.choice([RARE, EPIC, LEGENDARY])
        yield dict(
            machine_quality=rng.choice([0.01, rng.random(), rng.random() / 2, 1]),
            recycler_quality=rng.choice([0, rng.random(), rng.random() / 4]),
            productivity=rng.choice([0, 0.5, rng.random() * 3]),
            target=rng.randint(UNCOMMON, highest),
            items_per_craft=rng.choice([1, 2, 10]),
            highest=highest,
        )


def close(value):
    return pytest.approx(value, rel=1e-9, abs=1e-12)


def test_everything_that_goes_in_comes_out():
    for s in setups():
        loop = solve_loop(**s)
        made = np.array(loop.crafts) @ quality_matrix(s["machine_quality"], s["highest"])
        made = made * (1 + s["productivity"]) * s["items_per_craft"]
        assert np.add(loop.kept, loop.recycled) == close(made), s
        back = np.array(loop.recycled) @ quality_matrix(s["recycler_quality"], s["highest"]) / 4 / s["items_per_craft"]
        new = np.array([1, 0, 0, 0, 0])
        assert loop.crafts == close(new + back), s
        assert min(*loop.kept, *loop.recycled, *loop.crafts) >= 0, s


def test_machine_counts_add_up():
    for s in setups():
        loop, items = solve_loop(**s), s["items_per_craft"]
        rate = output_for_machines(loop, 10, 8, 1.5)
        counts = machine_counts(loop, rate, 8, items, 1.5, 0.4)
        # Asking for the output of 10 input machines gives 10 input machines.
        assert counts.input_machines == close(10), s
        assert counts.started == close(10 * 1.5 * 60 / 8), s
        assert sum(counts.kept) == close(rate), s
        # The normal row is the input machines plus the work that comes back as normal.
        again = counts.recycled[NORMAL] * (1 - s["recycler_quality"]) / 4 / items
        assert counts.machines[NORMAL] == close(10 + again * 8 / 1.5 / 60), s
        assert counts.recyclers == close([n * 8 / 16 / items / 0.4 / 60 for n in counts.recycled]), s


def test_counts_scale():
    loop = solve_loop(0.25, 0.2, 0.5, RARE, 2)
    base = machine_counts(loop, 3, 8, 2, 1.5, 0.4)
    more = machine_counts(loop, 6, 8, 2, 1.5, 0.4)
    assert (more.machines, more.recyclers) == (close([2 * n for n in base.machines]), close([2 * n for n in base.recyclers]))
    faster = machine_counts(loop, 3, 8, 2, 3, 0.4)
    assert (faster.machines, faster.recyclers) == (close([n / 2 for n in base.machines]), close(base.recyclers))
    quick_recycling = machine_counts(loop, 3, 8, 2, 1.5, 0.8)
    assert (quick_recycling.machines, quick_recycling.recyclers) == (close(base.machines), close([n / 2 for n in base.recyclers]))
    slow_recipe = machine_counts(loop, 3, 16, 2, 1.5, 0.4)
    assert (slow_recipe.machines, slow_recipe.recyclers) == (close([2 * n for n in base.machines]), close([2 * n for n in base.recyclers]))


def test_better_setups_never_cost_more():
    for s in setups():
        cost = solve_loop(**s).cost * (1 + 1e-9)
        for name in ("machine_quality", "recycler_quality"):
            assert solve_loop(**{**s, name: min(1, s[name] + 0.05)}).cost <= cost, (name, s)
        assert solve_loop(**{**s, "productivity": min(3, s["productivity"] + 0.1)}).cost <= cost, s
        if s["target"] > UNCOMMON:
            assert solve_loop(**{**s, "target": s["target"] - 1}).cost <= cost, s


def test_the_pass_table_ends_at_the_long_run_answer():
    for s in setups():
        passes, loop = simulate_passes(**s, start=1000), solve_loop(**s)
        if len(passes) < MAX_PASSES:
            assert passes[-1].kept_so_far == pytest.approx(1000 * loop.kept_total, rel=1e-3), s
        assert passes[-1].kept_so_far <= 1000 * loop.kept_total * (1 + 1e-9), s
