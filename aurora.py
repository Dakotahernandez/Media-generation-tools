#!/usr/bin/env python3
"""
Aurora generator: curtains of light over a night sky.

Each curtain hangs from a slowly bending line, with a sharp lower edge, a long
fade upward and thin rays that wander along it.

Opens a window, or asks questions with --cli.
"""

import math

import numpy as np

from medialib import color, window
from medialib.clip import Clip
from medialib.render import run_script

SUMMARY = "Northern lights over a night sky with stars"
OPTIONS = {
    "curtains": (int, 3, "number of curtains"),
    "speed": (float, 1.0, "speed, 1 is normal"),
}

SKY_TOP = np.array([0.010, 0.016, 0.050], dtype=np.float32)
SKY_LOW = np.array([0.020, 0.060, 0.110], dtype=np.float32)


def frames(clip: Clip, curtains: int = 3, speed: float = 1.0):
    if not 1 <= curtains <= 8:
        raise ValueError("Use 1 to 8 curtains.")
    rng = clip.rng()
    width, height = clip.shrunk(2)
    aspect = clip.width / clip.height
    x = np.linspace(0.0, max(aspect, 0.8), width, dtype=np.float32)
    y = np.linspace(0.0, 1.0, height, dtype=np.float32)[:, None]
    wheel = color.wheel(clip.palette or "northern")
    sky = SKY_TOP + (SKY_LOW - SKY_TOP) * y[..., None] ** 1.5
    sky = np.broadcast_to(sky, (height, width, 3)).copy()
    add_stars(sky, rng, int(160 * max(1.0, aspect)))

    made = [Curtain(clip, rng, i, curtains, speed) for i in range(curtains)]
    for p in clip.positions():
        frame = sky.copy()
        for curtain in made:
            curtain.add_to(frame, x, y, wheel, p)
        # Bright spots roll off instead of clipping to flat color.
        yield color.to_uint16(1.0 - np.exp(-1.5 * frame))


class Curtain:
    def __init__(self, clip, rng, index, count, speed):
        self.base = 0.86 - 0.42 * (index + 0.5) / count + rng.uniform(-0.03, 0.03)
        self.height = rng.uniform(0.20, 0.32)
        self.power = rng.uniform(0.75, 1.1) * (1.0 - 0.35 * index / count)
        self.hue = rng.uniform(0.28, 0.42) if clip.palette is None else rng.random()

        def waves(low, high, count, amount, rate):
            return [
                (rng.uniform(low, high), rng.uniform(0, 2 * math.pi), amount * rng.uniform(0.5, 1.0),
                 clip.cycles(rng.uniform(0.5, 1.0) * rate * speed * rng.choice([-1, 1])))
                for _ in range(count)
            ]

        self.bend = waves(1.0, 5.0, 4, 0.055, 0.06)
        self.rays = waves(18.0, 90.0, 9, 1.0, 0.16)
        self.glow = waves(1.5, 6.0, 4, 1.0, 0.09)

    def add_to(self, frame, x, y, wheel, p):
        a = 2 * math.pi * p

        def total(waves, at):
            return sum(amount * np.sin(k * at + phase + a * n) for k, phase, amount, n in waves)

        line = self.base + total(self.bend, x)
        # Bending the ray positions bunches them up where the curtain folds.
        rays = total(self.rays, x + 0.6 * (line - self.base))
        rays = 0.45 + 0.55 / (1.0 + np.exp(-0.9 * rays))
        glow = 0.25 + 0.75 / (1.0 + np.exp(-1.3 * total(self.glow, x)))
        reach = self.height * (0.55 + 0.9 * rays * glow)
        up = (line - y) / reach  # 0 at the lower edge, growing upward
        light = np.exp(-1.9 * np.maximum(up, 0.0)) / (1.0 + np.exp(np.minimum(-up * 34.0, 40.0)))
        light *= (self.power * glow * rays)
        tone = color.look_up(wheel, self.hue + np.clip(up, 0.0, 1.6) * 0.23)
        frame += light[..., None] * tone


def add_stars(sky, rng, count):
    height, width = sky.shape[:2]
    rows = (rng.random(count) ** 1.3 * height).astype(int)
    cols = rng.integers(0, width, size=count)
    for r, c, power in zip(rows, cols, rng.uniform(0.05, 0.5, size=count) ** 1.5):
        sky[r, c] += power
        sky[r, (c + 1) % width] += power * 0.3
        sky[(r + 1) % height, c] += power * 0.3


def run(filename, minutes, seconds, width, height, fps, dup, **extra):
    return run_script("aurora", frames, filename, minutes, seconds, width, height, fps, dup, **extra)


def questions():
    return window.common_questions("aurora")


def ui():
    return window.generator_window("Aurora", window.common_fields("aurora"), run)


if __name__ == "__main__":
    window.main(run, questions, ui)
