import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HEADER = "station_id,channel,start_utc,end_utc,issue,action,note"


def run(pack, cwd):
    return subprocess.run([sys.executable, str(ROOT / "check.py"), str(pack)],
                          cwd=cwd, capture_output=True, text=True)


def test_runs_from_any_directory_and_writes_flags_here(tiny_pack, tmp_path):
    work = tmp_path / "elsewhere"
    work.mkdir()
    r = run(tiny_pack, work)
    assert r.returncode == 0, r.stderr
    assert (work / "flags.csv").read_text().splitlines()[0] == HEADER


def test_same_output_without_maintenance_log(tiny_pack, tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    a.mkdir(); b.mkdir()
    run(tiny_pack, a)
    (tiny_pack / "maintenance_log.md").unlink()
    run(tiny_pack, b)
    assert (a / "flags.csv").read_text() == (b / "flags.csv").read_text()


def test_malformed_pack_fails_with_one_line(tmp_path):
    r = run(tmp_path / "does-not-exist", tmp_path)
    assert r.returncode != 0
    assert len(r.stderr.strip().splitlines()) == 1 and "Traceback" not in r.stderr


def test_report_flag_writes_report_html(tiny_pack, tmp_path):
    work = tmp_path / "w"; work.mkdir()
    r = subprocess.run([sys.executable, str(ROOT / "check.py"), str(tiny_pack), "--report"],
                       cwd=work, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    assert "{{" not in (work / "report.html").read_text()


def test_no_station_ids_or_hardcoded_pack_in_qc():
    """Gate: no station id anywhere in qc/ code (rules must work on an unseen pack)."""
    pat = re.compile(r"\bS0\d\b")
    for path in (ROOT / "qc").glob("*.py"):
        for n, line in enumerate(path.read_text().splitlines(), 1):
            assert not pat.search(line.split("#")[0]), f"{path.name}:{n}"
