#!/usr/bin/env python3
"""
Simple ffmpeg-powered video upscaler.

Prompts for:
- Input path
- Output path
- Mode: target resolution or scale factor
- Filter: bicubic (default) or lanczos

Audio is copied where the output format can hold it. Video encoded with H.264 (libx264) CRF 18 preset slow by default.
Requires ffmpeg on PATH.
"""

import os
import sys

from medialib.ffmpeg import audio_args, make_parent, run_live, same_file, scale_filter, with_extension
from medialib.prompts import ask


def run(in_file, out_file, mode, factor, target_w, target_h, filt, crf, preset):
    if not in_file or not os.path.exists(in_file):
        raise FileNotFoundError("Input not found")

    out_file = with_extension(out_file, ".mp4")
    if same_file(in_file, out_file):
        raise ValueError("Output must differ from input")
    make_parent(out_file)
    vf = scale_filter(mode, factor, target_w, target_h, filt)
    cmd = ["ffmpeg", "-y", "-i", in_file, "-vf", vf]
    cmd += ["-c:v", "libx264", "-crf", str(crf), "-preset", preset, "-pix_fmt", "yuv420p"]
    run_live(cmd + audio_args(in_file, out_file) + [out_file])
    return out_file


def cli() -> None:
    inp = ask("Input video file")
    outp = ask("Output video file", "upscaled.mp4")
    mode = ask("Mode: 'factor' or 'target' resolution", "target").lower()
    if mode not in {"factor", "target"}:
        print("Mode must be 'factor' or 'target'.", file=sys.stderr)
        sys.exit(1)
    if mode == "factor":
        factor = ask("Scale factor (e.g., 2 for 2x)", "2")
        target_w = target_h = None
    else:
        target_w = ask("Target width (e.g., 3840)", "3840")
        target_h = ask("Target height (e.g., 2160)", "2160")
        factor = None
    filt = ask("Filter flags (bicubic|lanczos)", "lanczos")
    crf = ask("CRF (lower=better, 18 good)", "18")
    preset = ask("x264 preset", "slow")
    try:
        outp = run(inp, outp, mode, factor, target_w, target_h, filt, crf, preset)
    except Exception as exc:
        print(f"Error: {exc}", file=sys.stderr)
        sys.exit(1)
    print(f"Done. Wrote {outp}")


def ui():
    from medialib.window import filedialog, new_window, run_with_status, tk, ttk

    root = new_window("Upscale Video")

    in_var = tk.StringVar()
    out_var = tk.StringVar(value="upscaled.mp4")
    mode_var = tk.StringVar(value="target")
    factor_var = tk.StringVar(value="2")
    w_var = tk.StringVar(value="3840")
    h_var = tk.StringVar(value="2160")
    filt_var = tk.StringVar(value="lanczos")
    crf_var = tk.StringVar(value="18")
    preset_var = tk.StringVar(value="slow")
    status = tk.StringVar(value="Idle")

    def choose_in():
        path = filedialog.askopenfilename()
        if path:
            in_var.set(path)

    def choose_out():
        path = filedialog.asksaveasfilename(defaultextension=".mp4")
        if path:
            out_var.set(path)

    def toggle_mode(*_):
        if mode_var.get() == "factor":
            factor_entry.state(["!disabled"])
            w_entry.state(["disabled"])
            h_entry.state(["disabled"])
        else:
            factor_entry.state(["disabled"])
            w_entry.state(["!disabled"])
            h_entry.state(["!disabled"])

    def go():
        values = [
            v.get() for v in (in_var, out_var, mode_var, factor_var, w_var, h_var, filt_var, crf_var, preset_var)
        ]
        run_with_status(root, "Upscale Video", button, status, lambda: run(*values))

    frm = ttk.Frame(root, padding=12)
    frm.grid(row=0, column=0, sticky="nsew")

    ttk.Label(frm, text="Input").grid(row=0, column=0, sticky="w")
    ttk.Entry(frm, textvariable=in_var, width=40).grid(row=0, column=1, sticky="ew")
    ttk.Button(frm, text="Browse", command=choose_in).grid(row=0, column=2, padx=4)

    ttk.Label(frm, text="Output").grid(row=1, column=0, sticky="w")
    ttk.Entry(frm, textvariable=out_var, width=40).grid(row=1, column=1, sticky="ew")
    ttk.Button(frm, text="Save as", command=choose_out).grid(row=1, column=2, padx=4)

    ttk.Label(frm, text="Mode").grid(row=2, column=0, sticky="w")
    ttk.OptionMenu(frm, mode_var, mode_var.get(), "target", "factor", command=lambda *_: toggle_mode()).grid(
        row=2, column=1, sticky="w"
    )

    ttk.Label(frm, text="Factor").grid(row=3, column=0, sticky="w")
    factor_entry = ttk.Entry(frm, textvariable=factor_var, width=10)
    factor_entry.grid(row=3, column=1, sticky="w")

    ttk.Label(frm, text="Target W/H").grid(row=4, column=0, sticky="w")
    w_entry = ttk.Entry(frm, textvariable=w_var, width=8)
    h_entry = ttk.Entry(frm, textvariable=h_var, width=8)
    w_entry.grid(row=4, column=1, sticky="w")
    h_entry.grid(row=4, column=1, sticky="e")

    ttk.Label(frm, text="Filter").grid(row=5, column=0, sticky="w")
    ttk.Entry(frm, textvariable=filt_var, width=12).grid(row=5, column=1, sticky="w")

    ttk.Label(frm, text="CRF / Preset").grid(row=6, column=0, sticky="w")
    ttk.Entry(frm, textvariable=crf_var, width=6).grid(row=6, column=1, sticky="w")
    ttk.Entry(frm, textvariable=preset_var, width=10).grid(row=6, column=1, sticky="e")

    button = ttk.Button(frm, text="Upscale", command=go)
    button.grid(row=7, column=0, columnspan=3, pady=8)
    ttk.Label(frm, textvariable=status).grid(row=8, column=0, columnspan=3, sticky="w")

    for i in range(3):
        frm.columnconfigure(i, weight=1)
    toggle_mode()
    return root


if __name__ == "__main__":
    if "--cli" in sys.argv:
        cli()
    else:
        ui().mainloop()
