#!/usr/bin/env python3
"""
Generate gradient-based color-cycling test videos.

Behavior:
- Uses multiple moving sine-wave gradients with random colors/directions.
- Waves overlap additively each frame (uint8 wrap for bright, fast motion).

Opens a window with filename, length (minutes/seconds), resolution dropdown
(with custom), and FPS, or asks on the terminal with --cli.

Requires: Python 3, numpy, ffmpeg on PATH.
"""

import math

import numpy as np

from medialib import color, window
from medialib.clip import Clip
from medialib.render import run_script

SUMMARY = "Fast, bright bands with hard color edges (a test pattern, it flickers)"
OPTIONS = {
    "waves": (int, 3, "number of gradients, 1 to 4"),
    "speed": (float, 1.0, "speed, 1 is normal"),
}

STEPS = 2048
SCALE = 64  # table values are colors times this, so four waves fit in 16 bits


def frames(clip: Clip, waves: int = 3, speed: float = 1.0):
    if not 1 <= waves <= 4:
        raise ValueError("Use 1 to 4 waves.")
    rng = clip.rng()
    x, y = clip.grid(clip.width, clip.height, square=False)
    wheel = clip.wheel()
    sine = (np.sin(2 * math.pi * np.arange(STEPS) / STEPS) + 1.0) * 0.5

    made = []
    for _ in range(waves):
        angle = rng.uniform(0.0, 2 * math.pi)
        spatial_cycles = rng.uniform(1.0, 6.0)  # cycles across the frame
        temp_freq = rng.uniform(0.8, 4.0)  # Hz
        phase = rng.random()
        hue0 = rng.random()
        hue_speed = rng.uniform(0.05, 0.35)  # hue cycles per second
        amp_scale = rng.uniform(0.5, 1.0)
        dot = (x * math.cos(angle) + y * math.sin(angle)) * 0.5 * spatial_cycles + phase
        place = ((dot % 1.0) * STEPS).astype(np.intp) % STEPS
        made.append((place, clip.cycles(temp_freq * speed), hue0, clip.cycles(hue_speed * speed), amp_scale))

    for p in clip.positions():
        total = np.zeros((clip.height, clip.width, 3), dtype=np.uint16)
        for place, cycles, hue0, hue_cycles, amp_scale in made:
            rgb = color.look_up(wheel, hue0 + hue_cycles * p) * 255.0 * amp_scale
            table = (sine[:, None] * rgb * SCALE).astype(np.uint16)
            shift = int(round((cycles * p % 1.0) * STEPS))
            total += np.roll(table, -shift, axis=0).take(place, axis=0)
        total //= SCALE
        yield total.astype(np.uint8)  # wraps past 255 on purpose


def run(filename, minutes, seconds, width, height, fps, dup=1, **extra):
    return run_script("gradient-cycle", frames, filename, minutes, seconds, width, height, fps, dup, **extra)


def questions():
    return window.common_questions("gradient_cycle")


def ui():
    return window.preset_window("Gradient Cycle Video Generator", "gradient_cycle", "1080p (1920x1080)", run)


if __name__ == "__main__":
    window.main(run, questions, ui)
