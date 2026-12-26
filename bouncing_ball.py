#!/usr/bin/env python3
"""
Bouncing ball generator.

Features:
- Single ball with random initial color that changes on each bounce.
- Simple physics with elastic wall bounces.
- Asks for duration, resolution, FPS, ball radius, speed, and frame-duplication factor to reduce CPU.
- Streams raw frames to ffmpeg (H.264 MP4).

Opens a window, or asks questions with --cli.
"""

import math

import numpy as np

from medialib import color, window
from medialib.clip import Clip
from medialib.prompts import ask_float, ask_int
from medialib.render import run_script

SUMMARY = "One ball that changes color at every bounce"
OPTIONS = {
    "radius": (int, 40, "ball radius in px"),
    "speed": (float, 450.0, "speed in px per second"),
}


def random_color(rng: np.random.Generator, clip: Clip) -> np.ndarray:
    if clip.palette is None:
        return rng.integers(60, 256, size=3).astype(np.float32)
    return color.look_up(clip.wheel(), rng.random()) * 255.0


def frames(clip: Clip, radius: int = 40, speed: float = 450.0):
    if radius < 1:
        raise ValueError("The radius must be at least 1.")
    room = clip.width - 2 * radius, clip.height - 2 * radius
    if min(room) < 1:
        raise ValueError(f"A ball of radius {radius} does not fit in {clip.width}x{clip.height}.")
    rng = clip.rng()
    start = rng.random(size=2) * 2.0
    angle = rng.uniform(0, 2 * math.pi)
    # Between two walls a ball repeats itself after going there and back. Counting
    # in those trips needs no step by step physics, and a loop is a whole number.
    trips = [clip.cycles(v * speed / (2 * side)) * 2.0 for v, side in zip((math.cos(angle), math.sin(angle)), room)]
    colors = {}

    for p in clip.positions():
        where = [s + n * p for s, n in zip(start, trips)]
        x, y = (radius + side * (1.0 - abs(w % 2.0 - 1.0)) for w, side in zip(where, room))
        walls = tuple(math.floor(w) - math.floor(s) for w, s in zip(where, start))
        if clip.loop:  # the last stretch before the start has the starting color
            walls = tuple(w % max(1, round(abs(n))) for w, n in zip(walls, trips))
        if walls not in colors:
            # Its own seed per bounce, so skipped frames don't change the colors.
            colors[walls] = random_color(np.random.default_rng([clip.seed, *(w % 2**32 for w in walls)]), clip)
        frame = np.zeros((clip.height, clip.width, 3), dtype=np.uint8)
        draw_ball(frame, x, y, radius, colors[walls])
        yield frame


def draw_ball(frame, x, y, radius, rgb):
    r0, r1 = max(0, int(y - radius) - 1), min(frame.shape[0], int(y + radius) + 3)
    c0, c1 = max(0, int(x - radius) - 1), min(frame.shape[1], int(x + radius) + 3)
    dy = np.arange(r0, r1, dtype=np.float32)[:, None] + 0.5 - y
    dx = np.arange(c0, c1, dtype=np.float32)[None, :] + 0.5 - x
    cover = np.clip(radius + 0.5 - np.sqrt(dx * dx + dy * dy), 0.0, 1.0)
    frame[r0:r1, c0:c1] = (cover[..., None] * rgb).astype(np.uint8)


def run(filename, minutes, seconds, width, height, fps, dup, radius, speed, **extra):
    return run_script("bouncing-ball", frames, filename, minutes, seconds, width, height, fps, dup,
                      radius=radius, speed=speed, **extra)


def questions():
    return window.common_questions("bouncing_ball") + [
        ask_int("Ball radius px [40]: ", 40, 2),
        ask_float("Speed px/sec [450]: ", 450.0, 1.0),
    ]


def ui():
    fields = window.common_fields("bouncing_ball") + [("Radius", 40, int), ("Speed px/s", 450, float)]
    return window.generator_window("Bouncing Ball", fields, run)


if __name__ == "__main__":
    window.main(run, questions, ui)
