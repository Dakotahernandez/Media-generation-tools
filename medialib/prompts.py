"""Questions for the --cli mode of the scripts."""

from __future__ import annotations


def ask(prompt: str, default: str | None = None) -> str:
    raw = input(f"{prompt}{f' [{default}]' if default else ''}: ").strip()
    return raw or (default or "")


def ask_number(kind, prompt, default, min_val=None):
    raw = input(prompt).strip()
    val = default if raw == "" else kind(raw)
    if min_val is not None and val < min_val:
        raise ValueError(f"{prompt.strip()} must be >= {min_val}")
    return val


def ask_int(prompt: str, default: int, min_val: int | None = None) -> int:
    return ask_number(int, prompt, default, min_val)


def ask_float(prompt: str, default: float, min_val: float | None = None) -> float:
    return ask_number(float, prompt, default, min_val)


def ask_bool(prompt: str, default: bool = False) -> bool:
    raw = input(prompt + (" [Y/n]: " if default else " [y/N]: ")).strip().lower()
    if raw == "":
        return default
    return raw in ("y", "yes")
