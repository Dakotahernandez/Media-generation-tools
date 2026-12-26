#!/usr/bin/env python3
"""
Topographic lines generator: the contour lines of hills that slowly change shape.

Opens a window, or asks questions with --cli.
"""

import math

import numpy as np

from medialib import color, window
from medialib.clip import Clip
from medialib.prompts import ask_int
from medialib.render import run_script

SUMMARY = "Contour lines of slowly changing hills, like a moving map"
OPTIONS = {
    "levels": (int, 14, "number of contour steps"),
    "speed": (float, 1.0, "speed, 1 is normal"),
}

BACKGROUND = np.array([0.030, 0.038, 0.060], dtype=np.float32)


def frames(clip: Clip, levels: int = 14, speed: float = 1.0):
    if not 2 <= levels <= 100:
        raise ValueError("Use 2 to 100 levels.")
    rng = clip.rng()
    x, y = clip.grid(clip.width, clip.height)
    # One extra pixel all around, to measure slopes right up to the edge.
    x, y = (np.concatenate([[2 * v[0] - v[1]], v, [2 * v[-1] - v[-2]]]) for v in (x[0], y[:, 0]))
    if clip.height > clip.width:
        x, y = x * clip.height / clip.width, y * clip.height / clip.width
    line_width = max(1.0, 1.7 * min(clip.width, clip.height) / 1080)

    # The land is a sum of waves sin(kx*x + ky*y + phase). Each one splits into
    # products of a row and a column, so the whole sum is one matrix product.
    count = 14
    angle = rng.uniform(0, 2 * math.pi, size=count)
    k = np.linspace(1.1, 5.2, count) * rng.uniform(0.9, 1.1, size=count)
    height = 1.0 / k**1.15
    height /= np.sqrt((height**2).sum() / 2)
    kx, ky = k * np.cos(angle), k * np.sin(angle)
    phase = rng.uniform(0, 2 * math.pi, size=count)
    cycles = np.array([clip.cycles(v) for v in rng.uniform(0.02, 0.055, size=count) * rng.choice([-1, 1], size=count) * speed])
    rows = np.concatenate([np.cos(ky[:, None] * y), np.sin(ky[:, None] * y)]).T.astype(np.float32)

    start = rng.random()
    # A color per height, with a step at every contour so the land looks layered.
    heights = np.linspace(-0.5, 1.5, 4096)
    step = np.floor(heights * levels) / levels
    spread, sat = (0.30, 0.75) if clip.palette is None else (0.9, 0.95)
    tint = color.brighten(color.shade(clip.wheel(), start + spread * step, np.float32(sat), np.float32(1.0)))
    lift = np.clip(step, 0.0, 1.0)[:, None].astype(np.float32)
    fill = (BACKGROUND + tint * (0.03 + 0.13 * lift)) * 255.0
    ink = tint * (0.5 + 0.5 * lift) * 255.0
    flat = np.clip(fill, 0, 255).astype(np.uint8)
    thickest = line_width * 1.05 + 0.5

    for p in clip.positions():
        turn = kx[:, None] * x + (phase + 2 * math.pi * cycles * p)[:, None]
        columns = np.concatenate([np.sin(turn) * height[:, None], np.cos(turn) * height[:, None]]).astype(np.float32)
        land = rows @ columns
        land *= 0.21 * levels
        land += 0.5 * levels
        inside = land[1:-1, 1:-1]
        place = np.clip(inside * (2048 / levels) + 1024, 0, 4095).astype(np.intp)
        frame = flat.take(place, axis=0)

        # Only pixels near a contour need the line drawing below. The others are
        # further off than the steepest slope can cover.
        off = np.abs(inside - np.rint(inside))
        steepest = np.abs(np.diff(land[::8], axis=1)).max() + np.abs(np.diff(land[:, ::8], axis=0)).max()
        at = np.flatnonzero(off < steepest * 1.1 * thickest)
        stride = land.shape[1]
        here = at + 2 * (at // clip.width) + stride + 1  # the same pixel in `land`
        level = land.ravel()
        across = level.take(here + 1) - level.take(here - 1)
        down = level.take(here + stride) - level.take(here - stride)
        slope = np.sqrt(across * across + down * down) * 0.5
        away = off.take(at) / np.maximum(slope, 1e-6)  # pixels to the line
        main_line = np.rint(level.take(here)).astype(np.int32) % 5 == 0
        cover = np.clip(line_width * (0.5 + 0.55 * main_line) + 0.5 - away, 0.0, 1.0) * (0.62 + 0.38 * main_line)
        drawn = cover > 0
        cover, tone, at = cover[drawn, None], place.take(at[drawn]), at[drawn]
        under = fill[tone]
        frame.reshape(-1, 3)[at] = np.clip(under + cover * (ink[tone] - under), 0, 255).astype(np.uint8)
        yield frame


def run(filename, minutes, seconds, width, height, fps, dup, levels=14, **extra):
    return run_script("topo-lines", frames, filename, minutes, seconds, width, height, fps, dup,
                      levels=levels, **extra)


def questions():
    return window.common_questions("topo_lines") + [ask_int("Contour steps [14]: ", 14, 2)]


def ui():
    return window.generator_window("Topographic Lines", window.common_fields("topo_lines") + [("Contour steps", 14, int)], run)


if __name__ == "__main__":
    window.main(run, questions, ui)
