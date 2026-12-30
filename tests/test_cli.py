from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from harness_backtest import cli, collect


def run(capsys: pytest.CaptureFixture[str], *args: str) -> tuple[int, str, str]:
    code = cli.main(list(args))
    got = capsys.readouterr()
    return code, got.out, got.err


@pytest.fixture
def kept(server: Any, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> str:
    path = str(tmp_path / "races.jsonl")
    code, _, err = run(capsys, "read", "--file", path, *"--from 2025-01-01 --to 2026-05-31".split())
    assert code == 0, err
    server.asked.clear()
    return path


def test_read_then_try_a_rule_without_another_call(server: Any, kept: str, capsys: pytest.CaptureFixture[str]) -> None:
    code, out, err = run(capsys, "run", "winner", "--file", kept)
    assert code == 0, err
    assert "basic guess" in out and "None" not in out and not server.asked
    d = json.loads(run(capsys, "run", "rating", "--file", kept, "--json")[1])
    assert d["races"] > 100 and d["known_before"] > 0 and d["right"] > d["lots"] and d["bands"]


def test_the_file_gives_back_what_was_kept(kept: str, tmp_path: Path) -> None:
    held = collect.load(kept)
    again = str(tmp_path / "again.jsonl")
    collect.keep(again, held)
    assert collect.load(again) == held and held[5].times and not Path(again + ".part").exists()


def test_a_rule_of_your_own(kept: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    mine = str(tmp_path / "my_rule.py")
    assert run(capsys, "new", mine)[0] == 0
    assert run(capsys, "new", mine)[0] == 1
    code, out, err = run(capsys, "run", mine, "--file", kept)
    assert code == 0 and "It had an opinion on" in out, err
    for text, said in (("def pick(m, past):\n    return 1 / 0\n", "failed at line 2 of my_rule.py. ZeroDivisionError"), ("def pick(m, past):\n    return 'home'\n", "'home'"),
                       ("x = 1\n", "needs a function called pick"), ("def pick(:\n", "SyntaxError")):
        Path(mine).write_text(text)
        code, out, err = run(capsys, "run", mine, "--file", kept)
        assert code == 1 and not out and said in err, err


def test_a_rule_with_no_opinion(kept: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    (tmp_path / "quiet.py").write_text("def pick(m, past):\n    return None\n")
    code, out, _ = run(capsys, "run", str(tmp_path / "quiet.py"), "--file", kept)
    assert code == 0 and "no opinion on any" in out


def test_rules_are_listed(capsys: pytest.CaptureFixture[str]) -> None:
    code, out, _ = run(capsys, "rules")
    assert code == 0 and "fastest" in out and "None" not in out


def test_mistakes_are_said_plainly(server: Any, kept: str, tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch) -> None:
    for args, said in ((("run", "nothing", "--file", kept), "No rule called"), (("run", "winner", "--file", str(tmp_path / "none")), "No file called"),
                       (("run", "winner", "--file", kept, "--since", "soon"), "--since is a day"), (("run", "winner", "--file", kept, "--since", "2099-01-01"), "No races from that day"),
                       (("read", "--file", kept, *"--from 2025-01-01 --to 2026-05-31".split()), "already there"), (("read", "--file", str(tmp_path / "x"), "--from", "2026-02-01", "--to", "2026-01-01"), "comes after")):
        code, _, err = run(capsys, *args)
        assert code == 1 and said in err, err
    server.fail = [(403, {"error": {"code": "upgrade_required", "message": "Not on this plan."}}, {})]
    code, _, err = run(capsys, "read", "--file", str(tmp_path / "x"), *"--from 2025-01-01 --to 2026-05-31".split())
    assert code == 1 and "Archive" in err and not (tmp_path / "x").exists()
    monkeypatch.setenv("HARNESS_API_KEY", "")
    code, _, err = run(capsys, "read", "--file", str(tmp_path / "x"), *"--from 2025-01-01 --to 2026-05-31".split())
    assert code == 1 and "No API key" in err


def test_what_is_read(server: Any, kept: str) -> None:
    held = {x.race.id: x for x in collect.load(kept)}
    # Of one race only the winner is held, one has two winners and one says it is not whole.
    assert len(held) == 697 and not {"r00000", "r00001", "r00002"} & set(held)
    assert all([r.number for r in x.race.runners] == sorted(r.number for r in x.race.runners) and x.beaten[x.winner] == 1 for x in held.values())
    assert "h_out" not in held["r00003"].beaten and any(r.driver == "" for r in held["r00004"].race.runners)
    x = held["r00005"]
    assert sorted(x.beaten.values(), reverse=True) == [1.0, 0.875, 0.75, 0.625, 0.5, 0.188, 0.188, 0.188, 0.188] and len(x.times) == 8
    assert x.race.runners[0].name.startswith("Horse") and x.race.racecourse == "Made-up Park"


def test_months_are_asked_for_one_by_one(server: Any, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert run(capsys, "read", "--file", str(tmp_path / "x"), "--from", "2025-01-01", "--to", "2025-03-31")[0] == 0
    assert {q["from"] for _, q in server.asked} == {"2025-01-01", "2025-02-01", "2025-03-04"} and all(q["country"] == "SE" for _, q in server.asked)
    for args, said in ((("--from", "soon"), "written as"), (("--from", "2025-01-01", "--country", "Sweden"), "two letters")):
        code, _, err = run(capsys, "read", "--file", str(tmp_path / "y"), *args)
        assert code == 1 and said in err, err


@pytest.mark.parametrize("text, seconds", [("1:16.1", 76.1), ("1:09,8", 69.8), ("", None), (None, None), ("16.1", None), ("1:76.1", None)])
def test_kilometre_times(text: object, seconds: object) -> None:
    assert collect.seconds(text) == seconds


class FakeApi:
    """Gives the same few races whatever it is asked for."""

    total = 3

    def rows(self, path: str, **q: Any) -> Any:
        for n, who in enumerate((("d_1", "Kari Nordmann"), ("d_2", "Kari Nordmann (T)"), ("d_1", "Kari Nordmann")), 1):
            rest = [{"place": k, "horse": {"id": f"h{k}", "name": f"H{k}"}, "driver": {"id": f"x{k}", "name": f"Driver Number{k}"}, "trainer": {"id": f"t{k}", "name": f"Trainer Number{k}"}} for k in range(2, 7)]
            yield {"id": f"r{n}", "date": f"2026-01-0{n}", "runners": [{"place": 1, "horse": {"id": "h1", "name": "H1"}, "driver": {"id": who[0], "name": who[1]}, "trainer": {"id": "t1", "name": "Trainer Number1"}}, *rest]}


def test_a_driver_with_two_ids_is_one() -> None:
    from datetime import date

    results, left = collect.read(FakeApi(), "NO", date(2026, 1, 1), date(2026, 1, 9), lambda a, b: None)  # type: ignore[arg-type]
    assert left == 0 and {r.driver for x in results for r in x.race.runners if r.horse == "h1"} == {"d_1"}
