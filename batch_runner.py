#!/usr/bin/env python3
"""
Batch runner with overlays and live progress.

- Select multiple input videos (default from ./media), choose overlays (timestamp, frame counter, watermark).
- Runs ffmpeg sequentially; shows per-job progress, ETA, and live fps estimate.
- Outputs to media/<name>_proc.mp4 (or user choice).
"""

import os
import queue
import subprocess
import sys
import tempfile
import threading
import time

from medialib.ffmpeg import EVEN_CROP, FFmpegError, audio_args, first_errors, make_parent, overlay_filters, probe
from medialib.window import filedialog, messagebox, new_window, tk, ttk


def build_overlay_filter(use_timestamp: bool, use_frame: bool, watermark: str):
    return ",".join([EVEN_CROP, *overlay_filters(use_timestamp, use_frame, watermark)])


def free_name(path: str, taken) -> str:
    """Add a number when another job already writes `path` (same name, other folder)."""
    base, ext = os.path.splitext(path)
    number = 2
    while path in taken:
        path = f"{base}_{number}{ext}"
        number += 1
    return path


class JobRunner(threading.Thread):
    def __init__(self, jobs, progress_queue):
        super().__init__(daemon=True)
        self.jobs = jobs
        self.q = progress_queue

    def run(self):
        for path, out_path, filt in self.jobs:
            start = time.time()
            try:
                error = self.process(path, out_path, filt)
            except (FFmpegError, OSError) as exc:  # an unreadable file must not stop the rest
                error = str(exc)
            self.q.put(("done", path, error, time.time() - start))
        self.q.put(("all_done",))

    def process(self, path, out_path, filt):
        """Run one job. Returns None, or what went wrong."""
        duration = probe(path)["duration"]
        make_parent(out_path)
        cmd = ["ffmpeg", "-y", "-nostdin", "-loglevel", "error", "-i", path, "-vf", filt]
        cmd += ["-c:v", "libx264", "-crf", "18", "-preset", "slow", "-pix_fmt", "yuv420p"]
        cmd += audio_args(path, out_path) + ["-progress", "pipe:1", "-nostats", out_path]
        start = time.time()
        last_frame = 0
        # Errors go to a file: nobody reads them until the end, and a full pipe
        # would stop ffmpeg halfway.
        with tempfile.TemporaryFile() as errors:
            proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=errors, text=True)
            for line in proc.stdout:
                name, _, value = line.strip().partition("=")
                if name == "frame" and value.isdigit():
                    last_frame = int(value)
                elif name == "out_time_us" and value.isdigit() and duration > 0:
                    done_ratio = min(1.0, int(value) / 1_000_000 / duration)
                    elapsed = time.time() - start
                    fps_now = last_frame / elapsed if elapsed > 0 else 0
                    eta = (elapsed / done_ratio - elapsed) if done_ratio > 0 else 0
                    self.q.put(("progress", path, done_ratio, fps_now, eta))
            if proc.wait() == 0:
                return None
            errors.seek(0)
            return first_errors(errors.read(65536))


class App:
    def __init__(self):
        self.root = new_window("Batch Runner")
        self.running = False
        self.failed = []
        self.jobs = []
        self.q = queue.Queue()
        self.build_ui()

    def add_files(self):
        paths = filedialog.askopenfilenames(initialdir="media", filetypes=[("Videos", "*.mp4 *.mov *.mkv *.webm")])
        for p in paths:
            out_name = os.path.splitext(os.path.basename(p))[0] + "_proc.mp4"
            out_path = free_name(os.path.join("media", out_name), {job[1] for job in self.jobs})
            self.listbox.insert(tk.END, f"{p} -> {out_path}")
            self.jobs.append((p, out_path, None))

    def start(self):
        if self.running:
            return
        if not self.jobs:
            messagebox.showerror("No jobs", "Add at least one video.")
            return
        use_ts = self.timestamp_var.get()
        use_frame = self.frame_var.get()
        wm = self.watermark_var.get().strip()
        filt = build_overlay_filter(use_ts, use_frame, wm)
        # apply same filter to all jobs
        jobs = [(p, outp, filt) for (p, outp, _) in self.jobs]
        self.progress["value"] = 0
        self.status.set("Running...")
        self.running, self.failed = True, []
        runner = JobRunner(jobs, self.q)
        runner.start()
        self.root.after(200, self.poll_queue)

    def poll_queue(self):
        try:
            while True:
                item = self.q.get_nowait()
                if item[0] == "progress":
                    _, path, ratio, fps_now, eta = item
                    self.progress["value"] = ratio * 100
                    self.fps_var.set(f"FPS: {fps_now:0.1f}")
                    self.eta_var.set(f"ETA: {eta:0.1f}s")
                    self.status.set(f"Processing: {os.path.basename(path)}")
                elif item[0] == "done":
                    _, path, error, elapsed = item
                    if error:
                        self.failed.append(f"{os.path.basename(path)}: {error}")
                    self.status.set(f"Finished {os.path.basename(path)} in {elapsed:0.1f}s")
                elif item[0] == "all_done":
                    self.running = False
                    self.status.set(f"All jobs done, {len(self.failed)} failed.")
                    if self.failed:
                        messagebox.showerror("Batch Runner", "\n\n".join(self.failed))
                    return
        except queue.Empty:
            pass
        self.root.after(200, self.poll_queue)

    def build_ui(self):
        frm = ttk.Frame(self.root, padding=12)
        frm.grid(row=0, column=0, sticky="nsew")

        ttk.Button(frm, text="Add videos", command=self.add_files).grid(row=0, column=0, sticky="w")
        ttk.Button(frm, text="Start", command=self.start).grid(row=0, column=1, sticky="e")

        self.listbox = tk.Listbox(frm, width=70, height=8)
        self.listbox.grid(row=1, column=0, columnspan=2, pady=6, sticky="nsew")

        self.timestamp_var = tk.BooleanVar(value=True)
        self.frame_var = tk.BooleanVar(value=True)
        self.watermark_var = tk.StringVar(value="MediaLab")

        ttk.Checkbutton(frm, text="Timestamp", variable=self.timestamp_var).grid(row=2, column=0, sticky="w")
        ttk.Checkbutton(frm, text="Frame counter", variable=self.frame_var).grid(row=2, column=1, sticky="w")
        ttk.Label(frm, text="Watermark").grid(row=3, column=0, sticky="w")
        ttk.Entry(frm, textvariable=self.watermark_var, width=24).grid(row=3, column=1, sticky="w")

        self.progress = ttk.Progressbar(frm, maximum=100)
        self.progress.grid(row=4, column=0, columnspan=2, sticky="ew", pady=6)
        self.status = tk.StringVar(value="Idle")
        self.fps_var = tk.StringVar(value="FPS: -")
        self.eta_var = tk.StringVar(value="ETA: -")
        ttk.Label(frm, textvariable=self.status).grid(row=5, column=0, columnspan=2, sticky="w")
        ttk.Label(frm, textvariable=self.fps_var).grid(row=6, column=0, sticky="w")
        ttk.Label(frm, textvariable=self.eta_var).grid(row=6, column=1, sticky="e")

        for i in range(2):
            frm.columnconfigure(i, weight=1)


def main():
    if "--cli" in sys.argv:
        print("GUI only; use the window to run batch jobs.")
        return
    App().root.mainloop()


if __name__ == "__main__":
    main()
