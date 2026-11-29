"""
Trains a small CNN that predicts speed from optical flow, labelled by the game's own telemetry.

    python -m speed_model.train <session folder>   # needs speed_dataset.npz from speed_model.dataset

Split by lap, so the test laps are never seen in training: laps 1-4 train, lap 5 picks the best epoch,
laps 6-7 are the test. Two baselines show whether the model learned motion or just memorised the track:
- position memory: the speed the car had at the same spot on track in the training laps
- constant: always the training mean
"""
import argparse
import json
import os

import numpy as np
import torch
from torch import nn

FLOW_SCALE = 10.0   # flow in px -> roughly -1..1
SPEED_SCALE = 100.0
TRAIN, VAL, TEST = (0, 1, 2, 3, 7), (4,), (5, 6)  # game lap index (shown in game as index + 1)


class SpeedNet(nn.Module):
    def __init__(self):
        super().__init__()

        def block(i, o, k, s):
            return nn.Sequential(nn.Conv2d(i, o, k, s, k // 2), nn.BatchNorm2d(o), nn.ReLU())

        self.features = nn.Sequential(block(2, 32, 5, 2), block(32, 64, 3, 2), block(64, 96, 3, 2), block(96, 128, 3, 2))
        # Keep where the motion is (5x8 grid): near road moves fast, far road slowly
        self.head = nn.Sequential(nn.Flatten(), nn.Dropout(0.3), nn.Linear(128 * 5 * 8, 128), nn.ReLU(), nn.Linear(128, 1))

    def forward(self, x):
        return self.head(self.features(x)).squeeze(1)


def pick_device():
    return "mps" if torch.backends.mps.is_available() else "cuda" if torch.cuda.is_available() else "cpu"


def predict(model, flow, device, batch=512):
    model.eval()
    out = []
    with torch.no_grad():
        for i in range(0, len(flow), batch):
            x = torch.from_numpy(flow[i:i + batch].astype(np.float32) / FLOW_SCALE).to(device)
            out.append(model(x).cpu().numpy() * SPEED_SCALE)
    return np.concatenate(out)


def smooth(v, a=0.7):
    # Same EMA as the CV worker
    out, s = np.empty_like(v), v[0]
    for i, x in enumerate(v):
        s = a * s + (1 - a) * x
        out[i] = s
    return out


def scores(pred, true):
    return {"mae_kmh": round(float(np.abs(pred - true).mean()), 1),
            "corr": round(float(np.corrcoef(pred, true)[0, 1]), 3)}


def position_memory(pos_train, speed_train, pos_test, k=5):
    # Speed at the k nearest training samples on track (what pure memorisation could reach)
    out = np.empty(len(pos_test), np.float32)
    for i in range(0, len(pos_test), 1000):
        d = ((pos_test[i:i + 1000, None, :] - pos_train[None, :, :]) ** 2).sum(-1)
        out[i:i + 1000] = speed_train[np.argsort(d, axis=1)[:, :k]].mean(1)
    return out


def main():
    p = argparse.ArgumentParser()
    p.add_argument("session")
    p.add_argument("--epochs", type=int, default=15)
    p.add_argument("--test-laps", default="5,6", help="game lap index for the test (in game: index + 1)")
    p.add_argument("--tag", default="", help="suffix for the output files")
    args = p.parse_args()
    test = tuple(int(n) for n in args.test_laps.split(","))
    val = tuple(n for n in (4, 3) if n not in test)[:1]
    train = tuple(n for n in TRAIN + VAL + TEST if n not in test + val)
    torch.manual_seed(0)
    np.random.seed(0)

    d = np.load(os.path.join(args.session, "speed_dataset.npz"))
    flow, speed, lap, pos = d["flow"], d["speed"], d["lap"], d["pos"]
    split = {name: np.isin(lap, laps) for name, laps in (("train", train), ("val", val), ("test", test))}
    print({k: int(v.sum()) for k, v in split.items()})

    device = pick_device()
    model = SpeedNet().to(device)
    opt = torch.optim.AdamW(model.parameters(), lr=1e-3, weight_decay=1e-4)
    sched = torch.optim.lr_scheduler.OneCycleLR(opt, 2e-3, total_steps=args.epochs * (int(split["train"].sum()) // 128 + 1))
    tr = np.flatnonzero(split["train"])
    best, best_state = 1e9, None

    for epoch in range(args.epochs):
        model.train()
        np.random.shuffle(tr)
        for i in range(0, len(tr), 128):
            idx = np.sort(tr[i:i + 128])
            x = torch.from_numpy(flow[idx].astype(np.float32) / FLOW_SCALE)
            flip = torch.rand(len(idx)) < 0.5  # mirror left/right: dx changes sign
            x[flip] = torch.flip(x[flip], dims=[3])
            x[flip, 0] *= -1
            y = torch.from_numpy(speed[idx] / SPEED_SCALE)
            loss = nn.functional.smooth_l1_loss(model(x.to(device)), y.to(device), beta=0.05)
            opt.zero_grad()
            loss.backward()
            opt.step()
            sched.step()
        val = scores(predict(model, flow[split["val"]], device), speed[split["val"]])
        print(f"epoch {epoch + 1:2d}  val MAE {val['mae_kmh']:5.1f} km/h  corr {val['corr']:.3f}")
        if val["mae_kmh"] < best:
            best, best_state = val["mae_kmh"], {k: v.detach().clone() for k, v in model.state_dict().items()}

    model.load_state_dict(best_state)
    te = split["test"]
    pred = predict(model, flow[te], device)
    res = {
        "model": scores(pred, speed[te]),
        "model_smoothed": scores(smooth(pred), speed[te]),
        "position_memory": scores(position_memory(pos[split["train"]], speed[split["train"]], pos[te]), speed[te]),
        "constant": {"mae_kmh": round(float(np.abs(speed[split["train"]].mean() - speed[te]).mean()), 1)},
        "test_samples": int(te.sum()),
        "true_mean_kmh": round(float(speed[te].mean()), 1),
    }
    print(json.dumps(res, indent=2))
    torch.save(best_state, os.path.join(args.session, f"speed_model{args.tag}.pt"))
    np.savez(os.path.join(args.session, f"speed_test_pred{args.tag}.npz"), pred=pred, true=speed[te], ts_ms=d["ts_ms"][te], lap=lap[te])
    json.dump(res, open(os.path.join(args.session, f"speed_model_results{args.tag}.json"), "w"), indent=2)


if __name__ == "__main__":
    main()
