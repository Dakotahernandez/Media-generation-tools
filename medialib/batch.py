"""Make many clips from a JSON file, and pick up where the last run stopped."""

from __future__ import annotations

import itertools
import json
import os
import time

from .ffmpeg import VIDEO_EXTENSIONS, with_extension

RECORD = "mediagen_batch.json"  # in the output folder: which settings made which file


def read_jobs(path: str, tool) -> tuple[str, list[tuple[str, str, dict]]]:
    """Read a batch file into (output folder, [(file, generator, settings)]).

    Everything is checked first, so a typo in the last clip shows up right away.
    """
    with open(path, encoding="utf-8") as f:
        try:
            data = json.load(f)
        except json.JSONDecodeError as exc:
            raise ValueError(f"{path} is not valid JSON: {exc}") from None
    if not isinstance(data, dict) or not isinstance(data.get("clips"), list) or not data["clips"]:
        raise ValueError(f'{path} needs a "clips" list.')
    unknown = set(data) - {"output_dir", "defaults", "clips"}
    if unknown:
        raise ValueError(f"{path} has an unknown entry '{sorted(unknown)[0]}'.")
    folder = os.path.expanduser(data.get("output_dir", "media"))

    jobs, seen = [], set()
    for number, entry in enumerate(data["clips"], start=1):
        try:
            for name, settings, output in expand({**data.get("defaults", {}), **entry}):
                settings = tool.clean(name, settings)
                if settings["seed"] is None:
                    settings["seed"] = 0  # a random one could not be resumed
                tool.make_clip(settings)
                output = with_extension(output or default_name(name, settings))
                if not output.lower().endswith(VIDEO_EXTENSIONS):
                    raise ValueError(f"the output must end in one of: {', '.join(VIDEO_EXTENSIONS)}.")
                file = os.path.normpath(os.path.join(folder, output))
                if file in seen:
                    raise ValueError(f"{file} is the output of two clips.")
                seen.add(file)
                jobs.append((file, name, settings))
        except (TypeError, ValueError) as exc:
            raise ValueError(f"Clip {number} in {path}: {exc}") from None
    return folder, jobs


def expand(entry: dict):
    """One clip per combination, where seed, size or palette is a list."""
    entry = dict(entry)
    name, output = entry.pop("generator", None), entry.pop("output", None)
    lists = {key: entry.pop(key) for key in ("size", "palette", "seed") if isinstance(entry.get(key), list)}
    if output and lists:
        raise ValueError("leave out 'output' when seed, size or palette is a list.")
    for values in itertools.product(*lists.values()):
        yield name, {**entry, **dict(zip(lists, values))}, output


def default_name(name: str, settings: dict) -> str:
    parts = [name, settings["palette"], settings["size"], f"s{settings['seed']}", "loop" if settings["loop"] else None]
    return "_".join(part for part in parts if part) + ".mp4"


def read_record(path: str) -> dict:
    try:
        with open(path, encoding="utf-8") as f:
            record = json.load(f)
        return record if isinstance(record, dict) else {}
    except (OSError, ValueError):
        return {}


def write_record(path: str, record: dict) -> None:
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path + ".part", "w", encoding="utf-8") as f:
        json.dump(record, f, indent=1, sort_keys=True)
    os.replace(path + ".part", path)


def run(path: str, tool, force: bool = False, dry_run: bool = False) -> int:
    """Make the clips one after another. Returns the exit code: 1 if any failed."""
    folder, jobs = read_jobs(path, tool)
    record_path = os.path.join(folder, RECORD)
    record = read_record(record_path)
    made, skipped, failed = [], [], []
    begin = time.time()

    for number, (file, name, settings) in enumerate(jobs, start=1):
        label = f"[{number}/{len(jobs)}] {file}"
        key = os.path.relpath(file, folder)
        settings_now = {"generator": name, **settings}
        # Files only get their real name once complete, so existing means finished.
        if os.path.exists(file) and not force:
            if record.get(key) == settings_now:
                print(f"{label}: already done", flush=True)
                skipped.append(file)
                continue
            if key not in record:
                print(f"{label}: failed, a file this batch did not make is in the way (--force replaces it)", flush=True)
                failed.append(file)
                continue
        if dry_run:
            print(f"{label}: would make {name} {settings['size']} {settings['seconds']:g} s seed {settings['seed']}")
            continue
        start = time.time()
        try:
            clip = tool.make(name, settings, file, tool.Progress(label))
        except (ValueError, RuntimeError, OSError) as exc:
            print(f"{label}: failed, {exc}", flush=True)
            failed.append(file)
            continue
        record[key] = settings_now
        write_record(record_path, record)
        made.append(file)
        print(f"{label}: made {clip.frames} frames in {time.time() - start:.1f} s", flush=True)

    print(f"\n{len(made)} made, {len(skipped)} already done, {len(failed)} failed, {time.time() - begin:.1f} s")
    for file in failed:
        print(f"  failed: {file}")
    return 1 if failed else 0
