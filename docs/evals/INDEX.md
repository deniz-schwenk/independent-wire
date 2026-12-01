# Evaluation evidence archive

Tracked, citable copies of the empirical evidence behind Independent Wire's
open-weight-model core claim: blind model-eval waves, search backtests, and
quantization / translation / fetch probes. Rescued from untracked `scratch/`
(TASK-EVIDENCE-RESCUE, 2026-07-07).

These are the **raw scoring outputs, rubrics, judge tasks, and result reports**
that back the narrative digests already tracked at `docs/*-MODEL-EVAL-*.md` and
`docs/*-EVAL-*.md`. Copy-only: the originals remain in `scratch/` (each file's
original path is listed below). Nothing here was rewritten or summarized.

**Content policy applied on copy:** no API keys / auth headers (scanned clean).
No full source-article texts — only scores, rubrics, judge prompts, and result
prose (longest embedded string across all copied JSON is 583 chars, i.e. a judge
rationale, not an article). Files that embed source-derived fulltext or raw
per-topic model I/O were **excluded** — see "Excluded" at the bottom.

Each group lead line: *what it evaluated → decision it supported (date)*.
Each artifact line: *filename — role · original path*.

---

## d2-websearch-sunset — TP-level A/B registry-only vs merge (23 pairs, 8 news days, 2026-11-24..12-01): (ii) regions, (iii) independently verified claims (deterministic) + (i) perspective breadth (46 blind Opus-subagent judgments) → **no material loss: NO — all three metrics FAIL on all pairs** ((i) PASS at exactly 60.0 % on the 20 MODEL-MATCHED pairs); verdict only, sunset decision is the owner's (2026-12-01)
- `REPORT.md` — verdict table, per-pair metrics, both judgments per pair, MODEL-MATCHED sensitivity, carve-out section, statistical thinness, protocol + disclosed deviation · orig `scratch/d2-judging/REPORT.md`
- `judgments.jsonl` — 46 sealed blind judgments (X/Y labels as judged) · orig `scratch/d2-judging/judgments.jsonl`
- `SEAL.txt` — sha256 + UTC timestamp of judgments.jsonl, set before any mapping was opened · orig `scratch/d2-judging/SEAL.txt`

## registry-search-backtest — registry vs Sonar (2-arm) then + Ollama (3-arm) web-search backends: host breadth, language coverage, datedness, overlap, cost → **flip default search provider Sonar → Ollama** (QUALIFIED GO, cost-driven interim; registry = $0 endgame) (2026-07-04 → 07-06)
- `BACKTEST-3ARM-REPORT.md` — 3-arm registry/Sonar/Ollama final report + GO decision · orig `scratch/registry-shadow/BACKTEST-3ARM-REPORT.md`
- `BACKTEST-REPORT.md` — 2-arm registry-vs-Sonar (A3a) backtest report · orig `scratch/registry-shadow/BACKTEST-REPORT.md`
- `LEDGER.md` — per-run cost / query ledger · orig `scratch/registry-shadow/LEDGER.md`

## editor-model-eval — 5-arm blind editor eval (GLM-5.2, DeepSeek-V4, Sonnet-5 vs Opus-4.6 incumbent, +Opus-4.8 golden), 21 days → **editor → GLM-5.2 @ xhigh (+ Sonnet-5 fallback)** (2026-07-04)
- `ARCHITECT-DIGEST.md` — architect blind digest · orig `scratch/editor-eval/ARCHITECT-DIGEST.md`
- `ARCHITECT-VERDICTS.md` — architect per-day verdicts · orig `scratch/editor-eval/ARCHITECT-VERDICTS.md`
- `JUDGE-TASK.md` — blind judge task/prompt · orig `scratch/editor-eval/JUDGE-TASK.md`
- `RUBRIC.md` — scoring rubric · orig `scratch/editor-eval/RUBRIC.md`
- `panel_results.json` — panel win / agreement tallies · orig `scratch/editor-eval/panel_results.json`
- `deterministic_scores.json` — deterministic per-day scores (overlap / jaccard) · orig `scratch/editor-eval/deterministic_scores.json`
- `shadow_run_summary.json` — shadow-run summary + spend · orig `scratch/editor-eval/shadow_run_summary.json`

## writer-model-eval — 4-arm blind writer eval (21 topics; GLM-5.2 vs Opus-4.6 vs Sonnet-5 vs Opus-4.8 golden) → **writer → GLM-5.2 @ xhigh (+ Opus-4.6 fallback)** (2026-07-03)
- `JUDGE-TASK.md` — blind judge task/prompt · orig `scratch/writer-shadow/JUDGE-TASK.md`
- `RUBRIC.md` — scoring rubric · orig `scratch/writer-shadow/RUBRIC.md`
- `deterministic_scores.json` — per-topic deterministic scores · orig `scratch/writer-shadow/deterministic_scores.json`
- `aggregate_summary.json` — aggregate verdicts / pairwise + judge rationales · orig `scratch/writer-shadow/aggregate_summary.json`

## perspective-model-eval — 5-arm perspective eval (21 topics) → **perspective → Sonnet-5 (+ Opus-4.6 fallback)** (2026-07-04)
- `JUDGE-TASK.md` — blind judge task/prompt · orig `scratch/perspective-eval/JUDGE-TASK.md`
- `RUBRIC.md` — scoring rubric · orig `scratch/perspective-eval/RUBRIC.md`
- `deterministic_scores.json` — per-topic deterministic scores · orig `scratch/perspective-eval/deterministic_scores.json`
- `aggregate_summary.json` — aggregate + pairwise + per-topic correctness · orig `scratch/perspective-eval/aggregate_summary.json`

## qa-model-eval — QA GLM-5.2 shadow + v2 golden re-judge (63 topics) → **qa_analyze → GLM-5.2 @ xhigh (+ Sonnet-5 fallback)** (2026-07-03)
- `BACKFILL-REPORT.md` — GLM shadow backfill + v2 golden re-judge report · orig `scratch/qa-shadow/BACKFILL-REPORT.md`
- `README.md` — eval method readme · orig `scratch/qa-shadow/README.md`
- `report_summary.json` — collection / shadow status summary · orig `scratch/qa-shadow/report_summary.json`
- `aggregate_summary.json` — correctness means + verdict tallies · orig `scratch/qa-shadow/aggregate_summary.json`

## bias-model-eval — bias_language re-eval (GLM-5.2 / DeepSeek-V4-Pro / Sonnet-5 vs Opus-4.6 incumbent, +Opus-4.8) + stability gates for the split/dedup/tier/dual-judge/third-extractor progression → **KEEP Opus judge; land extract → union → judge composite** (all swap candidates failed the stability gate) (2026-07-04 → 07-05)
- `RUBRIC.md` — scoring rubric · orig `scratch/bias-eval/RUBRIC.md`
- `GATE-CRITERION.md` — stability (flip-distance) gate criterion · orig `scratch/bias-eval/GATE-CRITERION.md`
- `COMPOSITE-STABILITY-RESULT.md` — composite-split stability result · orig `scratch/bias-eval/COMPOSITE-STABILITY-RESULT.md`
- `DEDUP-FIX-STABILITY-RESULT.md` — dedup-fix stability result · orig `scratch/bias-eval/DEDUP-FIX-STABILITY-RESULT.md`
- `THIRD-EXTRACTOR-GATE-RESULT.md` — third-extractor gate result · orig `scratch/bias-eval/THIRD-EXTRACTOR-GATE-RESULT.md`
- `TIER-DUAL-JUDGE-GATE-V3-RESULT.md` — dual-judge tier gate (v3) result · orig `scratch/bias-eval/TIER-DUAL-JUDGE-GATE-V3-RESULT.md`
- `TIER-MAPPING-GATE-V2-RESULT.md` — tier-mapping gate (v2) result · orig `scratch/bias-eval/TIER-MAPPING-GATE-V2-RESULT.md`
- `gate.json` — per-arm gate scores (incumbent/glm/deepseek/sonnet5/opus48) · orig `scratch/bias-eval/gate.json`

## ds-xhigh-probe — DeepSeek-V4-Pro at reasoning xhigh vs production none on phase1 / bias / consolidator → **KEEP reasoning=none on all three** (2026-07-05)
- `REPORT.md` — xhigh-vs-none probe report + verdict · orig `scratch/ds-xhigh-probe/REPORT.md`
- `JUDGE-PHASE1.md` — phase-1 judge task · orig `scratch/ds-xhigh-probe/JUDGE-PHASE1.md`
- `JUDGE-BIAS.md` — bias judge task · orig `scratch/ds-xhigh-probe/JUDGE-BIAS.md`
- `JUDGE-CONSOLIDATOR.md` — consolidator judge task · orig `scratch/ds-xhigh-probe/JUDGE-CONSOLIDATOR.md`
- `aggregate_phase1.json` — phase-1 aggregate scores · orig `scratch/ds-xhigh-probe/aggregate_phase1.json`
- `aggregate_bias.json` — bias aggregate scores · orig `scratch/ds-xhigh-probe/aggregate_bias.json`
- `aggregate_consolidator.json` — consolidator aggregate scores · orig `scratch/ds-xhigh-probe/aggregate_consolidator.json`

## ollama-quant-probe — ollama-cloud vs OpenRouter Baidu-fp8 (GLM-5.2 & DeepSeek-V4-Pro) quant/quality parity, + `think:max` re-run → **parity → gate PROCEED (production xhigh → ollama think:max)** (2026-07-05)
- `REPORT.md` — run-1 quant/quality parity report · orig `scratch/ollama-probe/REPORT.md`
- `REPORT-MAX.md` — run-1b GLM `think:max` re-run report · orig `scratch/ollama-probe/REPORT-MAX.md`
- `JUDGE-PHASE2.md` — phase-2 judge task · orig `scratch/ollama-probe/JUDGE-PHASE2.md`
- `JUDGE-CONSOLIDATOR.md` — consolidator judge task · orig `scratch/ollama-probe/JUDGE-CONSOLIDATOR.md`
- `aggregate.json` — run-1 aggregate scores (glm / deepseek) · orig `scratch/ollama-probe/aggregate.json`
- `aggregate_max.json` — run-1b aggregate scores + latency · orig `scratch/ollama-probe/aggregate_max.json`
- `deterministic_glm.json` — per-candidate deterministic scores (GLM) · orig `scratch/ollama-probe/deterministic_glm.json`
- `deterministic_deepseek.json` — per-candidate deterministic scores (DeepSeek) · orig `scratch/ollama-probe/deterministic_deepseek.json`
- `deterministic_glmmax.json` — per-candidate deterministic scores (GLM think:max) · orig `scratch/ollama-probe/deterministic_glmmax.json`

## translation-max-probe — German `translate_de` at `think:max` vs `think:false` → **KEEP think:false** (worse on all axes + embellishes + slower) (2026-07-05)
- `REPORT.md` — think:max vs think:false report + verdict · orig `scratch/translate-max-probe/REPORT.md`
- `JUDGE-TRANSLATE.md` — translation judge task · orig `scratch/translate-max-probe/JUDGE-TRANSLATE.md`
- `aggregate_translate.json` — per-TP + overall scores · orig `scratch/translate-max-probe/aggregate_translate.json`

## fetch-quality-diag — ollama `web_fetch` vs direct HTTP + trafilatura for hydration fulltext (30 URLs) → **KEEP trafilatura** (pubdate 93% vs 57%, 1.8× faster) (2026-07-06)
- `REPORT.md` — head-to-head diagnostic report · orig `scratch/fetch-diag/REPORT.md` (`raw.json` excluded — embeds fetched article fulltext)

## madlad-clustering-shadow — MADLAD-400 CT2-int8 clustering-backend shadow + finalize (non-Latin embedding bridge) → **lift validated live; 5 enablement blockers still gate the flag (stays OFF)** (2026-07-05)
- `MADLAD-FINALIZE-REPORT.md` — backend finalize report (rebuild + backfill lift) · orig `scratch/MADLAD-FINALIZE-REPORT.md`
- `MADLAD-SHADOW-STABILITY.md` — multi-day shadow stability report · orig `scratch/MADLAD-SHADOW-STABILITY.md`

## madlad-floor-gate — do the clustering floors (0.55 assign / 0.30 pre-cluster) stay safe under MADLAD translation for the non-Latin languages never in the May calibration (ar/zh/ja/th/bn/ne)? + Latin native baseline → **GO ×6 (zh/ja GO\* single-day); measurement only, no flag flipped** (2026-07-10)
> Authored gate (not a scratch copy): the harness is git-tracked at `tools/madlad_floor_eval/`; raw distributions / translation maps / per-batch labels stay in gitignored `scratch/floor-eval/`.
- `REPORT.md` — full report: P0 calibration reproduction (13/13 PASS), P1 blind labelset, P2 per-language GO/NO-GO with raw distributions, P3 Latin native baseline
- `labels/{ar,zh,ja,th,bn,ne}.json` — 780 blind on/off-topic labels (130/lang), Opus-4.8 spawned-subagent judges, native-text-only (circularity guard)
- `labels/architect_review_sample.json` + `labels/architect_blind_review.json` — 79-pair 10 % stratified blind re-review by the Architect subagent → 79/79 agreement, κ=1.0, PASS
- `labels/_meta.json` — per-language counts, seed 20260707, method

> **September mirror (TASK-EVALS-MIRROR, 2026-09-24).** The six groups below are copy-only mirrors of gitignored `scratch/eval/` and `scratch/audit/` evidence, curated under the same content policy (no keys; longest embedded string 692 chars, a judge fabrication charge). Relative paths *inside* the copied reports (`reports/…`, `logs/…`) name the original scratch layout; the copied file sits flat in its group folder. Per-group unarchived material is noted on the lead line and listed under "Excluded".

## glm53-prose — glm-5.2 prose stages (editor / writer / qa_analyze / hydration_phase2) vs glm-5.3 @ high (H), glm-5.3 @ max (M), glm-5.3-flash @ max (F_M); batch 1 + F_M addendum on 09-06/07/08, then two pre-registered cold confirmations on fresh days → **hydration_phase2 → glm-5.3-flash @ max: CONFIRMED** (18 instances, 2 batches, no case lost); **qa_analyze → glm-5.3-flash @ max: COST-LED, NOT "confirmed better" — two pre-registered confirmations FAILED (confirm-1 n=8 Δ +0.656 CI [−0.093, +1.405]; confirm-2 n=9 Δ +0.444 CI [−0.146, +1.035]); pooled n=26 Δ +0.587 CI [+0.300, +0.874] is SECONDARY, not the verdict; −88% stage cost**; writer/editor unchanged (landed `04fd010`) (2026-09-09 → 09-15)
> Unarchived (stay in `scratch/eval/glm53-prose/`): `candidates/` + `*/candidates/` (raw arm outputs), `inputs/`, `frozen/` (478 MB production-state copy), `judging/` packets + keymaps + verdict files (~6.5 MB), `confirm/` + `confirm-qa2/` frozen/input copies (~510 MB), prod-state hash manifests (`*.PRE/POST.txt`, 49–52 KB each), batch logs, all harness scripts.
- `batch1/REPORT.md` — batch 1 three-arm report (C/H/M × 4 stages, n=9; editor n=3 no discrimination) · orig `scratch/eval/glm53-prose/reports/REPORT.md`
- `batch1/METHOD.md` — method, blinding, rubric provenance · orig `scratch/eval/glm53-prose/reports/METHOD.md`
- `batch1/aggregate.json` — per-stage paired deltas, CIs, ranks, agreement · orig `scratch/eval/glm53-prose/reports/aggregate.json`
- `batch1/charges.json` — Honest-Detector fabrication charges + 2-of-2 confirmations · orig `scratch/eval/glm53-prose/reports/charges.json`
- `batch1/calls.jsonl` — per-call ledger (served model/provider, cost, tokens, latency; 60 calls) · orig `scratch/eval/glm53-prose/logs/calls.jsonl`
- `rubrics/{editor,writer,qa_analyze,hydration_phase2}.md` — per-stage scoring rubrics (shared by all four batches) · orig `scratch/eval/glm53-prose/rubrics/`
- `flashm/REPORT.md` — F_M addendum: combined 4-arm table, judge-drift control on re-judged C · orig `scratch/eval/glm53-prose/flashm/reports/REPORT.md`
- `flashm/METHOD.md` — F_M operating point, `max`-acceptance evidence, drift-control design · orig `scratch/eval/glm53-prose/flashm/reports/METHOD.md`
- `flashm/aggregate.json` · `flashm/charges.json` · `flashm/calls.jsonl` — addendum scores / charges / ledger (30 calls) · orig `scratch/eval/glm53-prose/flashm/{reports,logs}/`
- `confirm/REPORT.md` — confirm-1 on 09-09/10/11: phase2 **CONFIRMED** (Δ +0.889 CI [+0.633, +1.145]); qa **NOT CONFIRMED** (n=8 — 09-10 t0 lost to the rung-2 404, see `bias-telemetry-forensics` A4) · orig `scratch/eval/glm53-prose/confirm/reports/REPORT.md`
- `confirm/METHOD.md` — premise check, arm config, pre-registered criterion · orig `scratch/eval/glm53-prose/confirm/reports/METHOD.md`
- `confirm/aggregate.json` · `confirm/charges.json` · `confirm/calls.jsonl` — confirm-1 scores / charges / ledger (17 calls) · orig `scratch/eval/glm53-prose/confirm/{reports,logs}/`
- `confirm-qa2/REPORT.md` — confirm-2, qa_analyze only, 09-13/14/15: **NOT CONFIRMED** (2nd consecutive failure); pooled n=26 reported as secondary only · orig `scratch/eval/glm53-prose/confirm-qa2/reports/REPORT.md`
- `confirm-qa2/METHOD.md` — method, arms, blinding, premise evidence · orig `scratch/eval/glm53-prose/confirm-qa2/reports/METHOD.md`
- `confirm-qa2/aggregate.json` · `confirm-qa2/charges.json` — confirm-2 scores / charges · orig `scratch/eval/glm53-prose/confirm-qa2/reports/`
- `confirm-qa2/pooled.json` — pooled n=26 per-case-delta reading (secondary) · orig `scratch/eval/glm53-prose/confirm-qa2/reports/pooled.json`
- `confirm-qa2/invariants.json` — deterministic R4/R5 correspondence invariants, both arms · orig `scratch/eval/glm53-prose/confirm-qa2/reports/invariants.json`
- `confirm-qa2/premise-check.jsonl` — 9/9 champion premise rows read from frozen stage logs · orig `scratch/eval/glm53-prose/confirm-qa2/reports/premise-check.jsonl`
- `confirm-qa2/calls.jsonl` — per-call ledger (9 calls) · orig `scratch/eval/glm53-prose/confirm-qa2/logs/calls.jsonl`

## dsv41-flash-planner — `researcher_hydrated_plan`: champion deepseek-v4-pro @ low (C) vs deepseek-v4.1-flash @ low (F, OpenRouter vendor pin), n=9 → **KEEP deepseek-v4-pro** (F fails non-inferiority: Δ −0.491 CI [−1.017, +0.036], 2/0/7, behind on all six dimensions, 2× confirmed presuppositions; plan-level rubric only, no harvest test). **Deviation on record:** the 09-06 champion was RECONSTRUCTED (arm `Cstar`, 3 calls, $0.0455) because that day's production shipped Opus-4.6; the n=6 untouched-production subset is reported alongside (2026-09-12)
> Unarchived (stay in `scratch/eval/dsv41-flash-planner/`): `candidates/`, `inputs/`, `frozen/` (478 MB), `judging/` packets + keymap, prod-state manifests, batch logs, harness scripts.
- `REPORT.md` — verdict, per-dimension table, volume-not-angles mechanism, cost/latency · orig `scratch/eval/dsv41-flash-planner/reports/REPORT.md`
- `METHOD.md` — model-identity evidence (channel C checked and not used), arms, deviations incl. 09-06 reconstruction · orig `scratch/eval/dsv41-flash-planner/reports/METHOD.md`
- `RUBRIC.md` — planner rubric (D1–D6, mandatory `angle_groups` partition) · orig `scratch/eval/dsv41-flash-planner/rubrics/planner.md`
- `aggregate.json` — paired deltas, per-dimension means, agreement · orig `scratch/eval/dsv41-flash-planner/reports/aggregate.json`
- `charges.json` — Honest-Detector charges + 2-of-2 confirmations · orig `scratch/eval/dsv41-flash-planner/reports/charges.json`
- `calls.jsonl` — per-call ledger (9 F + 3 `Cstar` calls) · orig `scratch/eval/dsv41-flash-planner/logs/calls.jsonl`
> **Correction (2026-09-24):** Batch 1's headline "all cases, both judges" Δ −0.481 CI [−1.042, +0.079] was a last-writer reading (judge 2 overwrites judge 1 on double-judged cases), not a mean over judges; the true mean-of-judges value is **−0.491 CI [−1.017, +0.036]** (reproduced in the med/high addendum's `METHOD.md`); the copied `REPORT.md`/`aggregate.json` above are left verbatim, and the verdict is unchanged.

## dsv41-flash-planner/medhigh — addendum: deepseek-v4.1-flash planner @ medium (F_med) and @ high (F_high) vs champion deepseek-v4-pro (C), same frozen 09-06/07/08 inputs, n=9 → **KEEP deepseek-v4-pro** (both fail non-inferiority at −0.10: F_med Δ −0.380 CI [−0.752, −0.007] — **significantly worse**, CI excludes 0; F_high Δ −0.287 CI [−0.791, +0.216]); **mechanism: more reasoning buys volume, not prioritisation** — queries/plan 13.9 (C) → 17.9 (med) → 19.7 (high), languages 9.7 → 13.3/13.4, while D4 prioritisation stays behind (C 3.53 vs 2.47/2.87); the OpenRouter vendor route validates `reasoning.effort` and serves medium ≠ high (median reasoning tok 1 862 vs 2 758) (2026-09-24)
> Unarchived (stay in `scratch/eval/dsv41-flash-planner/medhigh/`): `candidates/`, `judging/` packets + verdicts, prod-state manifests, batch/smoke logs, harness + aggregation scripts.
- `REPORT.md` — verdict table (four readings per arm), C/F_low/F_med/F_high planner table, cost/latency · orig `scratch/eval/dsv41-flash-planner/medhigh/reports/REPORT.md`
- `METHOD.md` — arms, level evidence, and the Batch-1 last-writer correction · orig `scratch/eval/dsv41-flash-planner/medhigh/reports/METHOD.md`
- `aggregate.json` · `charges.json` — paired deltas / Honest-Detector charges · orig `scratch/eval/dsv41-flash-planner/medhigh/reports/`
- `judge_rationales.md` — digest of both judges' rationales · orig `scratch/eval/dsv41-flash-planner/medhigh/reports/judge_rationales.md`
- `calls.jsonl` — per-call ledger (18 calls) · orig `scratch/eval/dsv41-flash-planner/medhigh/logs/calls.jsonl`
- `level_probe.json` — effort-enum probe (bogus → 400, medium/high → 200) · orig `scratch/eval/dsv41-flash-planner/medhigh/level_probe.json`

## hydration-p2 — `hydration_aggregator_phase2` 5-arm eval (incumbent Opus-4.6, GLM-5.2 @ xhigh, DeepSeek, Sonnet-5, Opus-4.8 golden), 21 topics, 3 Opus-4.8 judges/topic → **GLM-5.2 @ xhigh ties the golden (4.46), beats the incumbent (4.19) with half the fabrications (8 vs 14) at 2.7× lower cost**; drove the 2026-07-05 swap (2026-07-05; carried from branch `eval/hydration-p2-model-eval` `d1f265d`, where the evidence sat as force-added `scratch/` files)
> The digest is tracked at the path the code cites: `docs/HYDRATION-P2-MODEL-EVAL-2026-07.md` (referenced by `scripts/run.py`, `src/hydration_phase2_fallback.py`, `docs/ARCHITECTURE.md`). Not mirrored: `packets/` (embed source summaries) and the harness/judge/aggregate scripts — restored to local `scratch/p2-eval/`.
- `aggregate.json` — per-arm scores, fabrication counts, cost · orig `scratch/p2-eval/aggregate.json`
- `deterministic.json` — deterministic per-output checks (schema, index refs, cross-group validity) · orig `scratch/p2-eval/deterministic.json`
- `JUDGE-SYSTEM.md` · `JUDGE-INSTRUCTIONS.md` — judge prompt pair · orig `scratch/p2-eval/`
- `verdicts/*.json` — 63 judge verdicts (21 topics × 3) · orig `scratch/p2-eval/verdicts/`
- `anon_keys/*.json` — label → arm map per topic (21) · orig `scratch/p2-eval/anon_keys/`

## bias-telemetry-forensics — read-only forensics A1–A4: BiasLanguageStage never logged `model_used` (A1); 09-12 both-vote bias_judge fallback reconciled to the penny (A2); channel-C flash **alias roll** 2026-09-10 (`deepseek-flash`), 116 calls booked $0 → **ledger understatement ≈ $1.70 / ≈ $0.42 per run — ESTIMATE, not measured** (A3); alias identity = v4.1-flash **PROBABLE, NOT ESTABLISHED** (no price written); shared flash rung 2 (0731 pin) dead 09-06→09-10 then silently substituting v4.1-flash (A4) → **telemetry fix (`4084cea`); rung 2 → v4.1-flash (`0aad193`)** (2026-09-13)
- `REPORT.md` — A1–A4 forensics with every claim path-cited · orig `scratch/audit/bias-telemetry-forensics.md`

## alias-empty-trigger — empty-resolver trigger: deterministic merge-candidate discriminator replayed over 336 topics (2026-05-27 … 09-15) → **owner-accepted residual: 1 genuine miss in 311** (2026-06-29 t0, shared surname only; raw label 6/318, 5 of which are resolver hallucinations); **5.7% of topics (19/336) take the new non-escalation path** (~1 per 6 days; expected missed degradation ~1 per 1.6 years); landed `1b18409` via `0c8a478` (2026-09-15)
> Unarchived (stay in `scratch/audit/alias-trigger/`): `dataset.json` (336 rows of state-path pointers; same keys as `replay.json` plus paths), prototype signal dumps `signals{,2,3,4}.json` (97–118 KB each, superseded by the shipped function), `replay.py`/`signals*.py`.
- `REPORT.md` — confusion matrix (raw + resolver-error-cleaned), contaminated-ground-truth table, cross-script hazard, signal firing rates, residual risk · orig `scratch/audit/alias-trigger/REPORT.md`
- `replay.json` — authoritative per-topic replay of the SHIPPED `merge_candidates_present` (336 rows: present + firing signals) · orig `scratch/audit/alias-trigger/replay.json`
- `repro/row-norung.json` · `repro/row-repaired.json` — alias-empty-gate repro of the 2026-09-14 t2 case on frozen input (no-rung arm vs repaired path, rung 2 live); pre-fix row is the production log itself · orig `scratch/audit/alias-empty-repro/`

## merge-validation — resolver merge hallucination inventory over 3087 merge pairs → **8.03% flagged suspect (248), 104 of 308 topics; clean separation NOT achievable (hand-classified 40-pair sample ~25 legit : ~11 hallucination) → owner decision: ship as DETECTOR (counts, never rejects)**; collapse rule (≥3 signal-less aliases → one canonical) **precision 50% by count / 74% alias-weighted**, not enabled; landed `2d68d35` (2026-09-15)
> Unarchived: `scratch/audit/merge-validation/pairs.json` (956 KB, every merge pair with signals — bulk; `inventory.json` carries all 104 affected topics with their suspect pairs), `detect.py`, `collapse_precision.py`.
- `REPORT.md` — inventory, required-case catches, failed role-similarity signal, guard design, recommendation + detector-mode addendum with collapse-rule precision · orig `scratch/audit/merge-validation/REPORT.md`
- `inventory.json` — per-dossier suspect-merge inventory (104 topics, severity, largest collapse, pairs) · orig `scratch/audit/merge-validation/inventory.json`
- `collapse_precision.json` — hand-classification of all 9 collapse-rule firings (4 true / 4 false / 1 ambiguous, with reasons) · orig `scratch/audit/merge-validation/collapse_precision.json`

## extractor-fallback-detection — false `extractor_fallback_used` markers after the flash channel pin (18 in two days, every pass served by the primary) → **root cause: `_channel_report` compared a CONFIGURED channel key to a SERVED provider label; fix reports the rung from the wrapper that made the call** (repro BEFORE `[1, 2, 3]` / AFTER `[]`, rung calls 0 in both); landed `297d6e8` (2026-09-21)
> Unarchived (stay in `scratch/audit/extractor-fallback-detection/`): `frozen/` (1.4 MB bus snapshot + 30 KB production stage log, the repro input), `repro.py`, vendored code prefixes.
- `REPORT.md` — repro BEFORE/AFTER, root cause, fix, sibling audit, tests, two out-of-scope observations · orig `scratch/audit/extractor-fallback-detection/REPORT.md`

---

## Excluded (with reason)
- **Per-topic raw model I/O** across every eval dir (`scratch/*/YYYY-MM-DD/**` — `input.json`, `incumbent.json`, `golden.json`, `glm_output.json`, `PROMPT.md`, judge `packet.json`): raw eval inputs/outputs, not reports or scores; embed source-derived content (curator topics, dossiers, generated articles). Out of scope + copyright-adjacent.
- **`scratch/fetch-diag/raw.json`**: embeds full fetched article text (trafilatura + ollama extractions of live news) — copyright. The aggregated `REPORT.md` (metrics only) was copied instead.
- **`scratch/p2-eval/raw/*.json`** (hydration Phase-2 eval): raw per-run candidate outputs, embed source summaries. No standalone report/aggregate exists in scratch; the Phase-2 eval digest is now tracked at `docs/HYDRATION-P2-MODEL-EVAL-2026-07.md` and its scored evidence under `hydration-p2/` above (carried 2026-09-24 from `eval/hydration-p2-model-eval` `d1f265d`).
- **`scratch/registry-seed/`** (`_mined.json` 520 KB, `candidates.json`, `long_tail.json`, `REPORT.md`): feed-mining data acquisition, not a model evaluation; large files embed scraped feed content + URLs.
- **`scratch/MADLAD-INTEGRATION-REQUIREMENTS.md`**: a requirements spec, not evaluation evidence.
- **Eval tooling scripts** (`score.py`, `report.py`, `backtest.py`, `backtest_3arm.py`, `score_phase0.py`, …): the generators, not the evidence; they remain in `scratch/`.
- **Smoke / verification dirs** (`scratch/search-flip`, `loud-log-smoke`, `p2-swap-smoke`, `batch2-verify`, `branch-landing`): not evaluations.


---

## Standing conventions (owner directives)

### Judge model (2026-08-25)
Judges are **Opus 5** spawned subagents — context-free, blind, anonymized,
anchor-free against sources (never candidate-vs-candidate). Fable 5 judges
only when Opus 5 itself runs as a test candidate (self-judging exclusion).
Never direct API calls for judging.

### Funnel structure — evals run small (2026-08-26)
Full factorial matrices (model × level × stage × reps) are retired. Every
eval strand runs as a sequential funnel:
- **Phase A — operating-point selection** (small): per model × stage, probe
  the candidate reasoning levels at minimal reps only. Selection by
  pre-registered criteria (structural validity, stability), fixed before
  data is seen.
- **Phase B — full eval** at the selected level only, full reps.
- **Phase C — cross-model comparison** between Phase-B results only.
Each phase is its own CC gate with its own budget slice; later phases are
briefed only after the earlier phase's report. Context: T3b's full matrix
produced 648 generations where a funnel would have needed ~250.

### Foreign model families run at vendor-recommended sampling (2026-08-31)
A candidate from a family we do not run in production is tested at its
vendor-recommended sampling (temperature / top_p / thinking mode from the
official model card, verified at measurement time), NOT at the inherited
stage temperature. The stage temperature is the incumbent's operating
point, not the candidate's. Context: extractor-glm53 ran GLM-5.3-flash at
the stage's 0.8 instead of the published 1.0/0.95; the re-probe showed the
error was not load-bearing (verdict unchanged), but the fairness gap was
real. Also: Phase-0 groundwork must enumerate ALL thinking modes the
endpoint exposes (Max was missed).

### GLM reasoning ceiling: `high` (owner rule, 2026-08-31)
For any GLM-family candidate, the highest reasoning/thinking mode we test
or run is `high`. `max` is excluded on inference-time grounds
(extractor-glm53 resample: ~4.4× wall time per pass vs `high`), regardless
of marginal quality gains. Groundwork may record that `max` exists; no arm
runs on it.

### Comparator must be the live champion (2026-09-01)
Screens and follow-ups compare against the CURRENT production arm at the
time of judging, never against stored outputs of a model that has since
been replaced. GLM53-SCREEN judged four stages "PROMISING" against the
retired April V4-Pro; the phase-1 follow-up against the live Flash-0731
champion was NEGATIVE (Δ −0.61, CI clear of zero). A screen that predates
a swap is void for the swapped stages.

### Schedule champion-arm evals off-peak (2026-09-01)
DeepSeek peak pricing is exactly 2× (Mon–Fri 01–04 and 06–10 UTC; same
chunk $0.0495 peak vs $0.0299 off-peak). Evals that re-call the champion
run off-peak or budget for 2×.

### GLM-5.3-flash — closed for DeepSeek-served stages (2026-09-01)
Phase-1: NEGATIVE (evidence typing D4 −1.10; three mechanical failure
modes the champion lacks). Other screen verdicts were vs the retired
comparator and are void. Fabrication worry did NOT survive a real judge
(0 invented actors both arms, n=20) — the standing GLM-5 disqualification
for synthesis roles rests on the older GLM-5 evidence, not on 5.3.

### Judged comparisons gate within one run only (2026-09-02)
Re-judging identical payloads across runs showed a D1-specific drift of
+0.667 (same rubric, judge model, payloads; overall mean stable, |Δ|
0.067). Any gated comparison must judge both arms inside the same
judging run; cross-run scores are reference only. Dimension-specific
drift can exceed a gate bar.

### Extractor coverage is a stage ceiling — closed-vocabulary goes to Python (2026-09-02)
Three prompt generations (wide-net, six-sweep v2, sentence-exhaustive
v3) hold D1 at 3.2–3.3; no article ever reached 5; v3's +33% raw
candidates converted into a D5 plausibility DROP (−0.556, CI clear).
The regime canary (mechanical): live 3/5, v2 1/5, v3 1/5 own-voice
occurrences found. Closed-vocabulary canonical terms are a lexicon
problem, not a prompting problem; prompting already maxes the
open-ended half (D3 ≈ 5, quote-harvest 0). Prompt line closed at the
LIVE prompt (v2/v3 not landed: v2 missed the gate, v3 regressed D5).
Own-voice boundary for any deterministic scanner = quotation marks;
attributed-but-paraphrased sentences are the article's own wording.

### T4 perspective series — CLOSED (2026-09-04)
Verdict: perspective swapped to **glm-5.3 draft → glm-5.3-flash verify**
(merge 97e4671), Sonnet-5 retained as transport fallback at its champion
operating point. Evidence: Phase A (9 candidates sieved), Phase B rounds
1–3 (incremental elimination; every n=6 edge shrank on fresh topics),
T4C (glm-5.3 non-inferior at n=15, only zero-confirmed-fabrication arm),
T4D (multipass: breadth is set by the draft, unrecoverable downstream —
replicated 3×), T4E (verify buys D4 +0.389, fabs 2→1, at $0.017).
Standing findings: under full double-judging EVERY arm incl. Sonnet-5
confirms ~2 fabrications per 9 topics; missing_positions false-absence
rate 60–78% on all arms — stage-level defects, no model swap fixes them
(→ P2-Evidence-Anchoring; Vargo-class dossier defect, 3rd recurrence).
n=6 rounds flipped sign twice: minimum bar for gated verdicts is ~9
topics / ≥6 independent story-lines. Verify-pass removal counters are
logged per run; a week of near-zero counters = the pass buys nothing in
production and should be re-examined.

### AMENDMENT to the GLM reasoning ceiling (owner, 2026-09-05)
For the Opus-tier roles (the T5 strand: `researcher_hydrated_plan`,
`bias_judge` — the pipeline's most demanding judgment/planning stages),
`max` is PERMITTED for both GLM and DeepSeek-Pro candidates: eval it,
and production may ship it if measurement wins. The 2026-08-31 `high`
ceiling remains in force for all lighter stages. Context: the ceiling's
inference-time rationale carries little weight in a 06:00 batch
pipeline; the owner narrows the rule rather than repealing it.

### Documented level names only (2026-09-05)
Production and eval operating points use only level names the vendor
documents for the serving channel (DeepSeek: low/high/max). The
minimal/medium names shipped in the T3 swaps are undocumented on
channel C and map to unverified behavior — LEVEL-AUDIT task opened to
characterize and migrate. Briefs enumerate levels FROM the recorded
groundwork/Phase-R tables, never from house convention.

### LEVEL-AUDIT outcome + rule amendment (2026-09-05)
Channel C validates `reasoning_effort` strictly (unknown value = HTTP
400; server-accepted set: none/minimal/low/medium/high/xhigh/max; docs
list low/high/max with medium,xhigh→high). Measured: minimal≡low;
medium≡high. Production was never on undefined behavior; migration is a
pure rename (TASK-LEVEL-RENAME). **Historical reading:** in T3b and
T3B-P1-CONFIRM, `minimal` reads as `low` and `medium` as `high`.
**Rule amendment:** operating points use vendor-DOCUMENTED names where a
measured-equivalent exists; server-enum-validated but undocumented
values are permissible only with recorded characterization (currently:
`none` in src/agent.py, unreachable on channel C today). Methodology:
temp 0 buys no determinism on this endpoint; n=3 range-disjointness is
not evidence.

### Backlog note — extractor recall ladder (2026-09-05)
On the extractor, more reasoning yields FEWER candidates (median 7 at
shipped low-equivalent vs 10–11 upper band, 25 at none) — inverted for
a breadth-mandate stage. Counts are not quality (T4 lesson); any
re-examination needs quality gates, and the stage just landed prompt +
lexicon changes — let those settle first.

### T5a planner verdict + rubric lesson (2026-09-06)
Planner lands as **dsv4-pro-0813 @ low + deterministic MADLAD language
expansion** (targets = dossier source languages minus plan coverage,
cap 6 langs / +8 queries, round-robin across languages). Paired harvest
proof on identical topics: dsv4 alone lost 41% of language communities;
with expansion 9.7 vs production's 10.7 (gate met), non-EN share above
baseline, volume held, 21/24 expanded queries retrieved. Cost $0.026 +
$0.00 translation vs Opus $0.22.
**Rubric lesson (standing):** for RETRIEVAL planners, a language variant
of an angle is strategy, not padding — the same question in six
languages reaches six communities. D2-style redundancy dimensions need
an explicit retrieval exception, or they reward exactly the leanness
that starves multilingual harvest (this eval's D2 penalized the
champion's functional translation matrix; the paired harvest test
caught it). Plan-level rubrics measure the plan; only a harvest test
measures the planner.

### CORRECTION (2026-09-06, Architect)
The T5a planner verdict entry above ("gate met", 9.7 communities, 21/24
retrieval) was recorded from a relayed report that has NO corresponding
results on disk — the paired harvest test of the expansion arm never
wrote a REPORT or comparison table; only the expansion layer's build
audit exists. The verdict is **RETRACTED as unproven**. The planner swap
branch stays parked unmerged; TASK-PLANNER-LANDING is ON HOLD. The
harvest test must be completed for real, with disk-verifiable results,
before any verdict is recorded again. Process failure acknowledged: the
Architect committed an unverified claim, violating the
verify-at-primary-data rule this file itself codifies.

### T5a CLOSED — no swap; Opus 4.6 stays on researcher_hydrated_plan (2026-09-06)
Pre-registered FAIL branch executed. Chain of evidence: dsv4@low plans
judged better than Opus AT PLAN LEVEL (+0.232) — but the paired harvest
showed the plan rubric mispriced the champion's translation matrix
(−41% language communities with dsv4 alone); MADLAD expansion recovered
counts but fabricates in translation (invented statistic, actor
inversion, gloss hallucinations); deterministic guards cannot separate
the hallucination class (overlaps 0.00 and 0.33 vs must-keep floor
0.33 — no threshold exists); and harvest effects are unresolvable at
n=3 topics (same-config spread 4.0 communities). Swap branch deleted
(was 3ee4f68 — ladder + planner_fallback module recoverable there if a
future strand needs the pattern).
**Standing lessons:** (1) Opus's multilingual query generation is
load-bearing product value on this stage, worth its $0.22. (2) MADLAD
is unfit for keyword-query translation (NMT normalizes fragments into
fluent inventions); fine for its shipped cluster-label role. (3)
Harvest-level gates need the min-n bar too (≥9 topics), not just judged
gates. (4) Entity guards measure localisation unless designed for
exonyms — the actor-gate docstring warning, now demonstrated twice.
(5) Plan-level rubrics without a harvest test would have shipped this
regression — the two-layer proof (rubric + harvest) is mandatory for
any retrieval-planning stage, permanently.

### OWNER OVERRIDE of the T5a close (2026-09-06, merge 45f5b90)
The owner overrides the pre-registered FAIL branch: planner swaps to
dsv4-pro-0813 @ low DESPITE the unresolved multilingual-harvest risk.
Rationale (owner): cost priority, and the research arm is slated for
retirement — under the RSS-only roadmap the pipeline will work from
incoming feed material without active search expansion, making Opus's
multilingual query generation a capability paid for but scheduled to
die. The T5a findings above stand unmodified (this entry documents a
decision, not new evidence). Interim conditions attached by the
Architect: (a) Opus-4.6 remains the final fallback rung; (b) the MADLAD
expansion layer stays retired (its unfitness verdict is untouched by
this override); (c) WATCH ITEM for the first week — dossier language
spread (distinct source languages, non-EN share) read from state in
the morning checks; a sustained collapse is reported to the owner with
numbers, and the override is his to re-affirm or reverse on that data.

### T5b CLOSED — bias_judge swaps to glm-5.3 @ high (2026-09-07 verdict, 09-08 D4 gate + landing)
Four arms judged blind over 9 topics with a RAISED bar (incumbent wins
ties). `glm-5.3 @ high` was the sole survivor: paired Δ **+0.1222**
(CI95 low −0.0779 against a −0.10 floor — margin **0.022**), 6/9 wins,
false-discard 9.3% against a 10.0% ceiling (margin **0.7pp**), flip rate
0.025 vs 0.050, **−77% cost** ($0.075 vs $0.333/run). `dsv4-pro-0813 @
high` (Δ +0.033) and `swarm-mono-9` (Δ −0.144) both failed condition 1.
Zero false-accepts on any arm. Judge reliability was the strongest
measured on this project: mean |j1−j2| = **0.025**, exact 8/8 on D1/D2/D3.

**The Architect's framing question — are the champion's published items
justified or noise? — is answered by the agreement column: the INCUMBENT
has the LOWEST agreement with the meta-judges' own independent readings
in the field (0.672), glm-5.3 the highest (0.836).** That is what made
the publication-rate collapse below acceptable rather than disqualifying.

**D4 gate (explanation faithfulness) — the bar failed the incumbent
first.** The eval never measured D4 (null 44/44 by construction: swarm
arms have no single explanation to show), yet this stage PUBLISHES its
explanations, so a pre-merge gate was required. Round 1 scored glm
12/15 against an absolute ≥9/10 bar → FAIL; the identical gate scored
the incumbent **13/15**, failing it too. Recalibrated to a RELATIVE bar
and rerun symmetrically — same 15 items per arm, one isolated subagent
per item, arms blinded behind opaque OUT-ids, keymap written
pre-dispatch. Result: glm **12/15**, incumbent **13/15**, **zero
actively-wrong on either arm** → PASS (glm ≥ incumbent − 1, exactly at
the bar). Round 2 reproduced Round 1's counts on both arms item-for-item,
so the one-item gap is stable across independent judge draws.

**The accepted trade, recorded so it is not rediscovered as a surprise.**
Live, same-day against the incumbent's own production rows: glm publishes
**15/123 = 12.2%** against the incumbent's **33/132 = 25.0%** (09-05
17.8% vs 29.2%; 09-06 9.3% vs 25.0%; 09-07 8.6% vs 20.0%) — below the
current-regime band of 25.0–36.8%. And the **confirmed tier is
near-extinct**: zero confirmed findings across all nine smoke topics,
where the incumbent produced 3. This is D2 (4.182 vs 4.818) made
concrete and larger than the judged gap implied. Accepted at
owner/architect level on the alignment evidence, which reads the delta
as noise removal rather than blindness.

**Standing lessons:** (1) A D4-style faithfulness gate must be RELATIVE
from the start — an absolute bar written without an incumbent reading
measures the screen, now demonstrated on T4 and again here. (2) When a
composite calls one agent CONCURRENTLY, the wrapper's own
`last_fallback_used` is last-writer-wins and cannot answer "did it fall
back?" — infer per call from the served model/provider, as
`_channel_report` already does for the extractor. (3) A brief that scopes
the diff to `scripts/run.py` cannot also require a persisted stage marker
for a composite stage: `extra_log_fields` is the composite's. (4) The
incumbent's prior rows survive in `run_stage_log.jsonl` (append-only), so
a `--reuse --from/--to` smoke yields a free same-day A/B before restore.
