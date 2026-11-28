import numpy as np

from laps.compare import compare


def make_lap(name, corner_min_speeds, length=3000, top=250):
    # Simple lap: straights at top speed and a V-shaped speed dip at each corner
    apexes = np.linspace(0, length, len(corner_min_speeds) + 2)[1:-1]
    d = np.arange(0, length + 1.0)
    v = np.full_like(d, top)
    for apex, vmin in zip(apexes, corner_min_speeds):
        v = np.minimum(v, vmin + (top - vmin) * np.abs(d - apex) / 300)
    t_at_d = np.r_[0, np.cumsum(1 / (v[1:] / 3.6))]  # time to reach each metre
    lap_time = t_at_d[-1]

    t = np.arange(0.1, lap_time, 0.1)  # 10 samples per second
    pos = np.interp(t, t_at_d, d)
    speed = np.interp(pos, d, v)
    angle = 2 * np.pi * pos / length
    return {
        "driver": name, "team_colour": "#000000", "lap_time": lap_time, "sectors": None,
        "t": t, "speed": speed, "throttle": np.where(speed > top - 1, 100.0, 0.0),
        "brake": np.zeros_like(t), "gear": np.full_like(t, 5),
        "x": np.cos(angle), "y": np.sin(angle),
    }


def test_time_lost_in_the_right_corner():
    # B is 20 km/h slower than A in corner 2 only: all the gap must show up there
    a = make_lap("A", [120, 120])
    b = make_lap("B", [120, 100])
    res = compare(a, b)
    c1, c2 = res["corners"]

    assert abs(c1["time_diff_s"]) < 0.01
    assert c2["faster"] == "A"
    assert "slowest point" in c2["why"]
    # Corner times add up to the lap time gap
    gap = b["lap_time"] - a["lap_time"]
    assert abs((c1["time_diff_s"] + c2["time_diff_s"]) - gap) < 0.01


def test_same_lap_no_gap():
    # A lap compared with itself: zero everywhere
    a = make_lap("A", [120, 90, 150])
    res = compare(a, dict(a, driver="B"))
    assert len(res["corners"]) == 3
    assert np.abs(res["delta"]).max() < 1e-9
