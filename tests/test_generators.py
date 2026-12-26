"""Every generator: size, count, seeds, palettes, and loops that really close."""

import numpy as np
import pytest

import mediagen
from medialib.clip import Clip

NAMES = list(mediagen.GENERATORS)


def clip(seed=7, loop=False, palette=None, size=(160, 90), seconds=4, fps=15, hold=1):
    return Clip.make(*size, seconds, fps, seed, palette, loop, hold)


def draw(name, count=None, **kwargs):
    made = clip(**kwargs)
    pictures = []
    for frame in mediagen.load(name).frames(made):
        # In 0..255, whatever depth the generator works in.
        pictures.append(frame.astype(np.float32) / (257 if frame.dtype == np.uint16 else 1))
        if len(pictures) == count:
            break
    return pictures


def step(a, b):
    return float(np.abs(a - b).mean())


@pytest.mark.parametrize("name", NAMES)
@pytest.mark.parametrize("size", [(160, 90), (90, 160)])
def test_draws_every_frame(name, size):
    frames = draw(name, size=size, seconds=0.5)
    assert len(frames) == 8  # 0.5 s at 15 fps, rounded up
    assert all(f.shape == frames[0].shape and f.shape[2] == 3 for f in frames)
    assert max(f.max() for f in frames) > 40


@pytest.mark.parametrize("name", NAMES)
@pytest.mark.parametrize("palette", [None, "ocean"])
@pytest.mark.parametrize("seconds", [4, 9])
def test_loop_closes(name, palette, seconds):
    frames = draw(name, loop=True, palette=palette, seconds=seconds)
    steps = [step(a, b) for a, b in zip(frames, frames[1:])]
    wrap = step(frames[-1], frames[0])
    assert max(steps) > 0
    assert wrap <= max(steps) * 1.05
    # Not frozen at the seam either.
    if name != "bouncing-ball":
        assert wrap >= min(steps) * 0.5


@pytest.mark.parametrize("name", ["aurora", "liquid-gradient", "topo-lines", "soft-particles", "abstract-flow"])
def test_without_loop_the_ends_differ(name):
    """Shows that the test above can fail."""
    frames = draw(name, loop=False, seconds=4)
    steps = [step(a, b) for a, b in zip(frames, frames[1:])]
    assert step(frames[-1], frames[0]) > max(steps) * 1.5


@pytest.mark.parametrize("name", NAMES)
def test_seed_decides_the_picture(name):
    first, again = draw(name, 3), draw(name, 3)
    assert all(np.array_equal(a, b) for a, b in zip(first, again))
    if name not in ("circle-pulse", "color-cycle"):  # nothing random in their own colors
        assert step(first[0], draw(name, 1, seed=8)[0]) > 0
    assert step(first[1], draw(name, 2, palette="ember")[1]) > 0


@pytest.mark.parametrize("name", NAMES)
def test_holding_frames_keeps_the_speed(name):
    every, third = draw(name, seconds=1), draw(name, seconds=1, hold=3)
    assert len(third) == 5
    for i, frame in enumerate(third):
        assert step(frame, every[i * 3]) < 0.5


def test_black_hole_core_is_black_and_has_no_seam():
    module = mediagen.load("black-hole")
    frame = next(module.frames(clip(size=(320, 320)))).astype(np.float32)
    assert frame[150:170, 150:170].max() == 0
    # Left of the hole, where the angle jumps from 180 to -180 degrees.
    above, below = frame[159, 20:110], frame[160, 20:110]
    assert np.abs(above - below).max() < 12


def test_black_hole_objects_loop():
    frames = [f.astype(np.float32) for f in mediagen.load("black-hole").frames(clip(loop=True), objects=30)]
    steps = [step(a, b) for a, b in zip(frames, frames[1:])]
    assert step(frames[-1], frames[0]) <= max(steps) * 1.05


def test_ball_that_does_not_fit():
    with pytest.raises(ValueError, match="does not fit"):
        next(mediagen.load("bouncing-ball").frames(clip(), radius=45))


@pytest.mark.parametrize("kwargs, match", [
    ({"width": 0}, "at least 2"),
    ({"width": 5000}, "Max resolution"),
    ({"width": 3840, "height": 3840}, "Max resolution"),
    ({"seconds": 0}, "Length"),
    ({"seconds": float("nan")}, "Length"),
    ({"fps": 0}, "FPS"),
    ({"fps": "1/0"}, "FPS"),
    ({"palette": "nope"}, "Unknown palette"),
    ({"hold": 0}, "duplicate"),
])
def test_bad_clips(kwargs, match):
    with pytest.raises(ValueError, match=match):
        Clip.make(**{"width": 64, "height": 64, "seconds": 1, **kwargs})


def test_clip_sizes_and_counts():
    odd = Clip.make(641, 361, 0.1, 30)
    assert (odd.width, odd.height, odd.frames) == (640, 360, 3)
    assert Clip.make(2160, 3840, 10, "30000/1001").frames == 300
    assert Clip.make(64, 64, 10, 23.976).frames == 240
