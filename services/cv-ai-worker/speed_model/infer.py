"""Speed from two consecutive frames with the trained model (see speed_model.train)."""
import numpy as np
import torch

from worker.mask import load_mask

from .dataset import WORK_H, WORK_W, flow_input, make_flow
from .train import FLOW_SCALE, SPEED_SCALE, SpeedNet, pick_device


class SpeedEstimator:
    def __init__(self, path, mask_path=None, device=None, smooth=0.7):
        self.device = device or pick_device()
        self.model = SpeedNet().to(self.device)
        self.model.load_state_dict(torch.load(path, map_location=self.device))
        self.model.eval()
        # Same input as in training: masked flow on the small grey frames
        self.valid = load_mask(mask_path, WORK_W, WORK_H) if mask_path else np.full((WORK_H, WORK_W), 255, np.uint8)
        self.dis = make_flow()
        self.smooth = smooth
        self.kmh = None

    def update(self, prev_small, cur_small, frames_apart=1):
        """Small grey frames (worker.frames.small_grey). frames_apart=2 when the recorder repeated the one between."""
        x = flow_input(self.dis, prev_small, cur_small, self.valid, frames_apart).astype(np.float32) / FLOW_SCALE
        with torch.no_grad():
            v = float(self.model(torch.from_numpy(x[None]).to(self.device))[0]) * SPEED_SCALE
        v = max(v, 0.0)
        self.kmh = v if self.kmh is None else self.smooth * self.kmh + (1 - self.smooth) * v
        return round(self.kmh, 2)
