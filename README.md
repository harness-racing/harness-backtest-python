# Test your own harness racing theory on past races

Write a short rule in Python for picking the winner of a trotting or pacing race. This tool tries it on past races in date order, shows how often it was right, and sets it beside a basic guess on the same races.

A rule only gets what was known before each race: every result up to the day before, and never the race itself. The race it is given has no result in it, so it cannot look by accident.

The races come from the [Harness Racing API](https://harnessracingapi.com), with more than a million results from Sweden, France, Norway, Finland and other countries. The tool is plain Python with nothing to install beside it.

[Website](https://harnessracingapi.com) · [Documentation](https://harnessracingapi.com/documentation) · [Get a key](https://harnessracingapi.com/account) · [Plans](https://harnessracingapi.com/pricing) · [Support](https://harnessracingapi.com/support)

```bash
pip install git+https://github.com/harness-racing/harness-backtest-python
harness-backtest read --country SE --from 2025-01-01 --file races.jsonl
harness-backtest run winner --file races.jsonl
```

## Contents

- [Quick start](#quick-start)
- [Write a rule](#write-a-rule)
- [What it prints](#what-it-prints)
- [What the rules did](#what-the-rules-did)
- [What a rule can ask](#what-a-rule-can-ask)
- [Choices](#choices)
- [How it stays fair](#how-it-stays-fair)
- [Use it in your own code](#use-it-in-your-own-code)
- [The API calls it makes](#the-api-calls-it-makes)
- [Questions](#questions)

## Quick start

1. Get a [key](https://harnessracingapi.com/account), and set it as `HARNESS_API_KEY`, or paste it when asked. It is not kept. Whole months need the [Archive plan](https://harnessracingapi.com/pricing).
2. Read the races into a file, once. After that you can try as many rules as you like without another call:

```bash
harness-backtest read --country SE --from 2025-01-01 --file races.jsonl
```

3. Try a rule that comes with it. `harness-backtest rules` lists them all:

```bash
harness-backtest run driver --file races.jsonl
```

Python 3.9 or newer.

## Write a rule

Start from a file that already works:

```bash
harness-backtest new my_rule.py
harness-backtest run my_rule.py --file races.jsonl
```

A rule is one function, `pick`. This one backs a horse that has just won, when it is the only one in the race and keeps its driver:

```python
def pick(race, past):
    found = []
    for r in race.runners:
        last = past.starts(r.horse, 1)
        if last and last[0].won and last[0].runner.driver == r.driver:
            found.append(r.horse)
    return found[0] if len(found) == 1 else None
```

It answers one of these:

| Answer | Meaning |
|---|---|
| `r.horse` | This runner wins |
| `{r.horse: 0.4, ...}` | A chance for each horse. They are scaled to add up to 1. You then also see how often such chances came true |
| `None` | No opinion. The race is not counted |

Most rules are a figure for each horse, and `best()` picks the highest:

```python
from harness_backtest import best

def pick(race, past):
    return best({r.horse: past.driver_won(r.driver, 50) for r in race.runners})
```

## What it prints

- **How often it had an opinion, and how often it picked the winner**, beside what drawing lots would do in fields of that size.
- **The same for the basic guess**, on exactly the races where both had an opinion. The basic guess is the horse that beat the largest share of its rivals in its latest ten starts.
- **One sentence on whether the difference is real**, with the range it probably lies in. A rule that is right 30% of the time says little until you know what the basic guess did.
- **Each year apart**, since a rule can work in one year only.
- **Said against won**, for a rule that gives chances.

## What the rules did

Six rules and one example, tried on every race held in full from January 2023 to 27 December 2026: 30,061 in Sweden and 12,530 in Norway. The first fifth was only there to be known about, so the rules were judged from October 2023 on.

**The rating was the best rule in both countries, and the only one that beat the basic guess in Norway.** Each figure is the share of races in which the rule picked the winner, beside the basic guess on the same races:

| Rule | Sweden | Basic guess | Difference, probably | Norway | Basic guess | Difference, probably |
|---|---|---|---|---|---|---|
| `rating` | **28.5%** | 23.5% | +4.4 to +5.7 | **33.8%** | 29.8% | +3.1 to +4.8 |
| `trainer` | 24.1% | 23.3% | +0.1 to +1.6 | 25.2% | 29.5% | -5.8 to -2.8 |
| `winner` | 23.5% | 24.5% | -1.7 to -0.2 | 30.0% | 31.2% | -2.4 to -0.1 |
| `won_last_time.py` | 22.9% | 24.4% | -2.8 to 0.0 | 30.2% | 31.5% | -3.2 to +0.7 |
| `driver` | 20.7% | 23.4% | -3.5 to -2.0 | 19.5% | 29.8% | -11.5 to -9.1 |
| `fastest` | 18.5% | 23.6% | -5.9 to -4.3 | 23.6% | 29.9% | -7.5 to -5.0 |
| `rested` | 10.1% | 23.3% | -14.0 to -12.5 | 13.1% | 29.9% | -18.2 to -15.3 |

- **Drawing lots would be right about 10% of the time in Sweden and 12% in Norway.** Backing the horse with the most days off, of those that ran in the last month, was hardly better than that.
- **The rating holds on races it was not set on.** How far it moves after a start was chosen on the races up to the end of 2024. In 2025 and 2026 it picked 28.4% and 29.0% of the winners in Sweden, and 33.4% and 34.0% in Norway, as often as before.
- **Its chances are a little too careful.** Horses it gave 20 to 30% were given 24% on average, and 27% of them won, in both countries. Those it gave less than 5% were given 3.2%, and 2 in 100 won.
- **The trainer's edge in Sweden is thin.** The range only just stays above nothing, and with seven rules tried at once one can get there by luck. In Norway the same rule fell well behind.
- **The fastest kilometre time is a poor guide by itself.** It was five to six points behind the basic guess. Distance, start and track are all in that time.

These are Swedish and Norwegian races. Other countries may differ.

## What a rule can ask

`race` has `runners`, by the number on the card, and `date`, `racecourse`, `distance_m`, `start` and `gait`. Each runner has `horse`, `driver` and `trainer`, which are ids, their `name`, `driver_name` and `trainer_name`, and `number`, `post` and `distance_m`. `past` knows every result up to the day before:

| Call | What it gives |
|---|---|
| `past.won(horse, 10)` | The share won of its last ten starts, or `None` for a newcomer. `least=5` wants at least five |
| `past.beaten(horse, 10)` | The share of its rivals it beat in them: 1 for winning them all |
| `past.driver_won(driver, 100)` | The share a driver won of the last hundred drives, from twenty on |
| `past.trainer_won(trainer, 100)` | The same for a trainer |
| `past.fastest(horse, 5)` | Its best kilometre time in the last five starts, in seconds |
| `past.days_since(horse, race.date)` | Days since it last ran |
| `past.rating(horse)` | A strength from who beat whom, 0 for a newcomer |
| `past.chances(race)` | A chance for each runner, from the ratings of the horses and the drivers. They are [on the careful side](#what-the-rules-did) |
| `past.starts(horse, 5)` | The latest five starts. Each has `won`, `beaten`, `time`, `runner` and `race` |

## Choices

| Choice | What it does |
|---|---|
| `read --country NO` | The country, as two letters. Sweden when left out |
| `read --from 2024-01-01 --to 2025-12-31` | The days to read. Up to yesterday when `--to` is left out |
| `run --since 2026-01-01` | The first day to count. Earlier races are only there to be known about. Left out, the first fifth of the file is kept for that |
| `run --json` | The whole answer as JSON |

## How it stays fair

- **A whole day is asked about before any of it is known.** A result only counts from the next day on.
- **The runners stand by number, not by place.** In the order of arrival, a rule that takes the first of two equals would be right far too often. [The tests](tests/test_engine.py) check that number 1 wins no more than its share in made-up races.
- **The start is not counted.** With no past to go on, every rule would look poor there.
- **Horses that did not start are taken out**, and races are left out when not all runners are held or two horses share the win. A horse that galloped or was disqualified still counts as one that did not win.
- **The range comes from drawing whole days again and again.** Races of one day belong together, and treating them apart would make luck look like skill.
- **Try many rules and one will look good by chance.** Choose your rule on some years, then check it once on another: `--since` does that.

Drivers are those who drove. A late change of driver was known at the off, but maybe not the evening before.

## Use it in your own code

```python
from harness_backtest import report, run, verdict
from harness_backtest.collect import load

def pick(race, past):
    return past.chances(race) if all(past.starts(r.horse) for r in race.runners) else None

result = report(run(load("races.jsonl"), pick, since="2026-01-01"))
print(result["right"], result["basic_right"])
print(verdict(result))
```

For anything else in the API, use the [Python client](https://github.com/harness-racing/python-sdk). To set kilometre times from different tracks, distances and starts side by side, there is [kilometre-times](https://github.com/harness-racing/kilometre-times).

## The API calls it makes

| Call | How many |
|---|---|
| [`GET /v1/archive/results`](https://harnessracingapi.com/documentation/archive-results) | One for every fifty races, a month at a time |

Trying a rule makes none. Over the minute's limit it waits as long as the API asks.

## Questions

**What if one person is held under two ids?** Then they are one person here. Two ids are joined when the full name is the same and the two never met in a race. A name with only an initial is left alone, since a father and a son can share it. Many Norwegian drivers are held under several ids, so for now they are joined by name in this way. Two people with the same full name who never met would count as one.

**Can it tell me who will win tomorrow?** No. It tests ideas on races already run.

**Why is the best kilometre time not enough?** A race off the autostart is faster than one from a standing start, a short one faster than a long one, and tracks differ. `past.fastest()` gives the time as it was run.

**My rule is right 25% of the time. Is it good?** In a field of ten, drawing lots gives 10%. Look at the basic guess beside it: if that was right as often, the rule has only found the easy races.

**Something is wrong or missing.** For the data or your account, use the [support page](https://harnessracingapi.com/support). For this tool, open an [issue](https://github.com/harness-racing/harness-backtest-python/issues).

## Licence

The code is MIT licensed, see [LICENSE](LICENSE). The data is under the [API's terms](https://harnessracingapi.com/terms).
