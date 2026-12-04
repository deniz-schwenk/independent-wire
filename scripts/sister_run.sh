#!/bin/zsh
# Independent Wire — Ollama SISTER run (feat/ollama-sister, ~/iw-ollama-sister).
#
# Re-computes a production day entirely on Ollama Cloud for side-by-side judging.
# Production is READ ONLY here: its run-state is COPIED into this clone's own
# output/; nothing is published, committed or pushed; no git command runs.
#
# Two arms per day, both from the production snapshots so inputs are identical:
#   run-level arm : CuratorTopicDiscoveryStage .. select_topics  (curator + editor)
#   topic arm     : HydrationPhase1Stage .. end, on production's 3 selected topics
#
# Usage: sister_run.sh [YYYY-MM-DD] [--no-wait] [--topic N] [--arm run|topic|both]
set -uo pipefail

SCRIPT_PATH="${0:A}"
REPO="${SCRIPT_PATH:h:h}"
PROD="$HOME/iw/independent-wire"
UV="$HOME/.local/bin/uv"
export PATH="$HOME/.local/bin:/usr/bin:/bin:/usr/sbin:/sbin"

DATE="$(date +%F)"; WAIT=1; TOPIC=""; ARM="both"
while (( $# )); do
  case "$1" in
    --no-wait) WAIT=0 ;;
    --topic) shift; TOPIC="$1" ;;
    --arm) shift; ARM="$1" ;;
    20??-??-??) DATE="$1" ;;
    *) echo "unknown arg $1" >&2; exit 2 ;;
  esac
  shift
done

LOGDIR="$HOME/iw-logs"; mkdir -p "$LOGDIR"
LOG="$LOGDIR/sister-run-$DATE.log"
export IW_OLLAMA_CALL_LOG="$LOGDIR/sister-calls-$DATE.jsonl"
exec >>"$LOG" 2>&1
echo "===================================================="
echo "Ollama sister run — $DATE — $(date) — arm=$ARM topic=${TOPIC:-all}"

# Hard isolation checks: this must be the sister clone, never production.
if [[ "$REPO" == "$PROD" ]]; then echo "ABORT: running inside production checkout"; exit 1; fi
cd "$REPO" || exit 1
if [[ ! -f .env ]] || ! grep -q '^IW_LLM_BACKEND=ollama' .env; then
  echo "ABORT: sister .env missing IW_LLM_BACKEND=ollama"; exit 1
fi
set -a; source .env; set +a

# Gate: production run SUCCESS and German translation finished, so we never
# share the account-wide 3-request Ollama limit with production.
if (( WAIT )); then
  deadline=$(( $(date +%s) + 3*3600 ))
  while true; do
    if grep -q "SUCCESS — $DATE" "$LOGDIR/run-$DATE.log" 2>/dev/null \
       && grep -q "translate_de exit" "$LOGDIR/translate_de-$DATE.log" 2>/dev/null; then
      echo "gate open: production SUCCESS + translation finished — $(date)"; break
    fi
    if grep -q "FAILED — $DATE\|ABORT — daily_run.sh — $DATE" "$LOGDIR/run-$DATE.log" 2>/dev/null; then
      echo "production run failed/aborted for $DATE — sister skips the day"; exit 0
    fi
    if (( $(date +%s) > deadline )); then echo "gate timeout — skipping $DATE"; exit 0; fi
    sleep 120
  done
fi

SRC_STATE="$(ls -dt "$PROD/output/$DATE/_state"/run-* 2>/dev/null | head -1)"
if [[ -z "$SRC_STATE" ]]; then echo "ABORT: no production state for $DATE"; exit 1; fi
DST="$REPO/output/$DATE"
mkdir -p "$DST"

copy_state() {
  rm -rf "$DST/_state"
  mkdir -p "$DST/_state"
  /usr/bin/rsync -a "$SRC_STATE" "$DST/_state/"
  # keep production's stage log apart so the sister log starts clean
  # raw feeds of the day (read by attach_hydration_urls_*), copied read-only
  if [[ -d "$PROD/raw/$DATE" ]]; then
    mkdir -p "$REPO/raw/$DATE"; /usr/bin/rsync -a "$PROD/raw/$DATE/" "$REPO/raw/$DATE/"
  fi
  mv "$DST/_state/${SRC_STATE:t}/run_stage_log.jsonl" "$DST/_state/${SRC_STATE:t}/prod_run_stage_log.jsonl" 2>/dev/null
}

RC=0
if [[ "$ARM" == "run" || "$ARM" == "both" ]]; then
  echo "[run-level arm] curator + editor on Ollama — $(date)"
  copy_state
  IW_OLLAMA_RUN_BUDGET_USD="${IW_OLLAMA_RUN_BUDGET_USD_RUNLEVEL:-0.80}" \
    "$UV" run --no-sync python scripts/run.py --hydrated --reuse "$DATE" \
      --from CuratorTopicDiscoveryStage --to select_topics --force || RC=$?
  rm -rf "$DST/_runlevel_state"; mv "$DST/_state" "$DST/_runlevel_state"
  echo "[run-level arm] exit $RC — $(date)"
fi

if [[ "$ARM" == "topic" || "$ARM" == "both" ]]; then
  echo "[topic arm] production topics, HydrationPhase1 -> end on Ollama — $(date)"
  copy_state
  rm -f "$DST"/tp-*.json "$DST"/tp-*.html
  TOPIC_ARGS=(); [[ -n "$TOPIC" ]] && TOPIC_ARGS=(--topic "$TOPIC")
  TRC=0
  IW_OLLAMA_RUN_BUDGET_USD="${IW_OLLAMA_RUN_BUDGET_USD_TOPIC:-3.00}" \
    "$UV" run --no-sync python scripts/run.py --hydrated --reuse "$DATE" \
      --from HydrationPhase1Stage --force "${TOPIC_ARGS[@]}" || TRC=$?
  echo "[topic arm] exit $TRC — $(date)"
  (( TRC )) && RC=$TRC
fi

echo "===== sister run done — $DATE — rc=$RC — $(date) ====="
exit $RC
