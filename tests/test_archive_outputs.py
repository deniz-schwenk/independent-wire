"""scripts/archive_outputs.py — moving old _state/_debug off the internal disk (offline)."""

import importlib.util
import sys
from datetime import date
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture(scope="module")
def ar():
    spec = importlib.util.spec_from_file_location("archive_outputs", ROOT / "scripts" / "archive_outputs.py")
    m = importlib.util.module_from_spec(spec)
    sys.modules["archive_outputs"] = m
    spec.loader.exec_module(m)
    return m


def _day(out: Path, d: str) -> None:
    (out / d / "_state" / "run-x").mkdir(parents=True)
    (out / d / "_state" / "run-x" / "bus.json").write_text("x" * 100)
    (out / d / "_debug").mkdir()
    (out / d / "_debug" / "a.json").write_text("y" * 10)
    (out / d / f"tp-{d}-001.json").write_text("{}")
    (out / d / "de").mkdir()


def test_candidates_keep_recent_pinned_and_tp_files(ar, tmp_path):
    out = tmp_path / "output"
    for d in ("2026-12-01", "2026-12-10", "2026-05-18"):
        _day(out, d)
    (out / "_translate_cache").mkdir()
    got = ar.candidates(out, 7, date(2026, 12, 15), pinned={"2026-05-18"})
    assert [f"{p.parent.name}/{p.name}" for p in got] == ["2026-12-01/_state", "2026-12-01/_debug"]


def test_move_copies_verifies_and_deletes_only_state(ar, tmp_path):
    out, arch = tmp_path / "output", tmp_path / "arch"
    _day(out, "2026-12-01")
    for p in ar.candidates(out, 7, date(2026, 12, 15), pinned=set()):
        ar.move_one(p, arch, dry=False)
    assert not (out / "2026-12-01" / "_state").exists()
    assert (out / "2026-12-01" / "tp-2026-12-01-001.json").exists()
    assert (out / "2026-12-01" / "de").is_dir()
    assert (arch / "2026-12-01" / "_state" / "run-x" / "bus.json").read_text() == "x" * 100
    assert not list(arch.rglob("*.partial"))


def test_dry_run_moves_nothing(ar, tmp_path):
    out, arch = tmp_path / "output", tmp_path / "arch"
    _day(out, "2026-12-01")
    for p in ar.candidates(out, 7, date(2026, 12, 15), pinned=set()):
        ar.move_one(p, arch, dry=True)
    assert (out / "2026-12-01" / "_state").exists() and not arch.exists()


def test_unmounted_volume_is_refused(ar, tmp_path):
    # A plain directory is not a mount point: never write "to the disk" then.
    reason = ar.check_access(tmp_path / "v" / "arch", tmp_path / "v")
    assert reason and "not mounted" in reason
    assert not (tmp_path / "v").exists()


def test_pinned_dates_found_in_repo(ar):
    assert "2026-05-18" in ar.pinned_dates()
