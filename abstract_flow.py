#!/usr/bin/env python3
"""
Abstract flow generator: layered evolving waves for a painterly look.

Features:
- Three layered waves with different scales/speeds.
- HSV-based coloring with random palette drift.
- Optional frame duplication to reduce CPU cost.
- GUI with Tkinter; CLI fallback via --cli.
"""

import math

import numpy as np

from medialib import color, window
from medialib.clip import Clip
from medialib.render import run_script

SUMMARY = "Three layers of soft colored waves crossing each other"
OPTIONS = {"speed": (float, 1.0, "speed, 1 is normal")}

STEPS = 2048


def frames(clip: Clip, speed: float = 1.0):
    rng = clip.rng()
    width, height = clip.shrunk(2)  # soft waves, so half size is enough
    x, y = clip.grid(width, height, square=False)
    wheel = clip.wheel()
    wave = (np.sin(2 * math.pi * np.arange(STEPS) / STEPS).astype(np.float32) + 1.0) * 0.5
    sat, val = 0.6 + 0.4 * wave, 0.35 + 0.65 * wave

    layers = []
    for scale, rate in [(1.4, 0.175), (2.3, 0.3), (3.7, 0.45)]:
        angle = rng.uniform(0, 2 * math.pi)
        phase = (x * math.cos(angle) + y * math.sin(angle)) * scale
        layers.append(
            {
                "place": ((phase % 1.0) * STEPS).astype(np.intp) % STEPS,
                "waves": clip.cycles(rate * speed),
                "hue0": rng.random(),
                "hues": clip.cycles(rng.uniform(0.025, 0.125) * speed),
            }
        )

    for p in clip.positions():
        total = np.zeros((height, width, 3), dtype=np.float32)
        for layer in layers:
            # One color per point of the wave, then looked up per pixel.
            colors = color.shade(wheel, layer["hue0"] + layer["hues"] * p + 0.15 * wave, sat, val)
            shift = int(round((layer["waves"] * p % 1.0) * STEPS))
            total += np.roll(colors, -shift, axis=0).take(layer["place"], axis=0)
        yield color.to_uint16(total / len(layers))


def run(filename, minutes, seconds, width, height, fps, dup, **extra):
    return run_script("abstract-flow", frames, filename, minutes, seconds, width, height, fps, dup, **extra)


def questions():
    return window.common_questions("abstract_flow", 2)


def ui():
    return window.generator_window("Abstract Flow", window.common_fields("abstract_flow", 2), run)


if __name__ == "__main__":
    window.main(run, questions, ui)
