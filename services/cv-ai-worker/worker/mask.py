"""Fixed parts of the image to ignore: game HUD, rear-view mirror, the car's own bodywork."""
import json

import cv2
import numpy as np


def load_mask(path, w, h):
    # 255 = use this pixel, 0 = ignore. Polygons are in fractions of width/height, so any resolution works
    valid = np.full((h, w), 255, np.uint8)
    if not path:
        return valid
    for poly in json.load(open(path))["ignore"]:
        pts = np.array([[x * w, y * h] for x, y in poly], np.int32)
        cv2.fillPoly(valid, [pts], 0)
    # Grow the ignored areas a little: their borders are strong edges too
    return cv2.erode(valid, np.ones((15, 15), np.uint8))


def inside(valid, bbox):
    # True if the box centre is on a usable part of the image
    x1, y1, x2, y2 = bbox
    return valid[min((y1 + y2) // 2, valid.shape[0] - 1), min((x1 + x2) // 2, valid.shape[1] - 1)] > 0
