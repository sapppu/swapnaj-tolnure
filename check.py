#!/usr/bin/env python3
"""Plumbline: check a weather-station data pack and write flags.csv into the current folder.

Usage: python check.py <pack_dir> [--report]
Exit 0 on success; non-zero with a one-line reason on stderr for a malformed pack.
"""
from __future__ import annotations

import argparse
import inspect
import sys
from pathlib import Path

from qc import agree, clock, evidence, load, persist, physics, structure, working

# structure -> physics -> clock -> corrected working copy -> persistence -> agreement
# (see build plan; the working copy carries the original stamps in orig_times)
STAGES_BEFORE_WORKING = (structure, physics, clock)
STAGES_ON_WORKING = (persist, agree)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Check a weather-station data pack.")
    ap.add_argument("pack_dir", help="folder containing stations.csv, data/, gps/")
    ap.add_argument("--report", action="store_true", help="also write report.html from report/template.html")
    args = ap.parse_args(argv)

    try:
        stations = load.load_pack(Path(args.pack_dir))
    except load.PackError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    flags: list[evidence.Flag] = []
    for stage in STAGES_BEFORE_WORKING:
        takes_known = len(inspect.signature(stage.run).parameters) > 1
        flags.extend(stage.run(stations, flags) if takes_known else stage.run(stations))

    work = working.build(stations)           # dedupe + clock-corrected + sorted
    for stage in STAGES_ON_WORKING:
        takes_known = len(inspect.signature(stage.run).parameters) > 1
        flags.extend(stage.run(work, flags) if takes_known else stage.run(work))
    flags = evidence.merge(flags)

    channels = {c for st in stations for c in st.channels}
    try:
        n = evidence.write_flags(flags, Path.cwd() / "flags.csv", channels)
    except ValueError as exc:
        print(f"error: invalid flag: {exc}", file=sys.stderr)
        return 3

    if args.report:
        from qc import report
        report.build(stations, flags, Path.cwd() / "report.html")

    print(f"{len(stations)} stations, {n} flags -> flags.csv")
    return 0


if __name__ == "__main__":
    sys.exit(main())
