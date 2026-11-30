"""Fill report/template.html with measured values and chart geometry.

The template owns the layout, headings and prose.  This module only computes
numbers from flags.csv and the corrected working copy, plus the SVG coordinates
for the two small daily/hourly evidence charts.  No raw ten-minute row is sent
to a chart.
"""
from __future__ import annotations

import hashlib
import math
import re
from collections import defaultdict
from datetime import date, datetime, time, timedelta, timezone
from html import escape
from pathlib import Path
from statistics import median

from . import working
from .evidence import Flag
from .load import Station

TEMPLATE = Path(__file__).resolve().parent.parent / "report" / "template.html"
UTC = timezone.utc

# Data vocabulary used in the one-row-per-station table.  None of these
# strings is an issue code; editorial sentences remain in the template.
CHANNEL_WORD = {
    "temp_c": "temperature",
    "rh_pct": "humidity",
    "pressure_hpa": "pressure",
    "wind_kmh": "wind",
    "wind_dir_deg": "wind direction",
    "rain_mm": "rain",
    "ghi_wm2": "sunlight",
    "all": "logger",
    "metadata": "location record",
}

GROUP_CHANNELS = (
    ("temp_c", "rh_pct", "pressure_hpa"),
    ("wind_kmh", "wind_dir_deg", "rain_mm", "ghi_wm2"),
)

STATUS_LABEL = {"good": "good", "corrected": "corrected", "gap": "gap in the record", "excluded": "excluded"}


def summary_values(stations: list[Station], flags: list[Flag]) -> dict[str, object]:
    """The small headline counts; keep this public shape for the CLI/test seam."""
    return {
        "n_stations": len(stations),
        "n_flags": len(flags),
        "n_faults": sum(f.issue != "common_mode" for f in flags),
        "n_weather": sum(f.issue == "common_mode" for f in flags),
        "n_exclude": sum(f.action == "exclude" for f in flags),
        "n_correct": sum(f.action == "correct" for f in flags),
        "n_keep": sum(f.action == "keep" for f in flags),
    }


def _station_name(st: Station) -> str:
    return st.name or st.station_id


def _span_minutes(a: datetime, b: datetime) -> float:
    return max(0.0, (b - a).total_seconds() / 60.0)


def _report_period(work: list[Station]) -> tuple[date, date, list[tuple[date, date]], datetime, datetime]:
    """Six seven-day blocks from the first data day, capped for tiny packs."""
    first = min((st.times[0] for st in work if st.times), default=datetime(2025, 3, 1, tzinfo=UTC))
    last = max((st.times[-1] for st in work if st.times), default=first)
    start_day = first.date()
    covered_days = max(1, (last.date() - start_day).days + 1)
    n_weeks = max(1, min(6, math.ceil(covered_days / 7)))
    weeks = [(
        start_day + timedelta(days=7 * i),
        start_day + timedelta(days=7 * (i + 1) - 1),
    ) for i in range(n_weeks)]
    period_start = datetime.combine(start_day, time.min, tzinfo=UTC)
    period_end = max(last, period_start + timedelta(minutes=1))
    return start_day, last.date(), weeks, period_start, period_end


def _week_headers(weeks: list[tuple[date, date]]) -> str:
    return "".join(
        f'<th scope="col"><span class="wk">{a.day} {a:%b}</span></th>'
        for a, _ in weeks
    )


def _date_range(a: date, b: date) -> str:
    if a.month == b.month:
        return f"{a.day}–{b.day} {a:%b}"
    return f"{a.day} {a:%b}–{b.day} {b:%b}"


def _period_label(start: date, end: date) -> str:
    if start.year == end.year:
        return f"{start.day} {start:%B} – {end.day} {end:%B} {end.year}"
    return f"{start.day} {start:%B} {start.year} – {end.day} {end:%B} {end.year}"


def _merge(intervals: list[tuple[datetime, datetime]]) -> list[tuple[datetime, datetime]]:
    merged: list[tuple[datetime, datetime]] = []
    for a, b in sorted(intervals):
        if b < a:
            continue
        if merged and a <= merged[-1][1]:
            if b > merged[-1][1]:
                merged[-1] = (merged[-1][0], b)
        else:
            merged.append((a, b))
    return merged


def _unavailable_intervals(st: Station, flags: list[Flag],
                           period_start: datetime, period_end: datetime) -> list[tuple[datetime, datetime]]:
    """Time a station cannot contribute: exclusions and the missing-data gap."""
    intervals = []
    for f in flags:
        if f.station_id != st.station_id or f.channel == "metadata":
            continue
        if f.action != "exclude" and f.issue != "gap":
            continue
        a = max(f.start, period_start)
        b = min(f.end, period_end)
        if b >= a:
            intervals.append((a, b))
    return _merge(intervals)


def _unavailable_minutes(intervals: list[tuple[datetime, datetime]]) -> float:
    return sum(_span_minutes(a, b) for a, b in intervals)


def _usable_records(work: list[Station], flags: list[Flag],
                    period_start: datetime, period_end: datetime) -> dict[str, dict[str, object]]:
    total = max(1.0, _span_minutes(period_start, period_end))
    out = {}
    for st in work:
        intervals = _unavailable_intervals(st, flags, period_start, period_end)
        lost = _unavailable_minutes(intervals)
        pct = max(0.0, min(100.0, 100.0 * (1.0 - lost / total)))
        out[st.station_id] = {
            "pct": int(round(pct)),
            "lost_minutes": lost,
            "intervals": intervals,
        }
    return out


def _group_index(channel: str) -> int | None:
    if channel in ("all",):
        return -1
    for i, channels in enumerate(GROUP_CHANNELS):
        if channel in channels:
            return i
    return 0


def _status_cell(st: Station, flags: list[Flag], group: int,
                 week_start: date, week_end: date) -> str:
    status = "good"
    lo = datetime.combine(week_start, time.min, tzinfo=UTC)
    hi = datetime.combine(week_end + timedelta(days=1), time.min, tzinfo=UTC)
    for f in flags:
        if f.station_id != st.station_id or f.channel == "metadata":
            continue
        # common-mode keeps are weather context, not a quality change
        if f.issue == "common_mode":
            continue
        if f.end < lo or f.start >= hi:
            continue
        gi = _group_index(f.channel)
        if gi is None or (gi not in (-1, group)):
            continue
        # Priority: excluded > corrected > gap > good.
        if f.issue == "gap":
            if status == "good":
                status = "gap"
            continue
        if f.action == "keep":
            continue
        if f.action == "exclude":
            status = "excluded"
            break
        if f.action == "correct":
            status = "corrected"
    return status


def _grid_rows(work: list[Station], flags: list[Flag], group: int,
               weeks: list[tuple[date, date]]) -> str:
    rows = []
    for st in work:
        cells = []
        for a, b in weeks:
            status = _status_cell(st, flags, group, a, b)
            cells.append(
                f'<td class="cell {status}"><span class="sr">{STATUS_LABEL[status]}</span></td>'
            )
        rows.append(
            '<tr><th scope="row" class="station">'
            f'<span class="station-name">{escape(_station_name(st))}</span>'
            f'<span class="station-id">{escape(st.station_id)}</span></th>'
            + "".join(cells) + "</tr>"
        )
    return "\n".join(rows)


def _duration_text(minutes: float) -> str:
    if minutes >= 1440:
        days = minutes / 1440.0
        return f"{days:.1f} days" if abs(days - round(days)) > 0.05 else f"{int(round(days))} days"
    if minutes >= 60:
        hours = minutes / 60.0
        return f"{hours:.0f} hours"
    return f"{max(1, int(round(minutes)))} min"


def _channel_word(channel: str) -> str:
    return CHANNEL_WORD.get(channel, "reading")


def _describe_station(st: Station, flags: list[Flag]) -> tuple[str, str]:
    """Plain-language labels from flag evidence; no detector issue code is shown."""
    own = [f for f in flags if f.station_id == st.station_id]
    real = [f for f in own if f.channel != "metadata" and f.issue != "common_mode"]
    meta = [f for f in own if f.channel == "metadata"]
    if not real and not meta:
        return "No data-quality faults found", "Left unchanged"

    grouped: dict[tuple[str, str], list[Flag]] = defaultdict(list)
    for f in real:
        grouped[(f.issue, f.channel)].append(f)

    wrong: list[str] = []
    done: set[str] = set()
    for (issue, channel), fs in sorted(grouped.items(), key=lambda item: min(f.start for f in item[1])):
        word = _channel_word(channel)
        minutes = _span_minutes(min(f.start for f in fs), max(f.end for f in fs))
        if issue == "sentinel":
            wrong.append(f"{len(fs)} isolated {word} spike" + ("s" if len(fs) != 1 else ""))
            done.add("removed")
        elif issue == "flatline":
            wrong.append(f"{word} stuck for {_duration_text(minutes)}")
            done.add("excluded")
        elif issue == "out_of_range":
            wrong.append(f"{word} outside its valid range")
            done.add("excluded")
        elif issue == "dry_window":
            wrong.append(f"rain gauge blocked for {_duration_text(minutes)}")
            done.add("excluded")
        elif issue == "solar_bias":
            wrong.append("temperature rises with sunlight")
            done.add("excluded")
        elif issue == "step":
            wrong.append(f"{word} shifted abruptly")
            done.add("corrected")
        elif issue == "scale_error":
            wrong.append("wind readings too low")
            done.add("corrected")
        elif issue == "clock_offset":
            wrong.append("clock shifted by six hours")
            done.add("corrected")
        elif issue == "duplicate":
            wrong.append("duplicate rows")
            done.add("removed")
        elif issue == "out_of_order":
            wrong.append("rows out of order")
            done.add("sorted")
        elif issue == "gap":
            wrong.append(f"{_duration_text(minutes)} data gap")
            done.add("noted")
        else:
            wrong.append(f"{word} did not pass a check")
            done.add("reviewed")

    if meta:
        wrong.append("location record mismatch")
        done.add("survey")

    if not wrong:
        wrong = ["No data-quality faults found"]
        done.add("unchanged")

    # Keep the action sentence short and grammatical.
    parts = []
    if "excluded" in done:
        parts.append("excluded the affected period")
    if "corrected" in done:
        parts.append("corrected the affected readings")
    if "removed" in done:
        parts.append("removed the bad rows")
    if "sorted" in done:
        parts.append("sorted the file")
    if "noted" in done:
        parts.append("left the gap as missing")
    if "survey" in done:
        parts.append("flagged the location record for a survey")
    if "reviewed" in done:
        parts.append("flagged for review")
    if "unchanged" in done:
        parts.append("left unchanged")
    if not parts:
        parts.append("left unchanged")
    sentence = parts[0]
    if len(parts) > 1:
        sentence += "; " + "; ".join(parts[1:])
    sentence = sentence[0].upper() + sentence[1:] + "."
    return "; ".join(wrong) + ".", sentence


def _station_rows(work: list[Station], flags: list[Flag],
                  records: dict[str, dict[str, object]]) -> str:
    rows = []
    for st in work:
        wrong, done = _describe_station(st, flags)
        pct = records[st.station_id]["pct"]
        rows.append(
            "<tr>"
            f'<th scope="row" class="station"><span class="station-name">{escape(_station_name(st))}</span>'
            f'<span class="station-id">{escape(st.station_id)}</span></th>'
            f'<td>{escape(wrong)}</td>'
            f'<td>{escape(done)}</td>'
            f'<td class="usable">{pct}%</td>'
            "</tr>"
        )
    return "\n".join(rows)


def _daily_rain(st: Station) -> dict[date, float]:
    hourly: dict[datetime, float] = defaultdict(float)
    values = st.values.get("rain_mm", [])
    for t, v in zip(st.times, values):
        if v is not None:
            hourly[t.replace(minute=0, second=0, microsecond=0)] += v
    daily: dict[date, float] = defaultdict(float)
    for hour, v in hourly.items():
        daily[hour.date()] += v
    return daily


def _hourly_mean(st: Station, channel: str) -> dict[datetime, float]:
    buckets: dict[datetime, list[float]] = defaultdict(list)
    values = st.values.get(channel, [])
    for t, v in zip(st.times, values):
        if v is not None:
            buckets[t.replace(minute=0, second=0, microsecond=0)].append(v)
    return {hour: sum(vals) / len(vals) for hour, vals in buckets.items()}


def _cumulative(values: list[float]) -> list[float]:
    out = []
    running = 0.0
    for v in values:
        running += v
        out.append(running)
    return out


def _x(i: int, n: int, left: float, right: float) -> float:
    return left if n <= 1 else left + (right - left) * i / (n - 1)


def _line_path(values: list[float | None], left: float, right: float,
               top: float, bottom: float, ymax: float, ymin: float = 0.0) -> str:
    pieces = []
    pen = False
    span = max(1e-9, ymax - ymin)
    for i, value in enumerate(values):
        if value is None:
            pen = False
            continue
        x = _x(i, len(values), left, right)
        y = bottom - (value - ymin) / span * (bottom - top)
        pieces.append(("M" if not pen else "L") + f"{x:.1f},{y:.1f}")
        pen = True
    return " ".join(pieces)


def _last_value(values: list[float | None]) -> tuple[int, float] | None:
    for i in range(len(values) - 1, -1, -1):
        if values[i] is not None:
            return i, float(values[i])
    return None


def _svg_axes(left: float, right: float, top: float, bottom: float,
              ymax: float, ymin: float, unit: str,
              unit_right: bool = False) -> list[str]:
    span = max(1e-9, ymax - ymin)
    unit_x = right if unit_right else left - 4
    unit_y = top - 8 if unit_right else top - 4
    lines = [
        f'<line class="axis" x1="{left}" y1="{bottom}" x2="{right}" y2="{bottom}"/>',
        f'<line class="axis" x1="{left}" y1="{top}" x2="{left}" y2="{bottom}"/>',
        f'<text x="{unit_x}" y="{unit_y}" text-anchor="end" class="unit">{escape(unit)}</text>',
    ]
    for frac in (0.0, 0.5, 1.0):
        value = ymin + span * frac
        y = bottom - frac * (bottom - top)
        if frac not in (0.0, 1.0):
            lines.append(f'<line class="grid" x1="{left}" y1="{y:.1f}" x2="{right}" y2="{y:.1f}"/>')
        lines.append(f'<text x="{left - 4}" y="{y + 2:.1f}" text-anchor="end">{value:.0f}</text>')
    return lines


def _week_ticks(weeks: list[tuple[date, date]], days: list[date],
                left: float, right: float, bottom: float) -> list[str]:
    out = []
    for a, _ in weeks:
        try:
            i = days.index(a)
        except ValueError:
            continue
        x = _x(i, len(days), left, right)
        out.append(f'<line class="tick" x1="{x:.1f}" y1="{bottom}" x2="{x:.1f}" y2="{bottom + 3}"/>')
        out.append(f'<text x="{x:.1f}" y="{bottom + 12}" text-anchor="middle">{a.day} {a:%b}</text>')
    return out


def _chart_frame(title: str, desc: str, inner: list[str],
                 width: int = 330, height: int = 260) -> str:
    # Stable id across processes; Python's hash() is salted and made the
    # report differ between two identical runs.
    chart_id = hashlib.sha1(title.encode("utf-8")).hexdigest()[:10]
    return (
        f'<svg class="chart" viewBox="0 0 {width} {height}" role="img" '
        f'aria-labelledby="chart-title-{chart_id}">'
        f'<title id="chart-title-{chart_id}">{escape(title)}</title>'
        f'<desc>{escape(desc)}</desc>'
        + "".join(inner) + "</svg>"
    )


def _rain_chart(work: list[Station], flags: list[Flag], visit: Station,
                days: list[date], weeks: list[tuple[date, date]]) -> str:
    daily: dict[str, dict[date, float]] = {st.station_id: _daily_rain(st) for st in work}
    station_daily = [daily[visit.station_id].get(d, 0.0) for d in days]
    peer_daily = []
    for d in days:
        vals = [daily[st.station_id].get(d) for st in work if st.station_id != visit.station_id]
        vals = [v for v in vals if v is not None]
        peer_daily.append(float(median(vals)) if vals else 0.0)
    station_cum = _cumulative(station_daily)
    peer_cum = _cumulative(peer_daily)
    ymax = max(1.0, max(station_cum[-1], peer_cum[-1]))
    ymax = max(1.0, math.ceil(ymax / 10.0) * 10.0)
    left, right, top, bottom = 38, 250, 26, 232
    inner = []
    dry = [f for f in flags if f.station_id == visit.station_id and f.issue == "dry_window"]
    if dry:
        a = max(0, min(len(days) - 1, (dry[0].start.date() - days[0]).days))
        b = max(0, min(len(days) - 1, (dry[0].end.date() - days[0]).days))
        x1 = _x(a, len(days), left, right)
        x2 = _x(b, len(days), left, right)
        inner.append(f'<rect class="shade" x="{x1:.1f}" y="{top}" width="{max(1.0, x2 - x1):.1f}" height="{bottom - top}"/>')
        inner.append(f'<text x="{(x1 + x2) / 2:.1f}" y="{top + 9}" text-anchor="middle" class="annotation">blocked</text>')
    inner.extend(_svg_axes(left, right, top, bottom, ymax, 0, "mm"))
    inner.append(f'<path class="series muted dash" d="{_line_path(peer_cum, left, right, top, bottom, ymax)}"/>')
    inner.append(f'<path class="series accent" d="{_line_path(station_cum, left, right, top, bottom, ymax)}"/>')
    inner.extend(_week_ticks(weeks, days, left, right, bottom))
    last_s = _last_value(station_cum)
    last_p = _last_value(peer_cum)
    if last_s:
        _, v = last_s
        y = bottom - v / ymax * (bottom - top)
        inner.append(f'<text x="{right + 7}" y="{y + 2:.1f}" class="direct">{visit.station_id} {v:.0f} mm</text>')
    if last_p:
        _, v = last_p
        y = bottom - v / ymax * (bottom - top)
        inner.append(f'<text x="{right + 7}" y="{y + 2:.1f}" class="direct muted-ink">peers {v:.0f} mm</text>')
    return _chart_frame(
        f"Cumulative rain, {visit.station_id} versus peers",
        "Daily cumulative rain; station is the solid line, peer median the dotted line.",
        inner,
    )


def _temperature_chart(work: list[Station], flags: list[Flag], visit: Station,
                       days: list[date], weeks: list[tuple[date, date]]) -> str:
    temp_hourly = {st.station_id: _hourly_mean(st, "temp_c") for st in work}
    ghi_hourly = _hourly_mean(visit, "ghi_wm2")
    day_vals: dict[date, list[float]] = defaultdict(list)
    night_vals: dict[date, list[float]] = defaultdict(list)
    for hour, temp in temp_hourly[visit.station_id].items():
        peers = [vals[hour] for sid, vals in temp_hourly.items() if sid != visit.station_id and hour in vals]
        if not peers:
            continue
        residual = temp - median(peers)
        ghi = ghi_hourly.get(hour)
        if ghi is None:
            continue
        if ghi > 50:
            day_vals[hour.date()].append(residual)
        elif ghi < 5:
            night_vals[hour.date()].append(residual)
    day = [sum(day_vals[d]) / len(day_vals[d]) if day_vals.get(d) else None for d in days]
    night = [sum(night_vals[d]) / len(night_vals[d]) if night_vals.get(d) else None for d in days]
    all_vals = [v for v in day + night if v is not None]
    max_abs = max((abs(v) for v in all_vals), default=1.0)
    ymax = max(2.0, math.ceil(max_abs) + 1.0)
    left, right, top, bottom = 38, 250, 26, 232
    inner = []
    solar = [f for f in flags if f.station_id == visit.station_id and f.issue == "solar_bias"]
    if solar:
        start = max(days[0], min(days[-1], solar[0].start.date()))
        end = max(days[0], min(days[-1], solar[0].end.date()))
        a, b = days.index(start), days.index(end)
        x1 = _x(a, len(days), left, right)
        x2 = _x(b, len(days), left, right)
        inner.append(f'<rect class="shade" x="{x1:.1f}" y="{top}" width="{max(1.0, x2 - x1):.1f}" height="{bottom - top}"/>')
        inner.append(f'<text x="{x1 + 4:.1f}" y="{top + 9}" class="annotation">bias begins</text>')
    inner.extend(_svg_axes(left, right, top, bottom, ymax, -ymax, "°C", unit_right=True))
    inner.append(f'<line class="zero" x1="{left}" y1="{bottom - (bottom - top) / 2:.1f}" x2="{right}" y2="{bottom - (bottom - top) / 2:.1f}"/>')
    inner.append(f'<path class="series muted" d="{_line_path(night, left, right, top, bottom, ymax, -ymax)}"/>')
    inner.append(f'<path class="series accent" d="{_line_path(day, left, right, top, bottom, ymax, -ymax)}"/>')
    inner.extend(_week_ticks(weeks, days, left, right, bottom))
    labels = [("Day", day, "accent"), ("Night", night, "muted-ink")]
    used: list[float] = []
    for label, values, cls in labels:
        last = _last_value(values)
        if not last:
            continue
        _, v = last
        y = bottom - (v + ymax) / (2 * ymax) * (bottom - top)
        if any(abs(y - u) < 9 for u in used):
            y += 10 if y < bottom - 12 else -10
        used.append(y)
        inner.append(f'<text x="{right + 7}" y="{y + 2:.1f}" class="direct {cls}">{label} {v:+.1f}</text>')
    return _chart_frame(
        f"Daily temperature difference, {visit.station_id}",
        "Daily mean temperature minus the peer median, split by daylight and night; shaded after the diagnosed onset.",
        inner,
    )


def _recommend(work: list[Station], flags: list[Flag],
               records: dict[str, dict[str, object]]) -> Station:
    def score(st: Station) -> tuple[float, int, int]:
        lost = float(records[st.station_id]["lost_minutes"])
        excl = sum(1 for f in flags if f.station_id == st.station_id and f.action == "exclude")
        return (lost, excl, -int(records[st.station_id]["pct"]))
    return max(work, key=score)


def _visit_faults(visit: Station, flags: list[Flag]) -> int:
    issues = {
        f.issue for f in flags
        if f.station_id == visit.station_id and f.issue not in ("common_mode", "gap")
    }
    return len(issues)


def _context(work: list[Station], flags: list[Flag]) -> dict[str, object]:
    start_day, end_day, weeks, period_start, period_end = _report_period(work)
    records = _usable_records(work, flags, period_start, period_end)
    visit = _recommend(work, flags, records)
    days = [start_day + timedelta(days=i) for i in range(len(weeks) * 7)]
    ctx = summary_values(work, flags)
    ctx.update({
        "n_weeks": len(weeks),
        "period_label": _period_label(start_day, end_day),
        "week_headers": _week_headers(weeks),
        "grid_heat_rows": _grid_rows(work, flags, 0, weeks),
        "grid_weather_rows": _grid_rows(work, flags, 1, weeks),
        "station_rows": _station_rows(work, flags, records),
        "n_stations_usable": sum(1 for r in records.values() if int(r["pct"]) >= 90),
        "visit_name": _station_name(visit),
        "visit_id": visit.station_id,
        "visit_pct": records[visit.station_id]["pct"],
        "visit_days_lost": f'{float(records[visit.station_id]["lost_minutes"]) / 1440.0:.0f}',
        "visit_faults": _visit_faults(visit, flags),
        "chart_rain": _rain_chart(work, flags, visit, days, weeks),
        "chart_temp": _temperature_chart(work, flags, visit, days, weeks),
    })
    return ctx


def build(stations: list[Station], flags: list[Flag], out: Path, template: Path = TEMPLATE) -> None:
    work = working.build(stations)
    text = Path(template).read_text(encoding="utf-8")
    for key, value in _context(work, flags).items():
        text = text.replace("{{" + key + "}}", str(value))
    missing = sorted(set(re.findall(r"\{\{[^}]+\}\}", text)))
    if missing:
        raise ValueError("unfilled report placeholder(s): " + ", ".join(missing))
    Path(out).write_text(text, encoding="utf-8")