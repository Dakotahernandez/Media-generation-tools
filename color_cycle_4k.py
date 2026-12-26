#!/usr/bin/env python3
"""
Generate a solid-color cycling test video.

Opens a window, or asks on the terminal with --cli:
- Output filename
- Length (minutes + seconds)
- Resolution dropdown (common presets or custom width/height)

Requires: Python 3, numpy, ffmpeg on PATH.
"""

import numpy as np

from medialib import color, window
from medialib.clip import Clip
from medialib.render import run_script

SUMMARY = "The whole frame in one color that runs through the wheel (a test pattern)"
OPTIONS = {"rate": (float, 1.0, "times around the color wheel per second")}


def frames(clip: Clip, rate: float = 1.0):
    start = clip.rng().random() if clip.palette else 0.0
    cycles = clip.cycles(rate) + 1.0
    for p in clip.positions():
        rgb = color.look_up(clip.wheel(), start + cycles * p)
        yield color.to_uint8(np.broadcast_to(rgb, (2, 2, 3)))  # ffmpeg fills the frame


def run(filename, minutes, seconds, width, height, fps=30, dup=1, **extra):
    return run_script("color-cycle", frames, filename, minutes, seconds, width, height, fps, dup, **extra)


def questions():
    return window.common_questions("color_cycle_4k")


def ui():
    return window.preset_window("Color Cycle Video Generator", "color_cycle_4k", "4K UHD (3840x2160)", run, ask_fps=False)


if __name__ == "__main__":
    window.main(run, questions, ui)
