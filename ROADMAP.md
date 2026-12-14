# Mandate of Eternity — development roadmap

Confirmed direction: AI-led development; observer-first, single-world simulation; 10,000 starting individuals by default, configurable toward millions as performance work permits; individual records for all, including the deceased; variable simulation detail. Three world presets (dawn, mortals, cultivation); normal cultivation requires roots but alternative paths planned; standard realms and discoverable alternatives; hereditary gifts with mutation; configurable lifespans; significant-event logging with optional full logging; observer CLI and future god mode. Upper realm remains abstract, with configurable rare visitors. GUI and direct character control deferred. Offline gameplay. Python and SQLite are the current production foundation.

## Implemented prototype slices
- v0.0.1: individual population, basic stats, ancestry, descendants, annual cultivation and population, persistence.
- v0.0.2: sparse social behavior, fixed personality traits, goal scoring, agreement/betrayal/reconciliation logic, decision traces, social counters, search, schema migration.
- v0.0.3: regional food and demographic limits, settlement migration, individual technique inventories and variant lineages, local teaching and manuscript loss, spiritual gift effects, clan and sect membership/succession, persistent NPC plans, searchable chronicle.
- v0.0.4: household partnerships, child residence, group migration, estates, professions and apprenticeships, production and trade, public works, illness episodes, crafted cultivation artifacts, social recall.
- In-place development in the v0.0.4 folder added expanding settlements, councils and elections, regional leagues, roads and freight, markets, crop rotation, water sharing, schools, guardianship, public finance, diplomacy, and emergency procurement.
- Cultivation now includes hereditary bloodlines, rootless traditions, sect ranks, Dao insights, tribulations, alchemy, formations, rituals, talismans, private instruction, public archives, expeditions, and upper-realm audiences.
- Observer tools now include an indexed public chronicle, family and household history, population profiles, geographic overlays, saved branches, export reports, integrity audits, watches, and phase timings.

## Planned milestones (not completed)
1. Benchmark long-run population stability, tune food and fertility, and add settlement founding.
2. Extend knowledge with long-distance book markets, additional research methods, and deeper technique mechanics.
3. Extend household formation preferences, regional political conflicts, sect succession, and collective goals.
4. Cultivation depth: roots and affinities, Dao bones, special eyes, physiques, souls, bloodlines, Qi anatomy, foundation, bottlenecks, tribulations, Dao comprehension, seclusion, alternative advancement, configurable lifespan rules.
5. NPC agency: multistep planning, memories, beliefs, changing traits, obligations, family/organizational loyalty, secrets, betrayal, diplomacy, reconciliation and traceable reasoning.
6. Economy, resources, professions, spiritual ecology, artifacts, alchemy, formations and talismans.
7. Cultures, religions, civilizations, political development, historical ruins, inheritances, reincarnation, ascension and upper-realm visitors.
8. Observer tooling: complete paginated family trees, historical searches, aggregate/individual counters, watchlists, condition-based advancement, exports, optional world edits, snapshots and save branching.
9. Scale and reliability: deepen the persisted event scheduler, deterministic replay, save migration, and multi-million and long-history benchmarks; no assumed performance targets.
10. Later: direct character control and graphical interface.

Every milestone must ship with executable tests and documented limitations. Never claim an unimplemented feature is complete. Maintain one authoritative world state and separate in-world beliefs from observer knowledge.
