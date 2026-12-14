#!/bin/zsh
# launchd entry for org.independent-wire.ollama-sister (08:30 daily).
# sister_run.sh waits until production published AND the German translation
# finished (account-wide Ollama limit of 3), then the blind judge runs.
# Never touches production files, never runs git, never publishes.
SCRIPT_PATH="${0:A}"; REPO="${SCRIPT_PATH:h:h}"
export PATH="$HOME/.local/bin:/usr/bin:/bin:/usr/sbin:/sbin"
cd "$REPO" || exit 1
DAY="$(date +%F)"
# Comparison window agreed with Deniz on 2026-12-04: 8 days, 2026-12-05..12.
# After the last day the job unloads itself (same pattern as d2-corpus).
LAST_DAY="${IW_SISTER_LAST_DAY:-2026-12-12}"
if [[ "$DAY" > "$LAST_DAY" ]]; then
  echo "$(date) sister window ended ($LAST_DAY) — unloading" >> "$HOME/iw-logs/sister-run-$DAY.log"
  launchctl bootout "gui/$(id -u)/org.independent-wire.ollama-sister" 2>/dev/null
  exit 0
fi
zsh scripts/sister_run.sh "$DAY"
RC=$?
if ls output/"$DAY"/tp-*.json >/dev/null 2>&1; then
  "$HOME/.local/bin/uv" run --no-sync python scripts/sister_judge.py "$DAY" \
    >> "$HOME/iw-logs/sister-judge-$DAY.log" 2>&1
fi
# keep 14 days of copied run-state (each copy ~150 MB); TPs and logs are kept
find output -maxdepth 2 \( -name _state -o -name _runlevel_state \) -type d -mtime +14 \
  -exec rm -rf {} + 2>/dev/null
exit $RC
