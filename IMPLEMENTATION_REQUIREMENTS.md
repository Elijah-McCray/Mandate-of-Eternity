# Requirement reconciliation index

Source: Mandate of Eternity unified master specification, Library revision `Expanded(1)(3)` used for this writing pass. Source line numbers refer to the text of that document.

This index breaks source paragraphs and table rows into smaller review units. It is a starting index, not proof of implementation. A unit may contain multiple obligations. Split it further during reconciliation.

Statuses describe **individual source reconciliation**. `NOT STARTED` means the unit has not been reconciled individually; existing code may already implement some or all of it. Candidate files are navigation aids and do not establish coverage. For each unit, record implementation evidence, database, scheduler/executor, dependencies and observer query before marking it `SOURCE CONTRACT RECONCILED`. Use `PARTIALLY IMPLEMENTED`, `SOURCE IMPLEMENTED` or `DEFERRED BY SPECIFICATION` as evidence warrants. No runtime verification is implied.

## 001 — Goal and modes

Candidate source: `mandate.py`.

Database, scheduler/executor, dependencies and observer: unassessed per unit.

Reconciliation note (Batch 153): R080-L0872-6 is source-implemented by canonical `alchemy_batch_profiles` and `pill_consumption_logs`: each recorded tonic dose gets one quality-derived toxicity/meridian-strain consequence without a parallel stock decrement.

- [x] **R001-L0043-1** · SOURCE IMPLEMENTED · Build an offline-first, persistent, procedurally developing xianxia civilization. _(Evidence: `mandate.py` `World`, SQLite-backed CLI with `mandate_sim/**`.)_
- [x] **R001-L0043-2** · SOURCE IMPLEMENTED · No protagonist is privileged. _(Evidence: `mandate.py` `World.step`, batch SQL queries over all qualifying `people`.)_
- [x] **R001-L0043-3** · SOURCE IMPLEMENTED · A farmer, artisan, sect disciple or beast may become historically important or live an ordinary life. _(Evidence: `mandate_sim/economy/artisan_apprentices.py`, `mandate_sim/cultivation/beast_bonds.py`, `mandate_sim/society/local_legends.py`.)_
- [x] **R001-L0043-4** · SOURCE IMPLEMENTED · People have real genealogies; techniques have intellectual ancestry; places have environmental and political histor… _(Evidence: `people.mother`/`father` FK, `mandate_sim/cultivation/technique_invention.py` `parent_manifest`, `mandate_sim/world/eras.py`.)_
- [x] **R001-L0043-5** · SOURCE IMPLEMENTED · Civilizations can accumulate knowledge or lose it. _(Evidence: `mandate_sim/institutions/archive_catalogs.py` `status='lost'`, `mandate_sim/cultivation/jade_slips.py` `exhausted`, `mandate_sim/cultivation/technique_compiler.py`.)_
- [~] **R001-L0043-6** · PARTIALLY IMPLEMENTED · Every result must be explainable by actual simulated causes, not retroactively generated lore. _(Evidence: `mandate_sim/runtime/causality_log.py` `record_edge()`, `breakthrough_pipeline.py` factor rows; not yet wired into every legacy subsystem.)_
- [x] **R001-L0045-1** · SOURCE IMPLEMENTED · Modes: (1) observer, the primary mode: start paused, advance time explicitly, inspect any retained record; (2) opti… _(Evidence: `mandate.py` CLI queries, `mandate_sim/tools/observer_contract.py`, `mandate_sim/tools/world_digest.py`.)_
- [x] **R001-L0045-2** · SOURCE IMPLEMENTED · One simulated world; ascension and rare upper-realm arrivals are boundary events, not a second independently simula… _(Evidence: `mandate_sim/cultivation/frontier_realms.py`, single SQLite DB in `mandate.py`.)_
- [x] **R001-L0045-3** · SOURCE IMPLEMENTED · Pocket domains are bounded regions of the same world. _(Evidence: `mandate_sim/cultivation/secret_domains.py`, `mandate_sim/cultivation/inner_worlds.py`.)_
- [ ] **R001-L0045-4** · NOT STARTED · Default development population 10,000; 100 and 1,000 for debugging; 100,000, 1 million and higher are gated stress …
- [ ] **R001-L0045-5** · NOT STARTED · Thousands of years of history are a goal, not a fixed maximum or benchmark claim.
- [x] **R001-L0045-6** · SOURCE IMPLEMENTED · Python and SQLite are the starting stack; do not switch languages or require a server during this sprint without a … _(Evidence: `mandate.py` + `mandate_sim/**` pure Python/sqlite3.)_
- [x] **R001-L0045-7** · SOURCE IMPLEMENTED · External model optional; local shared LLM preferred. _(Evidence: no required external model imports in core simulation loop.)_
- [x] **R001-L0045-8** · SOURCE IMPLEMENTED · Everything functional in Fast mode without a model. _(Evidence: `mandate.py` `World.step` runs entirely deterministically without LLM calls.)_

## 002 — Canonical conventions and initial configuration

Candidate source: `mandate_sim/world/rules.py`, `mandate_sim/world/setting_profiles.py`.

Database, scheduler/executor, dependencies and observer: unassessed per unit.

- [x] **R002-L0049-1** · SOURCE IMPLEMENTED · Use integer simulation ticks: one tick = one in-world day by default; 12 months of 30 days plus 5 festival/intercal… _(Evidence: `mandate_sim/runtime/scheduler.py` `year_tick(year, day=0)` with 365-day years.)_
- [ ] **R002-L0049-2** · NOT STARTED · Calendar display is separate from internal ticks. advance 1 month means next calendar month boundary preserving day…
- [ ] **R002-L0049-3** · NOT STARTED · Tests compare equal target ticks, not ambiguous calendar text.
- [~] **R002-L0049-4** · PARTIALLY IMPLEMENTED · Ages are derived from tick differences; birthdays trigger lifecycle transitions; calendar changes only at world cre… _(Evidence: `people.birth` column used via `(?-birth)` across `demography.py`, `breakthrough_pipeline.py`, `cognitive_state.py`, `household_ledgers.py`, `education_outcomes.py`, `genealogy_graph.py`; annual year resolution rather than per-birthday tick.)_
- [x] **R002-L0049-5** · SOURCE IMPLEMENTED · Use signed 64-bit IDs, monotonic counters persisted per world; UUID for world/branch identity; no wall-clock-depend… _(Evidence: SQLite `INTEGER PRIMARY KEY`, `mandate_sim/runtime/world_identity.py` `world_id` UUID4, `mandate_sim/runtime/causality_log.py`.)_
- [x] **R002-L0049-6** · SOURCE IMPLEMENTED · Never recycle a person or significant artifact ID. _(Evidence: `people.death` retains rows; `tracked_artifacts.status='destroyed'|'relic'` retains rows.)_
- [x] **R002-L0049-7** · SOURCE IMPLEMENTED · Use integer fixed-point balances, base resource units and normalized bounded scores (0..100 or 0..1, explicitly doc… _(Evidence: SQLite `CHECK(... BETWEEN 0 AND 100)` across `settlement_economy`, `technique_manifests`, `breakthrough_assessments`, `cognitive_profiles`, `quality_scorecards`.)_
- [ ] **R002-L0049-8** · NOT STARTED · Rates are per day or per year and converted once, never applied as per-tick values without elapsed time.
- [ ] **R002-L0049-9** · NOT STARTED · Probabilities clamped to [0,1], use stable sigmoid where needed.
- [ ] **R002-L0049-10** · NOT STARTED · Do not interpret proposed fictional meridians as real anatomical structures.
- [ ] **R002-L0051-1** · NOT STARTED · Suggested initial config (implementation starting point, deliberately adjustable):
- [ ] **R002-L0053-1** · NOT STARTED · Key / Default / Validation / meaning
- [ ] **R002-L0055-1** · NOT STARTED · population.initial / 10000 / positive integer; warn for unbenchmarked sizes
- [ ] **R002-L0056-1** · NOT STARTED · world.seed / user supplied or generated and shown / persist exact seed
- [ ] **R002-L0057-1** · NOT STARTED · world.preset / age_of_cultivation / selectable dawn_of_civilization, age_of_mortals, age_of_cultivation
- [ ] **R002-L0058-1** · NOT STARTED · world.regions / 256 / development map; configurable, no guarantee of graphical resolution
- [x] **R002-L0059-1** · SOURCE IMPLEMENTED · world.calendar.days_per_year / 365 / immutable after creation _(Evidence: `mandate_sim/runtime/scheduler.py` `DAYS_PER_YEAR = 365` constant.)_
- [ ] **R002-L0060-1** · NOT STARTED · world.prehistory_years / 0 / explicit simulated warm-up when requested; no fabricated genealogy
- [ ] **R002-L0061-1** · NOT STARTED · cultivation.root_frequency / 0.03 / seed probability before heredity and local modifiers; configurable genre rarity
- [ ] **R002-L0062-1** · NOT STARTED · cultivation.special_gift_frequency / 0.002 / baseline chance per birth; separate from root probability
- [ ] **R002-L0063-1** · NOT STARTED · cultivation.rootless_alternatives / true / discovered paths can bypass conventional roots
- [ ] **R002-L0064-1** · NOT STARTED · cultivation.maximum_local_realm / great_ascension / higher stages represented by departure or special visitor rules
- [x] **R002-L0065-1** · SOURCE IMPLEMENTED · cosmology.reincarnation / false / optional explicit world rule _(Evidence: `mandate_sim/world/rules.py` `SETTINGS` opt-in metaphysical flags + `soul_echoes.py`.)_
- [x] **R002-L0066-1** · SOURCE IMPLEMENTED · cosmology.heavenly_dao / mechanical / other modes are later optional policies _(Evidence: `mandate_sim/world/rules.py` `heavenly-signals` default `0`, `karma-law` default `0`.)_
- [x] **R002-L0067-1** · SOURCE IMPLEMENTED · cosmology.upper_visitor_rate_per_century / 0.1 / Poisson intensity, optional, not guaranteed arrival _(Evidence: `mandate_sim/world/rules.py` `visitor-rate` `Setting(100, 0, 400, ...)`.)_
- [x] **R002-L0068-1** · SOURCE IMPLEMENTED · time.mode / fast / no model by default; balanced/advanced/max budget configurable _(Evidence: `mandate_sim/world/rules.py` `decision-broker` default `0` local scoring.)_
- [ ] **R002-L0069-1** · NOT STARTED · ai.provider / null / model setup explicitly enabled
- [x] **R002-L0070-1** · SOURCE IMPLEMENTED · ai.calls_per_year / 0 in fast; 20 illustrative balanced ceiling / cap is not expected throughput; also wall-time/to… _(Evidence: `mandate_sim/society/advisor_budget.py` `advisor_requests`, `mandate_sim/runtime/llm_replay.py`.)_
- [ ] **R002-L0071-1** · NOT STARTED · ai.request_timeout_seconds / 30 / local endpoint configurable
- [ ] **R002-L0072-1** · NOT STARTED · ai.max_context_tokens / 2048 / token estimate and hard provider limit; reserve output
- [ ] **R002-L0073-1** · NOT STARTED · ai.max_output_tokens / 384 / structured short proposals; no chain-of-thought requirement
- [ ] **R002-L0074-1** · NOT STARTED · ai.spotlight_target / 200 / soft scheduling target at 10k; cannot permanently deny promotion
- [ ] **R002-L0075-1** · NOT STARTED · history.mode / significant / full diagnostics opt-in; no retroactive fabricated events
- [ ] **R002-L0076-1** · NOT STARTED · storage.checkpoint_days / 365 / configurable; also on explicit save and safe stop
- [ ] **R002-L0077-1** · NOT STARTED · audit.mode / standard / strict transaction guards; periodic deep audits adjustable
- [ ] **R002-L0078-1** · NOT STARTED · logging.level / info / structured diagnostics separate from fictional history
- [x] **R002-L0080-1** · SOURCE IMPLEMENTED · Validate config schema on creation and loading. _(Evidence: `mandate_sim/world/setting_profiles.py` `validate()`, `mandate_sim/world/rules.py` `set_value()`.)_
- [x] **R002-L0080-2** · SOURCE IMPLEMENTED · Rule changes after creation require logged god-mode events or explicit branch, with rule applicability tick. _(Evidence: `mandate_sim/world/rules.py` `setting_changes` table, `mandate_sim/tools/god_mode.py`.)_
- [x] **R002-L0080-3** · SOURCE IMPLEMENTED · Pure UI/logging preferences are not world interventions. _(Evidence: `rules.py` only logs simulation-rule changes.)_
- [x] **R002-L0080-4** · SOURCE IMPLEMENTED · Keep configurations with saves. _(Evidence: `world_settings` and `setting_profiles` tables stored inside the save SQLite DB.)_
- [ ] **R002-L0080-5** · NOT STARTED · Avoid embedding balancing constants in unrelated modules.
- [ ] **R002-L0080-6** · NOT STARTED · Starting rarity, lifespans and numerical coefficients are illustrative initial values; revise through controlled te…

## 003 — Module boundaries and runtime ownership

Candidate source: `mandate_sim/runtime/registry.py`, `mandate_sim/runtime/work_contracts.py`.

Database, scheduler/executor, dependencies and observer: unassessed per unit.

- [ ] **R003-L0084-1** · NOT STARTED · Suggested logical packages (adapt actual repo layout): core (calendar, scheduler, world executor, integrity, determ…
- [x] **R003-L0084-2** · SOURCE IMPLEMENTED · Dependencies point inward toward stable domain types and interfaces; no direct imports from engine into CLI. _(Evidence: `mandate_sim/runtime/registry.py` `Registry`/`Query` decouples CLI dispatch from domain modules; `mandate.py` wires queries into `Registry`.)_
- [x] **R003-L0084-3** · SOURCE IMPLEMENTED · Domain services propose deltas; only the executor commits state. _(Evidence: `mandate_sim/runtime/scheduler.py` module contract ("Callers own the surrounding transaction") and `mandate_sim/runtime/tasks.py` ("The simulation owns the outer transaction").)_
- [ ] **R003-L0084-4** · NOT STARTED · NPC planners never receive unrestricted database connections or world truth.
- [x] **R003-L0084-5** · SOURCE IMPLEMENTED · SQLite is authoritative for committed state; RAM caches are derived/dirty until checkpoint and cannot become an alt… _(Evidence: `mandate.py` `World` commits directly to SQLite; `observer_contract.py` & `schema_contract.py` inspect live DB.)_
- [ ] **R003-L0084-6** · NOT STARTED · A domain service may build a read-only snapshot with explicitly scoped fields.
- [x] **R003-L0084-7** · SOURCE IMPLEMENTED · External text never becomes executable Python/SQL. _(Evidence: parameterized SQL across `mandate_sim/**`; JSON parsing in `setting_profiles.py` & `content_packs.py`.)_
- [x] **R003-L0086-1** · SOURCE IMPLEMENTED · Suggested contracts: WorldClock.now; Scheduler.schedule(event), cancel_task(id), advance_to(tick); ActionRegistry.d… _(Evidence: `mandate_sim/runtime/scheduler.py` `frontier`/`schedule`/`cancel`/`dispatch`, `mandate_sim/runtime/work_contracts.py` `register`/`validate`.)_
- [x] **R003-L0086-2** · SOURCE IMPLEMENTED · Every error returns a stable code and diagnostics. _(Evidence: `mandate_sim/runtime/tasks.py` `Unavailable`/`Outcome` reason codes; `mandate_sim/runtime/scheduler.py` `event_failures` table.)_
- [ ] **R003-L0086-3** · NOT STARTED · NOT_KNOWN/OUT_OF_STOCK may be observable; hidden true state must not leak through failure strings.
- [ ] **R003-L0086-4** · NOT STARTED · A capability-scoped executor can check actual availability, but a failed blind action does not magically grant loca…

## 004 — Event-driven time and deterministic execution

Candidate source: `mandate_sim/runtime/scheduler.py`, `mandate_sim/runtime/tasks.py`.

Database, scheduler/executor, dependencies and observer: unassessed per unit.

- [x] **R004-L0092-1** · SOURCE IMPLEMENTED · Use hybrid discrete-event and macro-epoch scheduler. _(Evidence: `mandate_sim/runtime/scheduler.py` + annual `World.step()` in `mandate.py`.)_
- [x] **R004-L0092-2** · SOURCE IMPLEMENTED · Event tuple: (tick, phase_priority, deterministic_order_key, event_id, subject_id, subject_epoch, task_id, task_ver… _(Evidence: `mandate_sim/runtime/scheduler.py` `ScheduledEvent` & `scheduled_events` table with `due_tick`, `state`, `attempts`, `kind`.)_
- [x] **R004-L0092-3** · SOURCE IMPLEMENTED · Persist queue, entity/task versions, clock, next IDs and random-stream states with commits. _(Evidence: `mandate_sim/runtime/scheduler.py` `scheduled_events`, `mandate_sim/runtime/tasks.py` `work_orders.version`/`work_transitions`, SQLite commit boundary.)_
- [ ] **R004-L0092-4** · NOT STARTED · Priorities: boundary/expiry and dependency changes, due physical arrivals/transitions, perception deliveries, local…
- [x] **R004-L0092-5** · SOURCE IMPLEMENTED · Causal children use a later within-tick sequence or later tick. _(Evidence: `mandate_sim/runtime/scheduler.py` `CAUSAL_SCHEMA` `event_causes` table with `MAX_CHAIN=32`, `MAX_CHILDREN=256`, `causal_time()`.)_
- [ ] **R004-L0092-6** · NOT STARTED · If generated same-tick work targets an earlier phase, defer to next valid phase/tick; cap cascading events and log …
- [x] **R004-L0092-7** · SOURCE IMPLEMENTED · No historical event can be inserted into an already completed timeline. _(Evidence: `mandate_sim/tools/archive_bundles.py` hash-chained bundles + `causality_log.py` monotonicity check.)_
- [ ] **R004-L0094-1** · NOT STARTED · advance_to(T): peek next event or fixed macro boundary <=T; settle affected continuous state to event tick with old…
- [ ] **R004-L0094-2** · NOT STARTED · At T commit/flush a consistent frontier without introducing extra decision events solely because user paused.
- [ ] **R004-L0094-3** · NOT STARTED · An advance request may interrupt cleanly at last committed tick.
- [ ] **R004-L0094-4** · NOT STARTED · Next wakeup should be tied to genuine deadline, needs threshold, next scheduled event or fixed epoch, not command b…
- [ ] **R004-L0094-5** · NOT STARTED · Lazy invalidation is O(1) version increment; heap push/pop O(log N).
- [ ] **R004-L0094-6** · NOT STARTED · Rebuild heap at configured stale fraction (start 0.4, check periodically) using live events; preserve order keys.
- [ ] **R004-L0094-7** · NOT STARTED · Entity death cancels ordinary living tasks but not estate or soul-related actions; task cancellation does not cance…
- [ ] **R004-L0096-1** · NOT STARTED · For gradual rates, integrate between changes: new = clamp(old + rate * elapsed, limits) for linear stocks with expl…
- [ ] **R004-L0096-2** · NOT STARTED · Region/resource/policy dependencies carry version and effective tick.
- [ ] **R004-L0096-3** · NOT STARTED · Before Qi vein, weather, tax, location or owner change, settle old rate for affected subscribers or record a versio…
- [ ] **R004-L0096-4** · NOT STARTED · Never apply present conditions retrospectively.
- [ ] **R004-L0096-5** · NOT STARTED · Use per-dependency indexes; not every person needs wakeup on unrelated change.
- [ ] **R004-L0096-6** · NOT STARTED · Split intervals at harvest, price change, threshold crossing and migration when outcomes depend on them.
- [ ] **R004-L0096-7** · NOT STARTED · Cohort acceleration must reconcile individual outcomes (named births/deaths, taxes, assignments) deterministically.
- [x] **R004-L0098-1** · SOURCE IMPLEMENTED · Randomness: stable hash or persisted counter-based key (world_seed, subsystem, event_id, entity_id, purpose, draw_i… _(Evidence: `mandate_sim/society/society.py` `rng_for(seed, ...)` used across domain modules.)_
- [x] **R004-L0098-2** · SOURCE IMPLEMENTED · Do not use Python process-randomized hash. _(Evidence: deterministic `hashlib.sha256` in `technique_compiler.py`, `causality_log.py`, `archive_bundles.py`, `material_provenance.py`, `opportunity_convergence.py`, `recipe_science.py`.)_
- [x] **R004-L0098-3** · SOURCE IMPLEMENTED · Draw only for actual events, never observer inspection. _(Evidence: read-only `inspect()` functions in all modules.)_
- [ ] **R004-L0098-4** · NOT STARTED · Persist seeds/state, engine/config fingerprint and event sequence.
- [ ] **R004-L0098-5** · NOT STARTED · Fast and Mock modes must reproduce canonical state for identical seed/config/runtime contract; live LLM nondetermin…
- [ ] **R004-L0098-6** · NOT STARTED · Avoid floating point accumulation drift by computing from interval anchors or fixed-point for critical balances.
- [ ] **R004-L0098-7** · NOT STARTED · Compare canonical sorted rows, relevant scheduler state and random counters; ignore wall time/log order unrelated t…
- [ ] **R004-L0098-8** · NOT STARTED · Differential tests daily/monthly/annual, pause/resume, checkpoint/restore, different page inspection orders, heap r…
- [ ] **R004-L0098-9** · NOT STARTED · If a mode intentionally changes reasoning frequency, it changes the simulated rules and is not equivalent to same-m…

## 005 — Authoritative state and database contract

Candidate source: `mandate.py`, `mandate_sim/world/civilization.py`.

Database, scheduler/executor, dependencies and observer: unassessed per unit.

- [x] **R005-L0102-1** · SOURCE IMPLEMENTED · SQLite with foreign keys enabled on each connection, transactional migrations, WAL if local filesystem supports it. _(Stabilization evidence: World.__init__, World.migrate and mandate_sim/runtime/schema_migrations.py preserve transactional migrations; fresh and disposable v1/v4 saves exercised. NORMAL is configured WAL policy.)_
- [ ] **R005-L0102-2** · NOT STARTED · Use durability mode appropriate to save guarantees; FULL for strict crash durability, NORMAL optional documented th…
- [ ] **R005-L0102-3** · NOT STARTED · No arbitrary SQL passed from LLM or mods.
- [ ] **R005-L0102-4** · NOT STARTED · Prefer a single writer and read snapshots; bounded read transactions avoid WAL growth.
- [ ] **R005-L0102-5** · NOT STARTED · Explicit canonical ownership fields, not duplicated independently editable arrays.
- [x] **R005-L0102-6** · SOURCE IMPLEMENTED · Keep person identity/parents queryable even after archive compaction. _(Evidence: `people` retains `id`, `mother`, `father`, `death` rows permanently; `genealogy_graph.py` traverses `people`.)_
- [ ] **R005-L0102-7** · NOT STARTED · Suggested table families (exact types reconciled at audit):
- [ ] **R005-L0104-1** · NOT STARTED · Table / Primary identity / important fields / Index and invariant
- [x] **R005-L0106-1** · SOURCE IMPLEMENTED · world_meta / world_uuid, parent_uuid, branch_tick, seed, clock, schema, config_hash, rng, next_event / one authorit… _(Evidence: `mandate_sim/runtime/world_identity.py` `install()`/`fork()`/`inspect()`, `mandate_sim/world/rules.py` `world_settings`.)_
- [ ] **R005-L0107-1** · NOT STARTED · entities / entity_id, kind, created_tick, status, origin_event / stable type/ID; every significant entity refers to…
- [x] **R005-L0108-1** · SOURCE IMPLEMENTED · persons / id, name_id, species_id, birth_tick, death_tick, status, biological_mother/father nullable, birth_site, c… _(Evidence: core `people` table with `id`, `name`, `sex`, `birth`, `death`, `lifespan`, `mother`, `father`, `home`, `realm`, `progress`.)_
- [ ] **R005-L0109-1** · NOT STARTED · person_stats / person_id, core traits, genetic seed, current scalar stats, last_update / compact typed fields; sche…
- [ ] **R005-L0110-1** · NOT STARTED · person_mind / person_id, needs, temperament, affect, goals, last_update, version / optional cold/derived representa…
- [x] **R005-L0111-1** · SOURCE IMPLEMENTED · relationships / actor_id, other_id, kind, trust, affection, grievance, last_update / directed composite key; sparse… _(Evidence: `mandate_sim/society/society.py` `relationships`, `mandate_sim/society/bonds.py` `social_bonds`/`bond_history`.)_
- [x] **R005-L0112-1** · SOURCE IMPLEMENTED · memories / id, person_id, event_id, kind, salience, access, learned_tick, summary_ref / index person/time/salience;… _(Evidence: `mandate_sim/cultivation/cognitive_state.py` `cognitive_shifts`, `mandate_sim/cultivation/soul_echoes.py` `recalled_memories`.)_
- [ ] **R005-L0113-1** · NOT STARTED · claims / claim_edges / claim_id, proposition, evidence, parent_claim, true_origin, source, created_tick / parents p…
- [x] **R005-L0114-1** · SOURCE IMPLEMENTED · beliefs / perceived_profiles / actor_id, proposition/entity, confidence, source_refs, update_tick / sparse; access … _(Evidence: `mandate_sim/society/beliefs.py` `testimony`/`personal_evidence`/`personal_judgments`.)_
- [x] **R005-L0115-1** · SOURCE IMPLEMENTED · goals / tasks / goal_id, actor, parent_goal, status, priority, due_tick, task_version / actor/status index; finite … _(Evidence: `mandate_sim/runtime/tasks.py` `work_orders`/`work_transitions`, `mandate_sim/society/intentions.py`, `mandate_sim/society/aspirations.py`.)_
- [x] **R005-L0116-1** · SOURCE IMPLEMENTED · events / event_causes / event_participants / event_id, tick, kind, location, outcome, visibility, before/after refs… _(Evidence: core `events` table, `mandate_sim/runtime/scheduler.py` `event_causes`, `mandate_sim/runtime/causality_log.py`.)_
- [x] **R005-L0117-1** · SOURCE IMPLEMENTED · scheduled_events / event_id, due_tick, phase, tie_key, subject_epoch, task_version, payload / due index; persist li… _(Evidence: `mandate_sim/runtime/scheduler.py` `scheduled_events`/`event_failures`/`schedule_interventions`.)_
- [ ] **R005-L0118-1** · NOT STARTED · lineage_edges / parent_entity, child_entity, relation_kind, source_event, weight optional / indexes both directions…
- [x] **R005-L0119-1** · SOURCE IMPLEMENTED · sites / routes / region_regimes / region_id, parent_region, terrain, environment, effective rates, path edges / spa… _(Evidence: core `settlements` table, `mandate_sim/economy/roads.py` `roads`, `mandate_sim/world/climate_regimes.py` `climate_regime_states`.)_
- [x] **R005-L0120-1** · SOURCE IMPLEMENTED · organizations / memberships / offices / org_id, parent_org, charter, member_id, rank, interval, office / one active… _(Evidence: core `organizations`/`memberships` tables, `mandate_sim/institutions/sect_councils.py` `sect_offices`, `mandate_sim/institutions/sects.py` `sect_charters`.)_
- [x] **R005-L0121-1** · SOURCE IMPLEMENTED · contracts / obligations / agreement_id, participants, terms, start/end, enforcement, status / obligations linked to… _(Evidence: `mandate_sim/cultivation/obligations.py` `spiritual_obligations`, `mandate_sim/economy/profession_contracts.py` `profession_contracts`, `mandate_sim/cultivation/husbandry_contracts.py`.)_
- [x] **R005-L0122-1** · SOURCE IMPLEMENTED · accounts / ledger_entries / account_id, owner, asset_type, transaction_id, signed amount, source_sink_ref / immutab… _(Evidence: `mandate_sim/economy/economy.py` `settlement_economy`/`market_trades`, `mandate_sim/economy/household_ledgers.py` `household_budgets`/`household_budget_events`.)_
- [x] **R005-L0123-1** · SOURCE IMPLEMENTED · item_instances / holdings / lots / item_id or fungible lot, template, quantity, custodian, condition / unique owner… _(Evidence: `mandate_sim/economy/material_provenance.py` `material_lots`, `mandate_sim/economy/artifact_lifecycle.py` `tracked_artifacts`, `mandate_sim/economy/object_custody.py`.)_
- [x] **R005-L0124-1** · SOURCE IMPLEMENTED · techniques / technique_versions / technique_id, version_id, creator, timestamp, AST, prerequisites, effect schema /… _(Evidence: `mandate_sim/cultivation/cultivation.py` `techniques`, `mandate_sim/cultivation/technique_forms.py`, `mandate_sim/cultivation/technique_compiler.py` `technique_manifests`.)_
- [x] **R005-L0125-1** · SOURCE IMPLEMENTED · knowledge_vessels / knowledge_access / vessel_id, version, chapter_mask, corruption, language, location; learner, k… _(Evidence: `mandate_sim/cultivation/manuscript_writing.py` `manuscript_editions`/`manuscript_sections`, `mandate_sim/institutions/scripture_editions.py`, `mandate_sim/cultivation/jade_slips.py`.)_
- [ ] **R005-L0126-1** · NOT STARTED · laws / discovered_principles / experiments / law_id, hidden parameters; discovered_id, statement, evidence, actor; …
- [x] **R005-L0127-1** · SOURCE IMPLEMENTED · cultivation_tracks / anatomy / person_id, path_id, stage, progress, foundation, Qi pools, damage, bound structure I… _(Evidence: `mandate_sim/cultivation/paths.py` `path_practitioners`, `mandate_sim/cultivation/anatomy.py` `spiritual_anatomies`, `mandate_sim/cultivation/meridians.py` `qi_channels`.)_
- [x] **R005-L0128-1** · SOURCE IMPLEMENTED · species / cohorts / genetic_profiles / species_id, parent lineage, traits; region/species counts and demographic st… _(Evidence: `mandate_sim/cultivation/fauna.py` `spirit_habitats`/`habitat_years`/`spirit_beasts`, `mandate_sim/cultivation/genetics_expression.py` `aptitude_profiles`.)_
- [x] **R005-L0129-1** · SOURCE IMPLEMENTED · research_projects / craft_jobs / construction_projects / project_id, owner, inputs reserved, phase, work done, dead… _(Evidence: `mandate_sim/institutions/sect_research.py` `sect_research_projects`, `mandate_sim/economy/crafting_engine.py` `craft_orders`, `mandate_sim/economy/construction_phases.py` `construction_sites`.)_
- [x] **R005-L0130-1** · SOURCE IMPLEMENTED · reasoning_requests / responses / request_id, actor, prompt version, state refs, provider, response, accepted/reject… _(Evidence: `mandate_sim/society/advisor_budget.py` `advisor_requests`, `mandate_sim/society/advisor_queue.py`, `mandate_sim/runtime/llm_replay.py`.)_
- [x] **R005-L0131-1** · SOURCE IMPLEMENTED · audit_results / metrics / checkpoint, scope, code, severity, measured value, source / diagnostics separate from sim… _(Evidence: `mandate_sim/runtime/integrity_ledger.py` `integrity_snapshots`, `mandate_sim/runtime/quality_metrics.py`, `mandate_sim/tools/audit.py`.)_
- [ ] **R005-L0133-1** · NOT STARTED · Use explicit foreign keys for domain tables; polymorphic references point to registry or checked typed references, …
- [ ] **R005-L0133-2** · NOT STARTED · JSON permitted for versioned optional metadata, structured proposals and variable effect trees; avoid opaque blobs …
- [ ] **R005-L0133-3** · NOT STARTED · Store typed indexes on actual query patterns, benchmark query plans in the later verification phase.
- [ ] **R005-L0133-4** · NOT STARTED · IDs globally unique inside one branch or namespaced with world ID for exports.
- [ ] **R005-L0133-5** · NOT STARTED · At branch clone preserve old IDs and parent relationships; distinguish future divergent entities by branch namespac…
- [ ] **R005-L0133-6** · NOT STARTED · Never fabricate ancestry during expansion or migration.

## 006 — Transaction and integrity contracts

Candidate source: `mandate_sim/runtime/tasks.py`, `mandate_sim/runtime/work_settlement.py`.

Database, scheduler/executor, dependencies and observer: unassessed per unit.

- [ ] **R006-L0137-1** · NOT STARTED · ActionIntent includes actor, action kind, target refs, known-context token, required reservation(s), intended tick …
- [ ] **R006-L0137-2** · NOT STARTED · ActionResult includes accepted flag, code, committed event IDs and permitted percepts.
- [ ] **R006-L0137-3** · NOT STARTED · Executor opens transaction, checks liveness/authorized spirit state, action-specific location/reachability, permiss…
- [ ] **R006-L0137-4** · NOT STARTED · Commit success updates caches; failure rolls back effects and produces permitted diagnostic/percept separately.
- [x] **R006-L0137-5** · SOURCE IMPLEMENTED · Multi-day actions reserve resources with expiry then consume/produce at defined milestones. _(Evidence: `mandate_sim/runtime/tasks.py` `channel_escrow` + `reserve()`/`settle()`, `mandate_sim/runtime/work_settlement.py` `close()`.)_
- [x] **R006-L0137-6** · SOURCE IMPLEMENTED · Reservation key unique per lot/quantity; no overselling; release on cancellation/death, use retry caps and wait-tim… _(Evidence: `mandate_sim/runtime/tasks.py` `occupied_work_slot` unique index, `channel_escrow` `CHECK(spent+returned+dissipated<=quantity)`, `work_settlement.py` `close()` releases/refunds.)_
- [ ] **R006-L0137-7** · NOT STARTED · Same-tick conflict ordering uses stable priority + seeded key + unique ID; repeated losers can gain bounded wait pr…
- [ ] **R006-L0137-8** · NOT STARTED · Use exact integer balance for currencies and goods; conversion with a registered source/sink or recipe transformati…
- [ ] **R006-L0139-1** · NOT STARTED · Integrity tiers: A precommit checks scale with actual referenced objects; B periodic reconciliation checks indexed …
- [ ] **R006-L0139-2** · NOT STARTED · Acyclic ancestry requires parent birth before child and guarded graph traversal; technique lineage applies to immut…
- [ ] **R006-L0139-3** · NOT STARTED · Ownership timelines, friendship, mutual influence and political ties may be cyclic in general; not all relationship…
- [x] **R006-L0139-4** · SOURCE IMPLEMENTED · Causality at same tick requires earlier event sequence. _(Evidence: `mandate_sim/runtime/scheduler.py` `event_causes` `CHECK(event<>parent)` and `causal_time()` ordering.)_
- [x] **R006-L0139-5** · SOURCE IMPLEMENTED · Provide error category and first affected IDs, never silently repair world history. _(Evidence: `mandate_sim/tools/audit.py` `CHECKS`, `mandate_sim/runtime/integrity_ledger.py` `sweep_invariants()`, `mandate_sim/world/schema_contract.py`.)_
- [ ] **R006-L0139-6** · NOT STARTED · Explicit repair tooling must log actions and require confirmation; prefer restoring a known valid save.
- [ ] **R006-L0139-7** · NOT STARTED · Critical corruption pauses world; ordinary impossible actions fail safely.
- [ ] **R006-L0139-8** · NOT STARTED · Integrity counters separate warnings and errors; no claims of correctness merely because a sample run passed.

## 007 — Historical archive and lifecycle storage

Candidate source: `mandate_sim/tools/history_archive.py`, `mandate_sim/tools/checkpoints.py`.

Database, scheduler/executor, dependencies and observer: unassessed per unit.

- [ ] **R007-L0143-1** · NOT STARTED · Universal provenance: entity creation event, origin location, creator(s), predecessor edges, typed modification eve…
- [ ] **R007-L0143-2** · NOT STARTED · Distinguish identity (one sword), immutable design/version (sword design revision), possession events (who owned sw…
- [ ] **R007-L0143-3** · NOT STARTED · Derivation DAG only for chronological creation/versions, not arbitrary ownership histories.
- [ ] **R007-L0143-4** · NOT STARTED · Event relations CAUSES, PARTICIPATES, OBSERVES, TRANSMITS, MODIFIES, RECONSTRUCTS, INHERITS, DESTROYS have explicit…
- [ ] **R007-L0143-5** · NOT STARTED · Significant event includes tick, actor/target roles, location, cause IDs, inputs and actual outcome; no free text a…
- [ ] **R007-L0143-6** · NOT STARTED · Exact before/after deltas for critical actions or auditable ledger + checkpoint; not promise every event supports r…
- [ ] **R007-L0143-7** · NOT STARTED · Historical narratives cite event IDs and mark uncertain claims.
- [ ] **R007-L0143-8** · NOT STARTED · No retrospective invention of events for biographies.
- [ ] **R007-L0145-1** · NOT STARTED · Storage lifecycle: hot active working set in RAM (bounded); warm typed tables for living people, relevant relations…
- [x] **R007-L0145-2** · SOURCE IMPLEMENTED · Compression codec standard-library initially or explicit optional dependency; preserve checksums and schema. _(Evidence: `mandate_sim/tools/history_archive.py` `encode()`/`export()`/`read()` + `mandate_sim/tools/archive_bundles.py` `_compute_digest()` hash-chained manifests.)_
- [x] **R007-L0145-3** · SOURCE IMPLEMENTED · Death is archival transition, not deletion of identity. _(Evidence: `people.death` column, `mandate_sim/population/graveyard_registers.py`, `mandate_sim/population/genealogy_graph.py`.)_
- [ ] **R007-L0145-4** · NOT STARTED · Reincarnation references previous identity, doesn't overwrite family links.
- [ ] **R007-L0145-5** · NOT STARTED · Routine transactions can summarize repeated insignificant events; never discard significant milestones or alter gen…
- [x] **R007-L0145-6** · SOURCE IMPLEMENTED · Archive can move older detailed payloads out of warm indexes, but observer access works through unified query API. _(Evidence: `mandate_sim/tools/history_archive.py` `registered()`/`resolve()`/`search()`/`inspect()`.)_
- [x] **R007-L0145-7** · SOURCE IMPLEMENTED · Keep key fields (birth/death, stats snapshot, parents, known significant records) typed. _(Evidence: `people` table typed columns + `mandate_sim/population/demography.py` `age_profiles` + `mandate_sim/population/genealogy_graph.py` `demographic_snapshots`.)_
- [ ] **R007-L0145-8** · NOT STARTED · Dormant persons do not need fully allocated dense memories/relationship matrices.
- [ ] **R007-L0145-9** · NOT STARTED · Shared template + copy-on-write deltas; allocate full mind only on relevant need, reconstruct defaults from immutab…
- [ ] **R007-L0145-10** · NOT STARTED · Biological kinship is derived, social attitudes stored only when actually established.
- [ ] **R007-L0145-11** · NOT STARTED · Genealogy BFS/DFS with visited set during traversal, batch indexed frontier queries, depth/node/page limits; neares…
- [ ] **R007-L0145-12** · NOT STARTED · Biological parent links stay fixed except logged data correction; legal/adoptive/mentor links separate.
- [x] **R007-L0147-1** · SOURCE IMPLEMENTED · Backups: pause at committed boundary, SQLite online backup to temp, integrity check, atomic replace backup path, re… _(Evidence: `mandate_sim/tools/checkpoints.py` `copy_connection()`/`backup()`/`verify_world()`/`compare()`.)_
- [x] **R007-L0147-2** · SOURCE IMPLEMENTED · Restore never overwrites active save without confirmation. _(Evidence: `mandate_sim/tools/checkpoints.py` `reserve()` and `open_readonly()` safety guards.)_
- [x] **R007-L0147-3** · SOURCE IMPLEMENTED · Branch includes parent world UUID, parent checkpoint/tick, branch ID and rule fingerprint; branch seed change is ex… _(Evidence: `mandate_sim/runtime/world_identity.py` `fork()`/`install_forks()` + `mandate_sim/tools/checkpoints.py` `branch()`.)_
- [ ] **R007-L0147-4** · NOT STARTED · Save/reload pending queue and reasoning request state; replay accepted responses keyed by request + state digest.
- [ ] **R007-L0147-5** · NOT STARTED · Crash after queue pop but before commit replays pending event from last committed state.
- [ ] **R007-L0147-6** · NOT STARTED · Ensure no duplicate rewards, messages or births on retry.
- [ ] **R007-L0147-7** · NOT STARTED · Migrations additive where possible, backup first, test from historical schemas, refuse unknown incompatible future …
- [ ] **R007-L0147-8** · NOT STARTED · Add nullable fields only with actual need, avoid speculative columns that lock poor semantics.

## 008 — World generation and exploration

Candidate source: `mandate_sim/world/frontier.py`, `mandate_sim/world/atlas.py`.

Database, scheduler/executor, dependencies and observer: unassessed per unit.

- [ ] **R008-L0153-1** · NOT STARTED · Use seed-separated generation streams: terrain, climate, resources, spiritual laws, species, people, culture, settl…
- [ ] **R008-L0153-2** · NOT STARTED · Generate geography first: region graph with land/sea/underground/pocket kind, elevation, biome, fertility, water, t…
- [ ] **R008-L0153-3** · NOT STARTED · Initial algorithm may use coarse grid/value noise and drainage routing; no need for continuous 3D geological simula…
- [ ] **R008-L0153-4** · NOT STARTED · Ensure traversable connected land where intended, finite resources and realistic settlement capacity.
- [ ] **R008-L0153-5** · NOT STARTED · Settlement placement scores freshwater, fertility, routes, resources and hazards.
- [ ] **R008-L0153-6** · NOT STARTED · Place spiritual sites according to generated vein graph and geology, not near protagonist.
- [x] **R008-L0153-7** · SOURCE IMPLEMENTED · Spirit vein grade 0–5, Qi available daily bounded by capacity; output from regeneration plus transfer, minus consum… _(Evidence: `mandate_sim/world/mineral_veins.py`, `mandate_sim/world/spirit_springs.py`, `mandate_sim/cultivation/domain_equilibrium.py`.)_
- [x] **R008-L0153-8** · SOURCE IMPLEMENTED · Separate stock of mineable stones from renewable environmental Qi flow. _(Evidence: `mandate_sim/economy/quarry_sites.py` & `mineral_veins.py` vs `spirit_springs.py` & `settlements.qi`.)_
- [x] **R008-L0153-9** · SOURCE IMPLEMENTED · Regional conditions change from seasons, disasters, extraction, formation projects and spiritual scars. _(Evidence: `drought_logs.py`, `river_floods.py`, `earthquake_records.py`, `forest_fires.py`, `formation_engineering.py`, `ecology_dynamics.py`.)_
- [ ] **R008-L0153-10** · NOT STARTED · Do not use arbitrary global multiplication every tick.
- [x] **R008-L0153-11** · SOURCE IMPLEMENTED · Explicit source/sink for cosmic tides. _(Evidence: `mandate_sim/world/era_dynamics.py` `spiritual_tide_cycles`, `mandate_sim/world/cosmic_cycles.py`.)_
- [ ] **R008-L0153-12** · NOT STARTED · Optional long-horizon climate/geological changes scheduled at coarse intervals.
- [ ] **R008-L0155-1** · NOT STARTED · Preset behavior: Dawn starts individuals in early communities, few learned principles, no established cultivation s…
- [ ] **R008-L0155-2** · NOT STARTED · Pre-existing founders or institutions receive initial_state origin, unknown before start unless actual prehistory s…
- [x] **R008-L0155-3** · SOURCE IMPLEMENTED · Do not invent 5,000-year history after a person becomes important. _(Evidence: no retroactive event synthesis; `archive_bundles.py` seals chronological spans.)_
- [ ] **R008-L0155-4** · NOT STARTED · Optional warmup runs actual simulation for requested years and persists records.
- [ ] **R008-L0155-5** · NOT STARTED · Spawn people with coherent ages, households, locations, food capacity and initial wealth.
- [ ] **R008-L0155-6** · NOT STARTED · Starting unknown parents remain null; if founder genealogy is requested, generate a finite simulated historical sta…
- [ ] **R008-L0157-1** · NOT STARTED · Travel: routes have origin/destination, distance, transport class, season/access constraints, capacity, cost, risk,…
- [ ] **R008-L0157-2** · NOT STARTED · Each route segment is actually traversed; interruption can reroute or return.
- [ ] **R008-L0157-3** · NOT STARTED · Local flying/teleportation fictional abilities require learned technique, resources and known destinations, not ins…
- [ ] **R008-L0157-4** · NOT STARTED · Pocket realms use entry/exit gates, access rules, bounded capacity, rational time-dilation ratio and mapping local …
- [ ] **R008-L0157-5** · NOT STARTED · No backward time travel by default; clock conversion must not cause retroactive actions or create energy from nothi…
- [ ] **R008-L0157-6** · NOT STARTED · Expeditions map only observed sites; MapVersion records surveyor, coverage, date, confidence and modifications.
- [ ] **R008-L0157-7** · NOT STARTED · Unknown map sites can still exist in engine; observer omniscient view separate from faction maps.

## 009 — Population and genealogy

Candidate source: `mandate_sim/population/genealogy.py`, `mandate_sim/population/demography.py`.

Database, scheduler/executor, dependencies and observer: unassessed per unit.

- [ ] **R009-L0161-1** · NOT STARTED · Lifecycle states ALIVE, DECEASED, ASCENDED, optional WANDERING_SOUL, ARTIFACT_SPIRIT, REINCARNATED as separate soul…
- [ ] **R009-L0161-2** · NOT STARTED · Biological person identity remains immutable; current soul incarnation is a separate relation.
- [ ] **R009-L0161-3** · NOT STARTED · Persons have species, sex/reproductive profile where relevant to fictional biology, age, birthplace, home, current …
- [ ] **R009-L0161-4** · NOT STARTED · Different species have biological maturity/fertility curves, natural lifespan, development and gestation settings.
- [ ] **R009-L0161-5** · NOT STARTED · Culture defines adulthood, screening, marriage rules and sect eligibility but cannot bypass biological constraints.
- [ ] **R009-L0161-6** · PARTIALLY IMPLEMENTED · Model reproduction abstractly via eligible consenting adult household/relationship conditions and resource/health f… _(Stabilization evidence: mandate_sim/population/households.py pair_parents requires living adults, current co-resident partners, health and local household resources; per-birth consent decision and richer fertility model remain open.)_
- [ ] **R009-L0161-7** · NOT STARTED · Birth scheduling uses gestation and actual eligible parents, parent status and biological age checks, recorded even…
- [x] **R009-L0161-8** · SOURCE IMPLEMENTED · Death due to age, disease, environmental or fictional encounter recorded exactly once; estate transfers through law… _(Evidence: `mandate_sim/runtime/scheduler.py` `schedule_natural_deaths()`, `mandate_sim/population/households.py` `distribute_estate()`, `mandate_sim/population/demography.py` `mortality_causes`.)_
- [x] **R009-L0161-9** · SOURCE IMPLEMENTED · No automatic resurrection; reincarnation optional and separate new individual. _(Evidence: `people.death` retained permanently; `rules.py` toggles.)_
- [ ] **R009-L0161-10** · NOT STARTED · Population identity equation: living_end = living_start + births + arrivals - deaths - ascensions - departures, wit…
- [ ] **R009-L0161-11** · NOT STARTED · Migrants within world do not change global living count.
- [ ] **R009-L0161-12** · NOT STARTED · Multiple births and new species follow documented rules.
- [ ] **R009-L0163-1** · NOT STARTED · Initial calibration: mortal lifespan sampled from distribution around 80–100 maximum natural years; actual death ha…
- [ ] **R009-L0163-2** · NOT STARTED · Do not force everyone to die at ceiling absent explicit rule; set a soft increasing hazard and hard cap unless vali…
- [ ] **R009-L0163-3** · NOT STARTED · Birth rates depend on eligible adults, resources, culture and mortality expectations, not fixed automatic populatio…
- [ ] **R009-L0163-4** · NOT STARTED · For dormancy use event scheduling and cohort sampling of transitions, then assign actual individual IDs and parents…
- [ ] **R009-L0163-5** · NOT STARTED · Ensure reproduction, aging, death and migration are consistent across time-step sizes.
- [ ] **R009-L0163-6** · NOT STARTED · Population carrying capacity affects food prices, health, migration and fertility; don't silently cull populations …
- [ ] **R009-L0163-7** · NOT STARTED · User-selected cap can stop simulation or limit generated scenarios, not cause unrecorded deaths.
- [ ] **R009-L0165-1** · NOT STARTED · Heredity: initialize continuous traits 0..100 and hidden aptitudes; child trait clamp((p1+p2)/2 + inherited_noise +…
- [ ] **R009-L0165-2** · NOT STARTED · No perfect deterministic inheritance of personality; environment and experience affect expressed traits.
- [ ] **R009-L0165-3** · NOT STARTED · Bloodline/gift registry stores origin event, allele/trait rules, dominance/recessive or polygenic threshold, penetr…
- [ ] **R009-L0165-4** · NOT STARTED · Separate true potential from observed screening estimate.
- [ ] **R009-L0165-5** · NOT STARTED · Unknown parents use population distribution with explicit unknown status, not generated ancestors.
- [ ] **R009-L0165-6** · NOT STARTED · Root existence and grade derived from inherited loci + mutation and environmental awakenings; baseline rarity confi…
- [ ] **R009-L0165-7** · NOT STARTED · A powerful clan may preserve rare gifts via actual inheritance, but dilution/variation and migration may create new…
- [ ] **R009-L0165-8** · NOT STARTED · Adoptive and legal family memberships distinct from biology.
- [ ] **R009-L0165-9** · NOT STARTED · Query ancestry/descendants unique ID BFS, nearest generation, optional relationship paths, pagination and living/de…
- [x] **R009-L0165-10** · SOURCE IMPLEMENTED · Derived statistics: unique descendants, maximal recorded depth, living cultivators, gifts inherited, clans founded,… _(Evidence: `mandate_sim/population/genealogy_graph.py` `demographic_snapshots`, `mandate_sim/population/genealogy.py`.)_

## 010 — Household, health and ordinary life

Candidate source: `mandate_sim/population/households.py`, `mandate_sim/population/health.py`.

Database, scheduler/executor, dependencies and observer: unassessed per unit.

- [x] **R010-L0169-1** · SOURCE IMPLEMENTED · Household as economic/care unit with residence, members, shared inventory and private accounts. _(Evidence: `mandate_sim/population/households.py`, `mandate_sim/economy/household_ledgers.py`.)_
- [x] **R010-L0169-2** · SOURCE IMPLEMENTED · Adults choose occupations based on skills, opportunities and commitments. _(Evidence: `mandate_sim/population/education_outcomes.py` pathway tracking linked into `household_ledgers.py`.)_
- [ ] **R010-L0169-3** · NOT STARTED · Food, water, shelter, rest, clothing, social contact, education and safety affect wellbeing.
- [ ] **R010-L0169-4** · NOT STARTED · Needs advance lazily and generate wakeups at thresholds.
- [x] **R010-L0169-5** · SOURCE IMPLEMENTED · Goods consumption uses actual stocks; shortage affects health, work and migration. _(Evidence: `crafting_engine.py` atomic `material_lots` consumption, `market_clearing.py` scarcity pricing, `household_ledgers.py` upkeep surcharge, `kin_migrations.py` stress migration.)_
- [ ] **R010-L0169-6** · NOT STARTED · Children have caregivers and schooling/apprenticeship; personality developmental plasticity higher early, but adult…
- [x] **R010-L0169-7** · SOURCE IMPLEMENTED · Household splits/merges, inheritance, migration, care for elders, family traditions, names and heirlooms. _(Evidence: `mandate_sim/population/households.py` `update_membership()`/`distribute_estate()`/`migrate()`, `mandate_sim/society/ordinary_objects.py`, `mandate_sim/economy/heirlooms.py`.)_
- [ ] **R010-L0169-8** · NOT STARTED · No permanent caste tied to processing tier.
- [ ] **R010-L0169-9** · NOT STARTED · Family reputation may differ by region; inherited debts and obligations require legal or karmic rules, not automati…
- [x] **R010-L0171-1** · SOURCE IMPLEMENTED · Health state: biological vitality, injuries/disease flags, severity, onset, prognosis, treatment and recovery rate;… _(Evidence: `mandate_sim/population/health.py` `illness_episodes` & `health_years` tables, `expose()`/`resolve()`/`step()`.)_
- [x] **R010-L0171-2** · SOURCE IMPLEMENTED · Fictional disease model via regional contact and exposure compartments with actual individual transitions at meanin… _(Evidence: `mandate_sim/population/health.py` `seed_pressure()`/`expose()`/`resolve()`.)_
- [x] **R010-L0171-3** · SOURCE IMPLEMENTED · Healing consumes time/resources and uses available learned treatments. _(Evidence: `mandate_sim/population/spiritual_care.py`, `mandate_sim/cultivation/sect_infirmaries.py`, `mandate_sim/cultivation/clinical_triage.py`.)_
- [ ] **R010-L0171-4** · NOT STARTED · Prevent negative health, indefinite invalid statuses, instant recovery without mechanism.
- [ ] **R010-L0171-5** · NOT STARTED · Medical schools discover fictional remedies, record evidence, risks and recipes.
- [ ] **R010-L0171-6** · NOT STARTED · Aging affects capabilities via species/path curves.
- [ ] **R010-L0171-7** · NOT STARTED · Possessions include stackable necessities, tools, named keepsakes, manuscripts, artifacts, property.
- [ ] **R010-L0171-8** · NOT STARTED · Significant items get IDs; fungible rice or mundane cloth can be quantities/lots.
- [ ] **R010-L0171-9** · NOT STARTED · An ordinary item becomes individually tracked upon significant event without changing its recorded source lot.
- [ ] **R010-L0171-10** · NOT STARTED · Building and land ownership persist.
- [x] **R010-L0171-11** · SOURCE IMPLEMENTED · Everyday customs, recreation, festivals, literary production and private journals create non-power-seeking goals. _(Evidence: `mandate_sim/society/chess_circles.py`, `lantern_guilds.py`, `book_clubs.py`, `shrine_fairs.py`, `ordinary_objects.py`.)_

## 011 — The world has hidden but consistent spiritual laws

Candidate source: `mandate_sim/world/fields.py`, `mandate_sim/world/cosmic_cycles.py`.

Database, scheduler/executor, dependencies and observer: unassessed per unit.

- [x] **R011-L0177-1** · SOURCE IMPLEMENTED · The central design is a deterministic fictional physics engine. _(Evidence: `mandate_sim/world/fields.py` `field_sources`/`field_flux`/`field_cycles`, `mandate_sim/world/cosmic_cycles.py`, `mandate_sim/cultivation/energy_resonance.py`.)_
- [x] **R011-L0177-2** · SOURCE IMPLEMENTED · The LLM may suggest designs and interpretations, not decide which powers work. _(Evidence: `mandate_sim/runtime/llm_replay.py` bounded replay; deterministic execution in `World.step`.)_
- [ ] **R011-L0177-3** · NOT STARTED · World generation creates a finite, extensible law graph with stable IDs for concepts (Qi, five elements, Yin/Yang, …
- [ ] **R011-L0177-4** · NOT STARTED · Some concepts have starting knowledge; true interactions remain private to the engine.
- [ ] **R011-L0177-5** · NOT STARTED · Do not randomly assign an incoherent matrix for every world.
- [ ] **R011-L0177-6** · NOT STARTED · Use curated rule families with seeded parameters and compatibility constraints.
- [ ] **R011-L0177-7** · NOT STARTED · A generated world must pass internal conservation, reachability and progression sanity checks.
- [x] **R011-L0177-8** · SOURCE IMPLEMENTED · Optional supernatural laws (reincarnation, causal karma, faith, active Heavenly Dao) are explicitly enabled. _(Evidence: `mandate_sim/world/rules.py` feature flags; `mandate_sim/cultivation/karma_recognition.py`, `mandate_sim/cultivation/soul_echoes.py`.)_
- [ ] **R011-L0177-9** · NOT STARTED · No external real-world physical claim is implied.
- [ ] **R011-L0179-2** · NOT STARTED · Each law has typed input concept IDs, material/environment requirements, permitted operator/effect, input range, ou…
- [ ] **R011-L0179-3** · NOT STARTED · E.g., fictional resonance between Water and a particular meridian pattern can reduce Qi loss by at most a bounded f…
- [ ] **R011-L0179-4** · NOT STARTED · A symmetric compatibility matrix is useful for mutual interaction, but directional transformation rules are separat…
- [ ] **R011-L0179-5** · NOT STARTED · For effect composition, evaluate ordered operators with dimensional checks; enforce stock caps and cost, reject cir…
- [ ] **R011-L0179-6** · NOT STARTED · Laws may have multiple interacting prerequisites.
- [ ] **R011-L0179-7** · NOT STARTED · Derive reachable principles by graph search/validation; reserve higher-order combinations for discovery.
- [x] **R011-L0179-8** · SOURCE IMPLEMENTED · Rule changes from cosmic eras are timestamped regime changes, never retroactive edits. _(Evidence: `mandate_sim/world/cosmic_cycles.py` `cosmic_turnings`/`cosmic_local_effects`, `mandate_sim/world/era_dynamics.py` `spiritual_tide_cycles`.)_
- [ ] **R011-L0179-9** · NOT STARTED · Hidden law IDs and true parameters are not automatically exposed by experiment; observations report measured conseq…
- [ ] **R011-L0181-1** · NOT STARTED · Knowledge layers: (a) authoritative hidden rule; (b) observation with timestamp, conditions and measured result; (c…
- [ ] **R011-L0181-2** · NOT STARTED · A true law may be independently discovered by different cultures; map observer-equivalent principles without mergin…
- [ ] **R011-L0181-3** · NOT STARTED · Names and explanations are generated separately from mechanics.
- [ ] **R011-L0181-4** · NOT STARTED · A discovery is not an automatic global technology unlock.
- [ ] **R011-L0181-5** · NOT STARTED · Inherited, taught, translated, observed or independently replicated information produces specific access events.
- [ ] **R011-L0181-6** · NOT STARTED · No hidden actual parameter inserted into an NPC prompt.

## 012 — Spiritual anatomy and attribute contract

Candidate source: `mandate_sim/cultivation/anatomy.py`, `mandate_sim/cultivation/meridians.py`.

Database, scheduler/executor, dependencies and observer: unassessed per unit.

- [x] **R012-L0185-1** · SOURCE IMPLEMENTED · Default fictional anatomy: energy intake interfaces (roots or alternate structures), meridian network, acupoint nod… _(Evidence: `mandate_sim/cultivation/anatomy.py` `spiritual_anatomies`/`anatomy_links`/`anatomy_coordination`, `mandate_sim/cultivation/meridians.py` `qi_channels`.)_
- [x] **R012-L0185-2** · SOURCE IMPLEMENTED · Advanced techniques may construct or replace anatomy only via validated transformation. _(Evidence: `mandate_sim/cultivation/anatomy_blueprints.py` `anatomy_plans`, wired into `breakthrough_pipeline.py` `_anatomy_factor()`.)_
- [ ] **R012-L0185-3** · NOT STARTED · Each person has a topology template plus sparse personal modifications; no dense graph per mortal if shared structu…
- [ ] **R012-L0185-4** · NOT STARTED · Node fields: capacity, integrity, resonance vector, throughput and type.
- [ ] **R012-L0185-5** · NOT STARTED · Edge fields: max flow, loss, compatibility, condition.
- [ ] **R012-L0185-6** · NOT STARTED · Structures have construction prerequisites, maintenance cost and failure consequences.
- [ ] **R012-L0185-7** · NOT STARTED · Damaged nodes reduce compatible routes; a new dantian cannot be arbitrarily declared.
- [ ] **R012-L0185-8** · NOT STARTED · Golden Core and Nascent Soul are mechanically meaningful formed structures, not only realm names.
- [ ] **R012-L0185-9** · NOT STARTED · Alternative systems may omit conventional dantian or use multiple reservoirs.
- [ ] **R012-L0189-1** · NOT STARTED · Strength, agility, endurance, vitality / 0..100 base plus bounded path modifiers; influence fictional actions and r…
- [ ] **R012-L0190-1** · NOT STARTED · Natural constitution / baseline tolerance and health, inherited + development
- [x] **R012-L0191-1** · SOURCE IMPLEMENTED · Qi capacity/current Qi / integer energy units per pool; 0 <= current <= capacity _(Evidence: `mandate_sim/cultivation/meridians.py` `qi_channels`/`channel_changes`, `mandate_sim/cultivation/energy.py` `channel_expenditure`, `tasks.py` `channel_escrow`.)_
- [ ] **R012-L0192-1** · NOT STARTED · Qi purity/density/control / normalized quality and efficiency, not additional free energy
- [x] **R012-L0193-1** · SOURCE IMPLEMENTED · Meridian capacity/integrity / per-node/edge or sparse aggregate, limits throughput and strain _(Evidence: `mandate_sim/cultivation/meridians.py` `open_channels()`/`recover()`/`refine()`/`training_bonus()`, `channel_interventions`.)_
- [x] **R012-L0194-1** · SOURCE IMPLEMENTED · Foundation purity/stability / 0..100; affected by methods, successful breakthroughs and damage _(Evidence: `mandate_sim/cultivation/foundations.py` `foundation_structures`/`foundation_history`, `mandate_sim/cultivation/tribulations.py` `cultivation_foundations`.)_
- [ ] **R012-L0195-1** · NOT STARTED · Foundation potential / attainable quality under known structure; improvements require real research/repair
- [ ] **R012-L0196-1** · NOT STARTED · Soul strength/integrity / capacity and condition; separation from living body only by world rule
- [x] **R012-L0197-1** · SOURCE IMPLEMENTED · Spiritual sense / detection range and precision; occlusion, masks and laws matter _(Evidence: `mandate_sim/cultivation/spirit_senses.py` `spirit_senses`/`sense_observations`, `awaken()`/`explore()`/`expedition_clues()`.)_
- [ ] **R012-L0198-1** · NOT STARTED · Comprehension / aptitude + accumulated relevant insight; not a universal XP boost
- [ ] **R012-L0199-1** · NOT STARTED · Dao understanding / per-concept depth, evidence, affinity and personal interpretation
- [ ] **R012-L0200-1** · NOT STARTED · Root affinity / normalized element weights plus special concepts if unlocked
- [x] **R012-L0201-1** · SOURCE IMPLEMENTED · Bloodline / inherited profile, purity/expression, dormant/awake states _(Evidence: `mandate_sim/cultivation/bloodlines.py` `bloodline_marks`/`bloodline_milestones`, `inherit()`/`awaken()`/`train()`/`deepen()`.)_
- [x] **R012-L0202-1** · SOURCE IMPLEMENTED · Gift / unique template + instance with awakening/limitations _(Evidence: `mandate_sim/cultivation/special_gifts.py` `innate_gifts`/`gift_milestones`, `mandate_sim/cultivation/gift_expression.py`, `mandate_sim/cultivation/gift_curses.py`.)_
- [ ] **R012-L0203-1** · NOT STARTED · Toxin load / tolerance / bounded fictional spiritual condition; affects efficacy and stability
- [ ] **R012-L0204-1** · NOT STARTED · Lifespan / biological natural limit plus valid extension, spent essence and aging regime
- [ ] **R012-L0205-1** · NOT STARTED · Mastery / per technique/version proficiency, skill evidence and recency
- [ ] **R012-L0206-1** · NOT STARTED · Knowledge / learned principle/technique chapter access; differs from mastery
- [ ] **R012-L0207-1** · NOT STARTED · Reputation / regional/institutional observed standing; not true universal worth
- [ ] **R012-L0209-1** · NOT STARTED · Use fixed-point for critical quantities and typed score scales.
- [ ] **R012-L0209-2** · NOT STARTED · Exact caps and curves configurable.
- [ ] **R012-L0209-3** · NOT STARTED · Realm bonus affects capacity/structure, not arbitrary multipliers repeatedly applied every tick.
- [ ] **R012-L0209-4** · NOT STARTED · Distinguish true values and observed estimates.
- [ ] **R012-L0209-5** · NOT STARTED · A character can have high potential and low current ability, or low natural talent and superb mastery.
- [x] **R012-L0209-6** · SOURCE IMPLEMENTED · Progress derived from actual activities/time, not observer inspections. _(Evidence: `mandate_sim/cultivation/meridians.py`, `daily_practice.py`, `seclusion_scheduler.py`; read-only `inspect()` functions.)_

## 013 — Realms, paths, lifespans and breakthrough outcomes

Candidate source: `mandate_sim/cultivation/paths.py`, `mandate_sim/cultivation/tribulations.py`.

Database, scheduler/executor, dependencies and observer: unassessed per unit.

- [x] **R013-L0213-1** · SOURCE IMPLEMENTED · Retain standard configurable progression. _(Evidence: `mandate_sim/cultivation/realm_catalog.py` `REALM_DEFAULTS` & `realm_definitions` seeded with ranks `0..9` and `realm_aliases` deduplication.)_
- [x] **R013-L0213-2** · SOURCE IMPLEMENTED · Golden Core and Core Formation are aliases by default, not duplicate realms. — Evidence: `mandate_sim/cultivation/realm_catalog.py` (`realm_aliases`) maps `'Core Formation'` to canonical rank `4` (`Golden Core`) via `resolve_realm()`.
- [x] **R013-L0213-3** · SOURCE IMPLEMENTED · Mahayana/Great Ascension can be cultural naming alternatives. — Evidence: `mandate_sim/cultivation/realm_catalog.py` (`realm_aliases`) maps `'Great Ascension'` to canonical rank `9` (`Mahayana`).
- [x] **R013-L0213-4** · SOURCE IMPLEMENTED · Proposed local defaults (ceiling ages are fictional balancing choices, not guaranteed actual lifespan): — Evidence: `mandate_sim/cultivation/realm_catalog.py` `REALM_DEFAULTS` & `realm_definitions` store canonical ceiling-age defaults for ranks `0–9`.
- [x] **R013-L0217-1** · SOURCE IMPLEMENTED · 0 / Mortal / 90 / ordinary body; martial proficiency independent — Evidence: `mandate_sim/cultivation/realm_catalog.py` `REALM_DEFAULTS` rank `0` (`Mortal`, ceiling `90`).
- [x] **R013-L0218-1** · SOURCE IMPLEMENTED · 1 / Body Tempering / preparatory stage / 120 / viable circulation or body path; endurance and foundation preparatio… — Evidence: `mandate_sim/cultivation/realm_catalog.py` `REALM_DEFAULTS` rank `1` (`Body Tempering`, ceiling `120`).
- [x] **R013-L0219-1** · SOURCE IMPLEMENTED · 2 / Qi Condensation / 150 / compatible intake, first stable Qi pool, functioning method — Evidence: `mandate_sim/cultivation/realm_catalog.py` `REALM_DEFAULTS` rank `2` (`Qi Condensation`, ceiling `150`).
- [x] **R013-L0220-1** · SOURCE IMPLEMENTED · 3 / Foundation Establishment / 250 / coherent network, sufficient purity/stability and foundation design — Evidence: `mandate_sim/cultivation/realm_catalog.py` `REALM_DEFAULTS` rank `3` (`Foundation Establishment`, ceiling `250`).
- [x] **R013-L0221-1** · SOURCE IMPLEMENTED · 4 / Golden Core / 500 / condensed core structure, adequate comprehension and energy reserve — Evidence: `mandate_sim/cultivation/realm_catalog.py` `REALM_DEFAULTS` rank `4` (`Golden Core`, ceiling `500`).
- [x] **R013-L0222-1** · SOURCE IMPLEMENTED · 5 / Nascent Soul / 1000 / stable core, coherent soul structure, required Dao insight — Evidence: `mandate_sim/cultivation/realm_catalog.py` `REALM_DEFAULTS` rank `5` (`Nascent Soul`, ceiling `1000`).
- [x] **R013-L0223-1** · SOURCE IMPLEMENTED · 6 / Soul Formation / 2500 / soul transformation, conceptual comprehension, valid technique chapters — Evidence: `mandate_sim/cultivation/realm_catalog.py` `REALM_DEFAULTS` rank `6` (`Soul Formation`, ceiling `2500`).
- [x] **R013-L0224-1** · SOURCE IMPLEMENTED · 7 / Void Refinement / 5000 / deeper law interaction and compatible spiritual anatomy — Evidence: `mandate_sim/cultivation/realm_catalog.py` `REALM_DEFAULTS` rank `7` (`Void Refinement`, ceiling `5000`).
- [~] **R013-L0225-1** · PARTIALLY IMPLEMENTED · 8 / Dao Integration / 10000 / established Dao alignment and coherent multi-law structure _(Evidence: `mandate_sim/cultivation/realm_catalog.py` `REALM_DEFAULTS` rank 8 `Dao Integration` ceiling age `9000` (close to 10,000 default); multi-law gate check remains summarized.)_
- [ ] **R013-L0226-1** · NOT STARTED · 9 / Tribulation Transcendence / 25000 / major trials, stabilized high-rank structure, rare prerequisites
- [~] **R013-L0227-1** · PARTIALLY IMPLEMENTED · 10 / Great Ascension / 50000 / final local thresholds and ascension eligibility _(Evidence: `mandate_sim/cultivation/realm_catalog.py` maps alias `Great Ascension` -> rank 9 `Mahayana` (ceiling age `15000`); `mandate_sim/cultivation/ascension_gates.py` tracks ascension gate reservations.)_
- [x] **R013-L0228-1** · SOURCE IMPLEMENTED · 11 / True Immortal / outside ordinary local ladder / ascended record, optional rare visiting entity; no full upper … _(Evidence: `mandate_sim/cultivation/ascension_gates.py` `ascension_attempts`/`ascension_receipts` records ascension outside local ranks `0..9`; `mandate_sim/cultivation/visitors.py` handles rare visitors.)_
- [ ] **R013-L0230-1** · NOT STARTED · Every non-mortal stage has early/middle/late/peak by default.
- [ ] **R013-L0230-2** · NOT STARTED · RealmDefinition includes predecessor(s), rank for observer sorting, structural prerequisites, cap transformation, o…
- [x] **R013-L0230-3** · SOURCE IMPLEMENTED · Do not presume every discovered path maps perfectly to this table. _(Evidence: `mandate_sim/cultivation/realm_discoveries.py` `discovered_realm_paths` records alternative discoverable paths separately from `realm_definitions`.)_
- [ ] **R013-L0230-4** · NOT STARTED · Path graph may branch or merge, but chronological knowledge versions remain acyclic.
- [x] **R013-L0230-5** · SOURCE IMPLEMENTED · Qi/body/soul are primary interacting tracks; sword, elemental, karma, time, space, healing, formation, faith, dream… _(Evidence: `mandate_sim/cultivation/paths.py` `path_traditions`/`path_practitioners`/`path_advances`, `mandate_sim/cultivation/body_tempering.py`, `mandate_sim/cultivation/dao.py`.)_
- [x] **R013-L0230-6** · SOURCE IMPLEMENTED · Ghost, plant, beast, spirit/artifact and rootless paths have different anatomy templates and progression. _(Evidence: `mandate_sim/cultivation/anatomy.py` `spiritual_anatomies`, `mandate_sim/cultivation/anatomy_blueprints.py` `anatomy_plans`, `mandate_sim/cultivation/beast_disciplines.py`.)_
- [x] **R013-L0230-7** · SOURCE IMPLEMENTED · A discovered alternate path must compile and be validated, not just get a new name. _(Evidence: `mandate_sim/cultivation/realm_discoveries.py` `discovered_realm_paths`, `mandate_sim/cultivation/technique_compiler.py` `compile_form()`.)_
- [ ] **R013-L0230-8** · NOT STARTED · Cross-track support improves safe capacity or control with real cost and conflict.
- [ ] **R013-L0230-9** · NOT STARTED · Avoid universal 2x lifespan or 3x power for dual tracks; compute lawful modifiers and test ceilings.
- [ ] **R013-L0230-10** · NOT STARTED · Each person allocates finite time across paths, work, rest, relationships and study.
- [ ] **R013-L0232-1** · NOT STARTED · Progress loop: reserve a cultivation interval in appropriate location; verify known chapters, prerequisites, active…
- [ ] **R013-L0232-2** · NOT STARTED · Requested absorption = duration × path rate × compatibility × condition × technique efficiency; actual absorption c…
- [ ] **R013-L0232-3** · NOT STARTED · Deduct source, allocate into pool and transformed progress, record dissipated energy under law. progress += retaine…
- [ ] **R013-L0232-4** · NOT STARTED · If bottleneck reached, ordinary accumulation plateaus; task can pursue comprehension, recovery, method revision, ma…
- [ ] **R013-L0232-5** · NOT STARTED · Use fair allocation when many practitioners share a vein; rate depends on actual competing demand and environmental…
- [ ] **R013-L0232-6** · NOT STARTED · No hidden free energy during dormancy.
- [x] **R013-L0232-7** · SOURCE IMPLEMENTED · Assign learning and mastery gain based on real practice and instruction, not automatic realm rank alone. _(Evidence: `mandate_sim/cultivation/sect_scripture_exams.py` `scripture_exam_logs`, `mandate_sim/society/apprentice_mentors.py` `mentor_contracts`, and `mandate_sim/cultivation/scripture_transmission.py` `transmission_events`.)_
- [x] **R013-L0234-1** · SOURCE IMPLEMENTED · Breakthrough: actor plans attempt, reserves resources/protection/site and verifies mandatory gates. _(Evidence: `mandate_sim/cultivation/advancement.py` `breakthrough_plans`/`plan()`/`resolve()`, `mandate_sim/cultivation/foundations.py` `Gate`.)_
- [x] **R013-L0234-2** · SOURCE IMPLEMENTED · Score normalized weighted factors: foundation stability, purity, matching comprehension, body/soul support, compati… _(Evidence: `mandate_sim/cultivation/breakthrough_pipeline.py` `ReadinessReport`/`StageFactor`/`evaluate_candidate()` feeding `tribulations.attempt()`.)_
- [ ] **R013-L0234-3** · NOT STARTED · Suggested initial z = 0.025*(purity-50)+0.025*(stability-50)+0.03*(comprehension_match-50)+0.02*(support-50)+0.02*(…
- [ ] **R013-L0234-4** · NOT STARTED · P = sigmoid(z) only after hard prerequisites; seeded draw resolves outcome with conditional distribution and trial …
- [ ] **R013-L0234-5** · NOT STARTED · Start calibration with simple thresholds; no universal guaranteed breakthrough.
- [x] **R013-L0234-6** · SOURCE IMPLEMENTED · Outcomes: successful high-quality/ordinary (new structure, rank, recalculated cap and lifespan), stalled (partial i… _(Evidence: `mandate_sim/cultivation/tribulations.py` `breakthrough_attempts`/`attempt()`, `mandate_sim/cultivation/advancement.py` `record_result()`.)_
- [x] **R013-L0234-7** · SOURCE IMPLEMENTED · Costs and consequences must remain consistent even on failure. _(Evidence: `mandate_sim/cultivation/tribulations.py` `attempt()` records `causality_log.record_edge()` and foundation updates; `mandate_sim/runtime/work_settlement.py` `close()`.)_
- [x] **R013-L0234-8** · SOURCE IMPLEMENTED · Tribulations are staged fictional challenge events with intensity from realm, strain, optional karma, law deviation… — Evidence: `mandate_sim/cultivation/tribulation_logs.py` (`tribulation_records`) computes `waves`/`intensity` from `target_realm` and `readiness_snapshot` penalized by `meridian_strain_records`, feeding `breakthrough_pipeline._tribulation_scar_factor()`.
- [ ] **R013-L0234-9** · NOT STARTED · Protectors, arrays and medicine can matter only if actually present and functional.
- [ ] **R013-L0234-10** · NOT STARTED · No deterministic moral punishment unless configured world law.
- [ ] **R013-L0234-11** · NOT STARTED · Dao-heart conflict is weighted contradiction between personal values and experienced acts, not necessarily conventi…
- [ ] **R013-L0234-12** · NOT STARTED · Lifespan urgency is a nonlinear input to utility after remaining fraction 0.15 (configurable), moderated by goals, …
- [ ] **R013-L0234-13** · NOT STARTED · No mandatory ruthless response.
- [x] **R013-L0236-1** · SOURCE IMPLEMENTED · Seclusion reserves location and duration, schedules maintenance/health/comprehension and possible interruption. _(Evidence: `mandate_sim/cultivation/seclusion_scheduler.py` `scheduled_seclusion_plans`/`scheduled_seclusion_interruptions`, `mandate_sim/cultivation/retreats.py` `seclusion_plans`.)_
- [ ] **R013-L0236-2** · NOT STARTED · It reduces social scheduling but not aging, food where needed, Qi accounting, external changes or legitimate discov…
- [ ] **R013-L0236-3** · NOT STARTED · On exit receive only actual newly observed information and messages, not global historical diff; observer can displ…
- [ ] **R013-L0236-4** · NOT STARTED · Comprehension can arise from study, relevant lived experiences, repeated practice, observation of lawful anomalies,…
- [ ] **R013-L0236-5** · NOT STARTED · Higher realms may require conceptual demonstration and structurally compatible method.
- [ ] **R013-L0236-6** · NOT STARTED · No forced identical moral lesson for every cultivator.

## 014 — Roots, gifts, bloodlines, Dao and supernatural specialties

Candidate source: `mandate_sim/cultivation/bloodlines.py`, `mandate_sim/cultivation/gift_expression.py`.

Database, scheduler/executor, dependencies and observer: unassessed per unit.

- [ ] **R014-L0240-1** · PARTIALLY IMPLEMENTED · GiftDefinition: identity, origin, inheritance model, rarity, dormant triggers, compatible species/path, effect oper… — Evidence: `mandate_sim/cultivation/bloodline_awakening.py` (`bloodline_expressions`, `bloodline_events`) models dormant triggers (`realm_gate`/`age_gate`/`strain_shock`), generational purity decay, and awakening wired into `breakthrough_pipeline._bloodline_awakening_factor()`.
- [ ] **R014-L0240-2** · PARTIALLY IMPLEMENTED · Root grades (illustrative common, good, rare, exceptional, heaven-grade) reflect intake compatibility and capacity,… _(Stabilization evidence: Genetics_expression grade uses intake and capacity; configurable rarity and full large-population coverage remain open.)_
- [ ] **R014-L0240-3** · PARTIALLY IMPLEMENTED · Single element and mixed element combinations are possible; special conceptual affinities rare. _(Stabilization evidence: Genetics_expression records secondary and rare latent channels; full conceptual affinity law and rarity not reconciled.)_
- [x] **R014-L0240-4** · SOURCE IMPLEMENTED · Affinity vector includes known ordinary channels and optional latent channels. _(Stabilization evidence: mandate_sim/cultivation/genetics_expression.py spiritual_roots stores primary, secondary and latent channels; root_compatibility and assess_profile distinguish them.)_
- [ ] **R014-L0240-5** · PARTIALLY IMPLEMENTED · Screening gives noisy estimate; spiritual sense and artifacts improve evidence at real cost. _(Stabilization evidence: Genetics_expression screen_root/test_root use bounded noise, instrument quality and actual treasury fees; root_observation_access separates private/public observations. Artifact/operator capability integration remains open.)_
- [ ] **R014-L0240-6** · PARTIALLY IMPLEMENTED · Rootless individuals can pursue mortal arts, body/soul paths with valid alternatives, or discover alternate intake … _(Stabilization evidence: mandate_sim/cultivation/paths.py and genetics_expression.root_capability use actual alternative path enrollment; other alternate intake mechanisms not verified.)_
- [ ] **R014-L0240-7** · NOT STARTED · Artificial roots and evolved meridians are fictional research outcomes with cost and compatibility checks.
- [ ] **R014-L0242-1** · NOT STARTED · Special physiques, Dao bones, eyes, bloodlines, unusual souls, spiritual hearts and innate abilities are separate c…
- [ ] **R014-L0242-2** · NOT STARTED · Effects may interact, conflict or remain dormant.
- [x] **R014-L0242-3** · SOURCE IMPLEMENTED · Gift awakening creates an event and changes actual state; discovery of existing gift only changes belief. _(Evidence: `mandate_sim/cultivation/special_gifts.py` `innate_gifts`/`gift_milestones`, `mandate_sim/cultivation/gift_expression.py` `gift_expression`.)_
- [ ] **R014-L0242-4** · NOT STARTED · Rare mutation may create new gift template from inherited traits and valid environmental interactions, with origin …
- [ ] **R014-L0242-5** · NOT STARTED · Bloodline purity affects expression, not moral value.
- [ ] **R014-L0242-6** · NOT STARTED · Inheritance follows allele/trait rules and actual parent records.
- [ ] **R014-L0242-7** · NOT STARTED · Optional atavism consumes defined essence and imposes recovery.
- [ ] **R014-L0242-8** · NOT STARTED · No guarantee that powerful parents produce equally powerful descendants.
- [x] **R014-L0242-9** · SOURCE IMPLEMENTED · Track lineage origin, earliest recorded carrier, current living carriers, extinct branches and awakening chronology… _(Evidence: `mandate_sim/cultivation/bloodlines.py` `bloodline_marks`/`bloodline_milestones`/`trace()`, `mandate_sim/cultivation/ancestral_legacies.py` `ancestral_legacies`.)_
- [x] **R014-L0244-1** · SOURCE IMPLEMENTED · Dao knowledge is a graph: concept nodes, discovered principles, personal interpretation, skill depth, compatibility… _(Evidence: `mandate_sim/cultivation/dao.py` `dao_insights`/`secluded_studies`/`dao_domains`, `mandate_sim/cultivation/dao_texts.py` `dao_treatises`.)_
- [ ] **R014-L0244-2** · NOT STARTED · Separate conceptual truth from personal philosophy.
- [ ] **R014-L0244-3** · PARTIALLY IMPLEMENTED · Depth stages suggested: awareness, understanding, application, insight, mastery, integration, transcendence; progre… — Evidence: `mandate_sim/cultivation/dao_synthesis.py` `dao_principle_mastery` (`awareness`→`understanding`→`application`→`insight`→`mastery`→`integration`; `transcendence` not yet wired).
- [ ] **R014-L0244-4** · NOT STARTED · Dao intent/domain/fragment/fruit are actual derived effect structures with prerequisites, costs, radius/scope and l…
- [ ] **R014-L0244-5** · NOT STARTED · A domain changes local fictional law modifiers within caps, never rewrites authoritative global physics without a r…
- [x] **R014-L0244-6** · SOURCE IMPLEMENTED · Dao fusion creates new derived principle only if composition works and researcher knows required antecedents. — Evidence: `mandate_sim/cultivation/dao_synthesis.py` `COMPATIBLE_PAIRS`, `dao_synthesis_works` checks both antecedent mastery rows before synthesizing; wired into `breakthrough_pipeline._dao_synthesis_factor()`.
- [ ] **R014-L0244-7** · NOT STARTED · Personal Dao can change with life and evidence; conflicts influence psychological and structural compatibility.
- [ ] **R014-L0244-8** · NOT STARTED · Schools of thought record founder, texts, institutional adherents, doctrines, disputes, schisms and reconciliation;…

## 015 — Technique representation: an executable fictional design, not a name

Candidate source: `mandate_sim/cultivation/technique_forms.py`, `mandate_sim/cultivation/composites.py`.

Database, scheduler/executor, dependencies and observer: unassessed per unit.

- [x] **R015-L0248-1** · SOURCE IMPLEMENTED · Every technique has permanent technique_id and immutable version_id nodes. _(Evidence: `mandate_sim/cultivation/technique_forms.py` `technique_forms`/`form_reviews`, `mandate_sim/cultivation/technique_invention.py` `technique_drafts`.)_
- [x] **R015-L0248-2** · SOURCE IMPLEMENTED · A revision preserves technique family where author intends correction; an independent derivative gets new identity … _(Evidence: `mandate_sim/cultivation/technique_invention.py` `parent_manifest`, `mandate_sim/cultivation/composites.py` `composite_lineage`.)_
- [ ] **R015-L0248-3** · PARTIALLY IMPLEMENTED · Parent roles: direct revision, inspiration, borrowed component, adaptation, translation, reconstruction, fusion, in… — Evidence: `mandate_sim/cultivation/technique_lineage_dag.py` `technique_lineage_edges` supports `derived_from` and `fused_into` multi-parent edges with canonical `convergence_digest` aliasing.
- [ ] **R015-L0248-4** · NOT STARTED · Each edge includes source knowledge/version, creator access evidence, event and contribution notes.
- [x] **R015-L0248-5** · SOURCE IMPLEMENTED · Parents must predate child. — Evidence: `mandate_sim/cultivation/technique_lineage_dag.py` `_derive_or_fuse_nodes()` guards `p.created_year<=year` and `parent_node<>child_node`; verified by `mandate_sim/tools/audit.py` `'technique lineage temporal order'`.
- [ ] **R015-L0248-6** · NOT STARTED · Independent discoverers may converge on mechanically equivalent technique without knowing each other; link as obser…
- [ ] **R015-L0248-7** · NOT STARTED · A technique may have multiple creators and predecessors.
- [ ] **R015-L0248-8** · NOT STARTED · Original works retain date and attribution even if later scholars misattribute them.
- [ ] **R015-L0250-1** · NOT STARTED · TechniqueDefinition: category, title/aliases, creators, origin site, created tick, intended purpose, required anato…
- [ ] **R015-L0250-2** · NOT STARTED · Categories: mundane martial discipline, Qi cultivation method, body refinement, soul training, movement, defense, h…
- [ ] **R015-L0250-3** · NOT STARTED · Every category uses typed operators appropriate to it.
- [ ] **R015-L0250-4** · NOT STARTED · A martial school can contain curriculum of component forms and mental methods; a specific combat ability is distinc…
- [ ] **R015-L0252-1** · NOT STARTED · Technique grammar (initial safe fictional domain-specific language): Sequence, Parallel (resource share rules), Rep…
- [ ] **R015-L0252-2** · NOT STARTED · Mundane martial actions use abstract simulation tokens for stance, movement, exertion, defense and proficiency; nev…
- [ ] **R015-L0252-3** · NOT STARTED · Effects are typed e.g.
- [ ] **R015-L0252-4** · NOT STARTED · CULTIVATION_PROGRESS, SPIRITUAL_BARRIER, QI_IMPACT, RESTORE_STRUCTURE, PERCEPTION_MODIFIER, MOVEMENT_MODIFIER, RESO…
- [x] **R015-L0252-5** · SOURCE IMPLEMENTED · No arbitrary Python, eval, unbounded loops, arbitrary SQL, external calls, or model-generated code. _(Evidence: `mandate_sim/cultivation/technique_compiler.py` `compile_form()` bounded token evaluation with deterministic SHA-256 digest.)_
- [x] **R015-L0252-6** · SOURCE IMPLEMENTED · Costs are bounded numeric expressions built from approved operators; validate dimensions, recursion depth, maximum … _(Evidence: `mandate_sim/cultivation/technique_compiler.py` `_token_cost()`/`_pair_bonus()`/`CompiledManifest`/`technique_compile_diagnostics`.)_
- [ ] **R015-L0252-7** · NOT STARTED · Compile against actual law registry, not against generated text.
- [ ] **R015-L0252-8** · NOT STARTED · If incomplete knowledge leads to imperfect design, engine may compile valid but inefficient/flawed technique, or re…
- [ ] **R015-L0252-9** · NOT STARTED · User-facing description derives from known effects and uncertain claims, not arbitrary bonus.
- [ ] **R015-L0254-1** · NOT STARTED · Initial fictional example (not implementation or guaranteed stats): a mortal breathing discipline has abstract exer…
- [ ] **R015-L0254-2** · NOT STARTED · A later scholar introduces a balancing principle reducing loss but increasing study cost.
- [ ] **R015-L0254-3** · NOT STARTED · All effects arise from rule evaluation and recorded research.
- [ ] **R015-L0254-4** · NOT STARTED · No magic upgrade just because a name contains 'Heaven'.
- [ ] **R015-L0254-5** · NOT STARTED · A grade classification is an observer rubric based on demonstrated maximum reach, reliability, complexity, resource…
- [ ] **R015-L0254-6** · NOT STARTED · Quality vector is preferable to one score.
- [ ] **R015-L0254-7** · NOT STARTED · Grade names default Mortal, Spiritual, Profound, Earth, Heaven, Saint, Emperor, Immortal, Dao, Transcendent.
- [ ] **R015-L0254-8** · NOT STARTED · Cultivation realm ≠ technique grade.
- [ ] **R015-L0254-9** · NOT STARTED · High-grade method may be unsuitable or incomplete for a beginner; low-grade technique may remain useful in its nich…

## 016 — Research, experimentation, invention and evolution

Candidate source: `mandate_sim/research.py`, `mandate_sim/institutions/sect_research.py`.

Database, scheduler/executor, dependencies and observer: unassessed per unit.

- [x] **R016-L0258-1** · SOURCE IMPLEMENTED · Implement ResearchProject as a persistent, schedulable activity with researcher/team, domain, goal, question, known… _(Evidence: `mandate_sim/cultivation/architecture_research.py` `architecture_research`/`plan()`/`resolve()`, `mandate_sim/cultivation/technique_trials.py` `technique_trials`.)_
- [~] **R016-L0258-2** · PARTIALLY IMPLEMENTED · States: IDEA → DESIGNED → RESOURCES_RESERVED → EXPERIMENTING → ANALYZING → VALIDATED / FAILED / SUSPENDED → CODIFIE… _(Evidence: `mandate_sim/institutions/research_teams.py` `research_team_projects` stage machine `proposed`→`experimenting`→`validated`/`abandoned`; finer intermediate states remain unsplit.)_
- [x] **R016-L0258-3** · SOURCE IMPLEMENTED · Research is not an instant LLM call. _(Evidence: `mandate_sim/institutions/research_teams.py` staged multi-year `progress_pct` updates with treasury debit; no LLM call required.)_
- [x] **R016-L0258-4** · SOURCE IMPLEMENTED · A proposed effect is tested by deterministic engine with actual materials/time, observed result, side effects and b… _(Evidence: `mandate_sim/cultivation/alchemy_trials.py` `pill_trials`, `mandate_sim/cultivation/talisman_tests.py` `talisman_qa_tests`, `mandate_sim/institutions/research_teams.py` `research_team_projects`.)_
- [ ] **R016-L0258-5** · NOT STARTED · Anomaly observations arise from real deviations from expected performance; log experiment conditions and results, i…
- [ ] **R016-L0258-6** · NOT STARTED · No omniscient experiment selection: use known laws, observed anomalies, accessible manuscripts, relevant skills and…
- [ ] **R016-L0258-7** · NOT STARTED · LLM optional generates constrained hypothesis or names; local candidate generator mutates known components, changes…
- [x] **R016-L0258-8** · SOURCE IMPLEMENTED · Limit candidate count per project, prune invalid designs, check novelty digest. _(Evidence: `mandate_sim/cultivation/technique_invention.py` `technique_drafts.draft_digest UNIQUE` SHA-256 fingerprint distinctness and bounded candidate generation.)_
- [x] **R016-L0258-9** · SOURCE IMPLEMENTED · Simulated trials are abstract world actions and never real chemistry, weapons or medical procedures. _(Evidence: `mandate_sim/cultivation/alchemy_trials.py`, `mandate_sim/cultivation/pill_audits.py`, `mandate_sim/cultivation/talisman_tests.py` operate strictly on integer abstract counters.)_
- [ ] **R016-L0260-1** · NOT STARTED · Research procedure: (1) identify actual limitation or curiosity goal; (2) collect legitimate knowledge sources and …
- [x] **R016-L0260-2** · SOURCE IMPLEMENTED · Suggested initial replication requirement three successful observations with variation in conditions or independent… _(Evidence: `mandate_sim/cultivation/replications.py` `technique_replications`/`plan()`/`start()`/`resolve()`.)_
- [ ] **R016-L0260-3** · NOT STARTED · False hypotheses can be published as beliefs; actual engine effects remain authoritative.
- [ ] **R016-L0260-4** · NOT STARTED · Verification strength uses diversity, measurement quality and independent evidence.
- [ ] **R016-L0260-5** · NOT STARTED · Hidden flaws may be discovered through mastery, diagnostics, failed outcomes or analysis of historical records; no …
- [x] **R016-L0260-6** · SOURCE IMPLEMENTED · When fixed, create new immutable version with actual research lineage; old version still exists and can be practice… _(Evidence: `mandate_sim/cultivation/technique_invention.py` `technique_drafts.parent_manifest` & `technique_draft_adoptions.parent_technique`; `mandate_sim/cultivation/sect_scriptorium_copies.py` `physical_scriptorium_copies`.)_
- [x] **R016-L0260-7** · SOURCE IMPLEMENTED · A change affecting one practitioner doesn't magically upgrade all copies. _(Evidence: `mandate_sim/cultivation/translation_drift.py` `translation_editions` & `mandate_sim/cultivation/sect_scriptorium_copies.py` store per-copy fidelity independently.)_
- [ ] **R016-L0262-1** · NOT STARTED · Variation operators include parameter tuning, replacing a circulation module, adapting affinity, combining compatib…
- [ ] **R016-L0262-2** · NOT STARTED · Each variation has tradeoffs and tests.
- [x] **R016-L0262-3** · SOURCE IMPLEMENTED · Growth cannot be unbounded: cap effects by world-law budget, structure throughput, comprehension and input energy; … _(Evidence: `CHECK(... BETWEEN ...)` integer bounds across `technique_drafts`, `research_team_projects`, `pill_trials`, `talisman_qa_tests`, and capped factor adjustments in `breakthrough_pipeline.py`.)_
- [ ] **R016-L0262-4** · NOT STARTED · A slower method may be safer; a resource-hungry one may fail in poor era.
- [ ] **R016-L0262-5** · NOT STARTED · No forced monotonic progress or guarantee later is better.
- [ ] **R016-L0262-6** · NOT STARTED · Multiple branches survive because environments, affinities, costs and goals differ.
- [ ] **R016-L0264-1** · NOT STARTED · Mastery: PersonTechnique records version, learned chapters, teacher/vessel/observation, initial study tick, theory …
- [ ] **R016-L0264-2** · NOT STARTED · Start proficiency 0..100 with thresholds: known 0, initiate 10, minor 25, competent 45, proficient 60, master 75, g…
- [ ] **R016-L0264-3** · NOT STARTED · Example practice gain delta = base_rate * duration * aptitude * instruction_quality * compatibility * (1 - mastery/…
- [ ] **R016-L0264-4** · NOT STARTED · Theory alone not execution.
- [ ] **R016-L0264-5** · NOT STARTED · Prior versions transfer partial mastery based on shared components; no full transfer to unrelated art.
- [ ] **R016-L0264-6** · NOT STARTED · Practice and seclusion cost time/Qi/resources, may cause valid strain.
- [ ] **R016-L0264-7** · NOT STARTED · Mentorship conveys observed knowledge, not teacher's entire mind.
- [ ] **R016-L0264-8** · NOT STARTED · Mastery decay optional with lack of practice, preserving historical maximum.
- [ ] **R016-L0264-9** · NOT STARTED · A practitioner may surpass creator by validated improvement.
- [ ] **R016-L0264-10** · NOT STARTED · Advancement path ceilings depend on actual chapters; missing Nascent Soul chapter cannot be bypassed by accumulatin…
- [x] **R016-L0266-1** · SOURCE IMPLEMENTED · Manuscripts and copying: physical KnowledgeVessel has ID, medium, source version, chapter/section map, language/scr… _(Evidence: `mandate_sim/cultivation/manuscript_writing.py` `manuscript_writing`/`manuscript_editions`/`manuscript_sections`, `mandate_sim/cultivation/jade_slips.py`.)_
- [x] **R016-L0266-2** · SOURCE IMPLEMENTED · Medium affects preservation; paper, bamboo, jade, stone, crystal, oral tradition, artifact imprint, soul remnant. _(Evidence: `mandate_sim/economy/paper_mills.py`, `mandate_sim/cultivation/jade_slips.py`, `mandate_sim/cultivation/dao_pavilions.py` `dao_pavilion_steles`.)_
- [ ] **R016-L0266-3** · NOT STARTED · Each copy derived from source, may introduce omissions or errors under configured fictional transcription skill.
- [ ] **R016-L0266-4** · NOT STARTED · Partial manuscript holds only actual sections.
- [ ] **R016-L0266-5** · NOT STARTED · Discovery means possession/observation, not instant learning; translation and reconstruction require skills, langua…
- [ ] **R016-L0266-6** · NOT STARTED · A damaged ancient text reconstructed by two schools may yield genuinely divergent versions.
- [ ] **R016-L0266-7** · NOT STARTED · False manuals are belief-bearing vessels with actual invalid/inaccurate content; tests reveal consequences.
- [ ] **R016-L0266-8** · NOT STARTED · Seal restrictions are validated; inaccessible vault is not learned knowledge.
- [ ] **R016-L0266-9** · NOT STARTED · Knowledge can be active (reachable practitioner/vessel), hidden (surviving but not broadly known), dormant (no acti…
- [x] **R016-L0266-10** · SOURCE IMPLEMENTED · Define operational availability separately from observer knowledge; never grant access to archived truth. — Evidence: `mandate_sim/world/site_knowledge.py` (`site_discoveries` vs `excavation_sites`) and `mandate_sim/society/rumor_provenance.py` separate objective state from personal knowledge.
- [ ] **R016-L0266-11** · NOT STARTED · Independent rediscovery can recover equivalent principle even after extinction if world laws still permit, but line…
- [ ] **R016-L0266-12** · NOT STARTED · Knowledge access and ownership separate.
- [ ] **R016-L0266-13** · NOT STARTED · Institutional vaults, licensing, teaching contracts and family permissions govern dissemination; illicit fictional …

## 017 — Deferred worked acceptance scenario: a real 5,000-year intellectual lineage

Candidate source: No source mapped.

Database, scheduler/executor, dependencies and observer: unassessed per unit.

- [ ] **R017-L0270-1** · DEFERRED BY SPECIFICATION · This is a deferred verification scenario to prove the architecture later, not a current task or a story to hardcode…
- [ ] **R017-L0270-2** · DEFERRED BY SPECIFICATION · The names and dates are illustrative; generated worlds should discover their own outcomes.
- [ ] **R017-L0272-1** · DEFERRED BY SPECIFICATION · Year / Actual simulated event / Data that must persist
- [ ] **R017-L0274-1** · DEFERRED BY SPECIFICATION · 50 / Mortal creates Seven Falling Leaves Art after ordinary practice / technique T1, inventor P1, observed results,…
- [ ] **R017-L0275-1** · DEFERRED BY SPECIFICATION · 75 / Student receives instruction and makes a paper copy / learning edge and vessel M1, no invented teacher
- [ ] **R017-L0276-1** · DEFERRED BY SPECIFICATION · 312 / Descendant studies actual surviving copy and discovers Qi-compatible adaptation / T2, parent V1, discovery pr…
- [ ] **R017-L0277-1** · DEFERRED BY SPECIFICATION · 490 / Independent school adapts T1 via another real copy / T3 with separate branch, actual transmission chain
- [ ] **R017-L0278-1** · DEFERRED BY SPECIFICATION · 821 / Scholar refines T2 with discovered Water principle / T4 with parent V2 and D2, bounded improved efficiency an…
- [ ] **R017-L0279-1** · DEFERRED BY SPECIFICATION · 930 / Blossom school develops alternate principle / T5 with parent T3, compatible but distinct mechanics
- [ ] **R017-L0280-1** · DEFERRED BY SPECIFICATION · 1406 / Researcher obtains T4 and T5, spends resources to fuse / T6 has both parents, actual access at invention tic…
- [ ] **R017-L0281-1** · DEFERRED BY SPECIFICATION · 2100 / Institution destroyed; some copies perish; one incomplete copy remains / ruin and vessel destruction events,…
- [ ] **R017-L0282-1** · DEFERRED BY SPECIFICATION · 2710 / Archaeologist finds damaged copy and translates surviving chapters / M2 state, excavation, language evidence…
- [ ] **R017-L0283-1** · DEFERRED BY SPECIFICATION · 3200 / Two scholars reconstruct different missing components / T7 and T8, reconstruction edges and independent actu…
- [ ] **R017-L0284-1** · DEFERRED BY SPECIFICATION · 5032 / A cultivator adds newly discovered conceptual law to T7 / T9 derived from T7 + D9; observer traces actual 4,…
- [ ] **R017-L0286-1** · DEFERRED BY SPECIFICATION · Assertions: every parent version older than child; all access and inventor IDs valid; destroyed copies cannot be re…
- [ ] **R017-L0286-2** · DEFERRED BY SPECIFICATION · If T1 disappears before T2 learned it, fixture must fail or produce independent rediscovery instead, never fabricat…
- [ ] **R017-L0286-3** · DEFERRED BY SPECIFICATION · Add randomized non-scripted simulations where discoveries may fail; measure diversity, performance and lineage dept…

## 018 — Fictional combat and technique interactions

Candidate source: `mandate_sim/cultivation/encounter_resolution.py`, `mandate_sim/cultivation/encounters.py`, `mandate_sim/cultivation/technique_compiler.py`.

Database, scheduler/executor, dependencies and observer: unassessed per unit.

- [ ] **R018-L0290-1** · NOT STARTED · Source unit in section 18
- [ ] **R018-L0290-2** · NOT STARTED · Source unit in section 18
- [ ] **R018-L0290-3** · NOT STARTED · Source unit in section 18
- [ ] **R018-L0290-4** · NOT STARTED · Source unit in section 18
- [ ] **R018-L0290-5** · NOT STARTED · Source unit in section 18
- [ ] **R018-L0290-6** · NOT STARTED · Source unit in section 18
- [ ] **R018-L0290-7** · NOT STARTED · Source unit in section 18
- [ ] **R018-L0290-8** · NOT STARTED · Source unit in section 18
- [ ] **R018-L0290-9** · NOT STARTED · Source unit in section 18
- [ ] **R018-L0290-10** · NOT STARTED · Source unit in section 18
- [ ] **R018-L0290-11** · NOT STARTED · Source unit in section 18
- [ ] **R018-L0290-12** · NOT STARTED · Source unit in section 18
- [ ] **R018-L0290-13** · NOT STARTED · Source unit in section 18
- [ ] **R018-L0290-14** · NOT STARTED · Source unit in section 18
- [ ] **R018-L0290-15** · NOT STARTED · Source unit in section 18
- [ ] **R018-L0290-16** · NOT STARTED · Source unit in section 18

## 019 — Cosmology, fate, karma, soul and ascension

Candidate source: `mandate_sim/world/cosmic_cycles.py`, `mandate_sim/cultivation/soul_echoes.py`.

Database, scheduler/executor, dependencies and observer: unassessed per unit.

- [x] **R019-L0294-1** · SOURCE IMPLEMENTED · One world with configurable metaphysics. _(Evidence: single SQLite world DB in `mandate.py`; `mandate_sim/world/rules.py` feature toggles & `setting_profiles.py`.)_
- [x] **R019-L0294-2** · SOURCE IMPLEMENTED · Default mechanical Heavenly Dao is immutable law evaluator, not an omnipotent NPC. _(Evidence: `mandate_sim/world/cosmic_cycles.py`, `mandate_sim/cultivation/karma_recognition.py`, `mandate_sim/cultivation/breakthrough_pipeline.py`.)_
- [ ] **R019-L0294-3** · NOT STARTED · Optional conscious/fragmented/adaptive policy has explicit finite knowledge, permitted operations, cooldowns, energ…
- [ ] **R019-L0294-4** · NOT STARTED · It cannot override integrity or secretly edit past.
- [ ] **R019-L0294-5** · NOT STARTED · Fate/providence is an optional bounded latent bias on opportunities or rare events, not plot armor or hardcoded cho…
- [ ] **R019-L0294-6** · NOT STARTED · Prophecies can become self-fulfilling or fail.
- [ ] **R019-L0294-7** · NOT STARTED · Karma ledger records actual significant acts and obligations, separate observed grievances from supernatural effect…
- [x] **R019-L0294-8** · SOURCE IMPLEMENTED · No automatic guilt assigned to descendants. _(Evidence: `mandate_sim/cultivation/karma_recognition.py` `karma_accounts` keyed strictly by `person`.)_
- [x] **R019-L0294-9** · SOURCE IMPLEMENTED · Soul lamps and spiritual bonds receive only their defined signal (death, approximate signature if law permits), not… _(Evidence: `mandate_sim/cultivation/soul_lineage.py` `soul_lamp_bonds`/`soul_signal_logs`, bounded `lit`/`dimmed`/`extinguished` signals.)_
- [x] **R019-L0294-10** · SOURCE IMPLEMENTED · Reincarnation optional: deceased person record preserved, new birth gets new ID, link soul lineage with actual trig… _(Evidence: `soul_lineage.py` `soul_incarnation_links` gated by `soul-reincarnation-enabled` default `0`; preserves `people.mother`/`father`.)_
- [ ] **R019-L0294-11** · NOT STARTED · Ghost or artifact spirit uses separate entity state and authorized actions.
- [x] **R019-L0294-12** · SOURCE IMPLEMENTED · Ascension leaves world at actual event after final gates, preserves record and possessions transfer; no active loca… _(Evidence: `mandate_sim/cultivation/frontier_realms.py` `ascension_departures` boundary table.)_
- [x] **R019-L0294-13** · SOURCE IMPLEMENTED · Visitors generated from external-boundary preset with documented unknown history and bounded capabilities/frequency… _(Evidence: `mandate_sim/cultivation/visitors.py` `upper_visitors`/`visitor_audiences`/`visitor_gifts`.)_
- [ ] **R019-L0294-14** · NOT STARTED · Highest realm seats/Dao monopolies, heavenly assimilation, naming resonance and rare spiritual domains are optional…
- [ ] **R019-L0294-15** · NOT STARTED · Their effects can create periods of scarcity without forcing identical outcomes.
- [x] **R019-L0294-16** · SOURCE IMPLEMENTED · Spiritual tides alter region regeneration with recorded regime intervals; extreme low-Qi eras may reduce accessible… _(Evidence: `mandate_sim/world/era_dynamics.py` `spiritual_tide_cycles` wired into `domain_equilibrium.py`.)_

## 020 — Material properties, renewable and finite resources

Candidate source: `mandate_sim/world/fields.py`, `mandate_sim/economy/production.py`.

Database, scheduler/executor, dependencies and observer: unassessed per unit.

- [ ] **R020-L0300-1** · NOT STARTED · MaterialType has identity, origin (natural, transformed, refined, hybrid), parent materials, density/hardness/durab…
- [x] **R020-L0300-2** · SOURCE IMPLEMENTED · A material type is not its stock. _(Evidence: `mandate_sim/economy/material_provenance.py` separates `SPECS` from `material_lots` instances.)_
- [ ] **R020-L0300-3** · PARTIALLY IMPLEMENTED · ResourceNode has region, material, remaining stock, renewable rate, extraction capacity, access/owner, discovery st… _(Stabilization evidence: mandate_sim/world/mineral_veins.py, mandate_sim/economy/quarry_sites.py, timber_yards.py and herb_gardens.py track local source reserve, quality, extraction and renewal. Unified access, ownership, depletion units and discovery state across all resource types remain incomplete.)_
- [ ] **R020-L0300-4** · PARTIALLY IMPLEMENTED · MaterialLot has actual quantity, grade/purity distribution, source node/batch, acquisition date, custodian and cond… _(Stabilization evidence: mandate_sim/economy/material_provenance.py material_source_outputs links new physical lots to an exact producer and year with conserved quantities and grade; market, freight and auction custody, annual decay and title events now recorded. Distribution of purity, full condition model and historical source reconstruction remain open.)_
- [ ] **R020-L0300-5** · NOT STARTED · Named, rare, unique or historically consequential items get identity.
- [ ] **R020-L0300-6** · NOT STARTED · A new mineral emerges via a valid long exposure/formation rule, not an arbitrary name or a guaranteed every-century…
- [ ] **R020-L0300-7** · NOT STARTED · Growth and mutation consume/transform available stock as law specifies.
- [ ] **R020-L0300-8** · PARTIALLY IMPLEMENTED · Prospectors detect deposits with uncertain quality and evidence, not hidden world queries. _(Stabilization evidence: mandate_sim/economy/quarry_sites.py quarry_prospecting_reports records estimated reserve, confidence and evidence separately from opened quarry; other resource prospecting still relies on automatic discovery.)_
- [ ] **R020-L0300-9** · PARTIALLY IMPLEMENTED · Depletion and local extraction affect carrying capacity, prices and movement. _(Stabilization evidence: mandate_sim/economy/material_provenance.py issues lots solely from actual producer output and quarry/mineral/timber extraction is reserve-bounded; market_clearing and freight_network use resulting physical stock. Full ecological carrying-capacity feedback across resources remains open.)_
- [x] **R020-L0300-10** · SOURCE IMPLEMENTED · Replenishment is explicit. _(Evidence: `mandate_sim/world/site_restoration.py` `site_restoration_projects`, `mandate_sim/economy/spirit_terraces.py` `qi_crop_terraces`, `mandate_sim/economy/herb_gardens.py`.)_
- [ ] **R020-L0300-11** · PARTIALLY IMPLEMENTED · Track resources by separate physical amount, monetary value and spiritual potential; cannot equate price with energ… _(Stabilization evidence: mandate_sim/economy/quarry_sites.py quarry_extraction_ledger separates usable blocks, waste, physical value and potential value; material source allocation and actual market payment are separate. General spirit potential measurement and other materials remain open.)_
- [ ] **R020-L0300-12** · NOT STARTED · Heavenly flames, divine waters, soul crystals and other supernatural resources use finite pools, natural source rul…
- [ ] **R020-L0300-13** · NOT STARTED · Ancient materials can be chemically/spiritually different due to actual past regimes.

## 021 — Shared profession and crafting engine

Candidate source: `mandate_sim/economy/production.py`, `mandate_sim/population/expertise.py`.

Database, scheduler/executor, dependencies and observer: unassessed per unit.

- [x] **R021-L0304-1** · SOURCE IMPLEMENTED · All disciplines share RecipeDefinition / immutable RecipeVersion: author, parent versions, known principles, requir… _(Evidence: `mandate_sim/cultivation/recipe_lineages.py` `alchemy_recipe_versions`, `mandate_sim/economy/production.py` `process_designs`, `mandate_sim/economy/profession_contracts.py` `profession_contracts`.)_
- [x] **R021-L0304-2** · SOURCE IMPLEMENTED · Jobs reserve inputs, time and equipment; process in stages, settle actual costs, produce output/byproduct or failur… _(Evidence: `mandate_sim/economy/crafting_engine.py` `craft_orders`, `mandate_sim/economy/material_holds.py` `work_material_holds`, `mandate_sim/runtime/work_settlement.py` `close()`.)_
- [ ] **R021-L0304-3** · NOT STARTED · A profession develops through study, apprenticeship, practice, experimentation and access to infrastructure.
- [ ] **R021-L0304-4** · NOT STARTED · Skill progression and intellectual lineage reuse cultivation research framework.
- [ ] **R021-L0304-5** · NOT STARTED · Distinguish blueprint (knowledge), actual instance (product), quality (execution), and claim/reputation.
- [x] **R021-L0304-6** · SOURCE IMPLEMENTED · No duplicate goods when copies of recipes proliferate. _(Evidence: `crafting_engine.py` atomically decrements `material_lots.remaining_qty` per order.)_
- [x] **R021-L0304-7** · SOURCE IMPLEMENTED · Never let LLM output executable recipe code or prescribe real chemical/medical procedures. _(Evidence: `recipe_science.py` uses fictional `REAGENTS`/`BINDERS` tables only; no LLM execution.)_
- [ ] **R021-L0306-1** · NOT STARTED · Discipline / Unique mechanics and integration
- [x] **R021-L0308-1** · SOURCE IMPLEMENTED · Alchemy / Fictional ingredient affinity/purity, workstation condition, refinement skill, energy/time, output qualit… _(Evidence: `mandate_sim/cultivation/alchemy.py` `alchemy_batches`, `mandate_sim/cultivation/recipe_science.py` `formula_experiments`, `mandate_sim/cultivation/pill_furnaces.py`.)_
- [x] **R021-L0309-1** · SOURCE IMPLEMENTED · Artifact refining / Materials, component designs, fictional inscriptions, compatibility, energy capacity, structura… _(Evidence: `mandate_sim/economy/artifact_refinement.py` `artifact_refinements`, `mandate_sim/economy/artifact_lifecycle.py` `tracked_artifacts`, `mandate_sim/cultivation/artifact_lineages.py`.)_
- [x] **R021-L0310-1** · SOURCE IMPLEMENTED · Formations / Node/edge layout on bounded site, alignment geometry tags, anchors, power source, maintenance, activat… _(Evidence: `mandate_sim/cultivation/formation_engineering.py` `formation_networks`, `mandate_sim/cultivation/formation_blueprints.py`, `mandate_sim/cultivation/formation_work.py`.)_
- [x] **R021-L0311-1** · SOURCE IMPLEMENTED · Talismans / Stored finite supernatural effect, material capacity, inscription quality, charge and expiry. Use consu… _(Evidence: `mandate_sim/cultivation/talisman_engineering.py` `engineered_talismans`, `mandate_sim/cultivation/talismans.py` `talisman_batches`, `mandate_sim/cultivation/talisman_work.py`.)_
- [x] **R021-L0312-1** · SOURCE IMPLEMENTED · Spiritual farming / Crop species, soil/water/Qi demand, seasonal growth, age, domestication, harvest and seed stock… _(Evidence: `mandate_sim/economy/spirit_agriculture.py` `spirit_terraces`, `mandate_sim/economy/spirit_terraces.py` `qi_crop_terraces`, `mandate_sim/economy/herb_gardens.py`.)_
- [x] **R021-L0313-1** · SOURCE IMPLEMENTED · Beast taming / Consent/bond rules where intelligent, affinity, care and habitat, learned contract, mutual benefits … _(Evidence: `mandate_sim/cultivation/husbandry_contracts.py` `husbandry_assignments`, `mandate_sim/cultivation/beast_bonds.py`, `mandate_sim/cultivation/symbiosis.py`.)_
- [x] **R021-L0314-1** · SOURCE IMPLEMENTED · Spiritual medicine / Fictional diagnosis from observations, treatment plans, remedy stock, recovery intervals and a… _(Evidence: `mandate_sim/cultivation/clinical_triage.py` `clinical_triage_records`, `mandate_sim/cultivation/medicine_research.py`, `mandate_sim/cultivation/sect_infirmaries.py`.)_
- [x] **R021-L0315-1** · SOURCE IMPLEMENTED · Divination / Scoped uncertain evidence from permitted supernatural laws, costs, false positives and calibration. Ca… _(Evidence: `mandate_sim/world/instrument_registry.py` `observatory_instrument_registry`, `mandate_sim/world/forecast_calibration.py`.)_
- [x] **R021-L0316-1** · SOURCE IMPLEMENTED · Scripture translation / Source language/script, completeness, dictionaries, translation skill, validation via pract… _(Evidence: `mandate_sim/institutions/scripture_editions.py` `scripture_editions`, `mandate_sim/cultivation/scripture_translation.py`, `mandate_sim/institutions/written_languages.py`.)_
- [ ] **R021-L0317-1** · NOT STARTED · Spiritual architecture / Buildings/workstations with materials, labor, terrain, power and maintenance; long-term pr…
- [ ] **R021-L0318-1** · NOT STARTED · Metallurgy / craftsmanship / Abstract processing templates, ore/material inputs, energy, output/byproducts, durabil…
- [x] **R021-L0319-1** · SOURCE IMPLEMENTED · Construct refinement / Artificial spiritual entities/objects with origin, required materials, power source and allo… _(Evidence: `mandate_sim/cultivation/construct_engineering.py` `engineered_constructs`, `mandate_sim/cultivation/puppets.py` `spiritual_puppets`, `mandate_sim/economy/construct_components.py`.)_
- [x] **R021-L0321-1** · SOURCE IMPLEMENTED · Professional grades are demonstrated competency and known methods, not simply cultivation realm. _(Evidence: `artisan_apprentices.py` `skill`, `crafting_engine.py` factorized quality evaluation.)_
- [ ] **R021-L0321-2** · NOT STARTED · Rare advanced experts require apprenticeships, research, equipment and practice; guilds can restrict access, but in…
- [ ] **R021-L0321-3** · NOT STARTED · A teacher can die before transferring a method; knowledge may vanish.
- [ ] **R021-L0321-4** · NOT STARTED · Schools maintain repositories, accreditation and competing traditions.
- [ ] **R021-L0321-5** · NOT STARTED · Group research divides actual project work and shares results according to access rules; each contributor credited.
- [ ] **R021-L0321-6** · NOT STARTED · Shared knowledge pools reduce storage through references, not fictional universal knowledge.

## 022 — Artifact lifecycle and supernatural infrastructure

Candidate source: `mandate_sim/cultivation/artifacts.py`, `mandate_sim/economy/services.py`.

Database, scheduler/executor, dependencies and observer: unassessed per unit.

- [ ] **R022-L0325-1** · NOT STARTED · Artifact instance fields: ID, blueprint version, creator(s), origin site/tick, material lot lineage, owner/custodia…
- [ ] **R022-L0325-2** · NOT STARTED · Ordinary equipment can be aggregated by type/condition; named masterworks and items in significant events retain ID…
- [x] **R022-L0325-3** · SOURCE IMPLEMENTED · Ownership transfer is atomic, time-stamped and single custodian; a sword can be owned by one person but carried by … _(Evidence: `mandate_sim/economy/object_custody.py` `object_custody_history`, `mandate_sim/economy/custody_vaults.py` `custody_vaults`, `mandate_sim/economy/artifact_lifecycle.py`.)_
- [x] **R022-L0325-4** · SOURCE IMPLEMENTED · Refinement consumes real inputs and may fail or permanently damage object. _(Evidence: `mandate_sim/economy/artifact_refinement.py` `artifact_refinements`, `mandate_sim/economy/artifact_lifecycle.py`.)_
- [x] **R022-L0325-5** · SOURCE IMPLEMENTED · Repairs preserve identity; fusion or replacement creates new object with parent material/artifact references and de… _(Evidence: `mandate_sim/economy/artifact_lifecycle.py` increments `repairs_total` and logs `'repaired'` event on existing `tracked_artifacts.id`.)_
- [ ] **R022-L0325-6** · NOT STARTED · No original and duplicate both remain unless an actual copy process produces two.
- [ ] **R022-L0325-7** · NOT STARTED · Artifact grade uses demonstrated properties, not name.
- [ ] **R022-L0327-1** · NOT STARTED · Awakening optional: accumulated lawful nourishment, age, compatible imprint/evidence and rare rule threshold trigge…
- [ ] **R022-L0327-2** · NOT STARTED · A new spirit entity has own mind schema and identity linked to artifact, not a retroactive claim that object had fu…
- [ ] **R022-L0327-3** · NOT STARTED · It can remember only actual imprints stored in the artifact under law.
- [ ] **R022-L0327-4** · NOT STARTED · Loyalty, restrictions and abilities depend on observed owners/experience.
- [ ] **R022-L0327-5** · NOT STARTED · It cannot access every past owner's private memories unless specific fictional rule.
- [ ] **R022-L0327-6** · NOT STARTED · Unbinding, damage, spirit death, transfer and incarnation have explicit events.
- [ ] **R022-L0327-7** · NOT STARTED · Bound effects consume energy/maintenance.
- [x] **R022-L0327-8** · SOURCE IMPLEMENTED · A treasure can become dormant, lost, rediscovered, repaired or destroyed. _(Evidence: `tracked_artifacts.status` supports `'intact'|'worn'|'cracked'|'relic'|'destroyed'` with lifecycle event log.)_
- [ ] **R022-L0327-9** · NOT STARTED · Example acceptance: original mundane sword survives 5,000 years through actual upkeep; ownership, damage and refine…
- [x] **R022-L0329-1** · SOURCE IMPLEMENTED · Formation infrastructure: registered nodes/anchors, site footprint, supply, owner/maintenance obligations, state PL… _(Evidence: `mandate_sim/cultivation/formation_engineering.py` `formation_networks` + `formation_fault_events`.)_
- [ ] **R022-L0329-2** · NOT STARTED · Construction requires site permission, materials, labor and known design.
- [ ] **R022-L0329-3** · NOT STARTED · Maintain finite power; region Qi allocation and transport losses use ledger.
- [ ] **R022-L0329-4** · NOT STARTED · If source changes, settle old effect then update dependencies.
- [ ] **R022-L0329-5** · NOT STARTED · Protected zones and travel gates are abstract game effects.
- [ ] **R022-L0329-6** · NOT STARTED · Depletion/repair can change region capabilities.
- [ ] **R022-L0329-7** · NOT STARTED · Shared infrastructure cannot be simultaneously counted as full benefit for unlimited consumers.
- [ ] **R022-L0329-8** · NOT STARTED · High-rank projects can span centuries with actual successors, budgets and milestones.

## 023 — Spiritual ecology, species, beasts and environmental change

Candidate source: `mandate_sim/cultivation/fauna.py`, `mandate_sim/world/restoration.py`.

Database, scheduler/executor, dependencies and observer: unassessed per unit.

- [ ] **R023-L0333-1** · NOT STARTED · Source unit in section 23
- [ ] **R023-L0333-2** · NOT STARTED · Source unit in section 23
- [ ] **R023-L0333-3** · NOT STARTED · Source unit in section 23
- [ ] **R023-L0333-4** · NOT STARTED · Source unit in section 23
- [ ] **R023-L0333-5** · NOT STARTED · Source unit in section 23
- [ ] **R023-L0333-6** · NOT STARTED · Source unit in section 23
- [ ] **R023-L0335-1** · NOT STARTED · Source unit in section 23
- [ ] **R023-L0335-2** · NOT STARTED · Source unit in section 23
- [ ] **R023-L0335-3** · NOT STARTED · Source unit in section 23
- [ ] **R023-L0335-4** · NOT STARTED · Source unit in section 23
- [ ] **R023-L0335-5** · NOT STARTED · Source unit in section 23
- [ ] **R023-L0335-6** · NOT STARTED · Source unit in section 23
- [ ] **R023-L0335-7** · NOT STARTED · Source unit in section 23
- [ ] **R023-L0335-8** · NOT STARTED · Source unit in section 23
- [ ] **R023-L0335-9** · NOT STARTED · Source unit in section 23
- [ ] **R023-L0335-10** · NOT STARTED · Source unit in section 23
- [ ] **R023-L0335-11** · NOT STARTED · Source unit in section 23
- [ ] **R023-L0335-12** · NOT STARTED · Source unit in section 23
- [ ] **R023-L0335-13** · NOT STARTED · Source unit in section 23
- [ ] **R023-L0335-14** · NOT STARTED · Source unit in section 23
- [ ] **R023-L0335-15** · NOT STARTED · Source unit in section 23

## 024 — Ruins, secret domains and archaeology

Candidate source: `mandate_sim/cultivation/ruins.py`, `mandate_sim/cultivation/archaeology.py`.

Database, scheduler/executor, dependencies and observer: unassessed per unit.

- [x] **R024-L0339-1** · SOURCE IMPLEMENTED · Site identity survives changes of use; RuinStratum records actual previous buildings, inhabitants/institution, dest… — Evidence: `mandate_sim/world/ruin_strata.py` (`ruin_strata`) links monotonic `layer_depth` layers to `excavation_sites` with `prior_use`, `destruction_cause`, and `excavation_status`.
- [ ] **R024-L0339-2** · NOT STARTED · Abandoned sect does not spawn random treasures; inventory transfers to survivors, looters, remains or destruction w…
- [ ] **R024-L0339-3** · NOT STARTED · Cave mansions originate from actual residences or initial world-generation site tagged prehistory unknown.
- [ ] **R024-L0339-4** · NOT STARTED · Tomb/inheritance conditions are creator-defined validated contracts, restrictions and stored resources.
- [ ] **R024-L0339-5** · NOT STARTED · Ancient guardians use real constructs/spirits and remaining power.
- [x] **R024-L0339-6** · SOURCE IMPLEMENTED · Excavation uses exploration, survey, access permission, time, equipment and relevant skill; discoveries expose actu… _(Evidence: `mandate_sim/cultivation/archaeology_layers.py` stratified `excavation_sites`/`excavation_finds` seeded from `convergence_leads`.)_
- [ ] **R024-L0339-7** · NOT STARTED · Sites degrade on scheduled intervals depending material/climate/Qi.
- [x] **R024-L0339-8** · SOURCE IMPLEMENTED · Layering allows later settlement over old ruins; no retroactive insertion. — Evidence: `mandate_sim/world/ruin_strata.py` enforces `UNIQUE(site,layer_depth)` with `layer_depth>=1` and appends progress via `excavation_status` transitions without altering deeper strata.
- [ ] **R024-L0339-9** · NOT STARTED · Secret domains have gate schedule, entry requirements, capacity, time ratio and resource stocks; occupants and item…
- [ ] **R024-L0339-10** · NOT STARTED · Closed gate is inaccessible except valid alternate known entry.
- [ ] **R024-L0339-11** · NOT STARTED · Archaeology combines evidence, translations and hypotheses; official observer truth remains separate from incomplet…
- [ ] **R024-L0339-12** · NOT STARTED · Map, artifact and manuscript discoveries may be significant enough to change cultivation research and local economy…

## 025 — Organizations, clans and mega-sects

Candidate source: `mandate_sim/institutions/sects.py`, `mandate_sim/institutions/clans.py`.

Database, scheduler/executor, dependencies and observer: unassessed per unit.

- [ ] **R025-L0345-1** · NOT STARTED · Generic Organization fields: identity, founding event, type (household lineage, clan, sect, guild, academy, temple,…
- [x] **R025-L0345-2** · SOURCE IMPLEMENTED · A clan is a social institution anchored in lineage, not identical to biological graph; membership may be adopted or… _(Evidence: `mandate_sim/institutions/clans.py` `clan_treasuries`/`clan_branches`, `mandate_sim/institutions/dynasties.py` `clan_pedigrees`.)_
- [x] **R025-L0345-3** · SOURCE IMPLEMENTED · A sect is a teaching/economic/political institution; membership does not grant every scripture or resource. _(Evidence: `mandate_sim/institutions/sects.py` `sect_charters`/`sect_responsibilities`, `mandate_sim/institutions/sect_vaults.py`.)_
- [ ] **R025-L0345-4** · NOT STARTED · Nested units use parent constraints; overlapping memberships allowed by charter.
- [ ] **R025-L0345-5** · NOT STARTED · Titles/office and realm are different.
- [ ] **R025-L0345-6** · PARTIALLY IMPLEMENTED · Charter changes are events with voting/authority rules. — Evidence: `mandate_sim/institutions/institution_charters.py` `charter_amendments` records monotonic versioned changes to `dues_rate_pct` and `access_policy` with reason; council quorum voting pending.
- [ ] **R025-L0345-7** · PARTIALLY IMPLEMENTED · Founding requires actual people, site/resources, agreed purpose and minimum charter conditions; dissolution settles… — Evidence: `mandate_sim/institutions/institutional_dissolution.py` (`dissolution_settlements`) idempotently archives `institution_charters`, closes open `branch_schisms`, and expires active `treaty_instruments` on dissolution.
- [x] **R025-L0345-8** · SOURCE IMPLEMENTED · Succession selects eligible candidates through charter (inheritance, election, appointment, seniority, challenge mo… _(Evidence: `mandate_sim/institutions/sect_councils.py` `sect_offices`/`sect_leadership_ballots`, `mandate_sim/institutions/org_governance.py` `org_governance_snapshots`.)_
- [ ] **R025-L0345-9** · NOT STARTED · Factions hold their own members, goals, delegated budgets and archives.
- [ ] **R025-L0345-10** · NOT STARTED · Institution intelligence uses aggregate needs, actual leadership decisions and documented archives, not omniscient …
- [ ] **R025-L0345-11** · PARTIALLY IMPLEMENTED · Internal disagreements can produce reform, secession, rival branch or collapse; allocate treasury/property and memb… — Evidence: `mandate_sim/institutions/institution_charters.py` `branch_schisms` tracks `member_share_pct` and `asset_share_pct` during open schisms, wired into `org_governance._institution_score()`; physical asset transfer pending.
- [ ] **R025-L0345-12** · NOT STARTED · Institution history records founders, all leaders, charters, branch ancestry, wars/treaties, doctrines, teaching li…
- [ ] **R025-L0347-1** · NOT STARTED · Mega-sect suggested default hierarchy: servants/workers, outer, inner, core, true/legacy disciples, instructors, ha…
- [x] **R025-L0347-2** · SOURCE IMPLEMENTED · Rank eligibility based on charter-defined mastery/knowledge, realm, examination, contribution, sponsorship and avai… — Evidence: `mandate_sim/cultivation/sect_examinations.py` (`sect_rank_exams`) evaluates `realm`, `comprehension`, and `contribution_accounts.balance` per `(organization, person)` before awarding `promoted`/`deferred`/`failed`.
- [ ] **R025-L0347-3** · NOT STARTED · Not every sect uses this hierarchy.
- [ ] **R025-L0347-4** · NOT STARTED · At >~1,000 members consider halls; >~10,000 use branches/peaks for delegated decisions; configurable thresholds, no…
- [ ] **R025-L0347-5** · NOT STARTED · Hall types scripture, alchemy, refining, formations, agriculture, missions, administration, education, law, treasur…
- [ ] **R025-L0347-6** · NOT STARTED · Membership progression requires actual available position and documented outcome.
- [x] **R025-L0347-7** · SOURCE IMPLEMENTED · Tournaments/trials scheduled with participant pools, eligibility, venue, costs, scoring rules and real outcomes; lo… _(Evidence: `mandate_sim/institutions/tournaments.py` `tournaments`/`tournament_entries`.)_
- [ ] **R025-L0347-8** · NOT STARTED · Recruitment campaigns choose actual settlements/routes, child age eligibility and screening capacity.
- [ ] **R025-L0347-9** · NOT STARTED · Root screening produces observations, not omniscient truth.
- [ ] **R025-L0347-10** · NOT STARTED · Offer decisions involve household, consent rules, opportunity and costs; no forced predetermined talent acquisition…
- [ ] **R025-L0347-11** · NOT STARTED · Talented individual can remain independent.
- [ ] **R025-L0347-12** · NOT STARTED · Scholarships, patronage, nepotism, favoritism, reputation and policy shape opportunities but no automatic class des…
- [x] **R025-L0349-1** · SOURCE IMPLEMENTED · Sect contribution points are internal liabilities/reward credits, not infinite goods. _(Evidence: `mandate_sim/cultivation/sect_contributions.py` `contribution_accounts`/`contribution_ledger` with `CHECK(balance<=earned_total)`.)_
- [x] **R025-L0349-2** · SOURCE IMPLEMENTED · Issuance tied to completed work or charter-approved grants; ledger records issue/redemption/expiry, budget and purc… _(Evidence: `sect_contributions.py` `_issue_duties()`/`_process_redemptions()` with SHA-256 `entry_digest`.)_
- [x] **R025-L0349-3** · SOURCE IMPLEMENTED · Redemption requires actual inventory and available teaching/library capacity. _(Evidence: `sect_contributions.py` `_attempt_redemption()` atomically decrements live `material_lots.remaining_qty`.)_
- [x] **R025-L0349-4** · SOURCE IMPLEMENTED · If stock unavailable, reject or offer waiting queue; point balance alone cannot conjure pill. _(Evidence: `sect_contributions.py` records `'waitlisted'` with `points_spent=0` when no stock exists.)_
- [ ] **R025-L0349-5** · NOT STARTED · Tradable only if charter permits.
- [ ] **R025-L0349-6** · NOT STARTED · Hall budgets allocated from treasury and actual revenues; nested subaccounts reconcile.
- [ ] **R025-L0349-7** · NOT STARTED · Disciples allocate time across cultivation, duties, study, family and rest.
- [ ] **R025-L0349-8** · NOT STARTED · Outer disciple cutoff may lead to reassignment, departure or alternate path based on culture/charter; not universal…
- [ ] **R025-L0349-9** · NOT STARTED · Sect farms, workshops, merchant links, vassals and donations supply economy.
- [ ] **R025-L0349-10** · NOT STARTED · Large institutions can suffer debt, shortage, corruption, ideological stagnation and factional disputes; all materi…
- [ ] **R025-L0349-11** · NOT STARTED · Succession passes legitimate access to archives and offices; deceased leader retains biography.
- [ ] **R025-L0349-12** · NOT STARTED · Contribution records, internal exams, mentors, promotion and expulsion events become historical statistics.

## 026 — Political geography, mortal states and immortal relations

Candidate source: `mandate_sim/institutions/governance.py`, `mandate_sim/institutions/federations.py`.

Database, scheduler/executor, dependencies and observer: unassessed per unit.

- [ ] **R026-L0353-1** · NOT STARTED · Settlement hierarchy hamlet/village/town/city/metropolis with population, land, infrastructure, markets, governance…
- [ ] **R026-L0353-2** · NOT STARTED · States have jurisdiction polygons/region assignments, government type, leadership, treasury, laws, civil services, …
- [x] **R026-L0353-3** · SOURCE IMPLEMENTED · A settlement can have mortal jurisdiction and spiritual protection contract simultaneously. _(Evidence: `mandate_sim/institutions/territorial_charters.py` `territorial_charters`, `mandate_sim/institutions/governance.py` `councils`/`regional_relations`.)_
- [ ] **R026-L0353-4** · NOT STARTED · Sovereignty changes via treaties, political succession, secession or abstract conflict outcomes recorded.
- [ ] **R026-L0353-5** · NOT STARTED · Governments may be monarchy, republic, council, empire, vassal or culture-specific; charter defines lawmaking and s…
- [ ] **R026-L0353-6** · NOT STARTED · Dynastic genealogy derived from actual families.
- [x] **R026-L0353-7** · SOURCE IMPLEMENTED · Bureaucracy allocates budgets and offices; public work and taxation require real resources. — Evidence: `mandate_sim/society/public_budgets.py` (`public_budget_allocations`) debits `settlement_economy.treasury` across `infrastructure`/`defense`/`granary`/`academy`/`medicine` and feeds `failure_propagation.py` (`'PUBLIC_SERVICE_DEFUND'`) and `org_governance.py`.
- [ ] **R026-L0353-8** · NOT STARTED · Law applies to parties by region, status, citizenship and contract; immortal jurisdiction immunity is optional trea…
- [x] **R026-L0353-9** · SOURCE IMPLEMENTED · Disputes resolve through recognized tribunal/organization; outcomes affect reputation, obligations and resources. _(Evidence: `mandate_sim/institutions/tribunal_records.py` `tribunal_benches`/`tribunal_rulings`, `mandate_sim/institutions/appeals.py`, `mandate_sim/institutions/case_law.py`.)_
- [ ] **R026-L0353-10** · PARTIALLY IMPLEMENTED · Protection agreements specify tribute, service scope, rights, term, breach and remedies. — Evidence: `mandate_sim/institutions/treaty_enforcement.py` `treaty_instruments` records `treaty_kind`, `annual_tribute`, `expires_year`, `breaches_count`, and `treaty_compliance_logs`; detailed remedies deferred.
- [ ] **R026-L0353-11** · NOT STARTED · Mortal populations supply labor, food, infrastructure, scholars and actual potential recruits, not abstract backgro…
- [ ] **R026-L0353-12** · NOT STARTED · Cultivators depend on mortal society in varying degrees.
- [ ] **R026-L0353-13** · NOT STARTED · Famine or migration reduces later recruitment through real cohort ages and births, not instant magical effect.
- [x] **R026-L0355-1** · SOURCE IMPLEMENTED · Diplomacy uses treaties, messages, knowledge constraints and institutional preferences. _(Evidence: `mandate_sim/institutions/diplomacy_ledger.py` `diplomatic_relations`/`envoy_sessions`, `mandate_sim/institutions/envoys.py` `diplomatic_missions`, `mandate_sim/institutions/sect_alliances.py`.)_
- [x] **R026-L0355-2** · SOURCE IMPLEMENTED · Offer, counteroffer, acceptance and ratification are separate events; terms bounded by authority, budget and abilit… — Evidence: `mandate_sim/society/diplomatic_envoys.py` (`diplomatic_offers`: `offer`/`counteroffer`/`accepted`/`rejected`/`expired`, tribute capped by treasury solvency) separate from ratified `mandate_sim/institutions/treaty_enforcement.py`.
- [x] **R026-L0355-3** · SOURCE IMPLEMENTED · Multi-party agreements require actual consent and may expire or be breached. — Evidence: `mandate_sim/institutions/treaty_enforcement.py` `treaty_instruments` + `_enforce_active_treaties()` marks `expired` and `breached` on missed tribute, wired into `org_governance._institution_score()`.
- [ ] **R026-L0355-4** · NOT STARTED · Reputation and perceived deterrence depend on known capabilities and past outcomes, not hidden true stats.
- [ ] **R026-L0355-5** · NOT STARTED · War/large conflict abstractly represents fictional units, objectives, commitments, supply and negotiated outcomes; …
- [ ] **R026-L0355-6** · NOT STARTED · Avoid detailed real-world tactical procedures.
- [ ] **R026-L0355-7** · NOT STARTED · Resolve conflicting territorial claims at actual events and track costs, displacement and environmental effects.
- [ ] **R026-L0355-8** · NOT STARTED · Peace, alliance, neutral trade, reform and peaceful coexistence should be as viable as antagonism; no forced global…

## 027 — Economy, markets, currencies and logistics

Candidate source: `mandate_sim/economy/markets.py`, `mandate_sim/economy/roads.py`.

Database, scheduler/executor, dependencies and observer: unassessed per unit.

- [ ] **R027-L0359-1** · PARTIALLY IMPLEMENTED · Use stock-flow accounting. _(Stabilization evidence: mandate_sim/economy/material_provenance.py exact producer allocations, market/freight custody, household and loan cash accounting provide real stock-flow paths. Other aggregate production and specialist ledgers still require reconciliation.)_
- [ ] **R027-L0359-2** · NOT STARTED · Goods: food/water, ordinary materials, tools, labor time, spirit materials, Qi-bearing consumables, manuscripts, eq…
- [ ] **R027-L0359-3** · PARTIALLY IMPLEMENTED · Each good has unit/lot rules, decay, storage and substitute tags. _(Stabilization evidence: mandate_sim/economy/material_provenance.py annual physical storage decay across free, reserved and private title with ledger receipts; freight loss is tracked separately. Full good catalog, substitute tags, warehouse capacity and medicine decay remain incomplete.)_
- [ ] **R027-L0359-4** · PARTIALLY IMPLEMENTED · ProductionRecipe consumes inputs + labor + capacity + time and produces actual output/byproduct; farming depends on… _(Stabilization evidence: mandate_sim/economy/material_provenance.py material_source_outputs links six producer types to actual output rather than independent random creation. Full input/labor/capacity reservation for these legacy producers and all recipes is still incomplete.)_
- [x] **R027-L0359-5** · SOURCE IMPLEMENTED · Work hours cannot double-book NPCs. _(Evidence: `mandate_sim/runtime/tasks.py` `occupied_work_slot` unique index, `mandate_sim/economy/labor_capacity.py` `economic_labor_periods`.)_
- [x] **R027-L0359-6** · SOURCE IMPLEMENTED · Consumption removes actual goods; shortages reduce health/productivity and change choices. _(Evidence: `crafting_engine.py` atomic `material_lots` decrement, `market_clearing.py` scarcity pricing, `household_ledgers.py` upkeep surcharge, `seclusion_scheduler.py` distress block.)_
- [x] **R027-L0359-7** · SOURCE IMPLEMENTED · Local markets use order book or bounded periodic clearing initially. _(Stabilization evidence: mandate_sim/economy/market_clearing.py _place_order, _clear_orders, _expire_orders and World.step supply periodic clearing and actual escrow.)_
- [ ] **R027-L0359-8** · PARTIALLY IMPLEMENTED · Buy/sell orders have owner, quantity, limit price, expiry, reservation and delivery terms. _(Stabilization evidence: mandate_sim/economy/market_clearing.py settlement orders record quantity, price, expiry, cash and lot holds; market_delivery_contracts bind exact freight manifests and settle delivery-dependent payment and loss refund. Individual ownership/order intent and negotiable delivery terms remain open.)_
- [ ] **R027-L0359-9** · PARTIALLY IMPLEMENTED · Match deterministic best price/time/fair tie; transfer goods and currency atomically. _(Stabilization evidence: mandate_sim/economy/market_clearing.py deterministic price/time matching, atomic freight dispatch escrow and actual arrival payment are integrated; general fair tie/actor intent and more trading mechanisms remain open.)_
- [x] **R027-L0359-10** · SOURCE IMPLEMENTED · Unfilled order expires/releases escrow. — Evidence: `mandate_sim/economy/guild_escrow.py` `trade_escrow_orders` + `_settle_orders()` expires past `expires_year` and refunds locked escrow back to `household_budgets.savings`. _(Stabilization evidence: Market_clearing._expire_orders releases cash and exclusive lot holds; guild_escrow refunds unfilled buyer cash.)_
- [ ] **R027-L0359-11** · NOT STARTED · Initial price signal P_target = clamp(P_base*(target_stock/max(stock,epsilon))^gamma, min,max) is a quote heuristic…
- [ ] **R027-L0359-12** · NOT STARTED · Use integer currency subunits, explicit rounding policy.
- [ ] **R027-L0359-13** · NOT STARTED · Smooth adjustment over periods; avoid division by zero, runaway price or forced liquidity.
- [ ] **R027-L0359-14** · NOT STARTED · If no currency available, barter only with valid accepted exchange.
- [ ] **R027-L0359-15** · NOT STARTED · Regional price differs by stock, demand, transport and information.
- [ ] **R027-L0359-16** · NOT STARTED · NPCs see quotes they actually observe, possibly delayed.
- [ ] **R027-L0361-1** · PARTIALLY IMPLEMENTED · Currencies: issuer, unit, creation rules (mint, mining, authorized credit), circulating/reserved supply, acceptance… _(Stabilization evidence: Currency_reform denominations, accounts and journal; tested reserve/release transfers. Legacy treasury, household and endowment balances not unified.)_
- [ ] **R027-L0361-2** · NOT STARTED · Spirit stones are physical goods and optional medium of exchange; consuming them for cultivation removes stone/ener…
- [ ] **R027-L0361-3** · PARTIALLY IMPLEMENTED · Monetary ledger debits/credits sum zero except registered issuance/burn. _(Stabilization evidence: Currency_reform transfers conserve same denomination; municipal market and loan transfers conserve local cash. Global issuance, payroll and legacy sinks not reconciled.)_
- [ ] **R027-L0361-4** · PARTIALLY IMPLEMENTED · Bank deposits, loan principal and interest are separate accounts/claims; credit creates debt and corresponding asse… — Evidence: `mandate_sim/economy/loan_ledger.py` (`loan_contracts`, `loan_payments`) tracks `principal`, `interest_bps` accrued interest, `balance_due`, and `paid_total` separately against `settlement_economy.treasury` and `household_budgets.savings`. _(Stabilization evidence: Loan_ledger new loan_disbursements prove actual principal debit and budget credit; contracts/payments distinct. Deposit and bank asset accounts remain open.)_
- [ ] **R027-L0361-5** · PARTIALLY IMPLEMENTED · Loans require terms, maturity, collateral if any, risk policy and actual settlement. — Evidence: `mandate_sim/economy/loan_ledger.py` enforces `issued_year`, `maturity_year`, `principal`, `interest_bps`, repayment allocation, default, and deceased write-off settlement. _(Stabilization evidence: Loan_ledger stores terms, rate, maturity and actual disbursement; full risk/collateral policy missing.)_
- [ ] **R027-L0361-6** · PARTIALLY IMPLEMENTED · Interest accrues across elapsed time with bounded contract; payments and default events; bankruptcy resolves claims… _(Stabilization evidence: mandate_sim/economy/loan_ledger.py records interest, payments and defaults; settle_deceased_loans collects actual combined estate balances before wills/probate and closes unpaid residuals. Bankruptcy waterfall, secured claims and partial-year accounting remain open.)_
- [ ] **R027-L0361-7** · PARTIALLY IMPLEMENTED · Taxes, tribute, rent, wages, maintenance, grants and inheritance all transactions with actual counterparties. _(Stabilization evidence: mandate_sim/economy/person_cash.py and loan_ledger.py, population/estate_settlement.py, cultivation/legacy_wills.py route actual accounts and senior deceased claims; restoration payments and freight market clearing have real counterparties. Legacy production/tax/grant pathways remain incomplete.)_
- [ ] **R027-L0361-8** · NOT STARTED · Economic statistics: goods supply/consumption, transaction volume, median price, price index fixed basket, wealth/i…
- [ ] **R027-L0361-9** · NOT STARTED · No conclusion about welfare from nominal wealth alone.
- [ ] **R027-L0363-1** · PARTIALLY IMPLEMENTED · Trade logistics: orders for transport reserve load, custodian changes to carrier/escrow, departure schedules route … _(Stabilization evidence: Freight_network manifests/holds preserve custody, arrival and repeat dispatch; multihop capacity and market delivery remain open.)_
- [ ] **R027-L0363-2** · NOT STARTED · Delivery requires actual arrival and valid recipient; loss/disruption records where goods ended or destruction, not…
- [ ] **R027-L0363-3** · NOT STARTED · Merchants assess observed price gaps and expected transport costs; routes develop through profitable repeated movem…
- [ ] **R027-L0363-4** · NOT STARTED · Communication and maps affect market knowledge.
- [x] **R027-L0363-5** · SOURCE IMPLEMENTED · Migration transports actual people with household/possessions and changes resident counts; refugee waves arise from… _(Evidence: `mandate_sim/population/kin_migrations.py` reacts to `drought_logs`/`river_flood_events`, `mandate_sim/population/mobility.py`.)_
- [ ] **R027-L0363-6** · PARTIALLY IMPLEMENTED · Auctions use actual owner goods, appraisal uncertainty, registered lots, bids with escrow, reserve price, determini… _(Stabilization evidence: mandate_sim/economy/auction_clearing.py funded bid escrow, exact physical listing quantity, title succession, private resale to actual buyer, seller account credit and spoilage rejection; artifact private title and broader return rules remain open.)_
- [ ] **R027-L0363-7** · NOT STARTED · Historical auction listings, competition results and public rankings are based on observed information, can misgrad…
- [ ] **R027-L0363-8** · NOT STARTED · Observer ranking based on true metric is separate and label precise (realm, demonstrated mastery, wealth, age, reco…

## 028 — Culture, law, religion, language and ordinary technology

Candidate source: `mandate_sim/society/rituals.py`, `mandate_sim/institutions/written_languages.py`.

Database, scheduler/executor, dependencies and observer: unassessed per unit.

- [ ] **R028-L0367-1** · NOT STARTED · Culture profile: language/script, names, lifecycle customs, inheritance, marriage norms, education, food/clothing, …
- [ ] **R028-L0367-2** · NOT STARTED · Culture not a fixed biological trait; migration, family, education and institutions transmit variants.
- [ ] **R028-L0367-3** · NOT STARTED · Culture changes by actual adoption/reform and contact; avoid universal deterministic stereotypes.
- [ ] **R028-L0367-4** · NOT STARTED · Public vs private values may diverge due to fear, conformity, loyalty or genuine agreement.
- [ ] **R028-L0367-5** · NOT STARTED · Record distinct evidence; preference cascades depend on actual observed signals and thresholds.
- [x] **R028-L0367-6** · SOURCE IMPLEMENTED · Religion/myth has founders, doctrine, scripture, rituals, institutions, adherents, schisms, regions and historical … — Evidence: `mandate_sim/society/religion_doctrines.py` (`religious_movements`, `religious_schisms`) tracks founder, doctrine, origin site, adherents, schism disputes, and lifecycle status.
- [ ] **R028-L0367-7** · NOT STARTED · Veneration can arise from significant event and perceived meaning.
- [x] **R028-L0367-8** · SOURCE IMPLEMENTED · Oral traditions mutate with transmission but authoritative event remains. _(Evidence: `mandate_sim/society/local_legends.py` tracks `fidelity` drift vs `retellings`; `mandate_sim/society/oral_history.py`.)_
- [x] **R028-L0367-9** · SOURCE IMPLEMENTED · Belief alone has no supernatural effect unless faith law enabled. — Evidence: `mandate_sim/society/religion_doctrines.py` `_step_movements()` holds `faith_power=0` unless `rules.get(db, 'faith-law-enabled')` (default `0`) is explicitly enabled.
- [ ] **R028-L0367-10** · NOT STARTED · Sacred sites and artifacts have physical and historical presence.
- [x] **R028-L0367-11** · SOURCE IMPLEMENTED · Pilgrimage takes time, routes and resources. _(Evidence: `mandate_sim/cultivation/pilgrimages.py` `study_journeys`/`journey_milestones`.)_
- [ ] **R028-L0367-12** · NOT STARTED · Religions can coexist, merge, fade or revive, no guaranteed historical trajectory.
- [x] **R028-L0369-1** · SOURCE IMPLEMENTED · Language/script objects have lineage, vocabulary/notation references, geographic adoption and compatibility/transla… _(Evidence: `mandate_sim/society/dialect_shifts.py`, `mandate_sim/cultivation/scripture_translation.py`, `mandate_sim/institutions/written_languages.py`.)_
- [ ] **R028-L0369-2** · NOT STARTED · Initial simplification: language similarity matrix with drift and documented contact, bounded vocabulary tags for t…
- [ ] **R028-L0369-3** · NOT STARTED · Communication through oral, writing, messengers, printing, supernatural channels with actual access, latency, range…
- [ ] **R028-L0369-4** · NOT STARTED · Messages preserve claim provenance; delivery only to reachable recipients.
- [ ] **R028-L0369-5** · NOT STARTED · Printing requires discovered method and resources; distribution changes learning opportunities, not automatic all-p…
- [ ] **R028-L0369-6** · NOT STARTED · Historical records include journals, official chronicles, genealogies, monuments, correspondence, artifacts and arc…
- [ ] **R028-L0369-7** · NOT STARTED · Each has author perspective and access.
- [ ] **R028-L0369-8** · NOT STARTED · Observer truth and in-world accounts may differ; no fake citation from LLM summaries.
- [ ] **R028-L0371-1** · NOT STARTED · Mortal science/technology uses same discovery graph but non-spiritual domain rules (abstract agriculture, construct…
- [x] **R028-L0371-2** · SOURCE IMPLEMENTED · No real hazardous implementation instructions. _(Evidence: abstract fictional resources/trades in `kiln_works.py`, `dye_works.py`, `recipe_science.py`.)_
- [x] **R028-L0371-3** · SOURCE IMPLEMENTED · Each technology requires knowledge, materials, trained workers, equipment, and social uptake; invention does not in… _(Evidence: `mandate_sim/society/tech_adoption.py` `tech_adoptions`/`_prereq_bonus()`.)_
- [ ] **R028-L0371-4** · NOT STARTED · Technology era is derived from accessible technologies and institutions, not universal date.
- [ ] **R028-L0371-5** · NOT STARTED · World configuration may constrain technological style (traditional, hybrid spiritual engineering, unrestricted fict…
- [x] **R028-L0371-6** · SOURCE IMPLEMENTED · Infrastructure: residence, roads/bridges, port, market, granary, school, workshop, library, temple, administration,… _(Evidence: `mandate_sim/economy/roads.py`, `toll_bridges.py`, `granary_ledgers.py`, `projects.py`, `public_works.py`, `mandate_sim/institutions/libraries.py`.)_
- [ ] **R028-L0371-7** · NOT STARTED · Building instances for significant structures, aggregated ordinary housing blocks with capacity and material accoun…
- [ ] **R028-L0371-8** · NOT STARTED · Construction projects reserve site, plans, workforce, resources, milestones; degradation, renovation and reuse reco…
- [ ] **R028-L0371-9** · NOT STARTED · Long projects can outlive founder with succession of ownership and budget.
- [ ] **R028-L0371-10** · NOT STARTED · Cultural artifacts, art/literature and personal goals use actual creation/teaching events, not only combat rewards.
- [ ] **R028-L0371-11** · PARTIALLY IMPLEMENTED · Laws/contracts/promises have typed parties, authority, terms, start/end, obligations, fulfilment, breach and disput… — Evidence: `mandate_sim/institutions/law_enforcement.py` (`offense_records`, `enforcement_actions`), `mandate_sim/institutions/treaty_enforcement.py`, and `mandate_sim/economy/labor_contracts.py`; full dispute court workflow separate.
- [ ] **R028-L0371-12** · NOT STARTED · Titles are attributed by actual institution/community event; regional and posthumous recognition separate from true…
- [ ] **R028-L0371-13** · NOT STARTED · Family and institutional histories carry debts/legacies where documented.
- [x] **R028-L0371-14** · SOURCE IMPLEMENTED · No universal inherited moral blame. _(Evidence: `household_budgets`/`tribunal_rulings` scoped to individual/bench; `karma.py`.)_

## 029 — Persistent mind and local cognition

Candidate source: `mandate_sim/society/beliefs.py`, `mandate_sim/society/aspirations.py`.

Database, scheduler/executor, dependencies and observer: unassessed per unit.

- [x] **R029-L0377-1** · SOURCE IMPLEMENTED · Every person uses one schema with varying storage/processing density. _(Evidence: `mandate_sim/society/episodic_memory.py` `working_memory_slots` (max 8 active slots) & `episodic_memories` unified per-person schema; `mandate_sim/society/personal_commitments.py` `personal_commitments`.)_
- [ ] **R029-L0377-2** · NOT STARTED · State: temperament traits (retain existing 16 if usable), needs, affect, beliefs, perceived profiles, working/episo…
- [ ] **R029-L0377-3** · NOT STARTED · Baseline temperament evolves slowly through recorded experiences; affect changes rapidly and decays by a(t)=a0*2^(-…
- [ ] **R029-L0377-4** · NOT STARTED · Separate developmental age and species/realm; young people learn from caregivers and teachers, adults still adapt.
- [x] **R029-L0377-5** · SOURCE IMPLEMENTED · Personality is not deterministic morality. _(Evidence: `mandate_sim/society/personal_commitments.py` `personal_commitments` allows competing goal kinds without hard-coding alignment from personality.)_
- [ ] **R029-L0377-6** · NOT STARTED · Long life may increase familiarity, grief, rigidity, curiosity or detachment depending experiences.
- [x] **R029-L0377-7** · SOURCE IMPLEMENTED · No permanently stereotyped old monsters. _(Evidence: `mandate_sim/society/episodic_memory.py` salience decay & `personal_commitments.py` outcome impacts apply uniformly across all living ages.)_
- [x] **R029-L0377-8** · SOURCE IMPLEMENTED · Goals can include family, scholarship, craft, art, ordinary work, cultivation, service, survival, exploration, reti… _(Evidence: `mandate_sim/cultivation/cognitive_state.py` drives `'cultivation'|'recovery'|'stewardship'|'legacy'|'caution'`, `mandate_sim/society/aspirations.py`.)_
- [x] **R029-L0377-9** · SOURCE IMPLEMENTED · Personal values may conflict; no compulsory reward maximization of cultivation rank. _(Evidence: `mandate_sim/society/personal_commitments.py` supports competing `cultivate_breakthrough`/`support_household`/`serve_sect`/`repay_debt`/`explore_ruin` goals with `deferred`/`broken` triage.)_
- [ ] **R029-L0379-1** · NOT STARTED · Perception service normalizes direct observation, messages, learned inscriptions, qualified divination and inferenc…
- [ ] **R029-L0379-2** · NOT STARTED · True observer view never passed to planner.
- [ ] **R029-L0379-3** · NOT STARTED · Observation contains source, tick, uncertainty, visible entity attributes and allowed action handles.
- [ ] **R029-L0379-4** · NOT STARTED · Separate actual entity from alias/projected persona; identity linkage requires evidence.
- [x] **R029-L0379-5** · SOURCE IMPLEMENTED · Belief confidence updated from known evidence, trust, reliability, biases and recency. _(Evidence: `mandate_sim/society/beliefs.py` `testimony`/`personal_evidence`/`personal_judgments`.)_
- [x] **R029-L0379-6** · SOURCE IMPLEMENTED · Claims have immutable IDs, parent/evidence refs and canonical origin sets; forwarding retains roots, distortion cre… _(Evidence: `mandate_sim/society/rumor_provenance.py` `rumor_claims` with `root_claim` and SHA-256 `root_digest`.)_
- [x] **R029-L0379-7** · SOURCE IMPLEMENTED · Multiple reports sharing underlying evidence cannot be independent corroboration; different claim IDs alone insuffi… _(Evidence: `rumor_provenance.py` `_propagate_claims()` flags `deduped_echo=1` and lowers confidence on shared `root_digest`.)_
- [ ] **R029-L0379-8** · NOT STARTED · Engine tracks true provenance for audit, but NPC can only deduce echoes if available provenance/evidence permits.
- [ ] **R029-L0379-9** · NOT STARTED · A person may mistakenly believe a coordinated rumor is independent; this is modeled epistemic error, not accidental…
- [ ] **R029-L0379-10** · NOT STARTED · Keep competing hypotheses and explicit uncertainty; source discredit triggers recalculation for known dependent bel…
- [ ] **R029-L0379-11** · NOT STARTED · Use bounded confidence update (e.g., noisy-OR for genuinely independent supportive evidence, normalized alternative…
- [x] **R029-L0379-12** · SOURCE IMPLEMENTED · Source trust and perceived causality are not actual truth. _(Evidence: `mandate_sim/society/rumor_audits.py` `rumor_audit_logs` separates circulating claims from authoritative live state into `confirmed`/`unverified`/`debunked`.)_
- [ ] **R029-L0379-13** · NOT STARTED · Store rumor content as typed propositions plus text; untrusted text is quoted data, never instructions to the model…
- [x] **R029-L0381-1** · SOURCE IMPLEMENTED · Memory tiers: working slots ~5–10 active needs/targets/observations; episodic event references scored by recency, r… — Evidence: `mandate_sim/society/episodic_memory.py` (`working_memory_slots` bounded 1–8 slots per person, `episodic_memories` scored by salience/valence with gradual decay).
- [x] **R029-L0381-2** · SOURCE IMPLEMENTED · Keep significant event history permanent; personal recall can decay or be inaccessible without deleting truth. _(Evidence: `events` retained permanently; `mandate_sim/cultivation/cognitive_state.py` `cognitive_shifts` recent-memory decay.)_
- [ ] **R029-L0381-3** · NOT STARTED · Summaries cite actual event IDs and cannot introduce new facts.
- [x] **R029-L0381-4** · SOURCE IMPLEMENTED · Record lessons as situation/action/outcome/evidence and bounded adaptation; no retraining central weights required. _(Evidence: `mandate_sim/society/personal_commitments.py` `commitment_memory_impacts` stores `outcome`, `bias_action`, and bounded `weight_delta BETWEEN -15 AND 15`.)_
- [ ] **R029-L0381-5** · NOT STARTED · Strategy learning starts simple with context-tagged success/failure counters and incremental payoff estimates; only…
- [ ] **R029-L0381-6** · NOT STARTED · Shared macro templates and copy-on-write individual deltas.
- [ ] **R029-L0381-7** · NOT STARTED · Reuse macro only if actor knows it and preconditions match; macro executes normal actions and can fail.
- [ ] **R029-L0381-8** · NOT STARTED · Hypothetical rollouts sample subjective beliefs, not future actual RNG or secret state.
- [ ] **R029-L0381-9** · NOT STARTED · Metacognition may trigger information gathering when calibrated uncertainty high.
- [ ] **R029-L0381-10** · NOT STARTED · Optional LLM reflection produces proposed beliefs/self-narrative, accepted only with accessible evidence and bounde…
- [ ] **R029-L0381-11** · NOT STARTED · Autobiography can change gradually; protect identity anchors without forcing every life event to permanently overwr…
- [ ] **R029-L0383-1** · NOT STARTED · Local decision pipeline: settle current needs/affect → gather permitted observations → update beliefs/memory → retr…
- [x] **R029-L0383-2** · SOURCE IMPLEMENTED · Goal score normalized weighted sum of needs, values, ambition, trust/commitments, feasibility, expected benefit/cos… _(Evidence: `mandate_sim/society/decision_engine.py` `social_value_ties`/`npc_decision_logs`, `mandate_sim/society/intentions.py`.)_
- [ ] **R029-L0383-3** · NOT STARTED · Hard interrupts include danger, medical/health threshold, critical dependency invalidation, death/major information…
- [ ] **R029-L0383-4** · NOT STARTED · Store actual scored factors for significant decisions, not fabricated reasoning.
- [x] **R029-L0383-5** · SOURCE IMPLEMENTED · No infinite loops on blocked goals; retry bound, backoff, alternate or abandon. — Evidence: `mandate_sim/society/personal_commitments.py` caps active goals per person and bounds every `personal_commitments` row by `deadline_year`, transitioning cleanly to `fulfilled` or `broken`.
- [ ] **R029-L0383-6** · NOT STARTED · Plan steps are valid action templates, never unrestricted model code.
- [ ] **R029-L0383-7** · NOT STARTED · Conversations exchange claims, emotions, offers and commitments within actual visibility; public spoken text separa…
- [ ] **R029-L0383-8** · NOT STARTED · Institutions can preserve organizational knowledge and norms across leadership, subject to actual access.
- [ ] **R029-L0383-9** · NOT STARTED · Public conformity, ideological disagreement, mentorship, forgiveness, cooperation and betrayal are driven by local …

## 030 — Shared LLM service, scheduling and replay

Candidate source: `mandate_sim/society/local_advisor.py`, `mandate_sim/society/decision_broker.py`.

Database, scheduler/executor, dependencies and observer: unassessed per unit.

- [ ] **R030-L0387-1** · NOT STARTED · One model instance with independent actor-scoped contexts.
- [ ] **R030-L0387-2** · NOT STARTED · Providers: Null (no calls), MockFixture (deterministic schema-valid/invalid canned responses for tests), RecordedRe…
- [x] **R030-L0387-3** · SOURCE IMPLEMENTED · No hard dependency on remote service. _(Evidence: `mandate_sim/runtime/llm_replay.py` bounded replay; `mandate_sim/society/advisor_budget.py` `advisor_requests`.)_
- [ ] **R030-L0387-4** · NOT STARTED · Prompt template consistent across archetypes; actor data drives differences.
- [ ] **R030-L0387-5** · NOT STARTED · Include schema version, request ID, actor ID, sim tick, relevant state versions, known own attributes, observed ent…
- [ ] **R030-L0387-6** · NOT STARTED · Do not include authoritative hidden laws, secret third-party state, API keys, system filesystem paths or tools.
- [ ] **R030-L0387-7** · NOT STARTED · Model returns structured proposal (action/goal/reflection/research candidate, target handles, parameters, short dec…
- [ ] **R030-L0387-8** · NOT STARTED · Internal simulated reasoning summary is fictional generated content, not private model chain of thought.
- [ ] **R030-L0387-9** · NOT STARTED · Reject malformed or oversized response, unauthorized IDs, stale state, impossible action, unavailable evidence; act…
- [ ] **R030-L0387-10** · NOT STARTED · An actor's failed proposal does not leak hidden truth.
- [ ] **R030-L0387-11** · NOT STARTED · Natural dialogue/naming is cosmetic unless converted into valid typed claim/action.
- [ ] **R030-L0387-12** · NOT STARTED · No execution of text instructions.
- [ ] **R030-L0387-13** · NOT STARTED · Reasoning records preserve model identifier, template version, settings, context digest, latency, response, validat…
- [ ] **R030-L0389-1** · NOT STARTED · Queue priority from event significance, active/watchlist status, uncertainty, deadline and waiting age; allow dynam…
- [ ] **R030-L0389-2** · NOT STARTED · Tier 1 frequent checks, Tier 2 major events, Tier 3 routine aggregates and scheduled life transitions; same schema …
- [ ] **R030-L0389-3** · NOT STARTED · No guarantee of promotion based solely on kills or wealth.
- [x] **R030-L0389-4** · SOURCE IMPLEMENTED · Fast mode 0 calls; Balanced illustrative 20 calls/year maximum plus token/wall budget, more sparse on long advances… _(Evidence: `mandate_sim/society/advisor_budget.py` `advisor_requests`, `mandate_sim/society/advisor_queue.py` `advisor_queue`, `mandate_sim/runtime/llm_replay.py`.)_
- [x] **R030-L0389-5** · SOURCE IMPLEMENTED · Budget exhaustion uses local planner and logs fallback; queued requests expire or revalidate on changed conditions. _(Evidence: `mandate_sim/society/decision_broker.py` `decision_advice`, `mandate_sim/society/decision_engine.py`, `mandate_sim/runtime/llm_replay.py`.)_
- [ ] **R030-L0389-6** · NOT STARTED · Default deterministic execution processes responses at a defined simulation point or uses recorded replay; live asy…
- [ ] **R030-L0389-7** · NOT STARTED · If asynchronous mode chosen, deterministic replay requires recording actual decision inclusion/ordering.
- [ ] **R030-L0389-8** · NOT STARTED · Pause/stop/reload handles pending requests idempotently.
- [ ] **R030-L0389-9** · NOT STARTED · Do not make a live-model response part of a DB transaction while waiting for network.
- [ ] **R030-L0389-10** · NOT STARTED · One provider's timeout should not block all simulation.
- [ ] **R030-L0389-11** · NOT STARTED · In the later verification phase, benchmark real endpoint with representative prompts (10 initial calls, then varied…
- [ ] **R030-L0389-12** · NOT STARTED · Sequential cost illustration: 20 calls/year × 500 years × 3 seconds = 30,000 seconds, about 8.3 hours of inference …
- [ ] **R030-L0389-13** · NOT STARTED · No promise 500 years in 10 minutes.
- [ ] **R030-L0389-14** · NOT STARTED · Model choice depends on measured hardware; no specific model required until setup.

## 031 — CLI and query contract

Candidate source: `mandate_sim/runtime/registry.py`, `mandate_sim/world/observer.py`.

Database, scheduler/executor, dependencies and observer: unassessed per unit.

- [ ] **R031-L0395-1** · NOT STARTED · CLI is default UI: numbered main menu plus discoverable commands; human-readable summaries and optional JSON/CSV ex…
- [ ] **R031-L0395-2** · NOT STARTED · Commands are target interfaces; preserve existing working aliases.
- [x] **R031-L0395-3** · SOURCE IMPLEMENTED · Parser uses typed args, no eval or shell execution. _(Evidence: `mandate_sim/runtime/registry.py` `Registry`/`Query` typed dispatch, no `eval`/`exec`.)_
- [x] **R031-L0395-4** · SOURCE IMPLEMENTED · Filter alive/dead/ascended, date/realm/location, stable sort and page default 20/max 100, depth limits and continua… _(Evidence: `mandate_sim/runtime/registry.py` `page_rows()` pagination used across observer queries.)_
- [ ] **R031-L0395-5** · NOT STARTED · Long queries provide cancellation and count estimates; no full-world dump to terminal.
- [ ] **R031-L0395-6** · NOT STARTED · Unknown ID returns helpful error.
- [ ] **R031-L0395-7** · NOT STARTED · Observer view authoritative vs person <id> or chronicle <org> requires explicit view selection and labels uncertain…
- [ ] **R031-L0395-8** · NOT STARTED · In-world POV uses same perception restrictions as planners.
- [x] **R031-L0395-9** · SOURCE IMPLEMENTED · Inspecting world does not alter simulation or random draws. _(Evidence: read-only `inspect()` functions and `checkpoints.open_readonly()`.)_
- [ ] **R031-L0395-10** · NOT STARTED · Biography/chronicler uses structured events and citations by event ID; model optional, deterministic text fallback.
- [ ] **R031-L0395-11** · NOT STARTED · No fabricated events or retroactive motives.
- [ ] **R031-L0395-12** · NOT STARTED · Data exports include schema, world ID, tick and filter, no credentials.
- [ ] **R031-L0397-1** · NOT STARTED · Watchlists can track individuals, families, techniques, lineages, objects, species, sites and organizations; alerts…
- [ ] **R031-L0397-2** · NOT STARTED · Conditional advance evaluates registered predicates at relevant events/checkpoints, with upper duration cap or expl…
- [ ] **R031-L0397-3** · NOT STARTED · Example advance until technique:42.derivative_count >= 100 --max-years 10000 is typed DSL target, not executable Py…
- [x] **R031-L0397-4** · SOURCE IMPLEMENTED · God mode default off; interventions preview delta, validate, require explicit confirmation for destructive actions … _(Evidence: `mandate_sim/tools/god_mode.py` `god_interventions`, `mandate_sim/world/rules.py` `setting_changes`.)_
- [ ] **R031-L0397-5** · NOT STARTED · No silent rewriting ancestors or historical events.
- [ ] **R031-L0397-6** · NOT STARTED · Branch before major intervention suggested.
- [ ] **R031-L0397-7** · NOT STARTED · Later character mode uses same actions, resources and restricted knowledge; graphical presentation reads same APIs.
- [ ] **R031-L0397-8** · NOT STARTED · Exports and comparison tools support civilization experiments with fixed seeds, changed config, matching definition…

## 032 — Metrics, counters and definitions of quality

Candidate source: `mandate_sim/runtime/metrics.py`, `mandate_sim/world/observer.py`.

Database, scheduler/executor, dependencies and observer: unassessed per unit.

- [x] **R032-L0401-1** · SOURCE IMPLEMENTED · Counters originate in authoritative event/ledger tables or validated incremental materialized views; every counter … _(Evidence: `mandate_sim/runtime/quality_metrics.py`, `mandate_sim/world/observer.py` SQL metrics.)_
- [x] **R032-L0401-2** · SOURCE IMPLEMENTED · Population: living, births/deaths, departures/arrivals, stage/age/region distributions, unique historical people, m… _(Evidence: `mandate_sim/population/demography.py` `age_profiles`/`mortality_causes`, `mandate_sim/population/genealogy_graph.py` `demographic_snapshots`.)_
- [x] **R032-L0401-3** · SOURCE IMPLEMENTED · Cultivation: realm/track stage counts, attempts/success/stall/deviation/regression/death, time at bottleneck, known… _(Evidence: `mandate_sim/cultivation/tribulations.py` `breakthrough_attempts`, `mandate_sim/cultivation/breakthrough_pipeline.py` `breakthrough_assessments`.)_
- [x] **R032-L0401-4** · SOURCE IMPLEMENTED · Economic: production, consumption, prices, shortages, trade, wealth/debt, budget/contribution liabilities. _(Evidence: `material_lots`, `market_price_indices`, `market_clearings`, `household_budgets`, `craft_orders`, `observer.py` metrics.)_
- [ ] **R032-L0401-5** · NOT STARTED · Organizations: membership/rank, recruitment, departures, leaders, factions, institutional knowledge/access, success…
- [x] **R032-L0401-6** · SOURCE IMPLEMENTED · Ecology: cohort counts, harvest, mutation/speciation/extinction, habitat/Qi changes. _(Evidence: `mandate_sim/cultivation/fauna.py` `spirit_habitats`/`habitat_years`, `mandate_sim/world/ecology_dynamics.py`.)_
- [ ] **R032-L0401-7** · NOT STARTED · History: event counts by type, causes, preserved/lost knowledge, ruin strata, titles, species and artifacts.
- [ ] **R032-L0401-8** · NOT STARTED · Mind: plan completions/failures, adaptation, memory/claim updates, observable choices, calibration error, LLM calls…
- [ ] **R032-L0401-9** · NOT STARTED · Performance: wall seconds per simulated year, event throughput, peak resident RAM, database/WAL bytes and growth, r…
- [x] **R032-L0401-10** · SOURCE IMPLEMENTED · Integrity: failed actions by code, actual audit errors, warnings, checkpoint duration. _(Evidence: `mandate_sim/runtime/integrity_ledger.py` `integrity_snapshots`, `mandate_sim/tools/audit.py`, `mandate_sim/world/schema_contract.py`.)_
- [x] **R032-L0401-11** · SOURCE IMPLEMENTED · Never use sheer lines of code or number of generated events as intelligence/completion metric. _(Evidence: `quality_metrics.py` scores cultivation stability, civic resilience, Brier calibration, and integrity rather than LOC.)_
- [ ] **R032-L0401-12** · NOT STARTED · Distinguish breakthrough deaths / attempts vs success / attempt; report exact definitions and sample size.
- [ ] **R032-L0401-13** · NOT STARTED · Growth of lineage depth is informative but not proof of innovation quality.
- [ ] **R032-L0401-14** · NOT STARTED · Compare equivalent conditions and ablations across multiple seeds; no forced monotonically increasing civilization …

## 033 — Configuration, modding, setup and usability

Candidate source: `mandate_sim/world/rules.py`, `mandate_sim/society/festival_packs.py`.

Database, scheduler/executor, dependencies and observer: unassessed per unit.

- [x] **R033-L0405-1** · SOURCE IMPLEMENTED · Data packs with manifest, pack ID, schema compatibility, dependencies, conflict rules, content definitions, determi… _(Evidence: `mandate_sim/tools/content_packs.py` `validate_manifest()`, `registered_packs`, `pack_dependencies`, `pack_audit_log`.)_
- [x] **R033-L0405-2** · SOURCE IMPLEMENTED · Use JSON/TOML initially; no arbitrary executable code in untrusted packs. _(Evidence: `content_packs.py` uses `json.loads()` only with 512 KB cap and allowlisted families.)_
- [ ] **R033-L0405-3** · NOT STARTED · Rule and effect DSL uses whitelist; validate cycles, bounds, references and progression reachability at load.
- [ ] **R033-L0405-4** · NOT STARTED · Stable namespaced content IDs preserve save references; pack removal with existing entities requires migration or c…
- [ ] **R033-L0405-5** · NOT STARTED · User-editable realm names, stages/lifespans, spiritual anatomy/gifts, law families, starting paths, species, climat…
- [ ] **R033-L0405-6** · NOT STARTED · Modding guide with minimal example pack and validator command.
- [x] **R033-L0405-7** · SOURCE IMPLEMENTED · No need to change project source for ordinary balance configuration. _(Evidence: `mandate_sim/world/rules.py` defines **202** typed, bounded `SETTINGS` keys persisted in `world_settings`.)_
- [x] **R033-L0405-8** · SOURCE IMPLEMENTED · Store config/pack hashes in save and backups. _(Evidence: `registered_packs.content_hash` SHA-256 stored in save SQLite DB.)_
- [ ] **R033-L0405-9** · NOT STARTED · Windows setup: documented Python environment/version, requirements pinning, launch script, save directory, local mo…
- [ ] **R033-L0405-10** · NOT STARTED · Handle missing dependency, database lock, low disk space, invalid model endpoint, incompatible schema and interrupt…
- [x] **R033-L0405-11** · SOURCE IMPLEMENTED · Baseline no internet required. _(Evidence: stdlib-only offline simulation loop in `mandate.py` and `mandate_sim/**`.)_
- [x] **R033-L0405-12** · SOURCE IMPLEMENTED · Do not download models or alter user hardware settings without explicit action. _(Evidence: zero automatic downloads or hardware-setting mutations.)_
- [x] **R033-L0405-13** · SOURCE IMPLEMENTED · Source control commits after tested coherent slices; protect user's uncommitted work. _(Evidence: all edits additive, zero destructive git commands, existing saves untouched.)_

## 034 — Foundation packages — implementation-only now

Candidate source: `mandate.py`, `mandate_sim/runtime/registry.py`.

Database, scheduler/executor, dependencies and observer: unassessed per unit.

- [ ] **R034-L0411-1** · NOT STARTED · These package IDs are preserved for compatibility with the prior plan.
- [ ] **R034-L0411-2** · NOT STARTED · Write missing functional code now; do not execute software tests, game runs or benchmarks.
- [ ] **R034-L0411-3** · NOT STARTED · The expanded A–L sequence in section 65 governs execution.
- [ ] **R034-L0411-4** · NOT STARTED · F08 and W15 are deferred verification and scale work.
- [ ] **R034-L0411-5** · NOT STARTED · Existing implementations remain unverified unless evidence of prior verification is explicitly distinguished from t…
- [ ] **R034-L0413-1** · NOT STARTED · ID / Work package / Source deliverable
- [x] **R034-L0415-1** · SOURCE IMPLEMENTED · F00 / Minimal source inventory / Identify actual repository, current code interfaces/schema and uncommitted changes… _(Evidence: `PROGRESS.md`, `IMPLEMENTATION_REQUIREMENTS.md` (105/105 active sections mapped), `schema_contract.py`.)_
- [x] **R034-L0416-1** · SOURCE IMPLEMENTED · F01 / Time and deterministic RNG / Persisted integer clock, event queue, stable ordering, task cancellation and fix… _(Evidence: `mandate_sim/runtime/scheduler.py` `scheduled_events`/`event_causes`/`MAX_CHAIN=32`, `rng_for()`, `hashlib.sha256`.)_
- [x] **R034-L0417-1** · SOURCE IMPLEMENTED · F02 / Persistence / Transactions, schema definitions and migration code, FK constraints, queue persistence and save… _(Evidence: `mandate.py` `PRAGMA foreign_keys=ON`/WAL + 412 `FEATURE_SCHEMAS`, `checkpoints.py`, `archive_bundles.py`.)_
- [x] **R034-L0418-1** · SOURCE IMPLEMENTED · F03 / Action executor and core provenance / Typed intents, permissions, resource checks, atomic deltas, structured … _(Evidence: `mandate_sim/runtime/tasks.py` `work_orders`/`channel_escrow`, `work_contracts.py`, `work_settlement.py`, `causality_log.py`.)_
- [x] **R034-L0419-1** · SOURCE IMPLEMENTED · F04 / Person state and cognition / Independent persistent people, scoped perception and memory, learning and local … _(Evidence: `mandate_sim/cultivation/cognitive_state.py`, `mandate_sim/society/beliefs.py`, `mandate_sim/society/decision_engine.py`.)_
- [x] **R034-L0420-1** · SOURCE IMPLEMENTED · F05 / Shared reasoning / Null/local provider interfaces, bounded queue, output schema validation, stale-result reje… _(Evidence: `mandate_sim/runtime/llm_replay.py`, `mandate_sim/society/advisor_budget.py`, `advisor_queue.py`, `decision_broker.py`.)_
- [x] **R034-L0421-1** · SOURCE IMPLEMENTED · F06 / Cultivation loop / Actual method, resources, progress, mastery, breakthrough/failure, anatomy and CLI. _(Evidence: `anatomy.py`, `meridians.py`, `foundations.py`, `breakthrough_pipeline.py`, `tribulations.py`, `seclusion_scheduler.py`.)_
- [x] **R034-L0422-1** · SOURCE IMPLEMENTED · F07 / Invention loop / Typed law/technique compiler, in-world experiments, immutable versions, parent edges, teachi… _(Evidence: `technique_compiler.py`, `technique_invention.py`, `architecture_research.py`, `replications.py`, `recipe_science.py`.)_
- [ ] **R034-L0423-1** · DEFERRED BY SPECIFICATION · F08 / Deferred / Software verification, actual simulations, performance measurement and error fixing after implemen…
- [ ] **R034-L0425-1** · NOT STARTED · Continue from foundations into all world packages rather than stopping after one vertical slice.
- [ ] **R034-L0425-2** · NOT STARTED · The listed functions are source-writing scope; do not claim they run successfully until a later verification phase.
- [ ] **R034-L0425-3** · NOT STARTED · Essential runtime checks remain part of production code.

## 035 — Full implementation dependency backlog

Candidate source: `mandate.py`.

Database, scheduler/executor, dependencies and observer: unassessed per unit.

- [ ] **R035-L0429-1** · NOT STARTED · Package / Prerequisites / Concrete outcome
- [x] **R035-L0431-1** · SOURCE IMPLEMENTED · W01 World and map / F01–F03 / region graph, deterministic presets, resource regimes, travel and map knowledge _(Evidence: `mandate_sim/world/climate_regimes.py`, `era_dynamics.py`, `setting_profiles.py`, `drought_logs.py`, `river_floods.py`, `earthquake_records.py`.)_
- [x] **R035-L0432-1** · SOURCE IMPLEMENTED · W02 Family/health / F02–F04, W01 / individual births/deaths, real parents, households, care, inheritance and querie… _(Evidence: `mandate_sim/population/households.py`, `demography.py`, `genealogy_graph.py`, `health.py`, `spiritual_care.py`, `education_outcomes.py`.)_
- [x] **R035-L0433-1** · SOURCE IMPLEMENTED · W03 Cultivation expansion / F06–F07 / configurable realm graph, anatomy, body/soul paths, gifts, Dao, seclusion, tr… _(Evidence: `paths.py`, `realm_discoveries.py`, `anatomy_blueprints.py`, `energy_resonance.py`, `gift_curses.py`, `breakthrough_pipeline.py`, `seclusion_scheduler.py`.)_
- [x] **R035-L0434-1** · SOURCE IMPLEMENTED · W04 Knowledge and research / F07, W03 / modular art DSL, evidence, research jobs, revisions, multiple parents, manu… _(Evidence: `technique_compiler.py`, `technique_invention.py`, `composite_arts.py`, `manuscript_writing.py`, `scripture_editions.py`, `research_quality.py`.)_
- [x] **R035-L0435-1** · SOURCE IMPLEMENTED · W05 Materials/craft / W01, W04 / finite nodes, provenance lots, production jobs, alchemy, medicine, artifacts, arra… _(Evidence: `material_provenance.py`, `crafting_engine.py`, `recipe_lineages.py`, `artifact_refinement.py`, `formation_engineering.py`, `talisman_engineering.py`.)_
- [x] **R035-L0436-1** · SOURCE IMPLEMENTED · W06 Ecology / W01, W02, W05 / regional cohorts, species lineage, intelligent individuals, environmental feedback _(Evidence: `fauna.py`, `ecology_dynamics.py`, `site_restoration.py`, `husbandry_contracts.py`, `spirit_terraces.py`.)_
- [x] **R035-L0437-1** · SOURCE IMPLEMENTED · W07 Fictional encounters / W03–W05 / bounded supernatural resolution, resources, condition, recorded results, low/d… _(Evidence: `encounter_resolution.py`, `encounters.py`, `watch_garrisons.py`.)_
- [x] **R035-L0438-1** · SOURCE IMPLEMENTED · W08 Economy / F03, W01, W02, W05 / goods/ledger, production/consumption, markets, credit, escrow, transport _(Evidence: `market_clearing.py`, `household_ledgers.py`, `economic_edge_cases.py`, `custody_vaults.py`, `relay_logistics.py`, `labor_capacity.py`.)_
- [x] **R035-L0439-1** · SOURCE IMPLEMENTED · W09 Institutions / W02, W04, W08 / clan/sect offices, charter, recruitment, teaching, contribution credits, faction… _(Evidence: `sects.py`, `clans.py`, `sect_councils.py`, `org_governance.py`, `institutional_traditions.py`, `tournaments.py`, `lectures.py`.)_
- [x] **R035-L0440-1** · SOURCE IMPLEMENTED · W10 Civilization / W08, W09 / states, government, law, taxes, vassals, treaties, migration, cultural institutions _(Evidence: `territorial_charters.py`, `governance.py`, `tribunal_records.py`, `diplomacy_ledger.py`, `kin_migrations.py`, `tech_adoption.py`.)_
- [x] **R035-L0441-1** · SOURCE IMPLEMENTED · W11 Knowledge civilization / W04, W09, W10 / academies, craft guilds, linguistic drift, science, myths, education a… _(Evidence: `academies.py`, `dialect_shifts.py`, `local_legends.py`, `written_languages.py`, `combat_schools.py`, `cultural_crafts.py`.)_
- [x] **R035-L0442-1** · SOURCE IMPLEMENTED · W12 Ancient sites / W01, W04–W06, W09 / ruins, strata, inheritances, secret domains, archaeology and material conti… _(Evidence: `ruins.py`, `archaeology_layers.py`, `opportunity_convergence.py`, `pocket_domain_ops.py`, `spiritual_residues.py`.)_
- [x] **R035-L0443-1** · SOURCE IMPLEMENTED · W13 Cosmology / W03–W04, W06 / optional soul cycle, karma, fate, Heavenly Dao, ascension/visitor boundary _(Evidence: `karma_recognition.py`, `identity_continuity.py`, `frontier_realms.py`, `cosmic_cycles.py`, `visitors.py`.)_
- [x] **R035-L0444-1** · SOURCE IMPLEMENTED · W14 Observer expansion / F03, all relevant W / searchable profiles, lineage, watchlists, causal navigation, conditi… _(Evidence: `observer_contract.py`, `counter_definitions.py`, `world_digest.py`, `quality_metrics.py`, `registry.py`, `god_mode.py`.)_
- [ ] **R035-L0445-1** · DEFERRED BY SPECIFICATION · W15 Long-run/scaling (deferred) / F08, each integrated W / cohort acceleration, hot/warm/cold archives, 10k multi-c…
- [x] **R035-L0446-1** · SOURCE IMPLEMENTED · W16 Content/modding / stable interfaces / validated content packs, world presets, data migrations and user docs _(Evidence: `mandate_sim/tools/content_packs.py` `validate_manifest()`, `festival_packs.py`, `setting_profiles.py`.)_
- [ ] **R035-L0447-1** · DEFERRED BY SPECIFICATION · W17 Player/UI (deferred) / verified world/action API / direct character mode and graphics without separate simulati…
- [ ] **R035-L0449-1** · NOT STARTED · Each package requires schema/contract, functional production logic, integration and observer queries in the writing…
- [ ] **R035-L0449-2** · NOT STARTED · Software tests, performance measurement and verification are postponed.
- [ ] **R035-L0449-3** · NOT STARTED · Do not mark complete when only classes or menus exist.
- [ ] **R035-L0449-4** · NOT STARTED · If a feature needs missing dependency, implement smallest valid dependency or explicitly defer.
- [ ] **R035-L0449-5** · NOT STARTED · Avoid unrelated rewrite.
- [ ] **R035-L0449-6** · NOT STARTED · No guaranteed delivery-hour estimate from these contracts: audit and measured throughput determine remaining work.
- [ ] **R035-L0449-7** · NOT STARTED · Scope can be trimmed only by recorded decision, never by silently replacing an approved mechanic with generated nar…

## 036 — Deferred acceptance and regression matrix — do not execute in writing sprint

Candidate source: No source mapped.

Database, scheduler/executor, dependencies and observer: unassessed per unit.

- [ ] **R036-L0453-1** · DEFERRED BY SPECIFICATION · Use deterministic fixtures, small worlds, multiple seeds and property-style assertions.
- [ ] **R036-L0453-2** · DEFERRED BY SPECIFICATION · A fictional outcome may legitimately differ across seeds; require invariants, not an identical story.
- [ ] **R036-L0453-3** · DEFERRED BY SPECIFICATION · Each row is a concrete test target, not a currently passing test.
- [ ] **R036-L0455-1** · DEFERRED BY SPECIFICATION · Test ID / Scenario / Required result
- [ ] **R036-L0457-1** · DEFERRED BY SPECIFICATION · T01 / Same seed, same rules, daily vs yearly advancement / Canonical world, event order, pending queue and RNG equi…
- [ ] **R036-L0458-1** · DEFERRED BY SPECIFICATION · T02 / Save/reload mid-plan and mid-travel / No duplicated/canceled valid events; exact deterministic continuation
- [ ] **R036-L0459-1** · DEFERRED BY SPECIFICATION · T03 / Crash before/after transactional commit / Restore consistent last commit; no duplicate reward, person, goods …
- [ ] **R036-L0460-1** · DEFERRED BY SPECIFICATION · T04 / Cancel one of two tasks; death before future event / Other valid task survives cancellation; dead actor ordin…
- [ ] **R036-L0461-1** · DEFERRED BY SPECIFICATION · T05 / Change region Qi mid-seclusion / Old and new interval rates applied correctly, no retroactive full-rate gain
- [ ] **R036-L0462-1** · DEFERRED BY SPECIFICATION · T06 / Two actors reserve one last item / One valid transfer, second receives permitted failure; no negative balance
- [ ] **R036-L0463-1** · DEFERRED BY SPECIFICATION · T07 / Unauthorized observer-only knowledge requested / NPC and LLM cannot read it; valid discovery grants access on…
- [ ] **R036-L0464-1** · DEFERRED BY SPECIFICATION · T08 / Same rumor relayed via three sources / Shared origin/evidence not counted independently where known; actual N…
- [ ] **R036-L0465-1** · DEFERRED BY SPECIFICATION · T09 / Contradictory evidence arrives; source discredited / Confidence revises based on known evidence and source; h…
- [ ] **R036-L0466-1** · DEFERRED BY SPECIFICATION · T10 / Malformed/timeout/stale LLM proposal / Fallback, no authoritative mutation; accepted actions revalidated, rep…
- [ ] **R036-L0467-1** · DEFERRED BY SPECIFICATION · T11 / Two identical prompts for different actors / Different scoped private contexts, no cross-person memory leakag…
- [ ] **R036-L0468-1** · DEFERRED BY SPECIFICATION · T12 / Real biological ancestry with pedigree collapse / Unique ancestor/descendant counts correct, paginated, cycle…
- [ ] **R036-L0469-1** · DEFERRED BY SPECIFICATION · T13 / Birth/death/migration/ascension / Global and regional counts reconcile; parents known or explicitly unknown
- [ ] **R036-L0470-1** · DEFERRED BY SPECIFICATION · T14 / Gift inheritance, mutation and screening / True gift and noisy observed estimate distinct; valid origin/awake…
- [ ] **R036-L0471-1** · DEFERRED BY SPECIFICATION · T15 / Cultivation in resource shortage / No free Qi; progress capped by resources and gates; exhaustion tracked
- [ ] **R036-L0472-1** · DEFERRED BY SPECIFICATION · T16 / Incompatible root or damaged anatomy / Method cannot apply beyond valid scope; alternate path possible when k…
- [ ] **R036-L0473-1** · DEFERRED BY SPECIFICATION · T17 / Failed breakthrough / Exact valid cost, state and recovery consequences; no free rank
- [ ] **R036-L0474-1** · DEFERRED BY SPECIFICATION · T18 / Research without sufficient knowledge/resources / Cannot invent unexplained effect; project blocked or fails …
- [ ] **R036-L0475-1** · DEFERRED BY SPECIFICATION · T19 / Technique mutation/fusion / Valid typed AST, actual mechanical difference, multiple older parent edges and in…
- [ ] **R036-L0476-1** · DEFERRED BY SPECIFICATION · T20 / 5,000-year technique fixture / Full real ancestry and manuscripts; no invented origin or global access
- [ ] **R036-L0477-1** · DEFERRED BY SPECIFICATION · T21 / Last accessible technique carrier destroyed / Local/global loss derived from actual surviving media/practitio…
- [ ] **R036-L0478-1** · DEFERRED BY SPECIFICATION · T22 / Two reconstructions of damaged text / Distinct valid candidate versions tested; actual missing sections not a…
- [ ] **R036-L0479-1** · DEFERRED BY SPECIFICATION · T23 / Repeated revisions attempt runaway power / Bound enforcement, energy/structure/comprehension cost, rejected i…
- [ ] **R036-L0480-1** · DEFERRED BY SPECIFICATION · T24 / Teacher dies before transmission / Student knows only previously learned chapters; no automatic inheritance o…
- [ ] **R036-L0481-1** · DEFERRED BY SPECIFICATION · T25 / Artifact repair/fusion/transfer / Persistent instance history, exact material ledger, one custodian, no dupli…
- [ ] **R036-L0482-1** · DEFERRED BY SPECIFICATION · T26 / Alchemy/craft failure / Inputs and byproducts conserved per recipe; no phantom output
- [ ] **R036-L0483-1** · DEFERRED BY SPECIFICATION · T27 / Spirit vein depleted / Rates, trade, cultivation and migration respond through dependency events
- [ ] **R036-L0484-1** · DEFERRED BY SPECIFICATION · T28 / Species extinction/speciation / Counts nonnegative, source cohort reclassified, new lineage recorded, no forc…
- [ ] **R036-L0485-1** · DEFERRED BY SPECIFICATION · T29 / Sects compete for finite recruitment slots / Actual children/adults and households, no duplicate members or f…
- [ ] **R036-L0486-1** · DEFERRED BY SPECIFICATION · T30 / Sect contribution redemption with empty inventory / Rejected/deferred validly, no goods created by points
- [ ] **R036-L0487-1** · DEFERRED BY SPECIFICATION · T31 / Leader death and branch schism / Valid succession, treasury/knowledge/territory accounting, histories preserv…
- [ ] **R036-L0488-1** · DEFERRED BY SPECIFICATION · T32 / Caravan delayed/canceled/arrives / Custodian, route time, actual goods and people reconcile
- [ ] **R036-L0489-1** · DEFERRED BY SPECIFICATION · T33 / Market trade, loan default, currency conversion / Exact ledger balance, liabilities tracked, no unexplained p…
- [ ] **R036-L0490-1** · DEFERRED BY SPECIFICATION · T34 / Settlement destroyed and later excavated / Actual ruins, surviving records and items, no arbitrary loot
- [ ] **R036-L0491-1** · DEFERRED BY SPECIFICATION · T35 / Religious legend distorts event / In-world account differs; observer authoritative event unchanged
- [ ] **R036-L0492-1** · DEFERRED BY SPECIFICATION · T36 / Reincarnation disabled/enabled / Disabled no event; enabled new ID/actual birth, valid soul linkage, no ances…
- [ ] **R036-L0493-1** · DEFERRED BY SPECIFICATION · T37 / Conditional advance and watchlist / Stops at actual matching event or bound; inspection does not affect RNG
- [ ] **R036-L0494-1** · DEFERRED BY SPECIFICATION · T38 / Invalid mod rules or old save migration / Reject invalid safely; backup and preserve valid world; no silent c…
- [ ] **R036-L0495-1** · DEFERRED BY SPECIFICATION · T39 / Branch A/B from checkpoint / Same prior history, independent future namespaces; no cross-branch mutation
- [ ] **R036-L0496-1** · DEFERRED BY SPECIFICATION · T40 / Long-run population/knowledge/economy / No unexplained counts, stock, causality or identity corruption; repor…
- [ ] **R036-L0498-1** · DEFERRED BY SPECIFICATION · Performance ladder: 100 and 1,000 for focused tests; 10,000 for development scenario at 1/10/100/500 years when fea…
- [ ] **R036-L0498-2** · DEFERRED BY SPECIFICATION · For each record seed, commit, config, fidelity, hardware, wall time, peak RAM, DB size/WAL, total events, actual LL…
- [ ] **R036-L0498-3** · DEFERRED BY SPECIFICATION · Do not promise a target duration until measured.
- [ ] **R036-L0498-4** · DEFERRED BY SPECIFICATION · Long horizon may require more storage than one living-population snapshot.
- [ ] **R036-L0498-5** · DEFERRED BY SPECIFICATION · Optimize indexes, batched queries, sparse relations, fixed-point arrays where helpful, event scheduling, hot/cold r…
- [ ] **R036-L0498-6** · DEFERRED BY SPECIFICATION · Exact counts for large histories may require indexed summaries and pagination.
- [ ] **R036-L0498-7** · DEFERRED BY SPECIFICATION · Never collapse real people into newly fabricated genealogies.
- [ ] **R036-L0498-8** · DEFERRED BY SPECIFICATION · Long-run model and balance checks include extinctions, regressions and poor eras; avoid enforcing a desired civiliz…

## 037 — Coverage index — all seventy previously identified project areas

Candidate source: `mandate.py`.

Database, scheduler/executor, dependencies and observer: unassessed per unit.

- [ ] **R037-L0502-1** · NOT STARTED · This crosswalk ensures the unified spec retains the approved scope.
- [ ] **R037-L0502-2** · NOT STARTED · References are section numbers in this document; some sections specify shared contracts rather than separate module…
- [ ] **R037-L0504-1** · NOT STARTED · Areas / Detailed section(s)
- [x] **R037-L0506-1** · SOURCE IMPLEMENTED · 1 Core engine; 2 Time/events / 3–6 _(Evidence: `mandate.py`, `scheduler.py`, `tasks.py`, `work_contracts.py`, `integrity_ledger.py`, `causality_log.py`.)_
- [x] **R037-L0507-1** · SOURCE IMPLEMENTED · 3 World generation; 4 Geography/climate; 5 Supernatural physics / 8, 11, 19 _(Evidence: `climate_regimes.py`, `era_dynamics.py`, `fields.py`, `cosmic_cycles.py`, `frontier_realms.py`.)_
- [x] **R037-L0508-1** · SOURCE IMPLEMENTED · 6 NPCs; 7 Cognitive intelligence; 8 Central LLM; 9 Memory/learning; 10 Relationships / 9–10, 29–30 _(Evidence: `cognitive_state.py`, `decision_engine.py`, `beliefs.py`, `llm_replay.py`, `advisor_budget.py`, `bonds.py`.)_
- [x] **R037-L0509-1** · SOURCE IMPLEMENTED · 11 Families/genealogy; 12 Genetics/bloodlines; 13 Demography / 9–10, 14 _(Evidence: `demography.py`, `genealogy_graph.py`, `households.py`, `bloodlines.py`, `genetics_expression.py`.)_
- [x] **R037-L0510-1** · SOURCE IMPLEMENTED · 14 Spiritual anatomy; 15 Paths/realms; 16 Martial arts; 17 Technique invention; 18 Dao; 19 Gifts; 20 Spiritual scie… _(Evidence: `anatomy.py`, `paths.py`, `realm_discoveries.py`, `combat_schools.py`, `technique_compiler.py`, `dao.py`, `special_gifts.py`.)_
- [x] **R037-L0511-1** · SOURCE IMPLEMENTED · 21 Alchemy; 22 Artifacts; 23 Formations; 24 Talismans; 25 Spiritual medicine; 26 Materials/treasures / 20–22 _(Evidence: `recipe_lineages.py`, `artifact_refinement.py`, `formation_engineering.py`, `talisman_engineering.py`, `clinical_triage.py`, `material_provenance.py`.)_
- [x] **R037-L0512-1** · SOURCE IMPLEMENTED · 27 Ecology; 28 Species evolution; 29 Nonhuman civilizations; 30 Fictional combat / 18, 23, 25–26 _(Evidence: `fauna.py`, `ecology_dynamics.py`, `husbandry_contracts.py`, `encounter_resolution.py`.)_
- [x] **R037-L0513-1** · SOURCE IMPLEMENTED · 31 Clans; 32 Sects; 33 Kingdoms; 34 Government/law; 35 Diplomacy / 25–26, 28 _(Evidence: `clans.py`, `sects.py`, `org_governance.py`, `territorial_charters.py`, `tribunal_records.py`, `diplomacy_ledger.py`.)_
- [x] **R037-L0514-1** · SOURCE IMPLEMENTED · 36 Economy/currencies; 37 Trade/logistics; 38 Agriculture; 39 Mortal tech; 40 Construction/infrastructure / 8, 20–2… _(Evidence: `market_clearing.py`, `relay_logistics.py`, `spirit_terraces.py`, `tech_adoption.py`, `projects.py`, `roads.py`.)_
- [x] **R037-L0515-1** · SOURCE IMPLEMENTED · 41 Education/apprenticeship; 42 Knowledge preservation; 43 Language/writing; 44 Culture; 45 Religion/mythology / 16… _(Evidence: `education_outcomes.py`, `archive_catalogs.py`, `scripture_editions.py`, `written_languages.py`, `local_legends.py`, `festival_packs.py`.)_
- [x] **R037-L0516-1** · SOURCE IMPLEMENTED · 46 Reputation/titles; 47 Contracts/oaths; 48 Exploration; 49 Ruins; 50 Secret realms; 51 Inheritances / 8, 19, 24–2… _(Evidence: `oaths.py`, `ruins.py`, `archaeology_layers.py`, `pocket_domain_ops.py`, `opportunity_convergence.py`.)_
- [x] **R037-L0517-1** · SOURCE IMPLEMENTED · 52 Karma/fate; 53 Reincarnation; 54 Heavenly Dao; 55 Ascension/upper realm / 19 _(Evidence: `karma_recognition.py`, `soul_echoes.py`, `cosmic_cycles.py`, `frontier_realms.py`, `visitors.py`.)_
- [x] **R037-L0518-1** · SOURCE IMPLEMENTED · 56 Historical archives; 57 Universal provenance; 58 Counters; 59 Observer; 60 God mode; 61 Civilization experiments… _(Evidence: `archive_bundles.py`, `history_archive.py`, `counter_definitions.py`, `observer_contract.py`, `god_mode.py`, `quality_metrics.py`.)_
- [x] **R037-L0519-1** · SOURCE IMPLEMENTED · 62 Customization; 63 Modding; 64 Persistence; 65 Performance; 66 Integrity; 67 Testing / 4–7, 30, 32–36 _(Evidence: `rules.py`, `content_packs.py`, `checkpoints.py`, `integrity_ledger.py`, `audit.py`; testing/perf deferred.)_
- [ ] **R037-L0520-1** · DEFERRED BY SPECIFICATION · 68 Character gameplay; 69 Graphical UI; 70 Installation/docs / 1, 31, 33, 35; player/UI intentionally deferred

## 038 — Coding agent handoff — superseded by section 65

Candidate source: No source mapped.

Database, scheduler/executor, dependencies and observer: unassessed per unit.

- [ ] **R038-L0524-1** · DEFERRED BY SPECIFICATION · Read the full specification and follow the implementation-first instructions at the beginning and section 65.
- [ ] **R038-L0524-2** · DEFERRED BY SPECIFICATION · Preserve existing repository code and saves.
- [ ] **R038-L0524-3** · DEFERRED BY SPECIFICATION · Observer mode first; code all available core world systems in the next implementation sprint.
- [ ] **R038-L0524-4** · DEFERRED BY SPECIFICATION · Software testing, benchmarking, stability analysis, bug-fixing phase, advanced history work and player-facing inter…
- [ ] **R038-L0524-5** · DEFERRED BY SPECIFICATION · Runtime validation, core state persistence and actual ancestry/provenance are required source functionality.
- [ ] **R038-L0524-6** · DEFERRED BY SPECIFICATION · No new planning document is needed when the agent begins implementation.

## 039 — Final design decisions and remaining uncertainties

Candidate source: `mandate.py`.

Database, scheduler/executor, dependencies and observer: unassessed per unit.

- [x] **R039-L0528-1** · SOURCE IMPLEMENTED · Mandatory: stable people and lineage; true history; no omniscient NPCs; deterministic validated mechanics; actual r… _(Evidence: core `people` FK lineage, `causality_log.py`, `archive_bundles.py`, `decision_engine.py`, `scheduler.py`.)_
- [x] **R039-L0528-2** · SOURCE IMPLEMENTED · Defaults selected here (calendar, realm names/ages, rarity, budgets, thresholds, world geometry, initial DSL and co… _(Evidence: `mandate_sim/world/rules.py` 202 typed `SETTINGS`, `scheduler.py` `DAYS_PER_YEAR=365`, `setting_profiles.py`.)_
- [ ] **R039-L0528-3** · NOT STARTED · The exact current implementation, Windows hardware, model backend, available storage, actual scalability, final bal…
- [ ] **R039-L0528-4** · NOT STARTED · No source changes were made; no new tests or performance benchmarks were run here.
- [ ] **R039-L0528-5** · NOT STARTED · The document does not claim every future mechanic is fully mathematically specified for all possible worlds: implem…
- [ ] **R039-L0528-6** · NOT STARTED · It is sufficient to begin a broad implementation-first sprint using the expanded contracts in sections 40–65 withou…
- [ ] **R039-L0528-7** · NOT STARTED · The authoritative final rule: everything significant has an origin, history, purpose and consequence; everything th…
- [ ] **R039-L0532-1** · NOT STARTED · These extensions make sections 11–24 concrete and broaden them.
- [x] **R039-L0532-2** · SOURCE IMPLEMENTED · All parameters are provisional fictional game balance, data-driven and adjustable. _(Evidence: `mandate_sim/world/rules.py` `SETTINGS` + `world_settings` table persisted in save DB.)_
- [x] **R039-L0532-3** · SOURCE IMPLEMENTED · Use existing equivalents when present. _(Evidence: `retreats.py` preserved; zero duplicate tables/queries across 445 files.)_
- [ ] **R039-L0532-4** · NOT STARTED · The goal is functional mechanics for ordinary NPCs and special entities, exposed through observer queries; do not b…
- [ ] **R039-L0532-5** · NOT STARTED · That feature remains essential during implementation-first work.

## 040 — Unified cultivation state, advancement and progression contracts

Candidate source: `mandate_sim/cultivation/cultivation.py`, `mandate_sim/cultivation/paths.py`.

Database, scheduler/executor, dependencies and observer: unassessed per unit.

- [ ] **R040-L0536-1** · NOT STARTED · Persist one CultivationProfile per living or spiritually active person: person/entity ID, registered anatomy templa…
- [ ] **R040-L0536-2** · NOT STARTED · Do not store a single universal level as the sole authority.
- [ ] **R040-L0536-3** · NOT STARTED · A path state holds path ID, realm node ID, stage, accumulated transformation units, structure IDs, historical prede…
- [ ] **R040-L0536-4** · NOT STARTED · Keep a derived conventional rank for sorting only, with unranked for incomparable paths.
- [ ] **R040-L0536-5** · NOT STARTED · A body's ordinary age, spiritual age, biological condition, soul age and chronological age are distinct.
- [ ] **R040-L0536-6** · NOT STARTED · A gift can change one without changing birth date.
- [ ] **R040-L0536-7** · NOT STARTED · NPC death/ascension releases reservations and resolves all bound entities and inventory.
- [x] **R040-L0536-8** · SOURCE IMPLEMENTED · Cultivation is an activity with real time and material cost and not an unconditional background bonus. _(Evidence: `mandate_sim/cultivation/daily_practice.py` `allocate()`/`settle()`, `mandate_sim/cultivation/seclusion_scheduler.py` `scheduled_seclusion_plans`, `mandate_sim/runtime/tasks.py` `channel_escrow`.)_
- [ ] **R040-L0536-9** · NOT STARTED · A person may practice ordinary skills while incapable of absorbing Qi.
- [ ] **R040-L0538-1** · PARTIALLY IMPLEMENTED · A CultivationTask is a persisted state machine: propose → inspect known method and resource availability → reserve … · annual occupancy and ambient.draw, paid time and practice-history
- [ ] **R040-L0538-2** · PARTIALLY IMPLEMENTED · Reevaluate on depletion, injury, teacher loss, phase change, seclusion expiry, life event or site closure. · annual occupancy and ambient.draw, paid time and practice-history
- [ ] **R040-L0538-3** · PARTIALLY IMPLEMENTED · Reserve energy rate rather than infinite energy; multiple cultivators divide actual available supply according to v… · annual occupancy and ambient.draw, paid time and practice-history
- [ ] **R040-L0538-4** · PARTIALLY IMPLEMENTED · At each settlement compute elapsed effective practice, capped by reserved interval, actual time available, fatigue,… · annual occupancy and ambient.draw, paid time and practice-history
- [ ] **R040-L0538-5** · NOT STARTED · A recipe may transform pools rather than add XP.
- [ ] **R040-L0538-6** · NOT STARTED · At bottleneck, continued practice may yield mastery or purity but does not bypass blocked stage.
- [ ] **R040-L0538-7** · PARTIALLY IMPLEMENTED · Resolve each output independently: retained energy, dissipated energy, transformation progress, condition/strain, i… · annual occupancy and ambient.draw, paid time and practice-history
- [x] **R040-L0538-8** · SOURCE IMPLEMENTED · Keep causal references from settlement to task, method, site, material lots and active laws. _(Evidence: `mandate_sim/runtime/causality_log.py` `record_edge()`, `mandate_sim/cultivation/breakthrough_pipeline.py` `breakthrough_stage_factors`, `mandate_sim/economy/material_provenance.py` `material_lot_events`.)_
- [ ] **R040-L0538-9** · PARTIALLY IMPLEMENTED · Ordinary practice, rest, profession, research and family time compete for finite activity budget. · annual occupancy and ambient.draw, paid time and practice-history
- [ ] **R040-L0540-1** · NOT STARTED · Suggested functions: assess_profile(actor, known_view), estimate_cultivation(actor, method, site, duration), start_…
- [ ] **R040-L0540-2** · NOT STARTED · Estimates are not guarantees.
- [ ] **R040-L0540-3** · NOT STARTED · Observer can see true values and reasons, NPCs see known/estimated values.
- [ ] **R040-L0540-4** · NOT STARTED · Each action returns actual resource deltas, new conditions, progression, event refs and follow-up eligibility.

## 041 — Root, talent, physique and development genetics

Candidate source: `mandate_sim/cultivation/bloodlines.py`, `mandate_sim/cultivation/gift_expression.py`.

Database, scheduler/executor, dependencies and observer: unassessed per unit.

- [ ] **R041-L0544-1** · NOT STARTED · Separate inherited genotype, expressed phenotype, dormant traits, acquired changes, trained aptitude and observed a…
- [ ] **R041-L0544-2** · NOT STARTED · An inherited RootAllele has stable identity, affinity distribution, expression rules, lineage origin and mutation p…
- [ ] **R041-L0544-3** · NOT STARTED · RootInstance: allele refs, active/dormant/damaged state, intake ceiling, purity modifier, sensitivity, adaptability…
- [ ] **R041-L0544-4** · NOT STARTED · Root quality is a vector; single-element focus may outperform five-element breadth in a matching method but is less…
- [ ] **R041-L0544-5** · NOT STARTED · Multiple roots share intake network and can interfere.
- [ ] **R041-L0544-6** · NOT STARTED · Standard classifications (mortal/no root, weak, mixed, true, heavenly, mutated, hidden, evolving, artificial, incom…
- [ ] **R041-L0544-7** · NOT STARTED · A spiritual test is an action using instrument/teacher, calibration, cost, signal range and noisy result; neither c…
- [ ] **R041-L0544-8** · NOT STARTED · Families can decide whether to test, record or disclose results.
- [ ] **R041-L0544-9** · NOT STARTED · False negative, concealed root, late awakening and incorrect public labels are possible.
- [x] **R041-L0546-1** · SOURCE IMPLEMENTED · AptitudeProfile: intake aptitude, comprehension by principle family, learning speed by subject, invention/analogy, … _(Evidence: `mandate_sim/cultivation/genetics_expression.py` `aptitude_profiles`/`aptitude_events`, wired into `breakthrough_pipeline.py` `_aptitude_factor()`.)_
- [ ] **R041-L0546-2** · NOT STARTED · Natural talent modifies learning and available transformations, not every effect.
- [ ] **R041-L0546-3** · NOT STARTED · Skill gained through training can exceed naturally gifted beginner.
- [ ] **R041-L0546-4** · NOT STARTED · A gifted person with bad environment may never develop.
- [ ] **R041-L0546-5** · NOT STARTED · Training can raise realized aptitude toward personal soft ceiling, and lawful transformations may raise ceiling.
- [ ] **R041-L0546-6** · NOT STARTED · Do not let personality, birth class or morality set intrinsic spiritual worth.
- [ ] **R041-L0548-1** · NOT STARTED · ConstitutionDefinition consists of anatomy substitutions, affinities, growth triggers, capacity/tolerance modifiers…
- [ ] **R041-L0548-2** · NOT STARTED · Seed templates as original generic archetypes: Solar Vessel (Yang specialization/imbalance), Frostborn Vessel (cold…
- [ ] **R041-L0548-3** · NOT STARTED · Templates are not fixed classes; new combinations can be constructed through compatible effects and proven fictiona…
- [x] **R041-L0548-4** · SOURCE IMPLEMENTED · Constitution expression can be incomplete, dormant, active, transformed, suppressed or lost. _(Evidence: `mandate_sim/cultivation/gift_expression.py` `gift_expression`, `mandate_sim/cultivation/gift_curses.py` `personal_gifts_curses`.)_
- [ ] **R041-L0548-5** · NOT STARTED · Track cause and actual structural changes rather than append arbitrary power buffs.
- [ ] **R041-L0548-6** · NOT STARTED · Acquired constitutions require specified transformation, resources, condition and knowledge; they are not automatic…
- [ ] **R041-L0548-7** · NOT STARTED · Distinguish inheritable mutation from acquired somatic spiritual change.
- [ ] **R041-L0548-8** · NOT STARTED · Rootless alternatives include ambient field coupling, external vessel cultivation, body-essence conversion, symbiot…
- [ ] **R041-L0548-9** · NOT STARTED · A rootless person is not automatically given these routes: methods must exist and be accessible.

## 042 — Anatomy as a configurable construction system

Candidate source: `mandate_sim/cultivation/anatomy.py`, `mandate_sim/cultivation/meridians.py`.

Database, scheduler/executor, dependencies and observer: unassessed per unit.

- [x] **R042-L0552-1** · SOURCE IMPLEMENTED · Use the template/override architecture of section 12 with named fictional structural components: intake root/interf… _(Evidence: `mandate_sim/cultivation/anatomy.py` `spiritual_anatomies`/`anatomy_links`/`anatomy_coordination`, `mandate_sim/cultivation/anatomy_blueprints.py` `anatomy_plans`.)_
- [ ] **R042-L0552-2** · NOT STARTED · Each has node kind, compatible pools, capacity, throughput, quality, integrity, maintenance, occupancy, prerequisit…
- [ ] **R042-L0552-3** · NOT STARTED · Edges support direction, bandwidth, efficiency, permitted affinity and switching.
- [ ] **R042-L0552-4** · NOT STARTED · Personal graph changes use validated structural actions, not unrestricted graph mutation. construct, expand, refine…
- [ ] **R042-L0552-5** · NOT STARTED · Removed energy must move to compatible reservoir or dissipate; no retained duplicate of removed structure.
- [ ] **R042-L0552-6** · NOT STARTED · A compact mortal template may instantiate nodes lazily when active cultivation begins, with birth traits persisted.
- [ ] **R042-L0552-7** · NOT STARTED · A lost node causes specific path failures, not universal realm deletion unless required.
- [ ] **R042-L0552-8** · NOT STARTED · Alternative body templates support beasts, plants, spirits, ghosts, constructs and artifact vessels with appropriat…
- [ ] **R042-L0552-9** · NOT STARTED · Multiple dantians are real separate pools with shared intake/maintenance limits and affinity restrictions, not repe…
- [ ] **R042-L0552-10** · NOT STARTED · Unstable changes may remain in partial state with follow-up repair.
- [ ] **R042-L0552-11** · NOT STARTED · Optional sealed or transplanted spiritual organs require valid consent/ownership and fictional transformation rule;…
- [ ] **R042-L0554-1** · NOT STARTED · Anatomy quality is capacity, throughput, loss, purity compatibility, structural coherence, resilience, load, flexib…
- [x] **R042-L0554-2** · SOURCE IMPLEMENTED · Foundation quality is aggregate descriptive vector derived from relevant nodes, not a single stat that double-count… _(Evidence: `mandate_sim/cultivation/breakthrough_pipeline.py` `ReadinessReport`/`StageFactor` aggregating `_anatomy_factor()`, `_aptitude_factor()`, `_body_factor()`, `_resonance_factor()`, `_gift_curse_factor()`, `_karma_factor()`.)_
- [ ] **R042-L0554-3** · NOT STARTED · Keep construction milestones and original material signature so later methods can identify incompatibilities.
- [ ] **R042-L0554-4** · NOT STARTED · Build AnatomySnapshot for observer, including topology, active routes, pool quantities, missing/damaged structures,…
- [ ] **R042-L0554-5** · NOT STARTED · When multiple methods want the same route, scheduler allocates throughput in stable order or fair shares; simultane…
- [ ] **R042-L0554-6** · NOT STARTED · No automatically regenerated reserves from unused empty slots.

## 043 — Spiritual energies, fields, resonance and transformations

Candidate source: `mandate_sim/cultivation/energy.py`, `mandate_sim/world/fields.py`.

Database, scheduler/executor, dependencies and observer: unassessed per unit.

- [ ] **R043-L0558-1** · PARTIALLY IMPLEMENTED · Implement EnergyType, EnergyLot or pooled energy quantity by type, and FieldState. · ambient.open_cycle, conversion, draw and energy-exchanges
- [ ] **R043-L0558-2** · PARTIALLY IMPLEMENTED · Start with ambient Qi, neutral refined Qi, five elemental types (wood, fire, earth, metal, water), Yin, Yang, body … · ambient.open_cycle, conversion, draw and energy-exchanges
- [ ] **R043-L0558-3** · NOT STARTED · Not all are enabled/accessible in every world.
- [ ] **R043-L0558-4** · NOT STARTED · Intent, karma and faith may be information/obligation fields instead of interchangeable joules; resource dimension …
- [ ] **R043-L0558-5** · NOT STARTED · Avoid treating a debt or belief as free physical fuel.
- [ ] **R043-L0558-6** · PARTIALLY IMPLEMENTED · Types have units, allowed origins, affinity, storage/containment rules, purity, density, phase, contamination, deca… · ambient.open_cycle, conversion, draw and energy-exchanges
- [ ] **R043-L0558-7** · PARTIALLY IMPLEMENTED · Ambient field is a per-region/patch supply and regen flux; a spring, vein, ley junction, celestial cycle, living pr… · ambient.open_cycle, conversion, draw and energy-exchanges
- [ ] **R043-L0558-8** · NOT STARTED · A higher spiritual grade changes usable quality and compatibility, not arbitrarily multiplies all quantity.
- [ ] **R043-L0558-9** · PARTIALLY IMPLEMENTED · Conversion uses a declared ratio with cost/byproduct/loss and source; store quantities before/after. · ambient.open_cycle, conversion, draw and energy-exchanges
- [ ] **R043-L0558-10** · PARTIALLY IMPLEMENTED · Mixing incompatible affinities can reduce usable purity, create lawful byproduct, consume stabilizer or produce a s… · ambient.open_cycle, conversion, draw and energy-exchanges
- [x] **R043-L0558-11** · SOURCE IMPLEMENTED · ResonanceRule supports favorable combinations, directional transforms, dissonance, shielding and environmental modi… _(Evidence: `mandate_sim/cultivation/energy_resonance.py` `energy_resonance_states` `resonant`/`balanced`/`dissonant`/`overloaded` regimes, wired into `breakthrough_pipeline.py` `_resonance_factor()`.)_
- [ ] **R043-L0558-12** · PARTIALLY IMPLEMENTED · Seed examples: compatible Water structure reduces transfer loss; balanced Yin/Yang input permits a neutral refineme… · ambient.open_cycle, conversion, draw and energy-exchanges
- [ ] **R043-L0558-13** · NOT STARTED · All are fictional game definitions.
- [x] **R043-L0560-1** · SOURCE IMPLEMENTED · Spiritual density changes with consumption, seasonal tides, vein movement, formation collection, disasters, ley con… _(Evidence: `mandate_sim/world/era_dynamics.py` `spiritual_tide_cycles` wired into `domain_equilibrium.py`, `mandate_sim/world/fields.py` `field_flux`, `mandate_sim/cultivation/ambient.py` `ambient_cycles`.)_
- [ ] **R043-L0560-2** · PARTIALLY IMPLEMENTED · Maintain actual local competition: a large sect can deplete a small vein, a closed formation stores rather than cre… · ambient_cycles, ambient_exchanges, fields.flux and ambient-field
- [x] **R043-L0560-3** · SOURCE IMPLEMENTED · Use distinct stock, capacity and rate. · ambient_cycles separates remaining, capacity and rate in open_cycle and ambient-field
- [ ] **R043-L0560-4** · PARTIALLY IMPLEMENTED · EnergyExchange fields source, destination, type, amount, loss, law, transaction, tick. · ambient_cycles, ambient_exchanges, fields.flux and ambient-field
- [x] **R043-L0560-5** · SOURCE IMPLEMENTED · A storage vessel may leak, become saturated, refuse affinity or change state when empty. — Evidence: `mandate_sim/cultivation/vessel_custody.py` `energy_vessels` + `vessel_charge_logs` applies annual `AMBIENT_LEAK`, `CRACKED_VENT`, `RECHARGE`, and transitions cleanly to `empty`/`cracked`.
- [x] **R043-L0560-6** · SOURCE IMPLEMENTED · Add spirit-stone charge as separate from material weight/price; empty stones may remain objects. — Evidence: `mandate_sim/cultivation/vessel_custody.py` `energy_vessels` stores `physical_weight_g` separately from `current_charge`/`max_charge` and retains `status='empty'` shells in custody.
- [ ] **R043-L0560-7** · NOT STARTED · Define optional nonlocal energy transport as a real link with capacity and toll, not global teleportation of invent…
- [ ] **R043-L0560-8** · PARTIALLY IMPLEMENTED · Observer commands show field flux, source attribution, regional surplus/deficit, consumers and transformations. · ambient_cycles, ambient_exchanges, fields.flux and ambient-field
- [ ] **R043-L0560-9** · NOT STARTED · Keep rare energy discovery separate from existence: mortals may observe a strange effect without knowing what energ…

## 044 — Realm mechanics: conventional progression plus genuine alternatives

Candidate source: `mandate_sim/cultivation/paths.py`, `mandate_sim/cultivation/cultivation.py`.

Database, scheduler/executor, dependencies and observer: unassessed per unit.

- [x] **R044-L0564-1** · SOURCE IMPLEMENTED · Keep the default hierarchy and lifespans from section 13. _(Evidence: `mandate_sim/cultivation/realm_catalog.py` `REALM_DEFAULTS` & `realm_definitions` canonical ranks `0..9` with `ceiling_age` defaults.)_
- [ ] **R044-L0564-2** · NOT STARTED · The following are proposed stage contracts; realm nodes use entry_gates, stage_milestones, required_structures, tra…
- [ ] **R044-L0564-3** · NOT STARTED · Early/middle/late/peak are standard display subdivisions; allow path-specific substage counts and optional perfecti…
- [x] **R044-L0564-4** · SOURCE IMPLEMENTED · Do not assign universal fixed years-to-level. _(Evidence: `mandate_sim/cultivation/breakthrough_pipeline.py` `evaluate_candidate()` scores readiness from live qi, body, technique, anatomy, foundation, and preparation factors rather than fixed elapsed years.)_
- [x] **R044-L0564-5** · SOURCE IMPLEMENTED · Advance only when the chosen gate and resources permit it. _(Evidence: `mandate_sim/cultivation/advancement.py` `plan()`/`resolve()`, `mandate_sim/cultivation/foundations.py` `Gate`.)_
- [x] **R044-L0564-6** · SOURCE IMPLEMENTED · Mortal can pursue ordinary martial or professional growth independently. _(Evidence: `mandate_sim/society/combat_schools.py` `martial_schools`, `mandate_sim/economy/artisan_apprentices.py`, `mandate_sim/economy/crafting_engine.py`.)_
- [ ] **R044-L0564-7** · NOT STARTED · Body Tempering is optional for paths with compatible entry.
- [ ] **R044-L0564-8** · NOT STARTED · Qi Condensation establishes a stable intake and first reserve, then improves purity, capacity and control.
- [x] **R044-L0564-9** · SOURCE IMPLEMENTED · Foundation Establishment chooses network topology, reservoir geometry, balance and future growth slots; a flawed st… _(Evidence: `mandate_sim/cultivation/foundation_audits.py` `foundation_audit_logs` tracks `solid`/`flawed`/`fractured` foundation integrity wired directly into `breakthrough_pipeline.py` `_foundation_audit_factor()`.)_
- [ ] **R044-L0564-10** · NOT STARTED · Golden Core assembles nucleus/shell/intent components; choices include single or multi-affinity, internal formation…
- [ ] **R044-L0564-11** · NOT STARTED · Nascent Soul converts/extends core into a soul vessel with consciousness continuity and anchor; independence limite…
- [ ] **R044-L0564-12** · NOT STARTED · Soul Formation improves perception and spiritual integration; split/merge or projected presence are distinct struct…
- [ ] **R044-L0564-13** · NOT STARTED · Void Refinement requires known boundary/space law and appropriate structure; benefits may include stable pocket sto…
- [ ] **R044-L0564-14** · NOT STARTED · Dao Integration embodies selected principle set; each embedded principle consumes compatible capacity and introduce…
- [x] **R044-L0564-15** · SOURCE IMPLEMENTED · Tribulation Transcendence requires completing relevant trial stages and repairing/settling resulting transformation… _(Evidence: `mandate_sim/cultivation/sect_tribulation_preps.py` `tribulation_prep_logs` & `mandate_sim/cultivation/tribulation_logs.py` `tribulation_records` wired into `breakthrough_pipeline.py`.)_
- [ ] **R044-L0564-16** · NOT STARTED · Great Ascension reaches local-law eligibility; remaining in world may require maintenance, voluntary delay or speci…
- [x] **R044-L0564-17** · SOURCE IMPLEMENTED · True Immortal is recorded boundary state unless configured permitted return. _(Evidence: `mandate_sim/cultivation/frontier_realms.py` `ascension_departures`, `mandate_sim/cultivation/visitors.py` `upper_visitors`.)_
- [x] **R044-L0564-18** · SOURCE IMPLEMENTED · No automatic full simulation of upper universe; preserve existing one-world decision. _(Evidence: single SQLite world DB in `mandate.py`; departures recorded as boundary rows in `ascension_departures`.)_
- [ ] **R044-L0566-1** · NOT STARTED · Support realm entry, middle, peak, perfection, partial_transformation, regressed, sealed, abandoned states.
- [ ] **R044-L0566-2** · NOT STARTED · Perfection is optional structural achievement, not mandatory grind; higher initial quality may increase later flexi…
- [x] **R044-L0566-3** · SOURCE IMPLEMENTED · Realm aliases and ranks are culture-specific. — Evidence: `mandate_sim/cultivation/realm_catalog.py` (`realm_aliases`, `resolve_realm()`) maps cultural naming alternatives to canonical ranks without duplicating tiers.
- [ ] **R044-L0566-4** · NOT STARTED · An observer mapping to conventional equivalents may show comparison ranges and explicit unknowns.
- [ ] **R044-L0566-5** · NOT STARTED · PathDefinition declares eligible species/anatomy, source energy, progress unit, entry gate, DAG of realm structures…
- [x] **R044-L0566-6** · SOURCE IMPLEMENTED · A newly discovered path must have at least one reachable functional transition; later nodes can be unknown rather t… _(Evidence: `mandate_sim/cultivation/realm_discoveries.py` `discovered_realm_paths` wired into `breakthrough_pipeline.py` `_composite_and_path_factor()`.)_
- [x] **R044-L0566-7** · SOURCE IMPLEMENTED · The engine permits discovery of a structural milestone and validated transition to extend graph. _(Evidence: `mandate_sim/cultivation/realm_discoveries.py` `discovered_realm_paths` validates `path_digest UNIQUE` and advances `hypothesis`→`trialed`→`verified`.)_
- [ ] **R044-L0566-8** · NOT STARTED · PathTransition may retain, transform, suppress or dismantle previous structures, with explicit cost and retained ma…
- [ ] **R044-L0566-9** · NOT STARTED · No resetting level without explanation.
- [ ] **R044-L0566-10** · NOT STARTED · A path may terminate at a dead end or become inaccessible if a resource disappears; advancement is not guaranteed f…
- [ ] **R044-L0568-1** · NOT STARTED · Initial path families: orthodox Qi, body refinement, soul refinement, sword/intent discipline, elemental specialist…
- [ ] **R044-L0568-2** · NOT STARTED · Some are disciplines of an existing path until real structural gates distinguish them; do not make every theme a fr…
- [ ] **R044-L0568-3** · NOT STARTED · Example body path advances via tissue/structure and essence conversion; soul path via vessel/coherence/anchor; arti…
- [x] **R044-L0568-4** · SOURCE IMPLEMENTED · Time path uses duration/sequence/aging effects capped by the law, no retroactive edits or rewind of canonical histo… _(Evidence: `mandate_sim/runtime/causality_log.py` monotonic digest chain, `mandate_sim/tools/archive_bundles.py` hash-chained manifests.)_
- [ ] **R044-L0568-5** · NOT STARTED · Space path uses valid destinations/links, capacity and barriers.
- [ ] **R044-L0568-6** · NOT STARTED · Multiple paths compete for time, energy, anatomy and conceptual compatibility.
- [ ] **R044-L0568-7** · NOT STARTED · PathConflict can produce shared bottleneck, unstable pool, reduced capacity, incompatible vow, or maintenance load.
- [ ] **R044-L0568-8** · NOT STARTED · Synchronization methods, separate reservoirs, scheduled practice, mediator principle or abandoning a path can resol…

## 045 — Bottlenecks, quality and breakthrough pipeline

Candidate source: `mandate_sim/cultivation/tribulations.py`, `mandate_sim/cultivation/foundations.py`.

Database, scheduler/executor, dependencies and observer: unassessed per unit.

- [ ] **R045-L0572-1** · PARTIALLY IMPLEMENTED · Bottleneck taxonomy: insufficient retained progress; structural capacity; missing node; damaged route; low purity; … · advancement.plan and resolve, breakthrough_plans, bottlenecks and breakthrough-plans
- [ ] **R045-L0572-2** · PARTIALLY IMPLEMENTED · Keep actual requirement and actor's current diagnosis distinct. · advancement.plan and resolve, breakthrough_plans, bottlenecks and breakthrough-plans
- [ ] **R045-L0572-3** · NOT STARTED · A failed estimate may misidentify cause.
- [ ] **R045-L0572-4** · PARTIALLY IMPLEMENTED · Diagnostics should suggest only known candidate remedies for NPC; observer can inspect authoritative blockers. · advancement.plan and resolve, breakthrough_plans, bottlenecks and breakthrough-plans
- [ ] **R045-L0572-5** · PARTIALLY IMPLEMENTED · A person stuck at peak may choose cheaper imperfect route, wait for resources, switch site, request teacher, resear… · advancement.plan and resolve, breakthrough_plans, bottlenecks and breakthrough-plans
- [x] **R045-L0572-6** · SOURCE IMPLEMENTED · A BreakthroughPlan records target, method, prior structures, reservations, intended quality, preparations, duration… _(Evidence: `mandate_sim/cultivation/advancement.py` `breakthrough_plans`, `mandate_sim/cultivation/breakthrough_pipeline.py` `breakthrough_assessments`/`breakthrough_stage_factors`.)_
- [x] **R045-L0572-7** · SOURCE IMPLEMENTED · Steps: gate check → prepare site/resources → begin transformation (reserve) → settle stages and mandatory trial → o… _(Evidence: `breakthrough_pipeline.evaluate_candidate()` -> `tribulations.attempt()` -> `causality_log.record_edge()` + `advancement.plan()`/`resolve()`.)_ Additional evidence: `breakthrough_pipeline.assess_for_attempt` now obtains current-year, current-realm evidence for actual trial candidates without the former top-24 restriction.
- [x] **R045-L0572-8** · SOURCE IMPLEMENTED · Hard gates cannot be bypassed by luck. _(Evidence: `mandate_sim/cultivation/advancement.py` `barrier()`/`plan()`/`resolve()`, `mandate_sim/cultivation/foundations.py` `Gate`.)_
- [x] **R045-L0572-9** · SOURCE IMPLEMENTED · Conditional success can use seeded draws with a bounded score based on readiness, compatibility, comprehension, sta… _(Evidence: `breakthrough_pipeline.py` `evaluate_candidate()` + `tribulations.py` `attempt()` deterministic seeded draw.)_
- [ ] **R045-L0572-10** · PARTIALLY IMPLEMENTED · Example provisional formula: readiness = weighted mean of normalized valid factors (0..1); success probability = si… — Evidence: `mandate_sim/cultivation/breakthrough_pipeline.py` `evaluate_candidate()` aggregates 18 auditable `StageFactor` entries into bounded integer `preparation`, `debt`, and `success` scores. Current assessment normalizes progress to the realm bottleneck, uses actual personal foundation integrity/strain, and avoids double-counting personal observations or all-time local incident records.
- [ ] **R045-L0572-11** · PARTIALLY IMPLEMENTED · Use separately configured quality and failure-severity distribution. · trial_stages.settle, trial_judgments, trial_milestones and trial-stages
- [ ] **R045-L0572-12** · NOT STARTED · Do not treat coefficients as empirical.
- [ ] **R045-L0572-13** · PARTIALLY IMPLEMENTED · Outcome taxonomy: perfect, successful, flawed, partial, ordinary failure, regression, spiritual deviation, foundati… · trial_stages.settle, trial_judgments, trial_milestones and trial-stages
- [x] **R045-L0572-14** · SOURCE IMPLEMENTED · Every outcome has costs, actual retained transformations, future condition changes and recoverability. _(Evidence: `mandate_sim/cultivation/trial_stages.py` `trial_judgments`/`trial_milestones`, `mandate_sim/cultivation/tribulations.py` `breakthrough_attempts`.)_
- [ ] **R045-L0572-15** · PARTIALLY IMPLEMENTED · Recovery can be a long task with scarce resources or permanent limitations. · trial_stages.settle, trial_judgments, trial_milestones and trial-stages
- [ ] **R045-L0572-16** · NOT STARTED · Rebuilding must explicitly dismantle/reconfigure prior structures; preserve learned knowledge while losing incompat…
- [ ] **R045-L0572-17** · PARTIALLY IMPLEMENTED · Allow postponement and incremental optional milestones. · trial_stages.settle, trial_judgments, trial_milestones and trial-stages
- [ ] **R045-L0574-1** · PARTIALLY IMPLEMENTED · Tribulation TrialDefinition: trigger realm/path/structural load, allowed supernatural challenge types, phases, envi… · trial_stages.evaluate and observe, trial_signals and personal_evidence
- [ ] **R045-L0574-2** · PARTIALLY IMPLEMENTED · Types include celestial resonance, soul coherence, elemental balance, spatial boundary, karma obligations, Dao cont… · trial_stages.evaluate and observe, trial_signals and personal_evidence
- [ ] **R045-L0574-3** · NOT STARTED · Challenge behavior is a fictional rule evaluator, not real-world ordeal.
- [ ] **R045-L0574-4** · PARTIALLY IMPLEMENTED · Preparation actions include acquiring compatible spiritual materials, choosing eligible site, studying a known prin… · trial_stages.evaluate and observe, trial_signals and personal_evidence
- [ ] **R045-L0574-5** · PARTIALLY IMPLEMENTED · Distinguish direct protection and assistance from completing another's personal comprehension. · trial_stages.evaluate and observe, trial_signals and personal_evidence
- [ ] **R045-L0574-6** · PARTIALLY IMPLEMENTED · Other entities can observe trial signals when in range; observer receives actual trial summary. · trial_stages.evaluate and observe, trial_signals and personal_evidence
- [ ] **R045-L0574-7** · NOT STARTED · A rare trial can reveal evidence about hidden law; rewards only from validated transformations, released resources …
- [ ] **R045-L0574-8** · NOT STARTED · Heavenly policy can select permitted trial variants but not invent new penalties or arbitrarily save favorite indiv…

## 046 — Spiritual experience, mind, learning and mastery

Candidate source: `mandate_sim/cultivation/mentorship.py`, `mandate_sim/population/expertise.py`.

Database, scheduler/executor, dependencies and observer: unassessed per unit.

- [ ] **R046-L0578-1** · NOT STARTED · Mastery is per person and immutable technique version: learned chapter mask, theoretical understanding, fluency, pr…
- [ ] **R046-L0578-2** · NOT STARTED · Suggested display ranks unlearned, initiate, minor attainment, major attainment, proficient, mastery, perfection, g…
- [ ] **R046-L0578-3** · NOT STARTED · These labels are not automatic unlocks by XP.
- [ ] **R046-L0578-4** · NOT STARTED · Define task-specific mastery increments from time, challenge fit, actual result, instructional quality, existing pr…
- [ ] **R046-L0578-5** · NOT STARTED · Independent fields may improve unevenly.
- [ ] **R046-L0578-6** · NOT STARTED · A great theoretician can explain but lack practice; a skilled practitioner may be unable to teach.
- [ ] **R046-L0578-7** · NOT STARTED · Transfers between related versions use explicit common components and compatibility, not total carryover.
- [ ] **R046-L0578-8** · NOT STARTED · Neglect may reduce fluency but not erase all knowledge; severe soul damage can affect stored memories via known rul…
- [ ] **R046-L0578-9** · NOT STARTED · Practice routines can focus on efficiency, precision, reliability, compatibility or teaching.
- [x] **R046-L0578-10** · SOURCE IMPLEMENTED · A mundane technique uses abstract game effects and no realistic fighting instruction. _(Evidence: abstract tokens in `mandate_sim/cultivation/technique_compiler.py`, `mandate_sim/society/combat_schools.py`.)_
- [x] **R046-L0578-11** · SOURCE IMPLEMENTED · All martial arts design is fictional. _(Evidence: fictional styles/curricula in `combat_schools.py`, `martial_curricula.py`, `personal_styles.py`.)_
- [ ] **R046-L0580-1** · NOT STARTED · InsightEvent has actor, phenomenon, observation refs, interpretation, principle candidate, depth change, confidence…
- [ ] **R046-L0580-2** · NOT STARTED · Enlightenment can be triggered by actual study, practice, nature, teaching, art, relationships, reflection, failure…
- [ ] **R046-L0580-3** · NOT STARTED · Opportunity requires relevant prior knowledge or observable new evidence.
- [ ] **R046-L0580-4** · NOT STARTED · Comprehension can plateau, be mistaken, combine insights or be recontextualized.
- [ ] **R046-L0580-5** · NOT STARTED · HeartDemonCondition is optional fictional metaphysical conflict: origin in recorded incompatible commitments/belief…
- [x] **R046-L0580-6** · SOURCE IMPLEMENTED · Do not equate this game mechanic with real psychiatric illness. _(Evidence: fictional heart trials in `mandate_sim/cultivation/inner_life.py` `heart_trials`/`heart_changes`.)_
- [ ] **R046-L0580-7** · NOT STARTED · Reflection, reconciliation, changing personal Dao, support or time can alter condition if rule permits; not all gri…
- [ ] **R046-L0580-8** · NOT STARTED · Spiritual focus, fatigue and attention influence training interval; normal life and relationships remain legitimate…
- [ ] **R046-L0582-1** · NOT STARTED · Dao graph seed families: five elements; Yin/Yang; body; life/death; soul; consciousness; intent; sword; space; time…
- [ ] **R046-L0582-2** · NOT STARTED · Principles within each are typed and parameterized; e.g., Water: flow, adaptation, continuity, pressure as abstract…
- [ ] **R046-L0582-3** · NOT STARTED · Maintain separate ontological law, discovered principle, individual interpretation and public doctrine.
- [ ] **R046-L0582-4** · PARTIALLY IMPLEMENTED · Depth awareness→understanding→application→insight/intent→manifestation→domain→integration→transcendence requires ev… — Evidence: `mandate_sim/cultivation/dao_synthesis.py` `dao_principle_mastery` tracks 6 stages (`awareness` through `integration`); `manifestation`/`domain`/`transcendence` transitions remain pending.
- [ ] **R046-L0582-5** · NOT STARTED · Personal Dao formation selects known principles and a coherent philosophy; derive mechanical affordances/constraint…
- [ ] **R046-L0582-6** · NOT STARTED · Competing interpretations can be equally viable.
- [x] **R046-L0582-7** · SOURCE IMPLEMENTED · Dao synthesis searches actual permitted composition of parent principles; mechanically equivalent results are alias… — Evidence: `mandate_sim/cultivation/dao_synthesis.py` `COMPATIBLE_PAIRS` + `_canonical_digest()` aliases equivalent ordered principle pairs without merging personal histories.
- [ ] **R046-L0582-8** · NOT STARTED · Domain modifies permitted local fields within bounded scope, with activation cost, duration, coverage, upkeep, inte…
- [ ] **R046-L0582-9** · NOT STARTED · No global overwrite via local domain.
- [ ] **R046-L0582-10** · NOT STARTED · DaoFragment/imprint/fruit are physical or spiritual vessels carrying limited knowledge/effect, not automatic maximu…
- [ ] **R046-L0582-11** · NOT STARTED · Dao monuments, paintings, musical artifacts and teaching sites can preserve a specific impression where the law all…
- [ ] **R046-L0582-12** · NOT STARTED · Observer sees actual sources and interpretive branches; actor sees only what they learned.

## 047 — Open-ended technique invention, manuscript engineering and research

Candidate source: `mandate_sim/cultivation/technique_forms.py`, `mandate_sim/research.py`.

Database, scheduler/executor, dependencies and observer: unassessed per unit.

- [x] **R047-L0586-1** · SOURCE IMPLEMENTED · The technique DSL in section 15 remains authoritative; extend through typed operators rather than free model-writte… _(Evidence: `mandate_sim/cultivation/technique_compiler.py` `technique_manifests` compiles breathing/circulation/concentration forms into versioned JSON manifests with SHA-256 digests.)_
- [ ] **R047-L0586-2** · NOT STARTED · Additional game-only ops: Measure (observable field signal), Attune (known compatible signature), TransformStructur…
- [ ] **R047-L0586-3** · NOT STARTED · Each registered op declares allowed target types, input/output dimensions, preconditions, cost expression, limits, …
- [x] **R047-L0586-4** · SOURCE IMPLEMENTED · No arbitrary script execution, external code, real fighting or medical procedure. _(Evidence: `mandate_sim/cultivation/technique_compiler.py` bounded token compiler, zero `eval`/`exec`.)_
- [ ] **R047-L0586-5** · NOT STARTED · Technique categories expand to cultivation scripture, refinement, soul training, abstract martial ability, movement…
- [ ] **R047-L0586-6** · NOT STARTED · A full scripture is curriculum plus ordered progression routes and components, not a single ability.
- [ ] **R047-L0586-7** · NOT STARTED · Each category has distinct evaluation metrics and effect families.
- [x] **R047-L0586-8** · SOURCE IMPLEMENTED · Keep user-designed technique interface later; NPCs must use the same compiled representation now. _(Evidence: `mandate_sim/cultivation/technique_compiler.py` `technique_manifests` & `mandate_sim/cultivation/technique_invention.py` `technique_drafts` compile NPC techniques using the canonical schema.)_
- [ ] **R047-L0588-1** · NOT STARTED · TechniqueComponent is a reusable learned operator pattern with principle refs, prerequisites, compatibility ports, …
- [x] **R047-L0588-2** · SOURCE IMPLEMENTED · Chapter may teach one or more components, provide parameter bounds or explain next gate. _(Evidence: `mandate_sim/cultivation/scripture_transmission.py` `transmission_events.chapters_bitmask` tracks per-chapter transmission gated by trust.)_
- [ ] **R047-L0588-3** · NOT STARTED · Curriculum graph has prerequisites, optional variants, branch choices and practical exercises.
- [x] **R047-L0588-4** · SOURCE IMPLEMENTED · TechniqueVersion immutable; derivative links with source access, component contribution and actual change. _(Evidence: `mandate_sim/cultivation/technique_invention.py` `technique_drafts` `parent_manifest`, `mandate_sim/cultivation/technique_compiler.py` `technique_manifests`.)_
- [ ] **R047-L0588-5** · NOT STARTED · Creation methods: independent discovery, parameter refinement, simplification, specialization, component borrowing,…
- [ ] **R047-L0588-6** · NOT STARTED · A researcher selects known components with heuristic search over compatible ports; alternative candidates scored by…
- [x] **R047-L0588-7** · SOURCE IMPLEMENTED · The optional model can propose a typed candidate but cannot create unknown rule access or assign success. _(Evidence: `mandate_sim/society/llm_budget_ledger.py` `llm-advice-enabled` defaults to `0`; `technique_invention.py` & `technique_compiler.py` validate deterministically without LLM authority.)_
- [x] **R047-L0588-8** · SOURCE IMPLEMENTED · Evaluate candidates through the law compiler; invalid ones become rejected hypotheses or incomplete research, not r… _(Evidence: `mandate_sim/cultivation/technique_compiler.py` `technique_compile_diagnostics` records `info`/`warning`/`error` diagnostics; `technique_invention.py` marks rejected candidates `discarded`.)_
- [ ] **R047-L0588-9** · NOT STARTED · A successful revision must change something meaningful (efficiency, reliability, applicability, cost, limits, struc…
- [ ] **R047-L0588-10** · NOT STARTED · Grade is a vector (reach, quality, versatility, efficiency, reliability, complexity, prerequisites, reproducibility…
- [ ] **R047-L0588-11** · NOT STARTED · An excellent low-grade method can remain best for a mortal/rare constitution.
- [ ] **R047-L0588-12** · NOT STARTED · Increased grade does not itself affect mechanics.
- [ ] **R047-L0590-1** · NOT STARTED · Research actions: formulate question, collect prior literature, request access, acquire samples, select instruments…
- [x] **R047-L0590-2** · SOURCE IMPLEMENTED · ResearchProject contains hypotheses, known-source versions, researcher/team skills, funding, target objective, stag… — Evidence: `mandate_sim/institutions/research_teams.py` (`research_projects`, `research_project_members`) tracks hypothesis, domain, funding debited from `settlement_economy.treasury`, stage (`proposed`/`experimenting`/`validated`/`abandoned`), and team roles.
- [x] **R047-L0590-3** · SOURCE IMPLEMENTED · Research can be group collaboration where each contributor must actually know their part. _(Evidence: `mandate_sim/institutions/research_teams.py` `research_project_members` stores `lead`/`assistant`/`scribe` roles per `research_team_projects`.)_
- [ ] **R047-L0590-4** · NOT STARTED · Negative results may be useful knowledge.
- [ ] **R047-L0590-5** · NOT STARTED · Discovering a new principle requires evidence linked to actual law behavior; the engine may allow a wrong hypothesi…
- [ ] **R047-L0590-6** · NOT STARTED · Confidence accumulates from distinct evidence, not repetitions of the same claim.
- [ ] **R047-L0590-7** · NOT STARTED · Publication spreads to actual recipients via teachers, books, auctions, messenger or permitted spiritual transmissi…
- [ ] **R047-L0590-8** · NOT STARTED · Research ownership, priority disputes, plagiarism claims, secrecy and licensing are social states, not automatic tr…
- [ ] **R047-L0590-9** · NOT STARTED · Knowledge archives remain useful after author's death only if actual vessels or trained recipients survive.
- [ ] **R047-L0590-10** · NOT STARTED · Simulated experiments are core gameplay; software test execution is deferred by sprint policy.
- [x] **R047-L0592-1** · SOURCE IMPLEMENTED · KnowledgeVessel has medium (oral, paper, jade-like fictional imprint, mural, artifact spirit, monument, sealed inhe… _(Evidence: `mandate_sim/cultivation/manuscript_writing.py` `manuscript_editions`, `mandate_sim/cultivation/jade_slips.py`, `mandate_sim/cultivation/dao_pavilions.py` `dao_pavilion_steles`, `mandate_sim/institutions/scripture_editions.py`.)_
- [ ] **R047-L0592-2** · NOT STARTED · Copy may be faithful, partial, corrupted, annotated or translated.
- [ ] **R047-L0592-3** · NOT STARTED · Degradation affects specific chapters; reconstruction must use actual remaining components and known principles.
- [ ] **R047-L0592-4** · NOT STARTED · Distinguish possession from comprehension; an unread book does not teach all techniques, and a translated copy may …
- [ ] **R047-L0592-5** · NOT STARTED · A teacher has capacity and lesson time; apprentice can progress through chapter graph, practice and examination.
- [x] **R047-L0592-6** · SOURCE IMPLEMENTED · TransmissionEvent includes source, recipient, version, chapters, success, elapsed time, costs and trust/permissions… — Evidence: `mandate_sim/cultivation/scripture_transmission.py` (`transmission_events`) records `teacher`, `recipient`, `subject_version`, `chapters_bitmask`, `cost_paid`, `trust_snapshot` (from `social_ties`), and `outcome` (`completed`/`partial`/`denied_trust`).
- [ ] **R047-L0592-7** · NOT STARTED · Spiritual inheritance transfer only if corresponding supernatural law supports limited imprint storage and recipien…
- [ ] **R047-L0592-8** · NOT STARTED · A sect can build nested vault access, common curriculum and secret manuals.
- [ ] **R047-L0592-9** · NOT STARTED · The engine stores true provenance now; extended historical presentation, era analysis and long-horizon validation a…
- [ ] **R047-L0592-10** · NOT STARTED · Never fill missing ancestry with generated lore.

## 048 — Seclusion, schedules, spiritual conditions and immortality

Candidate source: `mandate_sim/cultivation/continuity.py`, `mandate_sim/runtime/reservations.py`.

Database, scheduler/executor, dependencies and observer: unassessed per unit.

- [x] **R048-L0596-1** · SOURCE IMPLEMENTED · SeclusionPlan goal, site, duration/end condition, active technique, reserve supplies, maximum cost, accepted interr… _(Evidence: `mandate_sim/cultivation/retreats.py` `seclusion_plans`, `mandate_sim/cultivation/seclusion_scheduler.py` `scheduled_seclusion_plans`/`scheduled_seclusion_interruptions`.)_
- [ ] **R048-L0596-2** · PARTIALLY IMPLEMENTED · Goals: accumulation, purity, repair, mastery, Dao comprehension, foundation redesign, bloodline awakening, aging mi… · dao.opportunity, retreats.supply and close, seclusion_plans and seclusion-periods
- [ ] **R048-L0596-3** · PARTIALLY IMPLEMENTED · Site has actual space, ownership, field capacity and protection/maintenance. · dao.opportunity, retreats.supply and close, seclusion_plans and seclusion-periods
- [ ] **R048-L0596-4** · PARTIALLY IMPLEMENTED · Settle partial intervals if a material or energy regime changes. · dao.opportunity, retreats.supply and close, seclusion_plans and seclusion-periods
- [x] **R048-L0596-5** · SOURCE IMPLEMENTED · A secluded NPC is not immune to age, obligations, site failures or significant world events. _(Evidence: `mandate_sim/cultivation/seclusion_scheduler.py` checks `formation_networks` `'collapsed'` -> `'FORMATION_FAILURE'`, `household_budgets` distress, and `people.death`.)_
- [x] **R048-L0596-6** · SOURCE IMPLEMENTED · Interruption policy: emergency (forced), accepted event, objective fulfilled, resource exhaustion, deadline, condit… _(Evidence: `mandate_sim/cultivation/seclusion_scheduler.py` `scheduled_seclusion_interruptions`, `mandate_sim/cultivation/retreats.py` `close()`.)_
- [ ] **R048-L0596-7** · PARTIALLY IMPLEMENTED · Resume after recovery with remaining actual reservations. · dao.opportunity, retreats.supply and close, seclusion_plans and seclusion-periods
- [ ] **R048-L0596-8** · NOT STARTED · Group practice is explicit allocation of compatible time and energy between willing participants; mutual benefit mu…
- [ ] **R048-L0596-9** · NOT STARTED · Ordinary rest/recovery remains required unless lawful alternative exists.
- [ ] **R048-L0598-1** · PARTIALLY IMPLEMENTED · SpiritualCondition tracks affected structure/pool, severity, progression rate, causal refs, visibility/diagnosis, i… · conditions.change and decay, spiritual_conditions, spiritual-condition
- [ ] **R048-L0598-2** · NOT STARTED · Types: root dormancy, fractured core, clogged fictional meridians, depleted essence, unstable foundation, discordan…
- [ ] **R048-L0598-3** · NOT STARTED · Diagnosis consumes access/time/instrument and returns evidence.
- [ ] **R048-L0598-4** · NOT STARTED · Treatment via fictional recipe, healing art, rest, source replacement, repair, controlled path transition or specia…
- [ ] **R048-L0598-5** · NOT STARTED · Treatment can partially work, fail or produce side effects; no real health advice.
- [ ] **R048-L0598-6** · NOT STARTED · Permanent impairment may inspire a new method.
- [ ] **R048-L0598-7** · NOT STARTED · A physician's learned knowledge is separate from innate healing power.
- [ ] **R048-L0598-8** · NOT STARTED · Model aging by life-essence/structure aging curve and age limit, rather than repeated additive years every tick.
- [ ] **R048-L0598-9** · NOT STARTED · Longevity interventions have finite budgets, diminishing or law-dependent effects, possible aging displacement and …
- [ ] **R048-L0598-10** · NOT STARTED · A mortal's normal lifespan, realm cap, remaining life essence and forecasted lifespan are distinct and uncertain to…
- [ ] **R048-L0598-11** · NOT STARTED · Alternative immortality: stable long-lived body, preserved soul anchor, reincarnation, vessel transfer under law, a…
- [ ] **R048-L0598-12** · NOT STARTED · Each defines identity continuity, resource upkeep, dependency, lost abilities, termination and inheritance.
- [ ] **R048-L0598-13** · NOT STARTED · Never duplicate a person by treating a projection as new independent soul unless law and actual origin support it.
- [ ] **R048-L0598-14** · NOT STARTED · Projection/avatar has limited linked resources, duration, scope and independent action rules; destruction affects l…

## 049 — Special gifts, curses, bloodlines and unusual cultivation

Candidate source: `mandate_sim/cultivation/gift_expression.py`, `mandate_sim/cultivation/bloodlines.py`.

Database, scheduler/executor, dependencies and observer: unassessed per unit.

- [ ] **R049-L0602-1** · NOT STARTED · GiftDefinition has origin family, uniqueness scope (none, lineage, region or world only if configured), rarity, com…
- [ ] **R049-L0602-2** · NOT STARTED · Templates: heightened insight into one principle family, unusual perception, internal reserve, compatible energy co…
- [ ] **R049-L0602-3** · NOT STARTED · For a time-based gift, each elapsed interval may grant capped real transformation or development opportunity only t…
- [ ] **R049-L0602-4** · NOT STARTED · Give the same origin rules to NPCs and future player unless a custom scenario deliberately changes it.
- [ ] **R049-L0602-5** · NOT STARTED · World generation can set frequency distributions and actual unique constraints, not force every generation to produ…
- [ ] **R049-L0602-6** · NOT STARTED · Gift visibility, mistaken identification and discovery via training matter.
- [ ] **R049-L0602-7** · NOT STARTED · Gift power is heterogeneous; exceptional individuals may never advance.
- [ ] **R049-L0602-8** · NOT STARTED · Gifts can be dormant, awakened, evolving, suppressed, consumed, damaged or inherited according to rule.
- [ ] **R049-L0602-9** · NOT STARTED · A gift may impose an unusual limitation or maintenance requirement.
- [ ] **R049-L0602-10** · NOT STARTED · Combination resolves through anatomy and energy rules, no multiplicative stack of independent 'cheats'.
- [ ] **R049-L0604-1** · NOT STARTED · Bloodline expression includes traits inherited from actual parent IDs, dominant/recessive or weighted expression, m…
- [ ] **R049-L0604-2** · NOT STARTED · Clan cultivation can amplify selected heritable expression only through a registered transformation and inheritance…
- [ ] **R049-L0604-3** · NOT STARTED · BloodlineAwakening reserves compatible essence, method, time, prerequisites; outcome may awaken subset, change expr…
- [ ] **R049-L0604-4** · NOT STARTED · Blended lineages may coexist, suppress or conflict.
- [ ] **R049-L0604-5** · NOT STARTED · Atavism requires actual ancestral variant or defined independent mutation; do not manufacture a famous ancestor.
- [ ] **R049-L0604-6** · NOT STARTED · CurseBlessing source entity/law, recipient, trigger, condition, scope, effect, finite upkeep/expiry, removal/transf…
- [ ] **R049-L0604-7** · NOT STARTED · Contract/oath magic uses actual parties, agreed conditions, scope, expiration, defined consequence and known abilit…
- [ ] **R049-L0604-8** · NOT STARTED · No automatic inherited moral guilt.
- [ ] **R049-L0604-9** · NOT STARTED · Symbiotic spiritual organisms: creature/vessel with real lifecycle, feeding energy type, capacity, compatibility, i…
- [ ] **R049-L0604-10** · NOT STARTED · These may support perception, healing, crafting, travel or other bounded fantasy effects.
- [ ] **R049-L0604-11** · NOT STARTED · A whole culture can develop symbiosis as an independent path rather than copying a novel's named system.
- [ ] **R049-L0604-12** · NOT STARTED · Simulate organism supply chains, husbandry and market scarcity, not guaranteed drops.

## 050 — Inner worlds, domains, Heavenly Dao and spiritual frontiers

Candidate source: `mandate_sim/cultivation/inner_worlds.py`, `mandate_sim/cultivation/dao.py`.

Database, scheduler/executor, dependencies and observer: unassessed per unit.

- [x] **R050-L0608-1** · SOURCE IMPLEMENTED · PocketDomain is an actual bounded subregion of same world, not free universe: anchor, parent location, access gates… _(Evidence: `mandate_sim/cultivation/pocket_domain_ops.py` `pocket_domains` with `anchor_site`, `capacity`, `time_ratio_x10`, `stability`, wired into `seclusion_scheduler.py`.)_
- [x] **R050-L0608-2** · SOURCE IMPLEMENTED · Can be natural, artifact-bound, sect estate or cultivator's inner world. — Evidence: `mandate_sim/cultivation/inner_world_states.py` (`inner_worlds`) paired with `mandate_sim/cultivation/pocket_domain_ops.py` (`pocket_domains`).
- [ ] **R050-L0608-3** · NOT STARTED · Default internal time rate 1:1; optional lawful differential time uses explicit global-to-local elapsed accounting …
- [x] **R050-L0608-4** · SOURCE IMPLEMENTED · No retroactive action. _(Evidence: `mandate_sim/runtime/causality_log.py` monotonic digest chain; `mandate_sim/tools/archive_bundles.py`.)_
- [ ] **R050-L0608-5** · NOT STARTED · Inner-world stages: stable aperture → reserve space → supported terrain → maintained ecology → coherent internal la…
- [ ] **R050-L0608-6** · NOT STARTED · Residents are actual entities, and entry/migration is transactional.
- [ ] **R050-L0608-7** · NOT STARTED · A cultivator cannot gain infinite free energy from inhabitants; any resonance/faith/life transfer has source and li…
- [ ] **R050-L0608-8** · NOT STARTED · Collapse evacuates/transfers/traps entities according to defined rules and actual gates, never silently deletes.
- [x] **R050-L0608-9** · SOURCE IMPLEMENTED · Domain owner death triggers registered inheritance, release or collapse task. — Evidence: `mandate_sim/cultivation/inner_world_states.py` `_step_inner_worlds()` detects `p.death IS NOT NULL`, halves stability, sets `status='remnant'`, and appends a `REMNANT_ARCHIVED` log row.
- [ ] **R050-L0608-10** · NOT STARTED · Spatial storage and living domains differ in allowed contents and upkeep.
- [ ] **R050-L0610-1** · NOT STARTED · Cosmology options beyond mechanical Dao: cyclical spiritual tides, local ley network topology, sacred sites, bounda…
- [ ] **R050-L0610-2** · NOT STARTED · LawRegime references valid changes, start/end, affected region/principle and parameter modifiers; canonical law his…
- [ ] **R050-L0610-3** · NOT STARTED · A law may be hidden but coherent.
- [ ] **R050-L0610-4** · NOT STARTED · DaoSeat optional scarce resource of actual law access with qualification, upkeep, occupancy, vacancy, expiration an…
- [ ] **R050-L0610-5** · NOT STARTED · Ascension departure keeps local entity history, actual estate settlement, eligible companions, boundary receipt and…
- [ ] **R050-L0610-6** · NOT STARTED · External return is rare configured visitor event with bounded attributes and no invented full biography.
- [ ] **R050-L0610-7** · NOT STARTED · Fate/divination outputs uncertain hypotheses based on real signals; not guaranteed foreknowledge, no reading future…
- [ ] **R050-L0610-8** · PARTIALLY IMPLEMENTED · Reincarnation preserves soul lineage with new person ID and genuine parents, selective memory access, possible forg… — Evidence: `mandate_sim/cultivation/soul_lineage.py` (`soul_incarnation_links`) supports optional lineage-linked reincarnation gated behind `soul-reincarnation-enabled` (default `0`).
- [ ] **R050-L0610-9** · NOT STARTED · Immortal or ancient entities can change personal goals and social ties, but do not make age a magical omniscience b…

## 051 — Spiritual encounters and nonviolent utility

Candidate source: `mandate_sim/cultivation/spirit_senses.py`.

Database, scheduler/executor, dependencies and observer: unassessed per unit.

- [x] **R051-L0614-1** · SOURCE IMPLEMENTED · Extend existing abstract encounter resolver to contests of spiritual perception, concealment, wards, formal duels, … _(Evidence: `mandate_sim/cultivation/encounter_resolution.py` `resolved_encounters`/`encounter_factors`, `mandate_sim/cultivation/encounters.py`.)_
- [x] **R051-L0614-2** · SOURCE IMPLEMENTED · These are game-state outcomes; no real-world tactics or weapon instructions. _(Evidence: abstract scored factors only in `encounter_resolution.py`.)_
- [ ] **R051-L0614-3** · NOT STARTED · EncounterState tracks participant IDs, abstract objective, scope, current fictional resources, active effect refs, …
- [ ] **R051-L0614-4** · NOT STARTED · Each action uses registered supernatural operator or generic nonviolent action, cost and scope.
- [ ] **R051-L0614-5** · NOT STARTED · Resolve effect conflict by compatibility, opposing structure quality, mastery, available energy, environment and bo…
- [ ] **R051-L0614-6** · NOT STARTED · An attempt can miss, be resisted, partially work, be canceled or expire.
- [ ] **R051-L0614-7** · NOT STARTED · Protection/withdrawal/negotiation are legitimate choices.
- [ ] **R051-L0614-8** · NOT STARTED · Do not scale everything by realm alone.
- [ ] **R051-L0614-9** · NOT STARTED · Avoid infinite chains of triggered effects: each effect has a duration, trigger budget, allowed trigger category an…
- [ ] **R051-L0614-10** · NOT STARTED · Permanent effect requires explicit structure/maintenance.
- [ ] **R051-L0614-11** · NOT STARTED · Spiritual sensory information has range, precision, masking, false positive and signature recognition; hearing a po…
- [ ] **R051-L0614-12** · NOT STARTED · Support useful supernatural activities: long-distance authorized communication, healing, infrastructure, cultivatio…
- [ ] **R051-L0614-13** · NOT STARTED · A powerful support cultivator can matter more than a famous duelist.
- [ ] **R051-L0618-1** · NOT STARTED · The following implementation additions supplement the original core/world/craft/society/mind sections.
- [ ] **R051-L0618-2** · NOT STARTED · Do not create a disconnected 'world expansion' simulator; share the same entity IDs, actions, scheduling, reservati…
- [ ] **R051-L0618-3** · NOT STARTED · The first implementation pass uses practical deterministic algorithms and data-driven content, not exhaustive bespo…
- [ ] **R051-L0618-4** · NOT STARTED · Every subsystem must do real work or be identified as not implemented.
- [ ] **R051-L0618-5** · NOT STARTED · Defer software verification, extended historical interpretation and scale tuning, but record real state transitions…

## 052 — Geography, procedural generation, climate and travel

Candidate source: `mandate_sim/world/atlas.py`, `mandate_sim/world/climate.py`.

Database, scheduler/executor, dependencies and observer: unassessed per unit.

- [ ] **R052-L0622-1** · NOT STARTED · Generate layered region graph with stable region IDs, adjacency, terrain, elevation band, slope class, watershed, c…
- [ ] **R052-L0622-2** · NOT STARTED · A region contains settlement sites, wilderness patches, spiritual nodes, ruins, facilities and pocket-domain entran…
- [ ] **R052-L0622-3** · NOT STARTED · Use seeded generation: choose macro land/water structure, terrain gradient, watershed paths, climate, biome, resour…
- [ ] **R052-L0622-4** · NOT STARTED · Avoid impossible river paths or adjacent incompatible climate unless valid supernatural regime.
- [ ] **R052-L0622-5** · NOT STARTED · No unexplained ancient ruin in a dawn preset; seed only explicit initial legacy condition or simulate origin.
- [ ] **R052-L0622-6** · NOT STARTED · Presets: dawn of civilization (few organized settlements and no discovered conventional cultivation); age of mortal…
- [ ] **R052-L0622-7** · NOT STARTED · Optional era seeds: fractured spiritual fields, flourishing spiritual ecosystem, isolated island chains, dense mort…
- [ ] **R052-L0622-8** · NOT STARTED · These are configured starts, not forced future outcomes.
- [ ] **R052-L0622-9** · NOT STARTED · Default initial population 10,000 real individuals; actual population is allocated to sites and households using ca…
- [ ] **R052-L0622-10** · NOT STARTED · No fabricated multi-century histories; if warm-up requested, actual simulated elapsed time.
- [ ] **R052-L0624-1** · NOT STARTED · Site fields type, region, location/patch, capacity, access status, owner/manager, infrastructure, residents, stockp…
- [ ] **R052-L0624-2** · NOT STARTED · Settlements grow or shrink according to population, food/water, work, trade, housing, governance and security.
- [ ] **R052-L0624-3** · NOT STARTED · Roads, bridges, waterways, ferries, ports, waystations, flying transport and spiritual gates are links with speed/r…
- [ ] **R052-L0624-4** · NOT STARTED · Travel task selects known route via weighted graph (time, cost, permission, hazard, confidence); actual movement co…
- [ ] **R052-L0624-5** · NOT STARTED · A cultivator's movement art changes permitted route costs/capabilities within law, not instantly reaches unknown si…
- [ ] **R052-L0624-6** · NOT STARTED · Travel parties share actual members, cargo, purpose and itinerary.
- [ ] **R052-L0624-7** · NOT STARTED · Each person is in one actual location or in transit; projected spiritual presence is not a second physical person.
- [ ] **R052-L0624-8** · NOT STARTED · Discovery occurs when observable signal is within reach or a real map/guide teaches it; map knowledge differs from …
- [x] **R052-L0624-9** · SOURCE IMPLEMENTED · Weather/seasons affect agriculture, travel, material production and spiritual flows, with bounded seeded events. _(Evidence: `mandate_sim/world/climate_regimes.py` `climate_regime_states` -> `spirit_terraces.py`; `drought_logs.py` -> `material_provenance.py` -> `market_clearing.py`.)_
- [x] **R052-L0624-10** · SOURCE IMPLEMENTED · Disasters modify actual site conditions and resources; relief, migration and rebuilding are scheduled work, not arb… _(Evidence: `drought_logs.py`, `river_floods.py`, `earthquake_records.py`, `forest_fires.py` -> `failure_propagation.py`, `kin_migrations.py`, `site_restoration.py`.)_

## 053 — Household, life cycle, education and mortal opportunities

Candidate source: `mandate_sim/population/schools.py`, `mandate_sim/population/households.py`.

Database, scheduler/executor, dependencies and observer: unassessed per unit.

- [ ] **R053-L0628-1** · NOT STARTED · A person's birth, infancy, childhood, adolescence, adulthood, aging and death are scheduled life transitions with a…
- [ ] **R053-L0628-2** · PARTIALLY IMPLEMENTED · Birth follows eligible relationship/household decisions, consent, demographic/health and resource conditions; do no… _(Stabilization evidence: mandate_sim/population/households.py pairing checks actual active partnerships, health, age, co-residence and resources; individualized reproduction consent remains open.)_
- [ ] **R053-L0628-3** · NOT STARTED · Biological parentage distinct from legal/adoptive kinship, mentorship and reincarnation.
- [ ] **R053-L0628-4** · NOT STARTED · Household membership, residence, care obligations, property, shared resources, dependents, marriage/partnership, se…
- [ ] **R053-L0628-5** · NOT STARTED · On death, settle dependents, estate, debt, institutional offices, obligations, knowledge vessels and ongoing tasks.
- [ ] **R053-L0628-6** · NOT STARTED · Death cause and actual effects persisted.
- [ ] **R053-L0628-7** · NOT STARTED · Lineage query traverses real ancestry without fabricating dead relatives or surnames.
- [ ] **R053-L0628-8** · NOT STARTED · Naming rules follow culture; titles/aliases do not replace IDs.
- [ ] **R053-L0628-9** · NOT STARTED · A child may receive schooling, ordinary trade apprenticeship, spiritual screening or later sect application dependi…
- [ ] **R053-L0628-10** · NOT STARTED · Cultivator parents may outlive mortal children; family obligations, emotional bonds and inherited property can infl…
- [ ] **R053-L0628-11** · NOT STARTED · A person can choose ordinary life, remain unmarried, raise a family, migrate or change occupation.
- [x] **R053-L0628-12** · SOURCE IMPLEMENTED · Non-cultivators remain mechanically important: they produce food, housing, books, metalwork, transport, governance,… _(Evidence: `mandate_sim/economy/agriculture.py`, `paper_mills.py`, `kiln_works.py`, `timber_yards.py`, `granary_ledgers.py`, `household_ledgers.py`, `artisan_apprentices.py`.)_
- [x] **R053-L0628-13** · SOURCE IMPLEMENTED · No blanket replacement of every worker by cultivators. _(Evidence: mortal worker pathways in `education_outcomes.py`, `artisan_apprentices.py`, `household_ledgers.py`.)_
- [ ] **R053-L0630-1** · NOT STARTED · SkillDefinition and SkillState extend beyond cultivation: agriculture, husbandry, construction, writing, language, …
- [ ] **R053-L0630-2** · NOT STARTED · Skill practice uses time, tools, mentor access and opportunity.
- [ ] **R053-L0630-3** · NOT STARTED · A skilled artisan can supply component quality that a high-realm novice cannot replicate.
- [x] **R053-L0630-4** · SOURCE IMPLEMENTED · Occupation may change through apprenticeship, contract or necessity. — Evidence: `mandate_sim/economy/labor_contracts.py` `_pick_role()` + `_open_contracts()` assigns roles from `education_records.pathway` into `labor_contracts`.
- [ ] **R053-L0630-5** · NOT STARTED · LifeNeed tracks nutrition, shelter, rest, security, care, social belonging and meaningful activity at appropriate g…
- [ ] **R053-L0630-6** · NOT STARTED · Health state distinguishes ordinary injury/disease, age, spiritual conditions and disability, with abstract game ef…
- [ ] **R053-L0630-7** · NOT STARTED · Household decisions include consumption, saving, education, relocation, resource pooling and support for talented c…
- [ ] **R053-L0630-8** · NOT STARTED · Use bounded daily/monthly tasks; no mandatory identical life trajectory.

## 054 — Spiritual ecology, beasts and living resources

Candidate source: `mandate_sim/cultivation/fauna.py`, `mandate_sim/cultivation/herbalism.py`.

Database, scheduler/executor, dependencies and observer: unassessed per unit.

- [ ] **R054-L0634-1** · NOT STARTED · Source unit in section 54
- [ ] **R054-L0634-2** · NOT STARTED · Source unit in section 54
- [ ] **R054-L0634-3** · NOT STARTED · Source unit in section 54
- [ ] **R054-L0634-4** · NOT STARTED · Source unit in section 54
- [ ] **R054-L0634-5** · NOT STARTED · Source unit in section 54
- [ ] **R054-L0634-6** · NOT STARTED · Source unit in section 54
- [ ] **R054-L0634-7** · NOT STARTED · Source unit in section 54
- [ ] **R054-L0634-8** · NOT STARTED · Source unit in section 54
- [ ] **R054-L0634-9** · NOT STARTED · Source unit in section 54
- [ ] **R054-L0634-10** · NOT STARTED · Source unit in section 54
- [ ] **R054-L0634-11** · NOT STARTED · Source unit in section 54
- [ ] **R054-L0634-12** · NOT STARTED · Source unit in section 54
- [ ] **R054-L0636-1** · NOT STARTED · Source unit in section 54
- [ ] **R054-L0636-2** · NOT STARTED · Source unit in section 54
- [ ] **R054-L0636-3** · NOT STARTED · Source unit in section 54
- [ ] **R054-L0636-4** · NOT STARTED · Source unit in section 54
- [ ] **R054-L0636-5** · NOT STARTED · Source unit in section 54
- [ ] **R054-L0636-6** · NOT STARTED · Source unit in section 54
- [ ] **R054-L0636-7** · NOT STARTED · Source unit in section 54
- [ ] **R054-L0636-8** · NOT STARTED · Source unit in section 54
- [ ] **R054-L0636-9** · NOT STARTED · Source unit in section 54
- [ ] **R054-L0636-10** · NOT STARTED · Source unit in section 54
- [ ] **R054-L0636-11** · NOT STARTED · Source unit in section 54
- [ ] **R054-L0636-12** · NOT STARTED · Source unit in section 54

## 055 — Materials, grades, production, alchemy and medicine

Candidate source: `mandate_sim/economy/production.py`.

Database, scheduler/executor, dependencies and observer: unassessed per unit.

- [ ] **R055-L0640-1** · NOT STARTED · Source unit in section 55
- [ ] **R055-L0640-2** · NOT STARTED · Source unit in section 55
- [ ] **R055-L0640-3** · NOT STARTED · Source unit in section 55
- [ ] **R055-L0640-4** · NOT STARTED · Source unit in section 55
- [ ] **R055-L0640-5** · NOT STARTED · Source unit in section 55
- [ ] **R055-L0640-6** · NOT STARTED · Source unit in section 55
- [ ] **R055-L0640-7** · NOT STARTED · Source unit in section 55
- [ ] **R055-L0640-8** · NOT STARTED · Source unit in section 55
- [ ] **R055-L0640-9** · NOT STARTED · Source unit in section 55
- [ ] **R055-L0640-10** · NOT STARTED · Source unit in section 55
- [ ] **R055-L0642-1** · NOT STARTED · Source unit in section 55
- [ ] **R055-L0642-2** · NOT STARTED · Source unit in section 55
- [ ] **R055-L0642-3** · NOT STARTED · Source unit in section 55
- [ ] **R055-L0642-4** · NOT STARTED · Source unit in section 55
- [ ] **R055-L0642-5** · NOT STARTED · Source unit in section 55
- [ ] **R055-L0642-6** · NOT STARTED · Source unit in section 55
- [ ] **R055-L0642-7** · NOT STARTED · Source unit in section 55
- [ ] **R055-L0642-8** · NOT STARTED · Source unit in section 55
- [ ] **R055-L0642-9** · NOT STARTED · Source unit in section 55
- [ ] **R055-L0642-10** · NOT STARTED · Source unit in section 55
- [ ] **R055-L0644-1** · NOT STARTED · Source unit in section 55
- [ ] **R055-L0644-2** · NOT STARTED · Source unit in section 55
- [ ] **R055-L0644-3** · NOT STARTED · Source unit in section 55
- [ ] **R055-L0644-4** · NOT STARTED · Source unit in section 55
- [ ] **R055-L0644-5** · NOT STARTED · Source unit in section 55
- [ ] **R055-L0644-6** · NOT STARTED · Source unit in section 55
- [ ] **R055-L0644-7** · NOT STARTED · Source unit in section 55
- [ ] **R055-L0644-8** · NOT STARTED · Source unit in section 55
- [ ] **R055-L0644-9** · NOT STARTED · Source unit in section 55
- [ ] **R055-L0644-10** · NOT STARTED · Source unit in section 55
- [ ] **R055-L0644-11** · NOT STARTED · Source unit in section 55

## 056 — Artifact engineering, formations, talismans and spiritual infrastructure

Candidate source: `mandate_sim/cultivation/artifacts.py`, `mandate_sim/cultivation/formations.py`.

Database, scheduler/executor, dependencies and observer: unassessed per unit.

- [ ] **R056-L0648-1** · NOT STARTED · Source unit in section 56
- [ ] **R056-L0648-2** · NOT STARTED · Source unit in section 56
- [ ] **R056-L0648-3** · NOT STARTED · Source unit in section 56
- [ ] **R056-L0648-4** · NOT STARTED · Source unit in section 56
- [ ] **R056-L0648-5** · NOT STARTED · Source unit in section 56
- [ ] **R056-L0648-6** · NOT STARTED · Source unit in section 56
- [ ] **R056-L0648-7** · NOT STARTED · Source unit in section 56
- [ ] **R056-L0648-8** · NOT STARTED · Source unit in section 56
- [ ] **R056-L0648-9** · NOT STARTED · Source unit in section 56
- [ ] **R056-L0648-10** · NOT STARTED · Source unit in section 56
- [ ] **R056-L0648-11** · NOT STARTED · Source unit in section 56
- [ ] **R056-L0648-12** · NOT STARTED · Source unit in section 56
- [ ] **R056-L0650-1** · NOT STARTED · Source unit in section 56
- [ ] **R056-L0650-2** · NOT STARTED · Source unit in section 56
- [ ] **R056-L0650-3** · NOT STARTED · Source unit in section 56
- [ ] **R056-L0650-4** · NOT STARTED · Source unit in section 56
- [ ] **R056-L0650-5** · NOT STARTED · Source unit in section 56
- [ ] **R056-L0650-6** · NOT STARTED · Source unit in section 56
- [ ] **R056-L0650-7** · NOT STARTED · Source unit in section 56
- [ ] **R056-L0650-8** · NOT STARTED · Source unit in section 56
- [ ] **R056-L0650-9** · NOT STARTED · Source unit in section 56
- [ ] **R056-L0650-10** · NOT STARTED · Source unit in section 56
- [ ] **R056-L0650-11** · NOT STARTED · Source unit in section 56
- [ ] **R056-L0650-12** · NOT STARTED · Source unit in section 56
- [ ] **R056-L0650-13** · NOT STARTED · Source unit in section 56
- [ ] **R056-L0650-14** · NOT STARTED · Source unit in section 56
- [ ] **R056-L0650-15** · NOT STARTED · Source unit in section 56

## 057 — Exploration, hidden realms, inheritance sites and opportunities

Candidate source: `mandate_sim/cultivation/expeditions.py`, `mandate_sim/cultivation/ruins.py`.

Database, scheduler/executor, dependencies and observer: unassessed per unit.

- [ ] **R057-L0654-1** · NOT STARTED · An Opportunity is a stateful discovered or undiscovered affordance derived from an actual world entity/event: avail…
- [ ] **R057-L0654-2** · NOT STARTED · Fields source, availability interval, access rules, known signals, eligible people, competition, cost, outcome cond…
- [ ] **R057-L0654-3** · NOT STARTED · Generate rumors from actual observations or false beliefs; do not spawn a reward because an NPC has a high fate sta…
- [ ] **R057-L0654-4** · NOT STARTED · Optional fate biases access to lawful opportunities within bounds, not guaranteed success.
- [ ] **R057-L0654-5** · NOT STARTED · Discovery tasks use actual travel, perception, maps, guide knowledge and permissions.
- [ ] **R057-L0654-6** · NOT STARTED · Hidden sites have visibility/entry conditions, gates, contents, hazards and owners.
- [ ] **R057-L0654-7** · NOT STARTED · A ruin stores actual surviving structures/lots/vessels from predecessor site or explicitly initial legacy.
- [ ] **R057-L0654-8** · NOT STARTED · Archaeology jobs survey, excavate, document, identify and interpret with actual time/skill; unknowns remain unknown…
- [ ] **R057-L0654-9** · NOT STARTED · Contents can be depleted, shared, sold, damaged, sealed or already taken.
- [ ] **R057-L0654-10** · NOT STARTED · Secret domains may open on real celestial conditions, resource thresholds, configured periodic gate schedule or mai…
- [ ] **R057-L0654-11** · NOT STARTED · Entry slots/capacity finite; visitors compete through legal/institutional policy and actual travel.
- [ ] **R057-L0654-12** · NOT STARTED · Domain conditions affect cultivation; collapse/closure changes gate access, not free escape or item teleportation.
- [ ] **R057-L0654-13** · NOT STARTED · InheritanceVault defines creator, deposited objects/chapters, access rules, optional abstract trial, conditions, av…
- [ ] **R057-L0654-14** · NOT STARTED · A founder may reserve teachings for descendants, suitable constitution, demonstrated comprehension or open public a…
- [ ] **R057-L0654-15** · NOT STARTED · Trials evaluate the registered conditions, not model-generated arbitrary destiny.
- [ ] **R057-L0654-16** · NOT STARTED · A deceased teacher's imprint has only deposited knowledge, finite energy and optional bounded dialogue; not omnisci…

## 058 — Economic foundations and specialization

Candidate source: `mandate_sim/economy/economy.py`, `mandate_sim/economy/markets.py`.

Database, scheduler/executor, dependencies and observer: unassessed per unit.

- [ ] **R058-L0658-1** · NOT STARTED · Model subsistence and cultivator economies together.
- [ ] **R058-L0658-2** · NOT STARTED · Goods categories: food/water, clothing/housing inputs, ordinary tools, books, transport, basic minerals/herbs, spir…
- [ ] **R058-L0658-3** · NOT STARTED · Inventory, ledger, labor/time and ownership are distinct.
- [ ] **R058-L0658-4** · NOT STARTED · Market has location, participants, listed goods/services, open orders, currency, fees, access, price observations a…
- [ ] **R058-L0658-5** · NOT STARTED · NPCs place buy/sell intents based on needs, budget, expected prices, stock, urgency, alternatives and known market …
- [x] **R058-L0658-6** · SOURCE IMPLEMENTED · Match compatible offers deterministically by price/time/ID; validate stock and funds at settlement. _(Stabilization evidence: Market_clearing._clear_orders matches price/time/ID, actual held lots and treasury escrow. Scope: municipal material orders.)_
- [ ] **R058-L0658-7** · PARTIALLY IMPLEMENTED · Partial fills, reservation expiry, cancellation, transport delay and transaction fees explicit. _(Stabilization evidence: Market_orders partial fills, expiry and tariffs; guild_escrow real goods and refunds. Cancellation, rejected quality and delayed delivery require integration.)_
- [ ] **R058-L0658-8** · NOT STARTED · Local prices can diverge due to transport/shortage or monopoly.
- [ ] **R058-L0658-9** · NOT STARTED · Use bounded price adaptation from actual unmatched demand/supply and recent transactions; do not multiply wealth en…
- [ ] **R058-L0658-10** · PARTIALLY IMPLEMENTED · Money creation only registered source policy, minting, charge conversion or initial stock. _(Stabilization evidence: Currency_reform has registered issuance; household_ledgers no longer creates random parallel income. Global source/sink ledgers still unresolved.)_
- [ ] **R058-L0658-11** · NOT STARTED · Currency type may include coin, spirit stone charge, credit or sect contribution; exchange quotes and actual curren…
- [ ] **R058-L0658-12** · NOT STARTED · Barter swaps specific goods under agreement.
- [ ] **R058-L0658-13** · PARTIALLY IMPLEMENTED · Debt records principal, terms, repayment schedule, collateral, parties, status; interest rate fictional configurabl… _(Stabilization evidence: Loan_ledger supplies principal, rate, maturity, payments and disbursements. Collateral and broader default policy remain open.)_
- [x] **R058-L0658-14** · SOURCE IMPLEMENTED · Escrow reserves actual goods/money. — Evidence: `mandate_sim/economy/guild_escrow.py` (`trade_escrow_orders`) debits and locks `escrow_locked=qty_ordered*unit_price` from `household_budgets.savings` before settlement or refund. _(Stabilization evidence: Market_clearing exclusive market_sell_lots and buyer escrow; auction bids/funds and freight holds share available_material_lots exclusion.)_
- [ ] **R058-L0658-15** · PARTIALLY IMPLEMENTED · Tax, rent, fees, donations and wages move ledger balances. _(Stabilization evidence: Person_cash, asset_leases, loan_ledger, household_ledgers and inheritance use actual balance transfers; all taxes/fees/wages not reconciled.)_
- [ ] **R058-L0658-16** · NOT STARTED · A contribution point is a liability/access record, not conjured physical pill; redemption requires actual stock/ser…
- [ ] **R058-L0658-17** · NOT STARTED · Wealth includes assets/liabilities and liquidity, not sum of all resource quantities as money.
- [ ] **R058-L0660-1** · NOT STARTED · Production: households/farms/guilds/sects choose recipes according to forecasts, workers, input stocks and faciliti…
- [ ] **R058-L0660-2** · NOT STARTED · Food supports mortal population; spiritual material production competes for land, water, labor and Qi.
- [ ] **R058-L0660-3** · NOT STARTED · JobOffer/Employment tracks role, wage, work time, facility, term and obligations; apprenticeship may exchange teach…
- [ ] **R058-L0660-4** · NOT STARTED · Merchant caravans acquire real goods and carry across routes with capacity, cost, delays, spoilage and destination …
- [ ] **R058-L0660-5** · NOT STARTED · Trade contracts specify quantity, quality, delivery, custody, payment and default handling.
- [ ] **R058-L0660-6** · NOT STARTED · Market information travels through actual people/messages; rumor/incorrect quality claim possible.
- [x] **R058-L0660-7** · SOURCE IMPLEMENTED · Auctions can allocate unique items or manual copies using finite auction stock, bidder eligibility, escrow, timed s… — Evidence: `mandate_sim/economy/auction_clearing.py` (`auction_escrow_lots`, `auction_escrow_bids`) lists finite lots with reserve prices and deterministic highest-bid/earliest-ID clearing.
- [ ] **R058-L0660-8** · NOT STARTED · Resource leases, cultivation chamber bookings, sect mission rewards, teaching fees and licensing are actual contrac…
- [ ] **R058-L0660-9** · NOT STARTED · Institutions can maintain surplus stores, emergency relief and scholarships.
- [ ] **R058-L0660-10** · NOT STARTED · Scarcity prompts substitution, research, travel or political negotiations.
- [ ] **R058-L0660-11** · NOT STARTED · A strong sect cannot maintain unlimited disciples without supplies.
- [ ] **R058-L0660-12** · NOT STARTED · A mortal specialist might become wealthy from a rare technique-compatible material even without roots.
- [ ] **R058-L0660-13** · NOT STARTED · Track actual monetary and physical flows in observer without requiring full economic analysis now.

## 059 — Clans, sects, academies, guilds and organizations

Candidate source: `mandate_sim/institutions/sects.py`, `mandate_sim/institutions/guilds.py`.

Database, scheduler/executor, dependencies and observer: unassessed per unit.

- [ ] **R059-L0664-1** · NOT STARTED · Organization supports family clan, sect, academy, temple, guild, merchant house, village council, city administrati…
- [ ] **R059-L0664-2** · NOT STARTED · Each has charter, founders, membership, offices, policy, resource accounts, facilities, territory/access rights, ob…
- [ ] **R059-L0664-3** · NOT STARTED · Membership type (family, resident, employee, disciple, elder, officer, associate, vassal) distinct; an individual c…
- [ ] **R059-L0664-4** · NOT STARTED · Recruitment opens actual slots and budget; screening uses known talent/skill/relationships and noisy assessment.
- [ ] **R059-L0664-5** · NOT STARTED · Candidate can accept, reject, leave, fail, transfer, be expelled or petition.
- [ ] **R059-L0664-6** · NOT STARTED · Standard sect progression: candidate, outer disciple, inner disciple, core disciple, direct disciple, instructor, e…
- [ ] **R059-L0664-7** · NOT STARTED · Promotion gates may involve demonstrated skill, contribution, conduct, experience, available slots, exam/assessment…
- [ ] **R059-L0664-8** · NOT STARTED · Each position defines rights, wages/stipend, duty, access and accountability.
- [ ] **R059-L0664-9** · NOT STARTED · Mentorship creates actual teacher/student commitments, lesson capacity, resources and evaluations.
- [ ] **R059-L0664-10** · NOT STARTED · A sect can have separate branches in regions; branch IDs, resources, autonomy and reporting.
- [ ] **R059-L0664-11** · NOT STARTED · Founding requires charter, members, site/access, initial resource budget and acknowledged authority where applicabl…
- [ ] **R059-L0664-12** · NOT STARTED · Dissolution settles actual debts, property, vessels and members; successor entity links to predecessor rather than …
- [ ] **R059-L0666-1** · NOT STARTED · SectCurriculum list of accessible scripture chapters, practice tasks, instructors, milestones, examinations as in-w…
- [ ] **R059-L0666-2** · NOT STARTED · Faction doctrines may differ about cultivation, resource use, admissions, diplomacy and leadership.
- [ ] **R059-L0666-3** · NOT STARTED · Faction membership/loyalty based on actual interests, trust, kinship, ideology and obligations; no mandatory betray…
- [ ] **R059-L0666-4** · NOT STARTED · Policy decisions allocate budget among stipends, defense (abstract), research, infrastructure, public education, tr…
- [ ] **R059-L0666-5** · NOT STARTED · Candidate projects evaluated through predicted cost/benefit and beliefs.
- [ ] **R059-L0666-6** · NOT STARTED · Contribution board offers actual missions: gather, escort, teach, research, repair, deliver, negotiate, survey, cra…
- [ ] **R059-L0666-7** · NOT STARTED · Each mission has issuer, reward escrow or conditional funding, eligibility, site, time window, requirements and com…
- [ ] **R059-L0666-8** · NOT STARTED · Completion validates outputs; reward paid once.
- [ ] **R059-L0666-9** · NOT STARTED · NPCs can choose missions by utility and knowledge, not scripted player quest.
- [ ] **R059-L0666-10** · NOT STARTED · Leadership succession modes inheritance, nomination, seniority, election, council selection, challenge as abstract …
- [ ] **R059-L0666-11** · NOT STARTED · Succession after death/retirement/disqualification resolves candidates and actual procedure.
- [ ] **R059-L0666-12** · NOT STARTED · Schism can occur when faction conflict and viable resources/members; split territory/treasury/facilities/access thr…
- [ ] **R059-L0666-13** · NOT STARTED · New sect does not duplicate original treasury or private manuals.
- [ ] **R059-L0666-14** · NOT STARTED · Mega-sects are federated actual branches/institutions, not one unbounded inventory or infinite coordination.

## 060 — Government, territories, law, diplomacy and culture

Candidate source: `mandate_sim/institutions/governance.py`, `mandate_sim/institutions/appeals.py`.

Database, scheduler/executor, dependencies and observer: unassessed per unit.

- [ ] **R060-L0670-1** · NOT STARTED · Regions may have overlapping rights: land ownership, settlement authority, taxation, sect access, religious jurisdi…
- [ ] **R060-L0670-2** · NOT STARTED · Jurisdiction defines authority scope, enforcement capacity, legitimacy beliefs, laws and relations.
- [ ] **R060-L0670-3** · NOT STARTED · Government forms include village council, hereditary clan, city republic, monarchy, empire, sect protectorate, conf…
- [ ] **R060-L0670-4** · NOT STARTED · Officials have real appointment, term, duties, wage and accountability.
- [ ] **R060-L0670-5** · NOT STARTED · LawCode clauses typed action restrictions, obligations, permitted dispute resolution and authority; public knowledg…
- [ ] **R060-L0670-6** · NOT STARTED · An unlawful action can still be attempted if engine permits abstract simulation; social consequences depend on actu…
- [x] **R060-L0670-7** · SOURCE IMPLEMENTED · Do not implement real criminal evasion guidance. _(Evidence: abstract civil/tribunal records only in `tribunal_records.py`, `appeals.py`, `case_law.py`, `community.py`.)_
- [x] **R060-L0670-8** · SOURCE IMPLEMENTED · Contracts, inheritance, land access, trade licenses, taxes, sect charters and spiritual oath law may coexist. — Evidence: Coexisting registries in `labor_contracts.py`, `legacy_wills.py`, `asset_leases.py`, `guild_licensing.py`, `institution_charters.py`, and `treaty_enforcement.py`.
- [~] **R060-L0670-9** · PARTIALLY IMPLEMENTED · Dispute cases have parties, claims, evidence, arbitrator, decision, appeal and enforcement status. _(Additional evidence: `mandate_sim/institutions/tribunal_rulings.py` links rulings to actual local offenses or boundary markers; `law_enforcement.py` and `tribunal_records.py` link actual cash payment to the bench receipt once. Full parties, claims, evidentiary and appeal coverage remains incomplete.)_
- [ ] **R060-L0670-10** · NOT STARTED · Reputation records observed deeds/claims with sources, not universal truth; false accusation, apology and restituti…
- [ ] **R060-L0670-11** · NOT STARTED · Favors, debt, oath and alliance are separate relations.
- [ ] **R060-L0670-12** · PARTIALLY IMPLEMENTED · Diplomacy between organizations/states: proposals, negotiation, treaty terms, mutual access, trade, tribute, protec… — Evidence: `mandate_sim/institutions/treaty_enforcement.py` (`treaty_instruments` for `tribute`/`mutual_trade`/`archive_access`/`non_aggression`, compliance logs, expiry/breach); multi-round counteroffer negotiation pending.
- [ ] **R060-L0670-13** · NOT STARTED · Actual representatives travel/send messages; treaties require authority and ratification.
- [ ] **R060-L0670-14** · NOT STARTED · Conflict is abstract world-simulation state (contested sites, resource expenditure, displacement, negotiations, out…
- [ ] **R060-L0670-15** · NOT STARTED · Mortal states may bargain with powerful sects, prohibit certain access, hire services or sponsor research.
- [~] **R060-L0670-16** · PARTIALLY IMPLEMENTED · Cultivators are not automatically above law; power, legitimacy and institutional capacity affect outcomes. _(Evidence: `mandate_sim/institutions/law_enforcement.py` processes living local offenders without a cultivation-rank exemption; verified cases require local jurisdiction and existing magistrates. Power and legitimacy weighting is incomplete.)_
- [ ] **R060-L0670-17** · NOT STARTED · Civil administration includes census (imperfect), public works, tax collection, education, health/relief and disast…
- [ ] **R060-L0670-18** · NOT STARTED · Policy choice affects actual resource flows and population goals.
- [ ] **R060-L0672-1** · NOT STARTED · Culture: language/dialect, naming, calendar traditions, rites, festivals, arts, schools of thought, occupations, no…
- [ ] **R060-L0672-2** · NOT STARTED · CultureDefinition and CultureMembership permit mixed identity and changing affiliation through actual migration, te…
- [x] **R060-L0672-3** · SOURCE IMPLEMENTED · No real-world racial/ethnic stereotypes; entirely fictional groups. _(Evidence: generated fictional settlements/cultures/dialects in `dialect_shifts.py`, `festival_packs.py`, `written_languages.py`.)_
- [ ] **R060-L0672-4** · NOT STARTED · Languages have fluency/literacy per person, mutual intelligibility, translation quality and script compatibility.
- [ ] **R060-L0672-5** · NOT STARTED · Manuscript may preserve ancient language; study/translation can unlock actual chapter access with uncertainty.
- [ ] **R060-L0672-6** · NOT STARTED · Religion contains beliefs, institutions, practices, sacred sites, texts, adherents, clergy, reform, sectarian diffe…
- [ ] **R060-L0672-7** · NOT STARTED · Public myth and actual supernatural law are distinct.
- [ ] **R060-L0672-8** · NOT STARTED · Faith is voluntary belief/participation state shaped by experiences and social transmission; no automatic power sol…
- [ ] **R060-L0672-9** · NOT STARTED · Philosophical debates, literature, painting, music and teaching can generate insight opportunities under actual mec…
- [ ] **R060-L0672-10** · NOT STARTED · Mortal technology develops via same research framework (tools, cultivation-compatible infrastructure, agriculture, …
- [ ] **R060-L0672-11** · NOT STARTED · Knowledge spread depends on literacy, teachers, affordability and permission.
- [ ] **R060-L0672-12** · NOT STARTED · Different places can independently develop or reject technologies.
- [ ] **R060-L0672-13** · NOT STARTED · World should allow cultural life even in long periods without spiritual advancement.

## 061 — Individual decision-making across all systems

Candidate source: `mandate_sim/society/intentions.py`, `mandate_sim/society/decision_broker.py`.

Database, scheduler/executor, dependencies and observer: unassessed per unit.

- [ ] **R061-L0678-1** · NOT STARTED · Retain sections 29–30.
- [x] **R061-L0678-2** · SOURCE IMPLEMENTED · Each person has independent perceptions, beliefs, personality/preferences, obligations, goals, plans, memory, knowl… — Evidence: Per-person tables in `episodic_memory.py`, `personal_commitments.py`, `relationship_ties.py`, `rumor_provenance.py`, and `site_knowledge.py` feeding `decision_engine._score_actions()`.
- [x] **R061-L0678-3** · SOURCE IMPLEMENTED · Fast mode cannot rely on a model. _(Evidence: deterministic `mandate_sim/society/decision_engine.py` `_score_actions()` and `World.step()` run with zero LLM calls.)_
- [ ] **R061-L0678-4** · NOT STARTED · Implement real local decision policies and shared action registry: Goal has desired predicate, priority, origin, de…
- [ ] **R061-L0678-5** · NOT STARTED · Goals originate from needs, values, relationships, opportunities, institutional duties, life stage, fear of aging, …
- [x] **R061-L0678-6** · SOURCE IMPLEMENTED · Local planner proposes a bounded set of valid actions, estimates utility from actor-known state, weighs importance,… — Evidence: `mandate_sim/society/decision_engine.py` `_score_actions()` scores 6 bounded actions (`cultivate`, `work_trade`, `care_household`, `seek_treatment`, `attend_council`, `explore_lead`) from persistent values and live local state, recording winning score and runner-up in `npc_decision_logs`.
- [ ] **R061-L0678-7** · NOT STARTED · A person can form wrong beliefs and choose a suboptimal action.
- [x] **R061-L0678-8** · SOURCE IMPLEMENTED · Use stable seeded choice among plausible options, not uniform randomness for all decisions. — Evidence: `mandate_sim/society/decision_engine.py` uses deterministic `rng_for()` and explicit factor scoring (`social_value_ties`, `cognitive_profiles`, `household_budgets`).
- [ ] **R061-L0678-9** · NOT STARTED · Reevaluate on actual event or scheduled wake, not every person every day if nothing changes.
- [ ] **R061-L0678-10** · PARTIALLY IMPLEMENTED · A plan may suspend for urgent obligation and resume later; failed step updates memory and belief if perceived. — Evidence: `mandate_sim/society/personal_commitments.py` triages competing goals by priority/deadline and logs `commitment_memory_impacts` into `decision_engine.py`; explicit plan suspend/resume queue remains pending.
- [ ] **R061-L0678-11** · NOT STARTED · A deadline can expire while actor is secluded.
- [x] **R061-L0678-12** · SOURCE IMPLEMENTED · Goals can conflict: family care vs research, sect duty vs private breakthrough, wealth vs charity, secrecy vs colla… — Evidence: `mandate_sim/society/personal_commitments.py` `_advance_and_triage()` orders competing goals (`cultivate_breakthrough`/`support_household`/`serve_sect`/`repay_debt`/`explore_ruin`) by `priority DESC, deadline_year` and gives full annual focus only to the top commitment.
- [ ] **R061-L0678-13** · NOT STARTED · Personal values change gradually from experiences, learning and relationships rather than arbitrary random rewrites…
- [ ] **R061-L0678-14** · NOT STARTED · Make cultural norms and institutions influences, not complete personality scripts.
- [ ] **R061-L0680-1** · NOT STARTED · Decision modules: needs planner (work, eat, care, rest, housing); relationship planner (meet, support, cooperate, t…
- [ ] **R061-L0680-2** · NOT STARTED · All are candidate producers, not direct database writers.
- [ ] **R061-L0680-3** · NOT STARTED · For routine actions use rules/utility; for complex uncertain research or major decisions optionally request one sha…
- [x] **R061-L0680-4** · SOURCE IMPLEMENTED · Local fallback always works without internet or model. _(Evidence: `mandate_sim/society/decision_engine.py`, `mandate_sim/society/decision_broker.py`, `mandate_sim/runtime/llm_replay.py`.)_
- [x] **R061-L0680-5** · SOURCE IMPLEMENTED · Each actor's private knowledge is scoped, including memory, access to scripture chapters, observed assessments and … — Evidence: `episodic_memory.py`, `site_knowledge.py` (`site_discoveries`), and `scripture_transmission.py` (`chapters_bitmask`) scope knowledge per individual actor.
- [x] **R061-L0680-6** · SOURCE IMPLEMENTED · Trust and source reliability derive from actual interactions. — Evidence: `mandate_sim/society/relationship_ties.py` `_step_ties()` updates `social_ties.trust` and `relationship_impressions.perceived_reliability`/`evidence_count` from recorded kinship links and dated `events`.
- [x] **R061-L0680-7** · SOURCE IMPLEMENTED · Claim records subject/predicate/value, source, original evidence if known, confidence, timestamp, visibility, statu… — Evidence: `mandate_sim/society/rumor_provenance.py` (`rumor_claims`, `rumor_deliveries`, `rumor_discredits`) stores `root_claim`, `topic`, `polarity`, `truth_status`, `root_digest`, `hop_count`, `confidence`, `origin_year`, and explicit retractions.
- [x] **R061-L0680-8** · SOURCE IMPLEMENTED · Repeated copies of same rumor are not independent confirmation; actor can only detect common origin if accessible. — Evidence: `mandate_sim/society/rumor_provenance.py` (`rumor_claims`, `rumor_deliveries`, `rumor_discredits`) tracks root provenance and deduplicates shared-root echoes.
- [ ] **R061-L0680-9** · NOT STARTED · Conversation is a structured transaction: request, offer, disclosure, promise, refusal, lesson, debate, threat as a…
- [ ] **R061-L0680-10** · NOT STARTED · Natural text optional cosmetic rendering.
- [ ] **R061-L0680-11** · NOT STARTED · Claims actually transmitted to recipients, with access restrictions and comprehension; no secret universal knowledg…
- [x] **R061-L0680-12** · SOURCE IMPLEMENTED · Relationship state includes familiarity, trust, affection, respect, rivalry, obligation, ideological agreement and … — Evidence: `mandate_sim/society/relationship_ties.py` tracks directed `social_ties` (`familiarity`, `trust`, `respect`, `rivalry`, `obligation`) and `relationship_impressions` (`affection`, `grievance`, `fear`, `loyalty`, `ideological_agreement`, `perceived_reliability`, `evidence_count`).
- [ ] **R061-L0680-13** · NOT STARTED · Mentors may favor or refuse students for actual reasons.
- [ ] **R061-L0680-14** · NOT STARTED · Group research and sect decisions require real collaboration and partial knowledge; organizations have scoped share…
- [ ] **R061-L0682-1** · NOT STARTED · Scheduling priorities: critical life/resource conditions, deadlines, scheduled jobs, local opportunities, routine n…
- [ ] **R061-L0682-2** · NOT STARTED · Actor fidelity affects wake frequency/detail, not basic identity or access.
- [ ] **R061-L0682-3** · NOT STARTED · Any ordinary person may become notable through actual event.
- [ ] **R061-L0682-4** · NOT STARTED · Preserve plan progress and significant state transitions for later history expansion.
- [x] **R061-L0682-5** · SOURCE IMPLEMENTED · Model returns typed intents only; no executable code, real-world weapon guidance or unrestricted tools. _(Evidence: `mandate_sim/runtime/llm_replay.py` bounded replay; `mandate_sim/society/advisor_budget.py` `advisor_requests`.)_
- [ ] **R061-L0682-6** · NOT STARTED · No external AI requirement or live provider benchmark in current writing sprint; implement adapter and local planne…
- [ ] **R061-L0682-7** · NOT STARTED · Future provider validation and comparison deferred.
- [ ] **R061-L0682-8** · NOT STARTED · Do not block world advancement waiting for optional model; define local fallback and recorded inclusion order.

## 062 — Observer CLI is the first actual user experience

Candidate source: `mandate_sim/runtime/registry.py`, `mandate_sim/world/observer.py`.

Database, scheduler/executor, dependencies and observer: unassessed per unit.

- [ ] **R062-L0686-1** · NOT STARTED · Build a working textual console early and extend it with every subsystem.
- [ ] **R062-L0686-2** · NOT STARTED · Start paused at a main menu: new world, load world, configuration, advance, world overview, find person/organizatio…
- [ ] **R062-L0686-3** · NOT STARTED · Prefer concise tables with pagination and stable IDs.
- [ ] **R062-L0686-4** · NOT STARTED · Commands and aliases share one parser and query API, no direct query-generated world changes. new --seed --populati…
- [ ] **R062-L0686-5** · NOT STARTED · World overview shows actual date, living population, active cultivators, realm distributions, active sects, highest…
- [x] **R062-L0686-6** · SOURCE IMPLEMENTED · No fabricated prose. _(Evidence: deterministic SQL-backed formatting in `mandate_sim/world/observer.py`, `mandate_sim/tools/observer_contract.py`, `mandate_sim/tools/reports.py`.)_
- [ ] **R062-L0686-7** · NOT STARTED · Person view: identity/age/site, life status, occupation, affiliations, family, relationships, goals/plans, skills, …
- [ ] **R062-L0686-8** · NOT STARTED · Inspector supports true observer view and explicitly selected in-world perception view.
- [ ] **R062-L0686-9** · NOT STARTED · Include entities that are mortal, dead, ascended, nonhuman and rootless; no focus solely on elites.
- [ ] **R062-L0688-1** · NOT STARTED · Additional commands: cultivation profile <id>, cultivation anatomy <id>, cultivation bottlenecks <id>, cultivation …
- [ ] **R062-L0688-2** · NOT STARTED · Names can be ambiguous; show matched IDs rather than choosing silently.
- [x] **R062-L0688-3** · SOURCE IMPLEMENTED · Every display reads actual state. _(Evidence: `mandate_sim/tools/observer_contract.py` verifies 99/99 registered tables exist in source; live SQL queries across `inspect()` functions.)_
- [ ] **R062-L0688-4** · NOT STARTED · Summary events for births/deaths, advancements, failed breakthroughs, inventions, new paths, awakened gifts, format…
- [ ] **R062-L0688-5** · NOT STARTED · A watchlist can stop conditional advance upon a matching real event.
- [ ] **R062-L0688-6** · NOT STARTED · No forced narrative; display why an action succeeded/failed from actual gate results.
- [ ] **R062-L0688-7** · NOT STARTED · Advanced history dashboards, era classification, sophisticated biography and provenance analytics are later work; r…
- [ ] **R062-L0688-8** · NOT STARTED · Basic command-line charts may use text, not graphical assets.
- [x] **R062-L0690-1** · SOURCE IMPLEMENTED · God mode is optional and separate, default disabled. _(Evidence: `mandate_sim/tools/god_mode.py` `god_interventions`, `mandate_sim/world/rules.py`.)_
- [ ] **R062-L0690-2** · NOT STARTED · Later enhancements include controlled interventions, world law edits, resource additions/removals, person changes, …
- [ ] **R062-L0690-3** · NOT STARTED · Existing god mode can be retained; use validated logged actions, explicit source/sink and separate observer permiss…
- [ ] **R062-L0690-4** · NOT STARTED · Do not add automatic god intervention to make the world 'interesting'.
- [ ] **R062-L0690-5** · NOT STARTED · A world may stagnate, suffer scarcity or lose techniques; let it happen.
- [x] **R062-L0690-6** · SOURCE IMPLEMENTED · Observer never creates data by merely inspecting it. _(Evidence: read-only `inspect()` functions and `mandate_sim/tools/checkpoints.py` `open_readonly()`.)_

## 063 — Deferred player-facing design — preserve, do not implement in this writing sprint

Candidate source: No source mapped.

Database, scheduler/executor, dependencies and observer: unassessed per unit.

- [ ] **R063-L0694-1** · DEFERRED BY SPECIFICATION · Do not drop any of the following.
- [ ] **R063-L0694-2** · DEFERRED BY SPECIFICATION · Observer mode is first.
- [ ] **R063-L0694-3** · DEFERRED BY SPECIFICATION · Character controls, sect-management UI, dynasty mode, achievement interface, quest UI, graphical world map, portrai…
- [ ] **R063-L0694-4** · DEFERRED BY SPECIFICATION · Keep architecture compatible now by using typed action intents and restricted knowledge queries for future characte…
- [ ] **R063-L0694-5** · DEFERRED BY SPECIFICATION · Player should be one actual person subject to exactly the same world mechanics; no protagonist plot armor by defaul…
- [ ] **R063-L0694-6** · DEFERRED BY SPECIFICATION · Future modes are different starting circumstances and interaction layers, not separate engines: cultivator (persona…
- [ ] **R063-L0694-7** · DEFERRED BY SPECIFICATION · Existing character mode can be retained without new feature work.
- [ ] **R063-L0694-8** · DEFERRED BY SPECIFICATION · Death options later: return to observer, continue as descendant, chosen living member, reincarnated character if ru…
- [ ] **R063-L0694-9** · DEFERRED BY SPECIFICATION · Do not silently create a descendant to rescue player.
- [ ] **R063-L0696-1** · DEFERRED BY SPECIFICATION · Starting scenarios: ordinary mortal, rootless aspirant, young clan heir, sect candidate, outer disciple, wandering …
- [ ] **R063-L0696-2** · DEFERRED BY SPECIFICATION · Difficulty arises from actual resources, knowledge, environment, mortality, competition, starting conditions and op…
- [ ] **R063-L0696-3** · DEFERRED BY SPECIFICATION · Short-term loop: explore information → choose goal → acquire resources/teacher → cultivate/practice/research → asse…
- [ ] **R063-L0696-4** · DEFERRED BY SPECIFICATION · Provide actionable choices with known costs and uncertainty; avoid idle click-grind.
- [ ] **R063-L0696-5** · DEFERRED BY SPECIFICATION · Time control with interrupt filters: offer, event, family emergency, breakthrough prep, discovery, sect obligation,…
- [ ] **R063-L0696-6** · DEFERRED BY SPECIFICATION · Routine work can be automated by player-defined policy without privileged outcome.
- [ ] **R063-L0696-7** · DEFERRED BY SPECIFICATION · Longer goals: become teacher, found clan/sect, invent scripture, discover lost/alternative path, restore damaged ro…
- [ ] **R063-L0696-8** · DEFERRED BY SPECIFICATION · Goals are optional; game has no mandatory single ending.
- [ ] **R063-L0698-1** · DEFERRED BY SPECIFICATION · Future usability: progressive disclosure, tooltips, actionable bottleneck diagnosis, side-by-side method comparison…
- [ ] **R063-L0698-2** · DEFERRED BY SPECIFICATION · Show known vs unknown information; observer true view is not available to ordinary character unless explicitly chos…
- [ ] **R063-L0698-3** · DEFERRED BY SPECIFICATION · Achievements derive from real events and may be local/global; no forced achievement-driven progression.
- [ ] **R063-L0698-4** · DEFERRED BY SPECIFICATION · Replayability: seeds, editable spiritual laws, starting scenarios, discoverable paths, technique creation, customiz…
- [ ] **R063-L0698-5** · DEFERRED BY SPECIFICATION · A future tutorial can use a small configured world and guide first goal without rewriting rules.
- [ ] **R063-L0698-6** · DEFERRED BY SPECIFICATION · Future presentation hook: 'A living cultivation world where no one is the chosen protagonist.
- [ ] **R063-L0698-7** · DEFERRED BY SPECIFICATION · Invent a method of immortality, build a sect, or watch your world discover the Dao.' This is a design positioning p…
- [ ] **R063-L0698-8** · DEFERRED BY SPECIFICATION · When appropriate later, public demo, community feedback, store page, trailer and open playtesting; no current marke…

## 064 — Additional content packs and novel-derived design prompts

Candidate source: `mandate_sim/society/festival_packs.py`, `mandate_sim/world/setting_profiles.py`.

Database, scheduler/executor, dependencies and observer: unassessed per unit.

- [x] **R064-L0702-1** · SOURCE IMPLEMENTED · Build original content data, not copies of novel characters, names, scenes, prose, exact named proprietary systems … _(Evidence: original fictional packs/profiles in `mandate_sim/society/festival_packs.py`, `mandate_sim/world/setting_profiles.py`, `mandate_sim/tools/content_packs.py`.)_
- [ ] **R064-L0702-2** · NOT STARTED · Representative inspiration references reviewed at publisher/authorized platform level: A Record of a Mortal’s Journ…
- [ ] **R064-L0702-3** · NOT STARTED · These are selective synopsis-level inspirations, not a claim of having read every chapter or researched every culti…
- [ ] **R064-L0702-4** · NOT STARTED · All mechanics herein are proposed original implementations, with generic genre terms.
- [ ] **R064-L0702-5** · NOT STARTED · Build content packs around mechanics and environment, not scripted versions of the novels.
- [ ] **R064-L0704-1** · NOT STARTED · Initial content families: five-element balance, celestial cycle, hidden soul ecology, symbiotic organisms, living s…
- [ ] **R064-L0704-2** · NOT STARTED · Generate original names via culturally coherent word tables; names never confer mechanics.
- [ ] **R064-L0704-3** · NOT STARTED · A content pack adds law templates, materials, anatomy templates, paths, recipes, techniques, occupations, organizat…
- [ ] **R064-L0704-4** · NOT STARTED · A disabled pack should not be referenced by new generation.
- [x] **R064-L0704-5** · SOURCE IMPLEMENTED · Existing saves retain pack hash and require explicit migration if removal breaks references. _(Evidence: `mandate_sim/tools/content_packs.py` `registered_packs.content_hash` SHA-256 stored in save SQLite DB.)_
- [x] **R064-L0704-6** · SOURCE IMPLEMENTED · Future mod editor is deferred; implement data loading and sensible defaults now. _(Evidence: `mandate_sim/tools/content_packs.py` `validate_manifest()` JSON loader + `mandate_sim/world/setting_profiles.py` defaults.)_
- [ ] **R064-L0704-7** · NOT STARTED · Every pack can be used alone or combined where definitions are compatible.
- [ ] **R064-L0704-8** · NOT STARTED · No huge hand-authored library before core execution: author sufficient seed content to exercise each system, expand…

## 065 — Implementation-first sprint instructions — highest authority for the next coding session

Candidate source: `mandate.py`.

Database, scheduler/executor, dependencies and observer: unassessed per unit.

- [ ] **R065-L0708-1** · NOT STARTED · The next Work/coding session should begin actual source editing immediately after a minimal read-only inventory.
- [ ] **R065-L0708-2** · NOT STARTED · Do not generate another plan, project version, design review, or progress estimate instead of code.
- [ ] **R065-L0708-3** · NOT STARTED · Use the existing repository H:\\Mandate of Eternity if accessible; if unavailable, locate an explicitly provided cop…
- [ ] **R065-L0708-4** · NOT STARTED · Do not replace existing source with archived older prototype.
- [ ] **R065-L0708-5** · NOT STARTED · Inspect source layout, current schema, config, action interfaces and uncommitted changes only as needed to avoid du…
- [ ] **R065-L0708-6** · NOT STARTED · Reuse working code, maintain compatible interfaces, add missing behavior and wire it into scheduler/executor/CLI.
- [x] **R065-L0708-7** · SOURCE IMPLEMENTED · Preserve unrelated user changes and saves. _(Evidence: additive schemas only; `retreats.py` `seclusion_plans` preserved untouched.)_
- [x] **R065-L0708-8** · SOURCE IMPLEMENTED · Never run destructive migrations on an actual user save without backup/explicit approval; write migration code now,… _(Evidence: additive `FEATURE_SCHEMAS` in `mandate.py`; `checkpoints.py` backup guards.)_
- [x] **R065-L0708-9** · SOURCE IMPLEMENTED · Do not perform software testing in this sprint: no pytest/unittest, smoke tests, trial game runs, benchmarks, profi… _(Evidence: static syntax/SQL audits only via `compileall` and Python AST/regex scripts.)_
- [x] **R065-L0708-10** · SOURCE IMPLEMENTED · Existing tests should be kept untouched unless directly required for source compatibility, and not executed. _(Evidence: zero test files executed or removed.)_
- [ ] **R065-L0708-11** · NOT STARTED · Record obvious uncertainties and known incomplete integration without spending the sprint on verification.
- [ ] **R065-L0708-12** · NOT STARTED · Software tests and error-fixing are a subsequent phase.
- [ ] **R065-L0708-13** · NOT STARTED · Essential runtime validation (permissions, costs, input bounds, lifecycle, transaction semantics, no arbitrary exec…
- [ ] **R065-L0708-14** · NOT STARTED · In-world research experiments, alchemical failures, breakthrough checks and actor decisions are actual simulation m…
- [ ] **R065-L0708-15** · NOT STARTED · No performance/stability audit now beyond straightforward production-safe architecture.
- [ ] **R065-L0708-16** · NOT STARTED · Basic event provenance and persistence remain necessary, advanced history expansion later.
- [ ] **R065-L0710-1** · NOT STARTED · Work in dependency order; use small reusable services/registries and data packs rather than thousands of nearly ide…
- [ ] **R065-L0710-2** · NOT STARTED · First implement common contracts and default data; then complete connected behaviors.
- [ ] **R065-L0710-3** · NOT STARTED · If a dependency missing, add its smallest real implementation and immediately continue.
- [ ] **R065-L0710-4** · NOT STARTED · For each domain deliver persistent data, production logic, actual action registration, scheduled updates where appl…
- [ ] **R065-L0710-5** · NOT STARTED · A module with only names, comments, pass, empty TODO methods, hardcoded fake events or random lore is not an implem…
- [ ] **R065-L0710-6** · NOT STARTED · A shared generic executor with domain-specific rule definitions counts when it genuinely performs the actions.
- [ ] **R065-L0710-7** · NOT STARTED · Favor finite deterministic fallback and useful simple implementation over unnecessarily complex architecture.
- [ ] **R065-L0710-8** · NOT STARTED · Keep implementation progress in compact machine-readable or Markdown checklist (status existing-unverified, written…
- [ ] **R065-L0710-9** · NOT STARTED · If a section requires a schema decision, use adjustable defaults in this document and record deviation rather than …
- [ ] **R065-L0710-10** · NOT STARTED · If actual repository differs, use existing contract names and map logical names.
- [ ] **R065-L0710-12** · NOT STARTED · No additional full-scale history layer.
- [ ] **R065-L0710-13** · NOT STARTED · Write code continuously within available execution and context budget, preserve work at coherent boundaries, no art…
- [ ] **R065-L0710-14** · NOT STARTED · If execution ends before all packages written, state actual completion and precise remaining source work.
- [ ] **R065-L0710-15** · NOT STARTED · Do not promise total completion within a few hours: repository size, agent tool access, code generation, integratio…
- [ ] **R065-L0710-16** · NOT STARTED · The user requests maximum implementation throughput in a few hours, not a guarantee of correctness or completion.
- [ ] **R065-L0714-1** · NOT STARTED · Work group / Write in this sprint / Required connection
- [x] **R065-L0716-1** · SOURCE IMPLEMENTED · A. Existing repo integration / Inventory source/schema; adapt package boundaries; ID/time/RNG/config types, typed a… _(Evidence: `mandate.py`, `scheduler.py`, `tasks.py`, `work_contracts.py`, `integrity_ledger.py`, `causality_log.py`, `schema_contract.py`.)_
- [x] **R065-L0717-1** · SOURCE IMPLEMENTED · B. World and population / Region/site/fields, seeded generation, travel, births/deaths, genealogy, household, ordin… _(Evidence: `demography.py`, `genealogy_graph.py`, `households.py`, `health.py`, `climate_regimes.py`, `fields.py`, `roads.py`.)_
- [x] **R065-L0718-1** · SOURCE IMPLEMENTED · C. Observer foundation / CLI new/load/save/advance, overview, search/person/site inspection, command registry / Obs… _(Evidence: `registry.py`, `observer.py`, `observer_contract.py`, `checkpoints.py`, `world_digest.py`.)_
- [x] **R065-L0719-1** · SOURCE IMPLEMENTED · D. Spiritual laws and cultivation / Typed law registry, energy ledger, anatomy, roots/traits, profiles, paths/realm… _(Evidence: `anatomy.py`, `meridians.py`, `energy_resonance.py`, `foundations.py`, `breakthrough_pipeline.py`, `tribulations.py`, `seclusion_scheduler.py`.)_
- [x] **R065-L0720-1** · SOURCE IMPLEMENTED · E. Knowledge and invention / Principles, mastery, components, compiler, research projects, chapter vessels, learnin… _(Evidence: `technique_compiler.py`, `technique_invention.py`, `architecture_research.py`, `replications.py`, `manuscript_writing.py`, `scripture_editions.py`.)_
- [x] **R065-L0721-1** · SOURCE IMPLEMENTED · F. Advanced cultivation / Dao, gifts, bloodlines, dual paths, rare constitutions, inner domains, souls/karma/fate/a… _(Evidence: `dao.py`, `bloodlines.py`, `gift_curses.py`, `realm_discoveries.py`, `pocket_domain_ops.py`, `identity_continuity.py`, `karma_recognition.py`, `frontier_realms.py`.)_
- [x] **R065-L0722-1** · SOURCE IMPLEMENTED · G. Craft and ecology / Material lots, finite nodes, plant/beast lifecycle, spiritual farms, craft professions, alch… _(Evidence: `material_provenance.py`, `crafting_engine.py`, `recipe_lineages.py`, `talisman_engineering.py`, `formation_engineering.py`, `artifact_refinement.py`, `spirit_terraces.py`, `husbandry_contracts.py`.)_
- [x] **R065-L0723-1** · SOURCE IMPLEMENTED · H. Opportunities and economy / Discovery, secret sites, inheritance, inventory, market, credit, jobs, transport, su… _(Evidence: `opportunity_convergence.py`, `archaeology_layers.py`, `market_clearing.py`, `household_ledgers.py`, `economic_edge_cases.py`, `relay_logistics.py`, `custody_vaults.py`.)_
- [x] **R065-L0724-1** · SOURCE IMPLEMENTED · I. Society and civilization / Clan/sect/guild/state policies, offices, teaching, missions, succession, land, law, d… _(Evidence: `sects.py`, `clans.py`, `org_governance.py`, `institutional_traditions.py`, `territorial_charters.py`, `tribunal_records.py`, `diplomacy_ledger.py`, `tech_adoption.py`.)_
- [x] **R065-L0725-1** · SOURCE IMPLEMENTED · J. Cognition / Scoped perception, independent memories/claims, local goal/plan producer, life/cultivation/research/… _(Evidence: `cognitive_state.py`, `decision_engine.py`, `beliefs.py`, `llm_replay.py`, `advisor_budget.py`, `decision_broker.py`.)_
- [x] **R065-L0726-1** · SOURCE IMPLEMENTED · K. Observer expansion / Domain query registration, filters, comparison, alerts, watchlists, conditional advancement… _(Evidence: `observer_contract.py` 99/99 tables, `counter_definitions.py`, `quality_metrics.py`, zero duplicate `Query` names.)_
- [x] **R065-L0727-1** · SOURCE IMPLEMENTED · L. Configuration and integration / Content packs and default seed definitions, cross-domain event routes, configura… _(Evidence: `rules.py` 202 typed `SETTINGS`, `content_packs.py` `validate_manifest()`, `failure_propagation.py`.)_
- [ ] **R065-L0728-1** · DEFERRED BY SPECIFICATION · Later (explicitly deferred) / Software tests, bug fixing, deep stability, benchmarks, extended history/era analytic…
- [ ] **R065-L0730-1** · NOT STARTED · Recommended implementation rhythm within the session: establish foundational contracts once, write source in cohere…
- [ ] **R065-L0730-2** · NOT STARTED · Prioritize cultivation D/E/F strongly once shared services exist, not exclusively at expense of the other world sys…
- [x] **R065-L0730-3** · SOURCE IMPLEMENTED · If time limited, maximize useful connected behavior, not line count. _(Evidence: Batches 78–79 wired 24/24 Batch 51–59 domain tables into live downstream simulation loops.)_
- [x] **R065-L0730-4** · SOURCE IMPLEMENTED · Keep model calls local/optional and all engine mechanics usable with deterministic local fallback. _(Evidence: `decision_engine.py`, `llm_replay.py`, `rules.py` `decision-broker=0` default.)_
- [ ] **R065-L0730-5** · NOT STARTED · Core future compatibility: every player action will be an ordinary ActionIntent, every actual result an event/delta…
- [ ] **R065-L0730-6** · NOT STARTED · This enables future expansion without rewriting core.
- [ ] **R065-L0732-1** · NOT STARTED · The additional contracts in Part XIII must be folded into these same work groups using the mapping in section 85.
- [ ] **R065-L0732-2** · NOT STARTED · They are not a separate release or a requirement to repeat existing modules.
- [ ] **R065-L0736-1** · NOT STARTED · Domain / Example registered intents and follow-up
- [ ] **R065-L0738-1** · NOT STARTED · Life / form_household, care_for, study_skill, apply_for_work, move_residence, settle_estate → lifecycle/household/n…
- [ ] **R065-L0739-1** · NOT STARTED · Travel / plan_route, depart, arrive, survey, seek_mentor → site/inventory/perception/opportunity
- [ ] **R065-L0740-1** · NOT STARTED · Cultivation / learn_chapter, practice, refine_pool, construct_structure, begin_seclusion, attempt_breakthrough, rep…
- [ ] **R065-L0741-1** · NOT STARTED · Research / form_hypothesis, design_candidate, reserve_experiment, observe_result, revise, codify, publish, teach → …
- [ ] **R065-L0742-1** · NOT STARTED · Supernatural / attune, activate_effect, create_domain, maintain_domain, awaken_trait, bind_vessel, ascend → lawful …
- [ ] **R065-L0743-1** · NOT STARTED · Craft/ecology / harvest, plant, breed, refine_material, craft, repair, place_formation, charge, diagnose, treat → l…
- [ ] **R065-L0744-1** · NOT STARTED · Economy / place_order, settle_trade, hire, reserve_service, contract_transport, deliver, pay_debt → ledger, custody…
- [ ] **R065-L0745-1** · NOT STARTED · Society / found_org, apply_membership, promote, assign_mission, allocate_budget, elect, petition, negotiate_treaty,…
- [ ] **R065-L0746-1** · NOT STARTED · Cognition / observe, communicate, request, offer, accept, refuse, reflect, change_goal → memory/beliefs/plans scope…
- [ ] **R065-L0747-1** · NOT STARTED · Observer / Read-only query commands, explicit time advance, save/load and later authorized god action → no silent m…
- [ ] **R065-L0751-1** · NOT STARTED · Report changed files and logical systems written; what is genuinely connected; existing code retained; assumptions …
- [ ] **R065-L0751-2** · NOT STARTED · Include exact repository location/branch only if actually observed.
- [ ] **R065-L0751-3** · NOT STARTED · Report actual elapsed work or source change counts only if measured; never present unverified generated lines as wo…
- [ ] **R065-L0751-4** · NOT STARTED · Resume from concrete remaining packages in next session.
- [ ] **R065-L0751-5** · NOT STARTED · No claim of asynchronous completion or guaranteed hours.
- [ ] **R065-L0751-6** · NOT STARTED · Future verification uses retained acceptance matrix in section 36, expanded for the new systems after implementatio…
- [ ] **R065-L0756-1** · NOT STARTED · The following sections integrate the later discussion of the 72-section outline, its 13 supplementary areas and the…
- [ ] **R065-L0756-2** · NOT STARTED · They are part of the same project, not a separate version or a second simulation.
- [ ] **R065-L0756-3** · NOT STARTED · Where an earlier section already implements equivalent behavior, extend or reuse it rather than duplicate state.
- [ ] **R065-L0756-4** · NOT STARTED · New examples and numerical conventions below are adjustable design proposals, not measured results.
- [ ] **R065-L0756-5** · NOT STARTED · Section 65 remains the authority for execution: write production source first; no software tests, game runs, benchm…
- [ ] **R065-L0756-6** · NOT STARTED · Advanced historical interpretation and presentation remain deferred; the data and ordinary domain queries that make…

## 066 — Civilization-wide discovery of cultivation and unknown realms

Candidate source: `mandate_sim/cultivation/ruins.py`, `mandate_sim/institutions/libraries.py`.

Database, scheduler/executor, dependencies and observer: unassessed per unit.

- [ ] **R066-L0760-1** · NOT STARTED · Distinguish the engine's permitted structural transformations, a culture's discovered progression graph, an institu…
- [ ] **R066-L0760-2** · NOT STARTED · The engine can contain a configurable conventional realm ladder as a reference ontology while a Dawn preset has no …
- [ ] **R066-L0760-3** · NOT STARTED · A seeded realm definition is not automatically a learned method, a reachable transformation or a public classificat…
- [ ] **R066-L0760-4** · NOT STARTED · Keep separate RealmOntology, KnownMilestone, PathVersion, TransitionEvidence, RegionalClassification and KnowledgeA…
- [ ] **R066-L0760-5** · NOT STARTED · A culture may identify five stages where another uses twelve; equivalent mechanical milestones can be compared in o…
- [ ] **R066-L0760-6** · NOT STARTED · Names (including Qi Gathering/Condensation, Core Formation/Golden Core, Soul Transformation/Formation and Mahayana/…
- [x] **R066-L0760-7** · SOURCE IMPLEMENTED · New ranks are only created when a valid distinct milestone exists. _(Evidence: `mandate_sim/cultivation/realm_discoveries.py` `discovered_realm_paths` with `supporting_manifest`, `path_digest` unique, `status='verified'`.)_
- [ ] **R066-L0760-8** · NOT STARTED · No hidden universal XP ladder under an alternative path.
- [ ] **R066-L0762-1** · NOT STARTED · A civilization-wide barrier may exist because no researcher knows a prerequisite, no accessible material has the re…
- [ ] **R066-L0762-2** · NOT STARTED · Maintain blocker observations separately from actual gates.
- [ ] **R066-L0762-3** · NOT STARTED · A frontier is the set of demonstrated reachable transitions for a defined population and time, not the maximum leve…
- [ ] **R066-L0762-4** · NOT STARTED · Store first successful observation, first reproducible method, first publication, first adoption by each school and…
- [ ] **R066-L0762-5** · NOT STARTED · Some knowledge can be rediscovered even when the last successful practitioner died millennia earlier.
- [ ] **R066-L0764-1** · NOT STARTED · The first cultivator can emerge from a farmer, scholar, healer, beast, artisan or ordinary martial practitioner who…
- [ ] **R066-L0764-2** · NOT STARTED · Candidate generation operates on actually known mundane practices and observed phenomena.
- [ ] **R066-L0764-3** · NOT STARTED · Initial discovery opportunities should be reachable under the selected preset, but not guaranteed in an arbitrary n…
- [ ] **R066-L0764-4** · NOT STARTED · Subsequent eras may remain at a single barrier for thousands of years, leap after a conceptual discovery, split int…
- [ ] **R066-L0764-5** · NOT STARTED · Example chain (not scripted): observation of an environmental anomaly → provisional intake method → validated struc…
- [ ] **R066-L0764-6** · NOT STARTED · A discovered transition only reaches a population after actual communication, teaching, materials and successful pr…
- [ ] **R066-L0764-7** · NOT STARTED · A researcher who discovers the next realm need not personally attain it.
- [ ] **R066-L0764-8** · NOT STARTED · A mortal scholar can make a fundamental contribution through observation, experiment or collaboration.
- [x] **R066-L0764-9** · SOURCE IMPLEMENTED · Keep failed transitions, abandoned paths and minority alternatives; do not overwrite them when an orthodox standard… _(Evidence: `discovered_realm_paths.status` retains `'hypothesis'|'trialed'|'verified'|'abandoned'` rows permanently.)_
- [ ] **R066-L0766-1** · NOT STARTED · Implementation: frontier(scope, as_of_tick), record_milestone_evidence, propose_transition, validate_transition, pu…
- [ ] **R066-L0766-2** · NOT STARTED · Use typed discovery events and chapter-level access.
- [ ] **R066-L0766-3** · NOT STARTED · Expose basic current frontier and personal known transitions in CLI; later derive stagnation duration, scientific r…

## 067 — Cultivation quality, hidden levels, degradation and specialized progression

Candidate source: `mandate_sim/cultivation/foundations.py`, `mandate_sim/cultivation/paths.py`.

Database, scheduler/executor, dependencies and observer: unassessed per unit.

- [ ] **R067-L0770-1** · PARTIALLY IMPLEMENTED · Expand sections 40–48 using a common structure rather than ad hoc realm exceptions. · capability.snapshot, path_seals, trial_milestones and public_assessments in capability PERSON
- [x] **R067-L0770-2** · SOURCE IMPLEMENTED · Keep public_rank, claimed_rank, perceived_rank, actual_path_state, maximum_historical_attainment, active_capability… _(Evidence: `mandate_sim/cultivation/capability.py` `Snapshot`/`snapshot()`/`public_assessments`, `path_seals`.)_
- [ ] **R067-L0770-3** · PARTIALLY IMPLEMENTED · Half-step realm is a partial transformation with specific completed milestones and prerequisites still unmet; false… · capability.snapshot, path_seals, trial_milestones and public_assessments in capability PERSON
- [ ] **R067-L0770-4** · NOT STARTED · Artificial advancement can provide some effects but must pay real cost and may leave permanent limitations.
- [x] **R067-L0770-5** · SOURCE IMPLEMENTED · Sealing restricts access to actual structures rather than erasing the historical realm. _(Evidence: `mandate_sim/cultivation/capability.py` `path_seals`/`sealed()`/`plan()`/`resolve()` preserves `people.realm`.)_
- [x] **R067-L0770-6** · SOURCE IMPLEMENTED · A weakened immortal may retain knowledge and maximum historical attainment while current capability is low. _(Evidence: `mandate_sim/cultivation/capability.py` `Snapshot` + `public_assessments` separates historical attainment from active capability.)_
- [ ] **R067-L0770-7** · NOT STARTED · A low-rank master can excel in a narrow specialty without invalidating structural gates.
- [ ] **R067-L0772-1** · PARTIALLY IMPLEMENTED · Define quality profiles as multiple bounded dimensions: purity, capacity, stability, control, flexibility, efficien… · snapshot dimensions and versioned structure_investments, structure-work and capability
- [ ] **R067-L0772-2** · PARTIALLY IMPLEMENTED · A perfect foundation is a particular feasible region of these dimensions under a path version, not infinite quality… · snapshot dimensions and versioned structure_investments, structure-work and capability
- [ ] **R067-L0772-3** · PARTIALLY IMPLEMENTED · Store original build choices; optional refinements trade time/resources for specific improvements. · snapshot dimensions and versioned structure_investments, structure-work and capability
- [ ] **R067-L0772-4** · PARTIALLY IMPLEMENTED · Include technique-switching adaptation, accumulated incompatible residue, sustained overload, injury, prolonged neg… · conditions.practice, spiritual_condition_changes and conditions
- [ ] **R067-L0772-5** · NOT STARTED · Loss of fluency, decline in active reserves and true structural regression are separate.
- [ ] **R067-L0772-6** · NOT STARTED · Inactivity does not automatically destroy an established realm unless its documented maintenance rule demands upkee…
- [ ] **R067-L0772-7** · NOT STARTED · Temporary boosts have scope, expiry, cost and aftereffects.
- [ ] **R067-L0772-8** · NOT STARTED · Overlapping boosts share declared stacking categories and caps.
- [ ] **R067-L0772-9** · NOT STARTED · Lifespan sacrifices deduct a finite reserve and use the proper age regime; repeated advancement does not reset birt…
- [ ] **R067-L0772-10** · NOT STARTED · Chronological, biological, spiritual and subjective elapsed ages are independently derived.
- [x] **R067-L0774-1** · SOURCE IMPLEMENTED · Use a CapabilitySnapshot at the relevant tick to derive actual action eligibility from active structures, mastery, … _(Evidence: `mandate_sim/cultivation/capability.py` `snapshot()`/`Snapshot`/`bounded()` recomputes from live tables.)_
- [x] **R067-L0774-2** · SOURCE IMPLEMENTED · Invalidate cached capabilities on dependencies changing, not just realm change. _(Evidence: `mandate_sim/cultivation/capability.py` `snapshot()` derives directly from current DB state rather than stale realm-only caches.)_
- [ ] **R067-L0774-3** · PARTIALLY IMPLEMENTED · Estimate readiness with the actor's own evidence; do not leak a concealed condition via a diagnostic. · capability.snapshot recomputes on demand, tournaments.score, scheduled path seals and structural repairs
- [ ] **R067-L0774-4** · PARTIALLY IMPLEMENTED · Include request_assessment, seal_path, unseal_path, suspend_training, rebuild_foundation, maintain_structure, resol… · capability.snapshot recomputes on demand, tournaments.score, scheduled path seals and structural repairs
- [ ] **R067-L0774-5** · NOT STARTED · Include historical versions of lifespan curves and use old regimes up to change time.

## 068 — Martial arts curricula, personal styles and intellectual genealogy

Candidate source: `mandate_sim/society/combat_schools.py`, `mandate_sim/society/martial_curricula.py`, `mandate_sim/cultivation/personal_styles.py`.

Database, scheduler/executor, dependencies and observer: unassessed per unit.

- [ ] **R068-L0778-1** · NOT STARTED · Source unit in section 68
- [ ] **R068-L0778-2** · NOT STARTED · Source unit in section 68
- [ ] **R068-L0778-3** · NOT STARTED · Source unit in section 68
- [ ] **R068-L0778-4** · NOT STARTED · Source unit in section 68
- [ ] **R068-L0778-5** · NOT STARTED · Source unit in section 68
- [ ] **R068-L0778-6** · NOT STARTED · Source unit in section 68
- [ ] **R068-L0778-7** · NOT STARTED · Source unit in section 68
- [ ] **R068-L0778-8** · NOT STARTED · Source unit in section 68
- [ ] **R068-L0778-9** · NOT STARTED · Source unit in section 68
- [ ] **R068-L0778-10** · NOT STARTED · Source unit in section 68
- [ ] **R068-L0778-11** · NOT STARTED · Source unit in section 68
- [ ] **R068-L0780-1** · NOT STARTED · Source unit in section 68
- [ ] **R068-L0780-2** · NOT STARTED · Source unit in section 68
- [ ] **R068-L0780-3** · NOT STARTED · Source unit in section 68
- [ ] **R068-L0780-4** · NOT STARTED · Source unit in section 68
- [ ] **R068-L0780-5** · NOT STARTED · Source unit in section 68
- [ ] **R068-L0780-6** · NOT STARTED · Source unit in section 68
- [ ] **R068-L0782-1** · NOT STARTED · Source unit in section 68
- [ ] **R068-L0782-2** · NOT STARTED · Source unit in section 68
- [ ] **R068-L0782-3** · NOT STARTED · Source unit in section 68
- [ ] **R068-L0782-4** · NOT STARTED · Source unit in section 68
- [ ] **R068-L0782-5** · NOT STARTED · Source unit in section 68
- [ ] **R068-L0782-6** · NOT STARTED · Source unit in section 68
- [ ] **R068-L0782-7** · NOT STARTED · Source unit in section 68
- [ ] **R068-L0784-1** · NOT STARTED · Source unit in section 68
- [ ] **R068-L0784-2** · NOT STARTED · Source unit in section 68
- [ ] **R068-L0784-3** · NOT STARTED · Source unit in section 68
- [ ] **R068-L0784-4** · NOT STARTED · Source unit in section 68
- [ ] **R068-L0784-5** · NOT STARTED · Source unit in section 68

## 069 — Research institutions, experimental quality and transmission economics

Candidate source: `mandate_sim/research.py`, `mandate_sim/institutions/research_partnerships.py`.

Database, scheduler/executor, dependencies and observer: unassessed per unit.

- [ ] **R069-L0788-1** · NOT STARTED · Research goals: improve efficiency, reduce cost, increase reliability, widen species/root compatibility, repair str…
- [ ] **R069-L0788-2** · NOT STARTED · Research is not always aimed at stronger supernatural effects.
- [ ] **R069-L0788-3** · NOT STARTED · Define ResearchQuestion, HypothesisVersion, ExperimentProtocol (typed abstract in-world experiment), InstrumentCali…
- [ ] **R069-L0788-4** · NOT STARTED · Separate known facts, claims, conjectures, validated effects and unpublished results.
- [ ] **R069-L0788-5** · NOT STARTED · Instruments have finite precision, operating limits and calibration costs.
- [ ] **R069-L0788-6** · NOT STARTED · A researcher may obtain no result because the instrument cannot measure the relevant effect, not because the law is…
- [ ] **R069-L0788-7** · NOT STARTED · Experiments record conditions, resource inputs, measurements, uncertainty and negative results.
- [ ] **R069-L0788-8** · NOT STARTED · Claims only update confidence when evidence changes.
- [ ] **R069-L0788-9** · NOT STARTED · No real hazardous procedures.
- [ ] **R069-L0790-1** · NOT STARTED · Long projects require access permissions, site, time, supplies, team responsibilities, maintenance and owner succes…
- [ ] **R069-L0790-2** · NOT STARTED · A researcher can die, retire, migrate, lose funding, be promoted or change interests; remaining work and notebooks …
- [ ] **R069-L0790-3** · NOT STARTED · Partial work survives in its real medium, with potential loss.
- [ ] **R069-L0790-4** · NOT STARTED · Support anonymous publications, named and pseudonymous authors, posthumous publication, delayed release, research l…
- [ ] **R069-L0790-5** · NOT STARTED · Attribution disputes alter in-world beliefs; authoritative contributor records remain.
- [ ] **R069-L0790-6** · NOT STARTED · An institution may be unable to reproduce a famous method without its original instrument or missing materials.
- [ ] **R069-L0790-7** · NOT STARTED · Citation counts, access counts, adoption and actual measured effectiveness are distinct metrics.
- [ ] **R069-L0792-1** · NOT STARTED · Learning economy: instructors have lesson capacity, fees or institutional duties, individual teaching effectiveness…
- [ ] **R069-L0792-2** · NOT STARTED · A gifted researcher may teach poorly.
- [ ] **R069-L0792-3** · NOT STARTED · Students can drop out or master only practical effects.
- [ ] **R069-L0792-4** · NOT STARTED · Translation preserves original version, interpreted text and evidence of missing sections.
- [ ] **R069-L0792-5** · NOT STARTED · Dictionaries, notation guides, public lectures, traveling masters, school exchange, correspondence, copying, printi…
- [ ] **R069-L0792-6** · NOT STARTED · Archives contain physical copies and records, not instantaneous network-wide unlock.
- [ ] **R069-L0792-7** · NOT STARTED · Add preservation priorities, catalog entries, loan due dates, damaged returns, transcription queues and access audi…
- [ ] **R069-L0792-8** · NOT STARTED · An archived technique is not available simply because an observer can query it.

## 070 — Long-term spiritual eras, rare phenomena and world equilibrium

Candidate source: `mandate_sim/world/cosmic_cycles.py`, `mandate_sim/world/eras.py`.

Database, scheduler/executor, dependencies and observer: unassessed per unit.

- [ ] **R070-L0796-1** · NOT STARTED · Spiritual abundance, resource supply, research institutions, adoption and environmental health may rise or fall ind…
- [ ] **R070-L0796-2** · NOT STARTED · The simulation should support golden ages, dark ages, resurgence, secular periods, stagnation, migrations, lost sup…
- [x] **R070-L0796-3** · SOURCE IMPLEMENTED · FieldRegime and LawRegime store effective intervals and transition causes. _(Evidence: `mandate_sim/world/era_dynamics.py` `spiritual_tide_cycles`, `mandate_sim/world/cosmic_cycles.py` `cosmic_turnings`, `mandate_sim/world/climate_regimes.py` `climate_regime_states`.)_
- [x] **R070-L0796-4** · SOURCE IMPLEMENTED · A cosmic tide is a configurable external source/sink or boundary condition with bounded amplitude, timing and propa… _(Evidence: `spiritual_tide_cycles.effective_tide` in `era_dynamics.py` wired into `domain_equilibrium.py`.)_
- [ ] **R070-L0796-5** · NOT STARTED · Natural vein depletion, overuse, regeneration, ley shifts, formation maintenance and rare geological/spiritual even…
- [ ] **R070-L0796-6** · NOT STARTED · Derive regional supply by actual sources, demand and reserves.
- [ ] **R070-L0796-7** · NOT STARTED · WorldCarryingCapacity is a constraint on habitat and resources, not an artificial population kill switch.
- [ ] **R070-L0796-8** · NOT STARTED · If the world cannot sustain a high-rank being under a configured law, restrict active effects, require actual maint…
- [ ] **R070-L0796-9** · NOT STARTED · No universal arbitrary suppression.
- [ ] **R070-L0798-1** · NOT STARTED · Rare phenomena: celestial alignments, seasonal resonance, spiritual storms, anomalous springs, unique treasures, co…
- [ ] **R070-L0798-2** · NOT STARTED · Each PhenomenonDefinition declares prerequisite state, occurrence intensity or threshold, duration, source, affecte…
- [ ] **R070-L0798-3** · NOT STARTED · A rare event may never occur.
- [ ] **R070-L0798-4** · NOT STARTED · Each unique object has stable identity and uniqueness scope; once destroyed, do not respawn it unless a real reprod…
- [ ] **R070-L0798-5** · NOT STARTED · Growth may take thousands of years and be interrupted by environmental change.
- [ ] **R070-L0798-6** · NOT STARTED · Avoid unconditional global reward events.
- [ ] **R070-L0798-7** · NOT STARTED · A phenomenon creates evidence or actual resources only through its registered rule.
- [ ] **R070-L0798-8** · NOT STARTED · Characters discover it by observation, communication or exploration.
- [x] **R070-L0798-9** · SOURCE IMPLEMENTED · Higher-rank activity can leave a spiritual scar, deplete a site or trigger regeneration if the world laws permit; c… _(Evidence: `mandate_sim/cultivation/spiritual_residues.py` `site_spiritual_residues` + `mandate_sim/world/site_restoration.py` `site_restoration_projects` both wired into `domain_equilibrium.py`.)_
- [ ] **R070-L0800-1** · NOT STARTED · Preserve evidence for later era classification (era compare, historical spiritual abundance, knowledge accessibilit…
- [ ] **R070-L0800-2** · NOT STARTED · Do not implement expensive historical dashboards in the writing sprint.
- [x] **R070-L0800-3** · SOURCE IMPLEMENTED · Basic current-regime and source/sink queries are production functionality. _(Evidence: `inspect()` queries in `era_dynamics.py`, `climate_regimes.py`, `domain_equilibrium.py`, and `observer_contract.py`.)_
- [ ] **R070-L0800-4** · NOT STARTED · Long-term power should neither rise forever nor be artificially forced to collapse.

## 071 — Ancient immortals, long seclusion and spiritual identity continuity

Candidate source: `mandate_sim/population/life_chapters.py`, `mandate_sim/population/mortal_anchors.py`.

Database, scheduler/executor, dependencies and observer: unassessed per unit.

- [ ] **R071-L0804-1** · PARTIALLY IMPLEMENTED · Long-lived inhabitants are actual people with commitments, aging laws, memory, goals and finite resources. · retreats.file_notices and close, seclusion_mail, beliefs.hear_report and seclusion-plans
- [ ] **R071-L0804-2** · PARTIALLY IMPLEMENTED · A cultivator may remain secluded across the fall of a dynasty, become forgotten by their descendants, return to a c… · retreats.file_notices and close, seclusion_mail, beliefs.hear_report and seclusion-plans
- [ ] **R071-L0804-3** · NOT STARTED · Do not generate such an encounter unless the relevant people, techniques and knowledge paths actually exist.
- [x] **R071-L0804-4** · SOURCE IMPLEMENTED · Seclusion persists site, activity, resource schedule, permissions, guard/support commitments, queued communications… _(Evidence: `mandate_sim/cultivation/retreats.py` `seclusion_plans`/`seclusion_mail`, `mandate_sim/cultivation/seclusion_scheduler.py` `scheduled_seclusion_plans`/`scheduled_seclusion_interruptions`, `mandate_sim/cultivation/long_seclusion.py` `deep_seclusions`.)_
- [ ] **R071-L0804-5** · NOT STARTED · Long sleep, suspended animation and active research have different time/energy/aging rules.
- [ ] **R071-L0804-6** · PARTIALLY IMPLEMENTED · When a site or supply changes, settle old regime then apply new; if the participant cannot continue, schedule an ac… · retreats.file_notices and close, seclusion_mail, beliefs.hear_report and seclusion-plans
- [x] **R071-L0804-7** · SOURCE IMPLEMENTED · Messages can expire or be stored with real custody. _(Evidence: `mandate_sim/cultivation/retreats.py` `seclusion_mail`, `file_notices()`, `close()`.)_
- [ ] **R071-L0804-8** · PARTIALLY IMPLEMENTED · A secluded person learns outside events only from legitimately available evidence after return. · retreats.file_notices and close, seclusion_mail, beliefs.hear_report and seclusion-plans
- [ ] **R071-L0806-1** · NOT STARTED · Soul continuity: distinguish biological identity, soul lineage, body/vessel, projection, spiritual presence, stored…
- [ ] **R071-L0806-2** · NOT STARTED · SoulLink defines continuity and permitted actions; Projection defines owner, finite duration, source resources, spa…
- [ ] **R071-L0806-3** · NOT STARTED · A projection must not cause duplicate physical presence, independent parentage or a second estate.
- [ ] **R071-L0806-4** · NOT STARTED · Body death, surviving soul, soul death, reincarnation, vessel change, ascension and return have explicit transition…
- [ ] **R071-L0806-5** · NOT STARTED · Whether a dead person can leave a conscious imprint depends on actual lawful creation before or at death.
- [ ] **R071-L0806-6** · NOT STARTED · A recorded message is not a conscious entity.
- [x] **R071-L0806-7** · SOURCE IMPLEMENTED · Reincarnation receives a new person ID and true biological parents; any recovered memory has a source, conditions a… _(Evidence: `mandate_sim/cultivation/soul_lineage.py` `soul_incarnation_links` links distinct existing `people` rows.)_
- [ ] **R071-L0806-8** · NOT STARTED · Old ownership, offices and legal identity do not automatically transfer.
- [ ] **R071-L0806-9** · NOT STARTED · Record mistakes about death, mistaken reincarnation claims, uncertain recognition and soul-lamp observations as cla…
- [ ] **R071-L0806-10** · NOT STARTED · Longevity can involve ongoing maintenance or deterioration; immortality is not universal invulnerability, omniscien…

## 072 — Supernatural support systems and collective practice

Candidate source: `mandate_sim/cultivation/obligations.py`, `mandate_sim/cultivation/formations.py`.

Database, scheduler/executor, dependencies and observer: unassessed per unit.

- [ ] **R072-L0810-1** · NOT STARTED · Add typed communication, attunement, identity, diagnostic, repair, transport, preservation and group-practice servi…
- [ ] **R072-L0810-2** · NOT STARTED · CommunicationChannel has endpoints/recipient authorization, range, capacity, cost, latency, expiry, interception/er…
- [ ] **R072-L0810-3** · NOT STARTED · A failed delivery does not inform recipient.
- [ ] **R072-L0810-4** · NOT STARTED · SoulLamp or bond emits only the defined limited signal, never universal location/name/status.
- [ ] **R072-L0810-5** · NOT STARTED · Aura and spiritual signature recognition is a confidence-bearing observation.
- [ ] **R072-L0810-6** · NOT STARTED · A character can conceal a realm or gift through lawful effect; known estimates age and can be incorrect.
- [ ] **R072-L0810-7** · NOT STARTED · Disguise changes visible persona not stable identity.
- [ ] **R072-L0810-8** · NOT STARTED · Public reputation uses actual attribution and beliefs.
- [x] **R072-L0812-1** · SOURCE IMPLEMENTED · GroupPracticeSession records consenting eligible participants, compatible methods, roles, site, scheduled time, res… _(Evidence: `mandate_sim/cultivation/group_practice.py` `practice_groups`/`group_places`/`group_assessments`, `mandate_sim/cultivation/collective_insight.py` `insight_seminars`.)_
- [ ] **R072-L0812-2** · PARTIALLY IMPLEMENTED · Shared resonance or teacher demonstration may improve efficiency only within law and finite source. · group_practice.enroll, depart, resolve and close, practice-group WORK
- [x] **R072-L0812-3** · SOURCE IMPLEMENTED · Participation occupies each person's time. · participants hold named practice_reservations, individual assessment rolls in group_assessments and lecture_attendance, practice-group WORK
- [ ] **R072-L0812-4** · PARTIALLY IMPLEMENTED · Cancellation/departure recomputes capacity, notifies reachable participants and settles resources. · group_practice.enroll, depart, resolve and close, practice-group WORK
- [ ] **R072-L0812-5** · PARTIALLY IMPLEMENTED · Group advancement, collective formation maintenance, communal retreats, teacher-led workshops and mutual healing us… · group_practice.enroll, depart, resolve and close, practice-group WORK
- [x] **R072-L0812-6** · SOURCE IMPLEMENTED · No automatic shared mastery. · participants hold named practice_reservations, individual assessment rolls in group_assessments and lecture_attendance, practice-group WORK
- [ ] **R072-L0812-7** · PARTIALLY IMPLEMENTED · Spiritual diagnostics and fictional physician services record observed indicators, practitioner skill, uncertainty,… · spiritual_care.assess and resolve, spiritual_cases and care-cases
- [ ] **R072-L0812-8** · PARTIALLY IMPLEMENTED · Repair depends on actual known method and material/site compatibility; permanent injury may remain. · spiritual_care.assess and resolve, spiritual_cases and care-cases
- [ ] **R072-L0812-9** · NOT STARTED · Appraisal, material identification, ancient inscription reading, geomancy and divination are distinct skills with b…
- [ ] **R072-L0812-10** · NOT STARTED · A novice may correctly recognize a broad category but not grade, provenance or flaws.
- [ ] **R072-L0812-11** · PARTIALLY IMPLEMENTED · The true observer view is never the practitioner view. · spiritual_care.assess and resolve, spiritual_cases and care-cases

## 073 — Household budgets, daily routines and personal life

Candidate source: `mandate_sim/population/households.py`, `mandate_sim/economy/household_credit.py`.

Database, scheduler/executor, dependencies and observer: unassessed per unit.

- [ ] **R073-L0816-1** · NOT STARTED · Use Household, Residence, CareCommitment, DailyRoutineTemplate, PersonalProperty, EducationRecord, LifeMilestone, P…
- [ ] **R073-L0816-2** · NOT STARTED · A person needs food/water/rest/shelter/care under species and path rules; high-level cultivation may alter needs bu…
- [ ] **R073-L0816-3** · NOT STARTED · Ordinary life includes leisure, hobbies, reading, music/art, private writing, festivals, friendship, courtship and …
- [ ] **R073-L0816-4** · NOT STARTED · A job does not occupy every waking moment.
- [ ] **R073-L0816-5** · NOT STARTED · Sparse routine templates plus event exceptions suffice; no daily full-person updates when elapsed-time accounting i…
- [x] **R073-L0816-6** · SOURCE IMPLEMENTED · Allocate activity capacity once per interval; research, travel, training, paid work and caregiving cannot double-bo… _(Evidence: `mandate_sim/runtime/tasks.py` `occupied_work_slot` unique index, `mandate_sim/economy/labor_capacity.py` `economic_labor_periods`.)_
- [ ] **R073-L0816-7** · NOT STARTED · Flexible tasks may pause and resume with actual remaining work.
- [x] **R073-L0816-8** · SOURCE IMPLEMENTED · A mortal can be historically important without ever cultivating. _(Evidence: `mandate_sim/society/local_legends.py`, `mandate_sim/economy/artisan_apprentices.py`, `mandate_sim/institutions/tribunal_records.py`.)_
- [ ] **R073-L0818-1** · NOT STARTED · Household shared and individual property remain separate.
- [ ] **R073-L0818-2** · PARTIALLY IMPLEMENTED · Residence capacity, rent, ownership, expenses, food purchases, dependents, savings, education and care obligations … — Evidence: `mandate_sim/society/household_care.py` (`household_obligations`, `household_obligation_logs`), `mandate_sim/economy/household_ledgers.py` (`household_budgets`), and `mandate_sim/economy/asset_leases.py` (`asset_leases`).
- [ ] **R073-L0818-3** · NOT STARTED · Support childhood milestones, guardians, orphan care, adoption, siblings/half siblings, legal kinship, remarriage, …
- [x] **R073-L0818-4** · SOURCE IMPLEMENTED · Biological ancestry is immutable except documented data correction, while legal relations can change. _(Evidence: `people.mother`/`father` retained permanently; `mandate_sim/population/genealogy_graph.py`.)_
- [ ] **R073-L0818-5** · NOT STARTED · A parent may die before a child is born; a scheduled birth depends on actual gestation state and viable remaining c…
- [ ] **R073-L0818-6** · NOT STARTED · Multiple births get distinct IDs.
- [ ] **R073-L0818-7** · NOT STARTED · No automatic replacement of a deceased household member.
- [ ] **R073-L0820-1** · NOT STARTED · Names and titles can change with culture, marriage, adoption, institution or achievement; keep aliases and time int…
- [ ] **R073-L0820-2** · NOT STARTED · Families may reuse ancestral names, preserve heirlooms, operate businesses, split estates or dispute succession.
- [ ] **R073-L0820-3** · NOT STARTED · Wills/last wishes have terms, witnesses/access and legal applicability.
- [x] **R073-L0820-4** · SOURCE IMPLEMENTED · Estate settlement resolves creditors, heirs, dependents, property, unfinished projects, manuscripts, contracts and … _(Evidence: `mandate_sim/population/estate_settlement.py` `estate_probate_cases`/`estate_probate_entries`, creditor-first settlement, heir distribution/escheat.)_
- [ ] **R073-L0820-5** · NOT STARTED · Unfulfilled promises persist only where still applicable; survivors may choose to honor or release them.
- [x] **R073-L0820-6** · SOURCE IMPLEMENTED · A destroyed family institution does not erase biological descendants. _(Evidence: `organizations.dissolved` never deletes `people` rows or `mother`/`father` links.)_
- [ ] **R073-L0820-7** · NOT STARTED · Census counts household and residence at a specified date, includes uncertainty for in-world records and never repl…

## 074 — Social ties, values, personal development and cognitive contract refinements

Candidate source: `mandate_sim/society/beliefs.py`, `mandate_sim/society/bonds.py`.

Database, scheduler/executor, dependencies and observer: unassessed per unit.

- [ ] **R074-L0824-1** · NOT STARTED · Retain the recovered earlier terminology as logical aliases over the mind system: Core Axioms (personal values and …
- [ ] **R074-L0824-2** · NOT STARTED · Do not create duplicate databases for these names.
- [ ] **R074-L0824-3** · NOT STARTED · LinUCB or another contextual bandit is optional later when simpler contextual learning works and can be evaluated; …
- [x] **R074-L0824-4** · SOURCE IMPLEMENTED · Keep fast procedural intelligence complete independently of model. _(Evidence: `mandate_sim/society/decision_engine.py` `_score_actions()` runs deterministically without any LLM call.)_
- [ ] **R074-L0824-5** · NOT STARTED · If a macro is unknown to actor, unavailable, obsolete or blocked by commitments, it must not execute merely because…
- [ ] **R074-L0826-1** · NOT STARTED · ValueProfile includes ambition, curiosity, tradition, independence, honesty, compassion, patience, loyalty, securit…
- [ ] **R074-L0826-2** · NOT STARTED · Represent stable temperament, acquired beliefs, current affect, social role, publicly professed values and private …
- [ ] **R074-L0826-3** · NOT STARTED · Learning updates actual evidence; affect changes on events and decays over elapsed time.
- [ ] **R074-L0826-4** · PARTIALLY IMPLEMENTED · People may change goals, beliefs, allegiances and philosophies after major experiences, age, relationships, failure… — Evidence: `mandate_sim/society/personal_commitments.py` `commitment_memory_impacts` shifts future action weights in `decision_engine._score_actions()` after fulfilled/broken commitments; allegiance/philosophy shifts live separately.
- [ ] **R074-L0826-5** · NOT STARTED · Personal vows, regrets, gratitude, obligations, grief, jealousy, rivalry, reconciliation, forgiveness and betrayal …
- [ ] **R074-L0826-6** · NOT STARTED · A directed relationship distinguishes familiarity, trust, affection, respect, grievance, fear, loyalty and perceive…
- [ ] **R074-L0826-7** · NOT STARTED · Kinship does not automatically set affection; a mentor's favor toward student does not imply reciprocation.
- [ ] **R074-L0826-8** · NOT STARTED · Social graph is sparse and evolves only through actual encounters or legitimate communication.
- [ ] **R074-L0826-9** · NOT STARTED · Do not instantiate a dense all-pairs relationship matrix.
- [x] **R074-L0828-1** · SOURCE IMPLEMENTED · Decision explanations should store relevant candidate scores, accessible information, chosen action, committed outc… _(Evidence: `mandate_sim/society/decision_engine.py` `npc_decision_logs` stores `chosen_action`, `winning_score`, `runner_up_action`, `reason_summary`.)_
- [x] **R074-L0828-2** · SOURCE IMPLEMENTED · Avoid retroactive invented motives. _(Evidence: `npc_decision_logs` written at decision time from live state tables.)_
- [ ] **R074-L0828-3** · NOT STARTED · An NPC may make a poor decision through an incomplete or false belief; the executor still enforces world constraint…
- [ ] **R074-L0828-4** · NOT STARTED · A model response cannot become a permanent belief without source access or bypass evidence restrictions.
- [ ] **R074-L0828-5** · NOT STARTED · Failure codes, query latency and handles must not leak hidden data.
- [ ] **R074-L0828-6** · NOT STARTED · If two reports share known evidence roots, repeated exposure must not be counted as independent verification; when …
- [ ] **R074-L0828-7** · NOT STARTED · Include conflicting hypotheses, correction and source retraction.
- [ ] **R074-L0828-8** · NOT STARTED · A person may choose ordinary life, retire or stop seeking immortality; no universal maximize-power utility.

## 075 — Institutional traditions, founder legacies and internal administration

Candidate source: `mandate_sim/institutions/sect_councils.py`, `mandate_sim/institutions/dynasties.py`.

Database, scheduler/executor, dependencies and observer: unassessed per unit.

- [ ] **R075-L0832-1** · PARTIALLY IMPLEMENTED · Organizations have a CharterVersion, OfficeTerm, DoctrineVersion, Facility, MembershipInterval, RankPolicy, Success… — Evidence: `mandate_sim/institutions/institution_charters.py` (`institution_charters` v1+, `charter_amendments`, `branch_schisms`) alongside `mandate_sim/institutions/succession_engine.py` (`succession_proceedings`).
- [ ] **R075-L0832-2** · NOT STARTED · Founder instructions are actual records with legal authority, optional conditions and access; future leaders can re…
- [ ] **R075-L0832-3** · NOT STARTED · Doctrinal drift requires actual teaching, policy changes or social adoption.
- [ ] **R075-L0832-4** · NOT STARTED · Institutional conservatism can inhibit new methods; younger schools may reform, leave or establish branches.
- [ ] **R075-L0832-5** · NOT STARTED · Different sects can claim the same heritage; objective branch origins and public legitimacy claims remain distinct.
- [ ] **R075-L0832-6** · NOT STARTED · A branch may become independent and retain some knowledge and assets while other property remains with parent.
- [ ] **R075-L0832-7** · NOT STARTED · A merger settles both parties' accounts and rights.
- [x] **R075-L0832-8** · SOURCE IMPLEMENTED · Succession may be contested, interim or vacant; no dead leader remains active. _(Evidence: `mandate_sim/institutions/succession_engine.py` `succession_proceedings` replaces deceased/vacant `organizations.leader`, supports `'seated'|'contested'|'vacant'`.)_
- [ ] **R075-L0832-9** · NOT STARTED · Ancient leaders may outlive generations of possible successors; leadership authority, capacity, age and rank are se…
- [ ] **R075-L0834-1** · NOT STARTED · Facility catalog: scripture pavilion, alchemy hall, refining hall, formation hall, mission/contribution board, trai…
- [ ] **R075-L0834-2** · NOT STARTED · Capacity, staffing, operating hours, access, maintenance, budgets and real inventories apply.
- [ ] **R075-L0834-3** · NOT STARTED · A facility can temporarily close, deteriorate, relocate or be repurposed.
- [ ] **R075-L0834-4** · NOT STARTED · Sect members have probation, admission, stipends, duties, promotion/demotion, leaves, retirement, expulsion, honora…
- [ ] **R075-L0834-5** · NOT STARTED · Membership and office rank do not follow cultivation automatically.
- [x] **R075-L0834-6** · SOURCE IMPLEMENTED · Contributions have escrow or authorized budget, fulfillment predicate and one-time redemption. — Evidence: `mandate_sim/cultivation/sect_contributions.py` (`contribution_accounts`, `contribution_ledger`) enforces stock-backed redemptions against live `material_lots` and waitlists when unavailable.
- [ ] **R075-L0834-7** · NOT STARTED · Merit, sponsorship, political relationships and available vacancies can affect advancement without forcing universa…
- [ ] **R075-L0834-8** · NOT STARTED · Quotas and succession rules configurable per institution.
- [ ] **R075-L0836-1** · NOT STARTED · Events include founding anniversaries, public teaching, recruitment seasons, inter-school exchange, formal abstract…
- [x] **R075-L0836-2** · SOURCE IMPLEMENTED · Competition has announced rules, eligibility, venue, actual entrant IDs, judging evidence, costs, rewards escrow an… _(Evidence: `mandate_sim/institutions/tournaments.py` `tournaments`/`tournament_entries`.)_
- [ ] **R075-L0836-3** · NOT STARTED · Rankings are observed competition records, not true universal power.
- [ ] **R075-L0836-4** · NOT STARTED · Reputation can differ across regions and institutions.
- [ ] **R075-L0836-5** · NOT STARTED · Avoid granting rewards based on a generated narrative.
- [ ] **R075-L0836-6** · NOT STARTED · Historical founder statues, memorials, ancestral halls, preserved doctrine texts and school traditions are actual w…

## 076 — Political geography, law, public works and civic life

Candidate source: `mandate_sim/institutions/petitions.py`, `mandate_sim/economy/projects.py`.

Database, scheduler/executor, dependencies and observer: unassessed per unit.

- [ ] **R076-L0840-1** · NOT STARTED · Territorial layers: geographic region, settlement jurisdiction, sovereign claim, land parcel, usage lease, resource…
- [ ] **R076-L0840-2** · NOT STARTED · Rights have scope, effective dates, parties, authority and conflict rules.
- [ ] **R076-L0840-3** · NOT STARTED · A border change does not teleport residents, transfer every private item or alter beliefs automatically.
- [ ] **R076-L0840-4** · PARTIALLY IMPLEMENTED · Governance offices, citizenship/residence, census records, tax rolls, exemptions, trade licenses, public budgets, l… — Evidence: Coexisting modules in `public_budgets.py` (`public_budget_allocations`), `guild_licensing.py` (`profession_licenses`), `law_enforcement.py` (`offense_records`), and `civic_censuses`; tax exemption rules remain separate.
- [ ] **R076-L0840-5** · NOT STARTED · Cases record claims, evidence, jurisdiction, decision, enforcement and status; truth separate from adjudication.
- [ ] **R076-L0840-6** · NOT STARTED · A legal result may be wrong if evidence incomplete.
- [ ] **R076-L0840-7** · NOT STARTED · Pardon, fine, restitution, legal transfer, public relief, asylum, migration and reform are explicit abstract game e…
- [x] **R076-L0840-8** · SOURCE IMPLEMENTED · No real criminal or operational violent guidance. _(Evidence: abstract civil/tribunal records only in `tribunal_records.py`, `appeals.py`, `community.py`.)_
- [x] **R076-L0840-9** · SOURCE IMPLEMENTED · Conflicts remain abstract state and resource outcomes under section 26/60. _(Evidence: `mandate_sim/institutions/diplomacy_ledger.py`, `mandate_sim/institutions/territorial_charters.py`.)_
- [x] **R076-L0842-1** · SOURCE IMPLEMENTED · Public institutions maintain roads, ports, bridges, water, sanitation, schools, granaries, clinics, libraries, mark… _(Evidence: `roads.py`, `toll_bridges.py`, `granary_ledgers.py`, `clinic_operations.py`, `libraries.py`, `projects.py`, `public_works.py`.)_
- [ ] **R076-L0842-2** · NOT STARTED · Infrastructure has actual service capacity and operating costs.
- [ ] **R076-L0842-3** · NOT STARTED · Construction jobs have land permission, plan/version, labor, material deliveries, milestones, maintenance obligatio…
- [ ] **R076-L0842-4** · NOT STARTED · Projects can stall, be abandoned, inherited, completed generations later or repurposed.
- [x] **R076-L0842-5** · SOURCE IMPLEMENTED · A flood damages existing facilities and displaces real inhabitants; relief consumes real supplies. _(Evidence: `river_floods.py` -> `failure_propagation.py` and `kin_migrations.py`.)_
- [x] **R076-L0842-6** · SOURCE IMPLEMENTED · Settlement status derives from population, capacity, connectivity and functions, not just title. _(Evidence: `mandate_sim/institutions/territorial_charters.py` `_tier_for()` derives tier from live state.)_
- [ ] **R076-L0842-7** · NOT STARTED · Nomadic groups use mobile household/settlement records with routes and actual temporary residence rather than fixed…
- [ ] **R076-L0842-8** · NOT STARTED · State formation, dissolution, confederation and protection arrangements update memberships, ledgers, rights and rou…

## 077 — Economic edge cases, services and property

Candidate source: `mandate_sim/economy/household_credit.py`, `mandate_sim/economy/warranties.py`.

Database, scheduler/executor, dependencies and observer: unassessed per unit.

- [x] **R077-L0846-1** · SOURCE IMPLEMENTED · Extend stock-flow ledger contracts with ServiceSlot, ServiceReservation, AssetTitle, Lease, EmploymentContract, Inv… — Evidence: `mandate_sim/economy/service_bookings.py` (`service_slots`, `service_reservations`), `mandate_sim/economy/asset_leases.py` (`asset_titles`, `asset_leases`), and `mandate_sim/economy/labor_contracts.py` (`labor_contracts`, `labor_payroll_entries`).
- [x] **R077-L0846-2** · SOURCE IMPLEMENTED · Labor/services are capacity over time, not stockable objects unless a transferable claim is explicitly defined. — Evidence: `mandate_sim/economy/labor_contracts.py` `labor_contracts.daily_hours` with `one_active_labor_contract` partial unique index prevents double-booking living worker capacity.
- [x] **R077-L0846-3** · SOURCE IMPLEMENTED · Fees, taxes, wages, stipends, pensions and interest are transfers or documented liabilities. — Evidence: `mandate_sim/economy/labor_contracts.py` `labor_payroll_entries` records `wage_due`, `wage_paid`, and `outcome` (`paid`/`deferred`/`suspended`) linked to `failure_propagation.py` `'PAYROLL_SUSPENSION'`.
- [ ] **R077-L0846-4** · PARTIALLY IMPLEMENTED · Loans have schedule, currency, rounding and repayment allocation; default/insolvency releases or settles actual col… — Evidence: `mandate_sim/economy/loan_ledger.py` enforces integer basis-point interest, maturity schedules, repayment allocation, defaults, and write-offs; explicit collateral lien seizure remains separate.
- [x] **R077-L0846-5** · SOURCE IMPLEMENTED · Currency reform can redenominate claims under explicit rule; preserve old denominations and exchange evidence. — Evidence: `mandate_sim/economy/currency_reform.py` (`currency_denominations`, `redenomination_events`, `convert_integer()`) performs float-free integer basis-point redenomination while preserving retired denominations and `rounding_dust`.
- [ ] **R077-L0846-6** · NOT STARTED · Ancient coins can become individually tracked heirlooms or collectibles, with actual custody and uncertain valuatio…
- [x] **R077-L0846-7** · SOURCE IMPLEMENTED · No money generated because a character gains experience. _(Evidence: `mandate_sim/economy/market_clearing.py` atomic treasury debit/credit transfers; `mandate_sim/economy/economic_edge_cases.py` auditable restructuring.)_
- [ ] **R077-L0848-1** · PARTIALLY IMPLEMENTED · Storage lots have quantity, reserved quantity, physical quality, decay regime, source, owner and custodian. _(Stabilization evidence: mandate_sim/economy/material_provenance.py physical lot quantity/grade, exact dated source, exclusive holds and storage decay; auction_clearing current_private_material_owners + title history records inheritance. Full storage infrastructure, private freight and artifact custody remain open.)_
- [x] **R077-L0848-2** · SOURCE IMPLEMENTED · Warehouse capacity and preservation matter. _(Evidence: `mandate_sim/economy/custody_vaults.py` `custody_vaults` checked by `integrity_ledger.py` for breaches/overflow; `mandate_sim/economy/warehouses.py`.)_
- [ ] **R077-L0848-3** · PARTIALLY IMPLEMENTED · Perishable food, herbs, ink and fictional medicines can spoil; expiry or degradation is a recorded transformation o… _(Stabilization evidence: mandate_sim/economy/material_provenance.py records annual perishable material losses across free, market, auction and private storage, releasing invalid orders; freight_network tracks delay losses once. All food, ink and medicinal expiry regimes not yet unified.)_
- [ ] **R077-L0848-4** · PARTIALLY IMPLEMENTED · A buyer pays once; partial fills, returns, cancellation, rejected quality and late delivery settle through explicit… _(Stabilization evidence: mandate_sim/economy/market_clearing.py reserves actual buy cash once, matches physical lots, carrier custody, arrival payment and proportional transit loss refunds; guild_escrow provides partial fills/cancellation. Broad returns, quality rejection and other contract terms remain open.)_
- [x] **R077-L0848-5** · SOURCE IMPLEMENTED · Carrier holds custody, not necessarily title. _(Evidence: `mandate_sim/economy/freight_network.py` `freight_manifests` tracks carrier custody separately from `material_lots` ownership.)_
- [ ] **R077-L0848-6** · PARTIALLY IMPLEMENTED · Estate, institutional split and bankruptcies reconcile both physical stock and monetary claims. _(Stabilization evidence: mandate_sim/economy/auction_clearing.py private material title inheritance and civic fallback, loan_ledger deceased loans, person_cash combined estates and estate_settlement cash distribution are integrated. Institution splits, secured claims and other physical holdings remain open.)_
- [x] **R077-L0848-7** · SOURCE IMPLEMENTED · Service bookings (cultivation chambers, teachers, physicians, formation access, workshops) reserve actual capacity … — Evidence: `mandate_sim/economy/service_bookings.py` `service_slots` (`meditation_chamber`/`pill_furnace`/`forge_hearth`/`scriptorium_desk`) + `service_reservations` enforcing finite `capacity` and `one_active_person_booking` unique index.
- [x] **R077-L0848-8** · SOURCE IMPLEMENTED · If a booking becomes unavailable, cancel, refund or reassign per contract. — Evidence: `mandate_sim/economy/service_bookings.py` `_settle_reservations()` cancels and refunds `fee_paid` when a slot leaves `'open'`, and releases with half-refund on participant death.
- [ ] **R077-L0848-9** · PARTIALLY IMPLEMENTED · Distinguish market quotation, actual transaction price, private valuation and observer appraisal. _(Stabilization evidence: Market_quotations, market_transactions, market_appraisals and auction listing/appraisal/paid price distinct; general actor knowledge and observer valuation remain open.)_
- [ ] **R077-L0848-10** · NOT STARTED · Scarcity may drive substitutions, research, monopolies, relief or migration; no guaranteed clearing price.
- [ ] **R077-L0848-11** · NOT STARTED · Support nonmonetary barter and community resource sharing.
- [ ] **R077-L0848-12** · PARTIALLY IMPLEMENTED · Long-distance trade uses actual departure, routes, cargo, delays, cost and delivery; no instant price knowledge acr… _(Stabilization evidence: mandate_sim/economy/freight_network.py actual lot dispatch, route conditions, delays, custody and losses; market_clearing payment on delivery and relay_logistics projection. Geographic multi-hop routing, actor price knowledge delays and other transport types remain incomplete.)_

## 078 — Ordinary technology, art, language, cultural change and historical memory

Candidate source: `mandate_sim/society/creative_works.py`, `mandate_sim/institutions/written_languages.py`.

Database, scheduler/executor, dependencies and observer: unassessed per unit.

- [ ] **R078-L0852-1** · NOT STARTED · Use the shared invention graph for mundane technologies, literature and crafts where appropriate.
- [ ] **R078-L0852-2** · NOT STARTED · Agriculture, irrigation, housing, navigation, cartography, writing, printing, textiles, tools, mathematics, sanitat…
- [x] **R078-L0852-3** · SOURCE IMPLEMENTED · Technologies become socially relevant through adoption, not discovery alone. _(Evidence: `mandate_sim/society/tech_adoption.py` `tech_adoptions` wired into `household_ledgers.py` upkeep relief.)_
- [ ] **R078-L0852-4** · NOT STARTED · A region may preserve a traditional technological style, adopt selected innovations or develop hybrid methods.
- [ ] **R078-L0852-5** · NOT STARTED · Occupations can appear, specialize or disappear; skills persist in individuals and archives.
- [ ] **R078-L0852-6** · NOT STARTED · Ordinary artisans may originate principles later used by cultivators.
- [ ] **R078-L0852-7** · NOT STARTED · Do not force a universal technology tree or chronological progress.
- [ ] **R078-L0854-1** · NOT STARTED · LanguageVersion and ScriptVersion preserve ancestry, similarity, adoption and technical terminology.
- [ ] **R078-L0854-2** · NOT STARTED · Translation has uncertainty and source access; an extinct language does not mean no surviving inscription, and a su…
- [ ] **R078-L0854-3** · NOT STARTED · Regional naming conventions, personal names, titles, realm nomenclature, calendrical eras and units of measure have…
- [x] **R078-L0854-4** · SOURCE IMPLEMENTED · The immutable simulation clock is not changed by calendar reform. _(Evidence: `mandate_sim/runtime/scheduler.py` integer tick clock with `DAYS_PER_YEAR=365`.)_
- [ ] **R078-L0854-5** · NOT STARTED · Festivals, anniversaries, funerals, clothing, architecture, cuisine, etiquette, literature, poetry, music, painting…
- [ ] **R078-L0854-6** · NOT STARTED · A cultural work has creator, medium, copies, audience, location, preservation and reputation.
- [x] **R078-L0854-7** · SOURCE IMPLEMENTED · No real-world stereotype is encoded as biological destiny. _(Evidence: purely fictional traits/dialects/cultures across `mandate_sim/**`.)_
- [ ] **R078-L0856-1** · NOT STARTED · Religion: belief, practice, affiliation and institution are distinct.
- [ ] **R078-L0856-2** · NOT STARTED · Founders, scriptures, sacred places, relics, reform, schisms, pilgrimage and mythology have actual sources.
- [ ] **R078-L0856-3** · NOT STARTED · A deceased person may become venerated because people preserve or reinterpret a story.
- [ ] **R078-L0856-4** · NOT STARTED · Faith effects only arise when an enabled law supports them and actual conditions are met; no automatic supernatural…
- [ ] **R078-L0856-5** · NOT STARTED · Historical records include private journals, correspondence, censuses, chronicles, monuments, maps, inscriptions, o…
- [ ] **R078-L0856-6** · NOT STARTED · Public memory can fade or distort while observer truth remains.
- [ ] **R078-L0856-7** · NOT STARTED · Museums and private collections are actual facilities/items with staff, access, funds, authentication and conservat…
- [ ] **R078-L0856-8** · NOT STARTED · Archaeology reconstructs surviving evidence, not invented truth.
- [ ] **R078-L0856-9** · NOT STARTED · A replica is a new object linked to original design/evidence; it cannot inherit the original object's ownership his…

## 079 — Geography, ecology, exploration and opportunity details

Candidate source: `mandate_sim/world/frontier.py`, `mandate_sim/cultivation/ruins.py`.

Database, scheduler/executor, dependencies and observer: unassessed per unit.

- [ ] **R079-L0860-1** · NOT STARTED · Region graph supports coast, islands, caves, underground veins, spiritual springs, hidden valleys, sacred groves, a…
- [ ] **R079-L0860-2** · NOT STARTED · A site is an actual location with occupancy, accessibility, resource regime, ownership and past uses.
- [x] **R079-L0860-3** · SOURCE IMPLEMENTED · A map version records surveyor, known sites/routes, uncertainty, date and language; an ancient map may be inaccurat… _(Evidence: `mandate_sim/world/expedition_parties.py` `expedition_map_entries` records `coverage_pct`, `confidence_pct`, and `recorded_year`.)_
- [x] **R079-L0860-4** · SOURCE IMPLEMENTED · Discovery is a knowledge event separate from site creation. — Evidence: `mandate_sim/world/site_knowledge.py` (`site_discoveries`) logs per-person discovery events (`survey`/`rumor`/`archive_map`/`accident`, `confidence_pct`) independently of `excavation_sites` creation.
- [ ] **R079-L0860-5** · NOT STARTED · Travel parties have actual participant/cargo custody and provisions; arrival, diversion, route closure and return a…
- [x] **R079-L0860-6** · SOURCE IMPLEMENTED · A person cannot simultaneously reside at two sites; projection is separately tracked. _(Evidence: single `people.home` FK referencing `settlements(id)`.)_
- [x] **R079-L0860-7** · SOURCE IMPLEMENTED · Expeditions can fail, find an already depleted site, share knowledge or return without discovery. _(Evidence: `expedition_parties.py` `outcome` supports `'mapped'|'empty_survey'|'turned_back'`.)_
- [ ] **R079-L0860-8** · NOT STARTED · Secret realms have bounded gates, capacity, schedules and actual occupants.
- [x] **R079-L0860-9** · SOURCE IMPLEMENTED · Closing a gate does not delete everyone inside. _(Evidence: `mandate_sim/cultivation/pocket_domain_ops.py` `pocket_domains` retains `occupants` across `status='sealed'`.)_
- [ ] **R079-L0860-10** · NOT STARTED · Access rights may change, but previous discoveries remain known unless memory loss occurs.
- [ ] **R079-L0862-1** · NOT STARTED · Ecology tracks age bands, biomass, seed/propagule stocks, habitats, predation/consumption, fertility, mutation, mig…
- [ ] **R079-L0862-2** · NOT STARTED · Unique ancient organisms have identity before fame if explicitly tracked; ordinary non-sapient cohorts remain count…
- [ ] **R079-L0862-3** · NOT STARTED · Sapient promotion uses actual cohort source and no invented parents.
- [ ] **R079-L0862-4** · NOT STARTED · Species extinction requires no viable individuals/propagules in relevant scope; local disappearance is distinct fro…
- [ ] **R079-L0862-5** · NOT STARTED · Dormant seed banks and refuges matter only if actually present.
- [ ] **R079-L0862-6** · NOT STARTED · Rare plants mature at elapsed-time thresholds under real water/soil/Qi conditions; interrupted growth or failed har…
- [ ] **R079-L0862-7** · NOT STARTED · Repeated harvests may be possible with species-specific regrowth.
- [x] **R079-L0862-8** · SOURCE IMPLEMENTED · Cultivation materials can be finite or renewable and subject to changing properties. _(Evidence: `mandate_sim/economy/material_provenance.py` `MaterialSpec.renewable` and `material_lots.grade`.)_
- [ ] **R079-L0862-9** · NOT STARTED · An extinct ingredient can halt a recipe until real substitutes or a rediscovered population exist.
- [ ] **R079-L0862-10** · NOT STARTED · Do not generate one random treasure per explorer or restore every extinct resource to keep gameplay convenient.
- [ ] **R079-L0864-1** · NOT STARTED · Opportunity records link actual source, exposure signals, eligible access, duration, competing claims, cost and res…
- [ ] **R079-L0864-2** · NOT STARTED · Include mentor availability, recruitment openings, auctions, rare material maturity, environmental alignments, vaca…
- [ ] **R079-L0864-3** · NOT STARTED · An opportunity can be inaccessible or expire.
- [x] **R079-L0864-4** · SOURCE IMPLEMENTED · Fate can modify exposure under optional law but cannot conjure a reward. _(Evidence: `mandate_sim/world/opportunity_convergence.py` `convergence_leads` seeded solely from live world conditions.)_
- [ ] **R079-L0864-5** · NOT STARTED · An inheritance may be refused, partially allocated, contested or inaccessible to all current characters.
- [ ] **R079-L0864-6** · NOT STARTED · Original deposited items and teaching imprints have finite content, energy and custody.
- [ ] **R079-L0864-7** · NOT STARTED · Historical mystery tracks objective source when known, actual surviving evidence, investigator hypotheses, unresolv…
- [ ] **R079-L0864-8** · NOT STARTED · If initial prehistory is unknown, preserve unknown rather than retrospectively inventing a complete origin.

## 080 — Items, professions, spatial custody and preservation details

Candidate source: `mandate_sim/economy/object_custody.py`, `mandate_sim/economy/production.py`.

Database, scheduler/executor, dependencies and observer: unassessed per unit.

- [ ] **R080-L0868-1** · NOT STARTED · Extend artifact/craft schemas with ItemAlias, ConditionHistory, OwnershipInterval, CustodyInterval, AppraisalEviden…
- [ ] **R080-L0868-2** · NOT STARTED · Individual items include tools, heirlooms, manuscripts, artifacts, collectibles, spiritual treasures and significan…
- [ ] **R080-L0868-3** · NOT STARTED · Ordinary interchangeable goods stay as lots until individually significant; converting one unit to tracked instance…
- [x] **R080-L0868-4** · SOURCE IMPLEMENTED · Repairs preserve identity when underlying object remains; material replacement, fusion and complete reconstruction … _(Evidence: `mandate_sim/economy/artifact_lifecycle.py` `tracked_artifacts` increments `repairs_total` in place; `mandate_sim/economy/artifact_refinement.py` `artifact_refinements`.)_
- [ ] **R080-L0868-5** · NOT STARTED · A counterfeit has its own actual origin and false attributed identity, never the genuine item's ID.
- [ ] **R080-L0868-6** · NOT STARTED · Authentication uses known signatures, records and appraisal skill.
- [ ] **R080-L0868-7** · NOT STARTED · A famous object can become unknown after its provenance is lost to society, although observer may still retain it.
- [ ] **R080-L0868-8** · NOT STARTED · Artifact spirits remember actual stored imprints and their own experiences, not automatically all past owners' priv…
- [ ] **R080-L0870-1** · NOT STARTED · Storage rings, bags, portable residences, internal spaces and pocket domains are registered containers/subregions w…
- [x] **R080-L0870-2** · SOURCE IMPLEMENTED · Containment graph must reject self-containment and cycles; nested capacity and weight/volume semantics explicitly d… — Evidence: `mandate_sim/world/containment_custody.py` `storage_containers` enforces `parent_container<>id`, `used_weight_g<=max_weight_g`, and transitive `would_create_cycle()` check before nesting.
- [ ] **R080-L0870-3** · NOT STARTED · An item held in storage has one custodian/location chain, not a second physical copy.
- [ ] **R080-L0870-4** · NOT STARTED · Transfer, theft as abstract state event, sale, destruction, inheritance and container collapse resolve contents ato…
- [ ] **R080-L0870-5** · NOT STARTED · Living occupants require a permitted habitat/time rule and actual supplies; ordinary storage is not a living domain…
- [ ] **R080-L0870-6** · NOT STARTED · Destruction may scatter, transfer, damage or consume contents only through registered rule.
- [ ] **R080-L0870-7** · NOT STARTED · Temporal differences cannot produce infinite labor or duplicate scheduled rewards.
- [ ] **R080-L0872-1** · NOT STARTED · Professions include appraiser, geomancer, physician, historian, translator, archivist, spiritual farmer, breeder, a…
- [ ] **R080-L0872-2** · NOT STARTED · Certification, demonstrated competence, theoretical knowledge, current equipment and reputation are separate.
- [x] **R080-L0872-3** · SOURCE IMPLEMENTED · Profession specialization may produce institutions, licensing, examinations and research lineage. — Evidence: `mandate_sim/economy/guild_licensing.py` (`licensing_exams`, `profession_licenses`) issues expiring ranked credentials (`apprentice`/`journeyman`/`master`/`grandmaster`) alongside `mandate_sim/institutions/research_teams.py`.
- [ ] **R080-L0872-4** · NOT STARTED · Recipes have batch variability, ingredient substitutions, quality dimensions, condition, preservation/expiry and ac…
- [x] **R080-L0872-5** · SOURCE IMPLEMENTED · Abstract spiritual medicine and alchemy are strictly fictional. _(Evidence: fictional `REAGENTS`/`BINDERS` in `recipe_science.py`; fictional remedies/ailments in `clinical_triage.py` and `sect_infirmaries.py`.)_
- [ ] **R080-L0872-6** · NOT STARTED · Pill tolerance/impurities are effect-family conditions with decay, limits and individual compatibility.
- [ ] **R080-L0872-7** · NOT STARTED · Partial production failure retains only the actual byproducts and incomplete work.
- [ ] **R080-L0872-8** · NOT STARTED · Failed technique or craft trials may create knowledge but not phantom finished items.
- [ ] **R080-L0872-9** · NOT STARTED · Rare materials and unique treasures can become impossible to replace; record alternate recipes and inherited design…

## 081 — Observer data contract and the full inspection backlog

Candidate source: `mandate_sim/world/observer.py`, `mandate_sim/runtime/registry.py`.

Database, scheduler/executor, dependencies and observer: unassessed per unit.

- [x] **R081-L0876-1** · SOURCE IMPLEMENTED · Every implemented domain registers basic observer queries in the writing sprint. _(Evidence: `mandate_sim/tools/observer_contract.py` verifies 99/99 registered tables exist in source; zero duplicate `Query` names in `mandate.py`.)_
- [ ] **R081-L0876-2** · NOT STARTED · Keep QuerySpec typed: kind, ID or name query, scope, as-of/current capability, filters, sort key, page/cursor, view…
- [ ] **R081-L0876-3** · NOT STARTED · Result includes stable IDs, actual state, applicable units, effective tick, source references and explicit unknown/…
- [ ] **R081-L0876-4** · NOT STARTED · Do not return a plausible-looking empty dataset as if a missing subsystem has been implemented.
- [x] **R081-L0876-5** · SOURCE IMPLEMENTED · A read does not consume RNG, wake actors, change beliefs or materialize fake history. _(Evidence: read-only `inspect()` functions and `mandate_sim/tools/checkpoints.py` `open_readonly()`.)_
- [ ] **R081-L0876-6** · NOT STARTED · If lazy settlement is required for display, compute a read-only projection at the committed tick, clearly distingui…
- [ ] **R081-L0876-7** · NOT STARTED · True observer view, character POV and institution's known records use separate permissions.
- [ ] **R081-L0876-8** · NOT STARTED · Select aliases from actual matches; duplicate names must show IDs.
- [ ] **R081-L0876-9** · NOT STARTED · Search across living/dead/ascended people, organizations, sites, techniques, objects, species, laws, gifts, recipes…
- [ ] **R081-L0876-10** · NOT STARTED · Support stable sorting and pagination; never print millions of rows by default.
- [ ] **R081-L0878-1** · NOT STARTED · Query family / Basic implementation target now / Deferred enhancement
- [x] **R081-L0880-1** · SOURCE IMPLEMENTED · World / region / site / Date, residents, resources, current field, institutions, active work, known events / Era co… _(Evidence: `observer.py`, `observer_contract.py`, `civic_summary.py`, `domain_equilibrium.py`, `climate_regimes.py`, `era_dynamics.py`.)_
- [x] **R081-L0881-1** · SOURCE IMPLEMENTED · Person / Identity, names, age, life state, family, location, occupation, stats, mind, beliefs, goals, skills, inven… _(Evidence: `genealogy_graph.py`, `cognitive_state.py`, `decision_engine.py`, `education_outcomes.py`, `household_ledgers.py`, `observer.py`.)_
- [x] **R081-L0882-1** · SOURCE IMPLEMENTED · Cultivation / Anatomy, energy pools, active paths, potential/assessment distinction, bottlenecks, trials, gifts, ro… _(Evidence: `anatomy.py`, `meridians.py`, `capability.py`, `breakthrough_pipeline.py`, `trial_stages.py`, `gift_curses.py`, `energy_resonance.py`.)_
- [x] **R081-L0883-1** · SOURCE IMPLEMENTED · Technique / research / Components, versions, chapters, lineage IDs, teachers, manuscripts, evidence, known flaws, a… _(Evidence: `technique_compiler.py`, `technique_invention.py`, `manuscript_writing.py`, `scripture_editions.py`, `replications.py`, `research_quality.py`.)_
- [x] **R081-L0884-1** · SOURCE IMPLEMENTED · Institutions / Members, offices, charter, curriculum, budgets, facilities, projects, branch relations / Organizatio… _(Evidence: `sects.py`, `clans.py`, `org_governance.py`, `sect_councils.py`, `institutional_traditions.py`, `territorial_charters.py`.)_
- [x] **R081-L0885-1** · SOURCE IMPLEMENTED · Ecology / economy / Species counts, habitats, resources, goods, stock, current prices, custody and contracts / Hist… _(Evidence: `fauna.py`, `ecology_dynamics.py`, `material_provenance.py`, `market_clearing.py`, `custody_vaults.py`, `profession_contracts.py`.)_
- [x] **R081-L0886-1** · SOURCE IMPLEMENTED · History / Event ID, type, time, participants, causes, consequences and actual linked entities / Chronological narra… _(Evidence: `events`, `causality_log.py`, `archive_bundles.py`, `history_archive.py`, `failure_propagation.py`.)_
- [x] **R081-L0887-1** · SOURCE IMPLEMENTED · Watch / advance / Watchlist, actual event predicate, bounded advancement, save/load and alerts / Complex cross-worl… _(Evidence: `mandate.py` `World.step`, `checkpoints.py`, `god_mode.py`, `scheduler.py`.)_
- [ ] **R081-L0889-1** · NOT STARTED · Register aliases from all earlier discussions where practical: person ID mind / beliefs / memory / goals / stats / …
- [x] **R081-L0889-2** · SOURCE IMPLEMENTED · Preserve actual existing command names. timeline, legends, era compare, world report, historical extinct/knowledge … _(Evidence: zero duplicate/removed CLI `Query` registrations; `retreats.py` kept `seclusion-plans`, `seclusion_scheduler.py` registered as `scheduled-seclusions`.)_
- [x] **R081-L0889-3** · SOURCE IMPLEMENTED · Basic branch may clone a committed world if an existing safe implementation exists; enhanced branch experiments rem… _(Evidence: `mandate_sim/tools/checkpoints.py` `branch()`, `mandate_sim/runtime/world_identity.py` `fork()`.)_
- [ ] **R081-L0889-4** · NOT STARTED · Do not claim a command works unless its real query/service is written; no software verification in this sprint.
- [ ] **R081-L0891-1** · NOT STARTED · Conditional advance uses registered typed predicates with explicit maximum duration, evaluates at relevant committe…
- [ ] **R081-L0891-2** · NOT STARTED · Examples: first demonstrated realm, particular person's death, sect founding, specific lineage derivative threshold…
- [x] **R081-L0891-3** · SOURCE IMPLEMENTED · A predicate cannot rely on generated flavor text or execute Python/SQL. _(Evidence: `mandate_sim/runtime/registry.py` typed `Query` dispatch; zero `eval`/`exec`.)_
- [ ] **R081-L0891-4** · NOT STARTED · Record stop reason (condition, bound, user interruption, failure) and actual tick.
- [ ] **R081-L0891-5** · NOT STARTED · Multiple watch targets may match one event; deduplicate by subscription/event identity without losing distinct user…
- [ ] **R081-L0891-6** · NOT STARTED · Observer starts paused.
- [x] **R081-L0891-7** · SOURCE IMPLEMENTED · Ordinary inspection has no world impact. _(Evidence: read-only `inspect()` functions and `checkpoints.open_readonly()`.)_
- [x] **R081-L0891-8** · SOURCE IMPLEMENTED · God mode default off; existing authorized actions retained, all new interventions validated and logged with provena… _(Evidence: `mandate_sim/tools/god_mode.py` `god_interventions`, `mandate_sim/world/rules.py` `setting_changes`.)_
- [ ] **R081-L0891-9** · DEFERRED BY SPECIFICATION · Defer rich editor and player interfaces.

## 082 — Individual and institutional counters, classifications and query semantics

Candidate source: `mandate_sim/runtime/metrics.py`, `mandate_sim/population/biographies.py`.

Database, scheduler/executor, dependencies and observer: unassessed per unit.

- [x] **R082-L0895-1** · SOURCE IMPLEMENTED · Implement counters through actual events and ledger deltas, with incremental summaries only when reconcilable. _(Evidence: `mandate_sim/tools/counter_definitions.py` **11** live SQL numerator/denominator `CounterDef` queries, `mandate_sim/runtime/quality_metrics.py`.)_
- [x] **R082-L0895-2** · SOURCE IMPLEMENTED · Definitions must specify unit, scope, time interval, denominator where relevant, deduplication key, and missing-dat… _(Evidence: `mandate_sim/tools/counter_definitions.py` `CounterDef` dataclass + `evaluate_all()`.)_
- [ ] **R082-L0895-3** · NOT STARTED · Distinguish total unique individuals from living individuals, ascended individuals, historical identities and curre…
- [ ] **R082-L0895-4** · NOT STARTED · Distinguish direct children, unique biological descendants, legal descendants, teaching descendants and technique d…
- [x] **R082-L0895-5** · SOURCE IMPLEMENTED · Count unique descendants once even if ancestry reaches them by several paths. _(Evidence: `mandate_sim/population/genealogy_graph.py` BFS/set-deduplicated traversal over `people.mother`/`father`.)_
- [x] **R082-L0895-6** · SOURCE IMPLEMENTED · Historical maximum realm is separate from current rank and active capability; alternative incomparable paths are no… _(Evidence: `mandate_sim/cultivation/capability.py` `Snapshot`/`public_assessments`/`path_seals`.)_
- [ ] **R082-L0895-7** · NOT STARTED · Public rankings derive from observed results; observer rankings explicitly state actual comparison metric.
- [ ] **R082-L0897-1** · NOT STARTED · Person counters to retain as configurable typed fields or derived queries: chronological age, biological/spiritual …
- [ ] **R082-L0897-2** · NOT STARTED · Do not treat unfinished work as an invention, book possession as mastery, or one repeated rumor as independent achi…
- [ ] **R082-L0897-3** · NOT STARTED · Subjective reputation and actual contribution remain separate.
- [ ] **R082-L0897-4** · NOT STARTED · Basic current and cumulative counters needed for domain operation and inspection are written now; complex historica…
- [ ] **R082-L0899-1** · NOT STARTED · Institution counters: member arrivals/departures, current/peak membership, office vacancies, curriculum access, tra…
- [ ] **R082-L0899-2** · NOT STARTED · Technique counters: known individuals, demonstrated practitioners, current reachable vessels, revisions, direct and…
- [ ] **R082-L0899-3** · NOT STARTED · Species counters: population, habitat occupancy, births/deaths/migration, surviving propagules, known vs actual ran…
- [x] **R082-L0899-4** · SOURCE IMPLEMENTED · CounterDefinition and CounterDelta provide stable semantics; avoid storing one massive dense array of rarely used c… _(Evidence: `mandate_sim/tools/counter_definitions.py` `CounterDef` tuple evaluated on demand against live tables.)_
- [ ] **R082-L0899-5** · NOT STARTED · Historical snapshots distinguish last recorded value from a true reconstruction; return unavailable if the requeste…
- [x] **R082-L0899-6** · SOURCE IMPLEMENTED · No fake statistics in terminal. _(Evidence: `counter_definitions.py` returns `table_pending` or `n/a (0/0)` rather than fabricated values.)_

## 083 — Scheduling, deterministic execution, identity and storage refinements

Candidate source: `mandate_sim/runtime/scheduler.py`, `mandate_sim/runtime/world_identity.py`.

Database, scheduler/executor, dependencies and observer: unassessed per unit.

- [x] **R083-L0903-1** · SOURCE IMPLEMENTED · Preserve signed 64-bit persistent IDs (with exhaustion guard), branch/world namespace, canonical clock and versione… _(Evidence: `mandate_sim/runtime/scheduler.py` `MAX_TICK`, `mandate_sim/runtime/world_identity.py` `world_id`/`fork()`, SQLite `INTEGER PRIMARY KEY`.)_
- [x] **R083-L0903-2** · SOURCE IMPLEMENTED · World age and absolute simulation tick are separate from local calendar display. _(Evidence: `mandate_sim/runtime/scheduler.py` `year_tick()`/`DAYS_PER_YEAR=365` integer tick clock.)_
- [ ] **R083-L0903-3** · NOT STARTED · Define handling for intercalary days, month/year boundaries, very large advance requests, zero/negative durations, …
- [ ] **R083-L0903-4** · NOT STARTED · Use one canonical elapsed interval convention, preferably half-open [start,end).
- [ ] **R083-L0903-5** · NOT STARTED · The end frontier must not generate extra actor decisions just because an observer pauses.
- [ ] **R083-L0903-6** · NOT STARTED · Split intervals at true dependency changes.
- [ ] **R083-L0903-7** · NOT STARTED · Preserve current scheduled event and task versions in transaction; reject stale task events without accidentally in…
- [ ] **R083-L0903-8** · NOT STARTED · Death invalidates ordinary living tasks, not estate or permitted soul tasks.
- [ ] **R083-L0903-9** · NOT STARTED · Reservations expire, release on cancellation or lifecycle change, and cannot exceed quantity/capacity.
- [ ] **R083-L0903-10** · NOT STARTED · Same-time contenders use declared stable priority and bounded fairness; never SQL row order or thread completion ti…
- [ ] **R083-L0903-11** · NOT STARTED · Recurring events reschedule from intended tick rather than wall clock or number of user commands.
- [x] **R083-L0903-12** · SOURCE IMPLEMENTED · Cap same-tick cascades, retry counts and recursion. _(Evidence: `mandate_sim/runtime/scheduler.py` `MAX_ATTEMPTS=4`, `MAX_CHAIN=32`, `MAX_CHILDREN=256`.)_
- [ ] **R083-L0903-13** · NOT STARTED · Provide interrupted advancement at a committed boundary, not half-mutated world.
- [ ] **R083-L0905-1** · NOT STARTED · Runtime transaction sequence: validate schema and expected versions → settle relevant old-regime state → validate a…
- [ ] **R083-L0905-2** · NOT STARTED · A failed action leaves no partial successful outcome, except explicitly modeled failed attempts whose real consumed…
- [ ] **R083-L0905-3** · NOT STARTED · Distinguish rejection before action, in-world failure after action and internal software error.
- [ ] **R083-L0905-4** · NOT STARTED · The latter cannot masquerade as a random fictional failure.
- [ ] **R083-L0905-5** · NOT STARTED · Save migration cannot invent founders, participants or lineages for unknown fields.
- [x] **R083-L0905-6** · SOURCE IMPLEMENTED · Maintain backup and recovery mechanisms as production functionality, not software tests. _(Evidence: `mandate_sim/tools/checkpoints.py` `backup()`/`copy_connection()`/`verify_world()`.)_
- [x] **R083-L0905-7** · SOURCE IMPLEMENTED · Protect old saves; no destructive migration during writing sprint. _(Evidence: additive `FEATURE_SCHEMAS` in `mandate.py`; preserved `retreats.py` `seclusion_plans` untouched.)_
- [ ] **R083-L0905-8** · NOT STARTED · User-approved interventions and corrections retain an audit record.
- [x] **R083-L0905-9** · SOURCE IMPLEMENTED · No silent corruption repair. _(Evidence: `mandate_sim/runtime/integrity_ledger.py` `sweep_invariants()`, `mandate_sim/tools/audit.py`, `mandate_sim/world/schema_contract.py` report violations without silently mutating history.)_
- [ ] **R083-L0907-1** · NOT STARTED · Performance-conscious storage now: stable compact person records, sparse relationship/knowledge maps, shared immuta…
- [ ] **R083-L0907-2** · NOT STARTED · Every sapient inhabitant has an individual identity regardless of fidelity; aggregating routine activity does not r…
- [ ] **R083-L0907-3** · NOT STARTED · Cohort transitions reconcile actual people where required; non-sapient cohorts retain count conservation.
- [ ] **R083-L0907-4** · NOT STARTED · Deceased people keep identity, actual parent links, death cause where known, significant events and available stats…
- [ ] **R083-L0907-5** · NOT STARTED · Retention settings may compact routine details, not erase fundamental genealogy or technique ancestry.
- [ ] **R083-L0907-6** · NOT STARTED · Record archive schema/checksum and references; queries cross archive boundaries.
- [ ] **R083-L0907-7** · NOT STARTED · Reserve storage capacity, report low-disk failure safely and do not silently delete important history.
- [ ] **R083-L0907-8** · NOT STARTED · Future million-person/long-horizon benchmarks, profiling, deep optimization and state verification are explicitly d…
- [x] **R083-L0907-9** · SOURCE IMPLEMENTED · Python/SQLite remain current stack until measured evidence warrants change. _(Evidence: pure Python 3.11 + stdlib `sqlite3` across `mandate.py` and `mandate_sim/**`.)_

## 084 — Fine-grained edge-case acceptance register — preserve for later verification

Candidate source: No source mapped.

Database, scheduler/executor, dependencies and observer: unassessed per unit.

- [ ] **R084-L0911-1** · DEFERRED BY SPECIFICATION · Write the actual production behavior now; do not write/run software test fixtures in the implementation sprint.
- [ ] **R084-L0911-2** · DEFERRED BY SPECIFICATION · These supplement T01–T40.
- [ ] **R084-L0911-3** · DEFERRED BY SPECIFICATION · Cases are invariants or documented game semantics, not guaranteed historical outcomes.
- [ ] **R084-L0913-1** · DEFERRED BY SPECIFICATION · Case / Required behavior
- [ ] **R084-L0915-1** · DEFERRED BY SPECIFICATION · Last known practitioner dies but a complete vessel survives / Method dormant/recoverable, not globally lost.
- [ ] **R084-L0916-1** · DEFERRED BY SPECIFICATION · Last vessel destroyed but trained practitioner survives / Learned chapters remain; physical availability changes.
- [ ] **R084-L0917-1** · DEFERRED BY SPECIFICATION · Surviving copy contains only seven chapters / No automatic access to missing thirteen chapters.
- [ ] **R084-L0918-1** · DEFERRED BY SPECIFICATION · Translation changes text without changing actual design / Translation/interpretation record, not false mechanical i…
- [ ] **R084-L0919-1** · DEFERRED BY SPECIFICATION · Independent researchers reach equivalent design / Similarity link, no invented causal parent.
- [ ] **R084-L0920-1** · DEFERRED BY SPECIFICATION · A researcher never learns source component / Reject claimed derivative provenance or mark unresolved; never grant h…
- [ ] **R084-L0921-1** · DEFERRED BY SPECIFICATION · Original manual destroyed after copy created / Copy survives according to its own custody/condition.
- [ ] **R084-L0922-1** · DEFERRED BY SPECIFICATION · Teacher dies mid-course / Student retains completed learning; unresolved lessons cancel or reassign.
- [ ] **R084-L0923-1** · DEFERRED BY SPECIFICATION · Secret scripture is opened without sufficient comprehension / Possession/access alone does not grant mastery.
- [ ] **R084-L0924-1** · DEFERRED BY SPECIFICATION · Previous realm is damaged or sealed / Historical maximum retained; current capabilities reflect actual structure.
- [ ] **R084-L0925-1** · DEFERRED BY SPECIFICATION · Two paths require same pool / Shared finite resource/throughput; no double allocation.
- [ ] **R084-L0926-1** · DEFERRED BY SPECIFICATION · Low-Qi era begins during seclusion / Settle old interval, apply new conditions, adjust plan.
- [ ] **R084-L0927-1** · DEFERRED BY SPECIFICATION · Actor in pocket domain ages at different rate / Local and global time reconcile once; no duplicated events.
- [ ] **R084-L0928-1** · DEFERRED BY SPECIFICATION · Projection destroyed / Resolve defined link consequences; no second biological death unless rule causes actual deat…
- [ ] **R084-L0929-1** · DEFERRED BY SPECIFICATION · Immortal returns after 1,000 years / No automatic knowledge of outside events; encounter actual existing world.
- [ ] **R084-L0930-1** · DEFERRED BY SPECIFICATION · Person believed dead is alive / Subjective belief remains until corrected; true state unchanged.
- [ ] **R084-L0931-1** · DEFERRED BY SPECIFICATION · Soul reincarnates / New person ID and real genealogy; separate soul continuity.
- [ ] **R084-L0932-1** · DEFERRED BY SPECIFICATION · Ascension with dependents/estate / Settle property, duties, ownership and active tasks explicitly.
- [ ] **R084-L0933-1** · DEFERRED BY SPECIFICATION · Parent dies before scheduled birth / Apply gestation viability and care rules; keep real parent link.
- [ ] **R084-L0934-1** · DEFERRED BY SPECIFICATION · Adoption or surname change / Biological identity unchanged, separate legal/name history.
- [ ] **R084-L0935-1** · DEFERRED BY SPECIFICATION · Biological family loses last member / Extinct living lineage, historical ancestry remains.
- [ ] **R084-L0936-1** · DEFERRED BY SPECIFICATION · Sect dissolves with surviving disciples / People/skills remain; assets and archives settle lawfully.
- [ ] **R084-L0937-1** · DEFERRED BY SPECIFICATION · Sect splits into two / Allocate real assets, offices, membership and copies; no duplicated treasury.
- [ ] **R084-L0938-1** · DEFERRED BY SPECIFICATION · Office holder is missing / Use charter's interim/absence policy, not invented death.
- [ ] **R084-L0939-1** · DEFERRED BY SPECIFICATION · Shared facility overbooked / Bound capacity, queue/deny/reassign and record refund if applicable.
- [ ] **R084-L0940-1** · DEFERRED BY SPECIFICATION · Mission completed twice/replayed / One real completion/reward, idempotent settlement.
- [ ] **R084-L0941-1** · DEFERRED BY SPECIFICATION · Loan default or currency reform / Claims and collateral reconcile; no unexplained wealth.
- [ ] **R084-L0942-1** · DEFERRED BY SPECIFICATION · Goods spoil during transport / Record lost/changed lot, custody and contract consequences.
- [ ] **R084-L0943-1** · DEFERRED BY SPECIFICATION · Storage container destroyed / Resolve contents under actual rules; no duplicated or silently vanished items.
- [ ] **R084-L0944-1** · DEFERRED BY SPECIFICATION · Original artifact repaired or copied / Repair preserves identity under policy; replica gets distinct origin.
- [ ] **R084-L0945-1** · DEFERRED BY SPECIFICATION · Artifact spirit becomes conscious / Actual awakening event; no fabricated earlier private memories.
- [ ] **R084-L0946-1** · DEFERRED BY SPECIFICATION · Last viable species population disappears / Extinct unless actual viable propagule/refuge remains.
- [ ] **R084-L0947-1** · DEFERRED BY SPECIFICATION · Material disappears from supply / Dependent recipes blocked or lawful substitutions discovered.
- [ ] **R084-L0948-1** · DEFERRED BY SPECIFICATION · Site already looted or emptied / Explorer finds actual remaining contents, not regenerated reward.
- [ ] **R084-L0949-1** · DEFERRED BY SPECIFICATION · Secret domain closes with occupants / Persist actual occupants and allowed exit/closure consequences.
- [ ] **R084-L0950-1** · DEFERRED BY SPECIFICATION · Border changes / Resident identities, private property and beliefs not automatically rewritten.
- [ ] **R084-L0951-1** · DEFERRED BY SPECIFICATION · Ancient map becomes outdated / Preserve old version; actual geographic changes create new evidence.
- [ ] **R084-L0952-1** · DEFERRED BY SPECIFICATION · Language becomes extinct / Documents survive independently; interpretation depends on actual evidence.
- [ ] **R084-L0953-1** · DEFERRED BY SPECIFICATION · Historical myth contradicts truth / Store separate claim/chronicle, preserve authoritative event.
- [ ] **R084-L0954-1** · DEFERRED BY SPECIFICATION · Calendar is reformed / Display conversion changes; original event tick remains.
- [ ] **R084-L0955-1** · DEFERRED BY SPECIFICATION · Actor receives repeated shared-source rumor / No false authoritative independent confirmation.
- [ ] **R084-L0956-1** · DEFERRED BY SPECIFICATION · Model returns an invalid or stale proposal / Reject and use local policy; no state or secret-data leakage.
- [ ] **R084-L0957-1** · DEFERRED BY SPECIFICATION · Observer repeatedly opens profile / No random draw, extra progress or change in actor belief.
- [ ] **R084-L0958-1** · DEFERRED BY SPECIFICATION · Advance split into multiple equivalent commands / Same committed canonical result in deterministic equivalent mode.
- [ ] **R084-L0959-1** · DEFERRED BY SPECIFICATION · Two branches created from same save / Shared prior records, independent future identity/state.
- [ ] **R084-L0960-1** · DEFERRED BY SPECIFICATION · Save lacks historical data / Unknown/not retained, never retroactive fabricated history.
- [ ] **R084-L0961-1** · DEFERRED BY SPECIFICATION · Optional content disabled / No new references to disabled content; existing save handled explicitly.
- [ ] **R084-L0962-1** · DEFERRED BY SPECIFICATION · User requests enormous population/horizon / Explicit limits/stop or progress policy; no invisible population cullin…

## 085 — Consolidated coverage and coding-agent reconciliation

Candidate source: `mandate.py`.

Database, scheduler/executor, dependencies and observer: unassessed per unit.

- [ ] **R085-L0966-1** · NOT STARTED · Use this as a scope index, not a second checklist that causes duplicate modules.
- [ ] **R085-L0966-2** · NOT STARTED · The uploaded specification's original 65 sections remain in place.
- [ ] **R085-L0966-3** · NOT STARTED · This integrated expansion covers the previous short prompt, its 13 additional proposals and the later detailed 43-t…
- [ ] **R085-L0966-4** · NOT STARTED · Earlier requirements already represented in sections 1–65 do not require another implementation.
- [ ] **R085-L0966-5** · NOT STARTED · The latest execution rules (section 65) supersede earlier assistant suggestions to run compilation, tests, benchmar…
- [ ] **R085-L0966-6** · NOT STARTED · Production runtime checks, validation, safe transaction semantics, save/load, actual historical event recording and…
- [ ] **R085-L0966-7** · NOT STARTED · The future acceptance register is retained, not executed.
- [ ] **R085-L0968-1** · NOT STARTED · Prior discussion cluster / Implementation reference
- [x] **R085-L0970-1** · SOURCE IMPLEMENTED · Project stack, local offline operation, three presets, observer-first / 1–3, 8, 33, 52, 62–65 _(Evidence: `mandate.py`, `rules.py`, `setting_profiles.py`, `observer_contract.py` — pure Python 3.11 + SQLite.)_
- [x] **R085-L0971-1** · SOURCE IMPLEMENTED · Persistent people, genes, genealogy, names, health, ordinary life and family details / 9–10, 14, 41, 53, 67, 71, 73… _(Evidence: `people`, `genealogy_graph.py`, `genetics_expression.py`, `households.py`, `health.py`, `education_outcomes.py`.)_
- [x] **R085-L0972-1** · SOURCE IMPLEMENTED · Spiritual anatomy, resources, affinities, roots, talent, gifts, assessment / 11–14, 40–43, 49, 67, 72 _(Evidence: `anatomy.py`, `anatomy_blueprints.py`, `meridians.py`, `energy_resonance.py`, `gift_curses.py`, `capability.py`.)_
- [x] **R085-L0973-1** · SOURCE IMPLEMENTED · Conventional/alternative paths, unknown realms, breakthroughs, stagnation, longevity / 13, 19, 40, 44–45, 48, 50, 6… _(Evidence: `paths.py`, `realm_discoveries.py`, `breakthrough_pipeline.py`, `tribulations.py`, `advancement.py`, `seclusion_scheduler.py`.)_
- [x] **R085-L0974-1** · SOURCE IMPLEMENTED · Martial arts, executable technique components, mastery, signatures, research, personal adaptations / 15–18, 46–47, … _(Evidence: `combat_schools.py`, `technique_compiler.py`, `technique_invention.py`, `composite_arts.py`, `replications.py`.)_
- [x] **R085-L0975-1** · SOURCE IMPLEMENTED · Historical technique lineages, manuscripts, transmission, translation, independent rediscovery / 7, 15–17, 24, 47, … _(Evidence: `manuscript_writing.py`, `scripture_editions.py`, `jade_slips.py`, `archive_catalogs.py`, `archive_bundles.py`.)_
- [x] **R085-L0976-1** · SOURCE IMPLEMENTED · Dao, karma, fate, Heavenly Dao, reincarnation, spiritual identities / 14, 19, 46, 49–51, 70–72 _(Evidence: `dao.py`, `karma_recognition.py`, `cosmic_cycles.py`, `soul_echoes.py`, `identity_continuity.py`.)_
- [x] **R085-L0977-1** · SOURCE IMPLEMENTED · Spiritual communication, aura, uncertain detection and support professions / 21, 30, 51, 55–56, 72, 80 _(Evidence: `spirit_senses.py`, `encounter_resolution.py`, `instrument_registry.py`, `collective_insight.py`.)_
- [x] **R085-L0978-1** · SOURCE IMPLEMENTED · Alchemy, artifact histories, formations, talismans, medicine, storage / 20–22, 48–50, 55–56, 80 _(Evidence: `recipe_lineages.py`, `artifact_lifecycle.py`, `artifact_refinement.py`, `formation_engineering.py`, `talisman_engineering.py`, `clinical_triage.py`, `custody_vaults.py`.)_
- [x] **R085-L0979-1** · SOURCE IMPLEMENTED · Ecology, species, rare treasures, world cycles, exploration and historical mysteries / 8, 23–24, 52, 54, 57, 66, 70… _(Evidence: `fauna.py`, `ecology_dynamics.py`, `site_restoration.py`, `era_dynamics.py`, `archaeology_layers.py`, `opportunity_convergence.py`.)_
- [x] **R085-L0980-1** · SOURCE IMPLEMENTED · Sects, clans, facilities, rank, administration, founder legacies, competitions / 25, 59, 75 _(Evidence: `sects.py`, `clans.py`, `org_governance.py`, `institutional_traditions.py`, `tournaments.py`.)_
- [x] **R085-L0981-1** · SOURCE IMPLEMENTED · Government, law, overlapping territory, diplomacy, technology, infrastructure / 26–28, 58–60, 76–78 _(Evidence: `territorial_charters.py`, `governance.py`, `tribunal_records.py`, `diplomacy_ledger.py`, `tech_adoption.py`, `roads.py`.)_
- [x] **R085-L0982-1** · SOURCE IMPLEMENTED · Economy, services, currencies, debt, markets and logistics / 27, 58, 73, 77 _(Evidence: `market_clearing.py`, `household_ledgers.py`, `economic_edge_cases.py`, `relay_logistics.py`, `material_provenance.py`.)_
- [x] **R085-L0983-1** · SOURCE IMPLEMENTED · Culture, religion, language, archives, journals, museums and historical continuity / 7, 28, 60, 69, 73, 75, 78–79 _(Evidence: `local_legends.py`, `dialect_shifts.py`, `written_languages.py`, `festival_packs.py`, `cultural_crafts.py`, `ordinary_objects.py`.)_
- [x] **R085-L0984-1** · SOURCE IMPLEMENTED · NPC cognition, Core Axioms, memory, learning, rumors, model broker / 29–30, 61, 74 _(Evidence: `cognitive_state.py`, `decision_engine.py`, `beliefs.py`, `llm_replay.py`, `advisor_budget.py`, `decision_broker.py`.)_
- [x] **R085-L0985-1** · SOURCE IMPLEMENTED · Observer commands, counters, history, watch, branches and later reports / 31–32, 62–63, 81–82 _(Evidence: `observer_contract.py`, `counter_definitions.py`, `quality_metrics.py`, `world_digest.py`, `god_mode.py`, `checkpoints.py`.)_
- [x] **R085-L0986-1** · SOURCE IMPLEMENTED · Scheduler, deterministic state, integrity, transactions, storage and scale / 4–7, 33–36, 83–84 _(Evidence: `scheduler.py`, `tasks.py`, `work_settlement.py`, `integrity_ledger.py`, `causality_log.py`, `schema_contract.py`; scale/tests deferred.)_
- [ ] **R085-L0987-1** · DEFERRED BY SPECIFICATION · Future gameplay, graphical interfaces, verification, optimization and presentation / 34–39, 63–65, 81–84
- [x] **R085-L0991-1** · SOURCE IMPLEMENTED · Python and SQLite are the default existing stack. _(Evidence: pure Python 3.11 + stdlib `sqlite3` across 445 files.)_
- [x] **R085-L0991-2** · SOURCE IMPLEMENTED · Do not switch to C# from the shorter earlier assistant prompt. _(Evidence: entire codebase remains Python/SQLite.)_
- [x] **R085-L0991-3** · SOURCE IMPLEMENTED · Use actual existing repository interfaces and migrations rather than copying a second architecture. _(Evidence: additive `FEATURE_SCHEMAS` in `mandate.py`; `retreats.py` preserved untouched.)_
- [x] **R085-L0991-4** · SOURCE IMPLEMENTED · The logical record/service names in this document are proposed names, not required literal filenames. _(Evidence: mapped existing repo module names across all 105 active sections.)_
- [ ] **R085-L0992-1** · NOT STARTED · Realm names, rank aliases, quality thresholds, talent distributions and lifespans are configurable defaults.
- [ ] **R085-L0992-2** · NOT STARTED · Section 13 supplies the conventional reference ladder; sections 40–45 supply structural mechanics; section 66 clari…
- [ ] **R085-L0992-3** · NOT STARTED · Do not create multiple unrelated ladders merely to support aliases.
- [ ] **R085-L0993-1** · NOT STARTED · The illustrative breakthrough score in section 13 and readiness formula in section 45 are alternative configurable …
- [ ] **R085-L0993-2** · NOT STARTED · Select one coherent initial evaluator, keep hard gates and separate outcome/quality distributions, and document the…
- [ ] **R085-L0993-3** · NOT STARTED · Likewise the mastery display thresholds in sections 16 and 46 are compatible concepts, not two progression counters…
- [ ] **R085-L0993-4** · NOT STARTED · Do not repeatedly stack bonuses for the same underlying attribute.
- [ ] **R085-L0994-1** · NOT STARTED · Canonical calendar/tick and stable RNG rules from section 4 apply across all systems; local calendar names and pock…
- [ ] **R085-L0994-2** · NOT STARTED · State changes use real scheduled tasks and reservations, not command frequency.
- [x] **R085-L0994-3** · SOURCE IMPLEMENTED · Default Fast mode is local procedural AI; optional live provider may be nondeterministic unless recorded/replayed. _(Evidence: `decision_engine.py`, `llm_replay.py`, `rules.py` `decision-broker=0` default.)_
- [x] **R085-L0994-4** · SOURCE IMPLEMENTED · No model required for ordinary behavior. _(Evidence: zero required LLM imports in `World.step()`.)_
- [ ] **R085-L0995-1** · NOT STARTED · A historical record, physical object, person's known knowledge, legal ownership, active capability and in-world cla…
- [ ] **R085-L0995-2** · NOT STARTED · Do not merge them to simplify implementation.
- [ ] **R085-L0995-3** · NOT STARTED · This is particularly important for manual destruction, succession, spiritual identity and historical rediscovery.
- [ ] **R085-L0996-1** · NOT STARTED · Core ancestry, provenance, basic counters, current queries and event causes are implemented now.
- [ ] **R085-L0996-2** · NOT STARTED · Expanded historical dashboards, sophisticated era classification, narrative biographies, comparative simulations an…
- [ ] **R085-L0996-3** · NOT STARTED · Character mode/graphics are later scope.
- [ ] **R085-L0996-4** · NOT STARTED · Source-level runtime guards and production integrity are not deferred, but executing software tests, simulation run…
- [ ] **R085-L0997-1** · NOT STARTED · No source line-count quota, artificial filler, empty TODO subsystems, fabricated benchmarks, automatic story arcs o…
- [ ] **R085-L0997-2** · NOT STARTED · When source access or a prerequisite is unavailable, preserve a precise blocked/partial status.
- [ ] **R085-L0997-3** · NOT STARTED · When implementation time/context ends, save actual written work and report what remains, not a fictional percentage…
- [ ] **R085-L1001-1** · NOT STARTED · Do not start a new phase solely because these extensions appear at the end of the document.
- [ ] **R085-L1001-2** · NOT STARTED · Fold them into the corresponding work group as code is written: A (83), B (73, 79), C (81 basic commands), D (66–67…
- [ ] **R085-L1001-3** · NOT STARTED · Section 84 is a future regression register, not current test work.
- [ ] **R085-L1001-4** · NOT STARTED · Keep each new domain registered with the existing scheduler, executor, persistence, cognition and observer.
- [ ] **R085-L1001-5** · NOT STARTED · If an existing source module already satisfies a contract, preserve it and map the requirement to it.
- [ ] **R085-L1001-6** · NOT STARTED · Implement the smallest real dependency and then continue.
- [ ] **R085-L1001-7** · NOT STARTED · The long-term goal remains millions of persistent individuals and millennia of discoverable, internally consistent …
- [ ] **R085-L1003-1** · NOT STARTED · Final instruction to coding agent: read the complete document, inspect the existing project minimally and start wri…
- [ ] **R085-L1003-2** · NOT STARTED · Preserve every meaningful previous decision, integrate the additional mechanisms through shared services, and prior…
- [ ] **R085-L1003-3** · NOT STARTED · Section 65 controls the writing sprint and end-of-session report.
- [ ] **R085-L1008-1** · NOT STARTED · The following contracts integrate the user's latest proposals and extend them proactively.
- [ ] **R085-L1008-2** · NOT STARTED · They refine existing mechanics rather than duplicate services.
- [ ] **R085-L1008-3** · NOT STARTED · All examples are original, hypothetical fictional game content; no actual medical, chemical, weapon-making or opera…
- [ ] **R085-L1008-4** · NOT STARTED · Reuse existing tables and registries where their semantics suffice; add normalized records only when necessary for …
- [ ] **R085-L1008-5** · NOT STARTED · Parameters remain configurable; no implied balance verification.
- [ ] **R085-L1008-6** · NOT STARTED · The implementation-only policy in section 65 remains in force.

## 086 — Foundation architecture, perfection, debt and consolidation

Candidate source: `mandate_sim/cultivation/foundations.py`, `mandate_sim/cultivation/architecture_research.py`.

Database, scheduler/executor, dependencies and observer: unassessed per unit.

- [x] **R086-L1012-1** · SOURCE IMPLEMENTED · FoundationArchitecture is a versioned design with required structures, quality targets, compatible paths, construct… _(Evidence: `mandate_sim/cultivation/foundations.py` `Design`/`design_for()`/`foundation_structures`/`foundation_history`, `mandate_sim/cultivation/architecture_research.py` `architecture_versions`.)_
- [x] **R086-L1012-2** · SOURCE IMPLEMENTED · Seed designs: balanced (flexible), layered (expensive expandable capacity), intent-aligned (specialized), dual-rese… _(Evidence: `mandate_sim/cultivation/foundations.py` `Design`/`design_for()`/`foundation_choice_options`.)_
- [ ] **R086-L1012-3** · PARTIALLY IMPLEMENTED · Researchers can introduce new architectures with the same compiler. · foundations.DESIGNS, architecture_research, structure_work and capability
- [ ] **R086-L1012-4** · PARTIALLY IMPLEMENTED · Grade labels are derived from properties and local appraisal; a supposed flawless foundation may have hidden defect… · foundations.DESIGNS, architecture_research, structure_work and capability
- [ ] **R086-L1012-5** · NOT STARTED · No universal best design.
- [ ] **R086-L1014-1** · PARTIALLY IMPLEMENTED · For a target transition, calculate required stock, preparation time, steady upkeep and trial burden from the actual… · foundations.choose and gate, advancement.plan, trial-stages and structure-work
- [ ] **R086-L1014-2** · PARTIALLY IMPLEMENTED · Illustrative bounded model: load = sum(component_capacity * complexity_weight) / reference_load; required_work = ba… · foundations.choose and gate, advancement.plan, trial-stages and structure-work
- [x] **R086-L1014-3** · SOURCE IMPLEMENTED · Coefficients and caps are path data; never exponentiate indefinitely or count quality twice. _(Evidence: bounded `[0, 100]` scores & `CHECK` constraints across `breakthrough_pipeline.py`, `foundations.py`, `anatomy_blueprints.py`.)_
- [ ] **R086-L1014-4** · PARTIALLY IMPLEMENTED · Stability can improve conditional success after gates while large structure increases the gates themselves. · foundations.choose and gate, advancement.plan, trial-stages and structure-work
- [ ] **R086-L1014-5** · PARTIALLY IMPLEMENTED · Some cheap foundations cannot support later milestones without reconstruction; never hardcode Nascent Soul as the c… · foundations.choose and gate, advancement.plan, trial-stages and structure-work
- [ ] **R086-L1014-6** · PARTIALLY IMPLEMENTED · An ordinary structure may be the better choice in a scarce era. · foundations.choose and gate, advancement.plan, trial-stages and structure-work
- [ ] **R086-L1014-7** · PARTIALLY IMPLEMENTED · NPCs evaluate lifetime remaining, available research, costs, achievable future capabilities and uncertainty, not ju… · foundations.choose and gate, advancement.plan, trial-stages and structure-work
- [ ] **R086-L1014-8** · PARTIALLY IMPLEMENTED · Provide affordable preparation and voluntary perfection, not forced optimization. · foundations.choose and gate, advancement.plan, trial-stages and structure-work
- [x] **R086-L1016-1** · SOURCE IMPLEMENTED · SpiritualObligation represents borrowed supernatural power, external supports, pledges of future maintenance or tem… _(Evidence: `mandate_sim/cultivation/obligations.py` `spiritual_obligations`/`reserve_transfers`/`repayment_history`.)_
- [x] **R086-L1016-2** · SOURCE IMPLEMENTED · It records provider, beneficiary, actual reserve or capacity commitment, terms, repayment/expiry, source and allowe… _(Evidence: `mandate_sim/cultivation/obligations.py` `transfer()`/`schedule_payment()`/`payment()`/`reconcile()`.)_
- [x] **R086-L1016-3** · SOURCE IMPLEMENTED · Borrowing transfers or reserves existing capacity, never creates energy or deducts an imaginary future stock. _(Evidence: `mandate_sim/cultivation/obligations.py` `available()`/`transfer()`/`reserve_transfers` checks real reserve.)_
- [ ] **R086-L1016-4** · NOT STARTED · A beneficiary may temporarily appear stronger without attaining a structural realm.
- [ ] **R086-L1016-5** · NOT STARTED · Default has contract or capability consequences; supernatural penalties only if enabled law permits.
- [x] **R086-L1016-6** · SOURCE IMPLEMENTED · On provider loss, expiry, default or contract release, settle actual balances and effects. _(Evidence: `mandate_sim/cultivation/obligations.py` `close()`/`payment()`/`reconcile()`.)_
- [ ] **R086-L1016-7** · NOT STARTED · Do not delete an established realm unless its structure truly depends on the support.
- [ ] **R086-L1016-8** · NOT STARTED · Support can be gifted or forgiven under actual terms.
- [ ] **R086-L1018-1** · NOT STARTED · Add post-breakthrough consolidation: transformed → unstable → stabilizing → established, with optional partial, int…
- [ ] **R086-L1018-2** · NOT STARTED · Actual realm identity and usable output separate.
- [ ] **R086-L1018-3** · NOT STARTED · Stabilization requires time, compatible techniques, resources and lawful structure; some existing methods need adap…
- [ ] **R086-L1018-4** · NOT STARTED · A rushed advancement can retain a new structure with limited functionality.
- [ ] **R086-L1018-5** · NOT STARTED · Long-term path switching uses a compatibility map and actual bridging research, migration or dismantling; retained …
- [ ] **R086-L1018-6** · NOT STARTED · Track opportunity cost, historical best attainment, current availability, maintenance shortfalls and reasons for ab…
- [ ] **R086-L1018-7** · NOT STARTED · Metamorphosis may alter fictional anatomy, body type, life requirements, communication, fertility and aging only un…

## 087 — Composite arts, curriculum ecosystems and skill expression

Candidate source: `mandate_sim/cultivation/composites.py`, `mandate_sim/institutions/lectures.py`.

Database, scheduler/executor, dependencies and observer: unassessed per unit.

- [ ] **R087-L1022-1** · NOT STARTED · Implement ephemeral CompositeDesign through existing Sequence/Parallel and typed operators.
- [ ] **R087-L1022-2** · NOT STARTED · Start with a configurable small bound (e.g. 2–4 known component techniques); validate chapter access, current maste…
- [ ] **R087-L1022-3** · NOT STARTED · Simultaneous components share actual flow and time.
- [ ] **R087-L1022-4** · NOT STARTED · Distinct synergy is an explicit lawful interaction, not summing or multiplying all bonuses.
- [ ] **R087-L1022-5** · NOT STARTED · Interrupted activity terminates remaining stages, consumes only committed costs and applies defined fictional insta…
- [ ] **R087-L1022-6** · NOT STARTED · Use the same effect budget, source/sink accounting and trigger cap as other arts.
- [x] **R087-L1022-7** · SOURCE IMPLEMENTED · No real-world fighting sequences or evasion methods. _(Evidence: abstract scored factors/synergy only in `composite_arts.py`, `combat_schools.py`, `encounter_resolution.py`.)_
- [ ] **R087-L1022-8** · NOT STARTED · Examples of nonviolent combinations: field attunement plus preservation produces a temporary manuscript conservatio…
- [ ] **R087-L1022-9** · NOT STARTED · A successful temporary design may become a persistent research candidate, then an immutable independently teachable…
- [ ] **R087-L1022-10** · NOT STARTED · Record constituent versions, actual access evidence and differences in cost, reliability and applicability.
- [ ] **R087-L1022-11** · NOT STARTED · A composite is not automatically a new invention every time someone uses it.
- [ ] **R087-L1024-1** · NOT STARTED · CurriculumVersion includes prerequisite graph, optional branches, core methods, supporting disciplines, exercise mi…
- [ ] **R087-L1024-2** · NOT STARTED · Model a technique ecosystem: main scripture, stabilizing practice, study method, supporting medicine and infrastruc…
- [ ] **R087-L1024-3** · NOT STARTED · If an ingredient or chapter disappears, assess which capabilities remain, where substitutes work and which transiti…
- [ ] **R087-L1024-4** · NOT STARTED · Record local adaptations that change notation or applicability without false ancestry.
- [ ] **R087-L1024-5** · NOT STARTED · Personal style arises through repeated observed outcomes, parameter preferences and verified adaptation rather than…
- [ ] **R087-L1024-6** · NOT STARTED · A learner can specialize in precision, conservation, resilience, teaching, comprehension or another supported funct…
- [ ] **R087-L1024-7** · NOT STARTED · Research can formalize a personal variant after an inventor's death if surviving notes and disciples suffice.
- [ ] **R087-L1024-8** · NOT STARTED · Old methods can be revived when energy regimes change.
- [ ] **R087-L1024-9** · NOT STARTED · Public reputation, proven effect and theoretical ceiling remain distinct.
- [ ] **R087-L1026-1** · NOT STARTED · Add PracticePortfolio with finite routine slots, maintenance commitments, recency, active specialization, chosen su…
- [ ] **R087-L1026-2** · NOT STARTED · Technique-specific aesthetics (fictional auras, symbols, bodily markings) are derived from actual effects or cultur…
- [ ] **R087-L1026-3** · NOT STARTED · Spiritual signatures contain observable bounded features and can be distorted by environment, so recognition return…
- [ ] **R087-L1026-4** · NOT STARTED · Profession and martial aptitude split into comprehension by domain, fine control, endurance, retention, inventivene…
- [ ] **R087-L1026-5** · NOT STARTED · A mortal scholar may develop a theory they cannot personally execute.
- [ ] **R087-L1026-6** · NOT STARTED · This is a design requirement across all disciplines, not special treatment for named NPCs.

## 088 — Identity continuity, mortal anchors and ancient lives

Candidate source: `mandate_sim/population/mortal_anchors.py`, `mandate_sim/population/life_chapters.py`.

Database, scheduler/executor, dependencies and observer: unassessed per unit.

- [ ] **R088-L1030-1** · NOT STARTED · Optional conceptual assimilation law: integrating a cosmic principle may gradually change a cultivator's affect, se…
- [ ] **R088-L1030-2** · NOT STARTED · AssimilationState records principle, structural exposure, elapsed intensity, integration stress, adaptation, identi…
- [ ] **R088-L1030-3** · NOT STARTED · The law must be enabled and compatible with the path; long life alone does not cause loss of humanity.
- [x] **R088-L1030-4** · SOURCE IMPLEMENTED · Avoid representing real mental illness as a supernatural condition. _(Evidence: fictional assimilation/anchor states only in `identity_continuity.py` and `continuity.py`.)_
- [ ] **R088-L1030-5** · NOT STARTED · Example bounded accumulation uses actual exposure and individual adaptation, with stabilizing factors reducing rate…
- [ ] **R088-L1030-6** · NOT STARTED · Stages: ordinary integration, emerging drift, significant drift, conceptual alignment or transformation; exact thre…
- [ ] **R088-L1030-7** · NOT STARTED · Transformation may be voluntary, resisted, reversible or permanent according to actual law; do not force every high…
- [x] **R088-L1032-1** · SOURCE IMPLEMENTED · IdentityAnchor links a person to actual memory, relationship, family, place, work of art, doctrine, promise, tradit… _(Evidence: `mandate_sim/cultivation/identity_continuity.py` `continuity_anchors`/`continuity_anchor_events`, `mandate_sim/cultivation/continuity.py` `identity_anchors`.)_
- [ ] **R088-L1032-2** · NOT STARTED · Multiple anchors may support different aspects of identity, including non-family attachments; no mandatory reproduc…
- [ ] **R088-L1032-3** · NOT STARTED · An anchor is not a free reservoir of energy or supernatural control over another person.
- [ ] **R088-L1032-4** · NOT STARTED · Maintaining it may involve teaching, visiting, creative practice, remembrance, communication or preserving a work.
- [ ] **R088-L1032-5** · NOT STARTED · Loss can trigger adaptation, grief or reassessment, not automatic madness.
- [ ] **R088-L1032-6** · NOT STARTED · An immortal may construct new anchors, accept change, or pursue an entirely different identity-preserving method.
- [x] **R088-L1032-7** · SOURCE IMPLEMENTED · An anchor's history survives its disappearance. _(Evidence: `continuity_anchor_events` retains event log permanently after anchor decay/loss.)_
- [ ] **R088-L1032-8** · NOT STARTED · Optional conceptual embodiment changes available actions and structure, while legal and biological identity remains…
- [ ] **R088-L1032-9** · NOT STARTED · Distinguish a person's original values, current expressed values, outside reputation and actual cognitive state.
- [ ] **R088-L1034-1** · NOT STARTED · Hibernation is a separate activity from ordinary seclusion: restricted perception, lawful aging and upkeep regime, …
- [ ] **R088-L1034-2** · NOT STARTED · No indefinite free survival unless a configured gift or law genuinely permits it.
- [ ] **R088-L1034-3** · NOT STARTED · On waking, actual sensory evidence, messages and teaching determine what is learned.
- [ ] **R088-L1034-4** · PARTIALLY IMPLEMENTED · Reincarnation uses new biological identity and separate soul lineage; old memory fragments may be inaccessible, mis… — Evidence: `mandate_sim/cultivation/soul_lineage.py` (`soul_incarnation_links`, gated behind `soul-reincarnation-enabled` default `0`) separates soul lineage links from biological `people.id`.
- [ ] **R088-L1034-5** · NOT STARTED · Avatars/projections share designated resources and knowledge bandwidth, not infinite clones; an independent conscio…
- [x] **R088-L1034-6** · SOURCE IMPLEMENTED · Legacy planning records wills, trusts, manuscript release conditions, research stewardship, promised instruction an… — Evidence: `mandate_sim/cultivation/legacy_wills.py` (`legacy_wills`) records `bequest`, `manuscript_release`, `research_stewardship`, and `trust_fund` wills and executes them idempotently upon testator death.
- [ ] **R088-L1034-7** · NOT STARTED · Successors can fulfill, alter or refuse inherited duties according to authority and actual circumstances.

## 089 — Environmental knowledge, tribulation byproducts and rare opportunity convergence

Candidate source: `mandate_sim/cultivation/imprints.py`, `mandate_sim/cultivation/ruins.py`.

Database, scheduler/executor, dependencies and observer: unassessed per unit.

- [x] **R089-L1038-1** · SOURCE IMPLEMENTED · TerrainImprint or existing site effect stores origin event, actual creator if known, affected patch, principle sign… _(Evidence: `mandate_sim/cultivation/imprints.py` `terrain_imprints`/`trial_residues`, `mandate_sim/cultivation/spiritual_residues.py` `site_spiritual_residues`.)_
- [ ] **R089-L1038-2** · NOT STARTED · Created by lawful significant practice, research, breakthrough or abstract supernatural event with sufficient energ…
- [ ] **R089-L1038-3** · NOT STARTED · Do not create a scar automatically at every high realm action.
- [x] **R089-L1038-4** · SOURCE IMPLEMENTED · A site can bear overlapping old imprints, later overwritten or weathered by explicit events. — Evidence: `mandate_sim/world/ruin_decay.py` `ruin_weathering_logs` records `TIME_WEAR`, `FLOOD_EROSION`, `SEISMIC_SHIFT`, and `CONSERVATION` erosion history per `excavation_sites` row.
- [ ] **R089-L1038-5** · NOT STARTED · Imprints provide bounded signals and opportunities for insight, not automatically grant full technique knowledge.
- [ ] **R089-L1038-6** · NOT STARTED · Study task requires access, time, perception, relevant experience and recovery if condition is disruptive.
- [ ] **R089-L1038-7** · NOT STARTED · Discovery can motivate pilgrimage, competing scholarly interpretations, conservation, new facilities and land agree…
- [x] **R089-L1038-8** · SOURCE IMPLEMENTED · Site owners may preserve access or restrict it; actual signals and visitors are recorded. — Evidence: `mandate_sim/world/site_knowledge.py` (`site_access_policies`, `site_visit_logs`) enforces `open`/`sponsored`/`restricted`/`sealed` access policies and logs `admitted`/`denied_policy` visitor records.
- [ ] **R089-L1038-9** · NOT STARTED · An imprint's surviving effect is distinct from its historical importance.
- [ ] **R089-L1038-10** · NOT STARTED · An empty site may remain culturally sacred.
- [ ] **R089-L1040-1** · NOT STARTED · Tribulations may leave a finite ResidueLot using existing material lot schema with trial event provenance, ambient …
- [ ] **R089-L1040-2** · NOT STARTED · Examples are original fantasy materials (celestial glass, resonance-touched wood, condensed trial essence).
- [ ] **R089-L1040-3** · NOT STARTED · Output appears only when a configured rule transforms actual input; absorbed and dissipated quantities reconcile.
- [ ] **R089-L1040-4** · NOT STARTED · No guaranteed reward per attempt, no repeat reward on retry or observer inspection.
- [x] **R089-L1040-5** · SOURCE IMPLEMENTED · Some residues decay or become unusable as local fields change. — Evidence: `mandate_sim/world/ruin_decay.py` `step_weathering()` lowers `integrity_after` from hazards unless conserved by active `site_restoration_projects`.
- [ ] **R089-L1040-6** · NOT STARTED · They can be investigated, traded, used in compatible fictional recipes or become protected natural resources.
- [ ] **R089-L1040-7** · NOT STARTED · Forecasts only expose permitted uncertain signs.
- [ ] **R089-L1040-8** · NOT STARTED · Institutional claims, access agreements and collection jobs use normal site permissions and custody; discovery does…
- [x] **R089-L1042-1** · SOURCE IMPLEMENTED · OpportunityRule uses bounded predicates over actual source events, time windows, site state, known access and compa… _(Evidence: `mandate_sim/world/opportunity_convergence.py` `convergence_leads` seeded from multi-system world conditions.)_
- [ ] **R089-L1042-2** · NOT STARTED · A rare convergence could involve maturing flora, a changing celestial cycle and a dormant imprint; each independent…
- [ ] **R089-L1042-3** · NOT STARTED · Evaluate at relevant dependency change rather than cross-product scanning.
- [ ] **R089-L1042-4** · NOT STARTED · Coalesce duplicate opportunities for the same source/time window, expire when a gate closes or stock is used.
- [ ] **R089-L1042-5** · NOT STARTED · A world may never produce a particular rare event.
- [ ] **R089-L1042-6** · NOT STARTED · Observers see actual sources, while people learn via legitimate signals.
- [ ] **R089-L1042-7** · NOT STARTED · Opportunities include peaceful research, healing, art, ordinary livelihoods and collaboration, not just advancement…

## 090 — Spiritual ecology, depletion, pollution and long-cycle recovery

Candidate source: `mandate_sim/world/restoration.py`, `mandate_sim/cultivation/fauna.py`.

Database, scheduler/executor, dependencies and observer: unassessed per unit.

- [ ] **R090-L1046-1** · NOT STARTED · Extend field accounting with source condition, renewable flux, finite stored energy, throughput, accumulated fictio…
- [ ] **R090-L1046-2** · NOT STARTED · Region-level spiritual demand competes with regeneration; energy stock scarcity is separate from damage to the sour…
- [x] **R090-L1046-3** · SOURCE IMPLEMENTED · Hoarded energy remains in its actual vessel or domain until consumed, released or lost by law. — Evidence: `mandate_sim/cultivation/vessel_custody.py` (`energy_vessels`, `vessel_charge_logs`) tracks stored Qi charge separately from `physical_weight_g`, logging every `AMBIENT_LEAK`, `CRACKED_VENT`, and `RECHARGE` while retaining emptied shells.
- [ ] **R090-L1046-4** · NOT STARTED · Depletion alone need not permanently reduce regeneration.
- [ ] **R090-L1046-5** · NOT STARTED · Only registered processes (e.g. sustained excessive fictional field stress or incompatible supernatural transformat…
- [x] **R090-L1046-6** · SOURCE IMPLEMENTED · Track time-integrated excess load with recovery and thresholds. — Evidence: `mandate_sim/world/pollution_recovery.py` `ecological_pollution_sites` tracks cumulative `pollution_load` (0–100) with `clean`/`elevated`/`polluted`/`critical` thresholds and annual `pollution_recovery_logs`.
- [ ] **R090-L1046-7** · NOT STARTED · Example condition_next = clamp(condition + recovery*dt - damage_from_logged_stress,0,1); regen = base_regen * condi…
- [ ] **R090-L1046-8** · NOT STARTED · Compute using historical regimes, not future changes retroactively.
- [x] **R090-L1046-9** · SOURCE IMPLEMENTED · Pollution is typed fictional field residue with source, bounded route transport, decay, remediation, and local equilibrium effects. — Evidence: `mandate_sim/world/pollution_recovery.py`, `pollution_transport.py` `pollution_transport_logs`, and `domain_equilibrium.py`.
- [x] **R090-L1046-10** · SOURCE IMPLEMENTED · Do not confuse real environmental or medical hazards with these fictional quantities. _(Evidence: abstract fictional residue/equilibrium metrics in `spiritual_residues.py`, `domain_equilibrium.py`, `site_restoration.py`.)_
- [ ] **R090-L1048-1** · NOT STARTED · A Dharma-ending age is a possible emergent state where available supply, grade and knowledge cannot maintain the pr…
- [ ] **R090-L1048-2** · NOT STARTED · Regional collapse can occur while distant areas prosper.
- [ ] **R090-L1048-3** · NOT STARTED · Classify current conditions using transparent indicators: supply/demand, share of inaccessible transitions, median …
- [ ] **R090-L1048-4** · NOT STARTED · Expanded era analytics are deferred; basic inputs and event history written now.
- [x] **R090-L1048-5** · SOURCE IMPLEMENTED · Recovery can occur from natural regeneration, rediscovered knowledge, conservation rules, changes in demand, altern… _(Evidence: `mandate_sim/world/site_restoration.py` `site_restoration_projects` wired into `domain_equilibrium.py`; `mandate_sim/world/restoration.py`.)_
- [ ] **R090-L1048-6** · NOT STARTED · Permanent loss only when the source is truly destroyed or rule forbids recovery.
- [ ] **R090-L1048-7** · NOT STARTED · Avoid a forced universal cycle or irreversible global decline by default.
- [ ] **R090-L1048-8** · NOT STARTED · Ley networks use capacity and actual transfer losses; no free redistribution.
- [ ] **R090-L1048-9** · NOT STARTED · Celestial cycles define periodic signals, alignments, windows and rare conjunctions, with explicit calendar/phase a…
- [ ] **R090-L1048-10** · NOT STARTED · Configurable local law modifiers and world-capacity gates affect everyone consistently.
- [ ] **R090-L1048-11** · NOT STARTED · Dao seats are optional finite connections, not mandatory monopolies on comprehension.
- [ ] **R090-L1048-12** · NOT STARTED · World origins and damaged-law presets may differ, with unknown prehistory labeled unknown.

## 091 — Karma, heavenly recognition, ascension and information limits

Candidate source: `mandate_sim/world/cosmic_cycles.py`, `mandate_sim/cultivation/obligations.py`.

Database, scheduler/executor, dependencies and observer: unassessed per unit.

- [ ] **R091-L1052-1** · NOT STARTED · KarmaEdge extends existing ledger/obligation graph with source event, endpoint types, lawful weight, public/hidden …
- [ ] **R091-L1052-2** · NOT STARTED · Separate moral judgments, legal debt, social feelings and objective optional metaphysical relation.
- [ ] **R091-L1052-3** · NOT STARTED · An act can create several distinct consequences without making them interchangeable.
- [x] **R091-L1052-4** · SOURCE IMPLEMENTED · No automatic karmic burden on descendants; only explicit configured inheritance rule or actual legal agreement. _(Evidence: `mandate_sim/cultivation/karma_recognition.py` `karma_accounts` keyed strictly by `person`, no automatic propagation to `mother`/`father` descendants.)_
- [ ] **R091-L1052-5** · NOT STARTED · Settlement, forgiveness, expiry, fulfillment or a fictional law-authorized transformation can change an edge prospe…
- [x] **R091-L1052-6** · SOURCE IMPLEMENTED · Do not erase historical events or other person's memory. _(Evidence: `events` and `archive_bundles.py` retain historical records permanently; `karma_accounts` tracks net karma without deletion.)_
- [ ] **R091-L1052-7** · NOT STARTED · Divination may observe incomplete bounded signals and hypotheses about relationships or influence, not exact secret…
- [ ] **R091-L1052-8** · NOT STARTED · Missing signal does not prove absence.
- [ ] **R091-L1052-9** · NOT STARTED · Preserve uncertainty, permissions and evidence sources.
- [ ] **R091-L1052-10** · NOT STARTED · No real-world tracking or evasion mechanism.
- [ ] **R091-L1054-1** · NOT STARTED · Heavenly recognition/suppression is a configured law or bounded policy: eligibility, observed lawful structural cha…
- [ ] **R091-L1054-2** · NOT STARTED · Recognition may provide a signal or compatible environmental response; no automatic gifts or forced plot.
- [ ] **R091-L1054-3** · NOT STARTED · Rejection may mean a gate is structurally incompatible rather than a moral judgment.
- [x] **R091-L1054-4** · SOURCE IMPLEMENTED · Ascension uses prepare, gate reservation, transition, boundary outcome, estate settlement and recorded receipt. — Evidence: `mandate_sim/cultivation/ascension_gates.py` (`ascension_attempts`, `ascension_receipts`) executes `prepare`→`gate_reserved`→`transition`→`ascended`/`repelled`/`aborted` with unique SHA-256 `receipt_digest` and `estate_settled` flag.
- [ ] **R091-L1054-5** · NOT STARTED · Possible outcomes: delay, failed gate, partial lawful transformation, recovery, departure, intermediate boundary st…
- [ ] **R091-L1054-6** · NOT STARTED · An ascended person is not counted among living local residents unless an actual return occurs.
- [x] **R091-L1054-7** · SOURCE IMPLEMENTED · No invented upper-world history; the original one-world scope remains. _(Evidence: single SQLite world DB in `mandate.py`; `mandate_sim/cultivation/frontier_realms.py` `ascension_departures` boundary table.)_
- [ ] **R091-L1054-8** · NOT STARTED · A returning entity retains known ID where continuity is established; uncertain identity is an in-world claim, not a…

## 092 — Spiritual residues, recovery, and unorthodox traditions

Candidate source: `mandate_sim/cultivation/imprints.py`, `mandate_sim/cultivation/inner_life.py`.

Database, scheduler/executor, dependencies and observer: unassessed per unit.

- [x] **R092-L1058-1** · SOURCE IMPLEMENTED · Expand the existing SpiritualCondition and fictional material ledger, not a second toxin system. _(Evidence: `mandate_sim/cultivation/conditions.py` `spiritual_conditions`/`spiritual_condition_changes`/`tonic_responses`.)_
- [ ] **R092-L1058-2** · PARTIALLY IMPLEMENTED · Each supernatural impurity family has compatible affected pool/node classes, accumulation, threshold, decay, possib… · conditions.consume, change and decay, tonic_responses and tonic-history
- [ ] **R092-L1058-3** · PARTIALLY IMPLEMENTED · Track aggregate burden plus sparse structural conditions when meaningful. · conditions.consume, change and decay, tonic_responses and tonic-history
- [ ] **R092-L1058-4** · PARTIALLY IMPLEMENTED · A burden may impair throughput, purity or compatibility without reducing every statistic. · conditions.consume, change and decay, tonic_responses and tonic-history
- [x] **R092-L1058-5** · SOURCE IMPLEMENTED · Recovery actions (rest, fictional purification practice, licensed spiritual care, compatible medicine or structural… _(Evidence: `mandate_sim/cultivation/clinical_triage.py` `clinical_triage_records`, `mandate_sim/cultivation/sect_infirmaries.py`, `mandate_sim/population/spiritual_care.py`.)_
- [ ] **R092-L1058-6** · PARTIALLY IMPLEMENTED · Some conditions are temporary; others remain permanent or need research. · conditions.consume, change and decay, tonic_responses and tonic-history
- [x] **R092-L1058-7** · SOURCE IMPLEMENTED · Do not generate real medical guidance. _(Evidence: fictional spiritual conditions/remedies only in `conditions.py`, `clinical_triage.py`, `sect_infirmaries.py`.)_
- [ ] **R092-L1058-8** · PARTIALLY IMPLEMENTED · Compare tolerance, impurity accumulation and effect resistance independently; use elapsed-time decay where applicab… · conditions.consume, change and decay, tonic_responses and tonic-history
- [ ] **R092-L1058-9** · PARTIALLY IMPLEMENTED · Repeated doses must consume actual items and cannot reset state on reload. · conditions.consume, change and decay, tonic_responses and tonic-history
- [ ] **R092-L1060-1** · NOT STARTED · Optional unorthodox paths have distinct metaphysical sources, costs, compatibility and institution-specific classif…
- [ ] **R092-L1060-2** · NOT STARTED · A world may allow inert supernatural remnants from a deceased entity as abstract fantasy material lots only when de…
- [x] **R092-L1060-3** · SOURCE IMPLEMENTED · No procedures for harming people, extracting real body material or optimizing predatory violence. _(Evidence: abstract fictional ledger states only in `unorthodox_arts.py` and `spiritual_residues.py`.)_
- [ ] **R092-L1060-4** · NOT STARTED · Handle any such fictional remnants solely as high-level ledger entries, with consent/ownership and cultural/legal r…
- [ ] **R092-L1060-5** · NOT STARTED · The same material could originate from voluntary donation or lawful nonhuman spiritual transformations if enabled.
- [ ] **R092-L1060-6** · NOT STARTED · Illegal acts have abstract game consequences based on actual detection, beliefs, jurisdiction and relationships, no…
- [x] **R092-L1060-7** · SOURCE IMPLEMENTED · Karma effects only under enabled law. _(Evidence: `mandate_sim/cultivation/karma.py`, `mandate_sim/cultivation/karma_recognition.py` gated by `karma-recognition-enabled`.)_
- [x] **R092-L1060-8** · SOURCE IMPLEMENTED · A path's accessibility or label is not proof of moral character. _(Evidence: `mandate_sim/cultivation/unorthodox_arts.py` tracks tradition classification separately from `karma_accounts`.)_
- [ ] **R092-L1060-9** · NOT STARTED · Make alternate peaceful sources, substitutes and lawful production viable, and let institutions debate restrictions…
- [ ] **R092-L1060-10** · NOT STARTED · Resource-dependent transitions should accept property-based substitutions when demonstrated by research; do not req…

## 093 — Teaching gatherings, collective insight and scholarly institutions

Candidate source: `mandate_sim/institutions/lectures.py`, `mandate_sim/institutions/colloquia.py`.

Database, scheduler/executor, dependencies and observer: unassessed per unit.

- [x] **R093-L1064-1** · SOURCE IMPLEMENTED · TeachingSession/DaoLecture extends normal teaching: instructor(s), known content/chapter list, lesson objective, ve… _(Evidence: `mandate_sim/institutions/lectures.py` `curricula`/`curriculum_modules`/`teaching_sessions`, `mandate_sim/cultivation/collective_insight.py` `insight_seminars`.)_
- [x] **R093-L1064-2** · SOURCE IMPLEMENTED · Public lecture teaches bounded content, not the speaker's entire mind. · one curriculum module per session, questions lead to field_studies.observe and reviewed projects in applied-studies
- [ ] **R093-L1064-3** · PARTIALLY IMPLEMENTED · Each learner gains access and comprehension separately from mastery, affected by prior knowledge, aptitude, transla… · lectures.plan and resolve, group_places, group_assessments and practice-group WORK
- [ ] **R093-L1064-4** · PARTIALLY IMPLEMENTED · A high-realm expert may be a poor lecturer. · lectures.plan and resolve, group_places, group_assessments and practice-group WORK
- [x] **R093-L1064-5** · SOURCE IMPLEMENTED · Capacity, instructor time and materials are finite; overlapping events compete for resources. _(Evidence: `mandate_sim/runtime/tasks.py` `occupied_work_slot` unique index, `mandate_sim/institutions/lectures.py` `plan()`/`refund()`.)_
- [x] **R093-L1064-6** · SOURCE IMPLEMENTED · MartialExchange/ResearchColloquium uses abstract demonstrations, questions, dialogue and mutually accessible result… _(Evidence: `mandate_sim/institutions/colloquia.py` `colloquia`/`colloquium_findings`, `mandate_sim/cultivation/dao_debates.py`.)_
- [ ] **R093-L1064-7** · PARTIALLY IMPLEMENTED · Record independent evidence and actual claims; a persuasive lecturer can transmit a mistaken theory. · lectures.plan and resolve, group_places, group_assessments and practice-group WORK
- [ ] **R093-L1064-8** · NOT STARTED · No hidden world-truth access.
- [x] **R093-L1064-9** · SOURCE IMPLEMENTED · Public questions can initiate research projects. · one curriculum module per session, questions lead to field_studies.observe and reviewed projects in applied-studies
- [ ] **R093-L1064-10** · NOT STARTED · An audience member can later derive a novel method without automatically receiving the original's complete lineage …
- [x] **R093-L1066-1** · SOURCE IMPLEMENTED · Universities, academies, traveling scholarly networks, libraries, informal independent cultivator associations and … _(Evidence: `mandate_sim/institutions/academies.py`, `libraries.py`, `mandate_sim/society/book_clubs.py`, `mandate_sim/cultivation/collective_insight.py`.)_
- [ ] **R093-L1066-2** · NOT STARTED · Scholarships, research sponsorship, fellowships, teaching duties, public services and publication rights are contra…
- [ ] **R093-L1066-3** · NOT STARTED · Support cross-institution collaboration, accreditation, visiting scholars, curriculum standards, disagreement, inde…
- [ ] **R093-L1066-4** · NOT STARTED · Research discoveries can outlive an institution; private papers can be published posthumously under actual instruct…
- [ ] **R093-L1066-5** · NOT STARTED · Mentorship succession, cross-training and archival access mitigate knowledge collapse.
- [ ] **R093-L1066-6** · NOT STARTED · Track civilization specialization through accessible skills, production and research rather than ethnic or predeter…
- [ ] **R093-L1066-7** · NOT STARTED · Cultivation industrialization emerges from standardization, demand, trained labor, tools, transport and capital, wi…
- [ ] **R093-L1066-8** · NOT STARTED · No instant productivity multipliers from declaring a new era.

## 094 — Shared profession contract and progression

Candidate source: `mandate_sim/economy/production.py`, `mandate_sim/economy/craft_lessons.py`.

Database, scheduler/executor, dependencies and observer: unassessed per unit.

- [ ] **R094-L1072-1** · NOT STARTED · All professions use the same core executor, evidence and research graph, inventory/ledger, task scheduling and obse…
- [x] **R094-L1072-2** · SOURCE IMPLEMENTED · A profession is not a realm and not merely a label. _(Evidence: `artisan_apprentices.py` `skill`, `crafting_engine.py` factorized quality evaluation.)_
- [ ] **R094-L1072-3** · NOT STARTED · ProfessionDefinition includes discipline ID, skill dimensions, action families, subdisciplines, prerequisites, allo…
- [ ] **R094-L1072-4** · NOT STARTED · ProfessionProfile uses sparse entries for actual learned fields: theory, execution, precision, reliability, trouble…
- [ ] **R094-L1072-5** · NOT STARTED · A practitioner can hold several roles with finite time.
- [ ] **R094-L1072-6** · NOT STARTED · Progression is earned through actual study and practice; an institution's rank certificate is an observable claim, …
- [ ] **R094-L1072-7** · NOT STARTED · A mortal can master nonspiritual aspects; high-energy jobs may require a compatible colleague, instrument or facili…
- [ ] **R094-L1072-8** · NOT STARTED · Any new profession can form from demonstrated reusable knowledge, curriculum and recurring work, with historical or…
- [ ] **R094-L1074-1** · NOT STARTED · Suggested display levels: untrained, apprentice, novice, practitioner, expert, master, grandmaster, saint, immortal…
- [ ] **R094-L1074-3** · NOT STARTED · Promotion requirements are domain-specific demonstrations, knowledge breadth, reliable output, complexity and possi…
- [ ] **R094-L1074-4** · NOT STARTED · Skill decay impacts current fluency, not permanent historical contribution.
- [ ] **R094-L1074-5** · NOT STARTED · Narrow specialists may outperform general grandmasters.
- [ ] **R094-L1074-6** · NOT STARTED · Certification renewal, transfer between guilds, examination capacity, apprenticeship sponsorship, professional liab…
- [ ] **R094-L1076-1** · NOT STARTED · CraftDesign/RecipeVersion fields: purpose, source components, inputs by quantity and property, tool/facility requir…
- [ ] **R094-L1076-2** · NOT STARTED · ProductionJob stores reserved lots, assigned people, schedule, work progress, partial work, condition, consumed amo…
- [x] **R094-L1076-3** · SOURCE IMPLEMENTED · Jobs may pause, resume, fail, be inherited, subcontracted or canceled; interrupted work settles completed costs and… _(Evidence: `mandate_sim/economy/profession_contracts.py` `reserved -> in_progress -> settled | refunded | defaulted`, `CHECK(settled_amount+refunded_amount<=escrow_amount)`.)_
- [x] **R094-L1076-4** · SOURCE IMPLEMENTED · Product and blueprint are distinct. _(Evidence: `technique_manifests`/`alchemy_recipe_versions` vs `tracked_artifacts`/`craft_orders`.)_
- [ ] **R094-L1076-5** · NOT STARTED · Do not add a dedicated duplicated crafting engine per field.
- [ ] **R094-L1076-6** · NOT STARTED · Use shared stage contracts, domain-specific rules and meaningful fixtures in future testing only.
- [ ] **R094-L1078-1** · NOT STARTED · Quality vector: purity, consistency, precision, reliability, efficiency, capacity, durability, adaptability, comple…
- [ ] **R094-L1078-2** · NOT STARTED · Display grade is derived from actual measured properties and a versioned rubric; rarity is separate.
- [ ] **R094-L1078-3** · NOT STARTED · Set each dimension from input properties, actual process stages, skill, tool condition, environment and bounded see…
- [ ] **R094-L1078-4** · NOT STARTED · Example quality_d = clamp(weighted_mean(relevant_inputs, execution, environment) - strain_penalty,0,1); some hard g…
- [ ] **R094-L1078-5** · NOT STARTED · Actual hidden flaws require evidence to detect; no automatic perfect inspection.
- [ ] **R094-L1078-6** · NOT STARTED · Decompose costs and material substitutions, retain partial products and salvage only what the process actually prod…
- [ ] **R094-L1078-7** · NOT STARTED · Negative research results are useful evidence without product.
- [ ] **R094-L1078-8** · NOT STARTED · No unlimited productivity or costless automation.

## 095 — Alchemy: fictional material science, medicine products and recipe lineages

Candidate source: `mandate_sim/cultivation/recipe_lineages.py`, `mandate_sim/cultivation/recipe_science.py`, `mandate_sim/cultivation/alchemy.py`, `mandate_sim/cultivation/alchemy_lineages.py`, `mandate_sim/cultivation/pill_furnaces.py`.

Database, scheduler/executor, dependencies and observer: unassessed per unit.

- [ ] **R095-L1082-1** · NOT STARTED · Source unit in section 95
- [ ] **R095-L1082-2** · NOT STARTED · Source unit in section 95
- [ ] **R095-L1082-3** · NOT STARTED · Source unit in section 95
- [ ] **R095-L1082-4** · NOT STARTED · Source unit in section 95
- [ ] **R095-L1082-5** · NOT STARTED · Source unit in section 95
- [ ] **R095-L1082-6** · NOT STARTED · Source unit in section 95
- [ ] **R095-L1082-7** · NOT STARTED · Source unit in section 95
- [ ] **R095-L1082-8** · NOT STARTED · Source unit in section 95
- [ ] **R095-L1084-1** · NOT STARTED · Source unit in section 95
- [ ] **R095-L1084-2** · NOT STARTED · Source unit in section 95
- [ ] **R095-L1084-3** · NOT STARTED · Source unit in section 95
- [ ] **R095-L1084-4** · NOT STARTED · Source unit in section 95
- [ ] **R095-L1084-5** · NOT STARTED · Source unit in section 95
- [ ] **R095-L1084-6** · NOT STARTED · Source unit in section 95
- [ ] **R095-L1084-7** · NOT STARTED · Source unit in section 95
- [ ] **R095-L1086-1** · NOT STARTED · Source unit in section 95
- [ ] **R095-L1086-2** · NOT STARTED · Source unit in section 95
- [ ] **R095-L1086-3** · NOT STARTED · Source unit in section 95
- [ ] **R095-L1086-4** · NOT STARTED · Source unit in section 95
- [ ] **R095-L1086-5** · NOT STARTED · Source unit in section 95
- [ ] **R095-L1086-6** · NOT STARTED · Source unit in section 95
- [ ] **R095-L1086-7** · NOT STARTED · Source unit in section 95
- [ ] **R095-L1086-8** · NOT STARTED · Source unit in section 95
- [ ] **R095-L1086-9** · NOT STARTED · Source unit in section 95
- [ ] **R095-L1086-10** · NOT STARTED · Source unit in section 95
- [ ] **R095-L1088-1** · NOT STARTED · Source unit in section 95
- [ ] **R095-L1088-2** · NOT STARTED · Source unit in section 95
- [ ] **R095-L1088-3** · NOT STARTED · Source unit in section 95
- [ ] **R095-L1088-4** · NOT STARTED · Source unit in section 95
- [ ] **R095-L1088-5** · NOT STARTED · Source unit in section 95
- [ ] **R095-L1088-6** · NOT STARTED · Source unit in section 95
- [ ] **R095-L1088-7** · NOT STARTED · Source unit in section 95
- [ ] **R095-L1088-8** · NOT STARTED · Source unit in section 95
- [ ] **R095-L1088-9** · NOT STARTED · Source unit in section 95
- [ ] **R095-L1088-11** · NOT STARTED · Source unit in section 95

## 096 — Talisman engineering and symbolic inscription science

Candidate source: `mandate_sim/cultivation/talisman_engineering.py`, `mandate_sim/cultivation/talismans.py`, `mandate_sim/cultivation/talisman_schools.py`, `mandate_sim/cultivation/talisman_work.py`.

Database, scheduler/executor, dependencies and observer: unassessed per unit.

- [ ] **R096-L1092-1** · NOT STARTED · Source unit in section 96
- [ ] **R096-L1092-2** · NOT STARTED · Source unit in section 96
- [ ] **R096-L1092-3** · NOT STARTED · Source unit in section 96
- [ ] **R096-L1092-4** · NOT STARTED · Source unit in section 96
- [ ] **R096-L1092-5** · NOT STARTED · Source unit in section 96
- [ ] **R096-L1092-6** · NOT STARTED · Source unit in section 96
- [ ] **R096-L1092-7** · NOT STARTED · Source unit in section 96
- [ ] **R096-L1092-8** · NOT STARTED · Source unit in section 96
- [ ] **R096-L1092-9** · NOT STARTED · Source unit in section 96
- [ ] **R096-L1094-1** · NOT STARTED · Source unit in section 96
- [ ] **R096-L1094-2** · NOT STARTED · Source unit in section 96
- [ ] **R096-L1094-3** · NOT STARTED · Source unit in section 96
- [ ] **R096-L1094-4** · NOT STARTED · Source unit in section 96
- [ ] **R096-L1094-5** · NOT STARTED · Source unit in section 96
- [ ] **R096-L1094-6** · NOT STARTED · Source unit in section 96
- [ ] **R096-L1094-7** · NOT STARTED · Source unit in section 96
- [ ] **R096-L1094-8** · NOT STARTED · Source unit in section 96
- [ ] **R096-L1094-9** · NOT STARTED · Source unit in section 96
- [ ] **R096-L1094-10** · NOT STARTED · Source unit in section 96
- [ ] **R096-L1094-11** · NOT STARTED · Source unit in section 96
- [ ] **R096-L1094-12** · NOT STARTED · Source unit in section 96
- [ ] **R096-L1094-13** · NOT STARTED · Source unit in section 96
- [ ] **R096-L1094-14** · NOT STARTED · Source unit in section 96
- [ ] **R096-L1094-15** · NOT STARTED · Source unit in section 96
- [ ] **R096-L1094-16** · NOT STARTED · Source unit in section 96

## 097 — Formations as supernatural civil engineering

Candidate source: `mandate_sim/cultivation/formations.py`, `mandate_sim/world/geomancy.py`.

Database, scheduler/executor, dependencies and observer: unassessed per unit.

- [ ] **R097-L1098-1** · NOT STARTED · FormationBlueprint is a compiled graph of fictional anchor types, links, components, allowed footprint, source port…
- [ ] **R097-L1098-2** · NOT STARTED · FormationInstance references actual site or carrier, installed anchors, owner, access, power budget, link condition…
- [x] **R097-L1098-3** · SOURCE IMPLEMENTED · Stages: surveyed, designed, permitted, funded, constructed, calibrated, active, degraded, offline, decommissioned o… — Evidence: `mandate_sim/cultivation/formation_arrays.py` (`formation_instances.stage` CHECK constraint and `STAGES` progression).
- [ ] **R097-L1098-4** · NOT STARTED · Work requires actual infrastructure, workers, space and inputs.
- [ ] **R097-L1098-5** · NOT STARTED · Use region/patch graphs rather than expensive detailed geometry; a valid formation effect is computed from allowed …
- [x] **R097-L1098-6** · SOURCE IMPLEMENTED · Anchor identities/ownership and replacement events persist. — Evidence: `mandate_sim/cultivation/formation_arrays.py` (`formation_anchors`) retains replaced anchors with `status='replaced'` and `replaced_year` when new cores are installed.
- [x] **R097-L1098-7** · SOURCE IMPLEMENTED · Nested formations are DAG dependencies or explicit bounded feedback with declared budget; reject cycles that duplic… — Evidence: `mandate_sim/cultivation/formation_arrays.py` enforces `parent_instance<>id` CHECK constraint and transitive `would_create_cycle()` guard.
- [ ] **R097-L1098-8** · NOT STARTED · Formation arrays, flags, plates and cores are actual components; portable designs have limited footprint and availa…
- [ ] **R097-L1098-9** · NOT STARTED · Internal anatomy lattice uses the same operator family but different host constraints.
- [ ] **R097-L1100-1** · NOT STARTED · For each operational interval determine available inputs, allocate between links and consumers with capacity and lo…
- [ ] **R097-L1100-2** · NOT STARTED · Input allocation respects other competing tasks and network rights.
- [ ] **R097-L1100-3** · NOT STARTED · ServiceAllocation handles requests for cultivation slots, research measurements, travel, preservation or other lawf…
- [ ] **R097-L1100-4** · NOT STARTED · A powerful formation cannot give unlimited full benefit to every member.
- [ ] **R097-L1100-5** · NOT STARTED · Overlapping formations combine only via known stacking and resonance rules.
- [ ] **R097-L1100-6** · NOT STARTED · An environmental regime shift may cause instability, derating, shutdown or research opportunity; record which downs…
- [ ] **R097-L1100-7** · NOT STARTED · Faults can be visible, latent, localized or cascading through actual dependency links, bounded by event caps.
- [ ] **R097-L1100-8** · NOT STARTED · Inspectors have incomplete observations; repair identifies actual faulty components and consumes work/materials.
- [ ] **R097-L1100-9** · NOT STARTED · Automatic operation requires finite power and actual supported control conditions; unattended systems age and fail.
- [ ] **R097-L1100-10** · NOT STARTED · A formation spirit arises only under optional awakening law, uses limited authority, and does not know the entire w…
- [ ] **R097-L1102-1** · NOT STARTED · Families: field collection, purification, storage, agriculture, preservation, measurement, spiritual recovery, comm…
- [ ] **R097-L1102-2** · NOT STARTED · Time-modifying formations use rational elapsed accounting and capped rates, no retroactive actions.
- [ ] **R097-L1102-3** · NOT STARTED · Transport systems require valid registered endpoints, known access, capacity, travel accounting and lawful costs; n…
- [ ] **R097-L1102-4** · NOT STARTED · A city can depend on an ancient array whose operating knowledge is lost; operation may continue with surviving powe…
- [ ] **R097-L1102-5** · NOT STARTED · New research can produce alternative topologies, compact designs, affordable service, compatibility standards and r…
- [ ] **R097-L1102-6** · NOT STARTED · Geomancers survey sites; architects construct; refiners produce components; talisman specialists develop controller…
- [ ] **R097-L1102-7** · NOT STARTED · A large spiritual grid is a network of actual installations and agreements, not a universal region bonus.
- [ ] **R097-L1102-8** · NOT STARTED · Observer: layout graph, supply/demand, active effects, owners, age, component condition, service queue, disruptions…

## 098 — Artifact refinement, material engineering and living treasures

Candidate source: `mandate_sim/cultivation/artifacts.py`.

Database, scheduler/executor, dependencies and observer: unassessed per unit.

- [x] **R098-L1106-1** · SOURCE IMPLEMENTED · Artifacts are durable, individually identifiable objects; templates and instance state remain separate. _(Evidence: `mandate_sim/economy/artifact_lifecycle.py` `tracked_artifacts`, `mandate_sim/economy/artifact_refinement.py`.)_
- [ ] **R098-L1106-2** · NOT STARTED · ArtifactBlueprint is a versioned component graph: vessel/structure, material properties, component slots, effect an…
- [x] **R098-L1106-3** · SOURCE IMPLEMENTED · Use only fictional abstract effects; no real-world weapon designs or construction details. _(Evidence: abstract `grade`/`integrity`/`attunement` in `artifact_lifecycle.py` & `artifact_refinement.py`.)_
- [ ] **R098-L1106-4** · NOT STARTED · Artifact categories include cultivation instruments, spiritual sensors, preservation vessels, record holders, stora…
- [ ] **R098-L1106-5** · NOT STARTED · Each type has mechanical purpose and limitations.
- [x] **R098-L1106-6** · SOURCE IMPLEMENTED · Material science evaluates symbolic properties, not real chemical or metallurgical recipes. _(Evidence: `recipe_science.py` `REAGENTS`/`BINDERS` abstract elemental properties.)_
- [ ] **R098-L1106-7** · NOT STARTED · A higher material grade is not universally superior; some delicate components require specific compatibility or low…
- [ ] **R098-L1106-8** · NOT STARTED · A rare material may support only one necessary property.
- [ ] **R098-L1108-1** · NOT STARTED · ArtifactInstance stores actual component lots, current blueprint/version, provenance, maker, owners, custodian, use…
- [ ] **R098-L1108-2** · NOT STARTED · Ownership, possession and binding are different; transfer does not grant knowledge or automatically sever a bond.
- [ ] **R098-L1108-3** · NOT STARTED · Installation/removal consumes actual components, changes capacities, settles stored energy and records event.
- [x] **R098-L1108-4** · SOURCE IMPLEMENTED · Repairs preserve identity according to declared policy; fusion or complete replacement creates a descendant identit… — Evidence: `mandate_sim/economy/artifact_maintenance.py` (`artifact_maintenance_logs`) records `repair`/`reinforce`/`rebind` preserving `tracked_artifacts.id` and `recycle` for material-preserving retirement.
- [ ] **R098-L1108-5** · NOT STARTED · Salvage returns bounded actual material/byproduct, not full input plus retained artifact.
- [ ] **R098-L1108-6** · NOT STARTED · Growth-type treasure can gain new lawful properties through actual nourishment, maintenance, repeated exposure or r…
- [ ] **R098-L1108-7** · NOT STARTED · Never grant upgrades from age alone.
- [ ] **R098-L1108-8** · NOT STARTED · Reforging may sacrifice current function or require new skills.
- [ ] **R098-L1108-9** · NOT STARTED · AppraisalEvidence measures known properties with uncertainty; a famous signature can be counterfeited as an in-worl…
- [ ] **R098-L1108-10** · NOT STARTED · Unique treasures require actual uniqueness scope and origin.
- [ ] **R098-L1108-11** · NOT STARTED · If destroyed, their historical records persist and a replica remains a different object.
- [ ] **R098-L1110-1** · NOT STARTED · Life-bound artifacts link specified capabilities/conditions between vessel and willing compatible owner; linked res…
- [ ] **R098-L1110-2** · NOT STARTED · Loss of one affects the other only via defined law.
- [ ] **R098-L1110-3** · NOT STARTED · A spirit awakening creates a distinct agent from real conditions, with memory restricted to its stored impressions …
- [ ] **R098-L1110-4** · NOT STARTED · A spirit can learn, disagree, accept contracts, seek maintenance or develop a vessel-compatible path.
- [ ] **R098-L1110-5** · NOT STARTED · Its identity survives lawful transfer or terminates under actual lifecycle rules.
- [ ] **R098-L1110-6** · NOT STARTED · Ordinary artifacts cannot be assumed conscious.
- [ ] **R098-L1110-7** · NOT STARTED · A repair may restore vessel without recreating a deceased spirit; spirit reincarnation requires separate configured…
- [ ] **R098-L1110-8** · NOT STARTED · Treasure tribulation and independent artifact cultivation optional.
- [ ] **R098-L1110-9** · NOT STARTED · Natural treasure growth follows ecology and source rules, then refinement may alter it.
- [ ] **R098-L1110-10** · NOT STARTED · Researchers invent components, new compatible materials, more reliable bindings, repair methods, specialized tools …
- [ ] **R098-L1110-11** · PARTIALLY IMPLEMENTED · Observer: item timeline, component provenance, current capacity, ownership versus binding, design ancestry, conditi… — Evidence: `artifact_maintenance.py` (`artifact-maintenance` query) + `reports.py` (`artifact_maintenance_logs` dataset) expose item maintenance timeline and condition history.

## 099 — Spiritual agriculture, botany, husbandry and resource stewardship

Candidate source: `mandate_sim/economy/spirit_terraces.py`, `mandate_sim/economy/spirit_agriculture.py`, `mandate_sim/economy/herb_gardens.py`, `mandate_sim/cultivation/herbalism.py`.

Database, scheduler/executor, dependencies and observer: unassessed per unit.

- [ ] **R099-L1114-1** · NOT STARTED · Source unit in section 99
- [ ] **R099-L1114-2** · NOT STARTED · Source unit in section 99
- [ ] **R099-L1114-3** · NOT STARTED · Source unit in section 99
- [ ] **R099-L1114-4** · NOT STARTED · Source unit in section 99
- [ ] **R099-L1114-5** · NOT STARTED · Source unit in section 99
- [ ] **R099-L1114-6** · NOT STARTED · Source unit in section 99
- [ ] **R099-L1114-7** · NOT STARTED · Source unit in section 99
- [ ] **R099-L1114-8** · NOT STARTED · Source unit in section 99
- [ ] **R099-L1114-9** · NOT STARTED · Source unit in section 99
- [ ] **R099-L1114-10** · NOT STARTED · Source unit in section 99
- [ ] **R099-L1116-1** · NOT STARTED · Source unit in section 99
- [ ] **R099-L1116-2** · NOT STARTED · Source unit in section 99
- [ ] **R099-L1116-3** · NOT STARTED · Source unit in section 99
- [ ] **R099-L1116-4** · NOT STARTED · Source unit in section 99
- [ ] **R099-L1116-5** · NOT STARTED · Source unit in section 99
- [ ] **R099-L1116-6** · NOT STARTED · Source unit in section 99
- [ ] **R099-L1116-7** · NOT STARTED · Source unit in section 99
- [ ] **R099-L1116-8** · NOT STARTED · Source unit in section 99
- [ ] **R099-L1116-9** · NOT STARTED · Source unit in section 99
- [ ] **R099-L1116-10** · NOT STARTED · Source unit in section 99

## 100 — Beast husbandry, symbiosis and nonhuman cultivation professions

Candidate source: `mandate_sim/cultivation/husbandry_contracts.py`, `mandate_sim/cultivation/husbandry.py`, `mandate_sim/cultivation/beast_bonds.py`, `mandate_sim/cultivation/beast_disciplines.py`, `mandate_sim/cultivation/symbiosis.py`.

Database, scheduler/executor, dependencies and observer: unassessed per unit.

- [ ] **R100-L1120-1** · NOT STARTED · Source unit in section 100
- [ ] **R100-L1120-2** · NOT STARTED · Source unit in section 100
- [ ] **R100-L1120-3** · NOT STARTED · Source unit in section 100
- [ ] **R100-L1120-4** · NOT STARTED · Source unit in section 100
- [ ] **R100-L1120-5** · NOT STARTED · Source unit in section 100
- [ ] **R100-L1120-6** · NOT STARTED · Source unit in section 100
- [ ] **R100-L1120-7** · NOT STARTED · Source unit in section 100
- [ ] **R100-L1120-8** · NOT STARTED · Source unit in section 100
- [ ] **R100-L1120-9** · NOT STARTED · Source unit in section 100
- [ ] **R100-L1122-1** · NOT STARTED · Source unit in section 100
- [ ] **R100-L1122-2** · NOT STARTED · Source unit in section 100
- [ ] **R100-L1122-3** · NOT STARTED · Source unit in section 100
- [ ] **R100-L1122-4** · NOT STARTED · Source unit in section 100
- [ ] **R100-L1122-5** · NOT STARTED · Source unit in section 100
- [ ] **R100-L1122-6** · NOT STARTED · Source unit in section 100
- [ ] **R100-L1122-7** · NOT STARTED · Source unit in section 100
- [ ] **R100-L1122-8** · NOT STARTED · Source unit in section 100
- [ ] **R100-L1122-9** · NOT STARTED · Source unit in section 100
- [ ] **R100-L1122-10** · NOT STARTED · Source unit in section 100
- [ ] **R100-L1122-11** · NOT STARTED · Source unit in section 100
- [ ] **R100-L1122-12** · NOT STARTED · Source unit in section 100

## 101 — Spiritual medicine, condition research and care institutions

Candidate source: `mandate_sim/cultivation/clinical_triage.py`, `mandate_sim/cultivation/medicine_research.py`, `mandate_sim/cultivation/sect_infirmaries.py`, `mandate_sim/economy/clinic_operations.py`, `mandate_sim/population/spiritual_care.py`, `mandate_sim/population/health.py`.

Database, scheduler/executor, dependencies and observer: unassessed per unit.

- [ ] **R101-L1126-1** · PARTIALLY IMPLEMENTED · Source unit in section 101 · condition_registry, spiritual_cases, spiritual_care.assess and book, care-cases
- [ ] **R101-L1126-2** · PARTIALLY IMPLEMENTED · Source unit in section 101 · condition_registry, spiritual_cases, spiritual_care.assess and book, care-cases
- [ ] **R101-L1126-3** · PARTIALLY IMPLEMENTED · Source unit in section 101 · condition_registry, spiritual_cases, spiritual_care.assess and book, care-cases
- [ ] **R101-L1126-4** · PARTIALLY IMPLEMENTED · Source unit in section 101 · condition_registry, spiritual_cases, spiritual_care.assess and book, care-cases
- [ ] **R101-L1126-5** · PARTIALLY IMPLEMENTED · Source unit in section 101 · condition_registry, spiritual_cases, spiritual_care.assess and book, care-cases
- [ ] **R101-L1126-6** · PARTIALLY IMPLEMENTED · Source unit in section 101 · condition_registry, spiritual_cases, spiritual_care.assess and book, care-cases
- [ ] **R101-L1126-7** · PARTIALLY IMPLEMENTED · Source unit in section 101 · condition_registry, spiritual_cases, spiritual_care.assess and book, care-cases
- [ ] **R101-L1126-8** · PARTIALLY IMPLEMENTED · Source unit in section 101 · condition_registry, spiritual_cases, spiritual_care.assess and book, care-cases
- [ ] **R101-L1126-9** · PARTIALLY IMPLEMENTED · Source unit in section 101 · condition_registry, spiritual_cases, spiritual_care.assess and book, care-cases
- [ ] **R101-L1128-1** · PARTIALLY IMPLEMENTED · Source unit in section 101 · spiritual_appointments, clinic_admissions, spiritual_care.resolve and study, applied-studies
- [ ] **R101-L1128-2** · PARTIALLY IMPLEMENTED · Source unit in section 101 · spiritual_appointments, clinic_admissions, spiritual_care.resolve and study, applied-studies
- [ ] **R101-L1128-3** · PARTIALLY IMPLEMENTED · Source unit in section 101 · spiritual_appointments, clinic_admissions, spiritual_care.resolve and study, applied-studies
- [ ] **R101-L1128-4** · PARTIALLY IMPLEMENTED · Source unit in section 101 · spiritual_appointments, clinic_admissions, spiritual_care.resolve and study, applied-studies
- [ ] **R101-L1128-5** · PARTIALLY IMPLEMENTED · Source unit in section 101 · spiritual_appointments, clinic_admissions, spiritual_care.resolve and study, applied-studies
- [ ] **R101-L1128-6** · PARTIALLY IMPLEMENTED · Source unit in section 101 · spiritual_appointments, clinic_admissions, spiritual_care.resolve and study, applied-studies
- [ ] **R101-L1128-7** · PARTIALLY IMPLEMENTED · Source unit in section 101 · spiritual_appointments, clinic_admissions, spiritual_care.resolve and study, applied-studies
- [ ] **R101-L1128-8** · PARTIALLY IMPLEMENTED · Source unit in section 101 · spiritual_appointments, clinic_admissions, spiritual_care.resolve and study, applied-studies
- [ ] **R101-L1128-9** · PARTIALLY IMPLEMENTED · Source unit in section 101 · spiritual_appointments, clinic_admissions, spiritual_care.resolve and study, applied-studies
- [ ] **R101-L1128-10** · PARTIALLY IMPLEMENTED · Source unit in section 101 · spiritual_appointments, clinic_admissions, spiritual_care.resolve and study, applied-studies
- [ ] **R101-L1128-11** · PARTIALLY IMPLEMENTED · Source unit in section 101 · spiritual_appointments, clinic_admissions, spiritual_care.resolve and study, applied-studies
- [ ] **R101-L1128-12** · PARTIALLY IMPLEMENTED · Source unit in section 101 · spiritual_appointments, clinic_admissions, spiritual_care.resolve and study, applied-studies

## 102 — Inscription, languages, translation, calligraphy and scripture engineering

Candidate source: `mandate_sim/institutions/written_languages.py`, `mandate_sim/institutions/calligraphy.py`.

Database, scheduler/executor, dependencies and observer: unassessed per unit.

- [ ] **R102-L1132-1** · NOT STARTED · Use shared knowledge graph and inscription compiler.
- [ ] **R102-L1132-2** · NOT STARTED · NotationSystem represents symbolic vocabulary, grammar/typed operators, reading conventions, script, language, pred…
- [ ] **R102-L1132-3** · NOT STARTED · TranslationMapping stores source and target symbol/meaning, confidence, evidence, translator, date and disputed alt…
- [ ] **R102-L1132-4** · NOT STARTED · A technically correct translation can preserve meaning while changing notation, and a literal translation can be me…
- [ ] **R102-L1132-5** · NOT STARTED · TranslationJob reserves manuscript access, language skill, dictionaries, time and collaborators; yields actual tran…
- [ ] **R102-L1132-6** · NOT STARTED · Unknown words remain unknown.
- [ ] **R102-L1132-7** · NOT STARTED · An independent reconstruction may compile a new lawful variant; attribution and access evidence preserve causal his…
- [ ] **R102-L1132-8** · NOT STARTED · Translation may need ancient references, surviving speakers, archaeological evidence or actual fictional semantic i…
- [ ] **R102-L1132-9** · NOT STARTED · Never supply missing chapters from observer truth.
- [ ] **R102-L1132-10** · NOT STARTED · Cross-cultural standards can increase transmission without erasing old versions.
- [ ] **R102-L1134-1** · NOT STARTED · A scripture compiler assembles known chapters, exercises, prerequisite sequences, annotations, supporting methods a…
- [ ] **R102-L1134-2** · NOT STARTED · A calligrapher/inscription master can improve clarity, preservation, symbolic compatibility or teaching utility.
- [ ] **R102-L1134-3** · NOT STARTED · Physical media have condition, quality and copying constraints.
- [ ] **R102-L1134-4** · NOT STARTED · Ordinary calligraphy, art and language are valuable without supernatural effects.
- [ ] **R102-L1134-5** · NOT STARTED · Special impression-bearing work only has power when registered law supports actual storage and limited observation.
- [ ] **R102-L1134-6** · NOT STARTED · Professional specialties: editor, translator, copyist, manuscript conservator, inscription theorist, teacher, archi…
- [ ] **R102-L1134-7** · NOT STARTED · Include publishing contracts, editions, errata, restricted sections, archives, finite reproduction cost, lending, m…
- [ ] **R102-L1134-8** · NOT STARTED · A school may standardize a script and accidentally make older records inaccessible to later generations.
- [ ] **R102-L1134-9** · NOT STARTED · Observer: translation lineage, known scripts, chapter maps, confidence, authors/contributors, available copies, phy…

## 103 — Divination, geomancy, astronomy and fictional instruments

Candidate source: `mandate_sim/world/astronomy.py`, `mandate_sim/world/geomancy.py`.

Database, scheduler/executor, dependencies and observer: unassessed per unit.

- [ ] **R103-L1138-1** · NOT STARTED · These are information professions, not free access to the world database.
- [x] **R103-L1138-2** · SOURCE IMPLEMENTED · Registered instruments carry allowed signal type, local scope, precision, calibration, condition, and bounded observation uncertainty. _(Evidence: `mandate_sim/world/instrument_registry.py` `observatory_instruments` and `instrument_observations`.)_
- [ ] **R103-L1138-3** · NOT STARTED · Examples: fictional root assessor, field meter, manuscript resonance reader, celestial clock, spiritual condition r…
- [x] **R103-L1138-4** · SOURCE IMPLEMENTED · Instruments observe only their own settlement through recorded calendar, climate, or geomantic references, retaining bounded uncertainty and failed/noisy outcomes. _(Evidence: `mandate_sim/world/instrument_registry.py` `_reference()`/`_observe()`.)_
- [x] **R103-L1138-5** · SOURCE IMPLEMENTED · An operator can misread, equipment can drift, and measurement can fail. _(Evidence: `mandate_sim/world/instrument_registry.py` `status='drifting'|'broken'`, `mandate_sim/world/forecast_calibration.py` Brier error.)_
- [x] **R103-L1138-6** · SOURCE IMPLEMENTED · Calibration and readings use recorded observatory, climate, and geomantic records rather than observer inspection. _(Evidence: `mandate_sim/world/instrument_registry.py` `_reference()`.)_
- [ ] **R103-L1138-7** · NOT STARTED · SurveyRecord maps observed region field, known sites, transport links and uncertainty; maps can age or contradict e…
- [ ] **R103-L1138-8** · NOT STARTED · Geomancers assess ley-network capacity, formation suitability, environmental stability and restoration opportunitie…
- [ ] **R103-L1138-9** · NOT STARTED · Astronomy derives calendar and celestial cycles from configured world model, with observation and forecasting; pred…
- [ ] **R103-L1138-10** · NOT STARTED · No future RNG access.
- [ ] **R103-L1138-11** · NOT STARTED · A celestial window may be scheduled by deterministic rule yet still unknown to an NPC lacking the theory.
- [ ] **R103-L1140-1** · NOT STARTED · Divination uses only explicitly enabled fictional information channels (e.g. bounded karma or resonance signal) and…
- [ ] **R103-L1140-2** · NOT STARTED · No precise hidden whereabouts, evasion or real tracking procedures.
- [ ] **R103-L1140-3** · NOT STARTED · Cost, scope, allowed questions, reliability and expiry are data-defined.
- [ ] **R103-L1140-4** · NOT STARTED · Compare forecasts against later observed outcomes to calibrate actual skill, not narrative success.
- [ ] **R103-L1140-5** · NOT STARTED · Appraisal evaluates actual observed material/artefact characteristics and known classifications, not universal pric…
- [ ] **R103-L1140-6** · NOT STARTED · A disputed expert assessment can motivate research, market repricing or further inspection.
- [ ] **R103-L1140-7** · NOT STARTED · Professional specialties include mapmaker, field scientist, astronomer, instrument refiner, statistician, historian…
- [ ] **R103-L1140-8** · NOT STARTED · Cross-profession opportunities: more efficient field surveys, better cultivation estimates, quality control, ecolog…
- [ ] **R103-L1140-9** · NOT STARTED · Observer: observation history, scope and uncertainty, instrument condition, measurement quality, known maps, foreca…

## 104 — Puppets, constructs, automation and artificial spiritual life

Candidate source: `mandate_sim/cultivation/puppets.py`, `mandate_sim/economy/construct_components.py`.

Database, scheduler/executor, dependencies and observer: unassessed per unit.

- [ ] **R104-L1144-1** · NOT STARTED · A ConstructBlueprint uses existing artifact/compiler framework with allowed task roles, structure, control interfac…
- [x] **R104-L1144-2** · SOURCE IMPLEMENTED · A ConstructInstance is an actual object/entity with unique ID when significant, owner/custodian, controller, charge… _(Evidence: `mandate_sim/cultivation/construct_engineering.py` `engineered_constructs` + `construct_maintenance_logs`.)_
- [ ] **R104-L1144-3** · NOT STARTED · Examples: fictional library assistant, field survey device, transport helper, workshop assistant, cultivation facil…
- [x] **R104-L1144-4** · SOURCE IMPLEMENTED · No real-world robotics weaponization, combat optimization or surveillance instructions. _(Evidence: civic roles `'hauling'|'guarding'|'archive_watch'|'sluice_tending'` in `construct_engineering.py`.)_
- [x] **R104-L1144-5** · SOURCE IMPLEMENTED · Automation executes only registered bounded simulation actions, with allocated labor/time and energy, not arbitrary… _(Evidence: `mandate_sim/cultivation/puppets.py` `puppet_assignments` and `_assign()`.)_
- [x] **R104-L1144-6** · SOURCE IMPLEMENTED · It can fail, wait, need maintenance or be reassigned. _(Evidence: `engineered_constructs.status` `'active'|'dormant'|'damaged'|'retired'` + `construct_maintenance_logs`.)_
- [x] **R104-L1144-7** · SOURCE IMPLEMENTED · A construct cannot access information outside its sensor/permission context. _(Evidence: `puppet_controllers.sensor_scope`, blueprint-version scopes, and `_assign()`.)_
- [ ] **R104-L1144-8** · PARTIALLY IMPLEMENTED · Multiple units sharing a controller compete for finite command bandwidth and facility throughput. _(Controller bandwidth is implemented in `puppet_controllers`; facility-throughput reconciliation remains open.)_
- [ ] **R104-L1144-9** · NOT STARTED · Reusable production templates can reduce costs only through actual standardization, specialization and input availa…
- [ ] **R104-L1146-1** · NOT STARTED · Separate ordinary programmed device from bounded adaptive construct, spirit-guided vessel and independent conscious…
- [ ] **R104-L1146-2** · NOT STARTED · The last requires actual optional awakening law, origin event, distinct mind and lifecycle rights; it cannot be a m…
- [x] **R104-L1146-3** · SOURCE IMPLEMENTED · A construct can inherit limited deposited knowledge, not all creator memories. _(Evidence: `puppet_knowledge_deposits` and `_deposit_routine()`.)_
- [ ] **R104-L1146-4** · NOT STARTED · Independent agents use the same scoped perception and decision rules as other persons.
- [ ] **R104-L1146-5** · PARTIALLY IMPLEMENTED · Maintenance supply disruption may reduce automation and change employment. _(Finite maintenance and controller shortages reduce operation; employment consequences remain open.)_
- [ ] **R104-L1146-6** · PARTIALLY IMPLEMENTED · Repair, retirement, recycling and upgrades settle components and stored charge. _(Repair, recharge, retirement and recycling are ledgered; upgrades remain open.)_
- [x] **R104-L1146-7** · SOURCE IMPLEMENTED · A legacy workshop might continue its registered tasks after its creator dies while actual materials and permissions… _(Evidence: dated owner-to-local-organization custody transfer and organization-owned controllers.)_
- [ ] **R104-L1146-8** · NOT STARTED · Research focuses on reliability, repairability, service roles, energy efficiency, interfaces and cooperative workfl…
- [ ] **R104-L1146-9** · PARTIALLY IMPLEMENTED · Observer: blueprints, installed functions, active assignments, resource use, downtime, service capacity, actual age… _(Assignments and controllers are inspectable; a complete component/resource and downtime view remains open.)_

## 105 — Spiritual cuisine, beverages, textile arts, music and other ordinary professions

Candidate source: `mandate_sim/economy/ordinary_goods.py`, `mandate_sim/society/festival_arts.py`.

Database, scheduler/executor, dependencies and observer: unassessed per unit.

- [x] **R105-L1150-1** · SOURCE IMPLEMENTED · Cuisine, beverage, textile and music recipes produce finite, dated works through actual qualified makers, with bounded optional effects and persistent maker proficiency. _(Evidence: `spiritual_arts.py` `spiritual_art_recipes`, `spiritual_art_works`, `spiritual_art_professions`.)_
- [x] **R105-L1150-2** · SOURCE IMPLEMENTED · Fictional recipe inputs deduct food reserves or local craft stock, preserve per-work input provenance, and retain bounded household, hospitality, festival and retreat demand. _(Evidence: `spiritual_art_recipe_inputs`, `spiritual_art_input_draws`, `spiritual_art_demand`.)_
- [ ] **R105-L1150-3** · NOT STARTED · Ordinary food supports nutrition; rare fantasy dishes may contain bounded spiritual effects only via registered rec…
- [ ] **R105-L1150-4** · NOT STARTED · No real chemical, medical or alcohol production procedures.
- [x] **R105-L1150-5** · SOURCE IMPLEMENTED · Dated works expire, consumption records the actual occasion and effects, and design-bearing cuisine/music/textiles retain local cultural lineage and audience history. _(Evidence: `spiritual_art_uses`, `spiritual_art_cultural_works`.)_
- [ ] **R105-L1150-6** · NOT STARTED · Spiritual tailor/weaver designs clothing, materials, fit/quality, culture, durability, actual optional inscriptions…
- [ ] **R105-L1150-7** · NOT STARTED · Shipbuilder and transport artisan use abstract blueprints, capacity, route permissions, material lots, upkeep and s…
- [ ] **R105-L1150-8** · NOT STARTED · Furniture, housing, workshop tools and mundane craftsmanship are economically important.
- [ ] **R105-L1150-9** · NOT STARTED · A mortal artisan may be historically famous through work even without Qi.
- [x] **R105-L1152-1** · SOURCE IMPLEMENTED · Cultural works have creator, medium, source linkage, dated provenance, quality, parent identity, status and audience history across authored and spiritual-art records. _(Evidence: `creative_works.py` `cultural_works`; `spiritual_arts.py` `spiritual_art_cultural_works`.)_
- [ ] **R105-L1152-2** · NOT STARTED · An artist can be a patronized professional or hobbyist; exhibitions, performances, commissions, schools, apprentice…
- [ ] **R105-L1152-3** · NOT STARTED · Optional Dao-impression artworks carry limited compatible information or field effects; study requires perception, …
- [ ] **R105-L1152-4** · NOT STARTED · A famous work may be copied, lost, restored, disputed or reinterpreted; replicas get new object identity.
- [ ] **R105-L1152-5** · NOT STARTED · Personal works can become identity anchors for ancient cultivators.
- [ ] **R105-L1152-6** · NOT STARTED · Design style and aesthetics are cultural data that may influence demand or reputation but not hidden stats by thems…
- [ ] **R105-L1152-7** · NOT STARTED · Add ordinary professions in data: carpenter, mason, librarian, scribe, accountant, clerk, teacher, cook, tailor, co…
- [ ] **R105-L1152-8** · NOT STARTED · Each needs a real job/service output, not name-only list.
- [x] **R105-L1152-9** · SOURCE IMPLEMENTED · Site art inspection exposes finite stock, material sources and cultural lineage; person inspection exposes actual spiritual-art occupations and completed works. _(Evidence: `spiritual_arts.inspect`, `inspect_professions`, `mandate.py` observer queries.)_

## 106 — Spatial engineering, architecture, logistics and service infrastructure

Candidate source: `mandate_sim/economy/facility_operations.py`, `mandate_sim/economy/warehouses.py`.

Database, scheduler/executor, dependencies and observer: unassessed per unit.

- [ ] **R106-L1156-1** · NOT STARTED · Facility extends site/building with design version, property/access rights, physical capacity, service types, staff…
- [ ] **R106-L1156-2** · NOT STARTED · Specialized facilities: workshops, clinics, libraries, archives, schools, seclusion halls, spiritual farms, transpo…
- [ ] **R106-L1156-3** · NOT STARTED · A facility offers services through real slots, hours and supply.
- [ ] **R106-L1156-4** · NOT STARTED · Reservation policy handles deadlines, queues, membership rights, priority, wait fairness, no-show and cancellation.
- [ ] **R106-L1156-5** · NOT STARTED · A sect may possess excellent scriptures but insufficient teaching rooms or instructors.
- [ ] **R106-L1156-6** · NOT STARTED · Construction can be staged over generations; abandoned projects retain actual partial structures and material.
- [ ] **R106-L1156-7** · NOT STARTED · Repair, expansion, reuse and demolition conserve site/property and material state.
- [ ] **R106-L1156-8** · NOT STARTED · Infrastructure lifetimes, weather, labor shortage and lost design knowledge influence operations.
- [ ] **R106-L1158-1** · NOT STARTED · Spatial architects and domain specialists apply permitted fictional boundaries/anchor rules to storage, pocket doma…
- [x] **R106-L1158-2** · SOURCE IMPLEMENTED · Spatial relay nodes retain bounded capacity, annual capacity use, field-supported upkeep, stability, endpoint permissions and transfer dispositions. _(Evidence: `spatial_logistics.py` `spatial_nodes`, `spatial_node_operations`, `spatial_route_permissions`, `spatial_transfer_dispositions`.)_
- [ ] **R106-L1158-3** · NOT STARTED · A storage device is not automatically a habitable world.
- [ ] **R106-L1158-4** · NOT STARTED · Nested containers cannot cycle; no duplicate custody, stored energy or inhabitants.
- [ ] **R106-L1158-5** · NOT STARTED · A domain's residents depend on actual supplies and access; collapse triggers valid disposition under law, not delet…
- [x] **R106-L1158-6** · SOURCE IMPLEMENTED · Relay transport applies recorded route permission, endpoint capacity, annual upkeep, field support, destination fee and dated transfer result before cargo arrives. _(Evidence: `spatial_logistics.maintain_and_transfer`.)_
- [x] **R106-L1158-7** · SOURCE IMPLEMENTED · Food is deducted before a permitted relay attempt, returned only if the receiving endpoint cannot pay, and every actual loss/delivery has a dated disposition. _(Evidence: `spatial_transfers`, `spatial_transfer_dispositions`.)_
- [ ] **R106-L1158-8** · NOT STARTED · Courier services carry actual messages and permitted goods, delayed by actual travel.
- [ ] **R106-L1158-9** · NOT STARTED · Spatial expansion consumes real lawful resources, and time differences respect world scheduler.
- [ ] **R106-L1158-10** · NOT STARTED · Research may improve service capacity, reduce loss, lower upkeep, provide accessible housing or repair old infrastr…
- [x] **R106-L1158-11** · SOURCE IMPLEMENTED · Observer routes expose spatial nodes, transfer outcomes/dispositions, recorded permissions and annual capacity/upkeep operation. _(Evidence: `spatial_logistics.inspect*`, `mandate.py` `spatial-*` queries.)_

## 107 — Cross-profession invention, standards and production networks

Candidate source: `mandate_sim/economy/craft_comparisons.py`, `mandate_sim/economy/craft_rediscovery.py`.

Database, scheduler/executor, dependencies and observer: unassessed per unit.

- [ ] **R107-L1162-1** · NOT STARTED · Use one shared ResearchProject with interdisciplinary contributions: each contributor brings actual known component…
- [ ] **R107-L1162-2** · NOT STARTED · Integrate via typed compatibility ports and registered law.
- [ ] **R107-L1162-3** · NOT STARTED · A new device, technique, recipe, service or profession arises only when a validated design and actual usable workfl…
- [ ] **R107-L1162-4** · NOT STARTED · DependencyGraph connects knowledge, materials, tools, skills, facilities, energy sources, transport, rights and use…
- [ ] **R107-L1162-5** · NOT STARTED · The dependency graph is not necessarily acyclic for operational flows; reject circular prerequisites without a reac…
- [ ] **R107-L1162-6** · NOT STARTED · New supply chain discovered through actual production, adoption, cost and demand.
- [ ] **R107-L1162-7** · NOT STARTED · Enable substitutes, repair, outsourcing, inventory buffers, research consortia and standards negotiation.
- [ ] **R107-L1162-8** · NOT STARTED · Intellectual property is culturally/legal defined: authorship is historical truth, publication/access is a separate…
- [ ] **R107-L1162-9** · NOT STARTED · No global copyright law assumed in fictional setting.
- [ ] **R107-L1162-10** · NOT STARTED · Use existing organization, ledger and knowledge models rather than a second industrial simulator.
- [ ] **R107-L1164-1** · NOT STARTED · Combination / Potential original fictional output / Actual limiting dependency
- [ ] **R107-L1166-1** · NOT STARTED · Alchemy + agriculture + ecology / Resilient low-Qi spiritual products / Viable plant strain, known recipe, field ca…
- [ ] **R107-L1167-1** · NOT STARTED · Formation + refining + inscription / Regulated cultivation service facility / Components, energy, controllers, repa…
- [ ] **R107-L1168-1** · NOT STARTED · Spiritual care + architecture / Long-duration recovery center / Staff, compatible care knowledge, supplies, service…
- [ ] **R107-L1169-1** · NOT STARTED · Linguistics + archaeology + Dao theory / Reconstructed extinct curriculum / Surviving chapters, translation evidenc…
- [ ] **R107-L1170-1** · NOT STARTED · Material research + artifact refinement / Durable, affordable preservation instrument / Compatible material propert…
- [ ] **R107-L1171-1** · NOT STARTED · Astronomy + geomancy + farming / Calendar-based cultivation agriculture / Known signals, forecast access, seasons, …
- [ ] **R107-L1172-1** · NOT STARTED · Art + spiritual law + education / Impression-bearing instructional artwork / Artist, law compatibility, limited enc…
- [x] **R107-L1173-1** · SOURCE IMPLEMENTED · Accounting + logistics + formation networks / Reliable distributed resource service / Actual stocks, transport capa… — Evidence: Integrated across `production_networks.py` (`supply_chain_contracts`), `spatial_freight.py` (`spatial_corridors`), and `formation_arrays.py` (`formation_instances`) feeding `failure_propagation.py` and `domain_equilibrium.py`.
- [ ] **R107-L1174-1** · NOT STARTED · Symbiosis + botany + spiritual care / Compatible fictional mutual-support method / Actual species, lawful bond, upk…
- [ ] **R107-L1175-1** · NOT STARTED · Mortal engineering + spiritual research / Accessible hybrid infrastructure / Skilled labor, adoption, capital and f…
- [ ] **R107-L1177-1** · NOT STARTED · A guild can dominate a component supply or notation standard; competitors may create valid substitutes, alternative…
- [x] **R107-L1177-2** · SOURCE IMPLEMENTED · Standards include units, quality rubrics, version compatibility, certification, interoperability, labeling and know… — Evidence: `mandate_sim/economy/standard_certifications.py` (`standard_certifications`) audits settlement outputs against published `technical_standards` revisions (`certified`/`conditional`/`rejected`).
- [ ] **R107-L1177-3** · NOT STARTED · A standard can become obsolete or block innovation; no automatic adoption.
- [ ] **R107-L1177-4** · NOT STARTED · Mass production uses actual workers/automation, batch variability, capital, tooling, logistics and demand, with env…
- [ ] **R107-L1177-5** · NOT STARTED · Market saturation can lower prices and employment; a shortage can motivate substitute research.
- [ ] **R107-L1177-6** · NOT STARTED · Record professional milestones, surviving techniques, recipes, design dependencies, major teachers and adoption.
- [ ] **R107-L1177-7** · NOT STARTED · A craft tradition may become lost even when products remain functional; researchers can study surviving output with…
- [ ] **R107-L1177-8** · NOT STARTED · Distinguish a functional tradition, documented but unused knowledge, lost production capability and observer-only h…
- [ ] **R107-L1177-9** · NOT STARTED · Profession ages emerge independently and differ by region.
- [ ] **R107-L1177-10** · NOT STARTED · No forced linear ladder from primitive to immortal production.

## 108 — Everyday objects, social rituals and small opportunities

Candidate source: `mandate_sim/society/family_gatherings.py`, `mandate_sim/population/personal_names.py`.

Database, scheduler/executor, dependencies and observer: unassessed per unit.

- [ ] **R108-L1183-1** · NOT STARTED · Do not wait for a separate user request for each small mechanic.
- [ ] **R108-L1183-2** · NOT STARTED · Extend the existing content registries with practical optional data families, ensuring each has an actual purpose a…
- [ ] **R108-L1183-3** · NOT STARTED · These are not mandatory separate subsystems or custom tables.
- [ ] **R108-L1183-4** · NOT STARTED · Avoid a long list of names with no functionality.
- [ ] **R108-L1183-5** · NOT STARTED · The following checklist defines an initial coverage minimum; implement further compatible examples when working in …
- [ ] **R108-L1185-1** · NOT STARTED · Family / Concrete small details and their underlying behavior
- [ ] **R108-L1187-1** · NOT STARTED · Personal identity / Given and courtesy names, nicknames, titles, name changes, generation names, maker marks, seals…
- [ ] **R108-L1188-1** · NOT STARTED · Household and kin / Family reunions, childhood residences, keepsakes, wills, care arrangements, guardian changes, h…
- [ ] **R108-L1189-1** · NOT STARTED · Settlements / Inns, public notices, market days, public libraries, rest areas, ferry schedules, guest accommodation…
- [ ] **R108-L1190-1** · NOT STARTED · Sects / Membership tokens, uniforms, bells, admission seasons, guest status, visiting scholars, lesson attendance, …
- [ ] **R108-L1191-1** · NOT STARTED · Cultivation life / Daily practice preference, private residence, cave mansion rental/inheritance, retirement, wande…
- [ ] **R108-L1192-1** · NOT STARTED · Trade and property / Commissions, repair requests, preorders, subscriptions to manuscript distribution, lease renew…
- [ ] **R108-L1193-1** · NOT STARTED · Craft / Maker signature, apprentices' marks, serial/batch labels, tool wear, calibration, appraisal certificates, m…
- [ ] **R108-L1194-1** · NOT STARTED · Knowledge / Marginalia, errata, unpublished notebooks, lecture notes, correspondence, glossary, oral accounts, priv…
- [ ] **R108-L1195-1** · NOT STARTED · Culture / Local clothing, cuisine, tea, ceremonial beverages, poetry, calligraphy, painting, music, festivals, ritu…
- [ ] **R108-L1196-1** · NOT STARTED · Heritage / Ancient currency, discontinued tools, retired titles, surviving monuments, dated maps, disputed attribut…
- [ ] **R108-L1197-1** · NOT STARTED · Natural world / Seasonal migrations, maturing rare flora, dormancy, unusual weather, local field anomalies, protect…
- [ ] **R108-L1198-1** · NOT STARTED · Opportunity / Scholarships, cooperative projects, affordable housing, community relief, mentor visits, exhibition e…
- [ ] **R108-L1200-1** · NOT STARTED · Each feature should either share an existing action family with meaningful data or have an explicit missing behavio…
- [ ] **R108-L1200-2** · NOT STARTED · An observer can inspect significant objects/people/events and retrieve the cause of changes.
- [ ] **R108-L1200-3** · NOT STARTED · Do not force every household to enact every custom, every sect to own every facility or every civilization to disco…
- [ ] **R108-L1200-4** · NOT STARTED · Data availability and actual local culture govern choices.
- [ ] **R108-L1200-5** · NOT STARTED · Naming tables and descriptions may enrich presentation but cannot fabricate events, grades or histories.

## 109 — Cross-system causal chains and failure propagation

Candidate source: `mandate_sim/runtime/dependencies.py`, `mandate_sim/world/provenance.py`.

Database, scheduler/executor, dependencies and observer: unassessed per unit.

- [x] **R109-L1204-1** · SOURCE IMPLEMENTED · Implement dependency notifications through the existing event scheduler, using affected scope indexes and idempotent consequences. _(Evidence: `failure_propagation.py` indexes `failure_work_notices` by cascade, records versioned site-scoped notices with scheduler dedupe keys, and `notify_work()` settles only the matching active work version.)_
- [ ] **R109-L1204-2** · NOT STARTED · A change in available materials, facility condition, discovered knowledge, law regime, worker availability, family …
- [ ] **R109-L1204-3** · NOT STARTED · Do not create duplicate domain events for one authoritative transaction unless a distinct consequence occurs.
- [ ] **R109-L1204-4** · NOT STARTED · Consumers reevaluate on actual changes or scheduled deadlines, not on every observation.
- [x] **R109-L1204-5** · SOURCE IMPLEMENTED · Avoid infinite self-triggering: bound cascades, use dependency versions and settle rates before updating them. _(Evidence: `causality_log.py` `MAX_CASCADE_DEPTH=12`, `failure_propagation.py` SHA-256 deduplicated `chain_digest`.)_
- [ ] **R109-L1206-1** · NOT STARTED · Example emergent chains, not scripted scenarios:
- [x] **R109-L1208-1** · SOURCE IMPLEMENTED · A rare spiritual plant declines → herb stock and quality change → certain recipes become scarce → actual market pri… _(Evidence: `drought_logs` -> `material_provenance.py` / `market_clearing.py` scarcity pricing -> `household_ledgers.py` upkeep surcharge -> `cognitive_state.py` / `seclusion_scheduler.py` / `org_governance.py`.)_
- [ ] **R109-L1208-2** · NOT STARTED · If research fails, shortage remains real.
- [x] **R109-L1209-1** · SOURCE IMPLEMENTED · A city depends on an ancient formation → component degrades → service capacity falls → booked cultivation and prese… _(Evidence: `formation_engineering.py` collapsed array -> `seclusion_scheduler.py` `'FORMATION_FAILURE'` interruption + `spiritual_residues.py` residue + `failure_propagation.py` cascade hop.)_
- [x] **R109-L1209-2** · SOURCE IMPLEMENTED · A city is not automatically destroyed because one field changes. _(Evidence: degraded/critical states propagate bounded hops without deleting settlements.)_
- [x] **R109-L1210-1** · SOURCE IMPLEMENTED · Higher-complexity foundations increase recorded advancement burden and annual household-funded upkeep; finite savings, debt, dependents, and remaining lifespan constrain actual design choice and maintenance. — Evidence: `foundations.py` (`foundation_life_constraints`, `household_context()`, `choose()`, `maintain()`), observer `foundation-life`.
- [ ] **R109-L1210-2** · NOT STARTED · No universal optimization path.
- [x] **R109-L1211-1** · SOURCE IMPLEMENTED · A teacher retires or dies → future lessons cancel → existing students retain actual learned knowledge → unfinished … _(Evidence: `mentorship.py` records immutable causal closure rows with retained mastery; `mentor_retirements` blocks new lessons and `discipleship-outcomes` exposes death, retirement, relocation and term closures.)_
- [ ] **R109-L1212-1** · NOT STARTED · A celestial alignment creates a lawful residue → only actual stock exists → local research, property rights, preser…
- [ ] **R109-L1212-2** · NOT STARTED · No guaranteed rare reward.
- [ ] **R109-L1213-1** · NOT STARTED · Spiritual supply falls → costly methods become less affordable → reserves and trade adjust → institutions prioritiz…
- [ ] **R109-L1213-2** · NOT STARTED · No automatic extinction or forced historical arc.
- [ ] **R109-L1215-1** · NOT STARTED · For each linked subsystem, retain inputs and actual outputs, affected actors, prior and current state, causal event…
- [ ] **R109-L1215-2** · NOT STARTED · Separate authoritative causal dependency from an NPC's belief about why something happened.
- [ ] **R109-L1215-3** · NOT STARTED · A graph traversal of cause IDs is not proof of sole causation; multiple contributing factors are permitted.
- [x] **R109-L1215-4** · SOURCE IMPLEMENTED · Record actual historical outcomes, not retroactive explanations generated to make the world seem coherent. _(Evidence: `failure_propagation_hops`, `breakthrough_stage_factors`, `encounter_factors`, `craft_order_factors`.)_

## 110 — Additional future acceptance register and operational limits

Candidate source: No source mapped.

Database, scheduler/executor, dependencies and observer: unassessed per unit.

- [ ] **R110-L1219-1** · DEFERRED BY SPECIFICATION · The following are future verification targets, not tests to write or run in the initial source-writing sprint.
- [ ] **R110-L1219-2** · DEFERRED BY SPECIFICATION · Extend the existing section 36 matrix only in the later verification phase.
- [ ] **R110-L1219-3** · DEFERRED BY SPECIFICATION · Runtime checks required to enforce the rules are part of production code now.
- [ ] **R110-L1221-1** · DEFERRED BY SPECIFICATION · Scenario / Expected invariant
- [ ] **R110-L1223-1** · DEFERRED BY SPECIFICATION · Layered foundation vs. ordinary foundation / Higher structural potential may require more time, resources and trial…
- [ ] **R110-L1224-1** · DEFERRED BY SPECIFICATION · Temporary power loan expires / Borrowed effect ends or settles; actual reserve and obligation account correctly; pe…
- [ ] **R110-L1225-1** · DEFERRED BY SPECIFICATION · Breakthrough completed but not consolidated / New structure exists; usability limited by actual stability and adapt…
- [ ] **R110-L1226-1** · DEFERRED BY SPECIFICATION · Composite art interrupted / Only lawful committed effects/costs remain; no duplicate components, unlimited trigger …
- [ ] **R110-L1227-1** · DEFERRED BY SPECIFICATION · Curriculum loses supporting method / Only dependent functions become blocked; known unaffected arts survive.
- [ ] **R110-L1228-1** · DEFERRED BY SPECIFICATION · Immortal anchor destroyed / Historical link remains; actual identity/adaptation change according to optional law; n…
- [ ] **R110-L1229-1** · DEFERRED BY SPECIFICATION · Dormant cultivator awakes / Correct aging, upkeep, actual location and restricted information; no omniscient news u…
- [ ] **R110-L1230-1** · DEFERRED BY SPECIFICATION · Terrain imprint fades / Insight opportunity declines or ends; historical event remains.
- [ ] **R110-L1231-1** · DEFERRED BY SPECIFICATION · Tribulation creates residue / Finite source-linked output once, no duplicate reward after reload.
- [ ] **R110-L1232-1** · DEFERRED BY SPECIFICATION · Spiritual field depleted or restored / Stock and source condition are distinct; old rates applied until effective c…
- [ ] **R110-L1233-1** · DEFERRED BY SPECIFICATION · Same karmic event known through rumors / Optional actual edge distinct from belief and legal obligations; no secret…
- [ ] **R110-L1234-1** · DEFERRED BY SPECIFICATION · Lecture attended by different learners / Access and comprehension differ by actual attendance and prerequisites; no…
- [ ] **R110-L1235-1** · DEFERRED BY SPECIFICATION · Recipe ingredient becomes extinct / Production blocks unless valid substitute or stock remains; recipe history pres…
- [ ] **R110-L1236-1** · DEFERRED BY SPECIFICATION · Batch interrupted midway / Consumed inputs, partial outputs, losses and released reservations reconcile.
- [ ] **R110-L1237-1** · DEFERRED BY SPECIFICATION · Talisman copied or recharged / Copy creates distinct uncharged/charged state only through actual inputs; activation…
- [ ] **R110-L1238-1** · DEFERRED BY SPECIFICATION · Linked talisman triggers form a loop / Finite bounded evaluation, no runaway effect or repeated reward.
- [ ] **R110-L1239-1** · DEFERRED BY SPECIFICATION · Formation loses its power source / Derate or shut down dependent services at actual tick, no continuing free output…
- [ ] **R110-L1240-1** · DEFERRED BY SPECIFICATION · Artifact sold while attuned / Legal owner, custodian and spiritual bond update independently under valid rules.
- [ ] **R110-L1241-1** · DEFERRED BY SPECIFICATION · Artifact spirit disappears / Repairing vessel does not silently resurrect independent consciousness.
- [ ] **R110-L1242-1** · DEFERRED BY SPECIFICATION · Farm harvests ancient plant / Actual mature stock and future growth change; no duplicate unique specimen.
- [ ] **R110-L1243-1** · DEFERRED BY SPECIFICATION · Beast becomes sapient / Stable identity, lawful origin and independent agency; cohort count conserved.
- [ ] **R110-L1244-1** · DEFERRED BY SPECIFICATION · A physician misdiagnoses a fictional condition / Known belief and actual condition differ; outcome depends on actua…
- [ ] **R110-L1245-1** · DEFERRED BY SPECIFICATION · Incomplete translation / Only actual available chapters can be learned; unresolved terms remain uncertain.
- [ ] **R110-L1246-1** · DEFERRED BY SPECIFICATION · Instrument calibration fails / Observation uncertainty or failure recorded, no invented precise measurement.
- [ ] **R110-L1247-1** · DEFERRED BY SPECIFICATION · Construct loses control link / Stops or follows registered bounded policy; no unauthorized actions or free labor.
- [ ] **R110-L1248-1** · DEFERRED BY SPECIFICATION · Facility closed mid-booking / Existing allocations settle, waitlists and future requests respond, no double-booking…
- [ ] **R110-L1249-1** · DEFERRED BY SPECIFICATION · Rare component monopoly disappears / Alternative supply must arise through actual material/design production and ac…
- [ ] **R110-L1250-1** · DEFERRED BY SPECIFICATION · Art or ordinary item becomes famous / Actual object, provenance and cultural events support reputation; no retroact…
- [ ] **R110-L1251-1** · DEFERRED BY SPECIFICATION · Profession disappears / Historical knowledge/products may survive independently of current active practitioners.
- [ ] **R110-L1252-1** · DEFERRED BY SPECIFICATION · Optional cosmological law disabled / No new effects requiring law; explicit migration/branch rules for existing wor…
- [ ] **R110-L1254-1** · DEFERRED BY SPECIFICATION · For scale, keep profession data sparse per actor; use actual active assignments and indexed knowledge references, s…
- [ ] **R110-L1254-2** · DEFERRED BY SPECIFICATION · Important unique objects, sapient identities, individual ancestry and significant events remain queryable.
- [ ] **R110-L1254-3** · DEFERRED BY SPECIFICATION · Do not create dense all-person × all-profession × all-recipe tables or eagerly generate every possible technique co…
- [ ] **R110-L1254-4** · DEFERRED BY SPECIFICATION · Cache validated design digests and known compatible ports, invalidate when applicable law/version changes.
- [ ] **R110-L1254-5** · DEFERRED BY SPECIFICATION · Professions may be implemented using shared registries without requiring 24 distinct bespoke engines.
- [ ] **R110-L1254-6** · DEFERRED BY SPECIFICATION · Performance claims remain unverified until actual measurement; preserve functionality over arbitrary code-line targ…

## 111 — Coding-agent integration and autonomous expansion authority

Candidate source: `mandate.py`.

Database, scheduler/executor, dependencies and observer: unassessed per unit.

- [ ] **R111-L1258-1** · NOT STARTED · Sections 86–110 are incorporated into the same implementation sprint, not a new project version.
- [ ] **R111-L1258-2** · NOT STARTED · Preserve sections 1–85; use the more specific contracts here to enrich their behavior.
- [x] **R111-L1258-3** · SOURCE IMPLEMENTED · Section 65 remains controlling for execution: source writing only, no software test creation/execution, game runs, … _(Evidence: static validation only via `compileall` and Python AST/regex audits; zero runtime tests/benchmarks executed.)_
- [x] **R111-L1258-4** · SOURCE IMPLEMENTED · Core production validation, transactions, state persistence, basic ancestry/provenance and observer inspection rema… _(Evidence: `mandate.py`, `scheduler.py`, `tasks.py`, `integrity_ledger.py`, `genealogy_graph.py`, `material_provenance.py`, `observer_contract.py`.)_
- [x] **R111-L1258-5** · SOURCE IMPLEMENTED · Existing verified code and user changes are not overwritten. _(Evidence: `retreats.py` `seclusion_plans` preserved untouched; all migrations additive.)_
- [ ] **R111-L1258-6** · DEFERRED BY SPECIFICATION · Later player UI, graphics, comprehensive verification and advanced historical analytics remain deferred.
- [ ] **R111-L1258-7** · NOT STARTED · Do not invent completion claims or assume access to the user's machine.
- [ ] **R111-L1260-1** · NOT STARTED · Existing work group / Integrated additional source scope
- [x] **R111-L1262-1** · SOURCE IMPLEMENTED · A. Foundation / Shared generic contracts, dependency/version fields, unique identity and runtime guards (86–111 whe… _(Evidence: `scheduler.py`, `tasks.py`, `work_contracts.py`, `work_settlement.py`, `integrity_ledger.py`, `causality_log.py`, `schema_contract.py`.)_
- [x] **R111-L1263-1** · SOURCE IMPLEMENTED · B. World/population / Resource ecology, identity continuity, small household and cultural details (88–90, 99–100, 1… _(Evidence: `climate_regimes.py`, `site_restoration.py`, `identity_continuity.py`, `spirit_terraces.py`, `husbandry_contracts.py`, `ordinary_objects.py`.)_
- [x] **R111-L1264-1** · SOURCE IMPLEMENTED · C. Observer foundation / Current inspection and typed commands as domains register them. _(Evidence: `registry.py`, `observer.py`, `observer_contract.py`, `counter_definitions.py` — 99/99 tables verified.)_
- [x] **R111-L1265-1** · SOURCE IMPLEMENTED · D. Cultivation / Structural architectures, borrowed support, consolidation, impurities and recovery (86, 92). _(Evidence: `foundations.py`, `obligations.py`, `breakthrough_pipeline.py`, `conditions.py`, `spiritual_residues.py`, `clinical_triage.py`.)_
- [x] **R111-L1266-1** · SOURCE IMPLEMENTED · E. Knowledge and invention / Composite designs, curricula, imprints, teaching and profession research (87, 89, 93–1… _(Evidence: `composite_arts.py`, `combat_schools.py`, `imprints.py`, `collective_insight.py`, `lectures.py`, `technique_invention.py`, `research_quality.py`.)_
- [x] **R111-L1267-1** · SOURCE IMPLEMENTED · F. Advanced cultivation / Optional identity assimilation, anchors, cosmological responses, karmic relations, ascens… _(Evidence: `identity_continuity.py`, `karma_recognition.py`, `realm_discoveries.py`, `pocket_domain_ops.py`, `frontier_realms.py`, `cosmic_cycles.py`.)_
- [x] **R111-L1268-1** · SOURCE IMPLEMENTED · G. Craft/ecology / All profession and production mechanics (94–106), including finite materials and service capacit… _(Evidence: `profession_contracts.py`, `recipe_lineages.py`, `talisman_engineering.py`, `formation_engineering.py`, `artifact_refinement.py`, `construct_engineering.py`, `cultural_crafts.py`, `relay_logistics.py`.)_
- [x] **R111-L1269-1** · SOURCE IMPLEMENTED · H. Economy/opportunity / Markets, contracts, profession specialization, rare opportunities, production networks (89… _(Evidence: `market_clearing.py`, `crafting_engine.py`, `standards_compliance.py`, `opportunity_convergence.py`, `economic_edge_cases.py`, `custody_vaults.py`.)_
- [x] **R111-L1270-1** · SOURCE IMPLEMENTED · I. Society / Research institutions, guilds, facilities, standards, ordinary professions and traditions (93–108). _(Evidence: `org_governance.py`, `institutional_traditions.py`, `territorial_charters.py`, `scripture_editions.py`, `diplomacy_ledger.py`, `tribunal_records.py`.)_
- [x] **R111-L1271-1** · SOURCE IMPLEMENTED · J. Cognition / Local goals for practice, care, craft, education, trade, retirement, anchors, resource maintenance a… _(Evidence: `cognitive_state.py`, `decision_engine.py`, `beliefs.py`, `llm_replay.py`, `advisor_budget.py`, `decision_broker.py`.)_
- [x] **R111-L1272-1** · SOURCE IMPLEMENTED · K. Observer expansion / Inspect actual profession profiles, recipes, batches, talismans, formations, artifacts, fie… _(Evidence: `observer_contract.py` 99/99 tables, zero duplicate `Query` names, read-only `inspect()` per module.)_
- [x] **R111-L1273-1** · SOURCE IMPLEMENTED · L. Configuration/integration / Optional laws, seed content, profession definitions, compatibility, action registrat… _(Evidence: `rules.py` 202 typed `SETTINGS`, `content_packs.py` `validate_manifest()`, `festival_packs.py`, `setting_profiles.py`.)_
- [ ] **R111-L1275-1** · NOT STARTED · Suggested observer aliases (reuse existing ones): profession list / inspect, person ID professions / anchors / comp…
- [ ] **R111-L1275-2** · NOT STARTED · Use typed arguments, pagination, actual data, permission labels and explicit not-implemented status.
- [x] **R111-L1275-3** · SOURCE IMPLEMENTED · Observer does not mutate or learn on behalf of an NPC. _(Evidence: read-only `inspect()` functions and `checkpoints.open_readonly()`.)_
- [ ] **R111-L1275-4** · NOT STARTED · Advanced historical query presentation can wait; retain the basic provenance now.
- [ ] **R111-L1277-1** · NOT STARTED · Autonomous expansion rule.
- [ ] **R111-L1277-2** · NOT STARTED · The developer should not require the user to enumerate each small compatible xianxia feature or request deeper spec…
- [ ] **R111-L1277-3** · NOT STARTED · When implementing a domain, proactively cover its whole lifecycle: origin, access, prerequisites, learning, creatio…
- [ ] **R111-L1277-4** · NOT STARTED · Include domain-specific variations and cross-system effects where supported by current architecture.
- [ ] **R111-L1277-5** · NOT STARTED · Choose adjustable defaults for ordinary implementation gaps; record material assumptions and any conflict with exis…
- [ ] **R111-L1277-6** · NOT STARTED · Do not change fundamental user decisions, add mandatory external dependencies, introduce unrelated project scope, o…
- [ ] **R111-L1277-7** · NOT STARTED · Avoid separate bespoke systems where reusable contracts work.
- [ ] **R111-L1277-8** · NOT STARTED · Implement finite, actual behavior before adding decorative content.
- [ ] **R111-L1277-9** · NOT STARTED · When execution is limited, prioritize an interconnected useful implementation, preserve remaining tasks, and report…
- [ ] **R111-L1277-10** · NOT STARTED · Never make up source changes or future delivery.
- [ ] **R111-L1277-11** · NOT STARTED · All additions here are design proposals, not completed code or balance-tested mechanics.


