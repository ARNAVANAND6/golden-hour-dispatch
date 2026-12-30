from pathlib import Path

from golden_hour.cli import main

EXAMPLE = Path(__file__).parent.parent / "examples" / "small_city.json"


def test_example_scenario(capsys):
    assert main([str(EXAMPLE)]) == 0
    out = capsys.readouterr().out
    assert "Ambulance: KA-02" in out
    assert "Hospital: Campus Trauma Centre" in out


def test_missing_file_reports_error(capsys):
    assert main(["nope.json"]) == 1
    assert "error:" in capsys.readouterr().err
