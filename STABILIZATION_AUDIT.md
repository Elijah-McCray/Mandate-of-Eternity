# Stabilization audit and remaining repair register

Scope: Mandate of Eternity production source and the 111-section Expanded(1)(3) master specification. All 1,277 source specification lines were retrieved; the requirement index was checked against the section boundaries of that revision. This is an engineering checkpoint, not a claim that all requirements have been implemented or behaviorally verified.

## Verified review coverage


- Production inventory: 533 Python files, 107,486 physical lines including comments and blanks (mandate.py and mandate_sim only). All parsed successfully by AST.
- Requirement IDs: 2,842 unique review rows across 111 numbered sections; 0 duplicate/out-of-range references and 0 checkbox/status mismatches after correcting five inconsistent source-status checkboxes.
- Source-marked evidence references: 241 distinct literal repository Python paths, 0 missing. 194 source-marked rows lack an explicit full repository Python path; those require symbol/behavioral reconciliation, not automatic rejection.
- SQL LIMIT scan: 1,612 numeric limitations across 464 modules. Counts include intentional display/diagnostic limits and are not a count of defects.
- Duplicate top-level function/class names: 0. Duplicate exact module.step/advance calls inside World.step: 0.

### Requirement status inventory

| Status | Units | Meaning |
|---|---:|---|
| SOURCE IMPLEMENTED | 554 | Existing source evidence; no blanket runtime or acceptance guarantee |
| PARTIALLY IMPLEMENTED | 152 | Some explicit obligations still outstanding |
| NOT STARTED | 1936 | Not individually reconciled; relevant implementation may exist |
| DEFERRED BY SPECIFICATION | 200 | Specification explicitly schedules this for later |

## All 111 sections: review docket

Counts below are exact index status counts, not estimates of feature completeness. A section is unresolved if any required source unit is partial or unreconciled, or if behavioral verification has not been established. No section is certified complete by these counts.

| Section | Specification heading | Source line | Implemented | Partial | Unreconciled | Deferred |
|---:|---|---:|---:|---:|---:|---:|
| 001 | Goal and modes | 41 | 11 | 1 | 2 | 0 |
| 002 | Canonical conventions and initial configuration | 47 | 14 | 1 | 27 | 0 |
| 003 | Module boundaries and runtime ownership | 82 | 6 | 0 | 5 | 0 |
| 004 | Event-driven time and deterministic execution | 90 | 8 | 0 | 22 | 0 |
| 005 | Authoritative state and database contract | 100 | 22 | 0 | 18 | 0 |
| 006 | Transaction and integrity contracts | 135 | 4 | 0 | 12 | 0 |
| 007 | Historical archive and lifecycle storage | 141 | 7 | 0 | 21 | 0 |
| 008 | World generation and exploration | 151 | 5 | 0 | 20 | 0 |
| 009 | Population and genealogy | 159 | 3 | 1 | 25 | 0 |
| 010 | Household, health and ordinary life | 167 | 8 | 0 | 12 | 0 |
| 011 | The world has hidden but consistent spiritual laws | 175 | 4 | 0 | 19 | 0 |
| 012 | Spiritual anatomy and attribute contract | 183 | 9 | 0 | 25 | 0 |
| 013 | Realms, paths, lifespans and breakthrough outcomes | 211 | 20 | 0 | 32 | 0 |
| 014 | Roots, gifts, bloodlines, Dao and supernatural specialties | 238 | 5 | 6 | 13 | 0 |
| 015 | Technique representation: an executable fictional design, not a name | 246 | 5 | 1 | 24 | 0 |
| 016 | Research, experimentation, invention and evolution | 256 | 5 | 0 | 40 | 0 |
| 017 | Deferred worked acceptance scenario: a real 5,000-year intellectual lineage | 268 | 0 | 0 | 0 | 17 |
| 018 | Fictional combat and technique interactions | 288 | 0 | 0 | 16 | 0 |
| 019 | Cosmology, fate, karma, soul and ascension | 292 | 8 | 0 | 8 | 0 |
| 020 | Material properties, renewable and finite resources | 298 | 2 | 5 | 6 | 0 |
| 021 | Shared profession and crafting engine | 302 | 15 | 0 | 11 | 0 |
| 022 | Artifact lifecycle and supernatural infrastructure | 323 | 5 | 0 | 19 | 0 |
| 023 | Spiritual ecology, species, beasts and environmental change | 331 | 0 | 0 | 21 | 0 |
| 024 | Ruins, secret domains and archaeology | 337 | 3 | 0 | 9 | 0 |
| 025 | Organizations, clans and mega-sects | 343 | 9 | 3 | 24 | 0 |
| 026 | Political geography, mortal states and immortal relations | 351 | 6 | 1 | 14 | 0 |
| 027 | Economy, markets, currencies and logistics | 357 | 5 | 13 | 15 | 0 |
| 028 | Culture, law, religion, language and ordinary technology | 365 | 9 | 1 | 24 | 0 |
| 029 | Persistent mind and local cognition | 375 | 8 | 0 | 34 | 0 |
| 030 | Shared LLM service, scheduling and replay | 385 | 3 | 0 | 24 | 0 |
| 031 | CLI and query contract | 393 | 4 | 0 | 16 | 0 |
| 032 | Metrics, counters and definitions of quality | 399 | 7 | 0 | 7 | 0 |
| 033 | Configuration, modding, setup and usability | 403 | 7 | 0 | 6 | 0 |
| 034 | Foundation packages — implementation-only now | 409 | 8 | 0 | 9 | 1 |
| 035 | Full implementation dependency backlog | 427 | 15 | 0 | 8 | 2 |
| 036 | Deferred acceptance and regression matrix — do not execute in writing sprint | 451 | 0 | 0 | 0 | 52 |
| 037 | Coverage index — all seventy previously identified project areas | 500 | 14 | 0 | 3 | 1 |
| 038 | Coding agent handoff — superseded by section 65 | 522 | 0 | 0 | 0 | 6 |
| 039 | Final design decisions and remaining uncertainties | 526 | 4 | 0 | 8 | 0 |
| 040 | Unified cultivation state, advancement and progression contracts | 534 | 2 | 6 | 14 | 0 |
| 041 | Root, talent, physique and development genetics | 542 | 2 | 0 | 22 | 0 |
| 042 | Anatomy as a configurable construction system | 550 | 2 | 0 | 15 | 0 |
| 043 | Spiritual energies, fields, resonance and transformations | 556 | 5 | 10 | 7 | 0 |
| 044 | Realm mechanics: conventional progression plus genuine alternatives | 562 | 7 | 0 | 29 | 0 |
| 045 | Bottlenecks, quality and breakthrough pipeline | 570 | 5 | 14 | 6 | 0 |
| 046 | Spiritual experience, mind, learning and mastery | 576 | 4 | 1 | 26 | 0 |
| 047 | Open-ended technique invention, manuscript engineering and research | 584 | 5 | 0 | 35 | 0 |
| 048 | Seclusion, schedules, spiritual conditions and immortality | 594 | 3 | 5 | 15 | 0 |
| 049 | Special gifts, curses, bloodlines and unusual cultivation | 600 | 0 | 0 | 22 | 0 |
| 050 | Inner worlds, domains, Heavenly Dao and spiritual frontiers | 606 | 4 | 1 | 14 | 0 |
| 051 | Spiritual encounters and nonviolent utility | 612 | 2 | 0 | 16 | 0 |
| 052 | Geography, procedural generation, climate and travel | 620 | 2 | 0 | 18 | 0 |
| 053 | Household, life cycle, education and mortal opportunities | 626 | 3 | 1 | 17 | 0 |
| 054 | Spiritual ecology, beasts and living resources | 632 | 0 | 0 | 24 | 0 |
| 055 | Materials, grades, production, alchemy and medicine | 638 | 0 | 0 | 31 | 0 |
| 056 | Artifact engineering, formations, talismans and spiritual infrastructure | 646 | 0 | 0 | 27 | 0 |
| 057 | Exploration, hidden realms, inheritance sites and opportunities | 652 | 0 | 0 | 16 | 0 |
| 058 | Economic foundations and specialization | 656 | 3 | 4 | 23 | 0 |
| 059 | Clans, sects, academies, guilds and organizations | 662 | 0 | 0 | 26 | 0 |
| 060 | Government, territories, law, diplomacy and culture | 668 | 4 | 1 | 26 | 0 |
| 061 | Individual decision-making across all systems | 676 | 7 | 2 | 27 | 0 |
| 062 | Observer CLI is the first actual user experience | 684 | 4 | 0 | 19 | 0 |
| 063 | Deferred player-facing design — preserve, do not implement in this writing sprint | 692 | 0 | 0 | 0 | 25 |
| 064 | Additional content packs and novel-derived design prompts | 700 | 3 | 0 | 10 | 0 |
| 065 | Implementation-first sprint instructions — highest authority for the next coding session | 706 | 18 | 0 | 57 | 1 |
| 066 | Civilization-wide discovery of cultivation and unknown realms | 758 | 2 | 0 | 23 | 0 |
| 067 | Cultivation quality, hidden levels, degradation and specialized progression | 768 | 5 | 8 | 9 | 0 |
| 068 | Martial arts curricula, personal styles and intellectual genealogy | 776 | 0 | 0 | 29 | 0 |
| 069 | Research institutions, experimental quality and transmission economics | 786 | 0 | 0 | 24 | 0 |
| 070 | Long-term spiritual eras, rare phenomena and world equilibrium | 794 | 4 | 0 | 18 | 0 |
| 071 | Ancient immortals, long seclusion and spiritual identity continuity | 802 | 3 | 4 | 11 | 0 |
| 072 | Supernatural support systems and collective practice | 808 | 3 | 6 | 10 | 0 |
| 073 | Household budgets, daily routines and personal life | 814 | 5 | 1 | 16 | 0 |
| 074 | Social ties, values, personal development and cognitive contract refinements | 822 | 3 | 1 | 18 | 0 |
| 075 | Institutional traditions, founder legacies and internal administration | 830 | 3 | 1 | 19 | 0 |
| 076 | Political geography, law, public works and civic life | 838 | 5 | 1 | 11 | 0 |
| 077 | Economic edge cases, services and property | 844 | 9 | 7 | 3 | 0 |
| 078 | Ordinary technology, art, language, cultural change and historical memory | 850 | 3 | 0 | 20 | 0 |
| 079 | Geography, ecology, exploration and opportunity details | 858 | 7 | 0 | 21 | 0 |
| 080 | Items, professions, spatial custody and preservation details | 866 | 4 | 0 | 20 | 0 |
| 081 | Observer data contract and the full inspection backlog | 874 | 15 | 0 | 16 | 1 |
| 082 | Individual and institutional counters, classifications and query semantics | 893 | 6 | 0 | 11 | 0 |
| 083 | Scheduling, deterministic execution, identity and storage refinements | 901 | 7 | 0 | 24 | 0 |
| 084 | Fine-grained edge-case acceptance register — preserve for later verification | 909 | 0 | 0 | 0 | 52 |
| 085 | Consolidated coverage and coding-agent reconciliation | 964 | 23 | 0 | 43 | 1 |
| 086 | Foundation architecture, perfection, debt and consolidation | 1010 | 7 | 9 | 12 | 0 |
| 087 | Composite arts, curriculum ecosystems and skill expression | 1020 | 1 | 0 | 25 | 0 |
| 088 | Identity continuity, mortal anchors and ancient lives | 1028 | 4 | 1 | 18 | 0 |
| 089 | Environmental knowledge, tribulation byproducts and rare opportunity convergence | 1036 | 5 | 0 | 20 | 0 |
| 090 | Spiritual ecology, depletion, pollution and long-cycle recovery | 1044 | 5 | 0 | 17 | 0 |
| 091 | Karma, heavenly recognition, ascension and information limits | 1050 | 4 | 0 | 14 | 0 |
| 092 | Spiritual residues, recovery, and unorthodox traditions | 1056 | 6 | 6 | 7 | 0 |
| 093 | Teaching gatherings, collective insight and scholarly institutions | 1062 | 6 | 3 | 9 | 0 |
| 094 | Shared profession contract and progression | 1070 | 3 | 0 | 24 | 0 |
| 095 | Alchemy: fictional material science, medicine products and recipe lineages | 1080 | 0 | 0 | 35 | 0 |
| 096 | Talisman engineering and symbolic inscription science | 1090 | 0 | 0 | 25 | 0 |
| 097 | Formations as supernatural civil engineering | 1096 | 3 | 0 | 24 | 0 |
| 098 | Artifact refinement, material engineering and living treasures | 1104 | 4 | 1 | 25 | 0 |
| 099 | Spiritual agriculture, botany, husbandry and resource stewardship | 1112 | 0 | 0 | 20 | 0 |
| 100 | Beast husbandry, symbiosis and nonhuman cultivation professions | 1118 | 0 | 0 | 21 | 0 |
| 101 | Spiritual medicine, condition research and care institutions | 1124 | 0 | 21 | 0 | 0 |
| 102 | Inscription, languages, translation, calligraphy and scripture engineering | 1130 | 0 | 0 | 19 | 0 |
| 103 | Divination, geomancy, astronomy and fictional instruments | 1136 | 4 | 0 | 16 | 0 |
| 104 | Puppets, constructs, automation and artificial spiritual life | 1142 | 7 | 4 | 7 | 0 |
| 105 | Spiritual cuisine, beverages, textile arts, music and other ordinary professions | 1148 | 5 | 0 | 13 | 0 |
| 106 | Spatial engineering, architecture, logistics and service infrastructure | 1154 | 4 | 0 | 15 | 0 |
| 107 | Cross-profession invention, standards and production networks | 1160 | 2 | 0 | 29 | 0 |
| 108 | Everyday objects, social rituals and small opportunities | 1181 | 0 | 0 | 23 | 0 |
| 109 | Cross-system causal chains and failure propagation | 1202 | 8 | 0 | 13 | 0 |
| 110 | Additional future acceptance register and operational limits | 1217 | 0 | 0 | 0 | 40 |
| 111 | Coding-agent integration and autonomous expansion authority | 1256 | 16 | 0 | 18 | 1 |

### Evidence citation follow-up

Source-marked requirements with missing literal file paths (correct paths first; do not infer behavior from filename):
- None found in explicit full Python-path references.

Source-marked requirements requiring explicit source-path or symbol citation review: R001-L0045-7, R002-L0049-6, R002-L0049-7, R002-L0080-3, R002-L0080-4, R003-L0084-7, R004-L0098-2, R004-L0098-3, R005-L0102-1, R005-L0102-6, R005-L0108-1, R008-L0153-9, R008-L0155-3, R009-L0161-9, R010-L0169-5, R014-L0240-4, R019-L0294-10, R020-L0300-4, R020-L0300-9, R021-L0304-6, R021-L0304-7, R021-L0321-1, R022-L0327-8, R025-L0349-2, R025-L0349-3, R025-L0349-4, R027-L0359-6, R027-L0359-7, R027-L0359-9, R028-L0371-2, R028-L0371-14, R029-L0379-7, R031-L0395-9, R032-L0401-4, R032-L0401-11, R033-L0405-2, R033-L0405-8, R033-L0405-12, R033-L0405-13, R034-L0415-1, R034-L0421-1, R034-L0422-1, R035-L0433-1, R035-L0434-1, R035-L0435-1, R035-L0436-1, R035-L0437-1, R035-L0438-1, R035-L0439-1, R035-L0440-1, R035-L0441-1, R035-L0442-1, R035-L0443-1, R035-L0444-1, R037-L0507-1, R037-L0508-1, R037-L0509-1, R037-L0510-1, R037-L0511-1, R037-L0512-1, R037-L0513-1, R037-L0514-1, R037-L0515-1, R037-L0516-1, R037-L0517-1, R037-L0518-1, R037-L0519-1, R039-L0528-1, R039-L0532-3, R043-L0560-3, R045-L0572-7, R045-L0572-9, R046-L0578-11, R051-L0614-2, R052-L0624-10, R053-L0628-13, R058-L0658-6, R060-L0670-7, R060-L0670-8, R060-L0672-3, R061-L0678-2, R061-L0680-5, R065-L0708-7, R065-L0708-9, R065-L0708-10, R065-L0717-1, R065-L0718-1, R065-L0719-1, R065-L0720-1, R065-L0721-1, R065-L0722-1, R065-L0723-1, R065-L0724-1, R065-L0725-1, R065-L0726-1, R065-L0727-1, R065-L0730-3, R065-L0730-4, R066-L0764-9, R070-L0796-4, R070-L0800-3, R072-L0812-3, R072-L0812-6, R073-L0820-6, R074-L0828-2, R076-L0840-8, R076-L0842-1, R076-L0842-5, R077-L0848-12, R078-L0854-7, R079-L0860-6, R079-L0860-7, R080-L0872-5, R081-L0880-1, R081-L0881-1, R081-L0882-1, R081-L0883-1, R081-L0884-1, R081-L0885-1, R081-L0886-1, R081-L0889-2, R081-L0891-7, R082-L0899-6, R085-L0971-1, R085-L0972-1, R085-L0973-1, R085-L0974-1, R085-L0975-1, R085-L0976-1, R085-L0977-1, R085-L0978-1, R085-L0979-1, R085-L0980-1, R085-L0981-1, R085-L0982-1, R085-L0983-1, R085-L0984-1, R085-L0985-1, R085-L0986-1, R085-L0991-1, R085-L0991-2, R085-L0991-4, R085-L0994-3, R085-L0994-4, R086-L1014-3, R087-L1022-7, R088-L1030-4, R088-L1032-7, R090-L1046-10, R091-L1052-6, R092-L1058-7, R092-L1060-3, R093-L1064-2, R093-L1064-9, R094-L1072-2, R094-L1076-4, R098-L1106-3, R098-L1106-6, R104-L1144-4, R104-L1144-6, R104-L1144-7, R104-L1146-3, R104-L1146-7, R105-L1150-1, R105-L1150-2, R105-L1150-5, R105-L1152-1, R106-L1158-2, R106-L1158-6, R106-L1158-7, R107-L1173-1, R109-L1204-1, R109-L1204-5, R109-L1208-1, R109-L1209-1, R109-L1209-2, R109-L1210-1, R109-L1211-1, R109-L1215-4, R111-L1258-3, R111-L1258-5, R111-L1262-1, R111-L1263-1, R111-L1264-1, R111-L1265-1, R111-L1266-1, R111-L1267-1, R111-L1268-1, R111-L1269-1, R111-L1270-1, R111-L1271-1, R111-L1272-1, R111-L1273-1, R111-L1275-3

## Remaining prioritized work

- [ ] Prove transaction/ownership conservation across all monetary and physical ledgers. Currency denominations remain distinct from historical treasury and household/sect balances. Most legacy wage/tax, credit, barter and resource generation paths still lack end-to-end source/sink accounting.
- [ ] Finish physical ownership across private auction purchases, held-lot perishability, resale, household inheritance, institutional insolvency, and post-probate refunds. Wire guild medicine purchases to verified seller authority and actual custody, not fabricated delivery.
- [ ] Reconcile complete NPC choices and long-term planner/observer knowledge with actual services and contracts. Many bounded candidate sets are not representative on large populations.
- [ ] Complete population-scaled root profiles, inherited traits and root mutations across large cohorts; richer profiles are currently incrementally backfilled (small worlds fully profiled). Older contradictory root records are not blindly rewritten.
- [ ] Consolidate remaining independent/prototype systems only after tracing unique behavior, state ownership, migrations and observer access. Distinct secondary table names prevent schema collisions but do not by themselves prove semantic consolidation.
- [ ] Revisit all fixed LIMITs that restrict actual settlement/actor processing, preserving intended budgets and observer pagination. Profile the most expensive full-population scans; million-person old-save migration/annual step is a feasibility check, not acceptable throughput.
- [ ] Verify current-version save migration from more real-world snapshots, feature-disable combinations, interrupted annual/order transactions, archives, determinism, and long multi-seed runs. Preserve original saves.
- [ ] Individually review each remaining requirement in IMPLEMENTATION_REQUIREMENTS.md against source, canonical schema, execution path, observer exposure and a targeted behavioral acceptance test. Do not equate code size or table existence with specification completion.

## Runtime verification register

See PROGRESS.md for dated outcomes and the distinction between previously verified snapshots and the latest code state. No original world database was edited. All simulations use in-memory worlds or disposable copies.

## December 19 continuation checkpoint

- **Verified earlier checkpoint:** 2,844 discovered tests passed, 2,569 skipped (275 executed); later targeted regressions passed 20/20, including fresh schema/catalog, old-feature disposable migration, physical custody, private title succession/resale, producer allocations, transport loss/refund, and actual household/estate accounting. Full suite on later source was in progress at this checkpoint.
- **10,000-resident seed-91 simulation, 20 years, earlier producer-ledger checkpoint:** 12,475 living at year 20, all six materials conserved, 30 actual market transactions, 23 freight manifests and 29 auctions. Two restoration-related audit findings exposed that the field audit used project year instead of scheduled `field_year` and disturbance audit omitted completed restoration before annual observation. Patched the audits to use dated evidence and added actual initial disturbance receipts; latest seed rerun pending.
- **Functional repairs:** Reproduction requires living adult active co-resident partners, health and household resources; loan defaults are settled from actual deceased combined cash before wills/probate; private material title follows real inheritance/resale and physical ownership; stored lots age in all custody modes except active carrier custody; delayed freight applies spoilage exactly once. Six source producers now record actual yearly output, allocate aggregate ore separately, and issue physical lots from successful production only. Random independent material creation/teleportation and duplicate random local consumption are retired in favor of actual producers, consumers, markets and carrier paths.
- **Market/freight/relay integration:** order matches hand whole lots to carrier custody rather than teleporting stock. Buyer goods funds remain in delivery escrow until actual arrival, seller payment based on delivered quantity, undelivered goods refunded, bridge toll remains spent. Relay dispatch records now mirror actual freight manifests rather than independently reroll outcomes. Existing abstract historical entries are preserved and drained; no migration rewrites original saves. `filled_qty` means committed to a matched shipment; actual delivery/payment comes from contracts and transaction receipts.
- **Remaining:** original production cash-income abstractions and many specialist inventories/actors remain unconnected. General private artifact title, full resource/recipe inputs, shipping route topology and actor knowledge, capacity/scaling, broader healthcare and social decisions, and the individually unreconciled requirements remain open. Source row statuses updated for 20 evidence-specific requirements (including downgrades where previous claims were broader than behavior).

### CLI and save validation

- Interactive CLI startup, stats, `queries`, `advance 1`, and quit verified on a disposable 100-person world. A fresh 1,000-person three-year run ended with 1,017 residents and zero failed full-audit checks or pending updates.
- Fixed six duplicate pagination labels and three shadowed legacy observer pathways without removing existing registered commands. Added read-only metadata preflight for existing files, recoverable out-of-range CLI integers, connection cleanup on migration failure, and early unsupported-version rejection. The latest verified regression-matrix checkpoint passed all 67 tests; the separately exercised page/nonexistent-ID variants (607 cases) produced no exceptions.
- The original version-1 save has one million residents. Its disposable branch migrated to version 4 (1,164 tables), with `PRAGMA quick_check` returning `ok` and no foreign-key violations. The annual step was still running at the verification checkpoint. No claim of million-resident annual throughput or full specification completion is made.
