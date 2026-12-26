"""Draw a clip with a generator and save it."""

from __future__ import annotations

from .clip import Clip
from .ffmpeg import FrameWriter, output_path

# Every generator module has:
#   SUMMARY            one line for `mediagen.py list`
#   OPTIONS            {name: (type, default, help)}
#   frames(clip, ...)  yields one picture for each of clip.positions()


def describe(name: str, clip: Clip, options: dict) -> str:
    """The settings that make this clip again. Saved in the file's comment."""
    text = f"mediagen {name} seed={clip.seed} palette={clip.palette or 'rainbow'} loop={clip.loop}"
    return text + "".join(f" {key}={value}" for key, value in options.items())


def render(frames, clip: Clip, path: str, options: dict | None = None, name: str = "",
           crf: int = 18, preset: str = "medium", progress=None) -> str:
    options = options or {}
    written = 0
    with FrameWriter(path, clip.width, clip.height, clip.fps, crf, preset, describe(name, clip, options)) as writer:
        for frame in frames(clip, **options):
            repeat = min(clip.hold, clip.frames - written)
            writer.write(frame, repeat)
            written += repeat
            if progress:
                progress(written, clip.frames)
    return path


def run_script(name, frames, filename, minutes, seconds, width, height, fps, dup,
               seed=None, palette=None, loop=False, **options) -> str:
    """What the windows and the --cli prompts call. Bare file names go in media/."""
    clip = Clip.make(width, height, minutes * 60 + seconds, fps, seed, palette, loop, dup)
    return render(frames, clip, output_path(filename), options, name)
