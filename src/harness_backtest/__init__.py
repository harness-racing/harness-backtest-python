"""Test a rule for picking harness racing winners on past races. The engine is in :mod:`harness_backtest.engine` and needs no API."""

from ._version import __version__
from .engine import Call, Past, Race, Result, Runner, Start, best, report, run, verdict

__all__ = ["Call", "Past", "Race", "Result", "Runner", "Start", "best", "report", "run", "verdict", "__version__"]
