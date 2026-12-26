#!/usr/bin/env python3
"""
Space starfield generator.

Features:
- 2D starfield with depth: stars have different speeds and brightness.
- When a star exits the left edge, it comes back on the right.
- Colors from a narrow range of hues, or from a palette.
- Frame duplication option to reduce CPU load.

Opens a window, or asks questions with --cli.
Requires: Python 3, numpy, ffmpeg on PATH.
"""

import numpy as np

from medialib import color, window
from medialib.clip import Clip
from medialib.prompts import ask_int
from medialib.render import run_script

SUMMARY = "Stars drifting left, near ones faster and brighter"
OPTIONS = {
    "stars": (int, 500, "number of stars"),
    "speed": (float, 1.0, "speed, 1 is normal"),
}


def frames(clip: Clip, stars: int = 500, speed: float = 1.0):
    if stars < 1:
        raise ValueError("There must be at least one star.")
    rng = clip.rng()
    # Drawn for 1080 lines, so a small preview looks like the full size.
    scale = min(clip.width, clip.height) / 1080
    depth = rng.uniform(0.2, 1.0, size=stars)
    pace = (60.0 + 340.0 * depth) * speed * scale  # px per second
    y = rng.uniform(0, clip.height, size=stars)
    start = rng.random(size=stars)
    size = rng.uniform(1.0, 2.6, size=stars) * (0.55 + 0.45 * depth) * scale
    hue = rng.random(size=stars) * (0.35 if clip.palette is None else 1.0)
    sat = rng.uniform(0.0, 0.25, size=stars) if clip.palette is None else np.ones(stars)
    rgb = color.shade(clip.wheel(), hue, sat, 0.4 + 0.6 * depth) * 255.0

    # Each star runs along a track at least as long as the frame is wide, then
    # starts over. In a loop the track is as long as the star travels in a whole
    # number of runs, so its speed stays as drawn.
    margin = 4.0 + 4.0 * scale
    width = clip.width + 2 * margin
    track = np.full(stars, width)
    if clip.loop:
        travel = pace * clip.seconds
        track = travel / np.maximum(1, np.floor(travel / width))
    # A slow star's track is shorter than the frame: it fades out and in again.
    short = track < width
    left = np.where(short, rng.uniform(-margin, clip.width, size=stars), -margin)

    for p in clip.positions():
        run = (start - p * clip.seconds * pace / track) % 1.0
        x = left + run * track
        x = np.where(short, (x + margin) % width - margin, x)
        glow = np.where(short, np.clip(np.minimum(run, 1.0 - run) * 6.0, 0.0, 1.0), 1.0)
        frame = np.zeros((clip.height, clip.width, 3), dtype=np.uint8)
        for i in np.flatnonzero((x < clip.width + margin) & (glow > 0)):
            splat(frame, x[i], y[i], size[i], rgb[i] * glow[i])
        yield frame


def splat(frame, x, y, radius, rgb):
    """A small round dot at a sub-pixel position, so slow stars don't jerk."""
    reach = int(radius + 2)
    r0, r1 = max(0, int(y) - reach), min(frame.shape[0], int(y) + reach + 1)
    c0, c1 = max(0, int(x) - reach), min(frame.shape[1], int(x) + reach + 1)
    if r0 >= r1 or c0 >= c1:
        return
    dy = np.arange(r0, r1)[:, None] - y
    dx = np.arange(c0, c1)[None, :] - x
    cover = np.clip(radius + 0.5 - np.sqrt(dx * dx + dy * dy), 0.0, 1.0)
    spot = frame[r0:r1, c0:c1]
    np.maximum(spot, (cover[..., None] * rgb).astype(np.uint8), out=spot)


def run(filename, minutes, seconds, width, height, fps, dup, n_stars, **extra):
    return run_script("starfield", frames, filename, minutes, seconds, width, height, fps, dup,
                      stars=n_stars, **extra)


def questions():
    return window.common_questions("starfield") + [ask_int("Number of stars [500]: ", 500, 1)]


def ui():
    return window.generator_window("Starfield", window.common_fields("starfield") + [("# Stars", 500, int)], run)


if __name__ == "__main__":
    window.main(run, questions, ui)
