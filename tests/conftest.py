from __future__ import annotations

import json
import threading
from datetime import date
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import parse_qs, urlsplit

import pytest

from worlds import world


def results() -> list[dict[str, Any]]:
    """The made-up races as the API gives them, winner first, with a few that must not count."""
    rows = []
    for x in world(3, races=700):
        by_place = sorted(x.race.runners, key=lambda r: -x.beaten[r.horse])
        runners = [{"place": k + 1 if k < 5 else None, "number": r.number, "post": r.post, "horse": {"id": r.horse, "name": r.name}, "driver": {"id": r.driver, "name": r.driver_name}, "trainer": {"id": r.trainer, "name": r.trainer_name},
                    "km_time": f"1:{x.times[r.horse] - 60:05.2f}", "status": "finished" if k < 5 else "unplaced", "start_distance_m": 2140, "galloped": k == 8} for k, r in enumerate(by_place)]
        rows.append({"id": x.race.id, "date": x.race.date, "country": "SE", "racecourse": {"id": "tk_1", "name": x.race.racecourse}, "distance_m": 2140, "start": "autostart", "gait": "trot", "every_runner": True, "runners": runners})
    rows[0]["runners"] = rows[0]["runners"][:1]
    rows[1]["runners"][1]["place"] = 1
    rows[2]["every_runner"] = False
    rows[3]["runners"].append({"place": None, "number": 12, "horse": {"id": "h_out", "name": "Out"}, "driver": None, "trainer": None, "km_time": None, "status": "scratched"})
    rows[4]["runners"][3].update(driver=None, post=None, km_time=None)
    return rows


class Server:
    """A small harness racing API with made-up horses, so the tests need no network and no key."""

    def __init__(self) -> None:
        self.asked: list[tuple[str, dict[str, str]]] = []
        self.fail: list[tuple[int, dict[str, Any], dict[str, str]]] = []
        self.rows = results()
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self) -> None:
                u = urlsplit(self.path)
                q = {k: v[0] for k, v in parse_qs(u.query).items()}
                outer.asked.append((u.path, q))
                status, body, headers = outer.fail.pop(0) if outer.fail else outer.answer(u.path, q)
                raw = json.dumps(body).encode()
                self.send_response(status)
                for k, v in {**headers, "Content-Length": str(len(raw))}.items():
                    self.send_header(k, v)
                self.end_headers()
                self.wfile.write(raw)

            def log_message(self, *args: Any) -> None:
                pass

        self.http = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.http.server_port}/v1"
        threading.Thread(target=self.http.serve_forever, args=(0.01,), daemon=True).start()

    def answer(self, path: str, q: dict[str, str]) -> tuple[int, dict[str, Any], dict[str, str]]:
        if path == "/v1/archive/results":
            if (date.fromisoformat(q["to"]) - date.fromisoformat(q["from"])).days > 30:
                return 422, {"error": {"code": "invalid_parameter", "message": "At most 31 days a call."}}, {}
            rows = [r for r in self.rows if q["from"] <= r["date"] <= q["to"] and r["country"] == q["country"]]
        else:
            return 404, {"error": {"code": "not_found", "message": "No such endpoint."}}, {}
        at, size = int(q.get("cursor", "0")), int(q["limit"])
        return 200, {"data": rows[at:at + size], "meta": {"total": len(rows), "next_cursor": str(at + size) if at + size < len(rows) else None}}, {}


@pytest.fixture
def server(monkeypatch: pytest.MonkeyPatch) -> Any:
    s = Server()
    monkeypatch.setenv("HARNESS_API_KEY", "test")
    monkeypatch.setenv("HARNESS_BASE_URL", s.url)
    monkeypatch.setattr("harness_backtest.api.time.sleep", lambda seconds: None)
    yield s
    s.http.shutdown()
    s.http.server_close()
