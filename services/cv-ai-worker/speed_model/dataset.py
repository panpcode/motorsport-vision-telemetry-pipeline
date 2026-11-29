"""
Builds a training set for the speed model from one recorded session: optical flow between
consecutive frames (input) and the game's true speed at that moment (label).

    python -m speed_model.dataset <session folder>   # needs the OBS .mp4, telemetry.csv, sync.json

The model sees only motion (flow), not the image, so it can't just learn "this corner = 120 km/h".
Masked areas (HUD, mirror, bodywork) are zeroed: the speedometer digits would give the answer away.
"""
import argparse
import csv
import glob
import json
import os
import sys

import cv2
import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from worker.frames import SMALL_H as WORK_H, SMALL_W as WORK_W, is_repeat, small_grey as grey  # noqa: E402
from worker.mask import load_mask  # noqa: E402

FLOW_W, FLOW_H = 128, 72   # model input size; flow is computed on the small grey frames (WORK size)


def flow_input(dis, prev, cur, valid, frames_apart=1):
    """Two grey frames (WORK size) -> (2, FLOW_H, FLOW_W) float16: dx, dy in pixels per frame at WORK size."""
    fl = dis.calc(prev, cur, None) / frames_apart
    fl[valid == 0] = 0
    fl = cv2.resize(fl, (FLOW_W, FLOW_H), interpolation=cv2.INTER_AREA)
    return fl.transpose(2, 0, 1).astype(np.float16)


def make_flow():
    return cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_FAST)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("session")
    p.add_argument("--mask", default=os.path.join(os.path.dirname(__file__), "..", "masks", "forza_motorsport.json"))
    p.add_argument("--every", type=int, default=2, help="one sample every N frames")
    args = p.parse_args()
    from worker.main import obs_start_ms  # here, not at the top: the worker imports this module

    video = sorted(glob.glob(os.path.join(args.session, "*.mp4")))
    video = [v for v in video if not v.endswith("annotated.mp4")][0]
    rows = list(csv.DictReader(open(os.path.join(args.session, "telemetry.csv"))))
    col = lambda k: np.array([float(r[k]) if r[k] != "" else np.nan for r in rows])
    tel_ts, speed, lap, x, y = col("ts_ms"), col("speed_kmh"), col("lap"), col("x"), col("y")
    offset = json.load(open(os.path.join(args.session, "sync.json")))["offset_ms"]
    start = obs_start_ms(video) + offset  # PC clock time of video frame 0

    cap = cv2.VideoCapture(video)
    fps = cap.get(cv2.CAP_PROP_FPS)
    valid = load_mask(args.mask, WORK_W, WORK_H)
    dis = make_flow()

    flows, labels, laps, pos, times = [], [], [], [], []
    prev, prev_i, i, repeats = None, 0, 0, 0
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        cur = grey(frame)
        # OBS repeats 1-2 frames when it falls behind; a longer still run is the car standing still
        if is_repeat(prev, cur) and i - prev_i < 3:
            repeats += 1
            i += 1
            continue  # keep the last real frame; the next one is 2 frames after it
        if prev is not None and i % args.every == 0:
            t = start + (i + prev_i) / 2 * 1000 / fps  # between the two frames
            j = np.searchsorted(tel_ts, t)
            # Only while driving: a game sample within 50 ms on both sides
            if 0 < j < len(tel_ts) and t - tel_ts[j - 1] < 50 and tel_ts[j] - t < 50:
                w = (t - tel_ts[j - 1]) / (tel_ts[j] - tel_ts[j - 1])
                flows.append(flow_input(dis, prev, cur, valid, i - prev_i))
                labels.append(speed[j - 1] * (1 - w) + speed[j] * w)
                laps.append(lap[j])
                pos.append((x[j], y[j]))
                times.append(t)
        prev, prev_i, i = cur, i, i + 1
        if i % 6000 == 0:
            print(f"  {i} frames, {len(labels)} samples")

    out = os.path.join(args.session, "speed_dataset.npz")
    np.savez(out, flow=np.stack(flows), speed=np.array(labels, np.float32), lap=np.array(laps, np.int16),
             pos=np.array(pos, np.float32), ts_ms=np.array(times))
    print(f"{len(labels)} samples -> {out}  ({repeats} repeated frames skipped)")


if __name__ == "__main__":
    main()
