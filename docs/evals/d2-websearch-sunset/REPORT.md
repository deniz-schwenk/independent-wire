# D2 web-search sunset — phase 2 verdict (TASK-D2-JUDGING)

Date: 2026-12-01. Criterion: BACKLOG-WEBSEARCH-SUNSET.md (fixed 2026-07-13); thresholds owner-confirmed 2026-11-19, unchanged. Facts and verdicts only — no recommendation on the sunset.

## Verdict

| Metric | Rule | All 23 pairs | Result | MODEL-MATCHED (20) | Result |
|---|---|---|---|---|---|
| (ii) region coverage | median Δ ≥ −10 % AND no pair < −33 % | median +0.0%, min -40.0% | **FAIL** | median +0.0%, min -40.0% | FAIL |
| (iii) independently verified claims | median Δ ≥ −10 % AND no pair < −33 % | median -7.1%, min -42.1% | **FAIL** | median -6.7%, min -42.1% | FAIL |
| (i) perspective breadth | registry-only loses if merge preferred in > 60 % of pairs | merge preferred 14/23 = 60.9 % | **FAIL** | 12/20 = 60.0 % | PASS |

**No material loss: NO.** All three metrics fail on the full corpus (the verdict is computed on ALL pairs, per the brief).

- (ii) passes on the median (0.0 %) and fails on the per-pair floor: 4 pairs below −33 % — 2026-11-26 pair-1 -33.3%, 2026-11-28 pair-1 -33.3%, 2026-11-29 pair-3 -40.0%, 2026-12-01 pair-2 -33.3%. Three of them are exactly −1/3 (6→4 regions); even if −1/3 is read as "not below −33 %", 2026-11-29 pair-3 (J19) at −40.0 % still fails the rule.
- (iii) passes on the median (-7.1%) and fails on the floor: 3 pairs below −33 % — 2026-11-26 pair-2 -38.5%, 2026-11-26 pair-3 -42.1%, 2026-11-29 pair-3 -35.3%.
- (i) fails by one pair: 14/23 = 60.9 % against a > 60 % rule. On the 20 MODEL-MATCHED pairs it is 12/20 = 60.0 %, which does not exceed 60 % (PASS). The breadth verdict is therefore sensitive to a single pair.

## Per-pair table

Δ = (A − B) / B; A = registry-only re-run, B = production merge arm. Counts are (A, B). MM = MODEL-MATCHED (perspective, writer and qa_analyze served by the same model in both arms).

| Date | Pair | Blind id | Δ regions (A,B) | Δ verified (A,B) | MM | Fallbacks A | Fallbacks B | Breadth result | Langs lost / gained (item-v1) |
|---|---|---|---|---|---|---|---|---|---|
| 2026-11-24 | pair-1 | J23 | -20.0% (4,5) | -5.0% (19,20) | N | qa_fallback_used | — | merge preferred | ar,fr,hi,it,zh / — |
| 2026-11-24 | pair-2 | J06 | +0.0% (7,7) | -11.1% (16,18) | N | qa_fallback_used | bias_judge_fallback_used | merge preferred | ar,de,ja,ms,ro / hu,tr |
| 2026-11-25 | pair-1 | J09 | +0.0% (6,6) | +16.7% (21,18) | Y | — | — | registry-only preferred | hu,zh / fr,ko |
| 2026-11-25 | pair-2 | J10 | +0.0% (5,5) | -9.1% (10,11) | Y | perspective_fallback_used | bias_judge_fallback_used, perspective_fallback_used | merge preferred | uz / — |
| 2026-11-25 | pair-3 | J04 | +0.0% (5,5) | -18.8% (13,16) | Y | — | bias_judge_fallback_used | merge preferred | fa,fr,lt,pl,zh / ar |
| 2026-11-26 | pair-1 | J15 | -33.3% (4,6) | +0.0% (5,5) | Y | — | — | merge preferred | de,he,hi,ja,sw,uk / ru |
| 2026-11-26 | pair-2 | J12 | -16.7% (5,6) | -38.5% (8,13) | Y | — | — | merge preferred | it,ja,ko / ar |
| 2026-11-26 | pair-3 | J21 | +0.0% (6,6) | -42.1% (11,19) | Y | — | — | merge preferred | it,ja,ko,pt / ar |
| 2026-11-27 | pair-1 | J01 | +20.0% (6,5) | +28.6% (18,14) | Y | — | bias_judge_fallback_used | registry-only preferred | hi,it,ja,ro / ko,tr |
| 2026-11-27 | pair-2 | J16 | -20.0% (4,5) | -23.1% (10,13) | Y | — | — | no clear preference | zh / — |
| 2026-11-27 | pair-3 | J17 | +0.0% (5,5) | -31.6% (13,19) | Y | — | — | no clear preference | km,pt,uk,zh / de,fr |
| 2026-11-28 | pair-1 | J08 | -33.3% (4,6) | +22.2% (11,9) | Y | — | — | merge preferred | fr,he,ja,pt,zh / — |
| 2026-11-28 | pair-2 | J11 | +0.0% (5,5) | +60.0% (16,10) | Y | — | — | merge preferred | fr,hi,ko,pl / — |
| 2026-11-28 | pair-3 | J20 | +0.0% (3,3) | +5.3% (20,19) | Y | — | — | registry-only preferred | cs,tr / ar,ru |
| 2026-11-29 | pair-1 | J22 | +20.0% (6,5) | -7.7% (12,13) | Y | — | — | merge preferred | he,it,pt,sw / — |
| 2026-11-29 | pair-2 | J07 | +0.0% (4,4) | -7.1% (13,14) | Y | — | — | no clear preference | — / tr |
| 2026-11-29 | pair-3 | J19 | -40.0% (3,5) | -35.3% (11,17) | Y | — | — | no clear preference | ja,zh / uz |
| 2026-11-30 | pair-1 | J18 | +0.0% (4,4) | -20.0% (16,20) | N | perspective_fallback_used | — | registry-only preferred | — / — |
| 2026-11-30 | pair-2 | J13 | -16.7% (5,6) | +120.0% (22,10) | Y | — | — | merge preferred | fr,it / ar,bn |
| 2026-11-30 | pair-3 | J02 | -20.0% (4,5) | +45.5% (16,11) | Y | — | — | merge preferred | — / — |
| 2026-12-01 | pair-1 | J05 | -16.7% (5,6) | -6.2% (15,16) | Y | — | — | merge preferred | bn / uk |
| 2026-12-01 | pair-2 | J14 | -33.3% (4,6) | +12.5% (18,16) | Y | — | hydration_phase1_fallback_used | no clear preference | hi,it,ko,pl,pt,zh / — |
| 2026-12-01 | pair-3 | J03 | +0.0% (6,6) | -27.3% (16,22) | Y | — | — | merge preferred | fr,id,it,sw / de,zh |

Languages (item-v1, as recorded): 70 language losses and 21 gains across 23 pairs (median per pair: lost 4, gained 1). Reported, no threshold.

## (i) Breadth — both judgments per pair

Rule (fixed before judging): a pair counts for an arm only if BOTH judges prefer the same candidate, each with at least moderate confidence; otherwise "no clear preference". Result: merge preferred 14, registry-only preferred 4, no clear preference 5. Judge agreement on the preferred candidate: 22/23 pairs (J14 is the one split). No judgment used "high" confidence; 8 of 46 were "low".

### J23 — 2026-11-24 pair-1 → **merge preferred**
- judge a: prefers Y = merge, moderate. Y's sources add voices that X lacks: Chinese commentary (Beijing Daily), the UK think-tank RUSI, Italy refusing troops (ANSA), EU division over its negotiating representative, India-carried Russian conditions (NDTV), and a Ukrainian poll. Y also gives separate pro and con clusters on the Trump–Putin rapport. X's only distinct extras are the ISW 'trap' framing and a far-right cluster backed by one source, and Y covers the far-right voices inside its fracture cluster.
- judge b: prefers Y = merge, moderate. Y's sources add real voices that X lacks: Chinese scepticism (Beijing Daily), the Russian deputy FM's renounce-NATO condition via NDTV, RUSI's critique, Ukrainian public doubt from a poll, and a 'fractured Europe' cluster grounded in Italy's no-troops stance (ANSA) and EU division (Euronews). X's extra granularity, such as its separate cluster on revisiting 2008, mostly regroups the same Western and Russian actors.

### J06 — 2026-11-24 pair-2 → **merge preferred**
- judge a: prefers Y = merge, moderate. Both cover the same core clusters. Y adds more distinct stakeholders that its sources support: Japanese, Singaporean and Korean government or industry reactions, a California state-level probe, and Teo's statement that the probe is not about espionage, which is a middle position between the US claims and China's denial. X's unique additions are narrower: Malaysia's directive, the VOA chip-gap expert and the Kommersant governance report.
- judge b: prefers Y = merge, moderate. Y's sources add Asian government voices X lacks: Singapore's PM on AI governance, Singapore minister Teo's statement that the probe is not about espionage, and Japan's industry minister. It also adds a state-level legal track (California AG probe) and allied-industry views (Korean chipmakers, workplace culture). X's only unique additions are Malaysia's cut-ties call, Trump's Huawei claim and a single-source chip-race cluster, and those don't outweigh Y's spread across regions and stakeholders.

### J09 — 2026-11-25 pair-1 → **registry-only preferred**
- judge a: prefers X = registry-only, moderate. X keeps Russia's justification (nuclear doctrine, retaliation, 'terrorism' framing) as its own cluster, and adds two positions Y lacks: the South Korean and Russian Embassy exchange over the ADIZ flights, and the US call for both sides to stop striking civilian targets. Y's extra Egypt and Finland voices do not make up for this, because it folds the Russian voices into a European-led escalation cluster.
- judge b: prefers X = registry-only, moderate. X keeps Russia's own framing (victim of attack, nuclear doctrine, 'terrorism') as its own cluster, adds a South Korea/Russian Embassy dispute backed by RFI and Hankyung, and adds a distinct 'stop striking civilian infrastructure' view from the US envoy and an academic. Y's extra voices (Egypt, Finland) widen existing clusters but do not add new positions, and it merges Russia's position into the European escalation cluster.

### J10 — 2026-11-25 pair-2 → **merge preferred**
- judge a: prefers Y = merge, moderate. Y adds voices its sources actually support that X lacks: WIRED's internal Nvidia dissent, NYT Chinese's ambivalent-Beijing view, which differs from Global Times' celebration, and Chosun Ilbo's board-allies and profitability scepticism, plus NBC on congressional anger. X's main counterweight is a fuller Silicon Valley cluster and a separate cluster on the board's flip-flopping, which Y merges into its governance cluster. That does not outweigh Y's additional voices, though Y's Kress cluster is only partly backed by its source.
- judge b: prefers Y = merge, moderate. Y covers every major camp X has and adds several distinct voices its sources support: the WIRED employee-dissent view, Beijing's ambivalence (NYT Chinese), Huang's denial of pressure as its own position, and Chosun Ilbo's board/profitability skepticism. X's only unique strengths are a separate board flip-flop cluster and the direct Global Times quote via Zaobao, which count for less.

### J04 — 2026-11-25 pair-3 → **merge preferred**
- judge a: prefers Y = merge, moderate. Y backs more distinct stakeholder voices with its own sources: the BelTA vs Charter 97 split inside Belarus, RIA Novosti's state framing, Xinhua's position, the Transcarpathian Hungarian community (HVG), and Polish and Lithuanian outlets. X's extra clusters, on EU sanctions and the Libya strike defence via Sky News Arabia, are narrower additions, and it claims an Iranian voice that none of its sources supports.
- judge b: prefers Y = merge, moderate. Y backs genuinely opposed actor voices with its own sources: BelTA against Charter 97, RIA Novosti's state framing, Xinhua's Beijing position, and the Transcarpathian Hungarian community via HVG. X spreads across more subtopics but mostly relays the same Western and Ukrainian voices, and it claims Iran with no source behind it. X's extras (Sky News Arabia on Libya, the Kommersant and Euronews EU angle) do not outweigh this.

### J15 — 2026-11-26 pair-1 → **merge preferred**
- judge a: prefers X = merge, moderate. X represents the Israeli security debate directly through two Hebrew-language Israeli sources and US domestic voices through NPR and AP, and its spillover cluster reaches Africa, South Asia, Japan and China with sources that are actually about the Iran war. Y's real additions (Bessent, the mediation stall, the UN protest, the European threat claims) are fewer than that, and its Putin and Zelensky items do little to support its spillover cluster.
- judge b: prefers X = merge, moderate. X's Israeli position comes from Israeli Hebrew outlets, and its global-spillover cluster draws on on-topic sources from China, Japan, India, Tanzania and Ukraine. Y relies on secondary reporting of Israel and pads its spillover cluster with off-topic Russia-Ukraine items. Y's Bessent, UN-representative and mediation voices are real additions but do not outweigh X's wider, better-supported regional spread.

### J12 — 2026-11-26 pair-2 → **merge preferred**
- judge a: prefers Y = merge, moderate. Y's sources back several stakeholder voices that X does not have: the UN OHCHR, Mali's Sahel accusation, Indian mediation, Japanese and Korean coverage of the plant, and the Russian negotiating demands via Medinsky and Al Jazeera opinion. Together these widen both the regions and the positions covered. X's unique Iranian-MP and Arab summit-skeptic voices rest on one source each and do not offset Y's additions, even after setting aside Y's few unsupported attributions.
- judge b: prefers Y = merge, moderate. Y's sources add voices that X has no counterpart for: the UN OHCHR civilian framing, Mali's Sahel accusation, India's Zaporizhzhia mediation, and the Medinsky/NATO-rollback statement of Russian settlement terms. Together these widen the spectrum beyond Europe and Ukraine more than X's extras do (the Tabnak Iranian MP, RFI's Kallas MEPs and the Arabic summit column). Y's unsupported volunteer/psyops line and loose Iran tagging cut into that margin but do not erase it.

### J21 — 2026-11-26 pair-3 → **merge preferred**
- judge a: prefers X = merge, moderate. X has a standalone Brazil cluster backed by Brazilian Portuguese-language sources (CNN Brasil, UOL/Itamaraty) and a separate export-dependent-economies cluster (Bangladesh, Vietnam). It also has first-hand Japanese (Kihara/TV Asahi), Italian (Palazzo Chigi) and Norwegian voices, which together give it a wider spread of affected-government positions and regions. Y's additions (Cutler, the Zaobao midterm-politics reading, the Singapore government) are real but narrower.
- judge b: prefers X = merge, moderate. X keeps Brazil's coercion and WTO challenge as its own position and backs it with Brazilian outlets. It also keeps the export-dependent Bangladesh and Vietnam position separate and adds Japanese, Norwegian and Italian government reactions. Y's extra 'minimizer' and 'midterm political motive' clusters and its Singapore and Cutler voices are real, but they are narrower than the government voices from the affected regions that Y loses.

### J01 — 2026-11-27 pair-1 → **registry-only preferred**
- judge a: prefers Y = registry-only, moderate. Y backs the Russian official position with Russian sources (the Kommersant Defence Ministry reports, Vedomosti on EU conditions and the censorship bill). It also adds the North Korea rift and both sides of the nuclear-satellite debate. X's distinctive third-party voices (India, Libya, the Pope) are real but fewer, and its Russian official cluster rests on thin, partly unsupported sourcing.
- judge b: prefers Y = registry-only, moderate. Y quotes Russian officials directly through Kommersant and Vedomosti (Defence Ministry target claims, the Klishas censorship bill) and adds the North Korea and opposed nuclear-satellite clusters, so it covers more positions, and more Russian ones, than X. X's extra voices (Pope, India, Libya) are real but each is a single sentence. X's Russian narrative is reported secondhand and includes a claim its sources don't support.

### J16 — 2026-11-27 pair-2 → **no clear preference**
- judge a: prefers Y = merge, low. Y adds US outlets with a distinct position (the Washington Post's Iran-escalation reading, CNBC's Trump framing) and a Chinese outlet framing the story around the investigation offer, so it reaches more regions. X's Pakistan mediation voice, UAE condemnation and separate false-flag cluster almost offset this, and both candidates overstate their region and language labels (Y more so, with Russia and Israel).
- judge b: prefers Y = merge, low. Y's US outlet framing (the Washington Post on Iran pressuring US allies), its Chinese joint-probe framing and its separate Italian-restraint cluster add stakeholder regions and positions that X does not cover. X's distinct additions (UAE, the Pakistani mediator, the research institute) are narrower, and both have unsupported metadata, so the margin is slim.

### J17 — 2026-11-27 pair-3 → **no clear preference**
- judge a: prefers X = merge, low. X's own sources back distinct voices from the targeted economies themselves: Thailand's exemption talks, Cambodia's tariff cuts, Brazil's government response (CBN Globo) and Indian MSME exposure. Y does not have these. This slightly outweighs Y's unique 'less consequential' and Dean Baker 'coordinated front' positions and its German and French sources.
- judge b: prefers X = merge, moderate. X's extra clusters are backed by first-hand sources from the targeted economies themselves: the Thai government's exemption talks, Cambodia's tariff cuts, Indian MSMEs and industry, and Brazilian domestic coverage. Y's main distinct addition is the 'less consequential' analyst cluster plus Dean Baker. Y also claims Iran/Persian and Hindi coverage that its sources do not support.

### J08 — 2026-11-28 pair-1 → **merge preferred**
- judge a: prefers X = merge, moderate. X has several distinct, source-backed positions that Y lacks or folds into others: the Israeli debate from Hebrew Ynet, Russia's humanitarian objection to the blockade, the bereaved Italian mother, Japanese, Chinese and Brazilian economic exposure, and the bipartisan-continuity argument kept apart from the Democrats' antiwar call. Y's additions (the Turkish nuclear-arsenal and gas angles, the Russian bank's China review) are fewer than what it is missing.
- judge b: prefers X = merge, moderate. X represents several distinct, source-backed voices that Y lacks: the Russian Foreign Ministry's humanitarian objection, the Israeli internal debate from Ynet, the economic exposure of Japan, China and Brazil, the bereaved family, and the both-parties-are-the-same argument as its own cluster. Y's additions (Turkish commentary on Israel's arsenal, the Turkish gas deal, the Russian review of China's economy) are fewer, and Y merges positions that X keeps apart.

### J11 — 2026-11-28 pair-2 → **merge preferred**
- judge a: prefers X = merge, moderate. X represents stakeholder voices Y lacks: China's negotiation stance (Xinhua), strain inside Moscow's own camp (Lukashenko, Pashinyan, North Korea), the UN/OCHA, and a Polish government voice. It also keeps the pro-engagement Trump position separate from the realist one. Y's distinct additions are narrower: the EU's von der Leyen conditions, a separate war-crimes cluster and the pro-censorship side of the Russian bills.
- judge b: prefers X = merge, moderate. X adds positions and regions that its own sources support and Y lacks: China's dialogue stance (Xinhua), the alliance-strain cluster (Lukashenko via Aaj Tak, Armenia, North Korea via Yonhap), the UN OCHA humanitarian voice and the Polish government voice. Y's distinctive additions are narrower: the pro-censorship side of the Russian bills and von der Leyen's EU conditions.

### J20 — 2026-11-28 pair-3 → **registry-only preferred**
- judge a: prefers X = registry-only, moderate. X keeps two more distinct, source-backed positions: the institutional/analyst view that the breakdown is normal bargaining (Costa, Stocker, Kirkegaard), and digital-tax skepticism (Martin, Enache). It also has a real Estonian voice and Russian and Arabic sourcing. Y's additions, CONCORD and the Jetten/Orpo voices, are narrower, and Y claims more Baltic, Bulgarian, Slovak and Chinese/Arabic breadth than its sources support.
- judge b: prefers X = registry-only, moderate. X's sources support two positions Y lacks: the 'normal bargaining stage / useful landing-zone mapping' view (Costa, Stocker, Kirkegaard) and the digital-tax dispute (Martin, Enache vs von der Leyen). X also has a sourced Estonian voice and Russian and Arabic outlets. Y's distinct additions are narrower (the CONCORD NGO, Jetten, a Czech-native source), and its Baltic, Bulgarian and Slovak region and language claims have no sources behind them.

### J22 — 2026-11-29 pair-1 → **merge preferred**
- judge a: prefers Y = merge, moderate. Y adds stakeholder voices X does not have: an Israeli policy debate (Ynet), a direct Italian outlet (Corriere), consumers in Africa and Brazil, the ICRC on civilian harm, and an Iranian counter-position on Iraq. Together these outweigh X's extra Egyptian, Chinese-market and Turkish multipolar angles. X's higher cluster count comes partly from splitting events into topics rather than from more distinct stances.
- judge b: prefers Y = merge, moderate. Y adds stakeholders that X's sources do not have: an Israeli voice (Ynet's internal debate), Italian domestic media, Brazil and Africa as affected parties, and Iraq split into its US-backed and Iran-opposed sides. X's extra voices (Egypt, China-market impact, a Turkish multipolar column, the fishing-boat civilian claim) are real but mostly peripheral. Y's ICRC civilian-damage point partly makes up for X's civilian-harm cluster.

### J07 — 2026-11-29 pair-2 → **no clear preference**
- judge a: prefers X = merge, low. X represents distinct stakeholder types that Y lacks entirely: the CCOO/UGT unions, Amnesty International, the European Commission and the Colau left-alternative cluster. Y offers finer cluster separation (the two-sided Morocco split, cultural battle versus fatigue) and backed Turkish and Russian outlets. On balance X's added stakeholder voices count for more than Y's finer splits of positions X already covers, though X claims a Turkish region that none of its sources supports.
- judge b: prefers X = merge, low. X represents more distinct voices that its sources support: the CCOO/UGT unions, Amnesty International, the European Commission's EU-law objection, El Mundo on Vox moderating, and Colau's left alliance as its own position. Y's advantages are splitting the Morocco/Ceuta dispute into two sides, the voter-driven cultural-battle cluster, and Turkish and Russian sources. X's unsupported Turkey tags count against it, which is why confidence is low.

### J19 — 2026-11-29 pair-3 → **no clear preference**
- judge a: prefers Y = merge, moderate. The reporting ban is the core story, and Y's critique cluster names sources that actually contest it (Die Zeit's censorship framing, MK.ru's embezzlement claim). X's matching cluster has no such voice and relies only on the side-by-side with Russia's laws. Y also adds India and Russia's oil demand on the ceasefire. That outweighs X's extra EU and Lukashenko proposals and its off-topic Turkic-states cluster.
- judge b: prefers Y = merge, low. On the topic's central issue, the reporting ban, Y has sourced opposing voices: Die Zeit's censorship framing and MK.ru's embezzlement allegation. X's critical cluster only juxtaposes the decree with the Russian bills. Y also adds India and Japan/Russia ceasefire positions. X partly offsets this with the EU (von der Leyen) and Belarus (Lukashenko) proposals, while its Turkic-states cluster is off-topic.

### J18 — 2026-11-30 pair-1 → **registry-only preferred**
- judge a: prefers Y = registry-only, moderate. Y represents more distinct stakeholders that its sources back: the Houthis' Oman-track openness, Egypt as a regional partner, named Iranian officials, and Yemeni government forces. X's only unique voices are the UN humanitarian concern and the analytical 'Muslim NATO' framing. Y's inflated Pakistani sub-clusters and its unsupported Russia tag keep confidence from being high.
- judge b: prefers Y = registry-only, moderate. Y adds stakeholder positions that X does not have, each backed by its own source: Houthi openness to the Oman peace initiative (src-034), Egypt's solidarity with Riyadh (src-032), Yemeni government forces as a separate cluster, and direct Iranian official statements (src-033/035). X's only unique extras are a UN-concern cluster and an Iran-reaction cluster, each resting on a single one-line source summary.

### J13 — 2026-11-30 pair-2 → **merge preferred**
- judge a: prefers Y = merge, moderate. Y's sources support distinct positions that X lacks: the immigration-stakes cluster, including the affected Moroccan diaspora via Bladi.net; the EU-law and coalition-terms conflict (El País, BBC); and the turnout and generational framing (RFI, Il Fatto, RTVE). It also draws on Spanish domestic outlets. X's extra clusters mostly split the right-wing celebration three ways rather than adding new viewpoints.
- judge b: prefers Y = merge, moderate. Y adds distinct, source-backed perspectives that X lacks: the Moroccan diaspora on the naturalisation review (Bladi.net), Spanish domestic outlets (El País on the EU-law conflict, RTVE/CIS on the youth vote), Die Zeit's 'firewall' framing, and the AP immigration and RFI turnout analyses. X's advantage is narrower: a standalone Vox/Abascal cluster and the Euronews referendum reading, while its 'deserved to lose' cluster partly duplicates its 'patriotic wave' cluster.

### J02 — 2026-11-30 pair-3 → **merge preferred**
- judge a: prefers X = merge, moderate. X's sources directly support voices Y lacks: the US president, a Turkish mediator, UNICEF on humanitarian harm, and Ukrainian polling. Y's one distinctive cluster, US policy tilting toward Russia, is mostly not backed by its own sources. Y's extra Russian outlets and cross-border casualties add depth to positions both candidates already cover, not new positions.
- judge b: prefers X = merge, moderate. X's own sources back more distinct non-belligerent voices: the Trump reaction (RFE/RL), the Turkish mediator Fidan (NTV), UNICEF via Youm7, and the Ukrainian polling data. Y's main unique addition, the US-tilt cluster, rests partly on a claim its sources do not support (Kushner). Y's extra Russian-domestic outlets narrow the gap but do not close it.

### J05 — 2026-12-01 pair-1 → **merge preferred**
- judge a: prefers X = merge, moderate. X gives source-backed clusters to positions Y either merges or leaves out: the skeptical-mediation view kept apart from the pro-broker view, China's quiet accommodation of the nuclear posture, Trump's deferral stance, and the human-rights advocacy voice from VOA Korea. Y's additions (a Ukrainian outlet and a Hong Kong academic) add little to the range of positions.
- judge b: prefers X = merge, moderate. X represents distinct positions that Y lacks or merges: the VOA Korea human-rights campaign aimed at Beijing, a standalone skeptical-mediation cluster, and a cluster on China accommodating Pyongyang's nuclear posture. X also cites more countries (adding Bangladesh). Y's extra Ukrainian and Hong Kong voices only partly offset this.

### J14 — 2026-12-01 pair-2 → **no clear preference**
- judge a: prefers Y = registry-only, low. Y splits out more positions that its sources support, notably the restraint/direct-talks camp against NATO hawks, the Russian official air-defence account, and Fayet's sceptical arms-control voice; X merges these or leaves them out. X has more geographically diverse sources (Meduza, Grushko, India, Korea), but those voices sit mostly in the body, not in its clusters, and some of Y's region tags are unsupported, so the margin is narrow.
- judge b: prefers X = merge, low. Y's best breadth gains come from separating positions: a stand-alone restraint/de-escalation cluster and a Russian 'energy strikes are legitimate' cluster. But part of that gain is unsupported (Lebanon, submarine hypersonics, the claimed Russian admission on energy strikes). X's own sources back a wider set of regions and voices: Meduza, Grushko via Zaobao, Estonia via Gazeta.pl, the Indian importer angle, Yonhap on North Korea and the Washington Post environmental angle, which slightly outweighs Y's finer clustering.

### J03 — 2026-12-01 pair-3 → **merge preferred**
- judge a: prefers X = merge, moderate. X's contributor-state cluster brings in stakeholder positions and regions that Y lacks entirely, backed by DW Swahili on Uganda, Azattyq on Kazakhstan and the VOI poll in Indonesia, plus UNRWA's own voice. Y's distinct additions are thinner: an extra Iranian sceptic in the legitimacy cluster and a 'narrow concession' cluster that reframes reporting rather than adding a new stakeholder.
- judge b: prefers X = merge, moderate. X's contributor-state cluster, backed by DW Swahili (Uganda), Azattyq (Kazakhstan), VOI (Indonesia), L'Opinion (Morocco) and Il Sole 24 Ore (Italy), adds a real stakeholder group and regions that Y lacks entirely. Y's extras are mostly a framing cluster and one more trusteeship-critic source (Khabar Online), which do less to widen the range of stakeholders.

Full per-candidate breadth assessments are in `judgments.jsonl` (tracked next to this report) (X/Y labels as the judges saw them; X = the arm listed per pair in `scratch/d2-judging/part_a_result.json` field `X_arm`).

## MODEL-MATCHED sensitivity and fallbacks

- MODEL-MATCHED pairs: 20 of 23. Mismatched: 2026-11-24 pair-1 (A ['QaAnalyzeStage:qa_fallback_used']); 2026-11-24 pair-2 (A ['QaAnalyzeStage:qa_fallback_used']); 2026-11-30 pair-1 (A ['PerspectiveStage:perspective_fallback_used']).
- (ii) and (iii) results are unchanged on the matched subset (both FAIL on the floor). (i) flips to PASS at exactly 60.0 %.
- Fallbacks per arm over the 23 pairs: A (registry-only re-run, stages researcher_search→mirror_qa_corrected) 4 in 4 pairs; B (production, whole topic pipeline) 6 in 5 pairs. Only perspective, writer and qa_analyze define MODEL-MATCHED; B's bias_judge and hydration-phase-1 fallbacks lie outside the compared stage range.

## Carve-out section

All 23 pairs are labeled REGULAR by CARVE-OUT-RULE.md v2 (deterministic, fixed 2026-11-23 before the first corpus day). No CARVE-OUT, NO-KEY-ACTORS or NO-PROVENANCE pairs. This section is empty by result, not by exclusion.

## The PARTIAL day

2026-11-24 produced 2 of 3 pairs (A-arm day cap $1.50 exceeded at $1.711; caps raised by TASK-D2-CAPS from 2026-11-25). Its 2 pairs are included in every number above; topic 3 was never re-run. Both 11-24 pairs are MODEL-MISMATCHED (qa_analyze fallback in A) and both were judged merge preferred.

## Statistical thinness

- N = 23 pairs from 8 news days (2 + 7×3). Pairs from the same day share a news day and the same feed state; they are not independent. The effective sample is closer to 8 days than to 23 pairs.
- Each arm was produced once per pair. The phase-1 dry runs on 2026-11-23 showed that re-running the same A arm moves verified claims by up to −18 % on one pair (22 vs 18) — the same order of magnitude as the −10 % median threshold.
- (i) hinges on one pair (14/23 vs a 13.8-pair threshold). (ii) and (iii) fail on per-pair floors, which a single outlier pair can trigger.
- Both judges per pair are the same model (Opus 5.5) with an identical prompt; their independence is separate context, not separate models.

## Method and protocol

- **Judges:** 46 Claude Code subagents (Agent tool, `model=opus` → Claude Opus 5.5, general-purpose type), two per pair, each spawned separately with no shared context. No direct API calls; $0 API spend for judging.
- **Blinding:** the 23 frozen judge packets (`scratch/d2-corpus/<date>/judge/pair-<k>/X.json, Y.json`) were copied without being read to `scratch/d2-judging/blind/<random 8-hex token>/` in a `secrets`-shuffled order (J01–J23); the path carried no date or arm. A judge received only the two absolute paths and the prompt in `scratch/d2-judging/JUDGE-PROMPT.txt` (no mention of registry, web search, arms or what is tested). Each transcript was checked: every judge made exactly two `Read` calls, on its own X.json and Y.json, and no other tool call apart from the final hand-back (audit: `scratch/d2-judging/judge_tool_audit.txt`, produced by `scratch/d2-judging/extract.py` from each transcript).
- **Seal:** `judgments.jsonl` sha256 `cc4674faf3a07cf64ba58e1e9c4d71317227089c302b8dd330e560d304bd5cdf`, sealed at 2026-12-01T10:47:51Z (SEAL.txt). The orchestrating session first opened a `SEALED/mapping.json`, any `metrics/pair-*.json` and any carve-out file at 2026-12-01T10:48:13Z, when `part_a.py` ran — after the seal. Before that it had touched the corpus only through the file copy (paths, not content) and the LEDGER lines.
- **Part A reproduction:** `uv run --no-sync python scratch/d2-judging/part_a.py` (deterministic; writes `scratch/d2-judging/part_a_result.json`). Deltas are taken as recorded in `metrics/pair-<k>.json` (METRICS.md definitions); MODEL-MATCHED from each arm's `run_stage_log.jsonl` `model_used` for PerspectiveStage, WriterStage, QaAnalyzeStage.
- **Deviation from the brief (disclosed):** the brief asks for a FRESH Claude Code session. This orchestration ran in the session that built the phase-1 corpus job (`d2_day.py`), METRICS.md and the carve-out rule, and had seen arm-labeled dry-run results (2026-11-23 dry runs only, no corpus pair). The owner chose to proceed in this session (2026-12-01). The judges themselves were fresh subagents that never saw the corpus job, the metrics or the mapping; the orchestrator did not read any judge packet's content.

## Files
Tracked in `docs/evals/d2-websearch-sunset/`: REPORT.md, judgments.jsonl, SEAL.txt. Untracked working files (scratch, not copied): `scratch/d2-judging/` (blind packets, raw judgments, JUDGE-PROMPT.txt, extract.py, judge_tool_audit.txt, part_a.py, part_a_result.json, pairs_index.json) and the read-only corpus `scratch/d2-corpus/`.
