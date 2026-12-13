import numpy as np

from braking_points import match, pedal_points, speed_drops


def test_one_point_per_braking_zone():
    # 30 Hz: straight at 280, brake to 100 in 2 s, accelerate, brake again; noise on top
    ts = np.arange(0, 20_000, 1000 / 30)
    v = np.interp(ts, [0, 5000, 7000, 12000, 14000, 20000], [280, 280, 100, 260, 120, 200])
    v += np.random.default_rng(0).normal(0, 6, len(ts))
    found = speed_drops(ts, v)
    assert len(found) == 2
    assert abs(found[0] - 5000) < 500 and abs(found[1] - 12000) < 500


def test_noise_on_a_straight_is_not_braking():
    ts = np.arange(0, 10_000, 1000 / 30)
    v = 290 + np.random.default_rng(1).normal(0, 10, len(ts))
    assert speed_drops(ts, v) == []


def test_pedal_points_skip_short_taps():
    ts = np.arange(0, 10_000, 1000 / 60)
    brake = np.zeros_like(ts)
    brake[(ts >= 1000) & (ts < 1100)] = 0.5  # 0.1 s tap
    brake[(ts >= 4000) & (ts < 6000)] = 1.0  # real braking
    assert np.allclose(pedal_points(ts, brake), [4000])


def test_match_reports_misses_and_false_alarms():
    errs, extra = match([100, 1000, 3000], [110, 2000, 2990])
    assert errs == [10, None, -10] and extra == 1
