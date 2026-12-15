# Intraday Collector

Spreads the day's **deterministic pre-work** (RSS delta fetch, dedup-on-append,
and — when translation is enabled — MADLAD prewarm of new non-Latin titles)
across six collector windows instead of one 06:00 pass. Publication stays **1×/day**;
curation (LLM topic discovery) stays a **single pass at 06:00**. Intraday states
have no consumer — nothing publishes between runs.

Spec: `BACKLOG-INTRADAY-COLLECTOR.md` (Design sketch + Invariants apply verbatim).

## What it does

- **Schedule (local):** windows at **10:00 / 14:00 / 18:00 / 22:00 / 02:00 / 04:00**
  (04:00 added 2026-12-15). The **06:00** slot is the main run
  (`org.independent-wire.daily`), which performs the final delta fetch itself —
  no collector/main-run collision.
- **Append-only day store** at `raw/{target-date}/feeds.json` — the *same* file
  the 06:00 run reads. Each window fetches the last-24h delta and dedup-appends
  it (URL, else source+title; deterministic Python — no LLM touches the store).
  Every entry carries an additive `first_seen` ISO timestamp (set once, on first
  append), enabling future narrative tracking without redesign.
- **Store is scoped to exactly ONE production run**, keyed by the target run
  date. Windows at/after 06:00 collect into *tomorrow's* store (10:00/14:00/
  18:00/22:00 → next day); the pre-dawn **02:00** window collects into *today's*
  06:00 run. After the 06:00 run consumes the store, a fresh one begins.
- **Translation prewarm (Phase 3, flag-gated, night-only since 2026-12-15):**
  when `IW_CLUSTER_TRANSLATE` is set (it is, in production), MADLAD translates
  non-Latin titles into the exact cache the 06:00 sidecar reads
  (`output/_translate_cache/google__madlad400-3b-mt.json`), instead of one
  ~24.7 GB 06:00 peak. MADLAD needs ~10 GB RAM and 10–30 min per window, which
  blocked the Mac mini during the day and evening, so `collector_run.sh` picks the mode by
  the hour (`fetch_feeds.py --prewarm`):
  - **10 / 14 / 18 / 22 → `off`:** fetch only (seconds).
  - **02 / 04 → `store`:** night catch-up of every not-yet-cached non-Latin
    item in the whole target store, in chunks of 100. No new chunk starts after
    **05:30** (`IW_PREWARM_DEADLINE`), so the 06:00 run never races a prewarm;
    whatever is left is translated by the 06:00 sidecar exactly as before.
    Typical load: 02:00 ≈ 1.5–2 h (the backlog of 10–02), 04:00 ≈ 5–15 min.
    Only one catch-up runs at a time (file lock next to the cache): if 02:00 is
    still busy at 04:00, the 04:00 window fetches only and its items go to the
    06:00 sidecar.
  - `IW_COLLECTOR_DAY_PREWARM=1` restores the old per-window `delta` prewarm in
    the day and evening windows. Flag unset → no prewarm at all.

## Failure isolation & self-healing

- **Own LaunchAgent**, separate from `daily_run.sh`: a collector failure can
  never endanger the main run. The collector does **no** git pull / uv sync /
  publish / push — it only fetches into the store.
- **Missed windows self-heal:** the next window (or the 06:00 final delta fetch)
  picks up the items. A thin or empty night delta is a cheap no-op.
- **Branch guard:** `collector_run.sh` refuses to run unless `main` is checked
  out (same leftover-checkout hazard as the daily runner), and never
  auto-checkouts. A skip is a deliberate `exit 0`, not a retry-storm.
- **Corrupt store tolerated:** `load_store()` returns `[]` on an unreadable
  store, so a bad window rewrites it from fetch rather than crashing.
- **Concurrent-window safety:** the store write happens in the first seconds of
  a window (seconds), so windows never overlap on `undated_seen.json` or the
  store. The translation cache is written by one catch-up at a time (lock),
  and no catch-up chunk starts after 05:30, so the 06:00 run never races it.

## Logs

- Wrapper (launchd) trail: `~/iw-logs/collector-run-YYYY-MM-DD.log`.
- Per-window data line (target, fetched, new-after-dedup, wall) and the prewarm
  line (`prewarm [22:00] mode=store: … pending=… findings_fresh=… left_for_0600=…`):
  `~/iw-logs/collector-{target-date}.log`.
- launchd stdout/stderr: `/tmp/iw-collector.{out,err}`.

## Install / uninstall (Deniz — manual, its own landing window)

Activation is **not** automated. The plist ships in `scripts/`; install it only
when the collector is ready to go live (its own one-production-change window).

The collector is live since July 2026; the plist is a symlink into `scripts/`. After a
schedule change in the plist, reload it while no window is running
(`launchctl unload …plist && launchctl load -w …plist`).

```sh
# Install (symlink so repo edits track through; then load without RunAtLoad):
ln -sf ~/iw/independent-wire/scripts/org.independent-wire.collector.plist \
       ~/Library/LaunchAgents/org.independent-wire.collector.plist
launchctl load -w ~/Library/LaunchAgents/org.independent-wire.collector.plist

# Status / run one window now (a REAL fetch into the target store):
launchctl list | grep independent-wire
launchctl start org.independent-wire.collector

# Uninstall:
launchctl unload -w ~/Library/LaunchAgents/org.independent-wire.collector.plist
rm ~/Library/LaunchAgents/org.independent-wire.collector.plist
```

## Manual invocation (testing)

Always point `--raw-root` at a throwaway dir — a stray write into the real
`raw/{tomorrow}/feeds.json` would contaminate the next production run.

```sh
uv run python scripts/fetch_feeds.py --collector-window \
  --raw-root /tmp/collector-smoke --run-date 2026-07-08 \
  --log-dir /tmp/collector-smoke-logs --window-label TEST
```
