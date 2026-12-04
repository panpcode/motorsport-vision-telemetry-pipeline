import cv2
import numpy as np


class TrackSurface:
    """
    The tarmac in front of the car, found by colour: asphalt is grey (low saturation), while kerbs,
    run-off and grass are coloured. Its outline is the track limits, also through corners, where
    straight-line edge detection (RoadTracker) fails. Made for circuits; a grey wall next to the
    track can be taken as tarmac.
    """

    def __init__(self, horizon_frac=0.44, ahead_frac=0.63, row_frac=0.53, work_width=960, smooth=0.6):
        self.horizon_frac = horizon_frac  # nothing above this is road
        self.ahead_frac = ahead_frac      # just above the car's nose: the tarmac the car is on
        self.row_frac = row_frac          # row where the position across the track is measured
        self.work_w = work_width
        self.valid = None
        self.smooth = smooth  # EMA over frames, so one bad frame doesn't make the outline jump
        self.avg = None

    def update(self, frame, valid=None):
        h0, w0 = frame.shape[:2]
        w, h = self.work_w, int(h0 * self.work_w / w0)
        small = cv2.resize(frame, (w, h), interpolation=cv2.INTER_AREA)
        hsv = cv2.cvtColor(cv2.GaussianBlur(small, (5, 5), 0), cv2.COLOR_BGR2HSV)
        grey = ((hsv[..., 1] < 45) & (hsv[..., 2] > 50) & (hsv[..., 2] < 215)).astype(np.uint8) * 255
        grey[:int(h * self.horizon_frac)] = 0
        grey = cv2.morphologyEx(grey, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
        grey = cv2.morphologyEx(grey, cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8))

        out = {"left_x": None, "right_x": None, "left_line": None, "right_line": None,
               "lateral_offset": None, "confidence": 0.0, "surface": None}
        # Keep the grey patch straight ahead of the car (other grey areas: walls, buildings, sky)
        n, lab = cv2.connectedComponents(grey)
        y = int(h * self.ahead_frac)
        seeds = lab[y - 15:y + 15, int(w * 0.42):int(w * 0.58)]
        seeds = seeds[seeds > 0]
        if len(seeds):
            now = (lab == np.bincount(seeds).argmax()).astype(np.float32)
            self.avg = now if self.avg is None else self.smooth * self.avg + (1 - self.smooth) * now
        if self.avg is None:  # nothing found yet; a missed frame later keeps the last outline
            return out
        surface = (self.avg > 0.5).astype(np.uint8) * 255
        if valid is not None:
            if self.valid is None or self.valid.shape != (h, w):
                self.valid = cv2.resize(valid, (w, h), interpolation=cv2.INTER_NEAREST)
            surface[self.valid == 0] = 0
        out["surface"] = cv2.resize(surface, (w0, h0), interpolation=cv2.INTER_NEAREST)
        out["confidence"] = 1.0

        # Position across the track: the run of tarmac through the image centre on one row ahead
        row = surface[int(h * self.row_frac)] > 0
        c = w // 2
        if row[c]:
            left = c - np.argmin(row[c::-1]) if not row[:c].all() else 0
            right = c + np.argmin(row[c:]) if not row[c:].all() else w
            if right - left > w * 0.1:
                # -1 = on the left limit, 0 = centre, +1 = on the right limit (same as RoadTracker)
                out["lateral_offset"] = round((c - (left + right) / 2) / ((right - left) / 2), 3)
        return out
