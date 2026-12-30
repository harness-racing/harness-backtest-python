"""Runs a rule over past races in the order they were run, and never shows it a result before its day has passed."""

from __future__ import annotations

import math
import random
from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from itertools import groupby
from typing import Any, Callable, Iterable, Mapping, Optional, Union

Answer = Union[None, str, Mapping[str, float]]
"""The horse that wins, a chance for each horse, or ``None`` for no opinion."""


@dataclass(frozen=True)
class Runner:
    """A horse in a race to come, by its id, with who drives and trains it."""

    horse: str
    driver: str
    trainer: str
    number: int = 0
    post: Optional[int] = None
    distance_m: Optional[int] = None
    name: str = ""
    driver_name: str = ""
    trainer_name: str = ""


@dataclass(frozen=True)
class Race:
    """A race as it stood before the off. There is no result in it, so a rule cannot look. Runners stand by number."""

    id: str
    date: str
    runners: tuple[Runner, ...]
    racecourse: str = ""
    distance_m: Optional[int] = None
    start: str = ""
    gait: str = ""


@dataclass(frozen=True)
class Result:
    """A race that was run. ``beaten`` is the share of its rivals each horse beat, and ``times`` its kilometre time in seconds."""

    race: Race
    winner: str
    beaten: Mapping[str, float]
    times: Mapping[str, float]


@dataclass(frozen=True)
class Start:
    """One horse in one past race."""

    race: Race
    runner: Runner
    won: bool
    beaten: float
    time: Optional[float]


Rule = Callable[[Race, "Past"], Answer]


class Past:
    """What was known before a race: every result up to the day before."""

    def __init__(self) -> None:
        self._horses: dict[str, list[Start]] = defaultdict(list)
        self._drivers: dict[str, list[Start]] = defaultdict(list)
        self._trainers: dict[str, list[Start]] = defaultdict(list)
        self._strength: dict[str, float] = defaultdict(float)
        self._seat: dict[str, float] = defaultdict(float)

    def starts(self, horse: str, last: Optional[int] = None) -> list[Start]:
        """A horse's starts so far, oldest first, or only the latest ones."""
        return _latest(self._horses, horse, last)

    def won(self, horse: str, last: int = 10, least: int = 1) -> Optional[float]:
        """The share won of its latest starts, or ``None`` with fewer than ``least``."""
        return _share_won(self.starts(horse, last), least)

    def beaten(self, horse: str, last: int = 10, least: int = 1) -> Optional[float]:
        """The share of its rivals a horse beat in its latest starts: 1 when it won them all, about 0.5 for an average one."""
        found = self.starts(horse, last)
        return sum(s.beaten for s in found) / len(found) if len(found) >= max(1, least) else None

    def driver_won(self, driver: str, last: int = 100, least: int = 20) -> Optional[float]:
        """The share a driver won of the latest drives."""
        return _share_won(_latest(self._drivers, driver, last), least)

    def trainer_won(self, trainer: str, last: int = 100, least: int = 20) -> Optional[float]:
        """The share a trainer won with the latest runners."""
        return _share_won(_latest(self._trainers, trainer, last), least)

    def fastest(self, horse: str, last: int = 5) -> Optional[float]:
        """The best kilometre time of its latest starts, in seconds."""
        return min((s.time for s in self.starts(horse, last) if s.time is not None), default=None)

    def days_since(self, horse: str, day: str) -> Optional[int]:
        """Days from a horse's latest start to a day."""
        found = self._horses.get(horse)
        return (date.fromisoformat(day) - date.fromisoformat(found[-1].race.date)).days if found else None

    def rating(self, horse: str) -> float:
        """How strong the starts so far say a horse is. Every horse starts at 0."""
        return self._strength.get(horse, 0.0)

    def chances(self, race: Race) -> dict[str, float]:
        """The chance of each runner, going by the ratings of the horse and of its driver. They add up to 1."""
        weights = {r.horse: math.exp(self.rating(r.horse) + self._seat.get(r.driver, 0.0)) for r in race.runners}
        whole = sum(weights.values())
        return {k: v / whole for k, v in weights.items()}

    def add(self, result: Result) -> None:
        runners = result.race.runners
        weights = [math.exp(self.rating(r.horse) + self._seat.get(r.driver, 0.0)) for r in runners]
        for r, w in zip(runners, weights):
            # What it should have beaten of the others, set beside what it did.
            due = (sum(w / (w + x) for x in weights) - 0.5) / (len(runners) - 1)
            missed = result.beaten[r.horse] - due
            # A new horse moves fast, and one with many starts slowly. A driver moves much less.
            self._strength[r.horse] += HORSE_STEP * missed / (len(self._horses.get(r.horse, ())) + 2) ** 0.4
            if r.driver:
                self._seat[r.driver] += DRIVER_STEP * missed / (len(self._drivers.get(r.driver, ())) + 10) ** 0.4
        for r in runners:
            start = Start(result.race, r, r.horse == result.winner, result.beaten[r.horse], result.times.get(r.horse))
            self._horses[r.horse].append(start)
            if r.driver:
                self._drivers[r.driver].append(start)
            if r.trainer:
                self._trainers[r.trainer].append(start)


# How far a rating moves after a start. Chosen on races up to the end of 2024 and checked on later ones.
HORSE_STEP, DRIVER_STEP = 3.0, 0.8


def _latest(held: Mapping[str, list[Start]], who: str, last: Optional[int]) -> list[Start]:
    found = held.get(who, [])
    return found[-last:] if last else list(found)


def _share_won(found: list[Start], least: int) -> Optional[float]:
    return sum(s.won for s in found) / len(found) if len(found) >= max(1, least) else None


def best(values: Mapping[str, Optional[float]]) -> Optional[str]:
    """The horse with the highest value. ``None`` when it shares it, or when fewer than half of the horses have one."""
    known = sorted(((v, k) for k, v in values.items() if v is not None), reverse=True)
    if not known or 2 * len(known) < len(values) or len(known) > 1 and known[0][0] == known[1][0]:
        return None
    return known[0][1]


def basic(race: Race, past: Past) -> Optional[str]:
    """The guess to beat: the horse that beat the largest share of its rivals in its latest ten starts."""
    return best({r.horse: past.beaten(r.horse, 10) for r in race.runners})


@dataclass(frozen=True)
class Call:
    """What a rule said about one race, and what the basic guess said."""

    result: Result
    answer: Union[None, str, dict[str, float]]
    basic: Optional[str]

    @property
    def pick(self) -> Optional[str]:
        return best(self.answer) if isinstance(self.answer, dict) else self.answer

    @property
    def right(self) -> bool:
        return self.pick == self.result.winner


class BadAnswer(Exception):
    """The rule gave something that is not an answer."""


def _read(answer: Any, race: Race) -> Union[None, str, dict[str, float]]:
    if answer is None:
        return None
    horses = {r.horse for r in race.runners}
    if isinstance(answer, str) and answer in horses:
        return answer
    if isinstance(answer, Mapping) and answer and set(answer) <= horses:
        if all(isinstance(v, (int, float)) and not isinstance(v, bool) and 0 <= v < math.inf for v in answer.values()) and sum(answer.values()) > 0:
            whole = sum(answer.values())
            return {r.horse: float(answer.get(r.horse, 0)) / whole for r in race.runners}
    raise BadAnswer(f"The rule answered {str(answer)[:80]!r} for race {race.id} on {race.date}. It has to be the horse of one of the runners, a chance for each horse, or None.")


def run(results: Iterable[Result], rule: Rule, since: str = "") -> list[Call]:
    """Asks the rule about every race from ``since`` on. Earlier ones are only there to be known about."""
    past, calls = Past(), []
    ordered = sorted(results, key=lambda x: (x.race.date, x.race.id))
    for day, group in groupby(ordered, key=lambda x: x.race.date):
        todays = list(group)
        # The whole day is asked about first, and added after.
        if day >= since:
            calls += [Call(x, _read(rule(x.race, past), x.race), basic(x.race, past)) for x in todays]
        for x in todays:
            past.add(x)
    return calls


def _share(rows: list[bool]) -> Optional[float]:
    return round(100 * sum(rows) / len(rows), 1) if rows else None


def report(calls: Iterable[Call], *, tries: int = 2000) -> dict[str, Any]:
    """How often the rule picked the winner, beside drawing lots and beside the basic guess on the same races."""
    every = list(calls)
    spoke = [c for c in every if c.pick]
    both = [c for c in spoke if c.basic]
    out: dict[str, Any] = {
        "races": len(every), "answered": len(spoke), "right": _share([c.right for c in spoke]),
        "lots": round(sum(100 / len(c.result.race.runners) for c in spoke) / len(spoke), 1) if spoke else None,
        "compared": len(both), "right_when_compared": _share([c.right for c in both]), "basic_right": _share([c.basic == c.result.winner for c in both]),
        "differed": sum(c.pick != c.basic for c in both), "gain": None, "low": None, "high": None,
        "years": [{"year": y, "answered": len(g), "right": _share([c.right for c in g])} for y, g in _by_year(spoke)],
        "bands": _bands(every),
    }
    days: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    for c in both:
        d = days[c.result.race.date]
        d[0] += c.right - (c.basic == c.result.winner)
        d[1] += 1
    piles = list(days.values())
    if len(both) >= 200 and len(piles) >= 20:
        # Whole days are drawn again and again: races of one day belong together.
        luck = random.Random(1)
        drawn = sorted(100 * sum(d[0] for d in some) / sum(d[1] for d in some) for some in (luck.choices(piles, k=len(piles)) for _ in range(tries)))
        out.update(gain=round(100 * sum(d[0] for d in piles) / len(both), 1), low=round(drawn[int(tries * 0.025)], 1), high=round(drawn[int(tries * 0.975)], 1))
    return out


def _by_year(calls: list[Call]) -> list[tuple[str, list[Call]]]:
    found: dict[str, list[Call]] = defaultdict(list)
    for c in calls:
        found[c.result.race.date[:4]].append(c)
    return sorted(found.items())


def _bands(calls: list[Call]) -> list[dict[str, Any]]:
    """For a rule that gives chances: what it said about every horse beside what happened."""
    gave = [(p, horse == c.result.winner) for c in calls if isinstance(c.answer, dict) for horse, p in c.answer.items()]
    out, edges = [], (0, 5, 10, 20, 30, 50, 100)
    for low, high in zip(edges, edges[1:]):
        inside = [(p, w) for p, w in gave if low <= p * 100 < high or high == 100 and p == 1]
        if inside:
            out.append({"from": low, "to": high, "horses": len(inside), "said": round(100 * sum(p for p, _ in inside) / len(inside), 1), "won": _share([w for _, w in inside])})
    return out


def verdict(r: dict[str, Any]) -> str:
    """One sentence, and no surer than the figures are."""
    if r["gain"] is None:
        return "Too few races to compare the rule with the basic guess. It takes 200, on twenty days or more."
    span = f"{r['low']:+.1f} to {r['high']:+.1f} points"
    if r["low"] > 0:
        return f"Better than the basic guess, by {r['gain']:.1f} points. The real difference is probably {span}."
    if r["high"] < 0:
        return f"Worse than the basic guess, by {-r['gain']:.1f} points. The real difference is probably {span}."
    return f"No clear difference from the basic guess: {r['gain']:+.1f} points, and probably {span}. That could be luck."
