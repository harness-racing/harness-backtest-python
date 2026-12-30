"""Rules that come with the tool, to try and to copy from. Each is given the race to come and what was known before it."""

from __future__ import annotations

from .engine import Answer, Past, Race, Rule, best


def winner(race: Race, past: Past) -> Answer:
    """The horse that won the largest share of its last ten starts, with five or more behind it."""
    return best({r.horse: past.won(r.horse, 10, least=5) for r in race.runners})


def driver(race: Race, past: Past) -> Answer:
    """The horse whose driver won the largest share of the last hundred drives."""
    return best({r.horse: past.driver_won(r.driver) for r in race.runners})


def trainer(race: Race, past: Past) -> Answer:
    """The horse whose trainer won the largest share with the last hundred runners."""
    return best({r.horse: past.trainer_won(r.trainer) for r in race.runners})


def fastest(race: Race, past: Past) -> Answer:
    """The horse with the best kilometre time in its last five starts."""
    times = {r.horse: past.fastest(r.horse) for r in race.runners}
    return best({k: None if t is None else -t for k, t in times.items()})


def rested(race: Race, past: Past) -> Answer:
    """The horse with the most days off, of those that ran in the last month."""
    days = {r.horse: past.days_since(r.horse, race.date) for r in race.runners}
    return best({k: float(d) if d is not None and d <= 31 else None for k, d in days.items()})


def rating(race: Race, past: Past) -> Answer:
    """A chance for each horse, from a rating of the horses and the drivers, once half the field has five starts."""
    known = sum(len(past.starts(r.horse, 5)) == 5 for r in race.runners)
    return past.chances(race) if 2 * known >= len(race.runners) else None


RULES: dict[str, Rule] = {"winner": winner, "driver": driver, "trainer": trainer, "fastest": fastest, "rested": rested, "rating": rating}

STARTER = '''"""A rule for harness-backtest. Change it, then: harness-backtest run @FILE@ --file races.jsonl"""

from harness_backtest import best


def pick(race, past):
    """Answer the horse of one of the runners, a chance for each horse, or None for no opinion.

    race.runners holds the runners by number. Each has horse, driver, trainer, number, post, distance_m and name.
    race also has date, racecourse, distance_m, start and gait.
    past knows every result up to the day before:
        past.won(r.horse, 10)            the share won of its last ten starts
        past.beaten(r.horse, 10)         the share of its rivals it beat in them
        past.driver_won(r.driver)        the share the driver won of the last hundred
        past.fastest(r.horse)            its best kilometre time of the last five, in seconds
        past.days_since(r.horse, race.date)
        past.starts(r.horse)             all of its starts, oldest first
    best() gives the horse with the highest value, or None when there is no single one.
    """
    return best({r.horse: past.beaten(r.horse, 3, least=3) for r in race.runners})
'''
