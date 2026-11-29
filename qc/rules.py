"""Every threshold in one place. Nothing numeric is hidden elsewhere.

These are STARTING values taken from the build plan. Tune each one once, write
the reason in notes/findings.md, and never tune to make output match a table.
No station id, date or sentinel list belongs here: measure it from the data.
"""

RULES = {
    "structure": {
        "gap_min_minutes": 30,            # report gaps longer than this
        "metadata_max_offset_deg": 0.01,  # latitude/longitude difference from the median
                                          # GPS fix that is worth a keep row; healthy sites
                                          # sit below 0.0001 deg, the suspect one at 0.184
    },
    "physics": {
        "rh_max": 100.05,                 # % ; above this is not physical
        "rh_return_hours": 12,            # under the limit this long ends the episode;
                                          # shorter dips are inside the same fault
    },
    "persistence": {
        "flatline_min_run": 18,           # identical consecutive samples (3 h at 10 min)
        "flatline_resolution_max_run": 36,  # a short rain run at the gauge's smallest
                                          # nonzero tip is resolution capping in light
                                          # rain, not a stuck gauge (6 h at 10 min)
        "flatline_exempt_zero": ("ghi_wm2", "rain_mm"),  # zero runs are normal here
        "flatline_exempt_channels": ("wind_dir_deg",),   # a resting vane reads a constant
                                                          # direction in calm weather
        "common_mode_fraction": 0.5,      # a flatline also present at this share of the
                                          # other stations is weather, not a fault
        "step_mad_multiple": 4.0,         # daily-median level change, in MADs of the
                                          # day-to-day changes
        "step_verify_days": 3,            # the new level must hold this many days
        "step_min_samples_per_day": 72,   # a day contributes to the daily median only
                                          # when at least this many samples exist
        "step_channels": ("temp_c", "pressure_hpa"),  # channels where a constant sensor
                                          # offset is the plausible fault: saturation (rh)
                                          # is a physics fault, wind is a scale fault,
                                          # rain is events, direction is circular
        "sentinel_percentile_band": (0.1, 99.9),  # a sentinel must leave this band
        "sentinel_mad_multiple": 8.0,     # distance to BOTH neighbours, in local MADs
        "sentinel_half_window": 6,        # samples each side used for the local median/MAD
        "sentinel_min_local": 5,          # usable neighbours needed for that local MAD
        "sentinel_min_samples": 100,      # percentile band is meaningless in a short record
        "sentinel_circular_channels": ("wind_dir_deg",),  # unwrap around the circular mean
    },
    "agreement": {
        "wind_ratio_bins": 6,             # bins of neighbour speed for the constancy test
        "wind_min_bin_count": 50,         # a bin counts when it holds this many rows
        "wind_min_neighbour_kmh": 3.5,    # calm rows (gauge tips on 2 km/h air) give junk ratios
        "wind_min_per_day": 72,           # rows needed before a day contributes a median
        "wind_mult": 4.0,                 # daily-median ratio change, in MADs
        "wind_verify_days": 3,            # the new ratio must hold this many days
        "wind_bin_tolerance": 0.15,       # spread across bin medians a unit error allows
        "wind_bin_rel_tolerance": 0.15,   # ... or this share of the post ratio, so a large
                                           # factor does not fail just by scaling the scatter
        "wind_ratio_floor": 0.05,         # min ratio-level change worth flagging
        "wind_scale_factor": 1.8,          # a sustained ratio change this large is a scale
                                           # error even when additive MADs are quiet
        "rain_divergence_mm": 5.0,        # cumulative station minus network median
        "rain_min_per_day": 72,           # rows needed before a day contributes a median
        "rain_mult": 4.0,                 # daily-median cumulative-error change, in MADs
        "rain_verify_days": 3,            # the deficit must persist this many days
        "rain_floor_mm": 2.0,             # min daily-median level change worth flagging
        "rain_burst_mm": 5.0,             # a post-window burst of at least this much
                                          # is reported as blocked-gauge catch-up
        "temp_ghi_slope_min": 0.0015,     # change in degC per W/m2 vs the station's own
                                          # earlier slope; measured, not an offset
        "solar_window_days": 4,           # rolling regression window
        "solar_persist_windows": 5,       # consecutive windows the new slope must hold
        "solar_baseline_windows": 10,     # early windows that define the station's baseline
        "solar_min_samples": 60,          # daytime rows needed in a window
        "solar_day_ghi": 20.0,            # W/m2; below this the slope is not identifiable
        "solar_night_ghi": 5.0,           # W/m2; night for the day-vs-night bias
        "solar_min_peers": 3,             # neighbours needed for the median reference
        "solar_bias_min_rows": 10,        # day and night rows needed for the bias note
        "solar_min_new_slope": 0.0015,    # the new slope must itself be this large; a
                                          # slope drifting back through zero is weather,
                                          # not a new bias
        "solar_bias_action": "exclude",   # "correct" is possible but circular: GHI is
                                          # what defines the correction
        "common_mode_channels": ("temp_c", "pressure_hpa"),
        "common_mode_baseline_days": 3,   # days before an event that define its baseline
        "common_mode_mad_multiple": 1.5,  # daily-median anomaly, in MADs of daily changes
        "common_mode_fraction": 0.5,      # share of the network that must move together
        "common_mode_min_stations": 3,
        "common_mode_min_per_day": 72,    # rows a station needs for a daily median
        "common_mode_min_excursion": {"temp_c": 4.0, "pressure_hpa": 8.0},
                                          # physical size below which an event is weather
        "common_mode_event_mad": 1.8,     # median |z| the selected event must reach
        "common_mode_prefer_downward": True,  # downward weather is what mimics a stuck-low
                                          # sensor; a warm/high spell is not excused
    },
    "clock": {
        "min_samples": 100,               # GPS-minus-logger offsets needed
        "whole_hour_tolerance_s": 60,
    },
}
