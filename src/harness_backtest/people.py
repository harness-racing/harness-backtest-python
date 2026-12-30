"""One person under more than one id is one person here."""

from __future__ import annotations

import re
from collections import defaultdict
from typing import Iterable


def plain(name: str) -> str:
    """A name without capitals, spaces and signs, and without the class of the licence: Kari Nordmann (T)."""
    return "".join(c for c in re.sub(r"\s*\([A-ZÆØÅ]{1,2}\)\s*$", "", name).casefold() if c.isalnum())


def joined(rides: Iterable[tuple[str, str]], names: dict[str, str]) -> dict[str, str]:
    """For every (race, person): the id to use in place of another, where one person is held under several.

    Two ids are one person when the full name is the same and the two never met in a race. A name with only an initial,
    such as J. Smith, is left alone, since a father and a son can share it.
    """
    races: dict[str, set[str]] = defaultdict(set)
    for race, who in rides:
        races[who].add(race)
    same: dict[str, list[str]] = defaultdict(list)
    for who in races:
        first, *rest = names.get(who, "").split() or [""]
        if rest and len(first) > 2 and "." not in first:
            same[plain(names[who])].append(who)
    out: dict[str, str] = {}
    for ids in same.values():
        found: list[tuple[str, set[str]]] = []
        for who in sorted(ids, key=lambda k: (-len(races[k]), k)):
            home = next((f for f in found if not f[1] & races[who]), None)
            if home:
                out[who] = home[0]
                home[1].update(races[who])
            else:
                found.append((who, set(races[who])))
    return out
