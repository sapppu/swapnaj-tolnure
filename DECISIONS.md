# DECISIONS

## 1. The visit

Send the technician to **S04, Foothills Community Garden**, for the temperature screen—not the rain gauge. The log says the rain funnel was cleaned at 10:00 local on 2 April (16:10 UTC). The 33.4 mm burst is three 10-minute rows ending 16:10–16:30, so 30 minutes. That rain fault has ended.

S04’s live fault is sunlight-dependent temperature bias. Check the shield first: level, clean, shaded, sensor seated? Bring a handheld reference, spare shield or sensor, cleaning kit, and logger cable. A 15–20 minute comparison in full sun near solar noon should show the bias—it reached about +5 °C at midday by 10 April. If it shows no daytime bias, withdraw the visit and check whether any warm offset is limited to clear, low-wind days; that points to exposure or calibration, not a failed sensor. The 24-hour side-by-side is the later test for correct versus exclude.

S04 is not “worst” because 40%: one excluded channel is counted against whole days while the others are fine. S03 is the runner-up, but its loss is mostly historical: the flatline ended on 21 March, although sentinel spikes continued until 8 April, so the sensor is intermittent. S07 is still live—every new wind reading is mis-scaled until its unit or factor is fixed—and one hour with a handheld anemometer could settle the factor (3.6 versus 3.8) and the unit. But a visit either way only protects future data. S07’s past is recoverable by software (`correct`); S04’s past is excluded for now, not corrected, and its bias was still growing at the end. Only the reference test in Q2 could turn that exclusion into a correction. S06’s +6 h offset is exact and fully recoverable, so a visit there only prevents future shifted stamps.

## 2. My least certain call

The S04 temperature call: exclude the affected period, or correct it using the sunlight relationship? The flag excludes 18 March–11 April, with an onset range of 18–27 March. I chose the early edge, 18 March: a late start would leave known-biased rows, so this is conservative for the record.

The flag’s **median residual over that window** is **+1.20 °C by day and −0.30 °C at night**, a day-night difference of **+1.50**. The report chart’s **+4.8 / +1.5** are the last plotted daily-mean residuals, not the median over the flag window; I use the median residual for the decision.

For correction: the post-onset slope is **+0.0046 °C per W/m²** with this estimator; other estimates are around **0.0031–0.0040**. It holds across five rolling four-day windows, consistent with a screen problem. Against: the onset is uncertain, correction is circular if it reuses the detection GHI relationship, and it cannot repair the night offset. A wrong correction is harder to see than an exclusion.

I kept **exclude**. The single measurement that would settle it is a **24-hour side-by-side comparison with a co-located aspirated reference temperature sensor**, plotted as S04-minus-reference against GHI. If the slope matches the flag, correct; if not, exclude.

## 3. Where the AI was wrong

The first step detector used raw 3-hour block medians. The build chat records the result: *“the step detector fired 16 false positives — raw 3h-block medians see the diurnal cycle (16 °C evening→night changes) and weather fronts as "steps"”* (`ai_logs/BUILD_SESSION.md:291`). Block medians looked robust, but they measured the daily cycle. The agent’s own pack run caught it: 16 false positives on healthy stations. The replacement change-point on daily residual medians found S02’s step and left S01 clean.

## 4. Next year: 500 stations

At 500 stations, **common-mode** sees the same weather everywhere and becomes unreadable. **Solar slope** and **change-point** checks produce too many chance hits when 500 stations are tested at once, and **flatlines** produce too many individual alerts. **Rain divergence** and **wind ratio** survive only if “neighbour” means a region and elevation band, not the whole network.

I would group by climate region, use robust medians, attach confidence and usable-data impact, and queue only top exceptions; hard faults stay automatic. I would demote common-mode to context, weak slopes to trends, and cosmetic metadata and single spikes out of the urgent queue. I would refuse to automate physical diagnosis, technician dispatch, ambiguous exclude-versus-correct calls, and final sign-off.

## 5. By hand: solar noon at S04, 20 March 2025

S04 is at 105.146° W. Mean solar noon is 12:00 + 105.146/15 = 19:00.6 UTC. The equation of time is about −7 minutes: the sun is behind the clock, so solar noon comes later than the mean, at about 19:08 UTC, or 13:08 MDT. The solar-day GHI centroid (10:00–10:00) is 19:11 UTC, three minutes later; the calendar-day value (about 18:38) is not comparable. I trust the solar-day centroid more than the daily peak. This is useful as an independent clock: after its reboot S06’s centroid is about 13.0 h while peers sit near 19.0 h, a six-hour shift, not a sensor fault.
