#!/usr/bin/env python3
"""
Black-hole spiral generator.

Visuals:
- A solid black core (event horizon) in the center.
- Colored material spirals inward; near the horizon it winds up tightly,
  loses saturation, and fades to black as it crosses the boundary.
- Uses a procedural shader per frame and optional frame duplication to reduce CPU load.

Asks for (window, or terminal with --cli):
- Output filename
- Length (minutes + seconds)
- Resolution (up to 4K, any orientation)
- FPS
- Frame duplicate factor (repeat each computed frame N times)
- Infalling objects or not

Requires: Python 3, numpy, ffmpeg on PATH.
"""

import math

import numpy as np

from medialib import color, window
from medialib.clip import Clip
from medialib.prompts import ask_bool
from medialib.render import run_script
from starfield import splat

SUMMARY = "Colored arms winding into a black core"
OPTIONS = {
    "speed": (float, 1.0, "speed, 1 is normal"),
    "objects": (int, 0, "number of bright objects falling in"),
}

STEPS = 4096
HORIZON = 0.28


def frames(clip: Clip, speed: float = 1.0, objects: int = 0):
    x, y = clip.grid(clip.width, clip.height)
    # Measured from the short side, so the hole fits an upright frame too.
    fit = max(1.0, clip.height / clip.width)
    r = np.sqrt(x * x + y * y) * fit
    far = float(r.max())
    ring = (r * ((STEPS - 1) / far)).astype(np.intp)
    dist = np.linspace(0.0, far, STEPS, dtype=np.float32)
    turn = (np.arctan2(y, x) / (2 * math.pi)).astype(np.float32)
    rng = clip.rng()
    base = rng.random()
    wheel = clip.wheel()

    # The arms wind up toward the horizon. The winding depends on the distance
    # only and never on time, so it neither tears nor tightens without end.
    gap = np.maximum(dist - HORIZON, 0.0)
    wind = -0.55 * np.log(gap + 0.05)
    sat = 1.0 - np.exp(-gap / 0.08)
    edge = np.clip((dist - HORIZON) / 0.07, 0.0, 1.0)
    val = np.exp(-1.8 * np.maximum(dist - 0.2, 0.0)) * edge * edge * (3.0 - 2.0 * edge)
    hue_cycles = clip.cycles(rng.uniform(0.11, 0.21) * speed)
    arm_cycles = clip.cycles(0.2 * speed)
    wobbles = clip.cycles(0.053 * speed, least=0)

    falling = Falling(clip, rng, objects, speed, fit) if objects > 0 else None

    for p in clip.positions():
        hue = base + wind - hue_cycles * p + 0.04 * np.sin(7 * dist + 2 * math.pi * wobbles * p)
        # Three bright arms on top, turning the same way.
        light = 0.72 + 0.28 * np.sin(2 * math.pi * (3 * turn + (3 * wind - arm_cycles * p).take(ring)))
        light *= val.take(ring)
        frame = color.to_uint8(color.shade(wheel, turn + hue.take(ring), sat.take(ring), light))
        if falling:
            falling.draw(frame, p)
        yield frame


class Falling:
    """Objects that spiral in, fade out at the horizon and start again outside."""

    def __init__(self, clip, rng, count, speed, fit):
        self.clip, self.fit = clip, fit
        self.start = rng.random(size=count)
        self.angle = rng.uniform(-math.pi, math.pi, size=count)
        self.outer = rng.uniform(0.6, 1.1, size=count)
        self.falls = np.array([clip.cycles(rate) for rate in rng.uniform(0.06, 0.16, size=count) * speed])
        self.size = rng.uniform(1.2, 3.0, size=count) * min(clip.width, clip.height) / 1080
        self.rgb = rng.uniform(0.6, 1.0, size=(count, 3)) * 255.0

    def draw(self, frame, p):
        life = (self.start + self.falls * p) % 1.0
        dist = self.outer + (HORIZON - self.outer) * life**1.5
        angle = self.angle + 2.5 * life + 4.0 * life**4
        glow = np.clip(np.minimum(life * 8.0, (1.0 - life) * 5.0), 0.0, 1.0)
        half = self.clip.height / 2 / self.fit
        x = self.clip.width / 2 + dist * np.cos(angle) * half
        y = self.clip.height / 2 + dist * np.sin(angle) * half
        for i in range(len(life)):
            splat(frame, x[i], y[i], self.size[i], self.rgb[i] * glow[i])


def run(filename, minutes, seconds, width, height, fps, dup_factor, add_objects, **extra):
    return run_script("black-hole", frames, filename, minutes, seconds, width, height, fps, dup_factor,
                      objects=40 if add_objects else 0, **extra)


def questions():
    return window.common_questions("spiral_black_hole", 3) + [ask_bool("Add random infalling objects?")]


def ui():
    fields = window.common_fields("spiral_black_hole", 3) + [("Add infalling objects", False, bool)]
    return window.generator_window("Spiral Black Hole", fields, run)


if __name__ == "__main__":
    window.main(run, questions, ui)
