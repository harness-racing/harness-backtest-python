"""Made-up racing in which it is known how good every horse and driver is."""

from __future__ import annotations

import math
import random
from datetime import date, timedelta

from harness_backtest import Race, Result, Runner


def world(seed: int, *, races: int = 2000, horses: int = 200, drivers: int = 30, days: int = 500, spread: float = 0.8) -> list[Result]:
    """Horse h0 is the best and each one after it a little worse, and the same for the drivers. The number on the card says nothing."""
    luck, out = random.Random(seed), []
    skill = [spread * (1.6 - 3.2 * n / horses) for n in range(horses)]
    hand = [spread / 2 * (1.6 - 3.2 * n / drivers) for n in range(drivers)]
    for n in range(races):
        day = (date(2025, 1, 1) + timedelta(days=n * days // races)).isoformat()
        entered = list(zip(luck.sample(range(horses), 9), luck.sample(range(drivers), 9)))
        runners = tuple(Runner(f"h{h}", f"d{d}", f"t{h % 20}", k + 1, k + 1, 2140, f"Horse {h}", f"Driver {d}", f"Trainer {h % 20}") for k, (h, d) in enumerate(entered))
        left = {r.horse: math.exp(skill[h] + hand[d]) for r, (h, d) in zip(runners, entered)}
        order: list[str] = []
        while left:
            horse = luck.choices(list(left), weights=list(left.values()))[0]
            order.append(horse)
            del left[horse]
        out.append(Result(Race(f"r{n:05}", day, runners, "Made-up Park", 2140, "autostart", "trot"), order[0],
                          {h: round(1 - k / 8, 3) for k, h in enumerate(order)}, {r.horse: round(75 - skill[h] + luck.gauss(0, 0.7), 2) for r, (h, _) in zip(runners, entered)}))
    return out
