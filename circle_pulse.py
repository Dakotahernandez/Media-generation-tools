#!/usr/bin/env python3
"""
Generate a "black hole" vortex video: swirling inward motion that pulls in
continuously changing colors. Uses a procedural shader per frame, and can
duplicate frames to keep CPU load manageable.

Asks for (window, or terminal with --cli):
- Output filename
- Length (minutes + seconds)
- Resolution (up to 4K, any orientation)
- FPS
- Duplicate factor (how many times to repeat each computed frame)

Requires: Python 3, numpy, ffmpeg on PATH.
"""

import math

import numpy as np

from medialib import color, window
from medialib.clip import Clip
from medialib.render import run_script

SUMMARY = "A color wheel that turns while rings of light pulse outward"
OPTIONS = {"speed": (float, 1.0, "speed, 1 is normal")}

STEPS = 4096


def frames(clip: Clip, speed: float = 1.0):
    x, y = clip.grid(clip.width, clip.height)
    r = np.sqrt(x * x + y * y)
    # Brightness and saturation depend on the distance alone, so they are worked
    # out once per distance and looked up per pixel.
    far = float(r.max())
    ring = (r * ((STEPS - 1) / far)).astype(np.intp)
    dist = np.linspace(0.0, far, STEPS, dtype=np.float32)
    turn = (np.arctan2(y, x) / (2 * math.pi)).astype(np.float32)
    twist = -2.5 / (1.5 + dist) / (2 * math.pi)
    start = clip.rng().random() if clip.palette else 0.0
    wheel = clip.wheel()

    hue_cycles = clip.cycles(0.036 * speed)
    pulses = clip.cycles(1.0 * speed)
    breaths = clip.cycles(0.05 * speed)
    wobbles = clip.cycles(0.027 * speed, least=0)
    sat_waves = clip.cycles(0.053 * speed, least=0)

    for p in clip.positions():
        a = 2 * math.pi * p
        # Zooms in and back out. It used to zoom in for good, which left a flat
        # wash of color after about a minute.
        near = dist * math.exp(-0.5 * (1.0 - math.cos(a * breaths)))
        hue = start + hue_cycles * p + twist + 0.03 * np.sin(5 * near + a * wobbles)
        sat = np.clip(0.7 + 0.3 * np.sin(3 * dist + a * sat_waves), 0.0, 1.0)
        val = np.exp(-2.5 * near) * (0.85 + 0.15 * np.sin(a * pulses - 6 * dist))
        yield color.to_uint8(color.shade(wheel, turn + hue.take(ring), sat.take(ring), val.take(ring)))


def run(filename, minutes, seconds, width, height, fps, dup_factor, **extra):
    return run_script("circle-pulse", frames, filename, minutes, seconds, width, height, fps, dup_factor, **extra)


def questions():
    return window.common_questions("circle_pulse", 3)


def ui():
    return window.generator_window("Circle Pulse", window.common_fields("circle_pulse", 3), run)


if __name__ == "__main__":
    window.main(run, questions, ui)
