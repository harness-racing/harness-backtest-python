"""Results from the Harness Racing API, and the file they are kept in, so they are read once."""

from __future__ import annotations

import json
import os
import re
from dataclasses import replace
from datetime import date, timedelta
from typing import Any, Callable, Optional

from .api import Api
from .engine import Race, Result, Runner
from .people import joined

DAYS_A_CALL = 31  # The API gives at most this many days in one call.
DID_NOT_RUN = ("scratch", "withdraw", "non_runner", "declared", "not_run")
SMALLEST = 4  # Of some races only the winner is held.


def _part(row: dict[str, Any], name: str) -> dict[str, Any]:
    part = row.get(name)
    return part if isinstance(part, dict) else {}


def _whole(v: Any) -> Optional[int]:
    return v if type(v) is int and v > 0 else None


def seconds(text: Any) -> Optional[float]:
    """A kilometre time such as 1:16.1 in seconds."""
    m = re.fullmatch(r"(\d):([0-5]\d(?:[.,]\d+)?)", str(text or "").strip())
    return round(60 * int(m[1]) + float(m[2].replace(",", ".")), 2) if m else None


def result_of(row: dict[str, Any], names: dict[str, str]) -> Optional[Result]:
    """One race, or ``None`` when its runners are not all held or it has no winner by itself."""
    ran = [r for r in row.get("runners") or [] if isinstance(r, dict) and not any(w in str(r.get("status") or "") for w in DID_NOT_RUN)]
    horses = [_part(r, "horse").get("id") for r in ran]
    won = [r for r in ran if r.get("place") == 1]
    if row.get("every_runner") is False or len(ran) < SMALLEST or len(won) != 1 or not all(horses) or len(set(horses)) < len(horses) or not row.get("id") or not row.get("date"):
        return None
    runners, beaten, times = [], {}, {}
    placed = sorted(p for r in ran if (p := _whole(r.get("place"))))
    for r in ran:
        who = {k: _part(r, k) for k in ("horse", "driver", "trainer")}
        names.update({str(p["id"]): str(p.get("name") or p["id"]) for p in who.values() if p.get("id")})
        horse, place, time = str(who["horse"]["id"]), _whole(r.get("place")), None if r.get("galloped") else seconds(r.get("km_time"))
        # Horses on the same place share it, and those with no place share all that are left.
        rank = placed.index(place) + (placed.count(place) + 1) / 2 if place else (len(placed) + 1 + len(ran)) / 2
        beaten[horse] = round((len(ran) - rank) / (len(ran) - 1), 3)
        if time:
            times[horse] = time
        runners.append(Runner(horse, str(who["driver"].get("id") or ""), str(who["trainer"].get("id") or ""), _whole(r.get("number")) or 0, _whole(r.get("post")), _whole(r.get("start_distance_m")) or _whole(row.get("distance_m")),
                              *(names.get(str(p.get("id")), "") for p in who.values())))
    course = _part(row, "racecourse")
    names[str(course.get("id"))] = str(course.get("name") or "")
    # By number, as on the card: the order the API gives them in would tell who won.
    runners.sort(key=lambda r: (r.number, r.horse))
    race = Race(str(row["id"]), str(row["date"])[:10], tuple(runners), names[str(course.get("id"))], _whole(row.get("distance_m")), str(row.get("start") or ""), str(row.get("gait") or ""))
    return Result(race, str(_part(won[0], "horse")["id"]), beaten, times)


def one_person(results: list[Result], names: dict[str, str]) -> list[Result]:
    """The same races, with every driver and trainer under one id."""
    drivers, trainers = (joined(((x.race.id, getattr(r, k)) for x in results for r in x.race.runners if getattr(r, k)), names) for k in ("driver", "trainer"))
    if not drivers and not trainers:
        return results
    return [replace(x, race=replace(x.race, runners=tuple(replace(r, driver=drivers.get(r.driver, r.driver), trainer=trainers.get(r.trainer, r.trainer)) for r in x.race.runners))) for x in results]


def read(api: Api, country: str, first: date, last: date, tell: Callable[[int, int], None]) -> tuple[list[Result], int]:
    """Every race between two days, and how many had to be left out."""
    found: dict[str, Optional[Result]] = {}
    names: dict[str, str] = {}
    at, whole, before = first, (last - first).days + 1, 0
    while at <= last:
        until = min(last, at + timedelta(days=DAYS_A_CALL - 1))
        share = whole / ((until - first).days + 1)
        days: dict[str, Any] = {"from": at.isoformat(), "to": until.isoformat()}
        for row in api.rows("/archive/results", country=country, **days):
            found[str(row.get("id"))] = result_of(row, names)
            tell(len(found), max(len(found), round((before + api.total) * share)))
        before, at = len(found), until + timedelta(days=1)
    held = one_person([x for x in found.values() if x], names)
    return held, len(found) - len(held)


def keep(path: str, results: list[Result]) -> None:
    """The names on the first line, then one race a line. Written beside the file first, so a run that is cut off leaves nothing half done."""
    names: dict[str, str] = {}
    for x in results:
        for r in x.race.runners:
            names.update({r.horse: r.name, r.driver: r.driver_name, r.trainer: r.trainer_name})
    with open(path + ".part", "w", encoding="utf-8") as f:
        f.write(json.dumps({"names": names}, ensure_ascii=False) + "\n")
        for x in results:
            q = x.race
            f.write(json.dumps([q.id, q.date, q.racecourse, q.distance_m, q.start, q.gait, x.winner,
                                [[r.horse, r.driver, r.trainer, r.number, r.post, r.distance_m, x.beaten[r.horse], x.times.get(r.horse)] for r in q.runners]], ensure_ascii=False) + "\n")
    os.replace(path + ".part", path)


def load(path: str) -> list[Result]:
    out = []
    with open(path, encoding="utf-8") as f:
        names: dict[str, str] = json.loads(f.readline() or '{"names": {}}')["names"]
        for line in f:
            key, day, course, distance, start, gait, winner, rows = json.loads(line)
            runners = tuple(Runner(*r[:6], *(names.get(k, "") for k in r[:3])) for r in rows)
            out.append(Result(Race(key, day, runners, course, distance, start, gait), winner, {r[0]: r[6] for r in rows}, {r[0]: r[7] for r in rows if r[7]}))
    return out


def ranged(first: str, last: Optional[str]) -> tuple[date, date]:
    """The days asked for, up to yesterday when the last is left out."""
    return date.fromisoformat(first), date.fromisoformat(last) if last else date.today() - timedelta(days=1)
