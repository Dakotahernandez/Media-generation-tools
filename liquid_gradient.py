#!/usr/bin/env python3
"""
Liquid gradient generator: slow folds of color, like ink or silk.

A smooth wave bends the coordinates of the next one, four times over. The result
picks a color from the palette and a soft highlight along the folds.

Opens a window, or asks questions with --cli.
"""

import math

import numpy as np

from medialib import color, window
from medialib.clip import Clip
from medialib.render import run_script

SUMMARY = "Slow silky folds of color"
OPTIONS = {
    "speed": (float, 1.0, "speed, 1 is normal"),
    "zoom": (float, 1.0, "above 1 for bigger folds, below 1 for more of them"),
}


def frames(clip: Clip, speed: float = 1.0, zoom: float = 1.0):
    if zoom <= 0:
        raise ValueError("The zoom must be above 0.")
    rng = clip.rng()
    width, height = clip.shrunk(3)
    x, y = clip.grid(width, height)
    fit = min(1.0, clip.width / clip.height)  # keep the folds the same size on upright frames
    angle = rng.uniform(0, 2 * math.pi)
    size = 1.15 / zoom / fit
    x0 = (x * math.cos(angle) - y * math.sin(angle)) * size + rng.uniform(-9, 9)
    y0 = (x * math.sin(angle) + y * math.cos(angle)) * size + rng.uniform(-9, 9)
    wheel = clip.wheel()
    start = rng.random()
    folds = []
    for i in range(1, 5):
        rates = rng.uniform(0.04, 0.09, size=2) * rng.choice([-1, 1], size=2) * speed
        folds.append((0.85 / i, 1.0 + 0.62 * i, rng.uniform(0, 2 * math.pi, size=2), [clip.cycles(v) for v in rates]))
    spread = 0.42 if clip.palette else 0.17
    hue_cycles = clip.cycles(0.02 * speed, least=0)

    for p in clip.positions():
        a = 2 * math.pi * p
        u, v = x0, y0
        for amount, frequency, phase, cycles in folds:
            u = u + amount * np.sin(frequency * v + phase[0] + a * cycles[0])
            v = v + amount * np.sin(frequency * u + phase[1] + a * cycles[1])
        tone = np.sin(u * 0.9) * np.cos(v * 0.7)
        sheen = 0.5 + 0.5 * np.sin(1.6 * u - 1.1 * v)
        light = 0.62 + 0.38 * sheen
        sat = 1.0 if clip.palette else 0.86 - 0.3 * sheen**3
        rgb = color.shade(wheel, start + hue_cycles * p + spread * tone, sat, light)
        yield color.to_uint16(rgb)


def run(filename, minutes, seconds, width, height, fps, dup, **extra):
    return run_script("liquid-gradient", frames, filename, minutes, seconds, width, height, fps, dup, **extra)


def questions():
    return window.common_questions("liquid_gradient")


def ui():
    return window.generator_window("Liquid Gradient", window.common_fields("liquid_gradient"), run)


if __name__ == "__main__":
    window.main(run, questions, ui)
