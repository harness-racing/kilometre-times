from __future__ import annotations

import json
from typing import Any

from kilometre_times.cli import main

SPAN = ("--from", "2026-06-01", "--to", "2026-09-08")


def run(capsys: Any, *args: str) -> tuple[int, str, str]:
    code = main(list(args))
    got = capsys.readouterr()
    return code, got.out, got.err


def test_rate(server: Any, capsys: Any) -> None:
    code, out, _ = run(capsys, "rate", *SPAN, "--json", "--top", "10")
    d = json.loads(out)
    assert code == 0 and d["races"] == 399 and d["calls"] == len(server.asked) == 10
    assert len(d["table"]) == 10 and all(int(r["name"].split()[1]) < 30 for r in d["table"])
    assert [c["name"] for c in d["racecourses"]] == ["Fast Park", "Middle Park", "Slow Park"]
    assert d["check"]["fair"] > d["check"]["average"]
    assert server.asked[0][1] == {"limit": "50", "country": "SE", "from": "2026-06-01", "to": "2026-07-01"}
    # A month at a time, with no day missed or asked for twice.
    assert sorted({(q["from"], q["to"]) for _, q in server.asked}) == [("2026-06-01", "2026-07-01"), ("2026-07-02", "2026-08-01"), ("2026-08-02", "2026-09-01"), ("2026-09-02", "2026-09-08")]


def test_the_table_is_for_people(server: Any, capsys: Any) -> None:
    code, out, _ = run(capsys, "rate", *SPAN)
    assert code == 0 and "None" not in out and "What a racecourse adds" in out and "Fair time" in out
    code, out, _ = run(capsys, "rate", "--from", "2026-06-02", "--to", "2026-06-02")
    assert code == 0 and "None" not in out and "Too few runs" in out


def test_compare(server: Any, capsys: Any) -> None:
    code, out, _ = run(capsys, "compare", "horse 1", "Horse 75", *SPAN, "--json")
    d = json.loads(out)
    assert code == 0 and d["faster"] == "Horse 1" and d["clear"] and 20 < d["by_metres_over_2100"] < 160
    code, out, _ = run(capsys, "compare", "Horse 1", "Horse 75", *SPAN)
    assert code == 0 and "Horse 1 is faster by" in out and "worth" in out
    code, out, _ = run(capsys, "compare", "Horse 30", "Horse 31", *SPAN)
    assert "Too close to call" in out


def test_compare_says_what_is_wrong(server: Any, capsys: Any) -> None:
    for args, said in ((("Horse 1",), "Give two horses"), (("Horse", "Horse 2"), "fits 80 horses"), (("Nobody", "Horse 2"), "No horse called Nobody"), (("Horse 2", "hr_hs_02"), "same horse")):
        code, _, err = run(capsys, "compare", *args, *SPAN)
        assert code == 1 and said in err


def test_a_file_grows_on_the_free_key_and_is_enough_by_itself(server: Any, capsys: Any, tmp_path: Any) -> None:
    file = str(tmp_path / "runs.jsonl")
    code, out, err = run(capsys, "yesterday", "--file", file)
    assert code == 0 and "raw times" in out and "32 runs added" in err
    assert "0 runs added. The file holds 32 runs over 1 day" in run(capsys, "yesterday", "--file", file)[2]
    server.asked.clear()
    d = json.loads(run(capsys, "rate", "--file", file, "--runs", "1", "--json")[1])
    assert d["runs"] == 32 and d["calls"] == 0 and server.asked == []
    # Days asked for are added to it.
    d = json.loads(run(capsys, "rate", "--file", file, *SPAN, "--json")[1])
    assert d["races"] == 399 and d["calls"] == 10


def test_a_free_key_is_told_what_it_can_do(server: Any, capsys: Any) -> None:
    server.fail = [(403, {"error": {"code": "upgrade_required", "message": "This needs the Archive plan."}}, {})]
    code, out, err = run(capsys, "rate")
    assert code == 1 and out == "" and "This needs the Archive plan." in err and "kilometre-times yesterday" in err


def test_waits_for_the_minute_and_not_for_the_day(server: Any, capsys: Any) -> None:
    server.fail = [(429, {"error": {"code": "rate_limited", "message": "Slow down."}}, {"Retry-After": "3"})]
    assert run(capsys, "yesterday")[0] == 0
    server.fail = [(429, {"error": {"code": "quota_exceeded", "message": "Used up."}}, {})]
    code, _, err = run(capsys, "yesterday")
    assert code == 1 and "Used up." in err


def test_no_times_no_key_and_wrong_days(server: Any, capsys: Any, monkeypatch: Any) -> None:
    code, _, err = run(capsys, "rate", *SPAN, "--country", "au")
    assert code == 1 and "none with kilometre times" in err
    assert run(capsys, "rate", "--from", "2026-07-02", "--to", "2026-07-01")[0] == 1
    monkeypatch.delenv("HARNESS_API_KEY")
    code, _, err = run(capsys, "rate", "--json")
    assert code == 1 and "HARNESS_API_KEY" in err
