#!/bin/zsh
# Neue Seite unter /neu/: Kurzfassungen des Tages, Seitenbau, Push. Läuft in einer eigenen Kopie des Repos.
#
#   zsh newsite/neu_run.sh [--no-push] [DATUM]
#
# Die Produktion (IW_PROD, Vorgabe ~/iw/independent-wire) wird nur gelesen. Der Lauf beginnt erst, wenn dort der
# Morgenlauf SUCCESS gemeldet hat, die Übersetzung zu Ende ist und kein Job mehr läuft. Gepusht werden nur
# site/neu und data/.
set -uo pipefail

REPO="${0:A:h:h}"
PROD="${IW_PROD:-$HOME/iw/independent-wire}"
LOGDIR="$HOME/iw-logs"
export PATH="$HOME/.local/bin:/usr/bin:/bin:/usr/sbin:/sbin"
PUSH=1
[[ "${1:-}" == "--no-push" ]] && { PUSH=0; shift; }
DAY="${1:-$(date +%F)}"
LOG="$LOGDIR/neu-$DAY.log"
mkdir -p "$LOGDIR"
exec >> "$LOG" 2>&1
echo "===== neu $DAY — $(date) ====="

[[ "$REPO" == "${PROD:A}" ]] && { echo "ABBRUCH: läuft im Produktionsordner"; exit 1; }
LOCK="$REPO/state/neu.lock"
mkdir -p "$REPO/state"
if ! mkdir "$LOCK" 2>/dev/null; then echo "ABBRUCH: ein anderer Lauf ist aktiv ($LOCK)"; exit 1; fi
trap 'rmdir "$LOCK" 2>/dev/null' EXIT
warn() { NOTIFY_KIND=warn zsh "$PROD/scripts/notify.sh" "neu_run.sh" "$1" || true; }

busy() {
  local p
  for p in scripts/run.py scripts/translate_de.py scripts/daily_run.sh scripts/fetch_feeds.py scripts/publish scripts/archive_outputs.py; do
    pgrep -f "$p" >/dev/null && return 0
  done
  return 1
}
ready() {
  grep -q "===== SUCCESS — $DAY" "$LOGDIR/run-$DAY.log" 2>/dev/null &&
    grep -q "===== translate_de exit" "$LOGDIR/translate_de-$DAY.log" 2>/dev/null && ! busy
}
# Höchstens vier Stunden warten, damit nie zwei Tage ineinanderlaufen.
for i in {1..48}; do ready && break; sleep 300; done
if ! ready; then
  echo "ABBRUCH: Morgenlauf oder Übersetzung für $DAY nicht fertig"
  warn "WARN: /neu/ für $DAY nicht gebaut, Morgenlauf oder Übersetzung fehlt."
  exit 1
fi

cd "$REPO" || exit 1
[[ "$(git rev-parse --abbrev-ref HEAD)" == "main" ]] || { echo "ABBRUCH: nicht auf main"; exit 1; }
git pull --rebase --autostash origin main || { echo "ABBRUCH: pull"; warn "WARN: /neu/: git pull fehlgeschlagen."; exit 1; }
# Schlüssel nur für die Dauer dieses Prozesses, aus der vorhandenen Datei der Produktion.
set -a; source "$PROD/.env"; set +a
PY="${IW_NEU_PYTHON:-$PROD/.venv/bin/python}"

RC=0
"$PY" -m newsite.brief.run --packages "$PROD/output" --date "$DAY" --out data/brief --state state/brief \
  --themes data/themes.json --final --budget "${IW_NEU_BUDGET_USD:-1.5}" || RC=$?
(( RC )) && warn "WARN: /neu/ $DAY: eine Kurzfassung oder ein Prüfschritt ist ausgefallen, siehe iw-logs/neu-$DAY.log."

# Auch ohne Kurzfassung bauen: Das Dossier erscheint dann mit der bisherigen Zusammenfassung.
BRC=0
"$PY" -m newsite.build --packages "$PROD/output" --briefs data/brief --themes data/themes.json \
    --out site/neu --base /neu --since "${IW_NEU_SINCE:-2026-12-22}" --preview || BRC=$?
(( BRC == 2 )) && warn "WARN: /neu/ $DAY: einzelne Dossiers fehlen, siehe iw-logs/neu-$DAY.log."
if (( BRC != 0 && BRC != 2 )); then
  echo "ABBRUCH: Seitenbau"; warn "WARN: /neu/ $DAY: Seitenbau fehlgeschlagen, nichts gepusht."; git checkout -- site/neu 2>/dev/null; exit 1
fi

if (( PUSH )); then
  git add site/neu data
  if git diff --cached --quiet; then echo "keine Änderungen"; else
    git commit -q -m "content(site/neu): Vorschau $DAY"
    git push origin main || { git pull --rebase origin main && git push origin main; } || { warn "WARN: /neu/ $DAY: Push fehlgeschlagen."; exit 1; }
    echo "gepusht"
  fi
fi
echo "===== neu fertig $DAY — $(date) ====="
exit $RC
