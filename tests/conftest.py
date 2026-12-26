from __future__ import annotations

import json
import random
import threading
from datetime import date, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import parse_qs, urlsplit

import pytest

from kilometre_times import clock

# Made up: horse 0 is the fastest and each one after it 0.05 seconds slower. The better horses run at the slower racecourses,
# so raw times point the wrong way.
COURSES = [("hr_tk_a", "Fast Park", -1.5), ("hr_tk_b", "Middle Park", 0.0), ("hr_tk_c", "Slow Park", 1.5)]


def true_time(horse: int) -> float:
    return 74.0 + 0.05 * horse


def results() -> list[dict[str, Any]]:
    luck = random.Random(7)
    rows = []
    for d in range(100):
        when = (date(2026, 6, 1) + timedelta(days=d)).isoformat()
        for n in range(4):
            course = luck.choice(COURSES)
            lean = {"hr_tk_a": 40, "hr_tk_b": 20, "hr_tk_c": 0}[course[0]]
            field = luck.sample(range(lean, lean + 40) if luck.random() < 0.8 else range(80), 9)
            auto = luck.random() < 0.6
            distance = luck.choice([1640, 2140, 2640])
            luck_of_race = luck.gauss(0, 0.4)
            runners = []
            for post, h in enumerate(field, 1):
                t = true_time(h) + course[2] + (0 if auto else 0.8) + (distance - 2140) / 1000 + luck_of_race + luck.gauss(0, 0.7)
                runners.append({"number": post, "horse": {"id": f"hr_hs_{h:02}", "name": f"Horse {h}"}, "km_time": clock(t), "status": "finished", "galloped": False,
                                "start_distance_m": distance})
            runners.sort(key=lambda r: r["km_time"])
            runners[-1].update(galloped=True)
            for r in runners[5:]:
                r["status"] = "unplaced"
            rows.append({"id": f"hr_rc_{d:03}{n}", "date": when, "racecourse": {"id": course[0], "name": course[1]}, "country": "SE", "distance_m": distance,
                         "start": "autostart" if auto else "volte", "runners": runners})
    rows[0]["runners"] = [{**r, "km_time": None} for r in rows[0]["runners"]]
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
        elif path == "/v1/results/yesterday":
            rows = self.rows[-4:]
        else:
            return 404, {"error": {"code": "not_found", "message": "No such endpoint."}}, {}
        at, size = int(q.get("cursor", "0")), int(q["limit"])
        return 200, {"data": rows[at:at + size], "meta": {"total": len(rows), "next_cursor": str(at + size) if at + size < len(rows) else None}}, {}


@pytest.fixture
def server(monkeypatch: pytest.MonkeyPatch) -> Any:
    s = Server()
    monkeypatch.setenv("HARNESS_API_KEY", "test")
    monkeypatch.setenv("HARNESS_BASE_URL", s.url)
    monkeypatch.setattr("kilometre_times.api.time.sleep", lambda seconds: None)
    yield s
    s.http.shutdown()
    s.http.server_close()
