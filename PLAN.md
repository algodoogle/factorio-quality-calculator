# Factorio Quality Calculator: build plan

A desktop app in Python and pygame for the craft → recycle quality loop. It answers: "what does it cost, and how many machines do I need, to get items of the quality I want?"

**Status:** version 1 is built, along with a quality research cap, machine counts for every tier and a portable Windows `.exe`. Module percentages are checked against the game.

**Code:** https://github.com/algodoogle/factorio-quality-calculator. Its README has screenshots and four worked examples.

## Decisions

| Topic | Choice |
|---|---|
| App | Desktop, Python + pygame |
| Results | Cost per item, pass-by-pass table, items per minute, and machines and recyclers for every tier with totals |
| Quality input | Pick modules or type a percentage, separately for machine and recycler. Opens on modules, because their speed loss is then taken off |
| Loop ends at | A tier you choose, uncommon to legendary; starts on legendary |
| Quality research | Rare, epic or legendary; nothing produced goes above it, including the modules you can pick |
| Recipe | Set either the wanted output per minute or the number of input machines (those crafting new normal ingredients), and the other is worked out. Recycled normal ingredients need machines on top |
| Productivity | One typed percentage for the first machine, default 0% |
| Libraries | `pygame-ce` (maintained pygame, same `import pygame`); `numpy` and `pytest` for the tests only, which keeps the `.exe` small |
| Python | 3.13 in a project `.venv`; the portable `.exe` is built with PyInstaller and needs no Python |
| Look | The Workspace app's design: its colours, Consolas, square panels and calculator-style keys, drawn directly in pygame |

## Rules the calculator uses

Checked against the installed game files (2.1.25):

- An upgrade roll goes +1 tier 90%, +2 9%, +3 0.9%, +4 0.1%. Anything past legendary stays legendary, so a rare upgrade is 90% epic and 10% legendary.
- Quality research: the first (quality module) allows up to rare, then epic and legendary each have their own. An upgrade that would pass the researched tier stops at it, so with only rare researched, an upgraded normal item is 90% uncommon and 10% rare.
- The recycler returns 25% of ingredients, has 4 module slots and speed 0.5, and cannot use productivity.
- Recycling one item takes `recipe time / 16 / items per craft` seconds, minimum 0.0011, before recycler speed.
- Quality modules 1/2/3 give 1% / 2% / 2.5%, and each slows the machine by 5%.

Module quality multiplies the bonus by 1 / 1.3 / 1.6 / 1.9 / 2.5, with no rounding. These are the game's own numbers:

| | Normal | Uncommon | Rare | Epic | Legendary |
|---|---|---|---|---|---|
| Quality module 1 | 1% | 1.3% | 1.6% | 1.9% | 2.5% |
| Quality module 2 | 2% | 2.6% | 3.2% | 3.8% | 5% |
| Quality module 3 | 2.5% | 3.25% | 4% | 4.75% | 6.25% |

Four legendary quality module 3 give exactly 25%.

## Design

```
factorio quality/
  main.py                 starts the window
  quality_calc/
    data.py               tiers, colours, module and recycler values
    engine.py             all the maths, no pygame
    theme.py              colours and drawing helpers, from the Workspace app
    widgets.py            keys and text fields
    screen.py             keeps the window inside the screen it opens on
    ui.py                 window, inputs, results
  tests/                  maths, simulated factory, game values and window
  packaging/              build settings and icon for the .exe
  docs/screenshots/       pictures for the README
  dist/                   the built .exe (not in git)
  requirements.txt  README.md  PLAN.md  .gitignore
```

### Engine

- `quality_matrix(q, highest)`: 5×5 table of "tier in → tier out" chances, capped at the highest researched tier.
- `solve_loop(...)`: exact long-run answer from one linear solve. Returns items kept, crafts and items recycled for each tier, per starting craft.
- `simulate_passes(...)`: same loop one pass at a time, for the table; stops when almost nothing is left.
- `machine_counts(...)`: machines and recyclers for each tier at a target rate, using recipe time, items per craft and machine speeds.
- `output_for_machines(...)`: the rate you get from a set number of input machines.
- `module_quality(level, tier, count)`: exact percentage, not rounded, and speed penalty.

One pass: craft (quality roll, × 1 + productivity) → keep items at or above the target → recycle the rest (quality roll, × 0.25) → craft again.

### Window

- Left: inputs for the first machine, recycler, researched tier, tier to keep, and recipe with either output or input machines.
- Top right: the loop diagram from the Ideas canvas (machine → recycler → back), with live percentages.
- Below it: cost per item, the Machines by tier table in the game's tier colours, and the scrollable pass table.
- Machines by tier rounds up for each tier, because each needs its own machine, and totals the rounded numbers. The exact amount is shown in grey. The normal row is split into input machines and those for recycled ingredients.
- Results update as you type. Invalid input marks the field and keeps the last good result.

### Cases to handle

- 0% quality on both machines: show "never reaches this tier", not a divide-by-zero.
- Very high productivity: the loop can grow forever, so show a warning instead of a cost. This happens when (1 + productivity) × 25% × the share of items that don't upgrade in either machine reaches 1. At exactly +300% (the game's cap) the loop still ends, as long as there is some quality. The `remove-productivity-cap` mod makes higher values possible.
- Assumes a recipe that recycles back to its ingredients. Science packs and items that recycle into themselves don't fit, and fluids are not returned. The README says so.

## Version 1, in order

1. Set up the project
2. Build the quality roll and loop solver
3. Add the pass-by-pass simulation
4. Add machine counts and items per minute
5. Add the module picker maths
6. Build the window with live results
7. Add the loop diagram and pass table
8. Check module percentages in Factorio
9. Write the README and do a final check

## Added after version 1

- Set input machines instead of output per minute
- Machines and recyclers for every tier, with totals
- Quality research cap
- Portable Windows `.exe`
- Opens on modules, with four legendary quality module 3 in each machine
- GitHub repository, with screenshots and examples in the README

## Later

- Machine presets
- Mixed modules and productivity modules
- Beacons and speed modules
- Choose a recipe by name
- Different modules for each tier's machine
- Save, load and compare setups
- Charts of cost against quality percentage

## Checks

`pytest` must reproduce these figures, calculated during planning:

| Machine / recycler quality | Productivity | Target | Normal crafts per kept item |
|---|---|---|---|
| 10% / 10% | 0% | legendary | 1,211.72 |
| 25% / 25% | 0% | legendary | 151.84 |
| 24.8% / 24.8% | 0% | legendary | 154.72 |
| 25% / 25% | +50% | legendary | 40.04 |
| 25% / 25% | 0% | rare or better | 11.79 |

- Machine counts: 25% / 25%, 0% productivity, legendary, 10 s recipe, 1 item per craft, speeds 1.25 and 0.5, 1 item per minute → 26.95 assemblers and 4.19 recyclers. Rounded up for each tier, that is 30 and 7.
- Tests also cover: every matrix row sums to 1, passes add up to the solver's answer, per-tier counts match a separate step-by-step loop, nothing passes the researched tier, the 0% case, and productivity at and above +300%.
- `test_factory.py` runs a factory item by item, using only the game's rules, and compares every machine count with the calculator's.
- `test_game_files.py` compares the game values with the installed game, so an update that changes them is noticed.
- The window's panels must agree with each other, at ordinary and extreme values.
- As it opens (four legendary quality module 3, speeds 1 and 0.4), one legendary a minute needs 26 input machines, 37 machines and 8 recyclers, and still costs 151.84.
- Finally, run the app, enter the cases above, and confirm the window shows the same numbers.
