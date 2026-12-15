# Mac Mini Production Runner

How the daily pipeline runs unattended on the Mac Mini, and how to reproduce or
manage the setup. Established 2026-06-02; updated 2026-12-15 (Ollama backend,
night-only MADLAD prewarm, external archive disk).

## Architecture (two-machine)

- **MacBook Air** = development. Work happens here with the Architect; commits push to `main`.
- **Mac Mini** = production runner. Always on. Each day it pulls `main`, produces the
  three Topic Packages, publishes, and commits/pushes **only `site/`** (and `site/de/`
  from the German translation). It never originates code changes.

This separation keeps development and production from colliding: the Mini's daily
`site/` commits and the Air's code commits touch different files.

## Paths & toolchain (Mini)

- Repo: `~/iw/independent-wire` (must stay on `main`; the runners refuse any other branch)
- Logs: `~/iw-logs/` (run, translation, collector, archive, Ollama call logs and ledger)
- Package manager: `uv` at `~/.local/bin/uv` (installed via `curl -LsSf https://astral.sh/uv/install.sh | sh`)
- Python: 3.11.x, managed by `uv` (project requires `>=3.11`); `uv sync` installs it and all deps from `uv.lock`
- Secrets: `~/iw/independent-wire/.env` (gitignored). Required:
  `OLLAMA_API_KEY` (every LLM call when `IW_LLM_BACKEND=ollama`, web search, the German
  translation), `OPENROUTER_API_KEY` and `DEEPSEEK_API_KEY` (the OpenRouter configuration,
  which is the automatic fallback — see *LLM backend* below).
  NOTE: the code reads `os.environ` directly (no python-dotenv), so `daily_run.sh`
  sources `.env` into the environment before running anything.
- Local MADLAD model for the clustering translation sidecar:
  `scratch/madlad/madlad400-3b-mt-ct2-int8` (`IW_CLUSTER_TRANSLATE_CT2_DIR`).

## Git push auth (SSH deploy key)

The Mini authenticates to GitHub with a **repo-scoped deploy key** (not an account key —
the machine's GitHub login is `shivenek`, which lacks write access to the
`deniz-schwenk/independent-wire` repo; a deploy key is attached to the repo itself and
sidesteps that).

- Key: `~/.ssh/iw_deploy` (ed25519, no passphrase — required for unattended use)
- SSH host alias in `~/.ssh/config`:
  ```
  Host github.com-iw
    HostName github.com
    User git
    IdentityFile ~/.ssh/iw_deploy
    IdentitiesOnly yes
  ```
- Remote: `git@github.com-iw:deniz-schwenk/independent-wire.git`
- The **public** key (`~/.ssh/iw_deploy.pub`) is registered on the repo:
  GitHub → repo → Settings → Deploy keys → with **"Allow write access"** checked.
- Local git identity on the Mini: `shivenek <57815225+deniz-schwenk@users.noreply.github.com>`
  (`git config --local`).

## Previous-coverage bootstrap (follow-up mechanic)

The Editor's follow-up links come from `_scan_previous_coverage` (in
`src/stages/run_stages.py`), which reads local `output/{date}/tp-*.json` for the last
7 days. Because `output/` is gitignored, a fresh clone has no history. One-time bootstrap:
copy the last ~7 days of `output/{date}/` from the Air into the Mini's `output/`.
After ~7 days of its own runs the Mini is self-sustaining and never needs the Air for this.

`publish.py` rebuilds `index.html`, `feed.xml` and `sitemap.xml` from **every**
`output/{date}/tp-*.json` on disk, so the TP files (and `de/`) must never leave
`output/` — the archive job below moves only `_state/` and `_debug/`.

## Daily flow — `scripts/daily_run.sh` (06:00)

Deterministic, no LLM-orchestration. Steps, logged to `~/iw-logs/run-YYYY-MM-DD.log`
(the English run's last line is `SUCCESS` or `FAILED`; the translation follows):

- Guards: branch must be `main`; a stale `.git/index.lock` is removed only when provably abandoned.
0. `scripts/preflight.sh`           (network, OpenRouter credits, DeepSeek balance;
   aborts before spending if OpenRouter is below the hard floor in `config/preflight.json`)
1. `git pull --rebase origin main`  (latest code from the Air)
2. `uv sync --extra dev --extra multilingual --extra telegram`
3. `scripts/fetch_feeds.py`         (final RSS delta → `raw/{date}/feeds.json`)
   - Ollama gate `scripts/ollama_gate.py` (only with `IW_LLM_BACKEND=ollama`, see below)
4. `scripts/run.py --hydrated`      (the pipeline)
5. `scripts/publish.py`             (TP-JSON → `site/` HTML, index, feed, sitemap)
6. `git add site/` (explicit) → commit if changed → `git push origin main`
- Chained, non-fatal: `scripts/translate_de_run.sh` (German edition → `site/de/`, own
  commit + push, log `~/iw-logs/translate_de-YYYY-MM-DD.log`).

Typical timing on Ollama (December 2026): English `SUCCESS` around 07:00–07:50, German
translation done ~10 min later.

It sets its own `PATH` and sources `.env` because launchd runs with a minimal environment.

NOTE on first run after a template change: `publish.py` re-renders the last several days
of TPs with the current code. A render/template change therefore re-renders older pages
and commits those diffs on the next run. This is expected, not an error.

## LLM backend — Ollama Cloud with OpenRouter fallback (since 2026-12-15)

`IW_LLM_BACKEND=ollama` in `.env` serves every agent from Ollama Cloud
(`src/ollama_backend.py`, model map there). Before step [4/6] the gate
(`scripts/ollama_gate.py`) decides per morning:

- OK → the run uses Ollama. Spend is estimated per call (`~/iw-logs/ollama-calls-<date>.jsonl`)
  and summed per billing cycle in `~/iw-logs/ollama-ledger.jsonl` (`src/ollama_ledger.py`).
- Key missing, ollama.com unreachable, or the cycle estimate at the hard limit → the variable
  is dropped and the run uses the unchanged OpenRouter configuration. The translation then
  skips its Ollama steps. Limits: `config/preflight.json` (`ollama_budget_soft_usd` 45,
  `ollama_budget_hard_usd` 55, `ollama_cycle_start_day` 4 = subscription renewal day).
- Rollback: delete the `IW_LLM_BACKEND` line from `.env`.

**Newest DeepSeek build, automatically.** Ollama publishes DeepSeek builds as dated tags
(`deepseek-v4.1-flash:1017`, `:1214`, …). The undated names do not follow the newest build
(on 2026-12-15 bare `deepseek-v4.1-flash` was still the September build and the local
alias `deepseek-v4.1-flash:cloud` the 1017 build). So the gate also resolves, once per
morning, the newest dated tag of `deepseek-v4.1-flash` and `deepseek-v4-pro` from
`https://ollama.com/api/tags`, adopts a new tag only after a one-token probe answers, and
writes `~/iw-logs/ollama-models.json` (`src/ollama_models.py`). The pipeline and the
translation (`<tag>-cloud` through the local daemon) read that file; no `ollama pull` is
needed for cloud models. A switch is logged (`[ollama models] switched …`) and pinged.
Off switch: `IW_OLLAMA_MODEL_AUTOUPDATE=0`; delete the state file to return to the pins
(1017 / 0813). GLM models change by name (glm-5.4 → glm-5.5), which stays a deliberate
code change in `MODEL_MAP`.

## Scheduler — launchd

| Agent | When | What |
|---|---|---|
| `org.independent-wire.daily` | 06:00 | `scripts/daily_run.sh` (above) |
| `org.independent-wire.collector` | 10, 14, 18, 22, 02, 04 | `scripts/collector_run.sh` — RSS delta into the next run's store; MADLAD prewarm only in the night windows (22/02/04), see `docs/INTRADAY-COLLECTOR.md` |
| `org.independent-wire.registry-shadow` | 07:30 | `scratch/registry-shadow/run_shadow.sh` (read-only shadow ledger) |
| `org.independent-wire.archive` | 12:30 | `scripts/archive_run.sh` — moves old `_state/` + `_debug/` to the external disk (below) |

Not loaded (plists kept for reference): `org.independent-wire.ollama-sister` (comparison
window 5.–12.12.2026, ended), `org.independent-wire.d2-corpus`, and the `*.disabled` files.

- Plists: `~/Library/LaunchAgents/`; the collector and archive plists are symlinks into `scripts/`.
- launchd stdout/stderr: `/tmp/iw-launchd.{out,err}`, `/tmp/iw-collector.{out,err}`,
  `/tmp/iw-archive.{out,err}`; the real logs are in `~/iw-logs/`.
- **No pmset wake needed:** the Mini does not sleep (`pmset -g` → `sleep 0`).

Management:
- Status:  `launchctl list | grep independent-wire`
- Run now (triggers a REAL run): `launchctl start org.independent-wire.daily`
- Disable: `launchctl unload ~/Library/LaunchAgents/org.independent-wire.daily.plist`
- Re-enable: `launchctl load -w ~/Library/LaunchAgents/org.independent-wire.daily.plist`
- After changing a plist's schedule: `launchctl unload <plist> && launchctl load -w <plist>`
  (only while that job is not running).

## Disk space — external archive (`AI-DATA`)

Each run adds ~225 MB to `output/{date}/`, about 95 % of it the bus snapshots
(`_state/`, ~135 MB) and debug dumps (`_debug/`, ~25 MB). Production never reads
them after the run, so `scripts/archive_outputs.py` (daily 12:30 via `archive_run.sh`)
moves `_state/` and `_debug/` of days older than **7 days** to
`/Volumes/AI-DATA/independent-wire/output-archive/<date>/` — copy with `ditto`, verify
file count and bytes, then delete the source. Everything else stays where it is.

Why not run the pipeline on the external disk: the 06:00 run must not depend on a disk
that can be unplugged, unmounted or asleep, nor on a macOS "access removable volume"
permission prompt that nobody answers at 06:00. With the archive job a missing disk only
postpones archiving (log + ping), never a run.

Safety rules in the job: the volume must be a real mount point (otherwise nothing is
written, so `/Volumes/AI-DATA` can never silently land on the internal disk); access is
probed with a 30 s timeout; it skips while a pipeline step runs; dates whose `_state`
the repo's tests/eval scripts read by path are never moved.

- Log: `~/iw-logs/archive-YYYY-MM-DD.log`
- Dry run: `.venv/bin/python scripts/archive_outputs.py --dry-run`
- Restore one day: `ditto /Volumes/AI-DATA/independent-wire/output-archive/<date>/_state output/<date>/_state`
- Overrides in `.env`: `IW_ARCHIVE_VOLUME`, `IW_ARCHIVE_KEEP_DAYS`.
- The weekly outlet-registry audit (`scripts/audit_outlet_registry.py`) also reads the
  archive when the disk is mounted.

## Report layer — Hermes + Claude Code (07:00)

A separate scheduler (Hermes) runs at 07:00 and invokes Claude Code in print mode
(`claude -p ... --max-turns 10`) with workdir = the repo, to read that day's log +
produced TP JSONs + `git log`, then deliver a short German report via Telegram. The
prompt instructs: **report only, never commit code fixes** — real errors go in the
report and are fixed on the Air, not patched autonomously overnight. (Hermes' own auth
context avoids the unsolved question of whether `claude -p` works headless under launchd
with a subscription rather than an API key.) Note: since the Ollama switch the English
run can finish after 07:00.

## Reproduce from scratch (Mini)

1. `git clone git@github.com-iw:deniz-schwenk/independent-wire.git ~/iw/independent-wire`
   (after the SSH deploy key + `~/.ssh/config` alias are in place)
2. `cd` in; `~/.local/bin/uv sync --extra dev --extra multilingual --extra telegram`
3. `cp .env.example .env` and set `OLLAMA_API_KEY`, `OPENROUTER_API_KEY`, `DEEPSEEK_API_KEY`,
   `IW_LLM_BACKEND=ollama`, and the MADLAD variables if the clustering translation is wanted
4. Bootstrap previous coverage (copy last 7 days of `output/{date}/` from the Air)
5. Install the launchd agents (table above) and `launchctl load -w` them
6. Point Hermes' 07:00 report job at the repo

## Open follow-ups

- Phase 2 hardening: if/when wanted, verify `claude -p` headless auth under launchd with
  the subscription, to allow a fully self-contained report job without Hermes.
