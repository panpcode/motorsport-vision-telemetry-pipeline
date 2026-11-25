import numpy as np

from sync_video import as_seen_by_video, best_lag

META = {"fps": 60.0, "stride": 2, "smooth": 0.7}


def test_finds_video_delay():
    # Game yaw rate at 60 Hz for 2 minutes: a mix of slow waves, like corners
    rng = np.random.default_rng(0)
    t = np.arange(0, 120_000, 1000 / 60)
    yaw = sum(rng.uniform(5, 20) * np.sin(2 * np.pi * t / rng.uniform(2000, 9000) + rng.uniform(0, 6))
              for _ in range(5))
    tel = {"ts_ms": t, "yaw_rate_deg_s": yaw}

    # "Video" yaw: what the CV worker would report if the video really started 700 ms
    # later than we think, plus noise. The sync must find those 700 ms.
    ev_ts = np.arange(10_000, 100_000, 1000 * META["stride"] / META["fps"])
    video_yaw = as_seen_by_video(tel, "yaw_rate_deg_s", ev_ts, 700, META) + rng.normal(0, 2, len(ev_ts))
    ev = {"ts_ms": ev_ts, "yaw_rate_deg_s": video_yaw}

    corr, lag = best_lag(ev, tel, META)
    assert abs(lag - 700) <= 10
    assert corr > 0.9


def test_frames_without_game_data_are_skipped():
    # Game samples only from 10 s to 20 s (before that: menus). Video frames outside must not count.
    from sync_video import on_track
    tel = {"ts_ms": np.arange(10_000, 20_000, 1000 / 60)}
    frames = np.array([5_000, 9_000, 15_000, 19_990, 25_000])
    assert on_track(tel, frames).tolist() == [False, False, True, True, False]
