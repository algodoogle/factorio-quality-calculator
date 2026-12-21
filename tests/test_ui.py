"""Drives the window the way a person would: clicks, typing, scrolling."""

import itertools
import math
import os

os.environ["SDL_VIDEODRIVER"] = "dummy"

import pygame
import pytest

from quality_calc.engine import machine_counts, module_quality, solve_loop
from quality_calc.theme import MD
from quality_calc.screen import opening_size
from quality_calc.ui import HEIGHT, WIDTH, App, number, percent, whole


class Driver:
    def __init__(self, size=(1240, 836)):
        self.screen = pygame.Surface(size)
        self.app = App()
        self.draw()

    def draw(self):
        self.app.draw(self.screen)

    def send(self, type, **attrs):
        self.app.handle(pygame.event.Event(type, **attrs))
        self.draw()

    def click(self, id):
        pos = self.app.widgets.zones[id].rect.center
        self.send(pygame.MOUSEBUTTONDOWN, button=1, pos=pos)
        self.send(pygame.MOUSEBUTTONUP, button=1, pos=pos)

    def press(self, key, mod=0):
        self.send(pygame.KEYDOWN, key=key, mod=mod, unicode="")

    def type(self, text):
        for ch in text:
            self.send(pygame.TEXTINPUT, text=ch)

    def fill(self, id, text):
        self.click(id)  # the first click selects everything
        self.press(pygame.K_BACKSPACE)
        self.type(text)

    def shown(self):
        """Every piece of text in the window, as (rect, text)."""
        canvas, texts = self.app.canvas, []
        draw_text = canvas.text

        def record(x, y, text, size=MD, colour="fg", bold=False, spacing=0, align="left"):
            width = draw_text(x, y, text, size, colour, bold, spacing, align)
            left = x - {"left": 0, "centre": width / 2, "right": width}[align]
            if text:
                texts.append((pygame.Rect(round(left), round(y - 4), round(width), 8), text))
            return width
        canvas.text = record
        try:
            self.draw()
        finally:
            del canvas.text
        return texts

    def row(self, name):
        """The numbers in one row of Machines by tier: (machines, exact, recyclers, exact, kept)."""
        texts = self.shown()
        panel = next(rect for rect, text in texts if text == "MACHINES BY TIER")
        label = next(rect for rect, text in texts if text == name and rect.left > panel.left and rect.top > panel.top and rect.top < panel.top + 180)
        return [text for rect, text in sorted(texts, key=lambda t: t[0].left) if abs(rect.centery - label.centery) <= 2 and rect.left > label.right]

    @property
    def cost(self):
        return self.app.results.loop.cost


@pytest.fixture(scope="module", autouse=True)
def started():
    pygame.init()
    yield
    pygame.quit()


@pytest.fixture
def ui():
    """The window with both machines set to a typed quality: 25%, at speeds 1.25 and 0.5."""
    driver = Driver()
    driver.click("machine.picking.False")
    driver.click("recycler.picking.False")
    return driver


def test_opens_on_modules_with_their_slowdown():
    ui = Driver()
    r, texts = ui.app.results, [text for _, text in ui.shown()]
    # Four legendary quality module 3 in each: 4 x 6.25% quality, and 4 x 5% slower than 1.25 and 0.5.
    assert texts.count("25% QUALITY, -20% SPEED") == 2
    assert (r.machine_quality, r.recycler_quality, r.machine_speed, r.recycler_speed) == pytest.approx((0.25, 0.25, 1.0, 0.4))
    assert number(ui.cost) == "151.84"
    # 26.95 machines and 4.19 recyclers at full speed, divided by 0.8.
    assert (number(sum(r.counts.machines)), number(sum(r.counts.recyclers))) == ("33.69", "5.24")


@pytest.mark.parametrize("machine, recycler, productivity, target, shown", [
    ("10", "10", "0", 4, "1,211.72"),
    ("25", "25", "0", 4, "151.84"),
    ("24.8", "24.8", "0", 4, "154.72"),
    ("25%", "25", "50", 4, "40.04"),
    ("25", "25", "0", 2, "11.79"),
])
def test_plan_figures(ui, machine, recycler, productivity, target, shown):
    ui.fill("machine.quality", machine)
    ui.fill("recycler.quality", recycler)
    ui.fill("machine.productivity", productivity)
    ui.click(f"target.{target}")
    assert number(ui.cost) == shown


def test_machine_counts_match_the_plan(ui):
    counts = ui.app.results.counts
    assert (number(sum(counts.machines)), number(sum(counts.recyclers))) == ("26.95", "4.19")


def test_module_percentages_are_shown_in_full():
    shown = [[percent(module_quality(level, tier, 1)[0]) for tier in range(5)] for level in (1, 2, 3)]
    assert shown == [
        ["1%", "1.3%", "1.6%", "1.9%", "2.5%"],
        ["2%", "2.6%", "3.2%", "3.8%", "5%"],
        ["2.5%", "3.25%", "4%", "4.75%", "6.25%"],
    ]
    assert percent(module_quality(3, 4, 7)[0]) == "43.75%"


@pytest.mark.parametrize("screen", [(3840, 2160), (3840, 1100), (1080, 1920), (1366, 768)])
def test_window_fits_the_screen_and_keeps_its_shape(screen):
    w, h = opening_size((WIDTH, HEIGHT), screen)
    assert w <= screen[0] * 0.851 and h <= screen[1] * 0.851
    assert w / h == pytest.approx(WIDTH / HEIGHT, rel=0.005)


def test_whole_machines():
    assert [whole(x) for x in (0, 0.001, 3, 3.0000000001, 3.01)] == [0, 1, 3, 3, 4]


def test_setting_input_machines(ui):
    ui.click("recipe.by_machines.True")
    ui.fill("recipe.machines", "30")
    counts = ui.app.results.counts
    assert counts.input_machines == pytest.approx(30)
    assert whole(counts.machines[0]) == 35  # 30, and 4.91 more for recycled normal items
    # The wanted output that this works out to asks for the same machines back.
    rate = counts.rate
    ui.click("recipe.by_machines.False")
    ui.app.values["recipe.rate"] = repr(rate)
    ui.app.recalculate()
    assert ui.app.results.counts.machines == pytest.approx(counts.machines)


def test_hidden_rate_error_does_not_block(ui):
    ui.fill("recipe.rate", "x")
    ui.click("recipe.by_machines.True")
    assert not ui.app.errors
    ui.fill("recipe.machines", "2.5")
    assert "recipe.machines" in ui.app.errors


def test_module_picker(ui):
    ui.click("machine.picking.True")
    ui.click("recycler.picking.True")
    r = ui.app.results
    assert (r.machine_quality, r.machine_speed, r.recycler_speed) == pytest.approx((0.25, 1.0, 0.4))
    assert number(ui.cost) == "151.84"
    ui.click("machine.level.1")
    ui.click("machine.tier.0")
    ui.click("machine.more")
    assert ui.app.results.machine_quality == pytest.approx(0.05)
    # The typed value is kept for switching back.
    ui.click("machine.picking.False")
    assert ui.app.results.machine_quality == 0.25


def test_research_caps_the_loop(ui):
    ui.click("research.2")
    r = ui.app.results
    assert (r.target, r.highest) == (2, 2)
    assert number(ui.cost) == "11.79"
    assert not any(r.counts.machines[3:])
    # Tiers that are not researched cannot be picked.
    assert "target.3" not in ui.app.widgets.zones
    ui.click("target.1")
    assert ui.app.results.target == 1


def test_picks_return_with_the_research(ui):
    ui.click("machine.picking.True")
    ui.click("research.2")
    assert ui.app.results.machine_quality == pytest.approx(0.16)  # rare modules at most: 4 x 4%
    assert "machine.tier.4" not in ui.app.widgets.zones
    ui.click("research.4")
    assert ui.app.results.machine_quality == pytest.approx(0.25)
    assert ui.app.results.target == 4


def test_module_count_limits(ui):
    ui.click("recycler.picking.True")
    assert "recycler.more" not in ui.app.widgets.zones
    for _ in range(4):
        ui.click("recycler.fewer")
    assert "recycler.fewer" not in ui.app.widgets.zones
    assert ui.app.results.recycler_quality == 0


@pytest.mark.parametrize("id, text", [
    ("machine.quality", ""), ("machine.quality", "abc"), ("machine.quality", "101"), ("machine.quality", "-1"),
    ("machine.quality", "nan"), ("machine.speed", "0"), ("recipe.items", "1.5"), ("recipe.items", "0"), ("recipe.time", "inf"),
])
def test_bad_input_keeps_the_last_results(ui, id, text):
    before = ui.app.results
    ui.click(id)
    ui.app.values[id] = text
    ui.app.recalculate()
    ui.draw()
    assert id in ui.app.errors
    assert ui.app.results is before


def test_recovers_from_bad_input(ui):
    ui.fill("machine.quality", "x")
    assert ui.app.errors
    ui.fill("machine.quality", "10")
    assert not ui.app.errors and ui.app.results.machine_quality == 0.1


def test_hidden_field_errors_do_not_block(ui):
    ui.fill("machine.quality", "x")
    ui.click("machine.picking.True")
    assert not ui.app.errors


def test_loops_without_an_answer_still_draw(ui):
    ui.fill("machine.quality", "0")
    ui.fill("recycler.quality", "0")
    assert ui.app.results.loop.status == "unreachable"
    ui.fill("machine.quality", "1")
    ui.fill("machine.productivity", "900")
    assert ui.app.results.loop.status == "runaway"


def test_editing_keys(ui):
    ui.click("recipe.time")
    ui.type("12.5")  # replaces the selected 10
    assert ui.app.values["recipe.time"] == "12.5"
    ui.press(pygame.K_HOME)
    ui.press(pygame.K_DELETE)
    ui.press(pygame.K_RIGHT)
    ui.press(pygame.K_BACKSPACE)
    assert ui.app.values["recipe.time"] == ".5"
    ui.press(pygame.K_a, pygame.KMOD_CTRL)
    ui.type("7")
    assert ui.app.values["recipe.time"] == "7"


def test_tab_moves_through_fields(ui):
    ui.press(pygame.K_TAB)
    assert ui.app.widgets.focus == "machine.quality"
    ui.press(pygame.K_TAB, pygame.KMOD_SHIFT)
    assert ui.app.widgets.focus == "recipe.rate"
    ui.press(pygame.K_TAB)
    assert ui.app.widgets.focus == "machine.quality"


def test_press_dragged_off_a_key_does_nothing(ui):
    ui.send(pygame.MOUSEBUTTONDOWN, button=1, pos=ui.app.widgets.zones["target.1"].rect.center)
    ui.send(pygame.MOUSEBUTTONUP, button=1, pos=(0, 0))
    assert ui.app.target == 4


def test_pass_table_scrolls_to_both_ends(ui):
    ui.fill("machine.quality", "1")
    ui.fill("recycler.quality", "1")
    ui.fill("machine.productivity", "250")
    app = ui.app
    last = len(app.results.passes) - app._visible_rows
    assert last > 0
    ui.send(pygame.MOUSEWHEEL, y=-10_000)
    assert app.scroll == last
    ui.send(pygame.MOUSEWHEEL, y=10_000)
    assert app.scroll == 0
    thumb = app.widgets.zones["scroll"].rect.center
    ui.send(pygame.MOUSEBUTTONDOWN, button=1, pos=thumb)
    ui.send(pygame.MOUSEMOTION, pos=(thumb[0], thumb[1] + 2000), rel=(0, 2000), buttons=(1, 0, 0))
    assert app.scroll == last
    ui.send(pygame.MOUSEBUTTONUP, button=1, pos=thumb)
    # A shorter table must not leave the view scrolled past its end.
    ui.fill("machine.quality", "50")
    assert app.scroll <= max(0, len(app.results.passes) - app._visible_rows)


@pytest.mark.parametrize("size", [(300, 200), (1240, 836), (800, 1400), (3840, 1600)])
def test_any_window_size(size):
    Driver(size)


def test_theme_switch(ui):
    before = ui.screen.get_at((2, 2))
    ui.click("theme")
    assert ui.screen.get_at((2, 2)) != before


# --- what the window shows ---
def test_input_machines_are_shown_apart_from_recycled_work(ui):
    ui.click("recipe.by_machines.True")  # 10 input machines
    texts = [text for _, text in ui.shown()]
    assert ui.row("normal") == ["12", "11.64", "2", "1.36", "-"]
    assert "10 input + 1.64 for recycled" in texts
    assert "MAKES 0.49 / MIN" in texts
    assert ui.row("TOTAL") == ["17", "13.31", "5", "2.07", "0.49"]


def test_nothing_comes_back_as_normal_when_every_item_upgrades(ui):
    configure(ui, by_machines=True, machine_quality=100)
    assert "10 input + 0 for recycled" in [text for _, text in ui.shown()]
    assert ui.row("normal")[:2] == ["10", "10"]


def test_needed_input_machines_leave_out_recycled_work(ui):
    texts = [text for _, text in ui.shown()]
    assert "NEEDS 21 INPUT MACHINES" in texts and "20.25 input + 3.31 for recycled" in texts
    assert ui.row("normal")[:2] == ["24", "23.56"]


def configure(ui, by_machines=False, highest=4, wanted=4, picking=False, **values):
    app = ui.app
    app.by_machines, app.highest, app.wanted = by_machines, highest, wanted
    for modules in app.modules.values():
        modules.picking = picking
    for name, value in values.items():
        app.values[name.replace("_", ".", 1)] = str(value)
    app.recalculate()


@pytest.mark.parametrize("by_machines", [False, True])
@pytest.mark.parametrize("setup", [
    dict(),
    dict(wanted=2, machine_productivity=50, recipe_items=2, recipe_rate=90, recipe_machines=37),
    dict(wanted=1, picking=True, machine_productivity=175, recipe_time=0.5, recipe_rate=1234, recipe_machines=250),
    dict(highest=2, picking=True, recipe_time=60, recipe_rate=45, recipe_machines=3),
    dict(highest=3, wanted=2, machine_quality=12.4, recycler_quality=0, recipe_rate=20),
])
def test_panels_agree_with_each_other(ui, by_machines, setup):
    configure(ui, by_machines, **setup)
    texts = [text for _, text in ui.shown()]
    r, counts = ui.app.results, ui.app.results.counts
    rows = [ui.row(name) for name in ("normal", "uncommon", "rare", "epic", "legendary")[:r.highest + 1]]
    total = ui.row("TOTAL")

    def count_in(row, column):
        cells = [cell for cell in row if not cell.startswith("<")]
        machines = 0 if cells[0] == "-" else int(cells[0].replace(",", ""))
        rest = cells[1:] if cells[0] == "-" else row[2:]
        return machines if column == "machines" else 0 if rest[0] == "-" else int(rest[0].replace(",", ""))

    # Totals add up the rows above them, and no row rounds down.
    for column, exact in (("machines", counts.machines), ("recyclers", counts.recyclers)):
        shown = [count_in(row, column) for row in rows]
        assert count_in(total, column) == sum(shown)
        assert all(0 <= n - x < 1 for n, x in zip(shown, exact))
    # The same quantity is the same number in every panel.
    assert total[-1] == number(sum(counts.kept)) == number(counts.rate)
    assert counts.started == pytest.approx(counts.rate * r.loop.cost)
    if by_machines:
        assert counts.input_machines == pytest.approx(float(ui.app.values["recipe.machines"]))
        assert f"MAKES {total[-1]} / MIN" in texts
    else:
        assert counts.rate == float(ui.app.values["recipe.rate"])
        assert f"NEEDS {math.ceil(counts.input_machines - 1e-9):,} INPUT MACHINE" in " ".join(texts)
    # Diagram, per kept item: what the machine makes is kept or recycled, and every craft is new or from recycling.
    recycled, again = sum(counts.recycled) / counts.rate, sum(counts.machines) / counts.input_machines * r.loop.cost - r.loop.cost
    for text in (number(1 + recycled), f"{number(recycled)} items", f"{number(again)} crafts"):
        assert text in texts


@pytest.mark.parametrize("machine, recycler, cost", [(100, 0, "29.13"), (0, 100, "116.52")])
def test_machine_and_recycler_quality_are_not_mixed_up(ui, machine, recycler, cost):
    configure(ui, machine_quality=machine, recycler_quality=recycler)
    assert number(ui.cost) == cost


@pytest.mark.parametrize("picking", [False, True])
def test_every_input_reaches_the_maths(ui, picking):
    """Every field gets a different value, so mixing up any two of them changes the answer."""
    machine, recycler = ui.app.modules["machine"], ui.app.modules["recycler"]
    machine.level, machine.tier, machine.count = 2, 1, 5  # 5 x 2.6%, 25% slower
    recycler.level, recycler.tier, recycler.count = 3, 3, 2  # 2 x 4.75%, 10% slower
    configure(ui, picking=picking, highest=3, wanted=2, machine_quality=12, recycler_quality=7, machine_productivity=30,
              machine_speed=2, recycler_speed=0.7, recipe_time=6, recipe_items=4, recipe_rate=50)
    q_machine, q_recycler, speed, recycling = (0.13, 0.095, 1.5, 0.63) if picking else (0.12, 0.07, 2, 0.7)
    loop = solve_loop(q_machine, q_recycler, 0.3, 2, 4, 3)
    expected = machine_counts(loop, 50, 6, 4, speed, recycling)
    counts = ui.app.results.counts
    assert ui.cost == pytest.approx(loop.cost)
    assert (counts.machines, counts.recyclers) == (pytest.approx(expected.machines), pytest.approx(expected.recyclers))
    assert ui.app.results.passes[-1].kept_so_far == pytest.approx(1000 * loop.kept_total, rel=1e-3)


def test_switching_between_output_and_input_machines_agrees(ui):
    configure(ui, picking=True, wanted=3, machine_productivity=50, recipe_items=2, recipe_machines=40, by_machines=True)
    before = ui.app.results.counts
    configure(ui, picking=True, wanted=3, recipe_rate=repr(before.rate), by_machines=False)
    after = ui.app.results.counts
    assert after.input_machines == pytest.approx(40)
    assert (after.machines, after.recyclers) == (pytest.approx(before.machines), pytest.approx(before.recyclers))


def test_long_loops_say_the_table_is_cut_short(ui):
    assert "STARTING WITH 1,000 CRAFTS" in [text for _, text in ui.shown()]
    configure(ui, machine_quality=0.1, recycler_quality=0.1, machine_productivity=300)
    assert "STARTING WITH 1,000 CRAFTS, FIRST 500 PASSES ONLY" in [text for _, text in ui.shown()]


def test_short_numbers():
    shown = {
        0: "0", 0.00005: "<0.0001", 0.00659: "0.00659", 0.0999999: "0.1", 4.194: "4.19", 9999.999: "10,000", 14267.4: "14,267",
        99_999.7: "100,000", 100_000: "100K", 999_499: "999K", 999_700: "1M", 2_984_000: "2.98M", 999.7e6: "1B", 999.7e9: "1T", 2.5e15: "2.50e+15",
    }
    assert {x: number(x) for x in shown} == shown


def test_fast_machines_show_their_speed_in_full(ui):
    configure(ui, machine_speed=1000, recycler_speed=0.4375)
    assert "MACHINE SPEED 1000, RECYCLER 0.4375" in [text for _, text in ui.shown()]


@pytest.mark.parametrize("id, text, ok", [
    ("machine.quality", "25%", True), ("recipe.time", "10 s", True), ("recipe.rate", "5/min", True),
    ("machine.speed", "125%", False), ("recipe.items", "5%", False),
    ("machine.quality", "0", True), ("machine.quality", "0.001", True), ("machine.quality", "1e-320", False),
    ("machine.speed", "1e-320", False), ("recipe.time", "1e-320", False), ("recipe.rate", "0", False),
])
def test_what_fields_accept(ui, id, text, ok):
    ui.app.values[id] = text
    ui.app.recalculate()
    assert (id not in ui.app.errors) == ok


SIZES = {  # the ends of every other field: few and slow machines, then many and fast
    "most": dict(machine_speed=0.01, recycler_speed=0.01, recipe_time=100_000, recipe_items=1, recipe_rate=1_000_000, recipe_machines=1_000_000),
    "least": dict(machine_speed=1000, recycler_speed=1000, recipe_time=0.001, recipe_items=10_000, recipe_rate=0.0001, recipe_machines=1),
}


@pytest.mark.parametrize("by_machines", [False, True])
@pytest.mark.parametrize("size", SIZES)
def test_extreme_values(ui, size, by_machines):
    for machine, recycler, productivity in itertools.product((0, 0.001, 100), (0, 0.001, 100), (0, 300, 10_000)):
        configure(ui, by_machines, **SIZES[size], machine_quality=machine, recycler_quality=recycler, machine_productivity=productivity)
        assert not ui.app.errors
        r = ui.app.results
        if r.counts:
            values = [r.loop.cost, r.counts.rate, r.counts.started, *r.counts.machines, *r.counts.recyclers, *r.counts.kept]
            assert all(math.isfinite(v) and v >= 0 for v in values)
            assert r.loop.cost > 0 and r.counts.rate > 0
        for _, text in ui.shown():
            assert not any(bad in text.lower() for bad in ("nan", "inf ", "e+03"))


@pytest.mark.parametrize("by_machines", [False, True])
@pytest.mark.parametrize("setup", [
    dict(), dict(picking=True, wanted=2), dict(highest=2, picking=True), dict(machine_quality=0, recycler_quality=0),
    dict(machine_productivity=900, machine_quality=1), dict(machine_quality=1, recycler_quality=1, machine_productivity=250, recipe_rate=100_000),
    dict(machine_quality=0.1, recycler_quality=0.1, machine_productivity=300), dict(machine_quality="x"),
    dict(**SIZES["most"], machine_quality=0.001, recycler_quality=0), dict(**SIZES["least"]),
])
def test_text_never_overlaps(ui, by_machines, setup):
    configure(ui, by_machines, **setup)
    for (a, first), (b, second) in itertools.combinations(ui.shown(), 2):
        assert not a.colliderect(b), f"{first!r} overlaps {second!r}"
