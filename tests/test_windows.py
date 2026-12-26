"""Open the real windows. Skipped where there is no tkinter or no display."""

import os
import time

import pytest

from conftest import ROOT
from medialib import ffmpeg, window

if window.tk is None:
    pytest.skip("tkinter is not installed", allow_module_level=True)
try:
    window.tk.Tk().destroy()
except window.tk.TclError:
    pytest.skip("no display", allow_module_level=True)

import importlib  # noqa: E402


@pytest.fixture(autouse=True)
def quiet(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    shown = []
    for kind in ("showinfo", "showerror"):
        monkeypatch.setattr(window.messagebox, kind, lambda *args, kind=kind: shown.append((kind, *args)))
    return shown


def wait_for(root, ready, seconds=60):
    end = time.time() + seconds
    while not ready():
        assert time.time() < end, "timed out"
        root.update()
        time.sleep(0.02)


def entries(widget):
    for child in widget.winfo_children():
        if isinstance(child, window.ttk.Entry) and not isinstance(child, window.ttk.Combobox):
            yield child
        yield from entries(child)


@pytest.mark.parametrize("name", [
    "starfield", "bouncing_ball", "circle_pulse", "spiral_black_hole", "abstract_flow",
    "aurora", "liquid_gradient", "soft_particles", "topo_lines",
])
def test_generator_window_renders(name, quiet):
    root = importlib.import_module(name).ui()
    values = ["clip.mp4", "0", "0.5", "96", "64", "12", "1"]
    if name == "bouncing_ball":
        values.append("8")
    for entry, value in zip(entries(root), values):
        entry.delete(0, "end")
        entry.insert(0, value)
    root.generate()
    assert root.status.get().startswith("Working")
    wait_for(root, lambda: quiet)
    root.destroy()
    assert quiet[0][0] == "showinfo", quiet
    assert ffmpeg.probe("media/clip.mp4")["frames"] == 6


@pytest.mark.parametrize("name", ["gradient_cycle", "color_cycle_4k"])
def test_preset_window_with_custom_size(name, quiet):
    root = importlib.import_module(name).ui()
    root.size.set("Custom")
    for entry, value in zip(entries(root), ["clip", "0", "0.5", "96", "64"]):
        entry.delete(0, "end")
        entry.insert(0, value)
    root.generate()
    wait_for(root, lambda: quiet)
    root.destroy()
    assert quiet[0][0] == "showinfo", quiet
    assert ffmpeg.probe("media/clip.mp4")["width"] == 96


def test_error_comes_back_to_the_window(quiet):
    root = importlib.import_module("starfield").ui()
    list(entries(root))[2].delete(0, "end")
    root.generate()
    assert "Seconds must be a number" in root.status.get()
    list(entries(root))[2].insert(0, "0")
    root.generate()
    wait_for(root, lambda: quiet)
    root.destroy()
    assert quiet[0][0] == "showerror" and "Length" in quiet[0][2]


def test_other_windows_open():
    for name in ("upscale_image", "upscale_video"):
        root = importlib.import_module(name).ui()
        root.update()
        root.destroy()
    for name in ("pipeline_runner", "batch_runner", "workflow_builder"):
        app = importlib.import_module(name).App()
        app.root.update()
        app.root.destroy()


def test_launchers_know_every_script():
    import media_suite
    import workflow_builder

    root = media_suite.build()
    root.update()
    root.destroy()
    for _, script in media_suite.TOOLS + workflow_builder.TOOLS:
        assert os.path.exists(ROOT / script)


def test_batch_window(quiet):
    ffmpeg.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc=s=160x90:r=10:d=1", "in.mp4"])
    import batch_runner

    app = batch_runner.App()
    app.jobs.append(("in.mp4", "media/out.mp4", None))
    app.start()
    wait_for(app.root, lambda: not app.running)
    assert app.status.get() == "All jobs done, 0 failed."
    app.root.destroy()


def test_workflow_opens_one_tool_at_a_time(monkeypatch):
    import workflow_builder

    opened = []

    class Tool:
        def __init__(self, args):
            opened.append(os.path.basename(args[1]))
            self.polls = 0

        def poll(self):
            self.polls += 1
            return None if self.polls < 3 else 0

    monkeypatch.setattr(workflow_builder.subprocess, "Popen", Tool)
    app = workflow_builder.App()
    app.add_node()
    app.add_node()
    app.run_workflow()
    assert len(opened) == 1
    wait_for(app.root, lambda: not app.running)
    assert len(opened) == 2
    app.root.destroy()
