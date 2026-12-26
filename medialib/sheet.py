"""Contact sheets: one row of frames per video."""

from __future__ import annotations

import os

import numpy as np

from .ffmpeg import drawtext, make_parent, probe, run

GAP = 6
LABEL = 22
BACKGROUND = 24


def grab(path: str, at: float, width: int, height: int) -> np.ndarray:
    done = run(
        ["ffmpeg", "-v", "error", "-ss", f"{at:.3f}", "-i", path, "-frames:v", "1",
         "-vf", f"scale={width}:{height}:flags=area", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
    )
    if len(done.stdout) != width * height * 3:
        raise RuntimeError(f"Could not read a frame of {path} at {at:.2f} s.")
    return np.frombuffer(done.stdout, dtype=np.uint8).reshape(height, width, 3)


def make(videos: list[str], output: str, columns: int = 4, width: int = 320, labels: bool = True) -> str:
    if columns < 1 or width < 16:
        raise ValueError("Use at least 1 column and frames at least 16 px wide.")
    if not output.lower().endswith((".png", ".jpg", ".jpeg")):
        raise ValueError("The contact sheet must be a .png or .jpg file.")
    rows, texts, top = [], [], GAP
    across = columns * width + (columns + 1) * GAP
    for path in videos:
        info = probe(path)
        height = max(2, round(width * info["height"] / info["width"]))
        row = np.full((height + GAP, across, 3), BACKGROUND, dtype=np.uint8)
        for c in range(columns):
            # Evenly spaced from the first frame, and never at the very end.
            left = GAP + c * (width + GAP)
            row[:height, left : left + width] = grab(path, info["duration"] * c / columns, width, height)
        if labels:
            texts.append((os.path.basename(path), top))
            rows.append(np.full((LABEL, across, 3), BACKGROUND, dtype=np.uint8))
            top += LABEL
        rows.append(row)
        top += height + GAP
    picture = np.concatenate([np.full((GAP, across, 3), BACKGROUND, dtype=np.uint8), *rows])

    make_parent(output)
    filters = [drawtext(text, str(GAP), str(y), 14, "white") for text, y in texts]
    cmd = ["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24"]
    cmd += ["-s", f"{picture.shape[1]}x{picture.shape[0]}", "-i", "-"]
    if filters:
        cmd += ["-vf", ",".join(filters)]
    if not output.lower().endswith(".png"):
        cmd += ["-q:v", "3", "-pix_fmt", "yuvj420p"]
    run(cmd + ["-frames:v", "1", "-update", "1", output], picture.tobytes())
    return output
