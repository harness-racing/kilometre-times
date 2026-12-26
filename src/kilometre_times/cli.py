"""The kilometre-times command."""

from __future__ import annotations

import argparse
import getpass
import json
import math
import os
import sys
from datetime import date, timedelta
from typing import Any, Optional

from . import collect
from ._version import __version__
from .api import BASE_URL, Api, ApiError
from .scale import Run, Scale, check, clock, metres
from .screen import paint, progress, say

FREE_KEY = "https://harnessracingapi.com/account"
PLANS = "https://harnessracingapi.com/pricing"
STARTS = {"volte": "volte start", "autostart": "auto start", "auto": "auto start", "standing": "standing start"}


class Stop(Exception):
    """Ends the run with a message for the person."""


def day(text: str) -> str:
    try:
        return date.fromisoformat(text).isoformat()
    except ValueError:
        raise argparse.ArgumentTypeError(f"{text} is not a day such as 2026-10-01") from None


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="kilometre-times", description="Put harness racing times from different racecourses, distances, starts and days on one scale.",
                                epilog=f"Needs a Harness Racing API key: {FREE_KEY}")
    p.add_argument("--version", action="version", version=f"kilometre-times {__version__}")
    p.add_argument("what", choices=["rate", "compare", "yesterday"], help="rate: the fastest horses and what each racecourse is worth. "
                   "compare: two horses. yesterday: add yesterday's results to a file, on the free key")
    p.add_argument("horses", nargs="*", metavar="HORSE", help="with compare: two names, each in quotes")
    p.add_argument("-c", "--country", type=str.upper, help="two letters, such as SE, NO, FI or FR (SE; with yesterday, every country)")
    p.add_argument("--from", dest="first", type=day, metavar="DAY", help="first day to count (120 days before the last)")
    p.add_argument("--to", dest="last", type=day, metavar="DAY", help="last day to count (yesterday)")
    p.add_argument("-f", "--file", help="a file of runs: read when it is there, and added to when results are fetched")
    p.add_argument("-r", "--runs", type=int, default=5, help="fewest runs for a place in the table (5)")
    p.add_argument("-n", "--top", type=int, default=20, help="horses in the table (20)")
    p.add_argument("--json", action="store_true", help="print the answer as JSON, and never ask anything")
    return p


def connect(quiet: bool) -> Api:
    key = os.environ.get("HARNESS_API_KEY", "").strip()
    if not key and not quiet and sys.stdin.isatty():
        say(f"A Harness Racing API key is needed. Get a free one, with no card: {FREE_KEY}")
        key = getpass.getpass("Paste the key (it stays hidden, and is not kept): ").strip()
    if not key:
        raise Stop(f"No API key. Set HARNESS_API_KEY. A free key: {FREE_KEY}")
    return Api(key, base_url=os.environ.get("HARNESS_BASE_URL", BASE_URL))


def gather(args: argparse.Namespace) -> tuple[list[Run], dict[str, str], int]:
    """The runs to work with, the names, and the calls made. A file with runs in it is enough by itself, unless days are asked for."""
    found, names = collect.read(args.file) if args.file else ([], {})
    calls = 0
    if args.first or args.last or not found:
        last = args.last or (date.today() - timedelta(days=1)).isoformat()
        first = args.first or (date.fromisoformat(last) - timedelta(days=120)).isoformat()
        if first > last:
            raise Stop("--from comes after --to.")
        api = connect(args.json)
        country = args.country or "SE"
        new, who, races = collect.span(api, country, first, last, progress)
        calls = api.calls
        if not new:
            raise Stop(f"{races:,} races came back for {country} from {first} to {last}, and none with kilometre times.")
        names.update(who)
        if args.file:
            collect.keep(args.file, new, names)
        found = list({(r.race, r.horse): r for r in [*found, *new]}.values())
    return found, names, calls


def about(scale: Scale, runs: list[Run], calls: int) -> dict[str, Any]:
    kind, start = scale.kind
    return {"runs": len(runs), "races": len({r.race for r in runs}), "horses": len(scale.count), "from": min(r.date for r in runs), "to": max(r.date for r in runs),
            "calls": calls, "scale": {"distance": kind, "start": start or None}}


def rate(args: argparse.Namespace) -> dict[str, Any]:
    runs, names, calls = gather(args)
    scale = Scale(runs)
    of: dict[str, list[Run]] = {}
    for r in runs:
        of.setdefault(r.horse, []).append(r)
    table = sorted((h for h in of if len(of[h]) >= args.runs), key=lambda h: (scale.fair(h) or 0.0, h))
    courses: dict[str, int] = {}
    for r in runs:
        courses[r.course] = courses.get(r.course, 0) + 1
    return {
        **about(scale, runs, calls),
        "table": [{"position": n, "id": h, "name": names[h], "fair": clock(scale.fair(h) or 0.0), "seconds": round(scale.fair(h) or 0.0, 2), "give_or_take": round(scale.doubt(h), 2),
                   "raw_average": clock(math.fsum(r.time for r in of[h]) / len(of[h])), "raw_best": clock(min(r.time for r in of[h])), "runs": len(of[h])}
                  for n, h in enumerate(table[:max(1, args.top)], 1)],
        "racecourses": [{"id": c, "name": names[c], "seconds": round(adds, 2), "runs": courses[c]} for adds, c in sorted((scale.course(c), c) for c in courses if courses[c] >= 100)],
        "check": check(runs),
    }


def find(name: str, names: dict[str, str], horses: dict[str, int]) -> str:
    want = name.casefold().strip()
    exact = [h for h in horses if want in (names[h].casefold(), h.casefold())]
    near = exact or [h for h in horses if want and want in names[h].casefold()]
    if not near:
        raise Stop(f"No horse called {name} has a time in these results. Count more days with --from, or another country.")
    if len(near) > 1:
        raise Stop(f"{name} fits {len(near)} horses: " + ", ".join(f"{names[h]} ({h})" for h in sorted(near, key=lambda h: names[h])[:8]) + ". Give the whole name, or the id.")
    return near[0]


def compare(args: argparse.Namespace) -> dict[str, Any]:
    if len(args.horses) != 2:
        raise Stop('Give two horses, each in quotes: kilometre-times compare "First Horse" "Second Horse"')
    runs, names, calls = gather(args)
    scale = Scale(runs)
    a, b = (find(n, names, scale.count) for n in args.horses)
    if a == b:
        raise Stop("Those are the same horse.")
    out = []
    for h in (a, b):
        own = sorted((r for r in runs if r.horse == h), key=lambda r: r.date)
        out.append({"id": h, "name": names[h], "fair": clock(scale.fair(h) or 0.0), "seconds": round(scale.fair(h) or 0.0, 2), "give_or_take": round(scale.doubt(h), 2),
                    "runs": [{"date": r.date, "racecourse": names[r.course], "distance_m": r.distance, "start": r.start or None, "km_time": clock(r.time), "worth": clock(scale.worth(r))} for r in own]})
    x, y = scale.fair(a) or 0.0, scale.fair(b) or 0.0
    met = {r.race for r in runs if r.horse == a} & {r.race for r in runs if r.horse == b}
    return {**about(scale, runs, calls), "horses": len(scale.count), "compared": out, "met": len(met), "faster": names[a if x <= y else b], "by_seconds": round(abs(x - y), 2),
            "by_metres_over_2100": round(metres(max(x, y), min(x, y), 2100), 1), "clear": abs(x - y) > 2 * math.hypot(scale.doubt(a), scale.doubt(b))}


def yesterday(args: argparse.Namespace) -> dict[str, Any]:
    api = connect(args.json)
    runs, names, races = collect.yesterday(api, args.country, progress)
    winners: dict[str, Run] = {}
    for r in runs:
        if r.race not in winners or r.time < winners[r.race].time:
            winners[r.race] = r
    out: dict[str, Any] = {"races": races, "with_times": len(winners), "runs": len(runs), "calls": api.calls,
                           "fastest": [{"name": names[r.horse], "racecourse": names[r.course], "distance_m": r.distance, "start": r.start or None, "km_time": clock(r.time)}
                                       for r in sorted(winners.values(), key=lambda r: (r.time, r.race))[:max(1, args.top)]]}
    if args.file:
        out["added"] = collect.keep(args.file, runs, names)
        held = collect.read(args.file)[0]
        out.update(held=len(held), days=len({r.date for r in held}))
    return out


def kind(scale: dict[str, Any]) -> str:
    return f"a {scale['distance']} distance race" + (f", {STARTS.get(scale['start'], scale['start'])}" if scale["start"] else "")


def head(title: str, d: dict[str, Any]) -> None:
    say()
    print(paint(title, "blue") + f"   {d['runs']:,} runs by {d['horses']:,} horses in {d['races']:,} races, {d['from']} to {d['to']}")
    print(f"Fair times are for {kind(d['scale'])}, at an average racecourse.\n")


def show_rate(d: dict[str, Any]) -> None:
    head("Kilometre times on one scale", d)
    print(f"{'':>3}  {'Horse':<26} {'Fair':>7} {'+/-':>5} {'Raw average':>12} {'Raw best':>9} {'Runs':>5}")
    for r in d["table"]:
        print(f"{r['position']:>3}  {r['name'][:26]:<26} {r['fair']:>7} {r['give_or_take']:>5.1f} {r['raw_average']:>12} {r['raw_best']:>9} {r['runs']:>5}")
    if not d["table"]:
        print("  No horse has enough runs yet. Ask for fewer with --runs, or count more days.")
    if len(d["racecourses"]) > 1:
        print("\n" + paint("What a racecourse adds", "blue") + "   seconds a kilometre, for the same horse in the same kind of race\n")
        for c in d["racecourses"]:
            print(f"  {c['name'][:28]:<28} {c['seconds']:>+6.2f}   {c['runs']:>6,} runs")
    c = d["check"]
    if not c["pairs"]:
        print("\nToo few runs to check the scale. Count more days with --from.")
        return
    print("\n" + paint("Which of two horses would be faster?", "blue") + f"   {c['pairs']:,} pairs in {c['races']:,} races from {c['from']}, judged only on runs before then\n")
    for name, k in (("Fair time", "fair"), ("Average raw time", "average"), ("Best raw time", "best")):
        print(f"  {name:<18} right {c[k]:>5}%")


def show_compare(d: dict[str, Any]) -> None:
    head("Two horses on one scale", d)
    for h in d["compared"]:
        print(paint(h["name"], "blue") + f"   fair time {h['fair']}, give or take {h['give_or_take']:.1f}")
        for r in h["runs"][-8:]:
            print(f"  {r['date']}  {r['racecourse'][:20]:<20} {r['distance_m']:>5} m  {r['start'] or '':<9} {r['km_time']:>7}   worth {r['worth']}")
        print()
    met = "They never met in these results." if not d["met"] else f"They met {d['met']} time{'s' if d['met'] > 1 else ''} in these results."
    gap = f"{d['faster']} is faster by {d['by_seconds']:.1f} seconds a kilometre, about {d['by_metres_over_2100']:.0f} metres over 2,100."
    print(f"{gap if d['clear'] else 'Too close to call. ' + gap} {met}")


def show_yesterday(d: dict[str, Any]) -> None:
    say()
    print(paint("Yesterday's fastest winners, raw times", "blue") + f"   {d['with_times']} of {d['races']} races had kilometre times\n")
    for r in d["fastest"]:
        print(f"  {r['km_time']:>7}  {r['name'][:26]:<26} {r['racecourse'][:20]:<20} {r['distance_m']:>5} m  {r['start'] or ''}".rstrip())
    if "held" in d:
        say(f"\n{d['added']:,} runs added. The file holds {d['held']:,} runs over {d['days']} day{'s' if d['days'] != 1 else ''}. A month or more makes a useful scale.")
    else:
        say("\nTo build a scale on the free key, add a day at a time: kilometre-times yesterday --file runs.jsonl")


def main(argv: Optional[list[str]] = None) -> int:
    args = parser().parse_args(argv)
    try:
        done = {"rate": rate, "compare": compare, "yesterday": yesterday}[args.what](args)
    except Stop as e:
        say(f"Stopped: {e}")
        return 1
    except ApiError as e:
        say(f"Stopped: {e}")
        if e.status == 403:
            say(f"Whole months need the Archive plan: {PLANS}\nOn the free key, try: kilometre-times yesterday --file runs.jsonl")
        return 1
    except KeyboardInterrupt:
        say("\nStopped.")
        return 130
    except OSError as e:
        say(f"Stopped: {e}")
        return 1
    if args.json:
        print(json.dumps(done, indent=2, ensure_ascii=False))
    else:
        {"rate": show_rate, "compare": show_compare, "yesterday": show_yesterday}[args.what](done)
    return 0
