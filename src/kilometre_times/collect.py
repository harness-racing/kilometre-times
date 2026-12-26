"""Results from the Harness Racing API, turned into runs, and a small file of your own to add to day by day."""

from __future__ import annotations

import json
import os
from datetime import date, timedelta
from typing import Any, Callable, Iterable, Optional

from .api import Api
from .scale import Run, seconds

# A winner slower than this is a pony race or a race that was walked, and a horse this far behind the winner was not trying.
SLOWEST_WINNER, BEHIND = 85.0, 5.0
# The API gives at most this many days in one call.
DAYS_A_CALL = 31


def _part(row: dict[str, Any], name: str) -> dict[str, Any]:
    part = row.get(name)
    return part if isinstance(part, dict) else {}


def runs(race: dict[str, Any]) -> tuple[list[Run], dict[str, str]]:
    """The runs of one race that say something about speed, and the names of its horses and racecourse."""
    course = _part(race, "racecourse")
    where, names = str(course.get("id") or ""), {}
    found = []
    for r in race.get("runners") or []:
        horse, time = _part(r, "horse"), seconds(r.get("km_time"))
        distance = r.get("start_distance_m") or race.get("distance_m")
        if time is None or not horse.get("id") or not distance or r.get("galloped") or r.get("status") not in (None, "finished", "unplaced"):
            continue
        names[str(horse["id"])] = str(horse.get("name") or horse["id"])
        found.append(Run(str(race.get("id")), str(race.get("date") or "")[:10], str(horse["id"]), time, where, int(distance), str(race.get("start") or "")))
    best = min((r.time for r in found), default=0.0)
    kept = [r for r in found if r.time <= best + BEHIND] if where and best <= SLOWEST_WINNER else []
    if len(kept) < 2:
        return [], {}
    names[where] = str(course.get("name") or where)
    return kept, {k: names[k] for k in (where, *(r.horse for r in kept))}


def span(api: Api, country: str, first: str, last: str, progress: Callable[[int, int], None]) -> tuple[list[Run], dict[str, str], int]:
    """Every run between two days: the runs, the names, and how many races were read."""
    found: dict[tuple[str, str], Run] = {}
    names: dict[str, str] = {}
    races, at, end = 0, date.fromisoformat(first), date.fromisoformat(last)
    whole = (end - at).days + 1
    while at <= end:
        until = min(end, at + timedelta(days=DAYS_A_CALL - 1))
        days: dict[str, Any] = {"from": at.isoformat(), "to": until.isoformat()}
        # Every later month is taken to be as busy as those read so far, so the bar never runs backwards by much.
        done, share = races, whole / ((until - date.fromisoformat(first)).days + 1)
        new, who, n = _all(api.rows("/archive/results", country=country, **days), api, lambda some, of: progress(done + some, round((done + of) * share)))
        found.update({(r.race, r.horse): r for r in new})
        names.update(who)
        races, at = races + n, until + timedelta(days=1)
    return list(found.values()), names, races


def yesterday(api: Api, country: Optional[str], progress: Callable[[int, int], None]) -> tuple[list[Run], dict[str, str], int]:
    return _all(api.rows("/results/yesterday", country=country), api, progress)


def _all(rows: Iterable[dict[str, Any]], api: Api, progress: Callable[[int, int], None]) -> tuple[list[Run], dict[str, str], int]:
    found: dict[tuple[str, str], Run] = {}
    names: dict[str, str] = {}
    races: set[str] = set()
    for row in rows:
        kept, who = runs(row)
        races.add(str(row.get("id")))
        names.update(who)
        found.update({(r.race, r.horse): r for r in kept})
        progress(len(races), max(api.total, len(races)))
    return list(found.values()), names, len(races)


def read(path: str) -> tuple[list[Run], dict[str, str]]:
    """The runs kept in a file by ``keep``."""
    found: list[Run] = []
    names: dict[str, str] = {}
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            for line in filter(str.strip, f):
                d = json.loads(line)
                names.update(d.pop("names"))
                found.append(Run(**d))
    return found, names


def keep(path: str, new: Iterable[Run], names: dict[str, str]) -> int:
    """Adds the runs a file does not hold yet, and says how many."""
    held = {(r.race, r.horse) for r in read(path)[0]}
    fresh = [r for r in new if (r.race, r.horse) not in held]
    with open(path, "a", encoding="utf-8") as f:
        for r in fresh:
            f.write(json.dumps({**r.__dict__, "names": {k: names[k] for k in (r.horse, r.course)}}, ensure_ascii=False) + "\n")
    return len(fresh)
