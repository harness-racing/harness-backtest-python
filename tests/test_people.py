from __future__ import annotations

from harness_backtest.people import joined, plain


def test_one_person_under_several_ids() -> None:
    names = {"a": "Kari Nordmann", "b": "Kari Nordmann (T)", "c": "KARI  NORDMANN", "d": "J. Smith", "e": "J. Smith", "f": "Ola Hansen", "g": "Ola Hansen", "h": "Madonna", "i": "Madonna"}
    rides = [("1", "a"), ("2", "a"), ("3", "b"), ("4", "c"), ("5", "d"), ("6", "e"), ("7", "f"), ("7", "g"), ("8", "f"), ("9", "h"), ("10", "i")]
    # Two who met in a race are two people, and an initial or a single name says too little.
    assert joined(rides, names) == {"b": "a", "c": "a"}
    assert joined([], names) == {} and plain("Åse Lie (C)") == "åselie"
