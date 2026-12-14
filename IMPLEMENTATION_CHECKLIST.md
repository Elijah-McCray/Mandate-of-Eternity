# Implementation Checklist — Mandate of Eternity

This checklist tracks delivery against the full 111-section master implementation specification. “Existing prototype” means related source exists; it does not claim full compliance. Deferred verification and player-facing work remain governed by the specification. Update status and notes as production code is added in later sessions.

## Active repository checkpoint

Continue the 111-section specification directly in this repository. Keep the original saves intact. The user requested a 40,000-line milestone alongside the implementation goal. Count physical lines in mandate.py and mandate_sim/**/*.py only. Exclude tests, archives, legacy copies, patches and generated output. Do not pad the count.

The starting checkout at bfe6319 had 19,138 physical source lines. The current checkpoint has 24,508 physical Python lines and 21,493 nonblank lines excluding full-line comments across mandate.py and mandate_sim/**/*.py. This is a source inventory, not a measure of feature completion.

### Written, unverified

- Recovered the previous scheduler and connected work deadlines, lifespan events, reserve payments, recurrence, failure history and event causes to annual advancement.
- Added inner practice work orders with versioned wake events, interruption, settlement and channel escrow. The annual step remains the transaction boundary.
- Added structural load to the existing breakthrough evaluator. Larger structures require more progress and preparation. Existing cultivators receive a first-observed structure on advancement. The simulation does not reconstruct earlier architecture history.
- Added heart trials for personal setbacks, local losses, betrayal and lifespan pressure. Added reflection and desperate cultivation actions.
- Added qi transfers and repayment terms. Unpaid loans affect social trust. They do not remove a realm.
- Added composite trials, repeatable research, codification and constituent lineage. The existing teaching system can transmit the resulting technique.
- Added temporary terrain traces using a fraction of consumed progress as the energy proxy. Local perception and actual trace properties are separate. Bound residue requires two escaped units per item.
- Added cultivation identity anchors, optional configured Dao assimilation, karma relations, and local heavenly signals.
- Added local public production orders, finite service lots, resource and wage ledgers, and shared cross-discipline review projects.
- Connected service lots to repairs, care, archives, herb strains, field surveys, and civic constructs.
- Added sect curricula, sponsored lessons, prerequisite tracking, attendance, and mastery records.
- Added testimony, scoped personal beliefs, confidence decay, death notices, and retelling provenance.

### Remaining integration

- Extend the annual clock to finer boundaries and migrate older disciplines to shared reservations. Existing regimens and seclusion still have their own lifecycles.
- Extend recipe properties, shared material custody, equipment, profession prerequisites, recipe access and research findings into a unified craft compiler. The current public production network is a connected first layer.
- Extend design discovery, external supports, bridge research and output limits beyond annual training. The prototype still uses five named realms including Mortal.
- Add curriculum prerequisites, version-aware manuscript access and long-distance transmission. Component snapshots preserve the original trial even if later reviews change the source form.
- Extend local loss awareness to delivered news, institutional residue custody and convergent opportunities. Trace study currently uses local access.
- Add typed local research projects that join a mentor, apprentice and an institution around a versioned technique or production design.
- Continue the outstanding sections below. Defer simulation runs, tests, lint, benchmarks and graphics as requested.

## Current writing pass

- [x] Reset the previous uncommitted source edits at the user's direction; continue from committed project files.
- [x] Add persistent deterministic event queue tables and runtime service.
- [x] Integrate persisted natural-lifespan events with annual world advancement and legacy-save migration.
- [x] Align new-world population and common-root defaults with the specification; make founder root frequency configurable from the CLI.
- [x] Add scheduler summary, paginated queue listing, failed-event retry/cancel, and lifespan-queue reconciliation.
- [x] Batch lifespan-event backfill to avoid building a full-population event list in memory.
- [x] Add persisted finite/infinite recurring-event series with transactional handler savepoints and an additive save migration.
- [x] Add observer listing for recurring series and cancellation of series through their occurrence records.
- [ ] Continue integrating remaining requirements; no tests, simulations, benchmarks, lint, or debugging during this writing pass.

## Section-by-section coverage

| Section | Requirement | Status |
|---:|---|---|
| 001 | Goal and modes | Existing prototype; full contract not yet reconciled |
| 002 | Canonical conventions and initial configuration | Existing prototype; full contract not yet reconciled |
| 003 | Module boundaries and runtime ownership | Existing prototype; full contract not yet reconciled |
| 004 | Event-driven time and deterministic execution | partially-written — durable queue, phases, causes and annual dispatch |
| 005 | Authoritative state and database contract | Partial; reconcile to full contract |
| 006 | Transaction and integrity contracts | partially-written — order savepoints and escrow settlement |
| 007 | Historical archive and lifecycle storage | Existing prototype; full contract not yet reconciled |
| 008 | World generation and exploration | Existing prototype; full contract not yet reconciled |
| 009 | Population and genealogy | Partial; reconcile to full contract |
| 010 | Household, health and ordinary life | Existing prototype; full contract not yet reconciled |
| 011 | The world has hidden but consistent spiritual laws | Existing prototype; full contract not yet reconciled |
| 012 | Spiritual anatomy and attribute contract | Existing prototype; full contract not yet reconciled |
| 013 | Realms, paths, lifespans and breakthrough outcomes | partially-written — legacy realm ladder with structural gates |
| 014 | Roots, gifts, bloodlines, Dao and supernatural specialties | Existing prototype; full contract not yet reconciled |
| 015 | Technique representation: an executable fictional design, not a name | Existing prototype; full contract not yet reconciled |
| 016 | Research, experimentation, invention and evolution | partially-written — repeatable composite trials and codification |
| 017 | Deferred worked acceptance scenario: a real 5,000-year intellectual lineage | Deferred per specification |
| 018 | Fictional combat and technique interactions | Existing prototype; full contract not yet reconciled |
| 019 | Cosmology, fate, karma, soul and ascension | Existing prototype; full contract not yet reconciled |
| 020 | Material properties, renewable and finite resources | Existing prototype; full contract not yet reconciled |
| 021 | Shared profession and crafting engine | Existing prototype; full contract not yet reconciled |
| 022 | Artifact lifecycle and supernatural infrastructure | Existing prototype; full contract not yet reconciled |
| 023 | Spiritual ecology, species, beasts and environmental change | Existing prototype; full contract not yet reconciled |
| 024 | Ruins, secret domains and archaeology | Existing prototype; full contract not yet reconciled |
| 025 | Organizations, clans and mega-sects | Existing prototype; full contract not yet reconciled |
| 026 | Political geography, mortal states and immortal relations | Existing prototype; full contract not yet reconciled |
| 027 | Economy, markets, currencies and logistics | Existing prototype; full contract not yet reconciled |
| 028 | Culture, law, religion, language and ordinary technology | Existing prototype; full contract not yet reconciled |
| 029 | Persistent mind and local cognition | partially-written — event-linked distress, reflection and lifespan urgency |
| 030 | Shared LLM service, scheduling and replay | Existing prototype; full contract not yet reconciled |
| 031 | CLI and query contract | Partial; reconcile to full contract |
| 032 | Metrics, counters and definitions of quality | Existing prototype; full contract not yet reconciled |
| 033 | Configuration, modding, setup and usability | Existing prototype; full contract not yet reconciled |
| 034 | Foundation packages — implementation-only now | Existing prototype; full contract not yet reconciled |
| 035 | Full implementation dependency backlog | Existing prototype; full contract not yet reconciled |
| 036 | Deferred acceptance and regression matrix — do not execute in writing sprint | Deferred per specification |
| 037 | Coverage index — all seventy previously identified project areas | Existing prototype; full contract not yet reconciled |
| 038 | Coding agent handoff — superseded by section 65 | Existing prototype; full contract not yet reconciled |
| 039 | Final design decisions and remaining uncertainties | Existing prototype; full contract not yet reconciled |
| 040 | Unified cultivation state, advancement and progression contracts | Existing prototype; full contract not yet reconciled |
| 041 | Root, talent, physique and development genetics | Existing prototype; full contract not yet reconciled |
| 042 | Anatomy as a configurable construction system | Existing prototype; full contract not yet reconciled |
| 043 | Spiritual energies, fields, resonance and transformations | Existing prototype; full contract not yet reconciled |
| 044 | Realm mechanics: conventional progression plus genuine alternatives | Existing prototype; full contract not yet reconciled |
| 045 | Bottlenecks, quality and breakthrough pipeline | partially-written — preparation, structural burden and recorded trial costs |
| 046 | Spiritual experience, mind, learning and mastery | Existing prototype; full contract not yet reconciled |
| 047 | Open-ended technique invention, manuscript engineering and research | Existing prototype; full contract not yet reconciled |
| 048 | Seclusion, schedules, spiritual conditions and immortality | partially-written — practice slots, seclusion exclusion and interruption |
| 049 | Special gifts, curses, bloodlines and unusual cultivation | Existing prototype; full contract not yet reconciled |
| 050 | Inner worlds, domains, Heavenly Dao and spiritual frontiers | Existing prototype; full contract not yet reconciled |
| 051 | Spiritual encounters and nonviolent utility | Existing prototype; full contract not yet reconciled |
| 052 | Geography, procedural generation, climate and travel | Existing prototype; full contract not yet reconciled |
| 053 | Household, life cycle, education and mortal opportunities | Existing prototype; full contract not yet reconciled |
| 054 | Spiritual ecology, beasts and living resources | Existing prototype; full contract not yet reconciled |
| 055 | Materials, grades, production, alchemy and medicine | Existing prototype; full contract not yet reconciled |
| 056 | Artifact engineering, formations, talismans and spiritual infrastructure | Existing prototype; full contract not yet reconciled |
| 057 | Exploration, hidden realms, inheritance sites and opportunities | Existing prototype; full contract not yet reconciled |
| 058 | Economic foundations and specialization | Existing prototype; full contract not yet reconciled |
| 059 | Clans, sects, academies, guilds and organizations | Existing prototype; full contract not yet reconciled |
| 060 | Government, territories, law, diplomacy and culture | Existing prototype; full contract not yet reconciled |
| 061 | Individual decision-making across all systems | Existing prototype; full contract not yet reconciled |
| 062 | Observer CLI is the first actual user experience | Partial; reconcile to full contract |
| 063 | Deferred player-facing design — preserve, do not implement in this writing sprint | Deferred per specification |
| 064 | Additional content packs and novel-derived design prompts | Existing prototype; full contract not yet reconciled |
| 065 | Implementation-first sprint instructions — highest authority for the next coding session | Existing prototype; full contract not yet reconciled |
| 066 | Civilization-wide discovery of cultivation and unknown realms | Existing prototype; full contract not yet reconciled |
| 067 | Cultivation quality, hidden levels, degradation and specialized progression | Existing prototype; full contract not yet reconciled |
| 068 | Martial arts curricula, personal styles and intellectual genealogy | Existing prototype; full contract not yet reconciled |
| 069 | Research institutions, experimental quality and transmission economics | partially-written — sect lectures and cross-disciplinary production review |
| 070 | Long-term spiritual eras, rare phenomena and world equilibrium | Existing prototype; full contract not yet reconciled |
| 071 | Ancient immortals, long seclusion and spiritual identity continuity | Existing prototype; full contract not yet reconciled |
| 072 | Supernatural support systems and collective practice | Existing prototype; full contract not yet reconciled |
| 073 | Household budgets, daily routines and personal life | partially-written — existing household routines plus service allocation |
| 074 | Social ties, values, personal development and cognitive contract refinements | Existing prototype; full contract not yet reconciled |
| 075 | Institutional traditions, founder legacies and internal administration | Existing prototype; full contract not yet reconciled |
| 076 | Political geography, law, public works and civic life | Existing prototype; full contract not yet reconciled |
| 077 | Economic edge cases, services and property | Existing prototype; full contract not yet reconciled |
| 078 | Ordinary technology, art, language, cultural change and historical memory | Existing prototype; full contract not yet reconciled |
| 079 | Geography, ecology, exploration and opportunity details | Existing prototype; full contract not yet reconciled |
| 080 | Items, professions, spatial custody and preservation details | Existing prototype; full contract not yet reconciled |
| 081 | Observer data contract and the full inspection backlog | partially-written — inspection commands and watch metrics |
| 082 | Individual and institutional counters, classifications and query semantics | Existing prototype; full contract not yet reconciled |
| 083 | Scheduling, deterministic execution, identity and storage refinements | partially-written — signed tick guard, bounded cascades and versioned work |
| 084 | Fine-grained edge-case acceptance register — preserve for later verification | Deferred per specification |
| 085 | Consolidated coverage and coding-agent reconciliation | Existing prototype; full contract not yet reconciled |
| 086 | Foundation architecture, perfection, debt and consolidation | partially-written — six designs, reconstruction, upkeep, consolidation and qi obligations |
| 087 | Composite arts, curriculum ecosystems and skill expression | partially-written — trials, codification, constituent lineage, sect curricula |
| 088 | Identity continuity, mortal anchors and ancient lives | Existing prototype; full contract not yet reconciled |
| 089 | Environmental knowledge, tribulation byproducts and rare opportunity convergence | partially-written — local imprints, decaying residue, field signals and study |
| 090 | Spiritual ecology, depletion, pollution and long-cycle recovery | Existing prototype; full contract not yet reconciled |
| 091 | Karma, heavenly recognition, ascension and information limits | Existing prototype; full contract not yet reconciled |
| 092 | Spiritual residues, recovery, and unorthodox traditions | Existing prototype; full contract not yet reconciled |
| 093 | Teaching gatherings, collective insight and scholarly institutions | partially-written — funded sect curricula and evidence based attendance |
| 094 | Shared profession contract and progression | partially-written — commissioned local work, skill evidence, service lots |
| 095 | Alchemy: fictional material science, medicine products and recipe lineages | Existing prototype; full contract not yet reconciled |
| 096 | Talisman engineering and symbolic inscription science | Existing prototype; full contract not yet reconciled |
| 097 | Formations as supernatural civil engineering | Existing prototype; full contract not yet reconciled |
| 098 | Artifact refinement, material engineering and living treasures | Existing prototype; full contract not yet reconciled |
| 099 | Spiritual agriculture, botany, husbandry and resource stewardship | Existing prototype; full contract not yet reconciled |
| 100 | Beast husbandry, symbiosis and nonhuman cultivation professions | Existing prototype; full contract not yet reconciled |
| 101 | Spiritual medicine, condition research and care institutions | Existing prototype; full contract not yet reconciled |
| 102 | Inscription, languages, translation, calligraphy and scripture engineering | Existing prototype; full contract not yet reconciled |
| 103 | Divination, geomancy, astronomy and fictional instruments | Existing prototype; full contract not yet reconciled |
| 104 | Puppets, constructs, automation and artificial spiritual life | Existing prototype; full contract not yet reconciled |
| 105 | Spiritual cuisine, beverages, textile arts, music and other ordinary professions | Existing prototype; full contract not yet reconciled |
| 106 | Spatial engineering, architecture, logistics and service infrastructure | Existing prototype; full contract not yet reconciled |
| 107 | Cross-profession invention, standards and production networks | partially-written — interdisciplinary reviews of production evidence |
| 108 | Everyday objects, social rituals and small opportunities | Existing prototype; full contract not yet reconciled |
| 109 | Cross-system causal chains and failure propagation | Existing prototype; full contract not yet reconciled |
| 110 | Additional future acceptance register and operational limits | Deferred per specification |
| 111 | Coding-agent integration and autonomous expansion authority | Existing prototype; full contract not yet reconciled |

## Current source notes

- Scheduler code: `mandate_sim/runtime/scheduler.py`.
- World integration and observer commands: `mandate.py`.
- The recurring scheduler and current annual world loop have not yet been connected to every periodic subsystem.
- New implementation is unverified by design until the user requests the deferred verification phase.

