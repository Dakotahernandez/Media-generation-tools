# Media-generation-tools

Python scripts that draw video backgrounds and loops, upscale media and run ffmpeg jobs. Pictures are computed with numpy and saved by ffmpeg as H.264 MP4. There is no stock footage and no AI model involved.

![Four frames from each generator](docs/generators.jpg)

| Generator | What it looks like |
| --- | --- |
| `aurora` | Northern lights over a night sky with stars |
| `liquid-gradient` | Slow silky folds of color |
| `soft-particles` | Out of focus lights floating upward |
| `topo-lines` | Contour lines of slowly changing hills |
| `starfield` | Stars drifting left, near ones faster and brighter |
| `black-hole` | Colored arms winding into a black core |
| `circle-pulse` | A turning color wheel with rings of light |
| `abstract-flow` | Three layers of soft colored waves |
| `bouncing-ball` | One ball that changes color at every bounce |
| `gradient-cycle` | Fast bands with hard color edges, a test pattern |
| `color-cycle` | The whole frame in one changing color, a test pattern |

`gradient-cycle` and `color-cycle` change quickly over the whole frame. They can be hard on people with photosensitive epilepsy, so think twice before you publish them.

## Install

You need Python 3.10 or newer, numpy and ffmpeg.

Mac (with [Homebrew](https://brew.sh)):

```
brew install python ffmpeg python-tk
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
```

Windows (PowerShell):

```
winget install Python.Python.3.13
winget install Gyan.FFmpeg
py -m venv .venv; .venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

Ubuntu or Debian:

```
sudo apt install python3-venv python3-tk ffmpeg
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
```

Tkinter (`python-tk`, `python3-tk`) is only for the windows. The text overlays and the labels on contact sheets need an ffmpeg with the `drawtext` filter. If `ffmpeg -filters` does not list it, get a fuller build of ffmpeg, or use `--no-labels` for contact sheets.

## Make one clip

```
python3 mediagen.py list
python3 mediagen.py aurora --seconds 15 --size shorts --loop --seed 7 -o aurora.mp4
python3 mediagen.py starfield --seconds 15 --size 1080x1920 --fps 30 --seed 7 --palette ocean -o out.mp4
```

| Option | Meaning |
| --- | --- |
| `--seconds` | Length, 10 by default |
| `--size` | `WIDTHxHEIGHT` or a name from the table below, 1920x1080 by default |
| `--fps` | 30 by default, `23.976` and `30000/1001` work too |
| `--seed` | The same seed and settings draw the same clip. Without one it is random, printed, and saved in the file's comment |
| `--palette` | `ocean`, `sunset`, `forest`, `ember`, `candy`, `northern` or `mono` |
| `--loop` | The last frame leads back into the first |
| `--hold N` | Draw every Nth frame and repeat it, to save time |
| `--crf`, `--preset` | Quality (18, lower is better) and x264 speed (`medium`) |
| `-o` | Output file, `media/<generator>.mp4` by default |

Some generators have more, such as `--stars` or `--levels`. `mediagen.py list` shows them.

| For | `--size` | Pixels |
| --- | --- | --- |
| YouTube | `youtube`, `4k` | 1920x1080, 3840x2160 |
| Shorts, Reels, TikTok | `shorts`, `4k-shorts` | 1080x1920, 2160x3840 |
| Instagram feed | `instagram`, `square` | 1080x1350, 1080x1080 |

Odd sides are rounded down to even ones, because the video format needs that.

### Loops

With `--loop` every movement is set to repeat a whole number of times over the clip, so there is no cut and no crossfade. Speeds change a little to fit. That shows most in short clips, so 10 seconds or more looks calmest. The tests compare the step from the last frame to the first with the ordinary steps between frames.

## Make many clips

```
python3 mediagen.py batch examples/batch.json --dry-run
python3 mediagen.py batch examples/batch.json
```

```json
{
  "output_dir": "media/loops",
  "defaults": { "seconds": 15, "loop": true, "size": ["youtube", "shorts"] },
  "clips": [
    { "generator": "aurora", "seed": [1, 2] },
    { "generator": "topo-lines", "palette": "forest", "seed": 4, "levels": 18, "output": "map.mp4", "size": "4k" }
  ]
}
```

- A list for `seed`, `size` or `palette` makes one clip for each combination. This example makes five.
- The file is checked before anything is drawn. Without a seed, a batch uses 0.
- Stop it whenever you like and run it again: finished clips are skipped. A clip whose settings changed is made again, and `--force` remakes all of them.
- It never replaces a file that it did not make, unless you use `--force`.
- One failed clip does not stop the rest. The summary at the end lists failures, and the exit code is 1.

## See what you made

```
python3 mediagen.py contact-sheet media/loops/*.mp4 -o sheet.png --columns 4
```

This saves one picture with a row of frames per video. The PowerShell and cmd windows on Windows don't expand `*.mp4`, so list the files there.

## Windows and prompts

Every script still opens its own window, and `media_suite.py` opens them all from one place:

```
python3 media_suite.py
python3 starfield.py          # window
python3 starfield.py --cli    # questions on the terminal
```

There, a file name without a folder goes into `media/`.

- `upscale_video.py`, `upscale_image.py`: enlarge by a factor or to a size (window or `--cli`).
- `pipeline_runner.py`: scale, denoise, sharpen, timestamp, frame counter, watermark, HLS for one video (window or `--cli`).
- `batch_runner.py`: the same text overlays on many videos (window).
- `workflow_builder.py`: open several tools one after another (window).

## Speed

Frames per second for 5 second 1080p loops with the default settings, drawing and encoding together, on a shared 4-core cloud machine that was busy with other work:

| Generator | Frames per second |
| --- | --- |
| `bouncing-ball` | 79 |
| `color-cycle` | 56 |
| `starfield` | 28 |
| `aurora` | 17 |
| `soft-particles` | 16 |
| `liquid-gradient` | 13 |
| `black-hole` | 13 |
| `abstract-flow` | 12 |
| `circle-pulse` | 10 |
| `gradient-cycle` | 9 |
| `topo-lines` | 6 |

At 13 per second, a 15 second clip at 30 fps takes about 35 seconds. An idle computer should do better.

## Tests

```
pip install -r requirements-dev.txt
python3 -m pytest
```

They render tiny clips and check them with ffprobe. The window tests need tkinter and a display, and are skipped without them.

## Add a generator

Copy a short one such as `liquid_gradient.py`. A generator is a function `frames(clip, ...)` that yields one picture for each of `clip.positions()`, plus a `SUMMARY` and its `OPTIONS`. Use `clip.cycles(rate)` for every speed and it can loop. Then add it to `GENERATORS` in `mediagen.py`.
