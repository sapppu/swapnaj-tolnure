# Ridgeline — working record of this chat

Saved 2026-11-28. This is the full record of the session: what was asked, what was found in the data, and the plan that came out of it. Nothing here touches HeedQL.

The executable version of that plan is **`PLAN.md`** — contract, repo layout, thresholds, hour-by-hour blocks, submission gate. This file is the evidence behind it.

---

## 1. The request

Two files were attached:

- `Aeron-AI-Research-Engineer-Intern-AssignmentNew.pdf` — the brief.
- `ridgeline_data_pack (2).zip` — the data.

Ask: *"with these i have to create project — suggest name, how to do it, tools needed and a flow"*. So: a project name, a method, a tool list, and a workflow. Not a finished build.

### What the brief actually demands (from the PDF)

| # | Deliverable | Detail |
|---|---|---|
| 1 | Public GitHub repo | must be named `firstname-lastname` |
| 2 | A checker | reads the pack folder, writes `flags.csv` with columns `station_id, channel, start_utc, end_utc, issue, action, note`; `action` is `exclude`, `correct` or `keep`; one command; must generalise to an unseen pack |
| 3 | `report.html` or `report.pdf` | one to two A4 pages, written for a non-technical coordinator |
| 4 | `DECISIONS.md` | at most 1.5 pages, answering five set questions |
| 5 | `ai_logs/` | the full AI chat exports |
| 6 | Screen recording | three minutes |
| 7 | `README.md` | starts with four lines: name, email, video link, `Run: <command>` |

Constraints: 48-hour deadline, roughly 10 to 12 hours of real effort, free tools only, and **the data pack must not be committed or shared**.

The five `DECISIONS.md` questions:

1. Which station needs a site visit first, and why that one?
2. Which call were you least certain about, and what would change your mind?
3. Where was the AI wrong, and how did you catch it?
4. What breaks if this scales to 500 stations?
5. Calculate solar noon by hand at S04 on 20 March 2025.

---

## 2. What is in the pack

```
pack/
  stations.csv         8 stations: id, name, lat, lon, elevation, hardware
  README.md            column dictionary, 10-minute cadence, units
  maintenance_log.md   12 technician notes
  data/S01..S08.csv    ~5,978 to 6,048 rows each, 2025-03-01 00:00 to 2025-04-11 23:50 UTC
  gps/S01..S08.nmea    ~1,132 to 1,176 NMEA sentences each (GPRMC/GPGGA)
```

Channels: temperature, relative humidity, dewpoint, pressure, GHI, rainfall, wind speed and direction, plus the timestamp. Ten-minute cadence, 42 days.

---

## 3. How the work went

### Step 1 — read the brief before the data

`pdftotext -layout` into `assignment.txt` (kept in this folder). The grading weights matter more than the data: generalisation, honesty about uncertainty, the quality of the human-facing report, and whether the reasoning is visible in `ai_logs/`.

### Step 2 — recon, in plain stdlib

The machine has Python 3.14 with no pandas and no numpy, so all exploration was rewritten in `csv` + `statistics` + `math`. That turned out to be lucky: the shipped checker has to be stdlib anyway, so the recon scripts in `recon/` are the same code shape as the deliverable.

Scripts kept: `recon.py` (feel for the data), `dig1.py` to `dig12.py` (one hypothesis each), `gps.py` (NMEA parsing and checksums), `verify.py` and `final.py` (numerical confirmation of every claim below).

### Step 3 — the timezone discovery

This is the finding the whole submission should be built around.

The maintenance log timestamps are **local mountain time, UTC−6**. Nothing says so. But convert them and four independent notes land within twenty minutes of their anomaly:

| Note (local) | Anomaly (UTC) | Verdict |
|---|---|---|
| "swapped the board around 11 am" | pressure step at 17:20 on 03-21 | 11:20 MDT = 17:20 UTC |
| "cleared the funnel around 10" | impossible rain burst at 16:10 on 04-02 | 10:10 MDT = 16:10 UTC |
| "back in the evening" (03-17) | gap closes at 01:40 on 03-18 | 19:40 MDT = 01:40 UTC |
| "replaced the logger" | clock flips to local at 16:00 on 03-24 | 10:00 MDT = 16:00 UTC |

Four for four is not coincidence. That conversion is the difference between guessing and diagnosing, Whether it leads your `DECISIONS.md` is your call; the raw material is here.

### Step 4 — every fault, confirmed numerically

These came out of the scripts in `recon/` during this session, but they stay hypotheses for the purposes of the plan. Re-derive each one before you rely on it, and let the data win when it disagrees.

**S01 Saddle Ridge** (39.8946, −105.5649, 2913 m). No sustained fault. Noisiest pressure of the eight, 4 of 1,174 NMEA sentences fail checksum. The control case. `keep`.

**S02 North Mesa** (1623 m). Sea-level pressure steps **+7.94 hPa at 2025-03-21 17:20 UTC** and stays: the offset against the other seven goes from −0.82 (sd 1.19) to +7.12 (sd 1.28). The network is flat across the step, so the shift is in the sensor. Log note "swapped the board around 11 am" = 11:20 MDT = 17:20 UTC. `correct`, −7.9 hPa after that instant. Also the worst GPS: 30 bad checksums.

**S03 Valley Library**. Temperature frozen at **6.5 °C for 481 consecutive samples**, 03-18 06:00 to 03-21 14:00 UTC. Plus four isolated spikes, exactly two each: −40.0 at 03-05 14:20 and 04-02 22:10, 85.0 at 03-12 03:40 and 04-08 09:50 — sentinel codes, not weather. `exclude` the window, `correct` the spikes.

**S04 Foothills Community Garden** (1763 m). Rain tracks the network until 23 March, then stops: the cumulative gap goes from +3.6 mm on 23 March to −29.0 mm by 1 April while the network collects 30 mm. Then at **2025-04-02 16:10 to 16:30**, 33.4 mm in three consecutive samples (11.0, 11.2, 11.2) with GHI at 644–662 W/m² and RH 28–32 % — rain out of a clear sky. The clearing note ("around 10") is 10:10 MDT = 16:10 UTC, so the burst is the unblocking, not weather. The trap: the burst nearly cancels the deficit, so the season total, 59.8 mm, sits inside the network range of 48 to 80 and a totals-based check sees nothing. Compare cumulative curves, or every nonzero row.

Secondary, and more interesting: the S04 temperature bias grows with sunlight after 15 March. Regressed against GHI, the lapse-corrected residual has no slope before (−0.00005 °C per W/m², +0.78 °C all day) and a clear one after (+0.0038 °C per W/m²: +0.7 at night, +1.6 at GHI 100–400, +2.8 at 400–700, +3.7 above 700). So it is not a constant offset — a constant-offset rule would fire late and correct by the wrong amount. Plausible cause: the screen moved when the fence was repainted. `correct` by slope × GHI, or `exclude` daytime. This is the strongest candidate for the least-certain call.

**S05 Eastside Rec Centre**. **451 samples with RH above 100 %**, from 03-07 12:10 to 03-11 00:00, peaking at 105 %; 420 of them on 03-08 to 03-10, with 30 in the evening of 03-07 and 1 at the very end. Dewpoint exceeds air temperature 76 times. The sensor saturates and keeps counting. `exclude` RH over 2025-03-07 12:10 to 2025-03-11 00:00.

Metadata conflict worth naming: `stations.csv` puts S05 at latitude 39.57, its own GPS says 39.7539, −104.8957 — about 20 km apart, and the GPS latitude is essentially S04 39.7540. One of the two is a transcription error. Pick one, cite the other, do not silently ignore it.

**S06 South Hills Fire Station**. **The logger clock silently reverted to local time at the 03-24 reboot.** After 16:00 UTC the daily GHI peak moves to 12:00–13:30 while every peer peaks between 18:20 and 20:50, and from the reboot on it reports real sunshine in the true-night window (05:00 to 11:50 UTC): 589 samples above 5 W/m², maximum 962, where the same window is flat zero at that station before 24 March and never exceeds 3 to 4 W/m² at any other station all season. Thirty-six timestamps duplicate through 10:10 to 16:00. The last row at 04-11 17:50 local equals 23:50 UTC, matching the other stations, which confirms the offset is exactly −6 h. `correct`, +6 hours after the reboot, then dedupe.

**S07 Riverbend Farm**. Wind breaks at **26 March, around 15:00**: the ratio to the seven-station mean falls from 1.004 (n=3,476) to 0.264 (n=2,322) and never recovers. The post-break ratio is flat across wind speeds — 0.29 at 3–6 km/h, 0.25 at 6–9, 0.24 at 9–12, 0.27 at 12–16 — and a least-squares slope through the origin gives 0.269, which is 1/3.71. A sticky anemometer would under-read more at low speeds; a constant factor is a units error, and 3.6 is exactly the m/s to km/h step. The log records a new anemometer of a different brand. `correct` ×3.6 from 26 March — not `exclude`.

**S08 Plains Grange Hall**. **A 36-hour hole**, 03-16 13:50 to 03-18 01:40 UTC (2,150 minutes) while the SIM was topped up — the note says "back in the evening" on 03-17, which is 01:40 UTC. And the **entire 04-05 day (144 timestamps) duplicated and appended after 04-11 23:50**, identical values. Drop the copy, keep the hole.

**Network-level.** Night GHI is essentially zero everywhere: between 05:00 and 11:50 UTC the maximum is 3 to 4 W/m², about 15 samples in six weeks. The one exception is S06 after its reboot, where it reaches 962 — that is the clock fault, not the sensor. So there is no night-light artefact to explain. Rain resolution is 0.2 mm. Every station spans 2025-03-01 00:00 to 2025-04-11 23:50 UTC except where noted.

### Step 5 — solar noon, by hand

S04: latitude 39.754, longitude −105.146. 20 March 2025.

```
noon = 12:00 Z - (lon / 15)            = 12:00 + 7.010 h = 19:00.6 Z
equation of time, 20 March            ~ -7.4 min
hand result                           19:08 Z  =  13:08 MDT
GHI centroid, solar day, S04          19:11 Z
network centroid range               18:49-19:11 Z
```

Checked against the files. The cadence is 10 minutes — S01 has 6,047 consecutive intervals and every one is exactly 10 minutes — so sampling explains nothing at half-hour scale. The daily maximum is a poor clock: on 20 March it lands at 19:20 (S01), 19:40 (S03, S04), 20:10 (S02), 20:40 (S06) and 21:20 (S05), a two-hour spread. The whole daylight curve is much better: over a solar day (10:00 to 10:00 next day) the GHI-weighted centroid is 18:49–19:11 across the network and **19:11 at S04**, three minutes from the hand figure of 19:08. A calendar-day centroid is about half an hour early because it cuts the solar day in half — know that before you quote one.

---

## 4. The plan that came out of it

*Everything in this section is this session's reading of the pack, not yours. It is a starting argument, not a conclusion to copy: the brief explicitly says `DECISIONS.md` is written by you and talked through with you.*

### Name

**Plumbline** — the tool you hold against a wall to find out whether it is true. One word, about measurement rather than weather, and nobody else in the applicant pool will have used it. Alternatives: **Ridgeline Watch** (safe, flatters the company) and **Station Canary** (memorable, slightly cute). The repo still has to be `firstname-lastname`; the product name lives in the README title.

### Shape

One command, `python check.py pack/`, writes `flags.csv` and `report.html`. Python 3.11 standard library only, because a checker that needs an install step is a checker that fails the first criterion.

### Detector families, in order

1. **Structure** — duplicates, holes, out-of-order rows, row counts against cadence. Bad rows poison averages, so this runs first.
2. **Physics** — RH above 100 %, dewpoint above air temperature (Magnus), GHI with the sun below the horizon, rain under a clear sky, sea-level pressure against station elevation.
3. **Persistence** — flatlines past a plausible length, sentinel values, robust step detection on a rolling median. Per channel, no neighbours needed.
4. **Agreement** — the eight stations share one sky: sea-level pressure, lapse-corrected temperature (0.0065 °C/m), rain co-occurrence, wind roses. This turns a suspicious number into an attributable fault.
5. **Clock** — GPS time minus logger time per station, from the NMEA sentences. Catches the reboot nobody looks for.

### Hours

| Block | Hours |
|---|---|
| Setup: repo, `ai_logs/`, run stub | 0.5 |
| Recon: plot every channel, find the timezone | 2.0 |
| Detector design: rules and tests first | 1.5 |
| Build: one module per family, emit evidence | 3.0 |
| Harden: mutate the pack, kill hard-coded IDs | 1.5 |
| Report: A4 HTML with the verdict grid | 1.5 |
| Ship: `DECISIONS.md`, video, submit | 1.0 |
| **Total** | **11.0** |

### Tools, all free

Python 3.11 stdlib for the checker; pytest for the detector tests; `uv` for a throwaway exploration venv; matplotlib for eyeballing channels; Git and GitHub for the repo; HTML with inline SVG and `@page` CSS for the report; OBS or Loom for the recording.

### The argument for the technician visit

**S07** first. The fault is persistent, unrecoverable by software, affects two channels, and no other station can substitute for it. S02 is a one-number correction verifiable against seven stations; S06 is fixable remotely; both are worse choices because less is at stake. The runner-up case is **S03**, because an intermittent frozen sensor can recur after an exclusion window ends.

---

## 5. Where the files are

```
~/Documents/ridgeline/
  CHAT.md                 this record
  plumbline-plan.html     the one-page project canvas (open in a browser)
  assignment.txt          the brief, extracted from the PDF
  pack/                   the data pack, unmodified, local only, never commit it
  recon/                  the stdlib recon and verification scripts
```

---

## 6. Notes from the environment

- Python is 3.14 with no pandas or numpy. Everything was rewritten in stdlib. `uv` is at `/usr/bin/uv` if a venv is ever wanted.
- The HTML preview tool only accepts files inside the chat workspace, which is HeedQL. `plumbline-plan.html` was therefore written straight to Documents and is meant to be opened from a browser rather than previewed in the app.
- Nothing was written into HeedQL.

---

## 7. Not done yet

No repository was scaffolded and no checker was written — the brief asked for a plan first. When the build starts, the order above is the order: mutate-the-pack test in place from the first commit, `ai_logs/` from the first prompt, and the last hour held back for the video.
