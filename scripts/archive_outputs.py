#!/usr/bin/env python3
"""Move old run state off the internal disk onto the external archive disk.

Why (2026-12-15): ``output/`` grows by ~225 MB per run, 95 % of it the per-run
bus snapshots (``output/<date>/_state/``, ~135 MB) and debug dumps
(``output/<date>/_debug/``, ~25 MB). Nothing in production reads them after the
run: publish.py (index, feed, sitemap, follow-up links) and the previous-coverage
scan read only ``output/<date>/tp-*.json`` (+ ``.html``, ``de/``), which stay on
the internal disk. So only ``_state`` and ``_debug`` of days older than
``--keep-days`` move to ``<archive>/<date>/``.

Design rules:
* The pipeline never depends on the external disk: this runs after the morning,
  as its own LaunchAgent (org.independent-wire.archive, 12:30). A missing disk
  or missing macOS permission only means "archive later", never a lost run.
* The disk must be MOUNTED (``os.path.ismount``) — otherwise a write to
  /Volumes/<name> would silently land on the internal disk.
* Copy first (``ditto``), verify file count and bytes, then delete the source.
* Skips while a pipeline step is running, and skips dates that repo code still
  reads from ``output/<date>/_state`` (eval/smoke fixtures).

Restore one day:  ditto <archive>/<date>/_state output/<date>/_state

Exit 0 = done or nothing to do; 2 = skipped (disk missing / no access / busy);
1 = an error (a ping is sent by the wrapper).
"""

from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
DEFAULT_VOLUME = "/Volumes/AI-DATA"
DEFAULT_SUBDIR = "independent-wire/output-archive"
MOVABLE = ("_state", "_debug")
BUSY_PATTERNS = ("scripts/run.py", "scripts/translate_de.py", "scripts/daily_run.sh",
                 "scripts/fetch_feeds.py", "scripts/publish")
_DATE_DIR = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_PINNED_RE = re.compile(r"(\d{4}-\d{2}-\d{2})[\"']?\s*/\s*[\"']?_state")


def log(msg: str) -> None:
    print(f"[archive {datetime.now():%Y-%m-%d %H:%M:%S}] {msg}", flush=True)


def pinned_dates(repo: Path = REPO) -> set[str]:
    """Dates whose _state the repo's tests/scripts load by path — never moved."""
    out: set[str] = set()
    for sub in ("tests", "scripts", "src"):
        for p in (repo / sub).rglob("*.py"):
            if p.name == "test_archive_outputs.py":
                continue
            try:
                out.update(_PINNED_RE.findall(p.read_text(encoding="utf-8", errors="ignore")))
            except OSError:
                pass
    return out


def tree_stats(root: Path) -> tuple[int, int]:
    files = size = 0
    for dirpath, _dirs, names in os.walk(root):
        for n in names:
            files += 1
            try:
                size += os.lstat(os.path.join(dirpath, n)).st_size
            except OSError:
                pass
    return files, size


def busy() -> str | None:
    for pat in BUSY_PATTERNS:
        r = subprocess.run(["pgrep", "-f", pat], capture_output=True, text=True)
        if r.returncode == 0 and r.stdout.strip():
            return pat
    return None


def check_access(archive: Path, volume: Path, timeout: float = 30.0) -> str | None:
    """None when the archive dir is writable, else why not. Runs in a child with a
    timeout: an unanswered macOS permission prompt must not hang the job."""
    if not os.path.ismount(volume):
        return f"{volume} is not mounted"
    probe = archive / ".write-probe"
    try:
        r = subprocess.run(
            ["/bin/sh", "-c", 'mkdir -p "$1" && touch "$2" && rm -f "$2"', "sh",
             str(archive), str(probe)],
            capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return (f"no answer from {volume} within {timeout:.0f}s (macOS permission "
                "prompt waiting?)")
    if r.returncode != 0:
        return f"{archive} not writable: {(r.stderr or r.stdout).strip()[:200]}"
    return None


def candidates(output: Path, keep_days: int, today: date, pinned: set[str]) -> list[Path]:
    cutoff = today - timedelta(days=keep_days)
    out = []
    for d in sorted(output.iterdir()):
        if not d.is_dir() or not _DATE_DIR.match(d.name) or d.name in pinned:
            continue
        try:
            day = date.fromisoformat(d.name)
        except ValueError:
            continue
        if day >= cutoff:
            continue
        for sub in MOVABLE:
            p = d / sub
            if p.is_dir() and not p.is_symlink():
                out.append(p)
    return out


def move_one(src: Path, archive: Path, dry: bool) -> int:
    """Copy -> verify -> delete. Returns bytes freed (0 on dry run)."""
    dest = archive / src.parent.name / src.name
    files, size = tree_stats(src)
    if dry:
        log(f"would move {src} ({files} files, {size / 1e6:.0f} MB) -> {dest}")
        return 0
    if dest.exists():
        # A previous run copied but did not delete (crash/abort): compare first.
        if tree_stats(dest) != (files, size):
            shutil.rmtree(dest)
    if not dest.exists():
        dest.parent.mkdir(parents=True, exist_ok=True)
        tmp = dest.with_name(dest.name + ".partial")
        if tmp.exists():
            shutil.rmtree(tmp)
        subprocess.run(["/usr/bin/ditto", str(src), str(tmp)], check=True)
        if tree_stats(tmp) != (files, size):
            raise RuntimeError(f"verify failed for {src}: copy differs, source kept")
        tmp.rename(dest)
    if tree_stats(dest) != (files, size):
        raise RuntimeError(f"verify failed for {src}: archive differs, source kept")
    shutil.rmtree(src)
    log(f"moved {src.parent.name}/{src.name} ({files} files, {size / 1e6:.0f} MB)")
    return size


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--keep-days", type=int,
                    default=int(os.environ.get("IW_ARCHIVE_KEEP_DAYS", "7")))
    ap.add_argument("--volume", default=os.environ.get("IW_ARCHIVE_VOLUME", DEFAULT_VOLUME))
    ap.add_argument("--subdir", default=os.environ.get("IW_ARCHIVE_SUBDIR", DEFAULT_SUBDIR))
    ap.add_argument("--output", default=str(REPO / "output"))
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--limit", type=int, default=0, help="move at most N directories")
    args = ap.parse_args(argv)

    volume = Path(args.volume)
    archive = volume / args.subdir
    output = Path(args.output)

    who = busy()
    if who:
        log(f"SKIP: pipeline step running ({who}) — try again next time")
        return 2
    reason = check_access(archive, volume)
    if reason:
        log(f"SKIP: {reason} — nothing moved, the run is unaffected")
        return 2

    todo = candidates(output, args.keep_days, date.today(), pinned_dates())
    if args.limit:
        todo = todo[: args.limit]
    if not todo:
        log(f"nothing to move (keep {args.keep_days} days)")
        return 0
    freed = 0
    for src in todo:
        if busy():
            log("STOP: a pipeline step started — remaining directories wait for next time")
            break
        freed += move_one(src, archive, args.dry_run)
    total, _used, free = shutil.disk_usage(output)
    log(f"done: {freed / 1e9:.2f} GB moved to {archive}; internal free now "
        f"{free / 1e9:.1f} GB of {total / 1e9:.0f} GB")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as e:  # noqa: BLE001
        log(f"ERROR: {type(e).__name__}: {e}")
        sys.exit(1)
