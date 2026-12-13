"""
Braking points from video alone, checked against the brake pedal in the game telemetry.

The video model gives speed only. A braking point is where that speed falls by at least
--drop km/h within --window s (a quick fall that noise on the straights doesn't make).
The truth is where the brake pedal goes down. Only laps the model never saw in training.
"""
import argparse
import csv
import json
from pathlib import Path

import numpy as np
from scipy.ndimage import uniform_filter1d

PRED_FILES = ("speed_test_pred.npz", "speed_test_pred_stoplap.npz")


def load_telemetry(path):
    rows = list(csv.DictReader(open(path)))
    return {k: np.array([float(r[k]) for r in rows])
            for k in ("ts_ms", "lap", "distance_m", "speed_kmh", "brake")}


def pedal_points(ts, brake, on=0.3, off=0.05, min_gap_s=1.0, min_len_s=0.3):
    """Times the driver starts pressing the brake (to at least `on`), ignoring short taps."""
    out, end, i = [], None, 0
    while i < len(brake):
        if brake[i] < on:
            i += 1
            continue
        start = i
        while start > 0 and brake[start - 1] >= off:  # back to where the pedal started moving
            start -= 1
        j = i
        while j < len(brake) and brake[j] >= off:
            j += 1
        long_enough = ts[j - 1] - ts[start] >= min_len_s * 1000
        apart = end is None or ts[start] - end >= min_gap_s * 1000
        if long_enough and apart:
            out.append(ts[start])
        end, i = ts[j - 1], j
    return out


def speed_drops(ts, speed, drop=40, window_s=0.7, rearm=15, smooth=15):
    """Times where speed falls by at least `drop` km/h within `window_s`.
    One per braking zone: the next one counts only after speed has risen `rearm` km/h again."""
    v = uniform_filter1d(speed, smooth, mode="nearest") if smooth > 1 else speed
    out, armed, low = [], True, np.inf
    for i in range(len(v)):
        j = np.searchsorted(ts, ts[i] + window_s * 1000)
        if j >= len(v):
            break
        low = min(low, v[i])
        if not armed and v[i] > low + rearm:
            armed = True
        if armed and v[i] - v[j] >= drop:
            out.append(ts[i])
            armed, low = False, v[i]
    return out


def match(truth_m, found_m, max_m=150):
    """Pair each true point with the nearest found one. Errors in metres, + = video later."""
    used, errs = set(), []
    for d in truth_m:
        near = [(abs(f - d), k) for k, f in enumerate(found_m) if k not in used and abs(f - d) <= max_m]
        if near:
            _, k = min(near)
            used.add(k)
            errs.append(found_m[k] - d)
        else:
            errs.append(None)
    return errs, len(found_m) - len(used)


def summarise(errs, false_alarms):
    e = np.array([x for x in errs if x is not None], float)
    return {"brake_points": len(errs), "found": len(e), "missed": len(errs) - len(e),
            "false_alarms": false_alarms,
            "median_abs_error_m": round(float(np.median(np.abs(e))), 1) if len(e) else None,
            "within_25m": int((np.abs(e) <= 25).sum())}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("session")
    ap.add_argument("--heavy", type=float, default=60,
                    help="count only brake points where the real speed then falls by this much (km/h)")
    ap.add_argument("--plot", help="save a figure of the first lap here")
    a = ap.parse_args()
    s = Path(a.session)
    tel = load_telemetry(s / "telemetry.csv")
    dist_at = lambda t: np.interp(t, tel["ts_ms"], tel["distance_m"])

    laps = []
    for f in PRED_FILES:
        if (s / f).exists():
            d = np.load(s / f)
            for lap in np.unique(d["lap"]):
                m = d["lap"] == lap
                laps.append((int(lap), d["ts_ms"][m], d["pred"][m].astype(float), d["true"][m].astype(float)))

    all_errs, false_alarms, report = [], 0, []
    for lap, ts, pred, true in laps:
        m = tel["lap"] == lap
        lap_start = tel["distance_m"][m][0]
        truth = [t for t in pedal_points(tel["ts_ms"][m], tel["brake"][m]) if ts[0] + 1500 < t < ts[-1] - 1500]
        # How much the real speed falls after each brake point (within 4 s): light taps vs real braking
        fall = [np.interp(t, ts, true) - true[(ts >= t) & (ts <= t + 4000)].min() for t in truth]
        heavy = [t for t, f in zip(truth, fall) if f >= a.heavy]
        truth_m = dist_at(heavy)
        found = speed_drops(ts, pred)
        errs, fa = match(truth_m, dist_at(found))
        all_errs += errs
        false_alarms += fa
        report.append({"lap": lap + 1, "light_taps_skipped": len(truth) - len(heavy),
                       "points": [{"at_m": round(float(d - lap_start)),
                                   "video_error_m": None if e is None else round(float(e))}
                                  for d, e in zip(truth_m, errs)]})
        if a.plot and lap == laps[0][0]:
            plot(a.plot, tel, lap, ts, pred, heavy, found, dist_at, lap_start)

    out = {"laps": [r["lap"] for r in report], **summarise(all_errs, false_alarms), "per_lap": report}
    print(json.dumps({k: v for k, v in out.items() if k != "per_lap"}, indent=2))
    json.dump(out, open(s / "braking_points.json", "w"), indent=2)


def plot(path, tel, lap, ts, pred, truth, found, dist_at, lap_start):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    m = tel["lap"] == lap
    km = lambda t: (dist_at(np.asarray(t)) - lap_start) / 1000
    v = uniform_filter1d(pred, 15, mode="nearest")
    fig, ax = plt.subplots(figsize=(12, 4), dpi=150)
    ax.plot((tel["distance_m"][m] - lap_start) / 1000, tel["speed_kmh"][m], color="#9a9a9a", lw=2,
            label="Telemetry speed")
    ax.plot(km(ts), v, color="#1f6fd1", lw=1.5, label="Speed from video")
    for i, t in enumerate(truth):
        ax.axvline(km(t), color="#d62728", lw=1, ls="--", label="Brake pedal (telemetry)" if i == 0 else None)
    ax.scatter(km(found), np.interp(found, ts, v), color="#1f6fd1", s=45, zorder=3, edgecolor="white",
               label="Braking point found from video")
    ax.set_xlabel("Distance into the lap (km)")
    ax.set_ylabel("km/h")
    ax.set_title(f"Spa, lap {lap + 1} (not used in training): braking points from video vs brake pedal")
    ax.grid(alpha=0.3)
    ax.legend(loc="lower right", fontsize=8)
    fig.tight_layout()
    fig.savefig(path)


if __name__ == "__main__":
    main()
