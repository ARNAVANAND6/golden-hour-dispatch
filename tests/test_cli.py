from pathlib import Path

from golden_hour.cli import main

EXAMPLE = Path(__file__).parent.parent / "examples" / "small_city.json"


def test_example_scenario(capsys):
    assert main(["plan", str(EXAMPLE)]) == 0
    out = capsys.readouterr().out
    assert "Ambulance: KA-02" in out
    assert "Hospital: Campus Trauma Centre" in out


def test_missing_file_reports_error(capsys):
    assert main(["plan", "nope.json"]) == 1
    assert "error:" in capsys.readouterr().err


def test_simulate_prints_response_times(capsys):
    assert main(["simulate", "--map", "grid", "--size", "6", "--ambulances", "6"]) == 0
    out = capsys.readouterr().out
    assert "0 unserved" in out
    assert "90th percentile response" in out


def test_simulate_rejects_bad_city(capsys):
    assert main(["simulate", "--map", "grid", "--size", "1"]) == 1
    assert "size" in capsys.readouterr().err


def test_compare_lists_every_policy(capsys):
    assert main(["compare", "--city", "london", "--runs", "1", "--days", "1"]) == 0
    out = capsys.readouterr().out
    for name in ["nearest", "priority", "reserve"]:
        assert name in out
    assert "P1 in 15" in out
