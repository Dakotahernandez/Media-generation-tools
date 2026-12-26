"""What a generator is asked to draw: size, length, seed, palette, loop or not."""

from __future__ import annotations

import math
from dataclasses import dataclass
from fractions import Fraction

import numpy as np

from . import color

MAX_LONG = 3840
MAX_SHORT = 2160


def even_size(width: int, height: int) -> tuple[int, int]:
    """Check a frame size and round odd sides down, because yuv420p needs even ones."""
    if width < 2 or height < 2:
        raise ValueError("Width and height must be at least 2.")
    if max(width, height) > MAX_LONG or min(width, height) > MAX_SHORT:
        raise ValueError(f"Max resolution is {MAX_LONG}x{MAX_SHORT} (or {MAX_SHORT}x{MAX_LONG}).")
    return width - width % 2, height - height % 2


def frame_count(seconds: float, fps: Fraction) -> int:
    if not math.isfinite(seconds) or seconds <= 0:
        raise ValueError("Length must be greater than zero.")
    # Fractions, because in floats 0.1 s at 30 fps comes out as 4 frames.
    return max(1, math.ceil(Fraction(str(seconds)) * fps))


@dataclass(frozen=True)
class Clip:
    width: int
    height: int
    fps: Fraction
    frames: int
    seed: int
    palette: str | None = None
    loop: bool = False
    hold: int = 1  # draw every Nth frame and repeat it, to save CPU

    @classmethod
    def make(cls, width, height, seconds, fps=30, seed=None, palette=None, loop=False, hold=1) -> "Clip":
        width, height = even_size(int(width), int(height))
        try:
            fps = Fraction(str(fps))
        except (ValueError, ZeroDivisionError):
            raise ValueError(f"FPS '{fps}' should be a number such as 30, 23.976 or 30000/1001.") from None
        if fps <= 0:
            raise ValueError("FPS must be positive.")
        if hold < 1:
            raise ValueError("The duplicate factor must be at least 1.")
        if seed is None:
            seed = int(np.random.default_rng().integers(1_000_000))
        if seed < 0:
            raise ValueError("The seed can't be negative.")
        color.check_palette(palette)
        return cls(width, height, fps, frame_count(seconds, fps), seed, palette, loop, hold)

    @property
    def seconds(self) -> float:
        return float(self.frames / self.fps)

    @property
    def drawn(self) -> int:
        """How many different pictures the generator draws."""
        return math.ceil(self.frames / self.hold)

    def positions(self):
        """Position of each drawn frame in the clip, from 0 up to but not including 1."""
        for i in range(self.drawn):
            yield i * self.hold / self.frames

    def cycles(self, rate: float, least: int = 1) -> float:
        """Turn a rate per second into cycles over the whole clip.

        In loop mode that is a whole number, so the motion ends where it began.
        `least` is the smallest number of cycles a loop may round down to.
        """
        n = rate * self.seconds
        if not self.loop or rate == 0:
            return n
        return math.copysign(max(least, round(abs(n))), rate)

    def rng(self) -> np.random.Generator:
        return np.random.default_rng(self.seed)

    def wheel(self) -> np.ndarray:
        return color.wheel(self.palette)

    def shrunk(self, factor: int) -> tuple[int, int]:
        """Width and height for drawing soft pictures small. ffmpeg enlarges them."""
        return max(2, self.width // factor), max(2, self.height // factor)

    def grid(self, width: int, height: int, square: bool = True):
        """x (one row) and y (one column). y runs from -1 to 1.

        With `square` x is stretched by the frame's shape, so circles are round.
        Without it x runs from -1 to 1 too.
        """
        x = np.linspace(-1.0, 1.0, width, dtype=np.float32)[None, :]
        y = np.linspace(-1.0, 1.0, height, dtype=np.float32)[:, None]
        return (x * (self.width / self.height) if square else x), y
