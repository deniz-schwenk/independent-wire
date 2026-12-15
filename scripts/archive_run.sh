#!/bin/zsh
# Independent Wire — move old run state to the external disk (Mac Mini runner).
# Invoked by launchd (org.independent-wire.archive) daily at 12:30, well after
# the morning run and its German translation. See scripts/archive_outputs.py.
#
# Deliberately NOT part of daily_run.sh: the production run must never depend
# on the external disk. A missing disk, a missing macOS permission or a busy
# pipeline only skips this job (exit 0 to launchd); the next day catches up.
set -uo pipefail

SCRIPT_PATH="${0:A}"
REPO="${SCRIPT_PATH:h:h}"
LOGDIR="$HOME/iw-logs"
mkdir -p "$LOGDIR"
LOG="$LOGDIR/archive-$(date +%F).log"
export PATH="/usr/bin:/bin:/usr/sbin:/sbin"
cd "$REPO"

# Optional overrides (IW_ARCHIVE_VOLUME / IW_ARCHIVE_KEEP_DAYS) live in .env.
if [[ -f .env ]]; then
  set -a; source .env; set +a
fi

RC=0
"$REPO/.venv/bin/python" scripts/archive_outputs.py >> "$LOG" 2>&1 || RC=$?
if (( RC == 1 )); then
  NOTIFY_KIND=warn zsh "$REPO/scripts/notify.sh" "archive_run.sh" \
    "WARN: archiving old run data to the external disk failed — see iw-logs/archive-$(date +%F).log" || true
elif (( RC == 2 )) && grep -q "not mounted\|no answer\|not writable" "$LOG"; then
  NOTIFY_KIND=warn zsh "$REPO/scripts/notify.sh" "archive_run.sh" \
    "WARN: external disk not usable, old run data stays on the internal disk today: $(grep -h 'SKIP' "$LOG" | tail -1 | cut -c1-200)" || true
fi
exit 0
