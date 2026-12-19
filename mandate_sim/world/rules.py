"""Typed, recorded world settings for simulation tuning."""

from dataclasses import dataclass


SCHEMA = """
CREATE TABLE world_settings(
    key TEXT PRIMARY KEY, value INTEGER NOT NULL, changed INTEGER NOT NULL
);
CREATE TABLE setting_changes(
    id INTEGER PRIMARY KEY, key TEXT NOT NULL, year INTEGER NOT NULL,
    before_value INTEGER NOT NULL, after_value INTEGER NOT NULL
);
CREATE INDEX setting_history ON setting_changes(key,year,id);
"""


@dataclass(frozen=True)
class Setting:
    """Setting data and behavior."""
    default: int
    minimum: int
    maximum: int
    description: str


SETTINGS = {
    'decision-broker': Setting(0, 0, 2, '0 local scoring, 1 replay recorded advice, 2 allow registered bounded advice'),
    'dao-assimilation': Setting(0, 0, 1, 'enable identity drift from sustained Dao integration'),
    'karma-law': Setting(0, 0, 1, 'enable temporary metaphysical ties from personal commitments'),
    'heavenly-signals': Setting(0, 0, 1, 'enable local resonance after high-realm stabilization'),
    'public-commissions': Setting(3, 0, 12, 'public production slots per settlement'),
    'research-season-cost': Setting(2, 0, 40, 'public coins spent per funded mentor-apprentice research season'),
    'field-recovery': Setting(2, 0, 10, 'annual dissipation of field pollution'),
    'ambient-renewal': Setting(100, 0, 500, 'percent of the local ambient qi renewal rate'),
    'practice-days': Setting(45, 0, 150, 'target days per year for ordinary personal cultivation'),
    'seclusion-places': Setting(3, 0, 100, 'seclusion places at a fully maintained site'),
    'group-practice-seats': Setting(5, 0, 24, 'learner places in each guided sect practice session'),
    'long-retreat-years': Setting(12, 4, 500, 'planned years for exceptional long contemplation'),
    'imprint-chance': Setting(35, 0, 100, 'percent chance of a trace at a compatible high-realm trial'),
    'qi-support-limit': Setting(12, 0, 35, 'largest local qi transfer, zero disables new support'),
    'qi-repayment-years': Setting(3, 1, 20, 'years before the first reserve repayment attempt'),
    'birth-rate': Setting(100, 0, 180, 'percentage of the local household birth quota'),
    'realm-lifespan': Setting(35, 0, 150, 'lifespan years added per realm level at breakthrough'),
    'trial-perfection': Setting(82, 65, 100, 'minimum quality for a perfect high-realm transformation'),
    'trial-severity': Setting(100, 25, 200, 'percentage scale for the consequences of high-realm setbacks'),
    'visitor-rate': Setting(100, 0, 400, 'percentage of the base upper-realm visitor frequency'),
    'expedition-rate': Setting(100, 0, 200, 'percentage of normal sect expedition participation'),
    'frontier-enabled': Setting(1, 0, 1, 'whether surveyed sites may become settlements'),
    'social-cohort-years': Setting(20, 5, 120, 'interval between routine adult social evaluations'),
    'planning-slots': Setting(20, 0, 120, 'number of concurrent personal plans selected per settlement'),
    'foundation-research': Setting(1, 0, 1, 'allow new foundation studies, lessons and adoptions'),
    'documentary-colloquia': Setting(1, 0, 1, 'allow new funded curriculum discussions'),
    'municipal-credit': Setting(1, 0, 1, 'allow new municipal household advances'),
    'household-civic-supply': Setting(1, 0, 1, 'allow new civic purchases from household joineries'),
    'craft-mentoring': Setting(1, 0, 1, 'allow new lessons from documented ordinary craft work'),
    'school-tutoring': Setting(1, 0, 1, 'allow new short scheduled school tutoring sessions'),
    'scheduled-civic-repairs': Setting(1, 0, 1, 'allow scheduled preventive civic building repairs'),
    'advisor-year-budget': Setting(20, 0, 500, 'maximum new local advisor requests per world year'),
    'household-repairs': Setting(1, 0, 1, 'allow new paid household object repairs'),
    'god-mode': Setting(0, 0, 1, 'enable optional audited god-mode interventions'),
    'ascension-enabled': Setting(1, 0, 1, 'allow lawful high-realm ascension departures'),
    'encounters-enabled': Setting(1, 0, 1, 'enable abstract spiritual encounters and duels'),
    'auctions-enabled': Setting(1, 0, 1, 'enable periodic settlement and sect auctions'),
    'puppets-enabled': Setting(1, 0, 1, 'enable spiritual puppets, constructs, and maintenance'),
    'spiritual-arts-enabled': Setting(1, 0, 1, 'enable spiritual cuisine, beverages, textiles, and music'),
    'everyday-rituals-enabled': Setting(1, 0, 1, 'enable everyday social rituals and small opportunities'),
    'symbiosis-enabled': Setting(1, 0, 1, 'enable spirit-beast bonding and symbiotic cultivation'),
    'standards-enabled': Setting(1, 0, 1, 'enable cross-profession technical standards and adoption'),
    'byproducts-enabled': Setting(1, 0, 1, 'enable tribulation byproducts and elemental remnants'),
    'secret-domains-enabled': Setting(1, 0, 1, 'enable hidden secret domains and periodic openings'),
    'oral-history-enabled': Setting(1, 0, 1, 'enable generational oral history and preservation'),
    'unorthodox-enabled': Setting(1, 0, 1, 'enable unorthodox cultivation traditions and taint recovery'),
    'spatial-logistics-enabled': Setting(1, 0, 1, 'enable spatial relay nodes and emergency transfers'),
    'translation-enabled': Setting(1, 0, 1, 'enable ancient scripture fragment translation'),
    'deep-seclusion-enabled': Setting(1, 0, 1, 'enable multi-decade deep seclusion retreats'),
    'ancestral-legacies-enabled': Setting(1, 0, 1, 'enable ancestral legacies and descendant expressions'),
    'spirit-agriculture-enabled': Setting(1, 0, 1, 'enable spirit-crop terraces and fallow rotation'),
    'residual-wills-enabled': Setting(1, 0, 1, 'enable lingering residual wills and communions'),
    'sect-alliances-enabled': Setting(1, 0, 1, 'enable inter-sect alliance charters and renewals'),
    'guild-charters-enabled': Setting(1, 0, 1, 'enable guild quality charters and guarantee pools'),
    'alchemy-lineages-enabled': Setting(1, 0, 1, 'enable versioned alchemy recipe lineages'),
    'talisman-schools-enabled': Setting(1, 0, 1, 'enable talisman inscription schools and mastery'),
    'formation-blueprints-enabled': Setting(1, 0, 1, 'enable reusable civic formation blueprints'),
    'artifact-lineages-enabled': Setting(1, 0, 1, 'enable artifact forging lineages and masterworks'),
    'medicine-research-enabled': Setting(1, 0, 1, 'enable clinical protocols and efficacy trials'),
    'divination-enabled': Setting(1, 0, 1, 'enable divination instruments and verified readings'),
    'martial-curricula-enabled': Setting(1, 0, 1, 'enable martial arts curricula and graduating cohorts'),
    'rare-phenomena-enabled': Setting(1, 0, 1, 'enable rare multi-settlement spiritual phenomena'),
    'caravans-enabled': Setting(1, 0, 1, 'enable organized merchant caravans and tolls'),
    'special-gifts-enabled': Setting(1, 0, 1, 'enable innate supernatural gifts and maturation'),
    'public-works-enabled': Setting(1, 0, 1, 'enable municipal public works construction and upkeep'),
    'academies-enabled': Setting(1, 0, 1, 'enable independent scholarly academies and publications'),
    'dao-debates-enabled': Setting(1, 0, 1, 'enable formal Dao debates and collective insight'),
    'depletion-tracking-enabled': Setting(1, 0, 1, 'enable ecological depletion and recovery ledgers'),
    'festival-calendar-enabled': Setting(1, 0, 1, 'enable annual seasonal civic festival calendar'),
    'family-chronicles-enabled': Setting(1, 0, 1, 'enable household family chronicles and prestige'),
    'law-codices-enabled': Setting(1, 0, 1, 'enable codified municipal legal statutes'),
    'courier-relays-enabled': Setting(1, 0, 1, 'enable regional courier relay stations'),
    'scriptoria-enabled': Setting(1, 0, 1, 'enable sect manuscript copying scriptoria'),
    'climate-anomalies-enabled': Setting(1, 0, 1, 'enable regional climate anomaly tracking'),
    'price-indexes-enabled': Setting(1, 0, 1, 'enable annual market price index snapshots'),
    'meridian-diagrams-enabled': Setting(1, 0, 1, 'enable anatomical meridian diagrams and revisions'),
    'irrigation-enabled': Setting(1, 0, 1, 'enable settlement irrigation networks and dredging'),
    'dialects-enabled': Setting(1, 0, 1, 'enable regional dialect drift and loanwords'),
    'vessel-refining-enabled': Setting(1, 0, 1, 'enable anatomical vessel tempering regimens'),
    'commodity-works-enabled': Setting(1, 0, 1, 'enable strategic salt, iron, lime, and clay works'),
    'charity-halls-enabled': Setting(1, 0, 1, 'enable civic charity halls and relief funds'),
    'dao-texts-enabled': Setting(1, 0, 1, 'enable authored Dao treatises and commentary chains'),
    'river-barges-enabled': Setting(1, 0, 1, 'enable river barge fleets and freight runs'),
    'seasonal-fairs-enabled': Setting(1, 0, 1, 'enable itinerant troupe visits and seasonal fairs'),
    'sect-relics-enabled': Setting(1, 0, 1, 'enable sect founder relics and veneration cycles'),
    'teahouses-enabled': Setting(1, 0, 1, 'enable local teahouses and rumor circulation hubs'),
    'mineral-veins-enabled': Setting(1, 0, 1, 'enable surveyed mineral and spirit-stone veins'),
    'meditation-halls-enabled': Setting(1, 0, 1, 'enable shared meditation halls and group practice sessions'),
    'paper-mills-enabled': Setting(1, 0, 1, 'enable paper mills and ink workshops'),
    'boundary-markers-enabled': Setting(1, 0, 1, 'enable surveyed territorial boundary markers'),
    'sect-infirmaries-enabled': Setting(1, 0, 1, 'enable sect infirmaries and cultivation injury care'),
    'herb-gardens-enabled': Setting(1, 0, 1, 'enable medicinal herb gardens and terraced plots'),
    'watch-garrisons-enabled': Setting(1, 0, 1, 'enable local watch garrisons and patrol rosters'),
    'body-tempering-enabled': Setting(1, 0, 1, 'enable physical body-tempering regimens and baths'),
    'timber-yards-enabled': Setting(1, 0, 1, 'enable managed timber yards and forestry reserves'),
    'river-floods-enabled': Setting(1, 0, 1, 'enable seasonal river flood and levee tracking'),
    'dao-pavilions-enabled': Setting(1, 0, 1, 'enable Dao comprehension pavilions and carved steles'),
    'kiln-works-enabled': Setting(1, 0, 1, 'enable brick, tile, lime, and ceramic kiln works'),
    'tribunal-records-enabled': Setting(1, 0, 1, 'enable local tribunal dockets and rulings'),
    'granary-ledgers-enabled': Setting(1, 0, 1, 'enable public granary ledgers and spoilage audits'),
    'toll-bridges-enabled': Setting(1, 0, 1, 'enable toll bridges and crossing maintenance'),
    'artisan-apprentices-enabled': Setting(1, 0, 1, 'enable craft apprenticeship indentures'),
    'civic-censuses-enabled': Setting(1, 0, 1, 'enable periodic civic census rolls'),
    'archive-catalogs-enabled': Setting(1, 0, 1, 'enable indexed archive catalogs and recataloging audits'),
    'local-legends-enabled': Setting(1, 0, 1, 'enable local legends and folklore drift'),
    'lineage-rites-enabled': Setting(1, 0, 1, 'enable recurring household and lineage rites'),
    'craft-songs-enabled': Setting(1, 0, 1, 'enable trade work songs and mnemonic verses'),
    'land-surveys-enabled': Setting(1, 0, 1, 'enable periodic cadastral land surveys'),
    'spirit-springs-enabled': Setting(1, 0, 1, 'enable natural spirit springs and mineral wells'),
    'midwife-records-enabled': Setting(1, 0, 1, 'enable local midwife posts and natal care logs'),
    'elder-councils-enabled': Setting(1, 0, 1, 'enable neighborhood elder councils and mediation'),
    'orphan-wards-enabled': Setting(1, 0, 1, 'enable civic orphan wards and foster placements'),
    'pill-furnaces-enabled': Setting(1, 0, 1, 'enable alchemy pill furnaces and firing logs'),
    'sword-graves-enabled': Setting(1, 0, 1, 'enable sword graves and blade-intent pilgrimages'),
    'beast-pens-enabled': Setting(1, 0, 1, 'enable spirit-beast pens and breeding logs'),
    'incense-shrines-enabled': Setting(1, 0, 1, 'enable incense shrines and offering cycles'),
    'jade-slips-enabled': Setting(1, 0, 1, 'enable inscribed jade slips and copy tracking'),
    'dye-works-enabled': Setting(1, 0, 1, 'enable dye works and pigment vat workshops'),
    'silk-looms-enabled': Setting(1, 0, 1, 'enable silk looms and brocade workshops'),
    'quarry-sites-enabled': Setting(1, 0, 1, 'enable stone quarry sites and reserve tracking'),
    'fish-ponds-enabled': Setting(1, 0, 1, 'enable managed fish ponds and aquaculture stocks'),
    'ice-houses-enabled': Setting(1, 0, 1, 'enable winter ice houses and cold-storage cellars'),
    'signal-beacons-enabled': Setting(1, 0, 1, 'enable signal beacon towers and warning relays'),
    'post-houses-enabled': Setting(1, 0, 1, 'enable official post houses and relay mounts'),
    'night-watches-enabled': Setting(1, 0, 1, 'enable night-watch lantern patrols and fire checks'),
    'water-courts-enabled': Setting(1, 0, 1, 'enable water-rights courts and sluice rulings'),
    'drought-logs-enabled': Setting(1, 0, 1, 'enable seasonal drought and dry-spell records'),
    'chess-circles-enabled': Setting(1, 0, 1, 'enable weiqi and xiangqi strategy circles'),
    'lantern-guilds-enabled': Setting(1, 0, 1, 'enable lantern-making guilds and festival supplies'),
    'book-clubs-enabled': Setting(1, 0, 1, 'enable reading circles and folio-copying societies'),
    'earthquake-records-enabled': Setting(1, 0, 1, 'enable seismic tremor and damage records'),
    'star-showers-enabled': Setting(1, 0, 1, 'enable meteor showers and celestial omen records'),
    'graveyard-registers-enabled': Setting(1, 0, 1, 'enable ancestral graveyard registers and plots'),
    'forest-fires-enabled': Setting(1, 0, 1, 'enable seasonal forest-fire logs and containment'),
    'shrine-fairs-enabled': Setting(1, 0, 1, 'enable seasonal shrine fairs and lantern commerce'),
    'kin-migrations-enabled': Setting(1, 0, 1, 'enable household and kin-group migration ledgers'),
    'technique-compiler-enabled': Setting(1, 0, 1, 'enable executable technique blueprint compilation'),
    'causality-log-enabled': Setting(1, 0, 1, 'enable deterministic causal edge and replay-digest logging'),
    'integrity-ledger-enabled': Setting(1, 0, 1, 'enable transactional integrity contract ledger sweeps'),
    'breakthrough-pipeline-enabled': Setting(1, 0, 1, 'enable multi-factor breakthrough readiness assessments'),
    'cognitive-state-enabled': Setting(1, 0, 1, 'enable persistent psychological profiles and shifts'),
    'recipe-science-enabled': Setting(1, 0, 1, 'enable deterministic alchemy/talisman formula science'),
    'formation-engineering-enabled': Setting(1, 0, 1, 'enable multi-node formation array engineering'),
    'seclusion-scheduler-enabled': Setting(1, 0, 1, 'enable exclusive seclusion scheduling and interruptions'),
    'opportunity-convergence-enabled': Setting(1, 0, 1, 'enable multi-signal opportunity convergence leads'),
    'forecast-calibration-enabled': Setting(1, 0, 1, 'enable Brier-scored hazard forecast calibration'),
    'material-provenance-enabled': Setting(1, 0, 1, 'enable material lot provenance and conservation tracking'),
    'household-ledgers-enabled': Setting(1, 0, 1, 'enable household budget cashflows and solvency tracking'),
    'quality-metrics-enabled': Setting(1, 0, 1, 'enable longitudinal world quality scorecards'),
    'archive-bundles-enabled': Setting(1, 0, 1, 'enable checksummed archive bundle manifests'),
    'crafting-engine-enabled': Setting(1, 0, 1, 'enable shared profession and crafting order engine'),
    'genealogy-graph-enabled': Setting(1, 0, 1, 'enable multi-cohort demographic continuity snapshots'),
    'artifact-lifecycle-enabled': Setting(1, 0, 1, 'enable tracked artifact wear, repair, and provenance'),
    'ecology-dynamics-enabled': Setting(1, 0, 1, 'enable habitat carrying capacity and disturbance dynamics'),
    'archaeology-layers-enabled': Setting(1, 0, 1, 'enable stratified ruin excavation layers and finds'),
    'schema-contract-enabled': Setting(1, 0, 1, 'enable periodic SQLite state contract verification receipts'),
    'genetics-expression-enabled': Setting(1, 0, 1, 'enable innate aptitude profiles and trait expression'),
    'anatomy-blueprints-enabled': Setting(1, 0, 1, 'enable configurable spiritual body-plan blueprints'),
    'org-governance-enabled': Setting(1, 0, 1, 'enable institutional governance and succession scorecards'),
    'diplomacy-ledger-enabled': Setting(1, 0, 1, 'enable bilateral envoy sessions and border arbitration'),
    'market-clearing-enabled': Setting(1, 0, 1, 'enable inter-settlement commodity pricing and clearing'),
    'technique-invention-enabled': Setting(1, 0, 1, 'enable open-ended technique draft recombination'),
    'domain-equilibrium-enabled': Setting(1, 0, 1, 'enable regional Dao equilibrium tracking'),
    'era-dynamics-enabled': Setting(1, 0, 1, 'enable multi-decade spiritual tide cycle tracking'),
    'education-outcomes-enabled': Setting(1, 0, 1, 'enable youth education progression and pathway tracking'),
    'specialization-index-enabled': Setting(1, 0, 1, 'enable settlement economic specialization profiles'),
    'research-quality-enabled': Setting(1, 0, 1, 'enable institutional research rigor and transmission tracking'),
    'failure-propagation-enabled': Setting(1, 0, 1, 'enable cross-system failure cascade propagation ledger'),
    'encounter-resolution-enabled': Setting(1, 0, 1, 'enable structured non-privileged encounter resolution'),
    'decision-engine-enabled': Setting(1, 0, 1, 'enable cross-system NPC decision engine and social values'),
    'llm-replay-enabled': Setting(1, 0, 1, 'enable bounded optional LLM request queue and replay cache'),
    'construct-engineering-enabled': Setting(1, 0, 1, 'enable engineered spiritual constructs and maintenance'),
    'identity-continuity-enabled': Setting(1, 0, 1, 'enable long-horizon identity anchors and awakening logs'),
    'pocket-domains-enabled': Setting(1, 0, 1, 'enable bounded pocket domains and gate stability upkeep'),
    'collective-insight-enabled': Setting(1, 0, 1, 'enable master-disciple transmission and insight seminars'),
    'cultural-crafts-enabled': Setting(1, 0, 1, 'enable cuisine, textile, and musical craft guild houses'),
    'relay-logistics-enabled': Setting(1, 0, 1, 'enable spatial freight dispatches and delay tracking'),
    'standards-compliance-enabled': Setting(1, 0, 1, 'enable trade-charter quality compliance audits'),
    'karma-recognition-enabled': Setting(1, 0, 1, 'enable karma merit/debt ledger and ascension recognition'),
    'realm-discoveries-enabled': Setting(1, 0, 1, 'enable discovered alternative cultivation realms'),
    'composite-arts-enabled': Setting(1, 0, 1, 'enable multi-discipline composite arts registry'),
    'spiritual-residues-enabled': Setting(1, 0, 1, 'enable site-bound spiritual residue decay and study'),
    'ordinary-objects-enabled': Setting(1, 0, 1, 'enable everyday household objects and heirloom transfers'),
    'profession-contracts-enabled': Setting(1, 0, 1, 'enable shared escrowed profession contracts'),
    'talisman-engineering-enabled': Setting(1, 0, 1, 'enable engineered talisman plates and charge tracking'),
    'custody-vaults-enabled': Setting(1, 0, 1, 'enable spatial custody vaults and preservation seals'),
    'energy-resonance-enabled': Setting(1, 0, 1, 'enable spiritual energy resonance and overload tracking'),
    'gift-curses-enabled': Setting(1, 0, 1, 'enable innate gifts and incurred curses tracking'),
    'institutional-traditions-enabled': Setting(1, 0, 1, 'enable enduring institutional traditions and adherence'),
    'economic-edge-cases-enabled': Setting(1, 0, 1, 'enable insolvency restructurings and liquidity freeze logs'),
    'territorial-charters-enabled': Setting(1, 0, 1, 'enable settlement territorial charters and public budgets'),
    'climate-regimes-enabled': Setting(1, 0, 1, 'enable rolling regional climate regime tracking'),
    'combat-schools-enabled': Setting(1, 0, 1, 'enable martial curricula schools and sparring bouts'),
    'tech-adoption-enabled': Setting(1, 0, 1, 'enable practical technology adoption and diffusion'),
    'site-restoration-enabled': Setting(1, 0, 1, 'enable ecological restoration projects for stressed sites'),
    'spirit-terraces-enabled': Setting(1, 0, 1, 'enable qi-irrigated spirit agriculture terraces'),
    'husbandry-contracts-enabled': Setting(1, 0, 1, 'enable spirit-beast husbandry service assignments'),
    'clinical-triage-enabled': Setting(1, 0, 1, 'enable spiritual medicine clinical triage scoring'),
    'scripture-editions-enabled': Setting(1, 0, 1, 'enable versioned scripture editions and translation fidelity'),
    'instrument-registry-enabled': Setting(1, 0, 1, 'enable calibrated astronomical/geomantic instruments'),
    'artifact-refinement-enabled': Setting(1, 0, 1, 'enable controlled artifact refinement consuming lots'),
    'recipe-lineages-enabled': Setting(1, 0, 1, 'enable versioned alchemy recipe derivation lineages'),
    'soul-lineage-enabled': Setting(1, 0, 1, 'enable soul lamps and bounded vital-flame signaling'),
    'soul-reincarnation-enabled': Setting(0, 0, 1, 'enable optional reincarnation lineage links (off by default)'),
    'freight-network-enabled': Setting(1, 0, 1, 'enable multi-hop freight manifests and transit hazards'),
    'succession-engine-enabled': Setting(1, 0, 1, 'enable charter-mode leadership succession and doctrine drift'),
    'rumor-provenance-enabled': Setting(1, 0, 1, 'enable origin-tracked rumors and echo deduplication'),
    'auction-clearing-enabled': Setting(1, 0, 1, 'enable escrow-backed lot auctions and appraisal uncertainty'),
    'estate-settlement-enabled': Setting(1, 0, 1, 'enable post-mortem estate probate and creditor-first settlement'),
    'sect-contributions-enabled': Setting(1, 0, 1, 'enable stock-backed sect contribution liability ledger'),
    'expedition-parties-enabled': Setting(1, 0, 1, 'enable multi-member survey expeditions and map versioning'),
    'dao-synthesis-enabled': Setting(1, 0, 1, 'enable personal Dao concept mastery and principle synthesis'),
    'labor-contracts-enabled': Setting(1, 0, 1, 'enable wage-backed employment contracts and payroll settlement'),
    'ruin-decay-enabled': Setting(1, 0, 1, 'enable annual ruin stratigraphy weathering and conservation'),
    'treaty-enforcement-enabled': Setting(1, 0, 1, 'enable bilateral treaty ratification, tribute, and breach tracking'),
    'vessel-custody-enabled': Setting(1, 0, 1, 'enable energy vessel Qi charge separation and empty-shell custody'),
    'institution-charters-enabled': Setting(1, 0, 1, 'enable versioned institutional charters, amendments, and branch schisms'),
    'service-bookings-enabled': Setting(1, 0, 1, 'enable finite-capacity facility service slots and exclusive reservations'),
    'technique-lineage-enabled': Setting(1, 0, 1, 'enable multi-parent technique fusion DAG and convergence aliasing'),
    'asset-leases-enabled': Setting(1, 0, 1, 'enable asset titles, bounded leases, arrears, and repossession'),
    'personal-commitments-enabled': Setting(1, 0, 1, 'enable persistent personal goals, conflicting-obligation triage, and memory feedback'),
    'law-enforcement-enabled': Setting(1, 0, 1, 'enable recorded offenses, warrants, fine collection, and expiry'),
    'pollution-recovery-enabled': Setting(1, 0, 1, 'enable industrial pollution tracking, decay, and active remediation'),
    'pollution-transport-enabled': Setting(1, 0, 1, 'enable route-bounded transport of fictional industrial residue'),
    'geomantic-planning-enabled': Setting(1, 0, 1, 'enable survey-derived formation and restoration recommendations'),
    'loan-ledger-enabled': Setting(1, 0, 1, 'enable bounded integer-interest loan contracts, repayments, and defaults'),
    'anatomy-strain-enabled': Setting(1, 0, 1, 'enable persistent meridian strain accumulation, blockages, and recovery'),
    'bloodline-awakening-enabled': Setting(1, 0, 1, 'enable dormant bloodline traits, generational purity decay, and trigger awakenings'),
    'guild-escrow-enabled': Setting(1, 0, 1, 'enable single-payment trade escrow, partial fills, and expiry refunds'),
    'relationship-ties-enabled': Setting(1, 0, 1, 'enable directed pairwise trust, respect, rivalry, and obligation ties'),
    'inner-worlds-enabled': Setting(1, 0, 1, 'enable persistent cultivator inner worlds and remnant archival'),
    'containment-custody-enabled': Setting(1, 0, 1, 'enable nested storage containers with cycle-free weight bounds'),
    'institutional-dissolution-enabled': Setting(1, 0, 1, 'enable cascading settlement when organizations dissolve'),
    'currency-reform-enabled': Setting(1, 0, 1, 'enable integer currency denominations and redenomination events'),
    'legacy-wills-enabled': Setting(1, 0, 1, 'enable registered legacy wills, trusts, and post-mortem execution'),
    'site-knowledge-enabled': Setting(1, 0, 1, 'enable separate site discovery events and scoped access policies'),
    'research-teams-enabled': Setting(1, 0, 1, 'enable funded staged institutional research projects and teams'),
    'scripture-transmission-enabled': Setting(1, 0, 1, 'enable trust-gated scripture and technique transmission events'),
    'guild-licensing-enabled': Setting(1, 0, 1, 'enable profession guild licensing exams and rank credentials'),
    'religion-doctrines-enabled': Setting(1, 0, 1, 'enable religious movements, doctrines, and schism tracking'),
    'faith-law-enabled': Setting(0, 0, 1, 'allow religious belief to accumulate supernatural faith power'),
    'spatial-freight-enabled': Setting(1, 0, 1, 'enable finite-capacity spatial freight corridors and anchor upkeep'),
    'episodic-memory-enabled': Setting(1, 0, 1, 'enable bounded working-memory slots and decaying episodic memories'),
    'production-networks-enabled': Setting(1, 0, 1, 'enable multi-tier supply-chain component contracts and bottleneck logs'),
    'realm-catalog-enabled': Setting(1, 0, 1, 'enable canonical cultivation realm catalog and alias deduplication'),
    'formation-arrays-enabled': Setting(1, 0, 1, 'enable staged formation instances, anchors, and DAG nesting'),
    'artifact-maintenance-enabled': Setting(1, 0, 1, 'enable tracked artifact repair, reinforcement, rebind, and recycle logs'),
    'standard-certifications-enabled': Setting(1, 0, 1, 'enable cross-profession technical standard certification audits'),
    'household-care-enabled': Setting(1, 0, 1, 'enable recurring household dependent care and shortfall tracking'),
    'climate-seasons-enabled': Setting(1, 0, 1, 'enable deterministic annual per-settlement climate regimes'),
    'talisman-stocks-enabled': Setting(1, 0, 1, 'enable finite-charge consumable talisman batches and expiry'),
    'diplomatic-envoys-enabled': Setting(1, 0, 1, 'enable multi-round diplomatic offers and counteroffers'),
    'alchemy-batches-enabled': Setting(1, 0, 1, 'enable finite alchemy pill batches with purity and toxicity'),
    'ruin-strata-enabled': Setting(1, 0, 1, 'enable multi-layer archaeological ruin strata preservation'),
    'public-budgets-enabled': Setting(1, 0, 1, 'enable annual treasury-backed public budget allocations'),
    'tribulation-logs-enabled': Setting(1, 0, 1, 'enable high-realm breakthrough tribulation trial ledgers'),
    'ascension-gates-enabled': Setting(1, 0, 1, 'enable staged ascension gate reservations and immutable receipts'),
    'insurance-pools-enabled': Setting(1, 0, 1, 'enable mutual risk-sharing insurance pools and capped claims'),
    'market-tariffs-enabled': Setting(1, 0, 1, 'enable inter-settlement integer trade tariffs and duty receipts'),
    'sect-examinations-enabled': Setting(1, 0, 1, 'enable charter-based sect rank promotion examinations'),
    'migration-waves-enabled': Setting(1, 0, 1, 'enable stress- and opportunity-driven migration logs'),
    'pill-consumption-enabled': Setting(1, 0, 1, 'enable finite alchemy pill consumption affecting meridian strain'),
    'harvest-ledgers-enabled': Setting(1, 0, 1, 'enable climate- and pollution-responsive annual harvest ledgers'),
    'beast-lineages-enabled': Setting(1, 0, 1, 'enable spirit-beast breeding pedigrees and aptitude inheritance'),
    'archive-redactions-enabled': Setting(1, 0, 1, 'enable classified institutional archives and access audit logs'),
    'workshop-queues-enabled': Setting(1, 0, 1, 'enable serialized finite-capacity workshop bay queues'),
    'llm-advice-enabled': Setting(0, 0, 1, 'enable optional budget-capped LLM advice replay cache'),
    'llm-annual-call-limit': Setting(10, 0, 1000, 'maximum optional LLM advice calls permitted per simulation year'),
    'sect-tributes-enabled': Setting(1, 0, 1, 'enable internal sect dues and branch tribute obligations'),
    'guild-monopolies-enabled': Setting(1, 0, 1, 'enable guild market-share concentration and monopoly tracking'),
    'meditation-retreats-enabled': Setting(1, 0, 1, 'enable exclusive meditation retreats with interruption tracking'),
    'trade-routes-enabled': Setting(1, 0, 1, 'enable maintained overland and river trade routes'),
    'lineage-memorials-enabled': Setting(1, 0, 1, 'enable physical founder memorials and ancestral hall upkeep'),
    'tax-exemptions-enabled': Setting(1, 0, 1, 'enable explicit time-bounded settlement tax exemptions'),
    'karma-oaths-enabled': Setting(1, 0, 1, 'enable binding spiritual oaths with strain backlash on breach'),
    'construct-worklogs-enabled': Setting(1, 0, 1, 'enable autonomous construct units, charge drain, and repair logs'),
    'festival-attendance-enabled': Setting(1, 0, 1, 'enable treasury-funded seasonal cultural festivals'),
    'herb-foraging-enabled': Setting(1, 0, 1, 'enable finite wild herb patches with depletion and regeneration'),
    'courier-dispatches-enabled': Setting(1, 0, 1, 'enable route-dependent physical courier dispatches'),
    'dao-debates-log-enabled': Setting(1, 0, 1, 'enable formal multi-participant Dao forum debates'),
    'granary-reserves-enabled': Setting(1, 0, 1, 'enable finite municipal granary reserves and climate relief'),
    'apprentice-mentors-enabled': Setting(1, 0, 1, 'enable exclusive mentor-apprentice contracts and graduations'),
    'mineral-quarries-enabled': Setting(1, 0, 1, 'enable finite non-renewable mineral deposits and depletion'),
    'academy-enrollments-enabled': Setting(1, 0, 1, 'enable tuition-backed academy enrollments and curriculum tracks'),
    'water-wells-enabled': Setting(1, 0, 1, 'enable climate- and pollution-responsive municipal water wells'),
    'scriptorium-copies-enabled': Setting(1, 0, 1, 'enable physical manuscript copying, fidelity drift, and wear'),
    'caravan-escorts-enabled': Setting(1, 0, 1, 'enable treasury-funded armed caravan escorts along routes'),
    'clinic-patients-enabled': Setting(1, 0, 1, 'enable fee-backed settlement clinic admissions for strain recovery'),
    'bridge-tolls-enabled': Setting(1, 0, 1, 'enable maintained crossing bridges with tolls and weather wear'),
    'sect-alarms-enabled': Setting(1, 0, 1, 'enable perimeter watch alarms tied to local hazards and skirmishes'),
    'dye-textiles-enabled': Setting(1, 0, 1, 'enable artisan dye, textile, and protective robe batch ledgers'),
}


def get(db, key):
    """Get.

    Parameters: db, key.
    """
    row = db.execute('SELECT value FROM world_settings WHERE key=?', (key,)).fetchone()
    return row[0] if row else SETTINGS[key].default


def set_value(world, key, value):
    """Set value.

    Parameters: world, key, value.
    """
    descriptor = SETTINGS.get(key)
    if descriptor is None:
        raise ValueError('Unknown world setting. Use settings to list supported values.')
    if not descriptor.minimum <= value <= descriptor.maximum:
        raise ValueError(f'{key} accepts {descriptor.minimum} to {descriptor.maximum}.')
    with world.db:
        world.db.execute('BEGIN IMMEDIATE')
        previous = get(world.db, key)
        if previous == value:
            print(f'{key} is already {value}.')
            return
        year = world.year
        world.db.execute('''INSERT INTO world_settings VALUES(?,?,?)
            ON CONFLICT(key) DO UPDATE SET value=excluded.value,changed=excluded.changed''', (key, value, year))
        world.db.execute('''INSERT INTO setting_changes(key,year,before_value,after_value)
            VALUES(?,?,?,?)''', (key, year, previous, value))
        print(f'{key} changed from {previous} to {value}. Effective next annual step.')


def inspect(db, key=None):
    """Inspect.

    Parameters: db, key.
    """
    if key is not None and key not in SETTINGS:
        raise ValueError('Unknown world setting.')
    for name, rule in SETTINGS.items():
        if key is None or key == name:
            print(f'{name}: {get(db,name)} ({rule.minimum}–{rule.maximum}) | {rule.description}')
    if key is not None:
        for year, before, after in db.execute('''SELECT
            year,
            before_value,
            after_value
        FROM setting_changes
            WHERE key=? ORDER BY id DESC LIMIT 15''', (key,)):
            print(f'  Year {year} | {before} -> {after}')
