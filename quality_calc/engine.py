"""The quality loop maths. No pygame in here.

One pass of the loop:
    craft (quality roll, x 1 + productivity)
    -> keep items at or above the target tier
    -> recycle the rest (quality roll, x 0.25)
    -> craft again with what came back

All quality and productivity values are fractions: 0.25 means 25%.

Amounts by tier are plain lists. numpy would do the same sums but adds 9 MB to the .exe.
"""

from dataclasses import dataclass

from . import data

N = len(data.TIERS)

OK = "ok"
UNREACHABLE = "unreachable"  # nothing can ever climb to the target tier
RUNAWAY = "runaway"  # productivity outweighs the recycler, so the loop grows forever

MAX_PASSES = 500


def quality_matrix(quality: float, highest=data.LEGENDARY) -> list[list[float]]:
    """Chance of each tier coming out (column) for each tier going in (row).

    `highest` is the best tier researched. Nothing climbs past it.
    """
    if not 0 <= quality <= 1:
        raise ValueError("quality must be between 0 and 1")
    m = [[0.0] * N for _ in range(N)]
    for tier in range(N):
        if tier >= highest:
            m[tier][tier] = 1.0
            continue
        m[tier][tier] = 1 - quality
        left = quality
        for out in range(tier + 1, highest + 1):
            # The highest tier takes everything that would have climbed past it.
            m[tier][out] = left if out == highest else left * (1 - data.CHAIN_PROBABILITY)
            left *= data.CHAIN_PROBABILITY
    return m


def _scaled(amounts, factor) -> list[float]:
    return [amount * factor for amount in amounts]


def _through(amounts, matrix) -> list[float]:
    """Amounts by tier after one step of the loop."""
    return [sum(amounts[i] * matrix[i][out] for i in range(N)) for out in range(N)]


def _split(made, target) -> tuple[list[float], list[float]]:
    """Items kept, and items sent to the recycler."""
    return [0.0] * target + made[target:], made[:target] + [0.0] * (N - target)


def _steps(machine_quality, recycler_quality, productivity, items_per_craft, highest):
    """Crafts in -> items out, and items in -> crafts' worth of ingredients out."""
    if productivity < 0:
        raise ValueError("productivity cannot be negative")
    if items_per_craft <= 0:
        raise ValueError("items per craft must be above 0")
    craft = [_scaled(row, (1 + productivity) * items_per_craft) for row in quality_matrix(machine_quality, highest)]
    recycle = [_scaled(row, data.RECYCLER_RETURN / items_per_craft) for row in quality_matrix(recycler_quality, highest)]
    return craft, recycle


def _check_target(target, highest):
    if not 1 <= target <= highest <= data.LEGENDARY:
        raise ValueError("target must be uncommon to the highest researched tier")


@dataclass(frozen=True)
class LoopResult:
    """Long-run totals for each craft started with normal ingredients."""

    status: str
    kept: list[float]  # items kept, by tier
    crafts: list[float]  # every craft, by ingredient tier, including those from recycled ingredients
    recycled: list[float]  # items put through the recycler, by tier

    @property
    def kept_total(self) -> float:
        return sum(self.kept)

    @property
    def cost(self) -> float:
        """Normal crafts needed for one kept item."""
        return 1 / self.kept_total


def solve_loop(
    machine_quality, recycler_quality, productivity=0.0, target=data.LEGENDARY, items_per_craft=1, highest=data.LEGENDARY,
) -> LoopResult:
    """Run the loop until nothing is left, solved exactly."""
    _check_target(target, highest)
    craft, recycle = _steps(machine_quality, recycler_quality, productivity, items_per_craft, highest)
    nothing = [0.0] * N

    if machine_quality == 0 and recycler_quality == 0:
        return LoopResult(UNREACHABLE, nothing, nothing, nothing)

    # Crafts at each tier (column) that come back from one craft at each tier (row).
    again = [_through(_split(row, target)[1], recycle) for row in craft]
    # Items never drop a tier, so only the diagonal feeds a tier back into itself: its growth per pass.
    if max(again[tier][tier] for tier in range(N)) >= 1:
        return LoopResult(RUNAWAY, nothing, nothing, nothing)

    # For the same reason each tier depends only on the ones below it, so solve them in order.
    crafts = []
    for tier in range(N):
        arriving = (1 if tier == 0 else 0) + sum(crafts[low] * again[low][tier] for low in range(tier))
        crafts.append(arriving / (1 - again[tier][tier]))
    kept, recycled = _split(_through(crafts, craft), target)
    return LoopResult(OK, kept, crafts, recycled)


@dataclass(frozen=True)
class Pass:
    number: int
    crafts: float  # crafts run in this pass
    made: list[float]  # items made, by tier
    kept: float
    kept_so_far: float


def simulate_passes(
    machine_quality, recycler_quality, productivity=0.0, target=data.LEGENDARY, items_per_craft=1, highest=data.LEGENDARY,
    start=1.0, stop_below=1e-6, max_passes=MAX_PASSES,
) -> list[Pass]:
    """The same loop, one pass at a time, until less than `stop_below` of the start is left.

    High productivity can keep a loop going for thousands of passes, so it also stops at `max_passes`.
    """
    _check_target(target, highest)
    craft, recycle = _steps(machine_quality, recycler_quality, productivity, items_per_craft, highest)
    crafts = [start] + [0.0] * (N - 1)
    passes = []
    so_far = 0.0
    while len(passes) < max_passes and sum(crafts) > start * stop_below:
        made = _through(crafts, craft)
        kept, recycled = _split(made, target)
        so_far += sum(kept)
        passes.append(Pass(len(passes) + 1, sum(crafts), made, sum(kept), so_far))
        crafts = _through(recycled, recycle)
    return passes


@dataclass(frozen=True)
class MachineCounts:
    """Everything needed for a steady output. Lists are by tier, and counts are not rounded."""

    rate: float  # items kept per minute
    started: float  # crafts per minute fed with new normal ingredients
    input_machines: float  # the part of machines[0] that crafts new ingredients; the rest crafts recycled ones
    machines: list[float]  # by the tier of the recipe
    recyclers: list[float]  # by the tier of the item going in
    recycled: list[float]  # items per minute
    kept: list[float]  # items per minute


def machine_counts(result: LoopResult, per_minute, recipe_time, items_per_craft, machine_speed, recycler_speed) -> MachineCounts:
    """Machines needed to keep `per_minute` items coming out of a loop from `solve_loop`."""
    if result.status != OK:
        raise ValueError("the loop has no steady output")
    started = per_minute * result.cost
    recycled = _scaled(result.recycled, started)
    recycle_time = max(recipe_time / data.RECYCLER_TIME_DIVISOR / items_per_craft, data.RECYCLER_MIN_TIME)
    return MachineCounts(
        per_minute,
        started,
        input_machines=started * recipe_time / machine_speed / 60,
        machines=_scaled(result.crafts, started * recipe_time / machine_speed / 60),
        recyclers=_scaled(recycled, recycle_time / recycler_speed / 60),
        recycled=recycled,
        kept=_scaled(result.kept, started),
    )


def output_for_machines(result: LoopResult, input_machines, recipe_time, machine_speed) -> float:
    """Items kept per minute when this many machines craft new ingredients non-stop.

    Normal ingredients that come back from the recycler need machines on top of these.
    """
    if result.status != OK:
        raise ValueError("the loop has no steady output")
    crafts = input_machines * machine_speed * 60 / recipe_time
    return crafts * result.kept_total


def module_quality(level: int, tier: int, count: int) -> tuple[float, float]:
    """(quality, speed multiplier) for `count` identical quality modules, with no rounding.

    Every module's bonus is a whole number of hundredths of a percent, so the sum stays exact.
    """
    hundredths = data.MODULE_QUALITY[level] * data.MODULE_TIER_MULTIPLIER[tier] // 10
    return hundredths * count / 10_000, (100 - data.MODULE_SPEED_PENALTY * count) / 100
