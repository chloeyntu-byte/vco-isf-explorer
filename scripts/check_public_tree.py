#!/usr/bin/env python3
"""Fail when a source candidate contains private/runtime release artifacts.

Personal files that tools/publish_public.py leaves out are not checked.
"""

from __future__ import annotations

import argparse
import fnmatch
import gzip
import json
from pathlib import Path
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[1]
SKIP_DIRS = {".git", "build", "dist", ".venv", "__pycache__"}
FORBIDDEN_NAMES = {
    "work",
    "release",
    "runtime",
    "states",
    "psf",
    "netlist",
    "spectre.out",
    ".simDone",
}
FORBIDDEN_SUFFIXES = (".rdb", ".sdb", ".pyc", ".pyo")
TEXT_SUFFIXES = {".py", ".js", ".html", ".css", ".md", ".toml", ".txt", ".json", ".csv", ".il", ".scs", ".va", ".svg"}
MAX_TEXT_BYTES = 64 * 1024 * 1024
PRIVATE_MARKERS = (
    "/home/",
    "/ro" + "ot/",
    "/opt/eda/",
    "ts" + "mc18",
    "sm" + "ic18",
    "rf" + "018.scs",
    "ms" + "018_rf",
)


def published(path: Path) -> bool:
    patterns = ["private/"]
    listing = ROOT / "private" / "publish.json"
    if listing.is_file():
        patterns += json.loads(listing.read_text(encoding="utf-8")).get("exclude", [])
    name = path.relative_to(ROOT).as_posix()
    return not any(name.startswith(p) if p.endswith("/") else fnmatch.fnmatch(name, p) for p in patterns)


def tracked_paths() -> list[Path]:
    git = ROOT / ".git"
    if git.exists():
        output = subprocess.check_output(
            ["git", "ls-files", "-z"], cwd=ROOT
        )
        return [p for p in (ROOT / item.decode("utf-8") for item in output.split(b"\0") if item) if published(p)]
    paths = []
    for path in ROOT.rglob("*"):
        if any(part in SKIP_DIRS for part in path.relative_to(ROOT).parts):
            continue
        if path.is_file() and published(path):
            paths.append(path)
    return paths


def git_worktree_status() -> list[str]:
    if not (ROOT / ".git").exists():
        return []
    output = subprocess.check_output(
        ["git", "status", "--porcelain", "--untracked-files=all"],
        cwd=ROOT,
        text=True,
    )
    return [line for line in output.splitlines() if line]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--release", action="store_true", help="also require a LICENSE file"
    )
    args = parser.parse_args(argv)
    errors: list[str] = []
    for path in tracked_paths():
        relative = path.relative_to(ROOT)
        if any(part in FORBIDDEN_NAMES for part in relative.parts):
            errors.append(f"forbidden runtime path: {relative}")
            continue
        if path.name.endswith(FORBIDDEN_SUFFIXES) or ".bak-" in path.name:
            errors.append(f"forbidden artifact: {relative}")
            continue
        compressed = path.suffix.lower() == ".gz"
        suffix = Path(path.stem).suffix.lower() if compressed else path.suffix.lower()
        if path.resolve() == Path(__file__).resolve():
            continue
        if not compressed and suffix not in TEXT_SUFFIXES and path.name not in {"LICENSE", "NOTICE", "vco_isf_launch"}:
            continue
        try:
            open_file = gzip.open if compressed else open
            with open_file(path, "rb") as stream:
                content = stream.read(MAX_TEXT_BYTES + 1)
            if len(content) > MAX_TEXT_BYTES:
                raise ValueError("text exceeds scan size limit")
            text = content.decode("utf-8")
        except (OSError, EOFError, UnicodeError, ValueError) as exc:
            errors.append(f"cannot scan {relative}: {exc}")
            continue
        if suffix == ".json":
            try:
                json.loads(text)
            except (OSError, UnicodeError, json.JSONDecodeError) as exc:
                errors.append(f"invalid JSON {relative}: {exc}")
        for marker in PRIVATE_MARKERS:
            if marker.lower() in text.lower():
                errors.append(f"private marker {marker!r}: {relative}")
    if args.release and not (ROOT / "LICENSE").is_file():
        errors.append("release requires LICENSE")
    if args.release:
        dirty = git_worktree_status()
        if dirty:
            errors.append(
                "release requires a clean Git worktree (tracked and untracked); "
                f"found {len(dirty)} status entries"
            )
    if errors:
        for error in sorted(set(errors)):
            print(error, file=sys.stderr)
        return 1
    print(f"public-tree check passed: {len(tracked_paths())} files")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
