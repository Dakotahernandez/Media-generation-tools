"""Colour wheels and palettes."""

from __future__ import annotations

from functools import lru_cache

import numpy as np

STEPS = 1024

# Each palette runs through its colours and back to the first one, so it can
# stand in for the hue wheel in any generator.
PALETTES = {
    "ocean": ["#031d44", "#04618a", "#12a5b0", "#9be8d8", "#1d7fb8"],
    "sunset": ["#2b1055", "#a4286a", "#f2545b", "#ffb35c", "#7b2d8b"],
    "forest": ["#0b2b26", "#1f6f54", "#8bb174", "#e3d99b", "#2f7d5b"],
    "ember": ["#1a0a0a", "#7a1712", "#e2491b", "#ffc04a", "#a32714"],
    "candy": ["#ff7ab6", "#ffc2d9", "#a48bff", "#6fd3ff", "#ff9ecb"],
    "northern": ["#0a1a3f", "#0f8f7a", "#5cf2a5", "#7a5cff", "#20356f"],
    "mono": ["#111418", "#59616b", "#eef1f4", "#8b949e"],
}


def check_palette(name: str | None) -> None:
    if name is not None and name not in PALETTES:
        raise ValueError(f"Unknown palette '{name}'. Choose from: {', '.join(PALETTES)}.")


def hex_to_rgb(text: str) -> tuple[float, float, float]:
    return tuple(int(text[i : i + 2], 16) / 255.0 for i in (1, 3, 5))


@lru_cache(maxsize=None)
def wheel(palette: str | None = None) -> np.ndarray:
    """A (STEPS, 3) table of colours from 0 to 1 that joins up end to end.

    With no palette it is the plain hue wheel.
    """
    check_palette(palette)
    pos = np.arange(STEPS) / STEPS
    if palette is None:
        k = (np.array([5.0, 3.0, 1.0]) + pos[:, None] * 6.0) % 6.0
        table = 1.0 - np.clip(np.minimum(k, 4.0 - k), 0.0, 1.0)
    else:
        stops = np.array([hex_to_rgb(c) for c in PALETTES[palette]]) ** 2.2
        stops = np.vstack([stops, stops[:1]])
        at = np.linspace(0.0, 1.0, len(stops))
        table = np.stack([np.interp(pos, at, stops[:, c]) for c in range(3)], axis=-1) ** (1 / 2.2)
    table = table.astype(np.float32)
    table.setflags(write=False)
    return table


def look_up(table: np.ndarray, position: np.ndarray) -> np.ndarray:
    """Colours at `position`, where every whole number is the start of the wheel again."""
    index = (np.asarray(position) * STEPS).astype(np.int32) & (STEPS - 1)
    return table.take(index, axis=0)


def shade(table: np.ndarray, hue, sat, val) -> np.ndarray:
    """HSV to RGB (0 to 1) with `table` as the hue wheel."""
    hue, sat, val = np.broadcast_arrays(hue, sat, val)
    rgb = look_up(table, hue)
    rgb -= 1.0
    rgb *= sat[..., None]
    rgb += 1.0
    rgb *= val[..., None]
    return rgb


def brighten(rgb: np.ndarray, least: float = 0.75) -> np.ndarray:
    """Scale up dark colors, so thin lines and small lights show in any palette."""
    top = rgb.max(axis=-1, keepdims=True)
    return rgb * (np.maximum(top, least) / np.maximum(top, 1e-3))


def to_uint8(rgb: np.ndarray) -> np.ndarray:
    return np.clip(rgb * 255.0, 0, 255).astype(np.uint8)


def to_uint16(rgb: np.ndarray) -> np.ndarray:
    """For soft gradients: ffmpeg dithers 16 bits down to 8, which avoids banding."""
    return np.clip(rgb * 65535.0, 0, 65535).astype(np.uint16)
