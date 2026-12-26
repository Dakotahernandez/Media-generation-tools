#!/usr/bin/env python3
"""
One command for every generator, without questions or windows.

    python3 mediagen.py list
    python3 mediagen.py aurora --seconds 15 --size shorts --loop --seed 7 -o aurora.mp4
    python3 mediagen.py batch examples/batch.json
    python3 mediagen.py contact-sheet media/*.mp4 -o sheet.png

Requires: Python 3.10 or newer, numpy, ffmpeg on PATH.
"""

import argparse
import importlib
import os
import re
import sys
import time

from medialib import batch, sheet
from medialib.clip import Clip
from medialib.color import PALETTES
from medialib.ffmpeg import VIDEO_EXTENSIONS, with_extension
from medialib.render import render

GENERATORS = {
    "aurora": "aurora",
    "liquid-gradient": "liquid_gradient",
    "soft-particles": "soft_particles",
    "topo-lines": "topo_lines",
    "starfield": "starfield",
    "black-hole": "spiral_black_hole",
    "circle-pulse": "circle_pulse",
    "abstract-flow": "abstract_flow",
    "bouncing-ball": "bouncing_ball",
    "gradient-cycle": "gradient_cycle",
    "color-cycle": "color_cycle_4k",
}

SIZES = {
    "youtube": (1920, 1080),
    "4k": (3840, 2160),
    "shorts": (1080, 1920),
    "4k-shorts": (2160, 3840),
    "instagram": (1080, 1350),
    "square": (1080, 1080),
}

# Settings every generator takes, for the command line and for batch files.
COMMON = {
    "seconds": (float, 10.0, "length of the clip"),
    "size": (str, "youtube", f"WIDTHxHEIGHT or one of: {', '.join(SIZES)}"),
    "fps": (str, "30", "frames per second, such as 30, 23.976 or 30000/1001"),
    "seed": (int, None, "same seed, same clip (default: random, and printed)"),
    "palette": (str, None, f"one of: {', '.join(PALETTES)} (default: the generator's own colors)"),
    "loop": (bool, False, "make the last frame lead back into the first"),
    "hold": (int, 1, "draw every Nth frame and repeat it, to save time"),
    "crf": (int, 18, "quality, lower is better and bigger"),
    "preset": (str, "medium", "x264 speed preset"),
}


def load(name: str):
    return importlib.import_module(GENERATORS[name])


def parse_size(text: str) -> tuple[int, int]:
    if text in SIZES:
        return SIZES[text]
    match = re.fullmatch(r"(\d+)\s*[xX]\s*(\d+)", str(text).strip())
    if not match:
        raise ValueError(f"Size '{text}' should look like 1080x1920, or be one of: {', '.join(SIZES)}.")
    return int(match[1]), int(match[2])


def clean(name: str, settings: dict) -> dict:
    """Check settings for a generator and fill in the defaults."""
    if name not in GENERATORS:
        raise ValueError(f"Unknown generator '{name}'. Choose from: {', '.join(GENERATORS)}.")
    known = {**COMMON, **load(name).OPTIONS}
    unknown = [key for key in settings if key not in known]
    if unknown:
        raise ValueError(f"{name} has no setting '{unknown[0]}'. It has: {', '.join(known)}.")
    result = {}
    for key, (kind, default, _) in known.items():
        value = settings.get(key)
        if value is None:
            result[key] = default
        elif kind is bool or isinstance(value, bool):
            if not (kind is bool and isinstance(value, bool)):
                raise ValueError(f"'{key}' should be {'true or false' if kind is bool else 'a ' + kind.__name__}.")
            result[key] = value
        else:
            try:
                result[key] = kind(value)
                if kind is int and float(value) != result[key]:
                    raise ValueError
            except (TypeError, ValueError):
                raise ValueError(f"'{key}' should be a {kind.__name__}, not {value!r}.") from None
    return result


def make_clip(settings: dict) -> Clip:
    width, height = parse_size(settings["size"])
    return Clip.make(width, height, settings["seconds"], settings["fps"], settings["seed"],
                     settings["palette"], settings["loop"], settings["hold"])


def make(name: str, settings: dict, path: str, progress=None) -> Clip:
    """Render one clip. `settings` has been through clean()."""
    clip = make_clip(settings)
    options = {key: value for key, value in settings.items() if key not in COMMON}
    render(load(name).frames, clip, path, options, name, settings["crf"], settings["preset"], progress)
    return clip


class Progress:
    """One line on the terminal that counts up. Silent when output goes to a file."""

    def __init__(self, label: str):
        self.label, self.start, self.last = label, time.time(), 0.0
        self.show = sys.stderr.isatty()

    def __call__(self, done: int, total: int) -> None:
        now = time.time()
        if self.show and (now - self.last > 0.5 or done == total):
            self.last = now
            rate = done / max(now - self.start, 1e-6)
            left = (total - done) / rate
            print(f"\r{self.label}: {done}/{total} frames, {rate:.1f} fps, {left:.0f} s left   ",
                  end="\n" if done == total else "", file=sys.stderr, flush=True)


def cmd_list(_args) -> None:
    for name in GENERATORS:
        module = load(name)
        print(f"{name:16} {module.SUMMARY}")
        for option, (_, default, text) in module.OPTIONS.items():
            print(f"{'':16}   --{option} (default {default}): {text}")
    print(f"\nSizes:    {', '.join(f'{k} {w}x{h}' for k, (w, h) in SIZES.items())}")
    print(f"Palettes: {', '.join(PALETTES)}")


def cmd_generate(args) -> None:
    name = args.command
    settings = clean(name, {key: getattr(args, key) for key in {**COMMON, **load(name).OPTIONS}})
    path = args.output or os.path.join("media", f"{name}.mp4")
    path = with_extension(os.path.expanduser(path))
    if not path.lower().endswith(VIDEO_EXTENSIONS):
        raise ValueError(f"The output must end in one of: {', '.join(VIDEO_EXTENSIONS)}.")
    start = time.time()
    clip = make(name, settings, path, Progress(name))
    took = time.time() - start
    print(f"{path}: {clip.width}x{clip.height}, {clip.frames} frames at {float(clip.fps):g} fps, "
          f"seed {clip.seed}, {took:.1f} s ({clip.frames / took:.1f} frames per second)")


def cmd_batch(args) -> None:
    sys.exit(batch.run(args.file, sys.modules[__name__], force=args.force, dry_run=args.dry_run))


def cmd_sheet(args) -> None:
    path = sheet.make(args.videos, args.output, args.columns, args.width, labels=not args.no_labels)
    print(f"Wrote {path}")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Generate video loops and backgrounds from the command line.")
    commands = parser.add_subparsers(dest="command", required=True, metavar="command")

    commands.add_parser("list", help="show every generator, its options, the sizes and the palettes")

    sub = commands.add_parser("batch", help="make many clips from a JSON file, skipping finished ones")
    sub.add_argument("file")
    sub.add_argument("--force", action="store_true", help="make every clip again")
    sub.add_argument("--dry-run", action="store_true", help="check the file and show what would be made")

    sub = commands.add_parser("contact-sheet", help="one picture with frames from one or more videos")
    sub.add_argument("videos", nargs="+")
    sub.add_argument("-o", "--output", default=os.path.join("media", "contact_sheet.png"), help="a .png or .jpg file")
    sub.add_argument("--columns", type=int, default=4, help="frames per video, evenly spaced (default 4)")
    sub.add_argument("--width", type=int, default=320, help="width of each frame in px (default 320)")
    sub.add_argument("--no-labels", action="store_true", help="leave out the file names")

    for name in GENERATORS:
        module = load(name)
        sub = commands.add_parser(name, help=module.SUMMARY, description=module.SUMMARY)
        sub.add_argument("-o", "--output", help=f"output file (default media/{name}.mp4)")
        for key, (kind, default, text) in {**COMMON, **module.OPTIONS}.items():
            if default not in (None, False):
                text += f" (default {default})"
            text = text.replace("%", "%%")
            if kind is bool:
                sub.add_argument(f"--{key}", action="store_true", default=None, help=text)
            else:
                sub.add_argument(f"--{key}", type=kind, help=text)
    return parser


def main(argv=None) -> None:
    args = build_parser().parse_args(argv)
    actions = {"list": cmd_list, "batch": cmd_batch, "contact-sheet": cmd_sheet}
    try:
        actions.get(args.command, cmd_generate)(args)
    except (ValueError, RuntimeError, OSError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        sys.exit(1)
    except KeyboardInterrupt:
        print("\nStopped.", file=sys.stderr)
        sys.exit(130)


if __name__ == "__main__":
    main()
