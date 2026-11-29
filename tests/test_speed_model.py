import numpy as np
import pytest

cv2 = pytest.importorskip("cv2")

from speed_model.dataset import FLOW_H, FLOW_W, WORK_H, WORK_W, flow_input, make_flow  # noqa: E402


def road_texture(seed=0):
    # Random blurred noise: something optical flow can track
    noise = np.random.default_rng(seed).integers(0, 255, (WORK_H, WORK_W)).astype(np.uint8)
    return cv2.GaussianBlur(noise, (7, 7), 0)


def test_flow_is_per_frame():
    # Motion over 2 frame intervals (one repeat in between) must count as the same speed as over 1
    frame = road_texture()
    valid = np.full((WORK_H, WORK_W), 255, np.uint8)
    one = flow_input(make_flow(), frame, np.roll(frame, 2, axis=0), valid, frames_apart=1)
    two = flow_input(make_flow(), frame, np.roll(frame, 4, axis=0), valid, frames_apart=2)
    centre = (slice(1, None), slice(20, 52), slice(40, 88))  # dy, away from the borders
    assert abs(float(one[centre].astype(float).mean()) - 2) < 0.3
    assert abs(float(two[centre].astype(float).mean()) - 2) < 0.3


def test_model_gives_one_speed_per_sample():
    torch = pytest.importorskip("torch")
    from speed_model.train import SpeedNet

    out = SpeedNet()(torch.zeros(3, 2, FLOW_H, FLOW_W))
    assert out.shape == (3,)
