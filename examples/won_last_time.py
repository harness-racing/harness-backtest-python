"""Does a horse that has just won do it again, when the driver stays in the sulky?

Run: harness-backtest run examples/won_last_time.py --file races.jsonl
"""


def pick(race, past):
    found = []
    for r in race.runners:
        last = past.starts(r.horse, 1)
        if last and last[0].won and last[0].runner.driver == r.driver and past.days_since(r.horse, race.date) <= 21:
            found.append(r.horse)
    return found[0] if len(found) == 1 else None
