"""Game values, read from Factorio 2.1.25's own data files unless noted."""

TIERS = ("normal", "uncommon", "rare", "epic", "legendary")
TIER_COLOURS = (
    (178, 178, 178),
    (43, 165, 61),
    (25, 104, 178),
    (137, 0, 178),
    (178, 104, 0),
)
LEGENDARY = len(TIERS) - 1
# Highest tier allowed by each quality research: quality module, epic quality, legendary quality.
RESEARCH_TIERS = (2, 3, 4)

# After a successful quality roll, the chance of climbing each further tier.
CHAIN_PROBABILITY = 0.1

# Quality module bonus per level, in hundredths of a percent (1%, 2%, 2.5%).
MODULE_QUALITY = {1: 100, 2: 200, 3: 250}
# Speed lost per quality module, in percent. Not affected by the module's own quality.
MODULE_SPEED_PENALTY = 5
# Bonus multiplier for the module's own quality, in tenths. The results are not rounded:
# a legendary quality module 3 gives 6.25%, checked against the game's own numbers.
MODULE_TIER_MULTIPLIER = (10, 13, 16, 19, 25)

MACHINE_MAX_MODULES = 8  # cryogenic plant, the most of any crafting machine

RECYCLER_MODULES = 4
RECYCLER_SPEED = 0.5
RECYCLER_RETURN = 0.25
RECYCLER_TIME_DIVISOR = 16
RECYCLER_MIN_TIME = 0.0011
