#!/bin/zsh
# Independent Wire — intraday collector window (Mac Mini runner).
# Invoked by launchd (org.independent-wire.collector) at 10/14/18/22/02/04 local.
#
# Day and evening windows (10/14/18/22) only fetch. The heavy local MADLAD translation prewarm
# (~10 GB RAM, 10-30 min per window) runs in the night windows only (02/04,
# `--prewarm store`: catch up every uncached non-Latin item of the store, no new
# chunk after 05:30) so the Mac mini stays usable during the day and the 06:00
# run is never raced. IW_COLLECTOR_DAY_PREWARM=1 in .env restores the old
# per-window delta prewarm in the day windows.
#
# Deterministic, fetch-only: fetch the RSS delta and dedup-append it into the
# NEXT 06:00 run's store (raw/{target}/feeds.json). NO git pull, NO uv sync, NO
# publish, NO push — a collector failure must never endanger the 06:00 main run.
# The collector has its OWN LaunchAgent and log; missed windows are self-healing:
# the next window (or the 06:00 final delta fetch) picks up the items.
set -euo pipefail

# Repo root from this script's own location (${0:A} absolutises + resolves
# symlinks; :h:h climbs <repo>/scripts/collector_run.sh -> <repo>). Same idiom
# as daily_run.sh so the wrapper is portable.
SCRIPT_PATH="${0:A}"
REPO="${SCRIPT_PATH:h:h}"
UV="$HOME/.local/bin/uv"
LOGDIR="$HOME/iw-logs"
mkdir -p "$LOGDIR"
# Wrapper-level (launchd) trail, one file per day appended by every window. The
# per-window data line (fetched / new-after-dedup / wall) is written separately
# by fetch_feeds.py into collector-{target-date}.log.
LOG="$LOGDIR/collector-run-$(date +%F).log"

export PATH="$HOME/.local/bin:/usr/bin:/bin:/usr/sbin:/sbin"
cd "$REPO"

# --- Branch guard -----------------------------------------------------------
# launchd builds whatever branch is checked out (leftover-checkout hazard hit
# the daily runner 3x). The collector writes the raw/ store the 06:00 run reads,
# so a broken feature-branch fetch could corrupt it. Refuse unless main is
# checked out; NEVER auto-checkout. A skip is self-healing (the delta defers to
# the next window / the 06:00 fetch), so exit 0 — not a failure to retry-storm.
CURRENT_BRANCH="$(git rev-parse --abbrev-ref HEAD 2>/dev/null || echo UNKNOWN)"
if [[ "$CURRENT_BRANCH" != "main" ]]; then
  echo "$(date) SKIP collector: branch '$CURRENT_BRANCH' != main (no fetch)" \
    | tee -a "$LOG" >&2
  # Best-effort ping (TASK-ABORT-NOTIFY). A skipped window is self-healing, but
  # a branch left checked out skips EVERY window until someone notices — and
  # the 06:00 run will refuse for the same reason. Exits 0 whatever happens.
  zsh "$REPO/scripts/notify.sh" "collector_run.sh" \
    "SKIP: branch '$CURRENT_BRANCH' != main — no fetch this window." \
    2>>"$LOG" || true
  exit 0
fi

# Load .env if present so an enabled IW_CLUSTER_TRANSLATE (+ CT2 dir / spiece)
# reaches the Phase-3 prewarm. Fetch itself needs no keys; a missing .env is fine
# and the flag stays unset -> prewarm no-op.
if [[ -f .env ]]; then
  set -a; source .env; set +a
fi

# --- Network preflight (TASK-RUNNER-PREFLIGHT) -----------------------------
# The network check only — no credit calls on a fetch-only window. A dead
# network or exhausted ephemeral ports skip the window loudly (log + ping);
# like the branch guard, a skip is self-healing, so exit 0.
PREFLIGHT_RC=0
zsh "$REPO/scripts/preflight.sh" collector "collector_run.sh" "$LOG" || PREFLIGHT_RC=$?
if (( PREFLIGHT_RC == 3 )); then
  exit 0
fi

# Day/night split of the MADLAD prewarm (2026-12-15). Hours 00-05 = night; the 22:00
# window only fetches so the Mac mini stays free in the evening (Deniz).
HOUR="$(date +%H)"
if (( 10#$HOUR < 6 )); then
  PREWARM_MODE=store
elif [[ "${IW_COLLECTOR_DAY_PREWARM:-0}" == "1" ]]; then
  PREWARM_MODE=delta
else
  PREWARM_MODE=off
fi

{
  echo "===== collector window — $(date) — branch=$CURRENT_BRANCH — prewarm=$PREWARM_MODE ====="
  "$UV" run python scripts/fetch_feeds.py --collector-window --prewarm "$PREWARM_MODE"
  echo "===== collector window done — $(date) ====="
} >> "$LOG" 2>&1
