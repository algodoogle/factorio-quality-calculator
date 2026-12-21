# Factorio Quality Calculator

Works out what a craft → recycle quality loop costs in Factorio 2.1: how many normal crafts one item of your chosen quality takes, what comes out of each pass, and how many machines you need.

![The calculator as it opens: four legendary quality module 3 in the machine and the recycler, keeping legendary items, one a minute](docs/screenshots/opening.png)

## Portable version

`Factorio Quality Calculator.exe` runs on 64-bit Windows with nothing to install. Copy it anywhere and double-click it. It takes a moment to open, because it unpacks itself to a temporary folder first.

It isn't signed, so on another PC Windows may show "Windows protected your PC". Choose **More info**, then **Run anyway**.

The `.exe` isn't stored in this repository. To build it (see below for the first-time setup), run this. The result goes in `dist`:

```powershell
.venv\Scripts\pyinstaller --noconfirm packaging\calculator.spec
```

## Run from the code

Needs Python 3.13 and Git. In PowerShell:

```powershell
git clone https://github.com/algodoogle/factorio-quality-calculator.git
cd factorio-quality-calculator
py -3.13 -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python main.py
```

After the first time, only the last line is needed, run in that folder.

## Using it

- **First machine / Recycler:** pick the level, quality and count of the quality modules, or switch to **Type a %** and enter the quality the game shows. It opens on **Modules**, with four legendary quality module 3 in each.
- **Speed:** with **Modules**, enter the speed before modules. Each quality module slows the machine by 5%, and that is taken off for you. With a typed %, enter the speed the game shows with the modules in.
- **Researched:** the best tier your quality research allows. The first research (quality module) gives uncommon and rare, then epic and legendary each have their own. Nothing the loop makes can go above this, including the modules you can pick.
- **Keep:** items at or above this tier leave the loop. Everything else is recycled.
- **Recipe:** craft time in seconds and items made per craft. Then choose which end to set:
  - **Set output:** how many kept items you want per minute.
  - **Set input machines:** how many machines craft new normal ingredients. The output per minute is worked out for you. Normal ingredients that come back from the recycler need machines on top of these.
- Results update as you type. If a value isn't valid, its field turns pink and the last good results stay.
- Tab moves between fields. The window can be resized, and the top-right key switches between dark and light.

The results, on the right:

- **Quality loop:** what goes round the loop for each item kept: crafts, items made, items recycled and crafts made from recycled ingredients.
- **Cost:** normal crafts per kept item. "Crafts" means one run of the recipe, so a cost of 151.84 means the ingredients for about 152 runs.
- **Machines by tier:** how many machines craft each quality of the recipe, and how many recyclers take each quality of item. The normal row includes your input machines, and the line under it shows how many of the machines are for recycled ingredients. The bright number is rounded up, because each tier needs its own machine; the grey one is the exact amount of work. The total adds up the rounded numbers.
- **Pass by pass:** 1,000 crafts followed through the loop, one pass at a time, until almost nothing is left.

## Examples

Each example says what was changed from how the calculator opens.

| | 1. As it opens | 2. Ten input machines | 3. Electromagnetic plant | 4. Before epic research |
|---|---|---|---|---|
| Keep | legendary | legendary | legendary | rare |
| Quality, machine / recycler | 25% / 25% | 25% / 25% | 31.25% / 25% | 10.4% / 10.4% |
| Cost, normal crafts per item | 151.84 | 151.84 | 29.57 | 36.6 |
| Kept per minute | 1 | 0.4 | 10 | 30 |
| Input machines | 26 | 10 | 33 | 92 |
| Machines, normal / uncommon / rare / epic / legendary | 30 / 3 / 2 / 1 / 1 = **37** | 12 / 2 / 1 / 1 / 1 = **17** | 41 / 7 / 4 / 2 / 1 = **55** | 115 / 7 / 1 = **123** |
| Recyclers, normal / uncommon / rare / epic | 4 / 2 / 1 / 1 = **8** | 2 / 1 / 1 / 1 = **5** | 10 / 6 / 2 / 1 = **19** | 17 / 3 = **20** |

### 1. One legendary item a minute

This is how it opens: an assembling machine 3 (speed 1.25) and a recycler (speed 0.5), each with four legendary quality module 3. That is 6.25% each, so 25% quality and 20% less speed, leaving speeds of 1 and 0.4. The recipe takes 10 s and makes one item. Quality research reaches legendary, and only legendary items are kept.

Each legendary item costs 151.84 normal crafts, which is the screenshot at the top. Making one a minute takes 25.31 machines' worth of work on new ingredients, so the recipe panel says it needs 26 input machines. Normal ingredients that come back from the recycler add 4.14 machines' worth, so the normal row shows 30. With the machines for the other tiers, that is 37 machines and 8 recyclers.

### 2. What ten machines make

Change: **Set input machines**, with 10 input machines.

![Ten input machines make 0.4 legendary items a minute and need 17 machines in all](docs/screenshots/input-machines.png)

Ten machines crafting new ingredients make 0.4 legendary items a minute, about one every 2½ minutes. The normal row shows 12 machines, not 10: the ingredients that come back from the recycler need 1.64 machines of their own.

### 3. Electromagnetic plant with its own productivity

Changes: 5 modules in the first machine, **Productivity** 50%, **Speed before modules** 2, and 10 wanted a minute. An electromagnetic plant has 5 module slots, crafting speed 2 and +50% productivity built in.

![An electromagnetic plant with +50% productivity brings the cost down to 29.57 crafts](docs/screenshots/em-plant.png)

Five modules give 31.25% quality and 25% less speed, so the plant runs at speed 1.5. Together the changes cut the cost from 151.84 to 29.57 normal crafts, about a fifth. Productivity does most of that: on its own it brings the cost to 40.04, while the fifth module on its own brings it to 109.65.

### 4. Before epic research, in the light theme

Changes: **Researched** rare, which moves **Keep** to rare. Both modules are level 2 and uncommon (2.6% each, 10.4% for four). The recipe takes 5 s, 30 are wanted a minute, and the top-right key switches to light.

![With research up to rare and uncommon quality module 2, each rare item costs 36.6 crafts](docs/screenshots/early-game-light.png)

Each rare item costs 36.6 normal crafts. Epic and legendary show "not researched", because nothing can be made above rare yet. This setup needs 92 input machines, 123 machines in all, and 20 recyclers.

## What it assumes

- The recipe recycles back into its own ingredients. Science packs and items that recycle into themselves don't work this way.
- Fluids are not returned by the recycler, so a recipe that uses them needs fresh fluid on every craft, including recycled ones.
- Every machine of a kind has the same modules, and there are no beacons.
- If the recyclers are shared between tiers instead of split, you need only the grey recycler total, rounded up.
- Results are long-run averages. A small batch can be lucky or unlucky.

Tier chances, recycler values and module bonuses come from the 2.1.25 game files. Module percentages are never rounded, and all 15 match the game: a legendary quality module 3 gives 6.25%, so four give 25%.

## Code

| File | What it does |
|---|---|
| `quality_calc/data.py` | Game values; change these if the game changes |
| `quality_calc/engine.py` | The maths, with no window code |
| `quality_calc/theme.py` | Colours and drawing, matching the Workspace app |
| `quality_calc/widgets.py` | Keys and text fields |
| `quality_calc/screen.py` | Keeps the window inside the screen it opens on |
| `quality_calc/ui.py` | Layout and results |
| `packaging/` | Build settings and icon for the `.exe` |
| `docs/screenshots/` | The pictures in this README |

Run the tests with `.venv\Scripts\python -m pytest`:

- `test_engine.py`: the maths, and rules that must hold for any setup
- `test_factory.py`: machine counts against a factory simulated item by item, which shares no code with the calculator
- `test_game_files.py`: the game values against your installed copy of Factorio; skipped if it isn't in the usual Steam folder
- `test_ui.py`: the window, including that its panels agree with each other and how it opens

## Contributors

- Theo Hay ([@algodoogle](https://github.com/algodoogle))
