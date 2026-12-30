from __future__ import annotations

import random

import pytest

from harness_backtest import Past, Race, Result, Runner, best, report, run, verdict
from harness_backtest.engine import BadAnswer, basic
from harness_backtest.rules import RULES
from worlds import world


def result(n: int, day: str, *order: str) -> Result:
    """A small race, by the order of arrival. The driver of horse x is Dx."""
    runners = tuple(Runner(h, f"D{h}", "T", k + 1) for k, h in enumerate(sorted(order)))
    return Result(Race(f"r{n}", day, runners), order[0], {h: 1 - k / (len(order) - 1) for k, h in enumerate(order)}, {h: 75.0 + k for k, h in enumerate(order)})


def skill(horse: str) -> int:
    return -int(horse[1:])


def test_a_rule_never_sees_a_result_of_the_same_day_or_later() -> None:
    races = world(1, races=300, days=40)
    seen: list[tuple[str, list[str]]] = []

    def spy(race: Race, past: Past) -> None:
        assert not any(hasattr(race, x) for x in ("winner", "beaten", "times"))
        seen.append((race.date, [s.race.date for r in race.runners for s in past.starts(r.horse)]))

    run(races, spy)
    assert len(seen) == len(races) and all(d < day for day, known in seen for d in known) and any(known for _, known in seen)


def test_the_order_of_the_file_does_not_matter() -> None:
    races = world(2, races=400)
    mixed = random.Random(3).sample(races, len(races))
    assert report(run(races, RULES["rating"])) == report(run(mixed, RULES["rating"]))


def test_what_is_known() -> None:
    past = Past()
    for x in (result(1, "2026-01-01", "x", "y", "z"), result(2, "2026-01-05", "y", "x", "z"), result(3, "2026-01-09", "z", "w", "x")):
        past.add(x)
    assert past.won("x") == pytest.approx(1 / 3) and past.won("x", 1) == 0 and past.won("x", 10, least=4) is None
    assert past.beaten("x") == 0.5 and past.beaten("x", 1) == 0 and past.beaten("nobody") is None
    assert past.days_since("x", "2026-01-12") == 3 and past.days_since("nobody", "2026-01-12") is None
    assert past.fastest("x") == 75 and past.fastest("x", 1) == 77 and past.fastest("nobody") is None
    assert past.driver_won("Dx") is None and past.driver_won("Dx", least=1) == pytest.approx(1 / 3) and past.trainer_won("T", 6, least=6) == pytest.approx(1 / 3)
    assert [s.won for s in past.starts("x")] == [True, False, False] and len(past.starts("x", 2)) == 2
    assert past.rating("y") > 0 > past.rating("w") - 1 and past.rating("nobody") == 0
    chances = past.chances(result(4, "2026-01-12", "x", "y", "new").race)
    assert sum(chances.values()) == pytest.approx(1) and max(chances, key=lambda h: chances[h]) == "y"


def test_best_gives_one_horse_or_none() -> None:
    assert best({"a": 0.2, "b": 0.5, "c": None}) == "b"
    assert best({"a": 0.5, "b": 0.5}) is None and best({"a": 0.5, "b": None, "c": None}) is None and best({}) is None


def test_earlier_races_are_known_about_and_not_counted() -> None:
    calls = run(world(4, races=300, days=60), lambda race, past: race.runners[0].horse if past.starts(race.runners[0].horse) else None, "2025-02-01")
    assert min(c.result.race.date for c in calls) == "2025-02-01" and sum(bool(c.pick) for c in calls) > 100


def test_a_real_advantage_is_found_and_luck_is_not() -> None:
    races = world(5, races=3000)
    good = report(run(races, lambda race, past: max((r.horse for r in race.runners), key=skill), "2025-04-01"))
    assert good["low"] > 0 and verdict(good).startswith("Better")
    lots = random.Random(9)
    bad = report(run(races, lambda race, past: lots.choice(race.runners).horse, "2025-04-01"))
    assert bad["high"] < 0 and bad["lots"] == 11.1 and bad["right"] == pytest.approx(11.1, abs=2) and verdict(bad).startswith("Worse")
    # The basic guess against itself, but for one race in fifty drawn by lot.
    nearly = report(run(races[:900], lambda race, past: lots.choice(race.runners).horse if lots.random() < 0.02 else basic(race, past), "2025-02-01"))
    assert nearly["low"] <= 0 <= nearly["high"] and "could be luck" in verdict(nearly)


def test_the_number_on_the_card_wins_no_more_than_its_share() -> None:
    r = report(run(world(6, races=3000), lambda race, past: race.runners[0].horse))
    assert r["right"] == pytest.approx(r["lots"], abs=1.8)


def test_chances_are_set_beside_what_happened() -> None:
    r = report(run(world(7, races=6000, days=700, spread=1.2), RULES["rating"], "2025-08-01"))
    assert len(r["bands"]) >= 4 and all(abs(b["said"] - b["won"]) < 4 for b in r["bands"] if b["horses"] > 1000), r["bands"]
    assert sum(b["horses"] for b in r["bands"]) == 9 * r["races"]


def test_chances_need_not_add_up() -> None:
    call = run([result(1, "2026-01-01", "x", "y", "z")], lambda race, past: {"x": 3, "y": 1})[0]
    assert call.answer == {"x": 0.75, "y": 0.25, "z": 0} and call.pick == "x" and call.right
    even = run([result(1, "2026-01-01", "x", "y")], lambda race, past: {"x": 1, "y": 1})[0]
    assert even.pick is None


def test_too_little_to_compare() -> None:
    r = report(run(world(8, races=60), RULES["winner"]))
    assert r["gain"] is None and verdict(r).startswith("Too few") and report([])["right"] is None


@pytest.mark.parametrize("answer", ["nobody", 1, True, ["x"], {}, {"x": -1}, {"x": 0}, {"x": float("nan")}, {"nobody": 1}, {"x": "1"}])
def test_an_answer_that_makes_no_sense_is_refused(answer: object) -> None:
    with pytest.raises(BadAnswer):
        run([result(1, "2026-01-01", "x", "y")], lambda race, past: answer)  # type: ignore[arg-type,return-value]


@pytest.mark.parametrize("name", sorted(RULES))
def test_every_rule_that_comes_with_it(name: str) -> None:
    r = report(run(world(9, races=4000), RULES[name], "2025-06-01"))
    assert r["answered"] > 0.6 * r["races"] and (RULES[name].__doc__ or "").strip().endswith(".")
    if name not in ("rested", "trainer"):  # In this world they say nothing.
        assert r["right"] > r["lots"], name
