"""The calculator window."""

import math
import os
from dataclasses import dataclass

import pygame

from . import data
from .engine import (
    MAX_PASSES, OK, RUNAWAY, LoopResult, MachineCounts, Pass,
    machine_counts, module_quality, output_for_machines, simulate_passes, solve_loop,
)
from .screen import fit_to_screen, opening_size
from .theme import DARK, LG, LIGHT, MD, SM, XS, Canvas
from .widgets import FIELD_HEIGHT, Widgets, Zone

TITLE = "Factorio Quality Calculator"
WIDTH, HEIGHT = 1240, 836  # smallest layout, in logical units; the window scales to fit it
GAP, PAD, STRIP = 12, 12, 28  # between panels, inside panels, panel header height
LEFT = 392
TOP = 60
PASS_START = 1000  # crafts the pass table starts from
ROW = 22
SETTLE = 2000  # ms after opening in which the window may still be moved to another screen


@dataclass(frozen=True)
class Spec:
    name: str
    default: str
    unit: str = ""
    low: float = 0
    high: float = 1e6
    least: float = 0  # the smallest value apart from 0; anything closer to 0 overflows the results
    whole: bool = False

    def parse(self, text: str) -> float:
        """The number typed, or ValueError with a message for the user."""
        try:
            value = float(text.strip().removesuffix(self.unit))
        except ValueError:
            value = math.nan
        if not math.isfinite(value):
            raise ValueError(f"{self.name} needs a number")
        if self.whole and value != int(value):
            raise ValueError(f"{self.name} must be a whole number")
        if not self.low <= value <= self.high or 0 < value < self.least:
            low = f"0, or {self.least:g}" if self.least else f"{self.low:g}"
            raise ValueError(f"{self.name} must be {low} to {self.high:,.0f}")
        return value


FIELDS = {
    "machine.quality": Spec("Machine quality", "25", "%", high=100, least=0.001),
    "machine.productivity": Spec("Productivity", "0", "%", high=10_000),
    "machine.speed": Spec("Machine speed", "1.25", low=0.01, high=1000),
    "recycler.quality": Spec("Recycler quality", "25", "%", high=100, least=0.001),
    "recycler.speed": Spec("Recycler speed", f"{data.RECYCLER_SPEED:g}", low=0.01, high=1000),
    "recipe.time": Spec("Recipe time", "10", "s", low=0.001, high=100_000),
    "recipe.items": Spec("Items per craft", "1", low=1, high=10_000, whole=True),
    "recipe.rate": Spec("Items wanted", "1", "/min", low=0.0001),
    "recipe.machines": Spec("Input machines", "10", low=1, whole=True),
}


@dataclass
class Modules:
    """A machine's quality source: worked out from modules, or typed in."""

    most: int
    picking: bool = True  # opens this way because the speed lost to modules is then taken off
    level: int = 3
    tier: int = data.LEGENDARY
    count: int = 4


@dataclass(frozen=True)
class Results:
    """Everything on the right-hand side, from one valid set of inputs."""

    machine_quality: float
    recycler_quality: float
    machine_speed: float
    recycler_speed: float
    productivity: float
    items_per_craft: int
    target: int
    highest: int
    loop: LoopResult
    counts: MachineCounts | None
    passes: list[Pass]


def number(x: float) -> str:
    """Short enough for a label: 0.00659, 4.19, 1,211.72, 14,267, 3.4M."""
    if x == 0:
        return "0"
    if x < 0.0001:
        return "<0.0001"
    if x < 0.1:
        return f"{x:.3g}"
    if 10_000 <= x < 100_000:
        return f"{x:,.0f}"
    if x < 10_000:
        return f"{x:,.2f}".rstrip("0").rstrip(".")
    if x < 1e15:
        x = float(f"{x:.3g}")  # round first, so that 999,700 becomes 1M and not 1000K
    for size, suffix in ((1e12, "T"), (1e9, "B"), (1e6, "M"), (1e3, "K")):
        if x >= size:
            return f"{x / size:.3g}{suffix}" if x < 1e15 else f"{x:.2e}"
    return f"{x:g}"


def percent(x: float) -> str:
    """In full, not rounded. The 10 digits only hide floating point noise."""
    return f"{x * 100:.10g}%"


def whole(x: float) -> int:
    """Machines to build. The small allowance stops 3.0000000001 asking for a fourth."""
    return math.ceil(x * (1 - 1e-9))


def count(machines: int) -> str:
    return f"{machines:,}" if machines < 1e6 else number(machines)


def target_name(target: int, highest: int) -> str:
    name = data.TIERS[target]
    return name if target == highest else f"{name} or better"


class App:
    def __init__(self):
        self.canvas = Canvas()
        self.values = {id: spec.default for id, spec in FIELDS.items()}
        self.widgets = Widgets(self.canvas, self.values, self.recalculate)
        self.modules = {"machine": Modules(data.MACHINE_MAX_MODULES), "recycler": Modules(data.RECYCLER_MODULES)}
        self.highest = data.LEGENDARY  # best tier researched
        self.wanted = data.LEGENDARY  # tier picked to keep; see `target`
        self.by_machines = False  # set the input machines, instead of the wanted output
        self.errors: dict[str, str] = {}
        self.results: Results | None = None
        self.scroll = 0.0  # pass table, in rows
        self._scroll_at_press = 0.0
        self._visible_rows = 1
        self.recalculate()

    # Picks above the researched tier are held back, not lost, so they return with the research.
    @property
    def target(self) -> int:
        return min(self.wanted, self.highest)

    def _module_tier(self, modules) -> int:
        return min(modules.tier, self.highest)

    # --- numbers ---
    def recalculate(self):
        """Work everything out again. With invalid input, the last good results stay."""
        values, self.errors = {}, {}
        unused = "recipe.rate" if self.by_machines else "recipe.machines"
        for id, spec in FIELDS.items():
            part, _, kind = id.partition(".")
            if id == unused or (kind == "quality" and self.modules[part].picking):
                continue
            try:
                values[id] = spec.parse(self.values[id])
            except ValueError as e:
                self.errors[id] = str(e)
        if self.errors:
            return

        quality, speed = {}, {}
        for part, modules in self.modules.items():
            speed[part] = values[f"{part}.speed"]
            if modules.picking:
                quality[part], slowed = module_quality(modules.level, self._module_tier(modules), modules.count)
                speed[part] *= slowed
            else:
                quality[part] = values[f"{part}.quality"] / 100
        productivity = values["machine.productivity"] / 100
        items = int(values["recipe.items"])
        time = values["recipe.time"]

        inputs = (quality["machine"], quality["recycler"], productivity, self.target, items, self.highest)
        loop = solve_loop(*inputs)
        counts, passes = None, []
        if loop.status == OK:
            if self.by_machines:
                rate = output_for_machines(loop, values["recipe.machines"], time, speed["machine"])
            else:
                rate = values["recipe.rate"]
            counts = machine_counts(loop, rate, time, items, speed["machine"], speed["recycler"])
            passes = simulate_passes(*inputs, start=PASS_START)
        self.results = Results(
            quality["machine"], quality["recycler"], speed["machine"], speed["recycler"],
            productivity, items, self.target, self.highest, loop, counts, passes,
        )
        self._scroll_to(self.scroll)

    def _change(self, obj, name, value):
        def apply():
            setattr(obj, name, value)
            self.recalculate()
        return apply

    def _scroll_to(self, row):
        rows = len(self.results.passes) if self.results else 0
        self.scroll = max(0.0, min(row, rows - self._visible_rows))

    # --- drawing ---
    def draw(self, surface):
        c = self.canvas
        w, h = surface.get_size()
        c.begin(surface, max(0.4, min(w / WIDTH, h / HEIGHT)))
        self.widgets.begin()
        self.w, self.h = w / c.scale, h / c.scale

        self._header()
        y = TOP
        y = self._machine_panel("machine", "First machine", y)
        y = self._machine_panel("recycler", "Recycler", y)
        y = self._target_panel(y)
        self._recipe_panel(y)

        x = GAP + LEFT + GAP
        wide = self.w - x - GAP
        self._loop_panel(x, TOP, wide, 236)
        y = TOP + 236 + GAP
        cost, high = 236, 186
        self._cost_panel(x, y, cost, high)
        self._tiers_panel(x + cost + GAP, y, wide - cost - GAP, high)
        y += high + GAP
        self._pass_panel(x, y, wide, self.h - y - GAP)
        self.widgets.end()

    def _panel(self, x, y, w, h, title, note="", note_colour="dim"):
        c = self.canvas
        c.rect(x, y, w, h, fill="surface")
        c.rect(x, y, w, STRIP, fill="surface2", border="line")
        c.rect(x, y, w, h, border="line")
        c.label(x + 10, y + STRIP / 2, title, "fg")
        c.label(x + w - 10, y + STRIP / 2, note, note_colour, align="right")

    def _header(self):
        c = self.canvas
        c.rect(GAP, 18, 12, 12, fill="orange")
        c.text(GAP + 22, 24, TITLE.upper(), MD, bold=True, spacing=0.18)

        dark = c.colours is DARK
        self.widgets.key("theme", self.w - GAP - 72, 11, 72, 26, "Light" if dark else "Dark", self._toggle_theme)
        message = next(iter(self.errors.values()), "")
        text, colour = (f"{message} - showing last results", "pink") if message else ("Live", "green")
        right = self.w - GAP - 72 - GAP
        width = c.width(text.upper(), XS, spacing=0.12) + 32
        c.rect(right - width, 11, width, 26, fill="surface2", border="line")
        c.rect(right - width + 10, 21, 6, 6, fill=colour)
        c.label(right - width + 23, 24, text, "fg" if message else "dim")
        c.rect(0, 48, self.w, 1, fill="line")

    def _toggle_theme(self):
        self.canvas.colours = LIGHT if self.canvas.colours is DARK else DARK

    def _field(self, id, x, y, w, label=None):
        self.widgets.field(id, x, y, w, label or FIELDS[id].name, FIELDS[id].unit, id in self.errors)

    def _machine_panel(self, part, title, y):
        c, modules, height = self.canvas, self.modules[part], 232
        x, inner = GAP + PAD, LEFT - 2 * PAD
        note = ""
        if modules.picking:
            quality, slowed = module_quality(modules.level, self._module_tier(modules), modules.count)
            note = f"{percent(quality)} quality, {round(slowed * 100 - 100)}% speed" if modules.count else "0% quality"
        self._panel(GAP, y, LEFT, height, title, note, "yellow")

        top = y + STRIP + 10
        half = (inner - 8) / 2
        for i, (picking, label) in enumerate(((False, "Type a %"), (True, "Modules"))):
            self.widgets.key(f"{part}.picking.{picking}", x + i * (half + 8), top, half, 28, label,
                             self._change(modules, "picking", picking), active=modules.picking == picking)
        top += 38
        if modules.picking:
            self._module_rows(part, modules, x, top, inner)
        else:
            self._field(f"{part}.quality", x, top, inner, "Quality")
            c.text(x, top + 62, "The quality % shown on the machine", SM, "dim")
            c.text(x, top + 78, "in game, with its modules in.", SM, "dim")

        top = y + height - PAD - FIELD_HEIGHT
        speed = "Speed before modules" if modules.picking else "Speed with modules"
        if part == "machine":
            self._field("machine.productivity", x, top, half)
            self._field("machine.speed", x + half + 8, top, half, speed)
        else:
            self._field("recycler.speed", x, top, half, speed)
            c.text(x + half + 20, top + 22, "Returns 25% of", SM, "dim")
            c.text(x + half + 20, top + 38, "the ingredients.", SM, "dim")
        return y + height + GAP

    def _module_rows(self, part, modules, x, y, w):
        c, keys = self.canvas, self.widgets.key
        label = 64
        left, room = x + label, w - label
        c.label(x, y + 13, "Level")
        each = (room - 2 * 6) / 3
        for i, level in enumerate(data.MODULE_QUALITY):
            keys(f"{part}.level.{level}", left + i * (each + 6), y, each, 26, str(level),
                 self._change(modules, "level", level), active=modules.level == level)
        y += 32
        c.label(x, y + 13, "Quality")
        each = (room - 4 * 6) / 5
        for tier, colour in enumerate(data.TIER_COLOURS):
            keys(f"{part}.tier.{tier}", left + tier * (each + 6), y, each, 26, data.TIERS[tier][0],
                 self._change(modules, "tier", tier), active=self._module_tier(modules) == tier, swatch=colour,
                 enabled=tier <= self.highest)
        y += 32
        c.label(x, y + 13, "Count")
        one, _ = module_quality(modules.level, self._module_tier(modules), 1)
        keys(f"{part}.fewer", left, y, 40, 26, "-", self._change(modules, "count", modules.count - 1), enabled=modules.count > 0)
        c.text(left + 66, y + 13, str(modules.count), LG, align="centre")
        keys(f"{part}.more", left + 92, y, 40, 26, "+", self._change(modules, "count", modules.count + 1),
             enabled=modules.count < modules.most)
        c.text(left + 146, y + 13, f"{data.TIERS[self._module_tier(modules)]}, {percent(one)} each", SM, "dim")

    def _target_panel(self, y):
        c, height = self.canvas, 112
        self._panel(GAP, y, LEFT, height, "Quality tiers", f"Keep {target_name(self.target, self.highest)}", "yellow")
        x, left = GAP + PAD, GAP + PAD + 42
        widths = (82, 64, 64, 98)  # uncommon to legendary, sized to their names
        research, keep = y + STRIP + 11, y + STRIP + 45
        c.label(x, research + 14, "Researched")
        c.label(x, keep + 14, "Keep")
        for tier, each in enumerate(widths, start=1):
            if tier in data.RESEARCH_TIERS:
                self.widgets.key(f"research.{tier}", left, research, each, 28, data.TIERS[tier],
                                 self._change(self, "highest", tier), active=self.highest == tier)
            self.widgets.key(f"target.{tier}", left, keep, each, 28, data.TIERS[tier],
                             self._change(self, "wanted", tier), active=self.target == tier, enabled=tier <= self.highest)
            left += each + 6
        return y + height + GAP

    def _recipe_panel(self, y):
        counts, note = self.results.counts, ""
        if counts and self.by_machines:
            note = f"Makes {number(counts.rate)} / min"
        elif counts:
            needed = whole(counts.input_machines)
            note = f"Needs {count(needed)} input machine{'' if needed == 1 else 's'}"
        self._panel(GAP, y, LEFT, STRIP + 10 + 38 + FIELD_HEIGHT + PAD, "Recipe", note, "yellow")

        x, top = GAP + PAD, y + STRIP + 10
        half = (LEFT - 2 * PAD - 8) / 2
        for i, (by_machines, label) in enumerate(((False, "Set output"), (True, "Set input machines"))):
            self.widgets.key(f"recipe.by_machines.{by_machines}", x + i * (half + 8), top, half, 28, label,
                             self._change(self, "by_machines", by_machines), active=self.by_machines == by_machines)
        each = (LEFT - 2 * PAD - 2 * 8) / 3
        last = ("recipe.machines", "Input machines") if self.by_machines else ("recipe.rate", "Wanted")
        for i, (id, label) in enumerate((("recipe.time", "Craft time"), ("recipe.items", "Per craft"), last)):
            self._field(id, x + i * (each + 8), top + 38, each, label)

    # --- results ---
    def _loop_panel(self, x, y, w, h):
        c, r = self.canvas, self.results
        ok = r.loop.status == OK
        self._panel(x, y, w, h, "Quality loop", "Amounts for one kept item" if ok else "")

        bw, bh = 152, 62
        step = (w - 2 * PAD - bw) / 3
        xs = [x + PAD + i * step for i in range(4)]
        upper, lower = y + STRIP + 24, y + h - 16 - bh

        def box(bx, by, title, lines, border="strong"):
            c.rect(bx, by, bw, bh, fill="surface2", border=border)
            c.label(bx + 10, by + 14, title, "fg")
            for i, line in enumerate(lines):
                c.text(bx + 10, by + 32 + i * 15, line, SM, "dim")

        box(xs[0], upper, "Ingredients", ["normal quality"])
        box(xs[1], upper, "First machine", [f"{percent(r.machine_quality)} quality", f"+{percent(r.productivity)} output"])
        box(xs[2], upper, "Sort", ["keep", target_name(r.target, r.highest)])
        box(xs[3], upper, "Kept", [target_name(r.target, r.highest)], border="green")
        box(xs[2], lower, "Recycler", [f"{percent(r.recycler_quality)} quality", "25% returned"])

        cost = r.loop.cost if ok else 0
        made = sum(r.loop.crafts) * (1 + r.productivity) * r.items_per_craft
        flow = [cost, cost * made, 1, cost * sum(r.loop.recycled), cost * (sum(r.loop.crafts) - 1)]
        flow = [number(v) if ok else "-" for v in flow]
        mid = upper + bh / 2
        for i, (colour, unit) in enumerate((("strong", "crafts"), ("strong", "items"), ("green", "item"))):
            c.path([(xs[i] + bw + 3, mid), (xs[i + 1] - 3, mid)], colour)
            centre = (xs[i] + bw + xs[i + 1]) / 2
            c.text(centre, mid - 13, flow[i], SM, align="centre")
            c.text(centre, mid + 13, unit, XS, "dim", align="centre")

        down, back, low = xs[2] + bw / 2, xs[1] + bw / 2, lower + bh / 2
        c.path([(down, upper + bh + 3), (down, lower - 3)], "strong")
        c.text(down + 10, (upper + bh + lower) / 2, f"{flow[3]} items", SM)
        c.path([(xs[2] - 3, low), (back, low), (back, upper + bh + 3)], "orange")
        c.text(back + 12, low - 13, f"{flow[4]} crafts", SM)
        c.text(back + 12, low + 13, "made from recycled", XS, "dim")

    def _problem(self) -> list[str]:
        r = self.results
        if r.loop.status == OK:
            return []
        if r.loop.status == RUNAWAY:
            return ["Never runs out", "Productivity makes more than", "the recycler takes away, so", "one item has no fixed cost."]
        return ["Never gets there", "Give the machine or the", "recycler some quality to", f"reach {data.TIERS[r.target]}."]

    def _cost_panel(self, x, y, w, h):
        c, r = self.canvas, self.results
        self._panel(x, y, w, h, "Cost")
        x, y = x + PAD, y + STRIP
        problem = self._problem()
        if problem:
            c.text(x, y + 24, problem[0], LG, "pink")
            for i, line in enumerate(problem[1:]):
                c.text(x, y + 52 + i * 17, line, SM, "dim")
            return
        c.text(x, y + 30, number(r.loop.cost), 32, "green")
        c.text(x, y + 62, "normal crafts per item,", SM)
        c.text(x, y + 78, target_name(r.target, r.highest), SM)
        c.text(x, y + 104, f"{number(r.loop.kept_total * 100)} kept per 100 crafts", SM, "dim")
        c.text(x, y + 121, f"{number(r.counts.started)} new crafts / min", SM, "dim")
        c.text(x, y + 138, f"{number(sum(r.counts.recycled))} recycled / min", SM, "dim")

    def _tiers_panel(self, x, y, w, h):
        """Machines and recyclers for each tier, rounded up because each tier needs its own."""
        c, r, counts = self.canvas, self.results, self.results.counts
        note = f"Machine speed {r.machine_speed:.4g}, recycler {r.recycler_speed:.4g}" if counts else ""
        self._panel(x, y, w, h, "Machines by tier", note)

        right = x + w - PAD
        columns = [(x + w * 0.33, "Machines", "cyan"), (x + w * 0.585, "Recyclers", "orange")]
        for edge, title, _ in columns:
            c.label(edge + 52, y + STRIP + 13, title, size=10, align="right")
        c.label(right, y + STRIP + 13, "Kept / min", size=10, align="right")

        for tier, name in enumerate(data.TIERS):
            mid = y + STRIP + 30 + tier * 17 + (14 if tier else 0)  # the normal row has a second line
            c.rect(x + PAD, mid - 5, 10, 10, fill=data.TIER_COLOURS[tier])
            if tier > r.highest:
                c.text(x + PAD + 18, mid, name, SM, "dim")
                c.text(right, mid, "not researched", SM, "dim", align="right")
                continue
            c.text(x + PAD + 18, mid, name, SM)
            for (edge, _, _), exact in zip(columns, (counts.machines, counts.recyclers) if counts else ()):
                self._machine_count(edge, mid, whole(exact[tier]), exact[tier])
            if counts and tier == 0:
                again = counts.machines[0] - counts.input_machines
                c.text(x + PAD + 18, mid + 15, f"{number(counts.input_machines)} input + {number(again)} for recycled", SM, "dim")
            if counts and counts.kept[tier]:
                share = counts.kept[tier] / counts.rate
                c.rect(right - 136, mid - 4, 62, 8, fill="surface2")
                c.rect(right - 136, mid - 4, max(1, 62 * share), 8, fill=data.TIER_COLOURS[tier])
                c.text(right, mid, number(counts.kept[tier]), SM, align="right")
            else:
                c.text(right, mid, "-", SM, "dim", align="right")

        line = y + STRIP + 123
        c.rect(x + PAD, line, w - 2 * PAD, 1, fill="line")
        mid = (line + y + h) / 2
        c.label(x + PAD + 18, mid, "Total", "fg")
        if not counts:
            return
        for (edge, _, colour), exact in zip(columns, (counts.machines, counts.recyclers)):
            self._machine_count(edge, mid, sum(whole(v) for v in exact), sum(exact), LG, colour)
        c.text(right, mid, number(counts.rate), LG, "green", align="right")

    def _machine_count(self, edge, mid, machines, exact, size=MD, colour="fg"):
        c = self.canvas
        if not machines:
            c.text(edge, mid, "-", size, "dim", align="right")
            return
        c.text(edge, mid, count(machines), size, colour, align="right")
        c.text(edge + 8, mid, number(exact), SM, "dim")

    def _pass_panel(self, x, y, w, h):
        c, r = self.canvas, self.results
        note = f"Starting with {PASS_START:,} crafts"
        if len(r.passes) == MAX_PASSES:
            note += f", first {MAX_PASSES} passes only"  # the totals stop short of the long-run answer
        self._panel(x, y, w, h, "Pass by pass", note)
        if not r.passes:
            c.text(x + PAD, y + STRIP + 20, "No passes to show.", SM, "dim")
            return

        names = ["Pass", "Crafts", *data.TIERS, "Kept", "Total kept"]
        first, right = 34, x + w - PAD - 12
        step = (right - x - PAD - first) / (len(names) - 1)
        edges = [x + PAD + first + i * step for i in range(len(names))]
        head = y + STRIP + 14
        for i, (name, edge) in enumerate(zip(names, edges)):
            c.label(edge, head, name, "fg" if 2 + r.target <= i <= 2 + r.highest else "dim", size=10, align="right")
        c.rect(x, y + STRIP + 27, w, 1, fill="line")

        top = y + STRIP + 28
        self._visible_rows = max(1, int((h - STRIP - 28 - 4) // ROW))
        self._scroll_to(self.scroll)
        start = round(self.scroll)
        for i, p in enumerate(r.passes[start:start + self._visible_rows]):
            mid = top + ROW * i + ROW / 2
            if i % 2:
                c.rect(x + 1, mid - ROW / 2, w - 2, ROW, fill="surface2")
            c.text(edges[0], mid, str(p.number), SM, "dim", align="right")
            c.text(edges[1], mid, number(p.crafts), SM, align="right")
            for tier, amount in enumerate(p.made):
                if tier > r.highest:
                    c.text(edges[2 + tier], mid, "-", SM, "dim", align="right")
                    continue
                c.text(edges[2 + tier], mid, number(amount), SM, "green" if tier >= r.target else "fg", align="right")
            c.text(edges[7], mid, number(p.kept), SM, "green", align="right")
            c.text(edges[8], mid, number(p.kept_so_far), SM, align="right")

        hidden = len(r.passes) - self._visible_rows
        if hidden > 0:
            track = ROW * self._visible_rows
            size = max(20, track * self._visible_rows / len(r.passes))
            thumb_y = top + (track - size) * self.scroll / hidden
            rect = c.to_rect(x + w - 12, thumb_y, 8, size)
            c.rect(x + w - 12, top, 8, track, fill="bg")
            c.rect(x + w - 12, thumb_y, 8, size, fill="dim" if self.widgets.pressed == "scroll" else "strong")

            def drag(moved):
                self._scroll_to(self._scroll_at_press + moved / c.scale * hidden / (track - size))
            self.widgets.zones["scroll"] = Zone(rect, drag=drag)

    # --- events ---
    def handle(self, event):
        if event.type == pygame.MOUSEWHEEL:
            self._scroll_to(round(self.scroll) - event.y * 2)
            return
        if event.type == pygame.MOUSEBUTTONDOWN:
            self._scroll_at_press = self.scroll
        self.widgets.handle(event)


def run():
    # Draw at the screen's real resolution instead of letting Windows stretch the window.
    os.environ.setdefault("SDL_WINDOWS_DPI_AWARENESS", "permonitorv2")
    pygame.init()
    pygame.display.set_caption(TITLE)
    pygame.display.set_icon(_icon())
    design = (WIDTH, HEIGHT)
    screen = pygame.display.set_mode(opening_size(design, pygame.display.get_desktop_sizes()[0]), pygame.RESIZABLE)
    opened = pygame.time.get_ticks()
    pygame.key.set_repeat(400, 35)
    pygame.key.start_text_input()
    app = App()
    running = True
    while running:
        app.draw(screen)
        pygame.display.flip()
        settling = pygame.time.get_ticks() - opened < SETTLE
        if settling:
            fit_to_screen(design)
        # Sleep until something happens; wake on a timer only to settle, then to blink the caret.
        if settling:
            event = pygame.event.wait(100)
        else:
            event = pygame.event.wait(530) if app.widgets.focus else pygame.event.wait()
        if event.type == pygame.NOEVENT and not settling:
            app.widgets.caret_on = not app.widgets.caret_on
        for event in (event, *pygame.event.get()):
            if event.type == pygame.QUIT:
                running = False
            elif event.type != pygame.NOEVENT:
                app.handle(event)
        screen = pygame.display.get_surface()
    pygame.quit()


def _icon():
    icon = pygame.Surface((32, 32))
    icon.fill(DARK["black"])
    icon.fill(DARK["orange"], (8, 8, 16, 16))
    return icon
