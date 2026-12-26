"""Tkinter pieces shared by the windows.

Importing this works without tkinter, so the command line does too.
"""

from __future__ import annotations

import queue
import sys
import threading

try:
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk
except ImportError:
    tk = filedialog = messagebox = ttk = None


def new_window(title: str):
    if tk is None:
        sys.exit(
            "This window needs tkinter, which this Python does not have "
            "(Ubuntu: apt install python3-tk, Mac: brew install python-tk).\n"
            "Without it, use --cli where a script has it, or mediagen.py."
        )
    root = tk.Tk()
    root.title(title)
    root.columnconfigure(0, weight=1)
    root.rowconfigure(0, weight=1)
    return root


def in_background(root, work, done) -> None:
    """Run `work()` off the window's thread, then call `done(result, error)` on it.

    Tkinter may only be touched from its own thread, so the answer comes back
    through a queue. Without this the window freezes for the whole render.
    """
    answers = queue.Queue()

    def worker():
        try:
            answers.put((work(), None))
        except Exception as exc:  # noqa: BLE001
            answers.put((None, exc))

    def poll():
        try:
            result, error = answers.get_nowait()
        except queue.Empty:
            root.after(100, poll)
            return
        done(result, error)

    threading.Thread(target=worker, daemon=True).start()
    poll()


def run_with_status(root, title, button, status, work) -> None:
    """Run `work` with the button off, and report in the status line and a message box."""
    button.state(["disabled"])
    status.set("Working... this may take a while.")

    def done(_result, error):
        button.state(["!disabled"])
        if error is None:
            status.set("Done.")
            messagebox.showinfo(title, "Finished")
        else:
            status.set(f"Error: {error}")
            messagebox.showerror(title, str(error))

    in_background(root, work, done)


def generator_window(title: str, fields, run):
    """A form with one entry (or tick box) per field and a Generate button.

    `fields` is a list of (label, default, type). `run` gets the values in order.
    """
    root = new_window(title)
    frm = ttk.Frame(root, padding=12)
    frm.grid(row=0, column=0, sticky="nsew")
    frm.columnconfigure(1, weight=1)
    status = tk.StringVar(value="Idle")
    variables = []
    for r, (label, default, kind) in enumerate(fields):
        if kind is bool:
            var = tk.BooleanVar(value=default)
            ttk.Checkbutton(frm, text=label, variable=var).grid(row=r, column=0, columnspan=2, sticky="w")
        else:
            var = tk.StringVar(value=str(default))
            ttk.Label(frm, text=label).grid(row=r, column=0, sticky="w")
            ttk.Entry(frm, textvariable=var, width=28 if kind is str else 14).grid(row=r, column=1, sticky="w")
        variables.append((label, var, kind))

    def go():
        values = []
        for label, var, kind in variables:
            try:
                values.append(kind(var.get()))
            except ValueError:
                status.set(f"Error: {label} must be a number.")
                return
        run_with_status(root, title, button, status, lambda: run(*values))

    button = ttk.Button(frm, text="Generate", command=go)
    button.grid(row=len(fields), column=0, columnspan=2, pady=8)
    ttk.Label(frm, textvariable=status).grid(row=len(fields) + 1, column=0, columnspan=2, sticky="w")
    root.generate, root.status = go, status  # for the tests
    return root


PRESETS = {
    "4K UHD (3840x2160)": (3840, 2160),
    "1440p (2560x1440)": (2560, 1440),
    "1080p (1920x1080)": (1920, 1080),
    "720p (1280x720)": (1280, 720),
    "Shorts / Reels (1080x1920)": (1080, 1920),
    "Custom": None,
}


def preset_window(title: str, name: str, preset: str, run, ask_fps: bool = True):
    """The form with a resolution menu, used by the two color cycle tools."""
    root = new_window(title)
    frm = ttk.Frame(root, padding=16)
    frm.grid(row=0, column=0, sticky="nsew")
    frm.columnconfigure(1, weight=1)

    filename = tk.StringVar(value=f"media/{name}.mp4")
    minutes, seconds = tk.StringVar(value="1"), tk.StringVar(value="0")
    size = tk.StringVar(value=preset)
    width, height = tk.StringVar(value="1920"), tk.StringVar(value="1080")
    fps = tk.StringVar(value="30")
    status = tk.StringVar(value="Idle")

    ttk.Label(frm, text="Output filename").grid(row=0, column=0, sticky="w")
    ttk.Entry(frm, textvariable=filename, width=32).grid(row=0, column=1, sticky="ew")

    ttk.Label(frm, text="Length (min/sec)").grid(row=1, column=0, sticky="w")
    length = ttk.Frame(frm)
    length.grid(row=1, column=1, sticky="w")
    ttk.Entry(length, width=6, textvariable=minutes).grid(row=0, column=0)
    ttk.Label(length, text="min").grid(row=0, column=1, padx=4)
    ttk.Entry(length, width=6, textvariable=seconds).grid(row=0, column=2)
    ttk.Label(length, text="sec").grid(row=0, column=3, padx=4)

    ttk.Label(frm, text="Resolution").grid(row=2, column=0, sticky="w")
    ttk.OptionMenu(frm, size, preset, *PRESETS).grid(row=2, column=1, sticky="w")
    custom = ttk.Frame(frm)
    custom.grid(row=3, column=1, sticky="w", pady=(4, 0))
    ttk.Label(custom, text="W").grid(row=0, column=0)
    w_entry = ttk.Entry(custom, width=6, textvariable=width)
    w_entry.grid(row=0, column=1, padx=4)
    ttk.Label(custom, text="H").grid(row=0, column=2)
    h_entry = ttk.Entry(custom, width=6, textvariable=height)
    h_entry.grid(row=0, column=3, padx=4)

    def toggle_custom(*_):
        # The entries, not their frame: a disabled frame leaves them editable.
        for entry in (w_entry, h_entry):
            entry.state(["!disabled" if size.get() == "Custom" else "disabled"])

    size.trace_add("write", toggle_custom)
    toggle_custom()

    if ask_fps:
        ttk.Label(frm, text="FPS").grid(row=4, column=0, sticky="w")
        ttk.Entry(frm, width=6, textvariable=fps).grid(row=4, column=1, sticky="w")

    def go():
        try:
            args = [filename.get().strip() or name, float(minutes.get() or 0), float(seconds.get() or 0)]
            args += PRESETS[size.get()] or (int(width.get()), int(height.get()))
            args.append(float(fps.get()))
        except ValueError:
            status.set("Error: length, size and FPS must be numbers.")
            return
        run_with_status(root, title, button, status, lambda: run(*args))

    button = ttk.Button(frm, text="Generate", command=go)
    button.grid(row=5, column=0, columnspan=2, pady=(12, 4))
    ttk.Label(frm, textvariable=status, foreground="blue").grid(row=6, column=0, columnspan=2, sticky="w")
    root.generate, root.status, root.size = go, status, size  # for the tests
    return root


def common_fields(name: str, dup: int = 1):
    """The fields every generator starts with, in the order its run() takes them."""
    return [
        ("Output filename", f"media/{name}.mp4", str),
        ("Minutes", 0, float),
        ("Seconds", 10, float),
        ("Width", 1920, int),
        ("Height", 1080, int),
        ("FPS", 30, int),
        ("Dup factor", dup, int),
    ]


def common_questions(name: str, dup: int = 1):
    """The same fields as prompts, for --cli."""
    from .prompts import ask_float, ask_int

    return [
        input(f"Output filename [{name}.mp4]: ").strip() or f"{name}.mp4",
        ask_float("Length minutes [0]: ", 0.0, 0.0),
        ask_float("Length seconds [10]: ", 10.0, 0.0),
        ask_int("Width [1920]: ", 1920, 1),
        ask_int("Height [1080]: ", 1080, 1),
        ask_int("FPS [30]: ", 30, 1),
        ask_int(f"Frame duplicate factor [{dup}]: ", dup, 1),
    ]


def main(run, questions, window) -> None:
    """Open the window, or ask on the terminal with --cli."""
    if "--cli" not in sys.argv:
        window().mainloop()
        return
    try:
        path = run(*questions())
        print(f"Done. Wrote {path}")
    except Exception as exc:  # noqa: BLE001
        print(f"Error: {exc}", file=sys.stderr)
        sys.exit(1)
