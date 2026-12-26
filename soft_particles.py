#!/usr/bin/env python3
"""
Soft particles generator: out of focus lights floating upward.

Opens a window, or asks questions with --cli.
"""

import math

import numpy as np

from medialib import color, window
from medialib.clip import Clip
from medialib.prompts import ask_int
from medialib.render import run_script

SUMMARY = "Out of focus lights floating upward"
OPTIONS = {
    "count": (int, 70, "number of lights"),
    "speed": (float, 1.0, "speed, 1 is normal"),
}


def frames(clip: Clip, count: int = 70, speed: float = 1.0):
    if count < 1:
        raise ValueError("There must be at least one light.")
    rng = clip.rng()
    width, height = clip.shrunk(2)
    short = min(width, height)
    wheel = clip.wheel()
    base_hue = rng.random()

    # Many small lights and a few big ones. Big ones are nearer: faster, fainter.
    near = rng.random(count) ** 2.2
    radius = (0.012 + 0.105 * near) * short
    power = (0.75 - 0.5 * near) * rng.uniform(0.6, 1.0, size=count)
    blur = np.maximum(1.5, radius * rng.uniform(0.12, 0.45, size=count))
    sat = 0.72 if clip.palette is None else 0.95
    hue = base_hue + (rng.uniform(-0.09, 0.09, size=count) if clip.palette is None else rng.random(count))
    rgb = color.brighten(color.shade(wheel, hue, np.full(count, sat), np.ones(count))) * power[:, None]
    lane = rng.random(count) * width
    start = rng.random(count)
    sway = rng.uniform(0.01, 0.05, size=count) * short
    phase = rng.random(count)
    climbs = np.array([clip.cycles(v) for v in (0.018 + 0.05 * near) * rng.uniform(0.8, 1.2, size=count) * speed])
    sways = np.array([clip.cycles(v) for v in rng.uniform(0.04, 0.10, size=count) * speed])
    blinks = np.array([clip.cycles(v) for v in rng.uniform(0.06, 0.16, size=count) * speed])
    backdrop = make_backdrop(width, height, wheel, base_hue)

    for p in clip.positions():
        frame = backdrop.copy()
        life = (start + climbs * p) % 1.0
        y = height + radius + blur - life * (height + 2 * (radius + blur))
        x = lane + sway * np.sin(2 * math.pi * (phase + sways * p))
        # Fading at both ends hides the restart on clips too short for a full climb.
        glow = np.clip(np.minimum(life, 1.0 - life) * 7.0, 0.0, 1.0)
        glow *= 0.7 + 0.3 * np.sin(2 * math.pi * (phase * 7 + blinks * p))
        for i in range(count):
            add_light(frame, x[i], y[i], radius[i], blur[i], rgb[i] * glow[i])
        yield color.to_uint16(1.0 - np.exp(-1.35 * frame))


def make_backdrop(width, height, wheel, hue):
    y = np.linspace(0.0, 1.0, height, dtype=np.float32)[:, None]
    x = np.linspace(-1.0, 1.0, width, dtype=np.float32)[None, :]
    light = 0.035 + 0.13 * np.exp(-((y - 1.05) ** 2) * 2.2 - (x * 0.8) ** 2)
    return color.shade(wheel, hue + 0.05 * (1.0 - y), np.float32(0.8), light)


def add_light(frame, x, y, radius, blur, rgb):
    """A disc with a soft edge and a slightly brighter rim, like a lens makes."""
    reach = radius + blur + 1
    r0, r1 = max(0, int(y - reach)), min(frame.shape[0], int(y + reach) + 2)
    c0, c1 = max(0, int(x - reach)), min(frame.shape[1], int(x + reach) + 2)
    if r0 >= r1 or c0 >= c1:
        return
    dy = np.arange(r0, r1, dtype=np.float32)[:, None] - y
    dx = np.arange(c0, c1, dtype=np.float32)[None, :] - x
    d = np.sqrt(dx * dx + dy * dy)
    edge = np.clip((radius + blur - d) / (2 * blur), 0.0, 1.0)
    cover = edge * edge * (3.0 - 2.0 * edge)
    cover *= 0.72 + 0.28 * np.minimum(d / radius, 1.0) ** 4
    frame[r0:r1, c0:c1] += cover[..., None] * rgb.astype(np.float32)


def run(filename, minutes, seconds, width, height, fps, dup, count=70, **extra):
    return run_script("soft-particles", frames, filename, minutes, seconds, width, height, fps, dup,
                      count=count, **extra)


def questions():
    return window.common_questions("soft_particles") + [ask_int("Number of lights [70]: ", 70, 1)]


def ui():
    return window.generator_window("Soft Particles", window.common_fields("soft_particles") + [("# Lights", 70, int)], run)


if __name__ == "__main__":
    window.main(run, questions, ui)
