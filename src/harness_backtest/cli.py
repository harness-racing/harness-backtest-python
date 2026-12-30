"""The harness-backtest command."""

from __future__ import annotations

import argparse
import getpass
import json
import os
import sys
import traceback
from datetime import date
from typing import Any, Optional

from . import collect
from ._version import __version__
from .api import BASE_URL, Api, ApiError
from .engine import BadAnswer, Result, Rule, report, run, verdict
from .rules import RULES, STARTER
from .screen import paint, progress, say

FREE_KEY = "https://harnessracingapi.com/account"
PLANS = "https://harnessracingapi.com/pricing"


class Stop(Exception):
    """Ends the run with a message for the person."""


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="harness-backtest", description="Test a rule for picking harness racing winners on past races.", epilog=f"Needs a Harness Racing API key for reading races: {FREE_KEY}")
    p.add_argument("--version", action="version", version=f"harness-backtest {__version__}")
    todo = p.add_subparsers(dest="what", required=True)
    r = todo.add_parser("read", help="read past races into a file, once")
    r.add_argument("-f", "--file", required=True, help="where to keep them, such as races.jsonl")
    r.add_argument("--from", dest="first", required=True, metavar="DATE", help="first day, as YYYY-MM-DD")
    r.add_argument("--to", dest="last", metavar="DATE", help="last day (yesterday)")
    r.add_argument("-c", "--country", type=str.upper, default="SE", help="two letters, such as SE, NO, FI or FR (SE)")
    n = todo.add_parser("new", help="write a rule to start from")
    n.add_argument("path", help="such as my_rule.py")
    t = todo.add_parser("run", help="try a rule on the races in a file")
    t.add_argument("rule", help="your own file, such as my_rule.py, or one of: " + ", ".join(RULES))
    t.add_argument("-f", "--file", required=True, help="the file that read made")
    t.add_argument("--since", metavar="DATE", help="the first day to count, as YYYY-MM-DD. Earlier races are only known about. The first fifth when left out")
    t.add_argument("--json", action="store_true", help="print the answer as JSON")
    todo.add_parser("rules", help="the rules that come with it")
    return p


def connect() -> Api:
    key = os.environ.get("HARNESS_API_KEY", "").strip()
    if not key and sys.stdin.isatty():
        say(f"A Harness Racing API key is needed. Get one: {FREE_KEY}")
        key = getpass.getpass("Paste the key (it stays hidden, and is not kept): ").strip()
    if not key:
        raise Stop(f"No API key. Set HARNESS_API_KEY. Get one: {FREE_KEY}")
    return Api(key, base_url=os.environ.get("HARNESS_BASE_URL", BASE_URL))


def read(args: argparse.Namespace) -> None:
    try:
        first, last = collect.ranged(args.first, args.last)
    except ValueError:
        raise Stop("A day is written as 2026-10-01.") from None
    if first > last:
        raise Stop("--from comes after --to.")
    if len(args.country) != 2 or not args.country.isalpha():
        raise Stop("A country is two letters, such as SE.")
    if os.path.exists(args.file):
        raise Stop(f"{args.file} is already there. Delete it to read the races again, or name another file.")
    api = connect()
    found, left = collect.read(api, args.country, first, last, progress)
    if not found:
        raise Stop("No finished races came back for that.")
    collect.keep(args.file, found)
    say(f"{len(found):,} races kept in {args.file}, in {api.calls:,} calls." + (f" {left:,} left out: not all runners held, or no single winner." if left else ""))
    say(f"Now try a rule: harness-backtest run winner --file {args.file}")


def new(args: argparse.Namespace) -> None:
    if os.path.exists(args.path):
        raise Stop(f"{args.path} is already there.")
    with open(args.path, "w", encoding="utf-8") as f:
        f.write(STARTER.replace("@FILE@", args.path))
    say(f"Wrote {args.path}. Change it, then: harness-backtest run {args.path} --file races.jsonl")


def load_rule(name: str) -> Rule:
    if name in RULES:
        return RULES[name]
    if not os.path.isfile(name):
        raise Stop(f"No rule called {name}, and no such file. The rules that come with it: {', '.join(RULES)}.")
    space: dict[str, Any] = {"__name__": "rule", "__file__": name}
    with open(name, encoding="utf-8") as f:
        source = f.read()
    try:
        exec(compile(source, name, "exec"), space)  # your own file, run as you would run it yourself
    except Exception as e:
        raise Stop(f"{name} could not be read. {type(e).__name__}: {e}") from None
    if not callable(space.get("pick")):
        raise Stop(f"{name} needs a function called pick(race, past).")
    return space["pick"]  # type: ignore[no-any-return]


def first_day(results: list[Result]) -> str:
    """After the first fifth of the races, so that the rule has a past to go on."""
    days = sorted(x.race.date for x in results)
    return days[len(days) // 5]


def test(args: argparse.Namespace) -> dict[str, Any]:
    rule = load_rule(args.rule)
    if not os.path.isfile(args.file):
        raise Stop(f"No file called {args.file}. Make it with: harness-backtest read --from {date.today().year - 2}-01-01 --file {args.file}")
    results = collect.load(args.file)
    if not results:
        raise Stop(f"{args.file} holds no races.")
    if args.since:
        try:
            date.fromisoformat(args.since)
        except ValueError:
            raise Stop("--since is a day, such as 2026-01-01.") from None
    since = args.since or first_day(results)
    try:
        calls = run(results, rule, since)
    except BadAnswer as e:
        raise Stop(str(e)) from None
    except Exception as e:
        where = traceback.extract_tb(e.__traceback__)[-1]
        raise Stop(f"The rule failed at line {where.lineno} of {os.path.basename(where.filename)}. {type(e).__name__}: {e}") from None
    if not calls:
        raise Stop("No races from that day on.")
    return {"rule": args.rule, "since": since, "until": max(x.race.date for x in results), "known_before": len(results) - len(calls), **report(calls)}


def show(d: dict[str, Any]) -> None:
    print("\n" + paint(d["rule"], "blue") + f"   {d['races']:,} races, {d['since']} to {d['until']}, with {d['known_before']:,} earlier ones to go on\n")
    if not d["answered"]:
        print("  The rule had no opinion on any of them.")
        return
    print(f"  It had an opinion on   {d['answered']:,} ({100 * d['answered'] / d['races']:.0f}%)")
    print(f"  And picked the winner  {d['right']}%")
    print(f"  Drawing lots would     {d['lots']}%")
    if d["compared"]:
        print(f"\n  Where the basic guess had one too, {d['compared']:,} races:")
        print(f"    the rule             {d['right_when_compared']}%")
        print(f"    the basic guess      {d['basic_right']}%")
        print(f"    they disagreed on    {d['differed']:,}")
    print("\n  " + verdict(d))
    if len(d["years"]) > 1:
        print("\n  Year    Opinions   Right")
        for y in d["years"]:
            print(f"  {y['year']} {y['answered']:>11,} {y['right']:>6}%")
    if d["bands"]:
        print(f"\n  {'Chance it gave a horse':<24} {'Horses':>8} {'Said':>7} {'Won':>7}")
        for b in d["bands"]:
            print(f"  {str(b['from']) + ' to ' + str(b['to']) + '%':<24} {b['horses']:>8,} {b['said']:>6}% {b['won']:>6}%")
    print("\nThe basic guess is the horse that beat the largest share of its rivals in its latest ten starts.")


def main(argv: Optional[list[str]] = None) -> int:
    args = parser().parse_args(argv)
    try:
        if args.what == "read":
            read(args)
        elif args.what == "new":
            new(args)
        elif args.what == "rules":
            for name, rule in RULES.items():
                print(f"  {name:<14} {(rule.__doc__ or '').strip()}")
        else:
            done = test(args)
            if args.json:
                print(json.dumps(done, indent=2, ensure_ascii=False))
            else:
                show(done)
    except Stop as e:
        say(f"Stopped: {e}")
        return 1
    except ApiError as e:
        say(f"Stopped: {e}")
        if e.status == 403:
            say(f"Whole months need the Archive plan: {PLANS}")
        return 1
    except KeyboardInterrupt:
        say("\nStopped.")
        return 130
    except OSError as e:
        say(f"Stopped: {e}")
        return 1
    return 0
