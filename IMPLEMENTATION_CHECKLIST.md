# Implementation Checklist — Mandate of Eternity

The expanded [requirement reconciliation index](IMPLEMENTATION_REQUIREMENTS.md) tracks source-line review units across all 111 sections. Its initial statuses track individual reconciliation work. Candidate source files are navigation aids, and implementation evidence still needs to be recorded per unit.

This checklist tracks delivery against the full 111-section master implementation specification. “Existing prototype” means related source exists; it does not claim full compliance. Deferred verification and player-facing work remain governed by the specification. Update status and notes as production code is added in later sessions.

## Active repository checkpoint

Continue the 111-section specification directly in this repository. Keep the original saves intact. The user has clarified that completing every item in the specification is the goal; source-line counts are only an inventory and must not drive implementation or encourage padding. Exclude tests, archives, legacy copies, patches and generated output from source inventories.

Source-line inventories are historical bookkeeping only. They are not completion targets; completion is tracked by the requirements below.

### Written, unverified

- Added guarded energy transfers and a read-only channel movement view for work escrow, obligations and inner-world transfers.
- Added spiritual body plans, linked channels, developmental gift expression and bounded inner-world upkeep.
- Added mortal anchors, long-life recollections, staged aspirations and optional bounded decision advice with local fallback.
- Added long cosmic tides, funded habitat restoration, excavation strata and source-linked archaeological studies.
- Added local written chronicles and readership, household heirlooms, and saved world-setting profiles.
- These additions remain partial. Full A–L reconciliation and the deferred verification phase remain outstanding.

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
- Added deterministic rumor wording mutations to inter-settlement courier traffic, with captured message text and parent-version lineage. Older in-flight mail is preserved as an explicitly unreconstructed retelling.
- Added observatory foundations, deterministic celestial calendars, local sky records, and confidence-scored seasonal forecasts. Forecast errors calibrate later estimates; sufficiently confident forecasts can change drought-seed reserves and civil-defense construction priorities, with decision basis retained for inspection.
- Added one-per-acquisition technique provenance for teachers, manuscripts, public folios, sect vaults, expeditions, composite trials, legacy caches, soul echoes, oath instruction, self-invention, and upper visitors. Public-folio acquisitions can be traced through the copied-folio chain to their originating manuscript.
- Added paid multi-hop public-archive couriers that carry folios over allied, passable roads, record each route and delay, retry temporary closures, refund failed agreements, and reduce copy condition and usable life with route length.
- Added periodic geomantic surveys from local qi, soil, water, pollution and hazard records. Formation commissions can use recent site-fit evidence to improve strength, and survey basis is inspectable.
- Added shared, history-backed reservations across work orders, cultivation regimens, Dao seclusion, expedition crews, study journeys and institution-backed research pairs. Travel blocks conflicting work and practice; research seasons pause and release around illness or shortages; commitments release on return or abandonment, and journey/work deadline revisions remain in history.
- Technique-form reviews and measured discipleship practice now open or feed technique projects; lecture outcomes open projects tied to a specific curriculum version. All evidence feeds the existing mentor/apprentice review process.
- Workshop orders, alchemy batches and talisman batches now record their actual material inputs and source settlement. Workshop orders also retain the producing artisan; prior operators are reconstructed from dated opening and succession events when possible. Recoverable older inputs are marked reconstructed; variable legacy talisman paper use is left unclaimed. Active workshop output credits the living, present artisan owner with recorded trade experience; illness and seclusion pause the shop.
- Versioned service-process designs now pass a recipe compiler that validates lineage, structured material bills, stock sources, positive quantities, and execution limits. Each annual acceptance/rejection is recorded, compiled designs drive commissions, and invalid designs interrupt unresolved orders without producing stock.
- Public service production snapshots reusable tool requirements on each process revision, holds settlement tools while work is active, returns equipment on completion or interruption, and exposes active custody through observer metrics and a read-only audit.
- Expired alchemy and talisman stock now creates dated loss records and chronicle entries. Legacy stock still on hand at migration is recorded as reconstructed expiry loss in both ledgers; recorded consumption/use remains attributable. Stock older code already zeroed cannot be reconstructed. Batch inspection includes production, consumption/use, and losses, with pagination.
- Formula and inscription history summarizes recorded quality/power and output. Person profiles now show recent tonic use, alchemy batches brewed, talisman batches written, expiry losses, and expeditions led that used talismans; world stats summarize remaining and expired craft stock.
- Observer expansion adds scoped people filters and mastery sorting, exact active-slot display, paginated vocational history and rankings, and threshold-rich watch-signal history.
- People search now filters by technique knowledge, minimum mastery, active time commitments, and unresolved illness, and marks committed/ill people in results.
- The people directory can sort by mastery, scoped to a selected technique when supplied.
- When searching a specific technique, matching people show that technique's mastery score.
- Matching people show the exact active reservation slots, so `--busy` results explain what is occupying their time.
- Vocational activity history and settlement expert rankings now paginate with explicit continuation commands.
- Added a batch/year index for talisman-use history so paginated inspection does not scan all expedition uses per batch.
- Persisted observer watches now include global and site illness, resident time commitments, in-stock/expired tonic and talisman counts, and site herb/tonic stock metrics.
- Observer watches also expose current disaster counts globally and per settlement.
- Watch metrics flag unused tonic and talisman inventory expiring by the next annual boundary.
- Settlement watches can track finished craft stock and open workshop supply requests, with a global open-request count.
- Observer watches can track the mean forecast error and the latest resolved forecast error at a site; sites without a resolved forecast report -1 rather than appearing perfectly accurate.
- Forecast watch metrics expose sample counts globally and per settlement to contextualize reported error.
- Watch signals now show the metric, subject, threshold, and observed crossing value directly.
- The read-only audit flags watch signals dated before their watch or values that failed the configured comparison.
- The audit also reconciles each recorded alchemy/talisman expiry against its dated chronicle entry.
- Routine vocational practice pauses for away, illness, and active reserved time, matching workshop and research scheduling rules.
- Added targeted person/home/mastery, organization, vocational-history, and active-reservation/illness indexes for observer filters in large worlds.
- Workshop requisition inspection now shows each dated supplier purchase, and the read-only audit reconciles purchase quantities and costs to requisition totals.
- Bound trial residue can pass into its creator's local sect/clan custody. Members can spend held units during study; nonmembers may study without consuming them. Custody releases if the organization dissolves or has no living members, and spoiling, use, custody, and release are traceable and audited. Older held stock is backfilled as reconstructed custody. The observer provides both site and organization views.
- Residue audits reconcile spent stock to completed study outcomes, and active custodial balances to physical remainder.
- Ruin discovery now gains a bounded chance increase when recent geomantic surveys, strong local imprints, clear conjunction observations, and high settlement qi converge. Each discovered ruin retains its site-specific basis, confidence, chance and roll; older ruins are explicitly marked unknown.
- Newly discovered ruins create a settlement-local news notice linked to the discovery event, allowing the existing courier network to carry exploration opportunities to connected towns.
- Newly discovered spirit sites likewise produce a local exploration notice that can travel along the courier network.
- Technique loss now publishes a local rediscovery lead when a last holder's settlement can be recovered; the notice travels through the same courier network and is counted in the world summary and observer watches.
- Formation failures now publish a settlement-local public-works notice for courier delivery and appear in the loss-report count.
- Failed civil-defense structures likewise publish an audited local infrastructure notice.
- Watch metrics track total, organization-held, and settlement-held residue units.
- World summaries and observer watches track unexhausted ruins, active discovery notices, discovery couriers in transit, and total undelivered public-news couriers.
- The world summary reports current institutional residue holdings.
- Craft research observer metrics report all experiment sources and alchemy/talisman experiment histories; the world summary includes linked experiment and observation totals.
- Closed, treated illness cases now seed descriptive clinical research by illness and settlement, retaining healer, episode, outcome, duration, and patient age at onset. The protocol avoids claiming causality; project inspection and global/site observer metrics expose the records.
- Annual herb ecology research now compares recorded gathering, wild remainder, stored stock, and local conditions, linking each observation to its harvest ledger and research analyst. The protocol labels the comparisons as observational and is covered by provenance audits.
- Geomantic formation research now pairs construction-time site-fit surveys with later strength, integrity, and annual operating records, retaining the survey, formation, analyst, and output lineage. The written protocol accounts for confounding factors and audits the links.
- Institution-backed research seasons now spend a configurable public coin cost after a team successfully reserves work time. Each funded or unfunded season records its institution, site, cost, treasury movement, and team history; insufficient funds release the reserved time without inventing evidence.
- Resolved observatory forecasts seed settlement-specific research studies linking issuance, confidence, training history, later climate measurements, and absolute error; research inspection, site indexes, observer metrics and provenance audits expose the work.
- Spirit-beast habitats now keep annual snapshots of potential, disturbance, qi, pollution, shortage, residents, infrastructure and hazard damage. Pollution, settlement size and infrastructure contribute to disturbance; snapshots seed observational studies tied to population, recruitment, losses and shed-material records, with inspection, metrics and provenance audits. Legacy condition rows explicitly mark pollution unknown and retain an earlier model version so audits do not apply new formulas retroactively.
- Beast-derived material stocks now record a reconstructed or observed opening balance, annual shedding, storage overflow, and artifact infusion; legacy artifact use is explicitly reconstructed, and audits reconcile live stock to the movement ledger.
- Stressed wild populations can migrate between adjacent suitable habitats when disturbance differs enough; transfers preserve population, update the year-end local census, retain both environmental snapshots, and appear in ecology research and observer watches.
- Spirit-beast ecology records local predator-prey and shared-forage competition effects from same-year populations, plus awakened-beast stage advances. Each observation retains both population inputs, relationship weight, pressure, and resulting recruitment or loss adjustment; observer metrics and read-only audits expose the evidence. Older research observations mark those interactions and growth records unknown rather than treating missing history as zero.
- Practiced artifacts accumulate owner- and year-attributed resonance through use, advance through resonant, bonded, and living-treasure stages at recorded thresholds, and improve their training bonus as they mature. Illness, travel, and shared time reservations pause artifact practice. Owner relocations update dated custody provenance; legacy artifacts receive an explicitly reconstructed base state, and inspection, observer metrics, additive migration, and chronology audits expose refinement history.
- Awakened spirit beasts accumulate qi under recorded local conditions, advance through four cultivation stages, and gain strength, vitality, and added longevity at breakthroughs. Existing beasts receive reconstructed baselines; annual growth histories, sightings, observer metrics, and stage/progress audits preserve the path without inventing earlier cultivation.
- The world summary and observer watches include total dated learning-access history across lectures, archives, restricted vaults, and discipleships.
- Cultivators now train with their strongest known method recorded each year; form efficiency contributes to progress, form strain adds foundation strain, and active time reservations block the annual practice. Technique and person inspectors plus observer watches expose the saved practice evidence.
- Exploration summaries and watch metrics now distinguish available expedition sites from unexhausted ruins.
- World summaries and watches also count institution-loss reports while they remain in local news circulation.
- Observer metrics count active discovery, lost-knowledge and infrastructure notices globally and by settlement.
- Observer watches count undelivered public-news couriers globally and by sending settlement.
- Inspectors explicitly label legacy lecture attendees, archive reads, vault studies, and discipleships whose admission basis predates the new history tables.

### Remaining integration

- Extend intermediate tick support beyond the durable event queue. `advance-days` now dispatches scheduled work within a year without running annual population, cultivation or institutional phases; remaining timed disciplines still need reservations and event-driven clocks.
- Extend recipe properties, shared material custody, profession prerequisites, recipe access and research findings into the craft compiler. Version lineage, recipe/source validation and reusable settlement-tool custody now guard public commissions; cross-discipline inventory custody and broader recipe access remain outstanding.
- Extend design discovery, external supports, bridge research and output limits beyond annual training. The prototype still uses five named realms including Mortal.
- Finish curriculum prerequisite and version-aware access reconciliation across all learning institutions. Sect lectures now snapshot curriculum version, attendance access route, and prerequisite evidence; syllabus retirement interrupts and refunds sessions tied to the retired version. Public-archive long-distance transmission has multi-hop courier routes; access rules in the remaining institutions still need reconciliation.
- Public-archive visits now retain the exact folio source/version plus the reader's recorded literacy, comprehension, affinity, technique difficulty, and admission route; older visits remain historically incomplete.
- Sect-vault study records now retain the restricted copy source and the student's membership, age, loyalty, comprehension, affinity, and copy condition at admission; legacy studies remain explicitly incomplete.
- Private, gift-referred, and sect-sponsored discipleships now retain the admission path, teacher/learner capabilities, technique requirements, and mastery at enrollment.
- Extend local loss awareness to delivered news and convergent opportunities beyond ruin discoveries. Trial residue has local institutional custody, and ruin discoveries combine recent geomantic, trace, sky, and qi evidence; trace study itself remains local.
- Extend institution-backed research projects to additional experiments beyond technique reviews, lectures, craft batches/uses, clinical outcomes, herb ecology, and geomantic formation records. Current projects retain protocol and source lineage; annual public funding is configurable and audited. Spiritual ecology beyond herb ledgers, broader replication rules, material procurement, and advanced research economics remain outstanding.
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
- [x] Extend shared reservations to expedition crews and preserve revised work deadlines in the reservation history, with a save migration that expands owner types without dropping recorded changes.
- [x] Extend shared reservations to study journeys and record road delays and journey-stage deadline changes.
- [x] Create research projects from technique-form reviews and versioned curriculum lecture outcomes.
- [x] Record alchemy and talisman batch inputs with additive save migrations and legacy certainty labels.
- [x] Record workshop recipe inputs and backfill quantities from recorded output where the recipe yield makes them exact.
- [x] Preserve workshop operators on each order and reconstruct prior owners from opening, succession and guild-custody transfer events.
- [x] Extend the read-only database audit to flag alchemy, talisman and workshop input-origin mismatches plus workshop operator-certainty conflicts.
- [x] Add read-only checks for research reviewer snapshots, outcome consistency, dated contributor membership, active reservation ownership/alignment, apprenticeship alignment, guided-practice evidence links, team-cycle chronology, season attribution, reservation revision chains, oath-instruction technique citations, current herb/workshop stock continuity, and source-record links for teachers, manuscripts, public folios, vaults, caches, expeditions, composite trials, soul echoes, oaths and visitor audiences; scheduler cause timing, failure counts, dispatch fields, recurring-series totals, and consistency between world year, day tick and pending events.
- [x] Award artisan expertise from actual workshop output and pause owner-operated production during absence, illness, death, seclusion or another active time commitment.
- [x] Reconcile stale shared reservations after annual work-order settlement so closed owners cannot leave time slots blocked.
- [x] Reserve annual mentor/apprentice research time, pause for illness or shortages, release on interruption, and migrate the owner type in existing saves.
- [x] Allow an interrupted mentor–apprentice team to be replaced on an open project, preserving prior team cycles and yearly evidence through an additive save migration.
- [x] Include open research projects, institution-backed teams, active time commitments, expeditions and study journeys in the observer's world summary.
- [x] Preserve alchemy and talisman expiry losses, migrate still-present legacy stock with reconstructed certainty, and expose paginated batch accounting in observer views.
- [x] Show formula/inscription production summaries, person-linked alchemy/talisman history, and crafted-stock totals in the observer.
- [x] Expand people-directory filters to techniques, mastery thresholds, active reservations, and unresolved illness.
- [x] Add an additive migration for indexes used by high-volume observer filters.
- [x] Expand watchable world metrics to illness and finite alchemy, talisman, and medicinal-herb inventories.
- [x] Suspend routine vocational practice while the person is away, ill, or holding an active time reservation.
- [x] Show each person's vocational expertise and reservation history in the main person profile.
- [x] Show each person's recorded healer, settlement and treatment year beside their illness history.
- [x] Summarize settlement treatment assignments and outcomes by healer without presenting them as causal rankings.
- [x] Expose recent herbal harvest quantities, remaining wild stock and stored stock in settlement inspection.
- [x] Add bounded pagination to personal event history, include decisions involving the person as actor or target, and expose limit/page syntax in observer help.
- [x] Add a paginated public-care observer query with current dependents and yearly settlement support.
- [x] Show current public-care dependents in the world summary.
- [x] Add a paginated global reservation board and settlement research-project index.
- [x] Add deterministic rumor wording mutations, preserve each courier's sent version, and record version ancestry with an additive save migration.
- [x] Add bounded within-year event advancement that preserves annual population and simulation phases at the year boundary.
- [x] Extend research inspection with evidence totals, review records, prior team cycles and bounded pagination; reject evidence outside a project's open period or contributor membership.
- [x] Add observer-watch metrics for research activity, time commitments, public-care caseloads, artisan output and project evidence; paginate watch-signal history.
- [x] Bound people/town directory pages and add continuation notices; paginate workshop production and procurement histories.
- [x] Add a migratable self-invention provenance type and label older acquisitions conservatively when their origin is not recorded.
- [x] Expand read-only audits across technique citations, research/reservation alignment, scheduler state and within-year clock consistency, plus rumor version coverage, captured courier wording, sender ancestry and timing, notice origin records, and delivered courier coverage.
- [x] Snapshot sect lecture curriculum versions, member/public access, prerequisite mastery, and learner mastery at admission; interrupt and refund scheduled classes before retiring their syllabus version; add an audit for the stored evidence.
- [x] Record and audit public archive reader eligibility against the folio and its originating manuscript or parent copy.
- [x] Record and audit sect-vault student eligibility against the exact source manuscript and copy condition.
- [x] Record and audit the three discipleship admission routes and their learner/teacher readiness snapshots.
- [x] Open attributable alchemy/talisman research from recorded craft batches and later use; retain the protocol and source outcome records and audit their links to contributors and research findings.
- [x] Add an additive migration that snapshots reusable tool requirements on each process design; reserve settlement tools for active public-service orders; return them on delivery, failure or interruption; add observer metrics, per-design history, and a read-only custody audit.
- [x] Create settlement-level forecast calibration studies from resolved observatory records, preserving expected and actual climate values, conjunction snapshot, confidence, prior-year basis, contributor membership, and research evidence links.
- [x] Preserve annual spirit-habitat condition snapshots and seed observational research from the linked population and shed-material records, with member attribution, inspection, observer metrics, and source audits.
- [x] Add opening balances and dated ledgers for beast-derived materials; backfill prior artifact infusions with reconstructed certainty and reconcile new harvest, overflow and infusion movements to current stock.
- [x] Add deterministic, capacity-limited, adjacent habitat migration for stressed species; preserve source/destination population snapshots, expose paginated transfer history, and audit that no site participates twice in the same species-year migration.
- [x] Add annual habitat-pollution snapshots and disturbance pressure, migrate old condition rows as explicitly unknown, and expose current-year pollution metrics globally and by settlement.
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
| 007 | Historical archive and lifecycle storage | Partial. Checksummed event exports, independent archive membership, event lookup fallback and combined observer timeline are implemented. Broader lifecycle storage remains. |
| 008 | World generation and exploration | Existing prototype; full contract not yet reconciled |
| 009 | Population and genealogy | Partial; reconcile to full contract |
| 010 | Household, health and ordinary life | Existing prototype; full contract not yet reconciled |
| 011 | The world has hidden but consistent spiritual laws | Existing prototype; full contract not yet reconciled |
| 012 | Spiritual anatomy and attribute contract | Existing prototype; full contract not yet reconciled |
| 013 | Realms, paths, lifespans and breakthrough outcomes | partially-written — legacy realm ladder with structural gates |
| 014 | Roots, gifts, bloodlines, Dao and supernatural specialties | Existing prototype; full contract not yet reconciled |
| 015 | Technique representation: an executable fictional design, not a name | partially-written - form composition, coherence/efficiency/strain, technique selection, and dated practice effects |
| 016 | Research, experimentation, invention and evolution | partially-written - composite trials, alchemy/talisman batches and uses, descriptive clinical cases, herb and spirit-beast ecology including observed beast-stage advances, geomantic formation operations, forecast calibration studies, and funded institutional seasons |
| 017 | Deferred worked acceptance scenario: a real 5,000-year intellectual lineage | Deferred per specification |
| 018 | Fictional combat and technique interactions | Existing prototype; full contract not yet reconciled |
| 019 | Cosmology, fate, karma, soul and ascension | Existing prototype; full contract not yet reconciled |
| 020 | Material properties, renewable and finite resources | partially-written - finite workshop stocks, input consumption, source-settlement provenance, beast-material openings and movement balances with read-only audits |
| 021 | Shared profession and crafting engine | Partial. Workshop recipes, expertise, versioned designs and input lineage are connected to public commissions. New commissions reserve workshop stock and manufactured lots, then settle materials, wages and tools when work closes. Other craft executors remain separate. |
| 022 | Artifact lifecycle and supernatural infrastructure | Partial; artifact creation, repair, provenance, beast-material infusion, and use-driven living-treasure progression are recorded, with legacy state backfill and chronology audits; broader lifecycle and infrastructure contracts remain |
| 023 | Spiritual ecology, species, beasts and environmental change | Partial; local spirit-beast habitats track annual population dynamics, pollution-influenced disturbance, adjacent transfers, predator-prey and competition effects, qi, hazard damage, and naturally shed materials with dated observational research; broader food webs remain |
| 024 | Ruins, secret domains and archaeology | Partial; surveyed ruins contain finite, depth-dependent excavation layers with dated findings and exhaustion records |
| 025 | Organizations, clans and mega-sects | Existing prototype; full contract not yet reconciled |
| 026 | Political geography, mortal states and immortal relations | Existing prototype; full contract not yet reconciled |
| 027 | Economy, markets, currencies and logistics | Partial; new manufactured-goods freight uses persistent scheduled arrivals, road-dependent travel, bounded delays and escrow settlement. Legacy freight and failed wakes retain annual recovery. Shared labor capacity and broader contracts remain unreconciled. |
| 028 | Culture, law, religion, language and ordinary technology | Existing prototype; full contract not yet reconciled |
| 029 | Persistent mind and local cognition | partially-written — event-linked distress, reflection and lifespan urgency |
| 030 | Shared LLM service, scheduling and replay | Partial; persisted work, inner-practice, travel and research reservations; within-year event dispatch; finer simulation and replay reconciliation remain |
| 031 | CLI and query contract | Partial; global reservations/research indexes, bounded histories and within-year event advancement added; reconcile to full contract |
| 032 | Metrics, counters and definitions of quality | partially-written - research funding, discovery mail, studies, practice strain, compiler status, equipment holds, forecast/fauna ecology, wild populations and migration watches |
| 033 | Configuration, modding, setup and usability | Partial. Typed world settings and profiles coexist with bounded JSON packs for civic festivals and household hospitality. Other content families remain. |
| 034 | Foundation packages — implementation-only now | Existing prototype; full contract not yet reconciled |
| 035 | Full implementation dependency backlog | Existing prototype; full contract not yet reconciled |
| 036 | Deferred acceptance and regression matrix — do not execute in writing sprint | Deferred per specification |
| 037 | Coverage index — all seventy previously identified project areas | Existing prototype; full contract not yet reconciled |
| 038 | Coding agent handoff — superseded by section 65 | Existing prototype; full contract not yet reconciled |
| 039 | Final design decisions and remaining uncertainties | Existing prototype; full contract not yet reconciled |
| 040 | Unified cultivation state, advancement and progression contracts | Existing prototype; full contract not yet reconciled |
| 041 | Root, talent, physique and development genetics | Partial; innate gift expression and stability develop through eligible practice, with recorded environmental inputs and bounded progress effects |
| 042 | Anatomy as a configurable construction system | Partial; spiritual body plans favor specific channels, establish links and contribute coordinated practice with recorded effects |
| 043 | Spiritual energies, fields, resonance and transformations | Existing prototype; full contract not yet reconciled |
| 044 | Realm mechanics: conventional progression plus genuine alternatives | Existing prototype; full contract not yet reconciled |
| 045 | Bottlenecks, quality and breakthrough pipeline | partially-written — preparation, structural burden and recorded trial costs |
| 046 | Spiritual experience, mind, learning and mastery | Existing prototype; full contract not yet reconciled |
| 047 | Open-ended technique invention, manuscript engineering and research | Partial. Scheduled invention composes a form and seeds research. Independent trials use reserved accessible sources and submit positive or negative evidence. Reviewed findings can be published on a local folio and read through archive desk bookings. Broader codification paths remain. |
| 048 | Seclusion, schedules, spiritual conditions and immortality | partially-written — practice slots, seclusion exclusion and interruption |
| 049 | Special gifts, curses, bloodlines and unusual cultivation | Existing prototype; full contract not yet reconciled |
| 050 | Inner worlds, domains, Heavenly Dao and spiritual frontiers | Partial; advanced cultivators can establish inner worlds with bounded reserves, channel transfers, ecological upkeep and recorded practice |
| 051 | Spiritual encounters and nonviolent utility | Existing prototype; full contract not yet reconciled |
| 052 | Geography, procedural generation, climate and travel | Existing prototype; full contract not yet reconciled |
| 053 | Household, life cycle, education and mortal opportunities | Existing prototype; full contract not yet reconciled |
| 054 | Spiritual ecology, beasts and living resources | Partial; habitat population, reproduction, loss, disturbance, adjacent migration, material shedding and environmental conditions are recorded yearly and linked to observational studies; detailed food webs remain |
| 055 | Materials, grades, production, alchemy and medicine | Existing prototype; full contract not yet reconciled |
| 056 | Artifact engineering, formations, talismans and spiritual infrastructure | Partial; formation construction, maintenance and talisman inscription use timed scribe work, shared material holds and interruption refunds. Formation work also settles treasury escrow and wages. New talisman batches retain actual reserved-input provenance. Shared artifact design, durability and upgrade contracts remain. |
| 057 | Exploration, hidden realms, inheritance sites and opportunities | partially-written - ruin discovery chance converges recent geomantic surveys, imprints, celestial observations and qi; source basis, local news, and last-holder technique-loss notices are retained; broader opportunity convergence remains |
| 058 | Economic foundations and specialization | Existing prototype; full contract not yet reconciled |
| 059 | Clans, sects, academies, guilds and organizations | Existing prototype; full contract not yet reconciled |
| 060 | Government, territories, law, diplomacy and culture | Existing prototype; full contract not yet reconciled |
| 061 | Individual decision-making across all systems | Existing prototype; full contract not yet reconciled |
| 062 | Observer CLI is the first actual user experience | Partial; summary, paginated research/reservation/crafting/expertise views, learning access histories, filtered people/town directories, watch metrics and public-care/provenance inspection added; broader query contract remains |
| 063 | Deferred player-facing design — preserve, do not implement in this writing sprint | Deferred per specification |
| 064 | Additional content packs and novel-derived design prompts | Partial. Save-scoped festival and hospitality definitions use a common bounded reader, persistent activation and observed simulation outcomes. |
| 065 | Implementation-first sprint instructions — highest authority for the next coding session | Existing prototype; full contract not yet reconciled |
| 066 | Civilization-wide discovery of cultivation and unknown realms | Existing prototype; full contract not yet reconciled |
| 067 | Cultivation quality, hidden levels, degradation and specialized progression | Existing prototype; full contract not yet reconciled |
| 068 | Martial arts curricula, personal styles and intellectual genealogy | Existing prototype; full contract not yet reconciled |
| 069 | Research institutions, experimental quality and transmission economics | partially-written - production, technique, curriculum, alchemy, talisman, forecast calibration and fauna ecology evidence projects with institution-backed mentor/apprentice teams, annual reservations and replacement cycles |
| 070 | Long-term spiritual eras, rare phenomena and world equilibrium | Partial; long cosmic turnings create recorded local field pressure and recovery alongside historical eras |
| 071 | Ancient immortals, long seclusion and spiritual identity continuity | Existing prototype; full contract not yet reconciled |
| 072 | Supernatural support systems and collective practice | Existing prototype; full contract not yet reconciled |
| 073 | Household budgets, daily routines and personal life | partially-written - existing household routines, service allocation and paginated public-care history |
| 074 | Social ties, values, personal development and cognitive contract refinements | Existing prototype; full contract not yet reconciled |
| 075 | Institutional traditions, founder legacies and internal administration | Existing prototype; full contract not yet reconciled |
| 076 | Political geography, law, public works and civic life | Existing prototype; full contract not yet reconciled |
| 077 | Economic edge cases, services and property | Existing prototype; full contract not yet reconciled |
| 078 | Ordinary technology, art, language, cultural change and historical memory | Partial; local scribes spend paper to preserve sourced disasters, festivals and memorials in dated chronicles |
| 079 | Geography, ecology, exploration and opportunity details | partially-written - ruin discoveries retain local convergence evidence; environmental and opportunity chains remain incomplete |
| 080 | Items, professions, spatial custody and preservation details | Existing prototype; full contract not yet reconciled |
| 081 | Observer data contract and the full inspection backlog | partially-written - inspection commands, watch metrics, filtered directories, paginated histories, craft/accounting provenance, treatment provenance, research studies, recipe checks, and reservation inspection |
| 082 | Individual and institutional counters, classifications and query semantics | Existing prototype; full contract not yet reconciled |
| 083 | Scheduling, deterministic execution, identity and storage refinements | partially-written - signed tick guard, bounded cascades, versioned work and shared practice reservations |
| 084 | Fine-grained edge-case acceptance register — preserve for later verification | Deferred per specification |
| 085 | Consolidated coverage and coding-agent reconciliation | Existing prototype; full contract not yet reconciled |
| 086 | Foundation architecture, perfection, debt and consolidation | partially-written — six designs, reconstruction, upkeep, consolidation and qi obligations |
| 087 | Composite arts, curriculum ecosystems and skill expression | partially-written — trials, codification, constituent lineage, sect curricula |
| 088 | Identity continuity, mortal anchors and ancient lives | Partial; mortal household, place and vocation anchors support continuity; long-lived people record event-backed life chapters and selective recollections |
| 089 | Environmental knowledge, tribulation byproducts and rare opportunity convergence | partially-written - local imprints, decaying residue, field signals, study, custodial residue, and evidence-backed convergent ruin discoveries |
| 090 | Spiritual ecology, depletion, pollution and long-cycle recovery | Partial; funded restoration spends materials and tools, reduces habitat disturbance and contributes field recovery alongside existing pollution and population histories |
| 091 | Karma, heavenly recognition, ascension and information limits | Existing prototype; full contract not yet reconciled |
| 092 | Spiritual residues, recovery, and unorthodox traditions | Existing prototype; full contract not yet reconciled |
| 093 | Teaching gatherings, collective insight and scholarly institutions | partially-written — funded sect curricula and evidence based attendance |
| 094 | Shared profession contract and progression | partially-written - commissioned local work, workshop operator attribution, paginated expertise, service lots, recipe compiler, and reservation-aware technique practice |
| 095 | Alchemy: fictional material science, medicine products and recipe lineages | partially-written - fixed formulas, finite herb inputs, batch quality, consumption provenance, dated expiry loss and stock accounting audit |
| 096 | Talisman engineering and symbolic inscription science | partially-written - finite materials, batch power, use records, input provenance, dated expiry loss and stock accounting audit |
| 097 | Formations as supernatural civil engineering | partially-written - construction, operation, maintenance, failure notices, geomantic siting, and research links between site-fit and output |
| 098 | Artifact refinement, material engineering and living treasures | Partial; artifacts can be forged, repaired, infused with traceable beast material, and progress through resonance-backed living-treasure stages with dated use and provenance; material engineering breadth remains |
| 099 | Spiritual agriculture, botany, husbandry and resource stewardship | Partial; medicinal herbs and spirit-beast habitats have renewable population/harvest histories, local condition snapshots, naturally shed material stock balances, and research links; broader agriculture and husbandry remain |
| 100 | Beast husbandry, symbiosis and nonhuman cultivation professions | Partial; professional keeper care, companion bonds, herb dispersal, recruitment benefits, four species disciplines and pathfinding guidance have dated records; broader nonhuman professions remain |
| 101 | Spiritual medicine, condition research and care institutions | Partial; treatment provenance, outcome studies and dose-funded clinic follow-ups are recorded; follow-ups extend protection against recurrence in the simulation; broader care institutions remain |
| 102 | Inscription, languages, translation, calligraphy and scripture engineering | Partial; regional scripts, proficiency, translations, calligraphic editions and scholarly annotations affect archive study with dated provenance and material costs; broader inscription engineering remains |
| 103 | Divination, geomancy, astronomy and fictional instruments | partially-written - observatory calendar and climate forecasts, forecast calibration research, traceable planning, periodic geomantic surveys, formation siting and operation research |
| 104 | Puppets, constructs, automation and artificial spiritual life | Partial; civic constructs inspect and service core, actuators and sensors with finite fittings, wear, downtime and condition-dependent operations; broader artificial life remains |
| 105 | Spiritual cuisine, beverages, textile arts, music and other ordinary professions | Partial; commissioned food, infusions, textiles and instruments use finite inputs, qualified operators, equipment and dated service lots; festivals consume available cultural goods for cohesion benefits; wider demand remains |
| 106 | Spatial engineering, architecture, logistics and service infrastructure | Partial; regional depots consume local folded cases for temporary, pollution-sensitive storage capacity with equipment-use provenance; broader spatial infrastructure remains |
| 107 | Cross-profession invention, standards and production networks | Partial. Interdisciplinary review, research funding and versioned compilation are connected. Viable commissions record input shortages that influence next-year production priority, workshop-market demand and freight eligibility. |
| 108 | Everyday objects, social rituals and small opportunities | Partial; durable object production, upkeep and inheritance now include scheduled wills with reserved paper and steward time. Documented cash shares and named objects settle through existing estate and custody paths with causal history. |
| 109 | Cross-system causal chains and failure propagation | Partial. Incident records and object custody and condition notices interrupt dependent work. Organization dissolution now schedules versioned notices for formation construction, maintenance and talisman commissions, releasing reserved materials and funds through ordinary work settlement. Broader propagation remains. |
| 110 | Additional future acceptance register and operational limits | Deferred per specification |
| 111 | Coding-agent integration and autonomous expansion authority | Existing prototype; full contract not yet reconciled |

## Current source notes

### Additional writing pass

- Added resident petitions, council responses and policy application with motion and emergency precedence.
- Added local case-law publication and bounded citations in civil hearings.
- Added public housing leases, occupancy, rent payments and arrears.
- Added tenant-funded crop-loss mutuals with proportional payouts and reserve accounts.
- Added explicit causal links from petitions to civic projects and an observer query.
- Added authored cultural works and festival performances.
- Added typed work-order payload validation and an opt-in loopback advisor adapter.
- Added escrowed manufactured-goods shipments, project payroll, and physical archive loans.
- Verification remains deferred. These additions are untested and broader specification coverage remains partial.

- Scheduler code: `mandate_sim/runtime/scheduler.py`.
- World integration and observer commands: `mandate.py`.
- Within-year day advancement dispatches the durable event queue but does not run annual ecology, population or institutional phases between ticks. The recurring scheduler and annual loop have not yet been connected to every periodic subsystem.
- New implementation is unverified by design until the user requests the deferred verification phase.


### Shared annual labor accounting source batch

- Added immutable annual person capacity snapshots for the elapsed year, merging overlapping reservation intervals and clipping early releases. Annual production uses aggregate available worker-years; ordinary household wages use the same snapshot. Scheduled work payments retain their existing settlement paths.
- Added settlement observer totals for reserved and available labor days. Existing history is retained; tables are created additively on first new annual settlement.
- Source only: no tests, simulations, benchmarks or profiling run. Further reconciliation remains: historical reservation extensions, sub-worker production rounding, and other annual profession consumers. Full specification coverage remains incomplete.

- Labor follow-up: reservation deadline revisions now contribute only their effective time segments, excluding gaps before late extensions. Household wage fractions aggregate before coin rounding. Added dated household wage/dependent/tax records and a payroll closure guard against repeated annual payment. Changes remain untested; production rounding and remaining annual profession consumers are outstanding.

- Extended shared capacity into annual workshop production: operators use their elapsed-year availability instead of a boundary-only active reservation check. Added dated integer capacity settlement with fractional carry for workshop batches and settlement professions, preserving small contributions across periods. Historical reservation revision reads now exclude irrelevant released reservations. No execution verification performed. Remaining continuation: settle scheduler events before immutable labor snapshots and reconcile other annual profession consumers.

- Annual settlement now drains due scheduled work before freezing labor availability. Medicine preparation, treatment and follow-up share a dated healer service budget with explicit provider records.
- Artifact forging and repair now use timed artisan work, municipal and workshop escrow, wages, completion-only output, observer history and sponsor-dissolution interruption.
- Alchemy brewing now uses timed paid work with reserved herbs and tools. Completed or failed batches retain their inputs and assign brewing load to the next unsettled spiritual-field cycle.
- Alchemy work now holds a versioned field dependency; incompatible field changes interrupt it through the existing causal notice path and normal escrow settlement.
- Farm histories now retain field condition, pollution, water shortage, harvest adjustment and soil burden. Herb histories retain field conditions, natural growth and pollution losses.
- Leased farm plots now retain the tenant household's actual available farmer-days and use them only for the plot-management bonus; settlement food output continues to use the aggregate shared labor snapshot.
- Source only; no tests, simulations, benchmarks or profiling were run. Remaining reconciliation includes tenant labor, other annual profession consumers, broader environmental production dependencies and additional scoped notifications.
