# Mandate of Eternity progress

See [IMPLEMENTATION_REQUIREMENTS.md](IMPLEMENTATION_REQUIREMENTS.md) for the source-line reconciliation index. Individual units still require evidence and may need further decomposition.

Master specification is the Expanded(1)(3) Library document. Existing source and IMPLEMENTATION_CHECKLIST.md provide implementation notes. A checked item requires its complete source contract to be reconciled. Verification and player-facing work remain deferred as specified.

## Implementation plan

The current code has SQLite save migrations, an annual simulation loop, a persistent day scheduler, versioned work and reservations, and an observer CLI. Population, cultivation, economics, institutions and historical reporting already use those foundations. Most domain systems still mix yearly calculations with timed work. The checklist tracks source evidence, and all 111 sections still require section-level reconciliation.

| Order | Existing foundation | Work remaining |
| --- | --- | --- |
| 1 | Feature migrations, scheduler phases, work settlement, causal links | Finish interrupted migrations, settle late boundary events, and connect changed resources, facilities and custody to work interruption. Keep legacy saves additive. |
| 2 | Event histories, annals, archive exports, watches | Resolve archived records through the observer, improve causal inspection and distinguish personal knowledge, public records and authoritative state. |
| 3 | Markets, workshops, service lots and civic budgets | Share material custody and reservation contracts across producers and services. Expand funded facilities, travel capacity and access outcomes. |
| 4 | Genealogy, schools, livelihoods, beliefs and goal scoring | Expand timed life and learning activities, durable commitments, local knowledge, and consequences that propagate across households and organizations. |
| 5 | Realms, foundation designs, channels, techniques and research | Complete alternative advancement, technique composition and transmission, research prerequisites, and energy and resource settlement across domains. |
| 6 | Climate, habitats, geography, ruins, institutions and eras | Connect environmental recovery, exploration, political decisions and institutional succession to recorded evidence, resource costs, and downstream effects. |
| 7 | Existing observer commands, civic festival packs and requirement index | Expand validated content support, finish observer and configuration contracts, and reconcile groups A–L requirement by requirement. Keep acceptance runs and player-facing work in their deferred phase. |

For each batch, follow the normal execution path from eligibility and reservation through settlement or interruption to the observer query. Record checklist evidence at that boundary.

### Sprint assessment

Starting inventory is 37,613 physical production Python lines across 239 files in the entry point and package. Estimated source coverage is 40–65%, with low confidence. The current implementation likely needs another 10,000–30,000 physical lines, or roughly 25–75 active hours if the earlier 400 lines/hour planning assumption holds. Line count and throughput are budgeting assumptions, and coverage is a separate judgment based on source paths. No full specification section is marked reconciled.

This pass ended at 38,061 physical lines across 243 production Python files. Source batches are recorded below. The coverage estimate remains 40–65%, and the remaining size and time are too uncertain to narrow from this pass alone. Save migrations and behavior await the deferred verification phase.

| Groups | Source already in place | Priority gap or integration |
| --- | --- | --- |
| A, B, C | SQLite feature migrations and stable IDs, seeded world and real kinship, day scheduler, annual phases, read-only command registry | Bring more annual work under timed reservations and dependency changes. Keep aggregate processes annual where detailed events add no useful state. |
| D, E, F | Channel accounting, multiple foundations, progression, technique forms, staged research, provenance, copies and alternate disciplines | Unify cost and access checks for practice, advancement and transfer. Expand genuinely discoverable progression and connect alternative techniques to actual practice and research outcomes. |
| G, H | Craft recipes and lot provenance, civic services, funded work, logistics, artifacts, formations and spiritual ecology | Finish interrupted commission inventory work first. Join finished-goods demand to restocking and transport, then expand maintenance and environmental inputs through existing job and provenance contracts. |
| I, J | Membership, law, household and educational routines, social scoring, scoped beliefs, optional advice | Convert selected school, teaching and community actions to durable commitments. Give autonomous choices local eligibility and observed consequences through existing executors. |
| K, L | Direct inspection, watches, archive queries, rule profiles and festival packs | Add observer coverage alongside each system. Expand pack support after stable domain contracts exist and reconcile all 111 sections through the existing index, preserving the deferred sections. |

The code has overlapping close paths for commissions and older modules that draw material directly from stock. Consolidate commission settlement first and leave completed historical orders untouched. The immediate queue is commission inputs and equipment, then continuity of institutional services when premises or participants become unavailable, followed by cultivation and learning as in the implementation plan.

- [ ] 001 Goal and modes
- [ ] 002 Canonical conventions and initial configuration
- [ ] 003 Module boundaries and runtime ownership
- [ ] 004 Event-driven time and deterministic execution
- [ ] 005 Authoritative state and database contract
- [ ] 006 Transaction and integrity contracts
- [ ] 007 Historical archive and lifecycle storage
- [ ] 008 World generation and exploration
- [ ] 009 Population and genealogy
- [ ] 010 Household, health and ordinary life
- [ ] 011 The world has hidden but consistent spiritual laws
- [ ] 012 Spiritual anatomy and attribute contract
- [ ] 013 Realms, paths, lifespans and breakthrough outcomes
- [ ] 014 Roots, gifts, bloodlines, Dao and supernatural specialties
- [ ] 015 Technique representation: an executable fictional design, not a name
- [ ] 016 Research, experimentation, invention and evolution
- [ ] 017 Deferred worked acceptance scenario: a real 5,000-year intellectual lineage
- [ ] 018 Fictional combat and technique interactions
- [ ] 019 Cosmology, fate, karma, soul and ascension
- [ ] 020 Material properties, renewable and finite resources
- [ ] 021 Shared profession and crafting engine
- [ ] 022 Artifact lifecycle and supernatural infrastructure
- [ ] 023 Spiritual ecology, species, beasts and environmental change
- [ ] 024 Ruins, secret domains and archaeology
- [ ] 025 Organizations, clans and mega-sects
- [ ] 026 Political geography, mortal states and immortal relations
- [ ] 027 Economy, markets, currencies and logistics
- [ ] 028 Culture, law, religion, language and ordinary technology
- [ ] 029 Persistent mind and local cognition
- [ ] 030 Shared LLM service, scheduling and replay
- [ ] 031 CLI and query contract
- [ ] 032 Metrics, counters and definitions of quality
- [ ] 033 Configuration, modding, setup and usability
- [ ] 034 Foundation packages — implementation-only now
- [ ] 035 Full implementation dependency backlog
- [ ] 036 Deferred acceptance and regression matrix — do not execute in writing sprint (deferred by specification)
- [ ] 037 Coverage index — all seventy previously identified project areas
- [ ] 038 Coding agent handoff — superseded by section 65
- [ ] 039 Final design decisions and remaining uncertainties
- [ ] 040 Unified cultivation state, advancement and progression contracts
- [ ] 041 Root, talent, physique and development genetics
- [ ] 042 Anatomy as a configurable construction system
- [ ] 043 Spiritual energies, fields, resonance and transformations
- [ ] 044 Realm mechanics: conventional progression plus genuine alternatives
- [ ] 045 Bottlenecks, quality and breakthrough pipeline
- [ ] 046 Spiritual experience, mind, learning and mastery
- [ ] 047 Open-ended technique invention, manuscript engineering and research
- [ ] 048 Seclusion, schedules, spiritual conditions and immortality
- [ ] 049 Special gifts, curses, bloodlines and unusual cultivation
- [ ] 050 Inner worlds, domains, Heavenly Dao and spiritual frontiers
- [ ] 051 Spiritual encounters and nonviolent utility
- [ ] 052 Geography, procedural generation, climate and travel
- [ ] 053 Household, life cycle, education and mortal opportunities
- [ ] 054 Spiritual ecology, beasts and living resources
- [ ] 055 Materials, grades, production, alchemy and medicine
- [ ] 056 Artifact engineering, formations, talismans and spiritual infrastructure
- [ ] 057 Exploration, hidden realms, inheritance sites and opportunities
- [ ] 058 Economic foundations and specialization
- [ ] 059 Clans, sects, academies, guilds and organizations
- [ ] 060 Government, territories, law, diplomacy and culture
- [ ] 061 Individual decision-making across all systems
- [ ] 062 Observer CLI is the first actual user experience
- [ ] 063 Deferred player-facing design — preserve, do not implement in this writing sprint (deferred by specification)
- [ ] 064 Additional content packs and novel-derived design prompts
- [ ] 065 Implementation-first sprint instructions — highest authority for the next coding session
- [ ] 066 Civilization-wide discovery of cultivation and unknown realms
- [ ] 067 Cultivation quality, hidden levels, degradation and specialized progression
- [ ] 068 Martial arts curricula, personal styles and intellectual genealogy
- [ ] 069 Research institutions, experimental quality and transmission economics
- [ ] 070 Long-term spiritual eras, rare phenomena and world equilibrium
- [ ] 071 Ancient immortals, long seclusion and spiritual identity continuity
- [ ] 072 Supernatural support systems and collective practice
- [ ] 073 Household budgets, daily routines and personal life
- [ ] 074 Social ties, values, personal development and cognitive contract refinements
- [ ] 075 Institutional traditions, founder legacies and internal administration
- [ ] 076 Political geography, law, public works and civic life
- [ ] 077 Economic edge cases, services and property
- [ ] 078 Ordinary technology, art, language, cultural change and historical memory
- [ ] 079 Geography, ecology, exploration and opportunity details
- [ ] 080 Items, professions, spatial custody and preservation details
- [ ] 081 Observer data contract and the full inspection backlog
- [ ] 082 Individual and institutional counters, classifications and query semantics
- [ ] 083 Scheduling, deterministic execution, identity and storage refinements
- [ ] 084 Fine-grained edge-case acceptance register — preserve for later verification (deferred by specification)
- [ ] 085 Consolidated coverage and coding-agent reconciliation
- [ ] 086 Foundation architecture, perfection, debt and consolidation
- [ ] 087 Composite arts, curriculum ecosystems and skill expression
- [ ] 088 Identity continuity, mortal anchors and ancient lives
- [ ] 089 Environmental knowledge, tribulation byproducts and rare opportunity convergence
- [ ] 090 Spiritual ecology, depletion, pollution and long-cycle recovery
- [ ] 091 Karma, heavenly recognition, ascension and information limits
- [ ] 092 Spiritual residues, recovery, and unorthodox traditions
- [ ] 093 Teaching gatherings, collective insight and scholarly institutions
- [ ] 094 Shared profession contract and progression
- [ ] 095 Alchemy: fictional material science, medicine products and recipe lineages
- [ ] 096 Talisman engineering and symbolic inscription science
- [ ] 097 Formations as supernatural civil engineering
- [ ] 098 Artifact refinement, material engineering and living treasures
- [ ] 099 Spiritual agriculture, botany, husbandry and resource stewardship
- [ ] 100 Beast husbandry, symbiosis and nonhuman cultivation professions
- [ ] 101 Spiritual medicine, condition research and care institutions
- [ ] 102 Inscription, languages, translation, calligraphy and scripture engineering
- [ ] 103 Divination, geomancy, astronomy and fictional instruments
- [ ] 104 Puppets, constructs, automation and artificial spiritual life
- [ ] 105 Spiritual cuisine, beverages, textile arts, music and other ordinary professions
- [ ] 106 Spatial engineering, architecture, logistics and service infrastructure
- [ ] 107 Cross-profession invention, standards and production networks
- [ ] 108 Everyday objects, social rituals and small opportunities
- [ ] 109 Cross-system causal chains and failure propagation
- [ ] 110 Additional future acceptance register and operational limits (deferred by specification)
- [ ] 111 Coding-agent integration and autonomous expansion authority

## Current batches

- [x] Wire archive service capacity and bookings into reading and loans.
- [x] Add school applications, attendance and funded meals for present pupils.
- [x] Add ordinary craft outputs and durable school, civic and household purchases.
- [x] Add civic hall bookings for hearings, petitions and festivals.
- [x] Add local craft standards, lot inspection and input certification citations.
- [x] Add civic construction phases, material custody and abandoned-site salvage.
- [x] Link shipment transitions to documented causes.
- [x] Add funded household hospitality and relationship effects.
- [x] Add voluntary guild design rights, recognition and license payments.
- [x] Add durable-object custody, succession, relocation and reuse.
- [x] Add documentary craft comparisons and research evidence.
- [x] Add municipal household advances and repayment.
- [x] Add versioned school curricula, pupil assignments and transfer credit continuity.
- [x] Add funded civic hall and trade-school operations and caretaker capacity.
- [x] Add versioned work dependency notifications for retired curricula and relocated or deceased workers.
- [x] Add staffed waystation lodging paid from study-journey funds.
- [x] Add municipal service appropriations and refunds.
- [x] Release production and lecture escrow when work closes.
- [x] Add funded ordinary-goods warranties and repair claims.
- [x] Add additional foundation families and persistent external support links.
- [x] Add versioned foundation research, local transmission and adoption work.
- [x] Add funded documentary colloquia with independent teaching evidence.
- [x] Register courtesy names and titles against documented events and include them in person searches.
- [x] Fund staffed granaries and connect operations to food storage.
- [x] Add persistent civic hall queues with dated priority and service outcomes.
- [x] Snapshot production design authorization at commission time.
- [x] Schedule foundation-design lessons with reserved student and teacher time.
- [x] Connect household joineries to funded civic construction orders and installations.
- [x] Schedule cross-discipline ordinary craft lessons from completed work with reserved participant time.
- [x] Propagate relocation and death notices to work involving secondary reserved participants.
- [x] Record civic facility condition changes and unavailable services with causal links.
- [x] Add defined read-only person, organization and technique counters with distinct ancestry semantics.
- [x] Record world namespaces and fork ancestry, and guard save copies against insufficient disk space.
- [x] Add funded local family reunions with recorded kinship, optional heirlooms and relationship effects.
- [x] Settle depot overflow when temporary storage capacity expires, recording returns and losses.
- [x] Expose separate personal knowledge and institutional custody views.
- [x] Add non-destructive checksummed historical exports and event archive references.
- [x] Add validated, persistent civic festival content packs and activation controls.
- [x] Schedule approximate rediscovery of lost ordinary craft designs from surviving school objects.
- [x] Schedule short school tutoring sessions with pupil reservations and actual learning gains.
- [x] Release secondary teaching reservations at the exact work closure tick.
- [x] Schedule preventive civic repairs with tool and coin escrow, partial settlement and causal condition records.
- [x] Interrupt facility-specific repair work through scheduled closure notifications.
- [x] Publish civic closures as source-linked local notices for courier transmission.
- [x] Retain fork ancestry across successive world copies.
- [x] Add observer-limited social predictions with per-target error correction and recorded outcomes.
- [x] Record initial foundation alternatives, eligibility, costs and selected design.
- [x] Budget optional advisor requests by world year and persist provider outcomes.
- [x] Schedule paid household object repairs with material custody and refund on interruption.
- [x] Drain same-boundary notifications before snapshots, including custody and condition changes that interrupt object-dependent work.
- [x] Share tracked workshop-material reservations across household repairs, craft reconstruction and school tutoring, with unused material returned on interruption.
- [x] Apply recorded access policies to civic hall bookings, trade-school instruction and tutoring, waystation lodging and granary protection.
- [x] Rotate staffed school places across enrolled pupils and record capacity cancellations in attendance history.
- [x] Resolve verified archived events and provide a combined live and archived timeline.
- [x] Queue optional advisor requests and process them outside annual world transactions.
- [x] Reserve workshop stock and manufactured inputs for public commissions. Settle materials, equipment and wages through one close path, and exclude reserved stock from public allocations.
- [x] Bind new tutoring sessions to their actual venues. Propagate unsafe premises and school leadership changes to affected reservations, then allow interrupted pupils to reapply.
- [x] Record material shortages for otherwise eligible commissions and give the missing intermediates priority in the next production year.
- [x] Schedule local cultivation teaching and live apprenticeship through the shared work executor, reserve both participants, and cite the actual teacher on successful acquisition.
- [x] Schedule manuscript study against a specific dated copy and recheck membership, custody and technique compatibility before granting knowledge.
- [x] Feed recorded commission shortages into workshop-market demand and road freight eligibility, with a bounded price contribution and an observer history.
- [x] Execute personal technique invention as scheduled work. Reserve practice time and optional paper, recheck parent mastery, and record failed trials or a source-linked new technique.
- [x] Compose a personal invention's form at codification and seed replication research from high-coherence trials with a direct work citation.
- [x] Bring stored plant inputs under the same commission hold and refund contract as workshop stock. Settle public service effects and lot usage in one transaction.
- [x] Schedule independent technique replications against real personal knowledge, a reserved manuscript, or a booked instructor. Record positive and negative practice outcomes as project evidence.
- [x] Publish reviewed replication findings in the local archive when a readable copy and paper are available. Record readership through fulfilled desk bookings without awarding duplicate techniques.
- [x] Extend data-only packs to household hospitality. Customs use local policy, relationship eligibility, food, coins and available prepared dishes, with dated visits retaining the selected custom.
- [x] Dispatch new folio returns on the day scheduler, with relocation delays and annual fallback for older loans and failed wakes.
- [x] Record facility access changes at the current tick and reevaluate affected tutoring reservations through the scheduler.
- [x] Schedule documented household wills with reserved paper and steward time. Settle cash bequests and named durable objects through existing estate and custody paths, preserving ordinary inheritance for remaining assets.
- [x] Extend shared material holds to municipal ore and tools. New civic repairs use the common escrow while older saved repairs retain their original settlement path.
- [x] Replace instant formation maintenance with reserved scribe work, municipal materials and funded wages. Recheck the formation and sponsoring sect before repair, refund interrupted orders, and expose work history through the observer. Annual service yields use the next annual integrity snapshot.
- [x] Schedule formation construction with a unique pending site, architect reservation, municipal material holds and treasury escrow. Create the formation only at completion and retain existing formations and maintenance history.
- [x] Schedule talisman inscription using the same municipal, herb-storage and workshop holds. Completed batches cite their actual inputs; interrupted inscription returns them and creates no usable stock. Existing batch use and expiry remain intact.
- [x] Dispatch new manufactured-goods arrivals through the persistent day scheduler with road-dependent travel time, bounded delays, escrow settlement and annual fallback for legacy or failed wakes.
- [x] Publish source-linked organization dissolution notices to pending formation construction, maintenance and talisman work. Matching work versions close through the normal settlement path and release their reserved supplies and funds.
- [x] Schedule ecological restoration with steward time, wood, municipal tools and treasury escrow. Completion records habitat relief, credits the next unsettled field cycle and pays the worker; interruption refunds the held inputs and funds.
- [x] Reschedule delayed freight and folio returns after annual recovery of failed or cancelled wakes, preventing stale wake retries from advancing the same delayed obligation again.
- [x] Freeze elapsed-year labor only after due scheduler work has settled, then use the same availability snapshot for settlement professions, workshops and household payroll with fractional carry.
- [x] Reconcile medicine preparation, treatment and clinic follow-ups against one dated healer service budget, retaining the worker on every fulfilled service.
- [x] Replace instant artifact forging and repairs with paid timed commissions, shared material custody, sponsor interruption and completion-only creation.
- [x] Replace instant alchemy brewing with paid timed work, reserved herb and tool inputs, completion provenance and next-cycle spiritual-field effects.
- [x] Bind active alchemy work to versioned field condition and taint limits so a field-regime notice can interrupt the batch and refund its escrow.
- [x] Record field pollution and water stress in farm output and soil histories, and record pollution-limited herb growth alongside yearly gathering.
- [x] Attribute each leased plot's management benefit to the tenant household's reservation-aware farmer-days without duplicating the settlement food labor calculation.
- [x] Convert annual service counters into cross-domain person-day claims, preventing medical, scholarly, civic, school, apprenticeship and archive services from independently consuming the same remaining days.
- [x] Mark separately paid civic-operation claims and remove those days from ordinary household payroll while retaining unpaid professional services in ordinary wages.
- [x] Bind observatory reviews and geomantic surveys to one scholarly field-service budget with alternate local surveyors and recorded providers.
- [x] Record annual apprenticeship teaching and study capacity, pause under-resourced training, and expose dated training years through person and settlement inspection.
- [x] Reconcile staffed school instruction, civic facility operation, archive circulation, calligraphic restoration and scripture annotation with the shared service-day ledger.
- [x] Bind artifact refinement to field condition and taint, then record its pressure in the next unsettled field cycle.
- [x] Replace instant public folio copying with scheduled archivist work, held paper, source revalidation, normal refunds, organization and person notices, and library-stewardship interruption.
- [x] Fund and staff dispensary operations with reservation-aware healer capacity, paid-service wage offsets, access policies, recorded service slots and scheduled preventive-repair eligibility.
- [x] Feed operating dispensary capacity into medicine preparation, treatment and follow-up while retaining a bounded home-care baseline when public access is unavailable.
- [x] Add annual archive storage capacity and conservative folio rotation that protects loans, bookings and transit, retains retirement history, and never removes the final source when no viable manuscript survives.
- [x] Make medicine preparation, treatment and follow-up consume one shared dispensary admissions ledger with recorded access decisions instead of each reusing the full clinic slot count.
- [x] Require an available active research member for project review and defer the deadline when no member has remaining person-day capacity.
- [x] Make clinical, herb, formation, forecast and fauna evidence analysis consume one shared research-analysis budget, retaining the actual analyst on every accepted observation.
- [x] Reconcile cultural composition, festival performance, archaeological interpretation and spirit-beast husbandry with shared annual person-days and alternate qualified providers.
- [x] Reconcile chronicle authorship, field-instrument surveys and construct installation with shared archive, scholarly and artisan service budgets.
- [x] Make petition filing and review, civic-bloc founding and voting, civil mediation and appellate review share one bounded civic-deliberation labor budget.
- [x] Bring local civic chronicles into archive custody with condition decay, bounded capacity, conservative age-based rotation, saved history and readable-state enforcement.
- [x] Add archive-reading access policy to staffed Trade Schools, inheriting instruction restrictions by default and retaining per-booking allow or deny decisions.
- [x] Claim named tenant-farmer management time before harvest, retain the provider and prevent later annual services from reusing the plot's occupied person-days.
- [x] Settle household workshop production before payroll, claim the proprietor's business time as separately compensated, and make repeated production calls idempotent.
- [x] Make independent craft comparisons share research-analysis capacity and make standard adoption, lot certification and revision share a bounded quality-inspection budget.
- [x] Reconcile reopened-school teacher appointments and lost-mentor apprentice transfers with school-instruction and apprenticeship-teaching capacity, preserving paid appointment claims and replacement mentors.
- [x] Make guild credential recognition consume guild-leader administration capacity, deferring recognition when the receiving guild cannot staff its review.
- [x] Reconcile sect offices, leadership ballots and sponsorships with sect-administration capacity, recording actual office holders and electors.
- [x] Reconcile diplomatic missions and federation sessions with envoy, representative and regional-administration capacity, deferring unsupported sessions.
- [x] Reconcile cultivation tournament organization with a bounded paid tournament-administration service and preserve the named organizer.
- [x] Make cross-guild process-design recognition and licensing consume receiving-guild administration capacity with a recorded approving leader.
- [x] Reconcile ancestral-hall tutor recruitment and annual lessons with shared ancestral-instruction capacity, retaining named tutors on enrollment and lesson records.
- [x] Reconcile road and ferry upkeep with shared transport-maintenance labor, recording named workers and reducing wear only when capacity is available.
- [x] Reconcile civil-defense upkeep with shared maintenance labor, requiring a named local worker before funded repairs and recording the service.
- [x] Reconcile emergency shelter placement with shared relief-service labor, retaining the named provider and preventing unsupported placements.

Current continuation point: continue stage 7 cross-domain reconciliation. The shared labor contract now includes timed reservations, annual person-day claims, paid-service wage offsets and provider histories across medicine, scholarship, schools, apprenticeships, civic facilities, archives, research, culture, archaeology, husbandry, farming, household workshops, guilds, sects, diplomacy, federations and civic deliberation. Artifact, alchemy and folio-copy commissions use timed work and shared escrow. Dispensaries have funded operations; folios and civic chronicles have long-term archive capacity settlement. Next reconcile remaining annual profession consumers, additional facility policies, and broader scoped dependency notices. This pass added source implementations only; no tests, simulations, benchmarks or profiling were run.
- [ ] Extend timed work beyond ordinary craft, civic maintenance and school tutoring. Annual phases still own many activities.
- [ ] Expand content-pack support beyond civic festivals.
- [ ] Reconcile remaining facility service types, booking policies and access contracts.
- [ ] Extend archive handling beyond folios and civic chronicles to the remaining historical record types. Event exports retain live originals.
- [ ] Reconcile the remaining shared profession and inventory contracts across domains.
- [ ] Extend scoped causal notifications beyond person, curriculum and civic facility closures.
- [ ] Reconcile remaining facility types, access and service contracts.
- [ ] Continue remaining shared contracts and domain integration.


### Shared annual labor accounting source batch

- Added immutable annual person capacity snapshots for the elapsed year, merging overlapping reservation intervals and clipping early releases. Annual production uses aggregate available worker-years; ordinary household wages use the same snapshot. Scheduled work payments retain their existing settlement paths.
- Added settlement observer totals for reserved and available labor days. Existing history is retained; tables are created additively on first new annual settlement.
- Source only: no tests, simulations, benchmarks or profiling run. Further reconciliation remains: historical reservation extensions, sub-worker production rounding, and other annual profession consumers. Full specification coverage remains incomplete.

- Labor follow-up: reservation deadline revisions now contribute only their effective time segments, excluding gaps before late extensions. Household wage fractions aggregate before coin rounding. Added dated household wage/dependent/tax records and a payroll closure guard against repeated annual payment. Changes remain untested; production rounding and remaining annual profession consumers are outstanding.

- Extended shared capacity into annual workshop production: operators use their elapsed-year availability instead of a boundary-only active reservation check. Added dated integer capacity settlement with fractional carry for workshop batches and settlement professions, preserving small contributions across periods. Historical reservation revision reads now exclude irrelevant released reservations. No execution verification performed. Remaining continuation: settle scheduler events before immutable labor snapshots and reconcile other annual profession consumers.

- Settled due scheduled events before immutable annual labor capture and reconciled medicine preparation, treatment and follow-up through one healer service ledger. Converted artifact and alchemy production into paid timed commissions with shared material escrow, normal interruption settlement and institutional dissolution notices. Scheduled brewing assigns field pressure to the next open cycle. Farm and wild-herb histories now retain field, pollution and water effects. No tests, simulations, benchmarks or profiling were run.

- Added cross-domain person-day claims on top of immutable labor snapshots. Medical care, astronomy, geomancy, civic caretaking, school instruction, apprenticeships and archive services now compete for remaining days. Separately paid service days reduce ordinary payroll; unpaid vocation services retain ordinary wages.
- Replaced annual instant folio copying with scheduled archive work. Paper is held and either consumed or returned, the source and consent are rechecked, and organization dissolution, author loss, library closure or steward succession close the work through the normal settlement path. Artifact work now also carries a versioned field dependency and next-cycle pressure.
- Annual service settlement now enforces dated activity capacity as well as shared remaining person-days at claim time. Source inspection only; verification remains deferred.
- 047, 069, 080, 109. Study, replication and archive copying share manuscript availability. New public copies bind the source edition and recheck charter permission. Dissolution notices also settle student and replication work. See manuscript-bookings MANUSCRIPT and institution-work-notices ORGANIZATION (written, source inspection only).
- 016, 047, 102. The preserve goal now books author time and paper, checks membership, mastery and previous date, refunds interruption and retains historical editions with known technique sections in manuscript-editions MANUSCRIPT. Existing copies keep unknown source fields until fresh writing (written, source inspection only).
- 016, 069, 094, 102. Funded sect research claims scholar time and issues a composed, dated manuscript. Restricted vault copies cite the exact edition, respect active holds and claim custodian labor for deposits, restoration and admissions. Reading also claims student time. See sect-research and sect-vault (written, source inspection only).
- 007, 016, 080. Archive storage rotation now checks for another readable source after each retirement, protects active copying and excludes closed archives and borrowed backups. Exchange selection excludes booked and loaned folios. See archive_storage.settle and libraries.arrange (written, source inspection only).
- 080, 102, 109. The shelved_folios view excludes copies held on loan or committed to couriers from admission, reproduction, translation, annotation and reporting. Older overlapping courier agreements check custody before consuming destination paper (written, source inspection only).
- 053, 077, 094, 102. Loans and on-site admissions use one funded school policy and one annual archive desk staffing claim, with reader time charged individually and denied requests recorded. archive-bookings LIBRARY shows dated staffing and capacity (written, source inspection only).
- 046, 069, 078, 102. Foreign script study requires an admitted reading and records the folio and proficiency change. Translation checks both scripts and advances beyond previously translated copies. Translation and replication reports consume archive labor and paper. See script-study PERSON and folio-translations FOLIO (written, source inspection only).
- 027, 077, 080, 102. Routed and older archive agreements share staff and paper settlement. Each routed advance records the leg and stall cause. Outcome rows distinguish fee refunds from completed copies, name the actual copyist and cite the event. See archive-exchange AGREEMENT (written, source inspection only).
- 016, 047, 081, 102. New manuscript, vault and public acquisitions cite the edition available at learning, following physical parent folios. Copying retains the recorded original script. Knowledge provenance shows stable author and writing date. Historical origins without evidence stay unknown (written, source inspection only).
- 004, 006, 083, 109. Restored the persisted slot to tasks.Order and validate typed context on dispatch. Revisions now carry all participant deadlines. Settlement releases outstanding work reservations at the closure tick. Day advances drain reconciliation consequences before committing the clock (written, source inspection only).
- 004, 006, 083. Manual retry, cancellation and lifespan reconciliation use immediate transactions and persist per-event intervention history with prior and resulting states, attempt counts and scheduled deadlines. See schedule-changes and causes EVENT (written, source inspection only).
- 076, 094, 106. Civic construction payroll now selects workers with remaining annual person-days and records each paid project worker as a distinct shared-labor claim. Existing project wage and refund records remain the payroll and observer history. Source inspection only; no tests or benchmarks run.
- 080, 094, 106. Regional depot upkeep now requires an available named keeper's annual service slot. Unstaffed depots accrue additional wear and cannot perform the ordinary wood repair; staffed upkeep claims person-days and continues to use existing condition and cargo-loss histories. Source inspection only; no tests or benchmarks run.
- 080, 094, 106. Depot storage and relief operations now require the same year's keeper claim. Newly built depots can claim their first service slot before operating; unattended sites retain inventory but cannot actively move it. Source inspection only; no tests or benchmarks run.
- 081, 094. Warehouse inspection now shows the recent named stewardship claims used to authorize active depot operations. Source inspection only; no tests or benchmarks run.
- 080, 094. Depot keeper selection now excludes active illness and absence, and stewardship replaces an incumbent who cannot serve locally before assigning labor. Source inspection only; no tests or benchmarks run.
- 073, 076, 094, 106. Construction workers now receive project wages before household payroll and their paid days reduce ordinary earnings. Shortages, disasters and finished sites block new payroll. Partial crews install work in proportion to the remaining funded scope. Tournament prizes no longer count as organizer wages (source only, untested).
- 013, 040, 045, 067, 086. Higher realm attempts now use scheduled inner practice, a structural snapshot, channel escrow or slower preparation, hard gate rechecks and linked events. Work interruption clears the commitment. Existing preparation receives bounded credit. See breakthrough-plans PERSON and bottlenecks PERSON (source only, untested).
- 045, 067, 086, 089. Trial judgments now record the personal and field contributions, bounded protection, separate quality and severity draws, structural costs and nearby witnesses. A partial result confers a design-specific practice credit. A fracture requires repair and a deviation can trigger a heart trial. Graded outcomes retain the original two-state attempt history (source only, untested).
- 040, 042, 043, 048. Added a finite site reserve with carry, renewal adjusted for field health, elemental conversion losses and extraction pressure. Opening and refining channels and practicing regimens now draw against this reserve. Anatomy capacity is shared by deposits, escrow returns and obligations (source only, untested).
- 040, 043, 046, 067, 073, 094. Ordinary cultivation now consumes available days and finite ambient energy. Completed training gates gift, artifact, bloodline, formation, ritual, visitor and anatomy benefits. Services, workshops, production and payroll subtract the same time. Interrupted practice retains its expenditures. See practice-history PERSON (source only, untested).
- 040, 043, 050, 086. Channel-assisted practice now spends healthy reserve in proportion to training days and respects a reserve floor. Foundation upkeep records each channel debit. The energy-ledger query includes these costs and channel recharge. Inner-world transfers now use the same healthy-channel threshold throughout (source only, untested).
- 048, 067, 092, 095, 101. Added a unified condition view with spiritual burdens from incompatible practice, switching methods, tonic batches and structural fractures. Decay, mending, purification, tolerance and resistance affect distinct outcomes. The downloaded Expanded(1) file supplies the full text for truncated units where its section and line numbering agree with the repository index (source only, untested).
- 048, 077, 092, 101, 109. Spiritual care cases retain consent, visible symptoms, fallible hypotheses, wait reasons and referrals. Scheduled dual-participant appointments consume a real dispensary place and a reserved dose. Closure and access changes interrupt care and release unused supplies. See care-cases PERSON and clinic operations (source only, untested).
- 016, 069, 101, 107. Consented spiritual care outcomes now feed local studies through actual independent analysts, shared research labor, project evidence and ordinary review. Reviewed findings show sample size and uncertainty. Participating healers can apply promising findings to later assessments (source only, untested).
- 048, 071, 083. New Dao retreats book occupied site capacity, provisions, a method and optional sect access. Annual supply settlement supports finite pauses, purification, mastery, extended contemplation and refunds. Incoming obituaries are held until exit or expiry. Previous studies still resolve using their original terms (source only, untested).
- 046, 048, 072, 093, 109. New lectures book consenting learners at opening, hold paper for optional notes, recheck access and assess individuals. Guided groups reserve qi and time, settle departures independently and stop below minimum attendance. Unresolved questions can seed local studies. Existing lectures retain legacy admission behavior (source only, untested).
- 045, 067, 086, 109. Structural work now records prior design, realm, revision, support objects, invested progress and partial refunds. Loss of external support prompts an eligible replacement or reconstruction. An underfunded essential repair can use extra time. Current ownership and condition are checked again at settlement (source only, untested).

- Stability fixes. Repaired multiline SQL string syntax errors in `mandate_sim/institutions/research_partnerships.py` (lines 183, 188, 211) and duplicate `else:` block in `mandate_sim/research.py` (lines 830–854). Resolved shadowed `profile` CLI handler in `mandate.py` (added `benchmark` alias and routed setting-profile subcommands cleanly), removed duplicate `decision_broker` import, and hoisted late stdlib imports. Static `ast.parse` passes across all 285 `.py` files (source only, untested).
- 011. Added hidden deterministic world spiritual law graph (`world_laws`), local discovered principles (`discovered_principles`) with independent-discovery linkage and epistemic separation, dated empirical observations (`law_observations`), and `resonance_modifier()` in `mandate_sim/world/spiritual_laws.py`. Wired additive migration `hidden_spiritual_laws`, annual step, and `laws` / `discovered-laws SITE` queries (source only, untested).
- 018, 051. Added abstract spiritual encounters (`spiritual_encounters`) and uncertain witness reports (`encounter_witnesses`) in `mandate_sim/cultivation/encounters.py` covering formal duels, ward contests, rivalry clashes, perception tests, and territorial disputes with non-lethal outcomes (`negotiated`, `withdrawn`, `draw`, prevailed) and finite progress expenditure. Wired additive migration `spiritual_encounters`, setting `encounters-enabled`, annual step, and `encounters PERSON` / `site-encounters SITE` queries (source only, untested).
- 068, 087. Added personal cultivation styles (`personal_styles`), practitioner mastery records (`style_practitioners`), dated `style_adaptations`, and acyclic lineage transmission in `mandate_sim/cultivation/personal_styles.py`. Wired additive migration `personal_styles`, annual step, and `styles PERSON` / `style-lineage STYLE` queries (source only, untested).
- 013, 019, 044, 066, 091. Added 12-rank frontier realm ontology (`realm_frontier`, ranks 0–11 respecting world presets), regional cultural aliases (`regional_realm_names`), and lawful `ascension_departures` boundary events in `mandate_sim/cultivation/frontier_realms.py`. Wired additive migration `cultivation_frontier_realms`, setting `ascension-enabled`, annual step, and `frontier-realms` / `ascensions` queries (source only, untested).
- 027, 058, 077. Added periodic settlement and sect auctions (`auctions`, `auction_bids`) with reserve prices, ascending bid rounds, escrow verification, house fees, and atomic `settlement_economy` transfers in `mandate_sim/economy/auctions.py`. Wired additive migration `settlement_auctions`, setting `auctions-enabled`, annual step, and `auctions` / `site-auctions SITE` queries (source only, untested).
- 033, 064. Added unified data-only JSON content pack registry (`registered_packs`, `pack_dependencies`, `pack_audit_log`) with manifest validation, SHA-256 hashing, dependency/conflict checks, and enable/disable auditing in `mandate_sim/tools/content_packs.py`. Wired additive migration `unified_content_packs`, `packs` query, and `pack-load PATH` / `pack-enable ID 0|1` CLI commands (source only, untested).
- 031, 062, 081. Added default-off audited god-mode interventions (`god_interventions`) with bounded `adjust_qi`, `grant_coin` (on `settlement_economy`), and `adjust_lifespan` (preserving immutable historical deaths) in `mandate_sim/tools/god_mode.py`. Wired additive migration `audited_god_mode`, default-off `god-mode` rule, `interventions` query, and `god` CLI command (source only, untested).
