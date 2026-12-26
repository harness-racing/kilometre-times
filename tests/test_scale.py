import pytest

from kilometre_times import Run, Scale, check, clock, seconds
from kilometre_times.collect import runs
from kilometre_times.scale import metres

from conftest import COURSES, results, true_time


def all_runs() -> list[Run]:
    return [r for row in results() for r in runs(row)[0]]


def test_times_are_read_and_written() -> None:
    assert seconds("1:13.7") == 73.7 and seconds("1:14,0") == 74.0
    assert [seconds(x) for x in (None, "", "73.7", "u", "1:75.0")] == [None] * 5
    assert clock(73.7) == "1:13.7" and clock(69.96) == "1:10.0" and clock(119.99) == "2:00.0"


def test_the_scale_finds_what_was_put_in() -> None:
    scale = Scale(all_runs())
    # Racecourses three seconds apart come out three seconds apart, though the best horses ran at the slowest.
    a, b, c = (scale.course(x[0]) for x in COURSES)
    assert a < b < c and abs((c - a) - 3) < 0.6
    # Horses come out in the order they were made in, and as far apart.
    fair = [scale.fair(f"hr_hs_{h:02}") or 0 for h in range(80)]
    assert sum(fair[:20]) / 20 < sum(fair[20:40]) / 20 < sum(fair[40:60]) / 20 < sum(fair[60:]) / 20
    wide = (sum(fair[60:]) - sum(fair[:20])) / 20
    assert abs(wide - (true_time(60) - true_time(0))) < 0.8
    assert scale.kind[1] == "autostart" and scale.fair("nobody") is None


def test_a_run_is_worth_the_same_wherever_it_was() -> None:
    scale = Scale(all_runs())
    gap = [scale.worth(r) - (scale.fair(r.horse) or 0) for r in scale.runs]
    assert abs(sum(gap) / len(gap)) < 0.05 and scale.spread < 1


def test_fair_times_beat_raw_ones() -> None:
    c = check(all_runs())
    assert c["pairs"] > 500 and c["fair"] > c["average"] + 5 and c["fair"] > c["best"] + 5


def test_the_check_never_sees_the_days_it_judges() -> None:
    every = all_runs()
    cut = check(every)["from"]
    # Turning round every later time turns the answer round: nothing of those days was in the scale.
    turned = [r if r.date < cut else Run(r.race, r.date, r.horse, 200 - r.time, r.course, r.distance, r.start) for r in every]
    assert check(turned)["fair"] == pytest.approx(100 - check(every)["fair"], abs=0.11)


def test_what_is_left_out() -> None:
    row = results()[5]
    kept, names = runs(row)
    assert len(kept) == 8 and len(names) == 9
    row["runners"][3]["km_time"] = "1:31.0"
    row["runners"][4]["status"] = "disqualified"
    row["runners"][5]["horse"] = None
    assert len(runs(row)[0]) == 5
    assert runs({**row, "runners": [{**r, "km_time": "1:40.0"} for r in row["runners"]]}) == ([], {})
    assert runs({}) == ([], {})


def test_small_things() -> None:
    assert metres(75.0, 74.0, 2100) == pytest.approx(28)
    with pytest.raises(ValueError):
        Scale([])
    assert check([])["pairs"] == 0
