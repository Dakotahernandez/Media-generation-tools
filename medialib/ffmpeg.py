"""Everything that talks to ffmpeg: writing frames, probing, text overlays."""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
from fractions import Fraction
from functools import lru_cache

import numpy as np

VIDEO_EXTENSIONS = (".mp4", ".mov", ".mkv", ".webm")

# Without these tags players guess the colour matrix, and HD clips look off.
BT709 = ["-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv"]


class FFmpegError(RuntimeError):
    pass


def with_extension(name: str, ext: str = ".mp4") -> str:
    """Add `ext` when the file name (not its folder) has none."""
    return name if os.path.splitext(name)[1] else name + ext


def output_path(name: str, ext: str = ".mp4", folder: str = "media") -> str:
    """Bare file names go in `folder`; a name with a folder in it is used as given."""
    name = os.path.expanduser(with_extension(name.strip(), ext))
    if not os.path.dirname(name):
        name = os.path.join(folder, name)
    return name


def make_parent(path: str) -> None:
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)


def same_file(a: str, b: str) -> bool:
    return os.path.realpath(a) == os.path.realpath(b)


def run(args: list[str], data: bytes = b"") -> subprocess.CompletedProcess:
    """Run ffmpeg or ffprobe and raise with its own error message if it fails."""
    try:
        done = subprocess.run(args, input=data, capture_output=True)
    except FileNotFoundError:
        raise FFmpegError(f"{args[0]} not found on PATH.") from None
    if done.returncode != 0:
        raise FFmpegError(f"{args[0]} failed: {first_errors(done.stderr)}")
    return done


def run_live(args: list[str]) -> None:
    """Like run(), for long jobs: ffmpeg's progress still shows on the terminal."""
    args = [args[0], "-hide_banner", "-loglevel", "error", "-stats", *args[1:]]
    try:
        proc = subprocess.Popen(args, stdin=subprocess.DEVNULL, stderr=subprocess.PIPE)
    except FileNotFoundError:
        raise FFmpegError(f"{args[0]} not found on PATH.") from None
    errors = b""
    while chunk := proc.stderr.read1(4096):
        errors = (errors + chunk)[:65536]
        if sys.stderr:  # None in a Windows program without a console
            sys.stderr.write(chunk.decode("utf-8", "replace"))
            sys.stderr.flush()
    if proc.wait() != 0:
        raise FFmpegError(f"{args[0]} failed: {first_errors(errors)}")


def first_errors(stderr: bytes, count: int = 3) -> str:
    """The first lines name the cause. What follows is usually fallout."""
    lines = re.split(r"[\r\n]+", stderr.decode("utf-8", "replace"))
    lines = [line.strip() for line in lines if line.strip() and not line.startswith("frame=")]
    return " | ".join(lines[:count]) or "no message"


class FrameWriter:
    """Pipe numpy frames into ffmpeg.

    Frames are (h, w, 3) arrays of uint8 or uint16. They may be smaller than the
    video, and then ffmpeg enlarges them. The clip is written under a temporary
    name and renamed at the end, so a file with the real name is always complete.
    """

    def __init__(self, path, width, height, fps, crf=18, preset="medium", comment=None):
        self.path = path
        base, ext = os.path.splitext(path)
        self.part = f"{base}.part{ext}"
        self.size = (width, height)
        self.fps = Fraction(fps)
        self.crf = crf
        self.preset = preset
        self.comment = comment
        self.proc = None
        self.shape = None

    def command(self, shape, dtype) -> list[str]:
        width, height = self.size
        cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error"]
        cmd += ["-f", "rawvideo", "-pix_fmt", "rgb48le" if dtype == np.uint16 else "rgb24"]
        cmd += ["-s", f"{shape[1]}x{shape[0]}", "-r", str(self.fps), "-i", "-"]
        cmd += ["-vf", f"scale={width}:{height}:flags=bicubic+accurate_rnd+full_chroma_int"
                ":out_color_matrix=bt709:out_range=tv,setsar=1"]
        if self.path.lower().endswith(".webm"):
            cmd += ["-c:v", "libvpx-vp9", "-b:v", "0", "-crf", str(self.crf), "-row-mt", "1"]
        else:
            cmd += ["-c:v", "libx264", "-crf", str(self.crf), "-preset", self.preset]
        cmd += ["-pix_fmt", "yuv420p", *BT709]
        if self.path.lower().endswith((".mp4", ".mov")):
            cmd += ["-movflags", "+faststart"]
        if self.comment:
            cmd += ["-metadata", f"comment={self.comment}"]
        return cmd + [self.part]

    def __enter__(self):
        make_parent(self.path)
        # A file, not a pipe: a full stderr pipe that nobody reads stops ffmpeg.
        self.errors = tempfile.TemporaryFile()
        return self

    def write(self, frame: np.ndarray, repeat: int = 1) -> None:
        if self.proc is None:
            self.shape = frame.shape
            try:
                self.proc = subprocess.Popen(
                    self.command(frame.shape, frame.dtype), stdin=subprocess.PIPE, stderr=self.errors
                )
            except FileNotFoundError:
                raise FFmpegError("ffmpeg not found on PATH.") from None
        if frame.shape != self.shape:
            raise ValueError("Every frame must have the same size.")
        if frame.dtype == np.uint16:
            frame = frame.astype("<u2", copy=False)
        data = np.ascontiguousarray(frame).data
        try:
            for _ in range(repeat):
                self.proc.stdin.write(data)
        except OSError:  # ffmpeg quit early; __exit__ says why
            raise FFmpegError(f"ffmpeg failed: {self.finish()}") from None

    def finish(self) -> str:
        try:
            self.proc.stdin.close()
        except OSError:
            pass
        self.proc.wait()
        self.errors.seek(0)
        return first_errors(self.errors.read(65536))

    def __exit__(self, exc_type, exc, tb):
        try:
            if self.proc is None:
                if exc_type is None:
                    raise ValueError("No frames to write.")
                return
            message = self.finish()
            if exc_type is None:
                if self.proc.returncode != 0:
                    raise FFmpegError(f"ffmpeg failed: {message}")
                os.replace(self.part, self.path)
        finally:
            self.errors.close()
            if self.proc is not None and os.path.exists(self.part):
                os.remove(self.part)


# Probing


def probe(path: str) -> dict:
    """Size, fps, duration, frame count and audio codec of a video file."""
    done = run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", path])
    data = json.loads(done.stdout)
    video = next((s for s in data.get("streams", []) if s["codec_type"] == "video"), None)
    if video is None:
        raise FFmpegError(f"{path} has no video in it.")
    audio = next((s for s in data["streams"] if s["codec_type"] == "audio"), None)

    def number(value, default=0.0):
        try:
            return float(Fraction(value))
        except (TypeError, ValueError, ZeroDivisionError):
            return default

    return {
        "width": video["width"],
        "height": video["height"],
        "fps": number(video.get("r_frame_rate"), 30.0),
        "duration": number(data["format"].get("duration")),
        "frames": int(number(video.get("nb_frames"))),
        "pix_fmt": video.get("pix_fmt"),
        "audio": audio["codec_name"] if audio else None,
    }


def audio_args(inp: str, outp: str) -> list[str]:
    """Copy the sound where the new file can hold it, and turn it into AAC where not."""
    codec = probe(inp)["audio"]
    if codec is None:
        return ["-an"]
    fits_mp4 = {"aac", "mp3", "ac3", "eac3", "alac", "opus"}
    if outp.lower().endswith((".mp4", ".m4v")) and codec not in fits_mp4:
        return ["-c:a", "aac", "-b:a", "192k"]
    return ["-c:a", "copy"]


# Filters


def scale_filter(mode, factor=None, width=None, height=None, flags="lanczos", even=True) -> str:
    """A scale filter. For video both sides are rounded down to even numbers."""
    if mode == "factor":
        factor = float(factor)
        if not 0 < factor <= 16:
            raise ValueError("The scale factor must be above 0 and at most 16.")
        sides = f"iw*{factor:g}", f"ih*{factor:g}"
        if even:
            sides = tuple(f"trunc({side}/2)*2" for side in sides)
    else:
        sides = int(width), int(height)
        # -1 and -2 are ffmpeg's way to say "whatever keeps the shape".
        if any(side < 2 and side not in (-1, -2) for side in sides) or max(sides) < 2:
            raise ValueError("The target size must be at least 2x2.")
        if even:
            sides = tuple(-2 if side < 0 else side - side % 2 for side in sides)
    return f"scale={sides[0]}:{sides[1]}:flags={flags}"


# For a video that keeps its size: drops the last row or column if there is an odd one.
EVEN_CROP = "crop=trunc(iw/2)*2:trunc(ih/2)*2"

FONTS = [
    "/System/Library/Fonts/Supplemental/Arial.ttf",
    "/Library/Fonts/Arial.ttf",
    "/System/Library/Fonts/Helvetica.ttc",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    "/usr/share/fonts/dejavu-sans-fonts/DejaVuSans.ttf",
    "/usr/share/fonts/TTF/DejaVuSans.ttf",
]


@lru_cache(maxsize=None)
def find_font() -> str | None:
    """A plain font on this computer, or None to let ffmpeg pick its own."""
    fonts = list(FONTS)
    if sys.platform == "win32":
        fonts.insert(0, os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts", "arial.ttf"))
    for path in fonts:
        if os.path.exists(path):
            return path
    try:
        done = subprocess.run(["fc-match", "-f", "%{file}", "sans"], capture_output=True, text=True)
        if done.returncode == 0 and os.path.exists(done.stdout):
            return done.stdout
    except OSError:
        pass
    return None


def escape(value: str) -> str:
    """Escape a filter option, once for the filter and once for the filter graph."""
    for special in ("\\':", "\\'[],;"):
        value = "".join("\\" + c if c in special else c for c in value)
    return value


def drawtext(text: str, x: str, y: str, size: int, color: str, expand: bool = False) -> str:
    """A drawtext filter. `expand` turns on ffmpeg's %{...} codes in the text."""
    font = find_font()
    parts = [f"fontfile={escape(font)}"] if font else []
    if not expand:
        parts.append("expansion=none")
    parts += [f"text={escape(text)}", f"x={x}", f"y={y}", f"fontsize={size}", f"fontcolor={color}"]
    parts += ["box=1", "boxcolor=0x00000055"]
    return "drawtext=" + ":".join(parts)


def overlay_filters(timestamp: bool, frame: bool, watermark: str) -> list[str]:
    filters = []
    if timestamp:
        filters.append(drawtext("%{pts:hms}", "10", "10", 32, "white@0.9", expand=True))
    if frame:
        filters.append(drawtext("frame %{n}", "10", "50", 28, "yellow@0.9", expand=True))
    if watermark:
        filters.append(drawtext(watermark, "w-tw-20", "h-th-20", 32, "white@0.85"))
    return filters
