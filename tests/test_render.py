"""Real files through ffmpeg, checked with ffprobe."""

import json
import os
import subprocess
import sys

import numpy as np
import pytest

import mediagen
import upscale_image
import upscale_video
from batch_runner import JobRunner, build_overlay_filter, free_name
from conftest import ROOT
from medialib import ffmpeg
from pipeline_runner import run_pipeline

TINY = ["--seconds", "0.5", "--size", "96x64", "--fps", "12", "--seed", "3", "--preset", "ultrafast"]


@pytest.fixture(autouse=True)
def in_tmp(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)


def cli(*args):
    return subprocess.run([sys.executable, str(ROOT / "mediagen.py"), *args], capture_output=True, text=True)


def hashes(path, filters=None):
    cmd = ["ffmpeg", "-v", "error", "-i", str(path), *(["-vf", filters] if filters else []), "-an", "-f", "framemd5", "-"]
    return [line for line in ffmpeg.run(cmd).stdout.decode().splitlines() if not line.startswith("#")]


@pytest.fixture
def source(tmp_path):
    """A video with odd sides, sound, and a pixel format most players refuse."""
    path = tmp_path / "source.mkv"
    ffmpeg.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc=s=161x91:r=10:d=1",
                "-f", "lavfi", "-i", "sine=d=1", "-c:v", "ffv1", "-c:a", "pcm_s16le", str(path)])
    return str(path)


@pytest.mark.parametrize("name", list(mediagen.GENERATORS))
def test_every_generator_makes_a_good_file(name):
    options = ["--radius", "8"] if name == "bouncing-ball" else []
    mediagen.main([name, *TINY, *options, "--loop", "-o", "clips/out.mp4"])
    info = ffmpeg.probe("clips/out.mp4")
    assert (info["width"], info["height"], info["fps"], info["frames"]) == (96, 64, 12, 6)
    assert info["duration"] == pytest.approx(0.5, abs=0.01)
    assert info["pix_fmt"] == "yuv420p"
    assert os.listdir("clips") == ["out.mp4"]


def test_entry_point_without_tkinter_and_with_odd_size():
    done = cli("starfield", "--seconds", "1", "--size", "101x75", "--fps", "30000/1001", "--seed", "1", "-o", "a.mp4")
    assert done.returncode == 0, done.stderr
    info = ffmpeg.probe("a.mp4")
    assert (info["width"], info["height"], info["frames"]) == (100, 74, 30)
    assert info["fps"] == pytest.approx(29.97, abs=0.001)


def test_same_seed_same_file_and_held_frames():
    for name in ("a.mp4", "b.mp4"):
        mediagen.main(["liquid-gradient", *TINY, "-o", name])
    assert hashes("a.mp4") == hashes("b.mp4")
    mediagen.main(["liquid-gradient", *TINY, "--hold", "4", "-o", "c.mp4"])
    assert ffmpeg.probe("c.mp4")["frames"] == 6


def test_bad_input_is_one_line():
    for args in (["aurora", "--size", "big"], ["aurora", "--palette", "x"], ["aurora", "-o", "x.gif"], ["batch", "no.json"]):
        done = cli(*args)
        assert done.returncode == 1
        assert done.stderr.startswith("Error: ") and done.stderr.count("\n") == 1


def test_failed_render_leaves_nothing_behind_and_says_why(capsys):
    with pytest.raises(SystemExit):
        mediagen.main(["aurora", *TINY, "--preset", "nope", "-o", "x.mp4"])
    assert "nope" in capsys.readouterr().err
    assert os.listdir(".") == []


def test_writer_survives_a_lot_of_ffmpeg_output():
    """With a pipe that nobody read, ffmpeg stopped after 64 KB of messages."""
    class Chatty(ffmpeg.FrameWriter):
        def command(self, shape, dtype):
            cmd = super().command(shape, dtype)
            cmd[cmd.index("error")] = "trace"
            return cmd

    with Chatty("x.mp4", 64, 64, 10) as writer:
        writer.write(np.zeros((64, 64, 3), np.uint8), 200)
        writer.errors.flush()
    assert ffmpeg.probe("x.mp4")["frames"] == 200


def test_output_paths(tmp_path):
    assert ffmpeg.output_path("clip") == os.path.join("media", "clip.mp4")
    assert ffmpeg.output_path("media/clip.mov") == "media/clip.mov"
    assert ffmpeg.output_path("./v1.0/clip") == "./v1.0/clip.mp4"
    assert ffmpeg.output_path(str(tmp_path / "x.mp4")) == str(tmp_path / "x.mp4")


# Batch


def write_batch(**data):
    with open("jobs.json", "w") as f:
        json.dump({"output_dir": "out", "defaults": {"seconds": 0.5, "fps": 10, "size": "64x64", "preset": "ultrafast"},
                   **data}, f)


def batch(*args):
    with pytest.raises(SystemExit) as stop:
        mediagen.main(["batch", "jobs.json", *args])
    return stop.value.code


def test_batch_makes_skips_and_resumes(capsys):
    write_batch(clips=[{"generator": "aurora", "seed": [1, 2]}, {"generator": "topo-lines", "output": "sub/t", "levels": 5}])
    assert batch("--dry-run") == 0
    assert not os.path.exists("out")
    assert batch() == 0
    assert "3 made, 0 already done, 0 failed" in capsys.readouterr().out
    first = "out/aurora_64x64_s1.mp4"
    before = os.path.getmtime(first)
    assert os.path.exists("out/sub/t.mp4")

    os.remove("out/aurora_64x64_s2.mp4")
    assert batch() == 0
    assert "1 made, 2 already done, 0 failed" in capsys.readouterr().out
    assert os.path.getmtime(first) == before

    # Other settings for the same file: made again.
    write_batch(clips=[{"generator": "topo-lines", "output": "sub/t.mp4", "levels": 9}])
    assert batch() == 0
    assert "1 made, 0 already done" in capsys.readouterr().out


def test_batch_keeps_files_it_did_not_make_and_carries_on(capsys):
    os.makedirs("out")
    with open("out/mine.mp4", "w") as f:
        f.write("mine")
    write_batch(clips=[{"generator": "aurora", "output": "mine.mp4"}, {"generator": "aurora", "output": "other.mp4"}])
    assert batch() == 1
    assert "1 made, 0 already done, 1 failed" in capsys.readouterr().out
    with open("out/mine.mp4") as f:
        assert f.read() == "mine"
    assert batch("--force") == 0


@pytest.mark.parametrize("clips, message", [
    ([], "clips"),
    ([{"generator": "nope"}], "Unknown generator"),
    ([{}], "Unknown generator"),
    ([{"generator": "aurora", "stars": 5}], "no setting 'stars'"),
    ([{"generator": "aurora", "loop": "yes"}], "true or false"),
    ([{"generator": "aurora", "crf": 18.5}], "should be a int"),
    ([{"generator": "aurora", "seconds": -1}], "Length"),
    ([{"generator": "aurora"}, {"generator": "aurora"}], "two clips"),
    ([{"generator": "aurora", "seed": [1, 2], "output": "x"}], "leave out 'output'"),
    ([5], "Clip 1"),
])
def test_batch_checks_the_file_first(clips, message, capsys):
    write_batch(clips=clips)
    assert batch() == 1
    assert message in capsys.readouterr().err
    assert not os.path.exists("out")


def test_example_batch_is_valid():
    folder, jobs = mediagen.batch.read_jobs(str(ROOT / "examples" / "batch.json"), mediagen)
    assert folder == "media/loops" and len(jobs) == 11


def test_contact_sheet():
    mediagen.main(["aurora", *TINY, "-o", "it's, 50%: a [test].mp4"])
    mediagen.main(["starfield", *TINY, "-o", "b.mp4"])
    mediagen.main(["contact-sheet", "it's, 50%: a [test].mp4", "b.mp4", "--columns", "3", "--width", "120", "-o", "s/sheet.png"])
    info = ffmpeg.probe("s/sheet.png")
    assert info["width"] == 3 * 120 + 4 * 6
    assert info["height"] == 6 + 2 * (22 + 80 + 6)


# Text overlays


@pytest.mark.parametrize("text", [
    "MediaLab", "it's", "50% off", "a:b", r"back\slash", "a,b;c", "[x]", "%{n}", "'quoted'", r"\'", "é ü ñ", "a = b"
])
def test_any_watermark_is_drawn_as_typed(source, text):
    """Compared with the same text read from a file, which needs no escaping."""
    with open("text.txt", "w", encoding="utf-8") as f:
        f.write(text)
    ours = ffmpeg.drawtext(text, "2", "2", 20, "white")
    assert "text=" in ours
    font = f"fontfile={ffmpeg.find_font()}:" if ffmpeg.find_font() else ""
    plain = f"drawtext={font}expansion=none:textfile=text.txt:x=2:y=2:fontsize=20:fontcolor=white:box=1:boxcolor=0x00000055"
    assert hashes(source, ours) == hashes(source, plain)
    assert hashes(source, ours) != hashes(source)


def test_timestamp_and_frame_counter_change(source):
    black = "drawbox=c=black:t=fill,"
    for flags in ((True, False, ""), (False, True, "")):
        frames = hashes(source, "scale=480:270," + black + build_overlay_filter(*flags))
        assert len({line.split(",")[-1] for line in frames}) == 10


def test_filters():
    assert ffmpeg.scale_filter("factor", "1.5") == "scale=trunc(iw*1.5/2)*2:trunc(ih*1.5/2)*2:flags=lanczos"
    assert ffmpeg.scale_filter("target", None, "1921", "-1", "bicubic") == "scale=1920:-2:flags=bicubic"
    assert ffmpeg.scale_filter("target", None, 33, 21, even=False) == "scale=33:21:flags=lanczos"
    for bad in (("factor", "0"), ("factor", "x"), ("target", None, "0", "5"), ("target", None, "-1", "-1")):
        with pytest.raises(ValueError):
            ffmpeg.scale_filter(*bad)


# The other tools


def test_pipeline(source):
    out = run_pipeline(source, "p.mp4", "factor", "1.5", None, None, True, True, "it's: 100%", True, True, "libx264", True, True)
    assert out == os.path.join("media", "p.mp4")
    info = ffmpeg.probe(out)
    assert (info["width"], info["height"], info["frames"], info["audio"]) == (240, 136, 10, "aac")
    assert os.path.exists("media/p_hls.m3u8")
    with pytest.raises(ValueError, match="differ"):
        run_pipeline(out, "p.mp4", "none", *[None] * 5, "", False, False, "libx264", True, False)


def test_upscale_video(source):
    out = upscale_video.run(source, "v1.5/up", "factor", "1.5", None, None, "lanczos", "18", "ultrafast")
    info = ffmpeg.probe(out)
    assert out == "v1.5/up.mp4"
    assert (info["width"], info["height"], info["pix_fmt"], info["audio"]) == (240, 136, "yuv420p", "aac")
    with pytest.raises(ffmpeg.FFmpegError, match="ffmpeg failed: .*nope"):
        upscale_video.run(source, "x.mp4", "factor", "2", None, None, "lanczos", "18", "nope")


@pytest.mark.parametrize("ext", ["png", "webp", "jpg", "bmp"])
def test_upscale_image_keeps_alpha(ext):
    ffmpeg.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=red@0.5:s=33x21,format=rgba", "-frames:v", "1", "in.png"])
    out = upscale_image.run("in.png", f"50%.{ext}", "factor", "2", None, None, "lanczos")
    info = ffmpeg.probe(out)
    assert (info["width"], info["height"]) == (66, 42)
    assert ("a" in info["pix_fmt"]) == (ext in ("png", "webp", "bmp"))


def test_batch_runner_reports_and_carries_on(source):
    import queue

    answers = queue.Queue()
    filt = build_overlay_filter(True, True, "it's")
    with open("broken.mp4", "w") as f:
        f.write("no")
    runner = JobRunner([("broken.mp4", "media/a.mp4", filt), (source, "media/b.mp4", filt)], answers)
    runner.start()
    runner.join(60)
    items = [answers.get_nowait() for _ in range(answers.qsize())]
    done = [item for item in items if item[0] == "done"]
    assert "broken.mp4" in done[0][2] and done[1][2] is None
    assert items[-1] == ("all_done",)
    info = ffmpeg.probe("media/b.mp4")
    assert (info["width"], info["height"], info["frames"], info["audio"]) == (160, 90, 10, "aac")


def test_free_name():
    assert free_name("media/a.mp4", {"media/a.mp4", "media/a_2.mp4"}) == "media/a_3.mp4"


# Old ways in


@pytest.mark.parametrize("script, extra", [
    ("starfield", "20\n"), ("bouncing_ball", "8\n100\n"), ("circle_pulse", ""), ("spiral_black_hole", "y\n"),
    ("abstract_flow", ""), ("gradient_cycle", ""), ("color_cycle_4k", ""), ("aurora", ""),
    ("liquid_gradient", ""), ("soft_particles", "9\n"), ("topo_lines", "\n"),
])
def test_script_with_cli_flag(script, extra):
    answers = "my clip\n0\n0.5\n96\n64\n12\n2\n" + extra
    done = subprocess.run([sys.executable, str(ROOT / f"{script}.py"), "--cli"], input=answers, capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    assert ffmpeg.probe("media/my clip.mp4")["frames"] == 6
