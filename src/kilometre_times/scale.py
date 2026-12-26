"""The scale: what each kilometre time owes to the horse, and what it owes to the race it was run in.

Every run is taken to be

    time = average + horse + kind of race + racecourse + racecourse at that distance and start + that day there + that race

and every part is worked out from all the runs together. Horses that ran at two racecourses are what tells them apart.
"""

from __future__ import annotations

import math
import re
from collections import defaultdict
from dataclasses import dataclass
from typing import Any, Iterable, Optional

# How many runs' worth of doubt each part starts with. A part seen only a few times stays close to nothing.
HORSE, KIND, COURSE, TRIP, DAY, RACE = 1.0, 1.0, 1.0, 4.0, 6.0, 4.0


@dataclass(frozen=True)
class Run:
    """One horse in one race. ``time`` is seconds for each kilometre."""

    race: str
    date: str
    horse: str
    time: float
    course: str
    distance: int
    start: str = ""


def seconds(text: Any) -> Optional[float]:
    """"1:13.7" is 73.7 seconds. None for anything else."""
    m = re.fullmatch(r"(\d):([0-5]\d(?:[.,]\d+)?)", str(text or "").strip())
    return 60 * int(m[1]) + float(m[2].replace(",", ".")) if m else None


def clock(time: float) -> str:
    """73.7 seconds is "1:13.7"."""
    tenths = round(10 * time)
    return f"{tenths // 600}:{tenths % 600 / 10:04.1f}"


def length(distance: int) -> str:
    """The three classes harness racing itself uses."""
    return "short" if distance < 1900 else "medium" if distance < 2400 else "long"


def parts(r: Run) -> tuple[tuple[Any, ...], ...]:
    """The groups one run belongs to, the widest first. The horse comes before them all."""
    return ((length(r.distance), r.start), (r.course,), (r.course, round(r.distance, -2), r.start), (r.course, r.date), (r.race,))


class Scale:
    """Fits every part to the runs given. ``fair`` is a horse's time in the most usual kind of race at an average racecourse."""

    def __init__(self, runs: Iterable[Run], *, rounds: int = 200) -> None:
        self.runs = list(runs)
        if not self.runs:
            raise ValueError("There are no runs to put on a scale.")
        times = [r.time for r in self.runs]
        self.average = math.fsum(times) / len(times)
        doubts = (HORSE, KIND, COURSE, TRIP, DAY, RACE)
        self._parts: list[dict[Any, float]] = [{} for _ in doubts]
        members: list[dict[Any, list[int]]] = [defaultdict(list) for _ in doubts]
        for i, r in enumerate(self.runs):
            for level, name in enumerate((r.horse, *parts(r))):
                members[level][name].append(i)
        left = [t - self.average for t in times]
        # Each part in turn takes the share of what is left over that is its own, until none of them moves.
        for _ in range(rounds):
            moved = 0.0
            for level, doubt in enumerate(doubts):
                part = self._parts[level]
                for name, where in members[level].items():
                    was = part.get(name, 0.0)
                    now = math.fsum(left[i] + was for i in where) / (len(where) + doubt)
                    part[name] = now
                    for i in where:
                        left[i] += was - now
                    moved = max(moved, abs(now - was))
            if moved < 0.0005:
                break
        self.spread = math.sqrt(math.fsum(x * x for x in left) / len(left))
        self.count = {name: len(where) for name, where in members[0].items()}
        kinds = members[1]
        self.kind: tuple[str, str] = max(kinds, key=lambda k: (len(kinds[k]), k))
        self._base = self.average + self._parts[1][self.kind]

    def fair(self, horse: str) -> Optional[float]:
        """The horse's own time, with the racecourse, distance, start and day taken out."""
        own = self._parts[0].get(horse)
        return None if own is None else self._base + own

    def doubt(self, horse: str) -> float:
        """How far the fair time may be off, give or take, in seconds a kilometre."""
        return self.spread / math.sqrt(self.count.get(horse, 0) + HORSE)

    def allowance(self, r: Run) -> float:
        """Seconds a kilometre that this race gave (above nothing) or took, against the usual kind of race."""
        return self.average - self._base + sum(self._parts[level].get(name, 0.0) for level, name in enumerate(parts(r), 1))

    def worth(self, r: Run) -> float:
        """What one run would have been in the usual kind of race at an average racecourse."""
        return r.time - self.allowance(r)

    def course(self, course: str) -> float:
        """Seconds a kilometre that a racecourse adds, over the distances and starts it was run at here."""
        there = [r for r in self.runs if r.course == course]
        return sum(self._parts[level].get(parts(r)[level - 1], 0.0) for r in there for level in (2, 3)) / max(1, len(there))


def metres(slower: float, faster: float, distance: int) -> float:
    """How far behind the slower horse is when the faster one finishes."""
    return distance * (1 - faster / slower)


def check(runs: Iterable[Run], *, share: float = 0.2, least: int = 3) -> dict[str, Any]:
    """Fits the scale on the earlier days only, then asks which of two horses was faster in the races after them.

    Beside it, the same question to each horse's average raw time and best raw time."""
    runs = sorted(runs, key=lambda r: (r.date, r.race))
    days = sorted({r.date for r in runs})
    cut = days[min(len(days) - 1, int(len(days) * (1 - share)))] if days else ""
    before = [r for r in runs if r.date < cut]
    out: dict[str, Any] = {"from": cut or None, "races": 0, "pairs": 0, "fair": None, "average": None, "best": None}
    if not before:
        return out
    scale = Scale(before)
    raw: dict[str, list[float]] = defaultdict(list)
    for r in before:
        raw[r.horse].append(r.time)
    races: dict[str, list[Run]] = defaultdict(list)
    for r in runs:
        if r.date >= cut and len(raw.get(r.horse, ())) >= least:
            races[r.race].append(r)
    says = {h: (scale.fair(h) or 0.0, math.fsum(t) / len(t), min(t)) for h, t in raw.items() if len(t) >= least}
    right, pairs, used = [0.0, 0.0, 0.0], 0, 0
    for field in races.values():
        seen = pairs
        for n, a in enumerate(field):
            for b in field[n + 1:]:
                if a.time == b.time:
                    continue
                pairs += 1
                for k in range(3):
                    x, y = says[a.horse][k], says[b.horse][k]
                    right[k] += 0.5 if x == y else float((x < y) == (a.time < b.time))
        used += pairs > seen
    out.update(races=used, pairs=pairs)
    if pairs:
        out.update({name: round(100 * right[k] / pairs, 1) for k, name in enumerate(("fair", "average", "best"))})
    return out
