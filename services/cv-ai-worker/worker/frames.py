"""Small grey copies of frames, and spotting frames the recorder repeated."""
import cv2

SMALL_W, SMALL_H = 320, 180


def small_grey(frame):
    return cv2.cvtColor(cv2.resize(frame, (SMALL_W, SMALL_H), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2GRAY)


def is_repeat(prev, cur, max_diff=0.5):
    # OBS repeats the last frame when it falls behind: same picture, no new motion.
    # A real frame of a moving car differs by ~5 grey levels on average.
    return prev is not None and float(cv2.absdiff(prev, cur).mean()) < max_diff
