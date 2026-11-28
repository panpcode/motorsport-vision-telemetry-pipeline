import numpy as np
import pytest

cv2 = pytest.importorskip("cv2")

from worker.frames import SMALL_H, SMALL_W, is_repeat  # noqa: E402


def test_repeated_frame_detected():
    # OBS writes the same frame twice when it falls behind; a frame that moved 2 px is new
    frame = cv2.GaussianBlur(np.random.default_rng(0).integers(0, 255, (SMALL_H, SMALL_W)).astype(np.uint8), (7, 7), 0)
    moved = np.roll(frame, 2, axis=0)
    assert is_repeat(frame, frame.copy())
    assert not is_repeat(frame, moved)
