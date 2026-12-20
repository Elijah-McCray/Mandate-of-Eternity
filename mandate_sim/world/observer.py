"""Persisted observer watches and explicit bounded advancement."""

from dataclasses import dataclass
from operator import eq, ge, gt, le, lt, ne


SCHEMA = """
CREATE TABLE observer_watches(
    id INTEGER PRIMARY KEY, metric TEXT NOT NULL, subject INTEGER NOT NULL,
    comparator TEXT NOT NULL, threshold INTEGER NOT NULL, created INTEGER NOT NULL,
    last_value INTEGER NOT NULL, matched INTEGER NOT NULL CHECK(matched IN (0,1)),
    disabled INTEGER, UNIQUE(metric,subject,comparator,threshold,created)
);
CREATE TABLE watch_signals(
    id INTEGER PRIMARY KEY, watch INTEGER NOT NULL REFERENCES observer_watches(id),
    year INTEGER NOT NULL, value INTEGER NOT NULL, UNIQUE(watch,year)
);
CREATE INDEX recent_watch_signals ON watch_signals(year DESC,id DESC);
"""

COMPARATORS = {'>': gt, '>=': ge, '=': eq, '!=': ne, '<=': le, '<': lt}


@dataclass(frozen=True)
class Metric:
    """Metric data and behavior."""
    description: str
    sql: str
    subject: bool = True


METRICS = {
    'discovered-principles': Metric('locally discovered spiritual principles worldwide',
                                    'SELECT count(*) FROM discovered_principles', False),
    'site-discovered-principles': Metric('locally discovered spiritual principles at a settlement',
                                         '''SELECT count(d.id) FROM settlements s LEFT JOIN discovered_principles d
            ON d.site=s.id WHERE s.id=?'''),
    'spiritual-encounters': Metric('recorded spiritual encounters worldwide',
                                   'SELECT count(*) FROM spiritual_encounters', False),
    'site-spiritual-encounters': Metric('recorded spiritual encounters at a settlement',
                                        '''SELECT count(e.id) FROM settlements s LEFT JOIN spiritual_encounters e
            ON e.site=s.id WHERE s.id=?'''),
    'personal-styles': Metric('active personal cultivation styles worldwide',
                              "SELECT count(*) FROM personal_styles WHERE status<>'dormant'", False),
    'settled-auctions': Metric('settled auctions worldwide',
                               "SELECT count(*) FROM auctions WHERE status='settled'", False),
    'ascension-departures': Metric('recorded ascension boundary departures worldwide',
                                   'SELECT count(*) FROM ascension_departures', False),
    'habitat-restorations': Metric('completed habitat restoration projects worldwide',
                                   'SELECT count(*) FROM restoration_projects', False),
    'god-interventions': Metric('audited god-mode interventions worldwide',
                                'SELECT count(*) FROM god_interventions', False),
    'active-puppets': Metric('active spiritual puppets and constructs worldwide',
                             "SELECT count(*) FROM spiritual_puppets WHERE status='active'", False),
    'site-active-puppets': Metric('active spiritual puppets at a settlement',
                                  '''SELECT count(p.id) FROM settlements s LEFT JOIN spiritual_puppets p
            ON p.settlement=s.id AND p.status='active' WHERE s.id=?'''),
    'spiritual-art-stock': Metric('remaining spiritual cuisine, beverage, textile, and music lots worldwide',
                                  'SELECT coalesce(sum(remaining),0) FROM spiritual_art_works WHERE remaining>0', False),
    'everyday-rituals': Metric('recorded everyday social rituals worldwide',
                               'SELECT count(*) FROM everyday_rituals', False),
    'small-opportunities': Metric('recorded small local opportunities worldwide',
                                  'SELECT count(*) FROM small_opportunities', False),
    'karma-entries': Metric('recorded causal karma ledger entries worldwide',
                            'SELECT count(*) FROM karma_ledger', False),
    'heavenly-omens': Metric('recorded local heavenly omen observations worldwide',
                             'SELECT count(*) FROM heavenly_omens', False),
    'active-beast-bonds': Metric('active spirit-beast symbiotic bonds worldwide',
                                 "SELECT count(*) FROM beast_bonds WHERE ended_year IS NULL", False),
    'technical-standards': Metric('published cross-profession standards worldwide',
                                  'SELECT count(*) FROM technical_standards', False),
    'unclaimed-byproducts': Metric('unclaimed tribulation byproducts worldwide',
                                   "SELECT count(*) FROM tribulation_byproducts WHERE status='unclaimed'", False),
    'open-secret-domains': Metric('open or dormant secret domains worldwide',
                                  "SELECT count(*) FROM secret_domains WHERE status IN ('dormant','open')", False),
    'preserved-oral-histories': Metric('written oral history traditions preserved worldwide',
                                       "SELECT count(*) FROM oral_traditions WHERE status='preserved'", False),
    'unorthodox-traditions': Metric('active or rumored unorthodox traditions worldwide',
                                    "SELECT count(*) FROM unorthodox_traditions WHERE status<>'dormant'", False),
    'active-spatial-nodes': Metric('active spatial relay nodes worldwide',
                                   "SELECT count(*) FROM spatial_nodes WHERE status='active'", False),
    'translated-scriptures': Metric('translated scripture fragments worldwide',
                                    "SELECT count(*) FROM scripture_fragments WHERE status='translated'", False),
    'active-deep-seclusions': Metric('cultivators currently in deep seclusion worldwide',
                                     "SELECT count(*) FROM deep_seclusions WHERE status='active'", False),
    'ancestral-legacies': Metric('active ancestral legacies worldwide',
                                 "SELECT count(*) FROM ancestral_legacies WHERE status='active'", False),
    'spirit-terraces': Metric('spiritual agriculture terraces worldwide',
                              'SELECT count(*) FROM spirit_terraces', False),
    'lingering-wills': Metric('lingering or fading residual wills worldwide',
                              "SELECT count(*) FROM residual_wills WHERE status<>'dispersed'", False),
    'sect-alliances': Metric('active or renewed sect alliances worldwide',
                             "SELECT count(*) FROM sect_alliances WHERE status IN ('active','renewed')", False),
    'guild-charters': Metric('active guild quality charters worldwide',
                             "SELECT count(*) FROM guild_charters WHERE status='active'", False),
    'alchemy-lineages': Metric('active alchemy recipe lineages worldwide',
                               "SELECT count(*) FROM alchemy_lineages WHERE status='active'", False),
    'talisman-schools': Metric('active talisman inscription schools worldwide',
                               "SELECT count(*) FROM talisman_schools WHERE status='active'", False),
    'blueprint-installations': Metric('active civic formation blueprint installations worldwide',
                                      "SELECT count(*) FROM blueprint_installations WHERE status='active'", False),
    'forged-masterworks': Metric('named forged masterworks worldwide',
                                 'SELECT count(*) FROM forged_masterworks', False),
    'clinical-protocols': Metric('active clinical medicine protocols worldwide',
                                 "SELECT count(*) FROM clinical_protocols WHERE status='active'", False),
    'divination-instruments': Metric('active divination instruments worldwide',
                                     "SELECT count(*) FROM divination_instruments WHERE status='active'", False),
    'martial-curricula': Metric('active martial curricula worldwide',
                                "SELECT count(*) FROM martial_curricula WHERE status='active'", False),
    'rare-phenomena': Metric('recorded rare world phenomena',
                             'SELECT count(*) FROM rare_phenomena', False),
    'merchant-caravans': Metric('merchant caravans currently in transit or delayed',
                                "SELECT count(*) FROM merchant_caravans WHERE status IN ('in_transit','delayed')", False),
    'innate-gifts': Metric('discovered innate supernatural gifts worldwide',
                           'SELECT count(*) FROM innate_gifts', False),
    'active-public-works': Metric('active municipal public works worldwide',
                                  "SELECT count(*) FROM public_works WHERE status='active'", False),
    'scholarly-academies': Metric('active independent scholarly academies worldwide',
                                  "SELECT count(*) FROM scholarly_academies WHERE status='active'", False),
    'dao-debates': Metric('recorded Dao debates worldwide',
                          'SELECT count(*) FROM dao_debates', False),
    'depleted-resources': Metric('depleted ecological resource ledgers worldwide',
                                 "SELECT count(*) FROM ecological_ledgers WHERE status='depleted'", False),
    'festivals-held': Metric('seasonal civic festivals recorded worldwide',
                             'SELECT count(*) FROM festival_calendar', False),
    'family-chronicles': Metric('active family chronicles worldwide',
                                'SELECT count(*) FROM family_chronicles', False),
    'law-codices': Metric('active municipal law codex statutes worldwide',
                          "SELECT count(*) FROM law_codices WHERE status='active'", False),
    'courier-relays': Metric('active courier relay stations worldwide',
                             "SELECT count(*) FROM courier_relays WHERE status='active'", False),
    'active-scriptoria': Metric('active sect copying scriptoria worldwide',
                                "SELECT count(*) FROM sect_scriptoria WHERE status='active'", False),
    'climate-anomalies': Metric('active regional climate anomalies worldwide',
                                "SELECT count(*) FROM climate_anomalies WHERE status='active'", False),
    'scarce-markets': Metric('settlements currently in scarce market condition',
                             "SELECT count(*) FROM market_price_indexes WHERE condition='scarce'", False),
    'meridian-diagrams': Metric('active meridian diagrams worldwide',
                                "SELECT count(*) FROM meridian_diagrams WHERE status='active'", False),
    'irrigation-networks': Metric('active settlement irrigation networks worldwide',
                                  "SELECT count(*) FROM irrigation_networks WHERE status='active'", False),
    'dialects-tracked': Metric('settlement dialects currently tracked',
                               'SELECT count(*) FROM settlement_dialects', False),
    'tempered-vessels': Metric('tempered anatomical vessel records worldwide',
                               'SELECT count(*) FROM tempered_vessels', False),
    'commodity-works': Metric('active strategic commodity works worldwide',
                              "SELECT count(*) FROM commodity_works WHERE status='active'", False),
    'charity-halls': Metric('active civic charity halls worldwide',
                            "SELECT count(*) FROM charity_halls WHERE status='active'", False),
    'dao-treatises': Metric('authored Dao treatises and commentaries worldwide',
                            'SELECT count(*) FROM dao_treatises', False),
    'river-barges': Metric('active river barges worldwide',
                           "SELECT count(*) FROM river_barges WHERE status='active'", False),
    'troupe-visits': Metric('recorded traveling troupe visits worldwide',
                            'SELECT count(*) FROM traveling_troupe_visits', False),
    'sect-relics': Metric('enshrined sect founder relics worldwide',
                          "SELECT count(*) FROM sect_relics WHERE status='enshrined'", False),
    'open-teahouses': Metric('open local teahouses worldwide',
                             "SELECT count(*) FROM local_teahouses WHERE status='open'", False),
    'active-mineral-veins': Metric('active mineral and spirit-stone veins worldwide',
                                   "SELECT count(*) FROM mineral_veins WHERE status='active'", False),
    'open-meditation-halls': Metric('open shared meditation halls worldwide',
                                    "SELECT count(*) FROM meditation_halls WHERE status='open'", False),
    'active-paper-mills': Metric('active paper and ink mills worldwide',
                                 "SELECT count(*) FROM paper_mills WHERE status='active'", False),
    'disputed-boundary-markers': Metric('disputed territorial boundary markers worldwide',
                                        'SELECT count(*) FROM boundary_markers WHERE disputed=1', False),
    'active-sect-infirmaries': Metric('active sect infirmaries worldwide',
                                      "SELECT count(*) FROM sect_infirmaries WHERE status='active'", False),
    'thriving-herb-gardens': Metric('thriving medicinal herb gardens worldwide',
                                    "SELECT count(*) FROM herb_gardens WHERE status='thriving'", False),
    'active-watch-garrisons': Metric('active local watch garrisons worldwide',
                                     "SELECT count(*) FROM watch_garrisons WHERE status<>'disbanded'", False),
    'active-body-tempering': Metric('active body-tempering regimens worldwide',
                                    "SELECT count(*) FROM body_tempering_regimens WHERE status='active'", False),
    'active-timber-yards': Metric('active managed timber yards worldwide',
                                  "SELECT count(*) FROM timber_yards WHERE status='active'", False),
    'river-flood-breaches': Metric('recorded river levee breaches worldwide',
                                   "SELECT count(*) FROM river_flood_events WHERE outcome='breached'", False),
    'open-dao-pavilions': Metric('open Dao comprehension pavilions worldwide',
                                 "SELECT count(*) FROM dao_pavilions WHERE status='open'", False),
    'active-kiln-works': Metric('active kiln works firing worldwide',
                                "SELECT count(*) FROM kiln_works WHERE status='firing'", False),
    'active-tribunals': Metric('active local tribunal benches worldwide',
                               "SELECT count(*) FROM tribunal_benches WHERE status='active'", False),
    'stocked-granaries': Metric('stocked public granaries worldwide',
                                "SELECT count(*) FROM granary_ledgers WHERE status='stocked'", False),
    'open-toll-bridges': Metric('open inter-settlement toll bridges worldwide',
                                "SELECT count(*) FROM toll_bridges WHERE status='open'", False),
    'active-apprenticeships': Metric('active craft apprenticeships worldwide',
                                     "SELECT count(*) FROM artisan_apprenticeships WHERE status='active'", False),
    'civic-census-count': Metric('recorded civic census rolls worldwide',
                                 'SELECT count(*) FROM civic_census_rolls', False),
    'curated-archive-catalogs': Metric('curated archive catalogs worldwide',
                                       "SELECT count(*) FROM archive_catalogs WHERE status='curated'", False),
    'living-local-legends': Metric('living or mythic local legends worldwide',
                                   "SELECT count(*) FROM local_legends WHERE status IN ('living','mythic')", False),
    'kept-lineage-rites': Metric('kept recurring lineage rites worldwide',
                                 "SELECT count(*) FROM lineage_rites WHERE status='kept'", False),
    'active-craft-songs': Metric('active or regional craft songs worldwide',
                                 "SELECT count(*) FROM craft_songs WHERE status IN ('sung','regional')", False),
    'current-land-surveys': Metric('current cadastral land surveys worldwide',
                                   "SELECT count(*) FROM land_surveys WHERE status='current'", False),
    'flowing-spirit-springs': Metric('flowing natural spirit springs worldwide',
                                     "SELECT count(*) FROM spirit_springs WHERE status='flowing'", False),
    'active-midwife-posts': Metric('active local midwife posts worldwide',
                                   "SELECT count(*) FROM midwife_posts WHERE status='active'", False),
    'respected-elder-councils': Metric('respected elder councils worldwide',
                                       "SELECT count(*) FROM elder_councils WHERE status='respected'", False),
    'open-orphan-wards': Metric('open civic orphan wards worldwide',
                                "SELECT count(*) FROM orphan_wards WHERE status IN ('open','crowded')", False),
    'ready-pill-furnaces': Metric('ready alchemy pill furnaces worldwide',
                                  "SELECT count(*) FROM pill_furnaces WHERE status='ready'", False),
    'resonant-sword-graves': Metric('resonant memorial sword graves worldwide',
                                    "SELECT count(*) FROM sword_graves WHERE status='resonant'", False),
    'active-beast-pens': Metric('active spirit-beast pens worldwide',
                                "SELECT count(*) FROM beast_pens WHERE status<>'empty'", False),
    'tended-incense-shrines': Metric('tended incense shrines worldwide',
                                     "SELECT count(*) FROM incense_shrines WHERE status='tended'", False),
    'intact-jade-slips': Metric('intact inscribed jade slips worldwide',
                                "SELECT count(*) FROM jade_slips WHERE status='intact'", False),
    'active-dye-works': Metric('active dye works worldwide',
                               "SELECT count(*) FROM dye_works WHERE status='active'", False),
    'active-silk-looms': Metric('active silk looms worldwide',
                                "SELECT count(*) FROM silk_looms WHERE status='active'", False),
    'active-quarry-sites': Metric('active stone quarry sites worldwide',
                                  "SELECT count(*) FROM quarry_sites WHERE status='active'", False),
    'stocked-fish-ponds': Metric('abundant or steady fish ponds worldwide',
                                 "SELECT count(*) FROM fish_ponds WHERE status IN ('abundant','steady')", False),
    'full-ice-houses': Metric('full winter ice houses worldwide',
                              "SELECT count(*) FROM ice_houses WHERE status='full'", False),
    'ready-signal-beacons': Metric('ready signal beacon towers worldwide',
                                   "SELECT count(*) FROM signal_beacons WHERE status='ready'", False),
    'active-post-houses': Metric('active official post houses worldwide',
                                 "SELECT count(*) FROM post_houses WHERE status='active'", False),
    'alert-night-watches': Metric('alert night-watch squads worldwide',
                                  "SELECT count(*) FROM night_watches WHERE status='alert'", False),
    'active-water-courts': Metric('active water-rights courts worldwide',
                                  "SELECT count(*) FROM water_courts WHERE status='active'", False),
    'severe-drought-logs': Metric('severe recorded droughts worldwide',
                                  'SELECT count(*) FROM drought_logs WHERE severity>=4', False),
    'lively-chess-circles': Metric('lively strategy chess circles worldwide',
                                   "SELECT count(*) FROM chess_circles WHERE status='lively'", False),
    'active-lantern-guilds': Metric('active lantern guilds worldwide',
                                    "SELECT count(*) FROM lantern_guilds WHERE status<>'dormant'", False),
    'active-book-clubs': Metric('active scholar reading circles worldwide',
                                "SELECT count(*) FROM reading_circles WHERE status='active'", False),
    'severe-earthquakes': Metric('severe recorded earthquakes worldwide',
                                 "SELECT count(*) FROM earthquake_records WHERE damage_level='severe'", False),
    'auspicious-star-showers': Metric('auspicious recorded star showers worldwide',
                                      "SELECT count(*) FROM star_shower_records WHERE interpreted_as='auspicious'", False),
    'tended-graveyards': Metric('tended ancestral graveyard registers worldwide',
                                "SELECT count(*) FROM graveyard_registers WHERE status='tended'", False),
    'severe-forest-fires': Metric('scorching forest fires recorded worldwide',
                                  "SELECT count(*) FROM forest_fire_logs WHERE outcome='scorched'", False),
    'shrine-fairs-count': Metric('recorded seasonal shrine fairs worldwide',
                                 'SELECT count(*) FROM shrine_fairs', False),
    'kin-migrations-count': Metric('recorded household kin migrations worldwide',
                                   'SELECT count(*) FROM kin_migrations', False),
    'compiled-technique-manifests': Metric('compiled technique blueprint manifests worldwide',
                                           'SELECT count(*) FROM technique_manifests', False),
    'replay-digest-years': Metric('years with recorded deterministic replay digests',
                                  'SELECT count(*) FROM annual_replay_digests', False),
    'pending-integrity-contracts': Metric('pending transactional integrity contracts worldwide',
                                          "SELECT count(*) FROM integrity_contracts WHERE state='pending'", False),
    'ready-breakthrough-candidates': Metric('cultivators assessed ready for breakthrough worldwide',
                                            "SELECT count(*) FROM breakthrough_assessments WHERE verdict='ready'", False),
    'cognitive-shift-events': Metric('recorded psychological drive shifts worldwide',
                                     'SELECT count(*) FROM cognitive_shifts', False),
    'masterwork-formulas': Metric('masterwork alchemy/talisman formulas discovered worldwide',
                                  "SELECT count(*) FROM formula_experiments WHERE grade='masterwork'", False),
    'critical-formation-networks': Metric('formation networks in critical state worldwide',
                                          "SELECT count(*) FROM formation_networks WHERE status='critical'", False),
    'active-scheduled-seclusions': Metric('active scheduled exclusive seclusion retreats worldwide',
                                          "SELECT count(*) FROM scheduled_seclusion_plans WHERE status='active'", False),
    'open-convergence-leads': Metric('open multi-signal opportunity convergence leads worldwide',
                                     "SELECT count(*) FROM convergence_leads WHERE status='open'", False),
    'resolved-calibrated-forecasts': Metric('resolved calibrated hazard forecasts worldwide',
                                            "SELECT count(*) FROM calibrated_forecasts WHERE status='resolved'", False),
    'available-material-lots': Metric('unexhausted tracked material lots worldwide',
                                      "SELECT count(*) FROM material_lots WHERE status<>'exhausted'", False),
    'distressed-household-budgets': Metric('distressed household budgets worldwide',
                                           "SELECT count(*) FROM household_budgets WHERE solvency='distressed'", False),
    'quality-scorecard-years': Metric('years with computed world quality scorecards',
                                      'SELECT count(*) FROM quality_scorecards', False),
    'archive-bundle-count': Metric('sealed checksummed archive bundles worldwide',
                                   'SELECT count(*) FROM archive_bundle_manifests', False),
    'completed-craft-orders': Metric('completed shared-engine craft orders worldwide',
                                     "SELECT count(*) FROM craft_orders WHERE status='completed'", False),
    'declining-settlements-demo': Metric('settlements with declining demographic continuity',
                                         '''SELECT count(*) FROM demographic_snapshots d
                                            WHERE continuity='declining'
                                              AND year=(SELECT max(year) FROM demographic_snapshots)''', False),
    'relic-artifacts-count': Metric('tracked artifacts elevated to relic status worldwide',
                                    "SELECT count(*) FROM tracked_artifacts WHERE status='relic'", False),
    'stressed-habitats-count': Metric('stressed or depleted ecological habitat zones worldwide',
                                      "SELECT count(*) FROM habitat_zones WHERE status IN ('stressed','depleted')", False),
    'active-excavations-count': Metric('active stratified ruin excavation sites worldwide',
                                       "SELECT count(*) FROM excavation_sites WHERE status='active'", False),
    'schema-contract-violated-years': Metric('years with violated database contract receipts',
                                             "SELECT count(*) FROM schema_contract_receipts WHERE status='violated'", False),
    'expressed-aptitude-profiles': Metric('residents with expressed innate aptitudes worldwide',
                                          "SELECT count(*) FROM aptitude_profiles WHERE stage='expressed'", False),
    'fractured-anatomy-plans': Metric('practitioners with fractured anatomy plans worldwide',
                                      "SELECT count(*) FROM anatomy_plans WHERE status='fractured'", False),
    'fragile-organizations-gov': Metric('organizations flagged fragile or critical in governance',
                                        '''SELECT count(*) FROM org_governance_snapshots o
                                           WHERE stability IN ('fragile','critical')
                                             AND year=(SELECT max(year) FROM org_governance_snapshots)''', False),
    'disputed-diplomatic-relations': Metric('bilateral diplomatic relations in disputed state',
                                            "SELECT count(*) FROM diplomatic_relations WHERE accord_state='disputed'", False),
    'market-clearing-count': Metric('matched inter-settlement commodity shipment commitments worldwide',
                                    'SELECT count(*) FROM market_clearings', False),
    'market-delivery-count': Metric('paid inter-settlement commodity deliveries worldwide',
                                    'SELECT count(*) FROM market_transactions', False),
    'adopted-technique-drafts': Metric('adopted invented technique drafts worldwide',
                                       "SELECT count(*) FROM technique_drafts WHERE status='adopted'", False),
    'turbulent-domains-count': Metric('settlements experiencing turbulent Dao equilibrium',
                                      '''SELECT count(*) FROM domain_equilibrium_logs d
                                         WHERE state='turbulent'
                                           AND year=(SELECT max(year) FROM domain_equilibrium_logs)''', False),
    'spiritual-tide-crest-years': Metric('recorded years in spiritual tide crest phase',
                                         "SELECT count(*) FROM spiritual_tide_cycles WHERE phase='crest'", False),
    'educated-scholars-count': Metric('residents tracking onto scholar pathway worldwide',
                                      "SELECT count(*) FROM education_records WHERE pathway='scholar'", False),
    'artisan-specialized-sites': Metric('settlements specialized in artisan production',
                                        '''SELECT count(*) FROM specialization_profiles s
                                           WHERE dominant_sector='artisan'
                                             AND year=(SELECT max(year) FROM specialization_profiles)''', False),
    'leading-research-sites': Metric('settlements rated leading in research quality',
                                     '''SELECT count(*) FROM research_quality_reports r
                                        WHERE tier='leading'
                                          AND year=(SELECT max(year) FROM research_quality_reports)''', False),
    'systemic-failure-cascades': Metric('systemic cross-system failure cascades recorded worldwide',
                                        "SELECT count(*) FROM failure_cascades WHERE status='systemic'", False),
    'resolved-encounters-count': Metric('structured non-privileged encounters resolved worldwide',
                                        'SELECT count(*) FROM resolved_encounters', False),
    'npc-decisions-logged': Metric('scored NPC cross-system decisions logged worldwide',
                                   'SELECT count(*) FROM npc_decision_logs', False),
    'reasoning-calls-used': Metric('total optional reasoning calls used worldwide',
                                   'SELECT coalesce(sum(calls_used),0) FROM reasoning_budgets', False),
    'active-engineered-constructs': Metric('active engineered spiritual constructs worldwide',
                                           "SELECT count(*) FROM engineered_constructs WHERE status='active'", False),
    'drifting-continuity-anchors': Metric('continuity anchors drifting or fragmented worldwide',
                                          "SELECT count(*) FROM continuity_anchors WHERE status IN ('drifting','fragmented')", False),
    'stable-pocket-domains': Metric('stable bounded pocket domains worldwide',
                                    "SELECT count(*) FROM pocket_domains WHERE status='stable'", False),
    'insight-seminars-count': Metric('recorded master-disciple insight seminars worldwide',
                                     'SELECT count(*) FROM insight_seminars', False),
    'flourishing-cultural-crafts': Metric('flourishing cultural craft houses worldwide',
                                          "SELECT count(*) FROM cultural_craft_houses WHERE status='flourishing'", False),
    'delayed-logistics-dispatches': Metric('currently delayed freight dispatches worldwide',
                                           "SELECT count(*) FROM logistics_dispatches WHERE status='delayed'", False),
    'certified-charter-sites': Metric('settlements certified under quality charters',
                                      '''SELECT count(*) FROM charter_compliance_audits c
                                         WHERE tier='certified'
                                           AND year=(SELECT max(year) FROM charter_compliance_audits)''', False),
    'ascension-eligible-karma': Metric('cultivators eligible for ascension by karma ledger',
                                       "SELECT count(*) FROM karma_accounts WHERE ascension_tier='eligible'", False),
    'verified-realm-paths': Metric('verified discovered alternative cultivation paths',
                                   "SELECT count(*) FROM discovered_realm_paths WHERE status='verified'", False),
    'codified-composite-arts': Metric('codified multi-discipline composite arts worldwide',
                                      "SELECT count(*) FROM composite_arts WHERE status='codified'", False),
    'potent-site-residues': Metric('potent site-bound spiritual residues worldwide',
                                   "SELECT count(*) FROM site_spiritual_residues WHERE status='potent'", False),
    'ordinary-heirlooms-count': Metric('preserved everyday heirloom objects worldwide',
                                       "SELECT count(*) FROM everyday_ritual_objects WHERE status='heirloom'", False),
    'active-profession-contracts': Metric('active escrowed profession contracts worldwide',
                                          "SELECT count(*) FROM profession_contracts WHERE status IN ('reserved','in_progress')", False),
    'charged-engineered-talismans': Metric('charged engineered talisman plates worldwide',
                                           "SELECT count(*) FROM engineered_talismans WHERE status='charged'", False),
    'sealed-custody-vaults': Metric('sealed spatial custody vaults worldwide',
                                    "SELECT count(*) FROM custody_vaults WHERE status='sealed'", False),
    'overloaded-energy-states': Metric('cultivators in overloaded energy resonance regime',
                                       "SELECT count(*) FROM energy_resonance_states WHERE regime='overloaded'", False),
    'active-gifts-curses': Metric('active personal gifts or curses worldwide',
                                  "SELECT count(*) FROM personal_gifts_curses WHERE status='active'", False),
    'living-org-traditions': Metric('living institutional traditions worldwide',
                                    "SELECT count(*) FROM institutional_traditions WHERE status='living'", False),
    'insolvency-events-count': Metric('recorded economic insolvency restructurings worldwide',
                                      'SELECT count(*) FROM insolvency_events', False),
    'prefecture-plus-charters': Metric('settlements chartered as prefecture or capital',
                                       "SELECT count(*) FROM territorial_charters WHERE tier IN ('prefecture','capital')", False),
    'harsh-climate-sites': Metric('settlements currently experiencing harsh rolling climate',
                                  '''SELECT count(*) FROM climate_regime_states c
                                     WHERE regime='harsh'
                                       AND year=(SELECT max(year) FROM climate_regime_states)''', False),
    'renowned-martial-schools': Metric('renowned martial curricula schools worldwide',
                                       "SELECT count(*) FROM martial_schools WHERE status='renowned'", False),
    'standardized-tech-adoptions': Metric('practical technologies reaching standard adoption',
                                          "SELECT count(*) FROM tech_adoptions WHERE status='standard'", False),
    'completed-restorations': Metric('completed ecological restoration projects worldwide',
                                     "SELECT count(*) FROM site_restoration_projects WHERE status='completed'", False),
    'lush-qi-terraces': Metric('lush qi-irrigated crop terraces worldwide',
                               "SELECT count(*) FROM qi_crop_terraces WHERE status='lush'", False),
    'active-husbandry-contracts': Metric('active spirit-beast husbandry assignments worldwide',
                                         "SELECT count(*) FROM husbandry_assignments WHERE status='active'", False),
    'critical-clinical-triages': Metric('critical clinical triage records worldwide',
                                        "SELECT count(*) FROM clinical_triage_records WHERE triage_tier='critical'", False),
    'canonical-scripture-editions': Metric('canonical scripture editions worldwide',
                                           "SELECT count(*) FROM scripture_editions WHERE status='canonical'", False),
    'calibrated-instruments': Metric('calibrated astronomical/geomantic instruments worldwide',
                                     "SELECT count(*) FROM observatory_instruments WHERE status='calibrated'", False),
    'upgraded-artifact-refinements': Metric('successful artifact grade upgrades worldwide',
                                            "SELECT count(*) FROM artifact_refinements WHERE outcome='upgraded'", False),
    'adopted-recipe-versions': Metric('adopted alchemy recipe lineage versions worldwide',
                                      "SELECT count(*) FROM alchemy_recipe_versions WHERE status='adopted'", False),
    'lit-soul-lamps': Metric('active lit soul lamps worldwide',
                             "SELECT count(*) FROM soul_lamp_bonds WHERE lamp_state='lit'", False),
    'delivered-freight-manifests': Metric('freight manifests delivered cleanly worldwide',
                                          "SELECT count(*) FROM freight_manifests WHERE status='delivered'", False),
    'seated-successions': Metric('leadership successions seated worldwide',
                                 "SELECT count(*) FROM succession_proceedings WHERE status='seated'", False),
    'verified-rumor-claims': Metric('origin-tracked rumor claims verified worldwide',
                                    "SELECT count(*) FROM rumor_claims WHERE truth_status='verified'", False),
    'sold-escrow-auctions': Metric('escrow-backed auction lots sold worldwide',
                                   "SELECT count(*) FROM auction_escrow_lots WHERE status='sold'", False),
    'settled-probate-cases': Metric('post-mortem estate probate cases settled worldwide',
                                    "SELECT count(*) FROM estate_probate_cases WHERE status='settled'", False),
    'redeemed-contributions': Metric('stock-backed sect contribution redemptions worldwide',
                                     "SELECT count(*) FROM contribution_ledger WHERE entry_kind='redeemed'", False),
    'mapped-expeditions': Metric('survey expeditions returning with mapped coverage worldwide',
                                 "SELECT count(*) FROM expedition_party_logs WHERE outcome='mapped'", False),
    'verified-dao-syntheses': Metric('verified personal Dao principle syntheses worldwide',
                                     "SELECT count(*) FROM dao_synthesis_works WHERE status='verified'", False),
    'active-labor-contracts': Metric('active wage-backed employment contracts worldwide',
                                     "SELECT count(*) FROM labor_contracts WHERE status='active'", False),
    'conserved-ruin-logs': Metric('ruin weathering logs marked conserved worldwide',
                                  "SELECT count(*) FROM ruin_weathering_logs WHERE status_after='conserved'", False),
    'active-treaties': Metric('active ratified bilateral treaties worldwide',
                              "SELECT count(*) FROM treaty_instruments WHERE status='active'", False),
    'empty-energy-vessels': Metric('emptied energy vessels retained in custody worldwide',
                                   "SELECT count(*) FROM energy_vessels WHERE status='empty'", False),
    'contested-charters': Metric('institutional charters under active schism worldwide',
                                 "SELECT count(*) FROM institution_charters WHERE status='contested'", False),
    'active-service-bookings': Metric('active exclusive facility service reservations worldwide',
                                      "SELECT count(*) FROM service_reservations WHERE status='active'", False),
    'fusion-lineage-nodes': Metric('multi-parent fused technique lineage nodes worldwide',
                                   "SELECT count(*) FROM technique_lineage_nodes WHERE node_kind='fusion'", False),
    'defaulted-asset-leases': Metric('asset leases ending in default worldwide',
                                     "SELECT count(*) FROM asset_leases WHERE status='defaulted'", False),
    'active-personal-commitments': Metric('active persistent individual commitments worldwide',
                                          "SELECT count(*) FROM personal_commitments WHERE status='active'", False),
    'open-offense-warrants': Metric('open enforcement warrants linked to recorded offenses worldwide',
                                    "SELECT count(*) FROM offense_records WHERE status='warrant'", False),
    'polluted-settlements': Metric('settlements classified polluted or critical worldwide',
                                   "SELECT count(*) FROM ecological_pollution_sites WHERE status IN ('polluted','critical')", False),
    'defaulted-loans': Metric('bounded loan contracts ending in default worldwide',
                              "SELECT count(*) FROM loan_contracts WHERE status='defaulted'", False),
    'blocked-meridian-cultivators': Metric('living cultivators with blocked or injured meridians',
                                           "SELECT count(*) FROM meridian_strain_records WHERE status IN ('blocked','injured')", False),
    'awakened-bloodlines': Metric('cultivators with awakened bloodline expressions worldwide',
                                  "SELECT count(*) FROM bloodline_expressions WHERE status='awakened'", False),
    'open-trade-escrows': Metric('open or partially filled escrowed trade orders worldwide',
                                 "SELECT count(*) FROM trade_escrow_orders WHERE status IN ('open','partial')", False),
    'directed-social-ties': Metric('recorded directed social ties worldwide',
                                   'SELECT count(*) FROM social_ties', False),
    'stable-inner-worlds': Metric('stable cultivator inner-world apertures worldwide',
                                  "SELECT count(*) FROM inner_world_apertures WHERE status='stable'", False),
    'full-storage-containers': Metric('storage containers at full weight capacity worldwide',
                                      "SELECT count(*) FROM storage_containers WHERE status='full'", False),
    'dissolved-org-settlements': Metric('organizations with completed dissolution settlements',
                                        'SELECT count(*) FROM dissolution_settlements', False),
    'currency-reforms-count': Metric('recorded currency redenomination events worldwide',
                                     'SELECT count(*) FROM redenomination_events', False),
    'registered-legacy-wills': Metric('living registered legacy wills and trusts worldwide',
                                      "SELECT count(*) FROM legacy_wills WHERE status='registered'", False),
    'site-discovery-events': Metric('separate personal site discovery knowledge events worldwide',
                                    'SELECT count(*) FROM site_discoveries', False),
    'validated-research-projects': Metric('validated institutional research projects worldwide',
                                          "SELECT count(*) FROM research_team_projects WHERE stage='validated'", False),
    'completed-transmissions': Metric('completed full-chapter teaching transmissions worldwide',
                                      "SELECT count(*) FROM transmission_events WHERE outcome='completed'", False),
    'active-profession-licenses': Metric('active guild-issued profession licenses worldwide',
                                         "SELECT count(*) FROM profession_licenses WHERE status='active'", False),
    'active-religious-movements': Metric('active religious movements worldwide',
                                         "SELECT count(*) FROM religious_movements WHERE status='active'", False),
    'offline-spatial-corridors': Metric('spatial freight corridors currently offline worldwide',
                                        "SELECT count(*) FROM spatial_corridors WHERE status='offline'", False),
    'retained-episodic-memories': Metric('retained NPC episodic memories worldwide',
                                         'SELECT count(*) FROM episodic_memories WHERE retained=1', False),
    'bottlenecked-supply-links': Metric('multi-tier supply-chain contracts currently bottlenecked',
                                        "SELECT count(*) FROM supply_chain_contracts WHERE status='bottlenecked'", False),
    'canonical-realm-count': Metric('canonical cultivation realm definitions installed',
                                    'SELECT count(*) FROM realm_definitions', False),
    'active-formation-arrays': Metric('formation array instances currently in active stage',
                                      "SELECT count(*) FROM formation_instances WHERE stage='active'", False),
    'artifact-repair-events': Metric('recorded artifact repair and maintenance interventions',
                                     'SELECT count(*) FROM artifact_maintenance_logs', False),
    'certified-standard-audits': Metric('cross-profession batches certified against published standards',
                                        "SELECT count(*) FROM standard_certifications WHERE verdict='certified'", False),
    'strained-household-obligations': Metric('household care obligations currently strained by shortfalls',
                                             "SELECT count(*) FROM household_obligations WHERE status='strained'", False),
    'dry-climate-site-years': Metric('recorded dry or frost settlement-years worldwide',
                                     "SELECT count(*) FROM climate_year_states WHERE regime IN ('dry','frost')", False),
    'active-talisman-batches': Metric('active finite-charge talisman batches worldwide',
                                      "SELECT count(*) FROM talisman_charge_batches WHERE status='active'", False),
    'open-diplomatic-offers': Metric('open diplomatic offers or counteroffers worldwide',
                                     "SELECT count(*) FROM diplomatic_offers WHERE stage IN ('offer','counteroffer')", False),
    'masterwork-alchemy-batches': Metric('masterwork refined alchemy pill batches worldwide',
                                         "SELECT count(*) FROM alchemy_batch_profiles WHERE grade='masterwork'", False),
    'excavated-ruin-strata': Metric('archaeological ruin strata fully excavated worldwide',
                                    "SELECT count(*) FROM ruin_strata WHERE excavation_status='excavated'", False),
    'unfunded-budget-lines': Metric('civic public budget service lines left unfunded',
                                    "SELECT count(*) FROM public_budget_allocations WHERE status='unfunded'", False),
    'tribulation-trials-total': Metric('recorded high-realm breakthrough tribulation trials',
                                       'SELECT count(*) FROM tribulation_records', False),
    'ascension-receipts-total': Metric('immutable ascension gate transition receipts recorded',
                                       'SELECT count(*) FROM ascension_receipts', False),
    'insolvent-insurance-pools': Metric('mutual insurance pools currently insolvent worldwide',
                                        "SELECT count(*) FROM insurance_pools WHERE status='insolvent'", False),
    'active-trade-tariffs': Metric('active inter-settlement trade tariff schedules',
                                   "SELECT count(*) FROM trade_tariffs WHERE status='active'", False),
    'sect-rank-promotions': Metric('disciples promoted via charter-based rank exams',
                                   "SELECT count(*) FROM sect_rank_exams WHERE outcome='promoted'", False),
    'climate-migration-events': Metric('migration events triggered by climate stress',
                                       "SELECT count(*) FROM migration_records WHERE reason_code='climate_stress'", False),
    'pill-doses-consumed': Metric('total alchemy pill doses consumed from finite batches',
                                  'SELECT count(*) FROM pill_consumption_logs', False),
    'tracked-harvest-records': Metric('annual settlement agricultural harvest records logged',
                                      'SELECT count(*) FROM harvest_records', False),
    'tracked-beast-pedigrees': Metric('spirit beasts with recorded breeding pedigrees',
                                      'SELECT count(*) FROM beast_pedigrees', False),
    'classified-archive-records': Metric('institutional archive records marked restricted or redacted',
                                         "SELECT count(*) FROM archive_records WHERE classification IN ('restricted','redacted')", False),
    'running-workshop-jobs': Metric('workshop bay queue jobs currently running',
                                    "SELECT count(*) FROM workshop_queue_jobs WHERE status='running'", False),
    'llm-cached-advice': Metric('cached deterministic LLM advice entries recorded',
                                'SELECT count(*) FROM llm_advice_cache', False),
    'sect-tributes-arrears': Metric('internal sect tribute obligations currently in arrears',
                                    "SELECT count(*) FROM sect_tribute_obligations WHERE status='arrears'", False),
    'dominant-guild-domains': Metric('guild domain shares classified as dominant (>=60%)',
                                     "SELECT count(*) FROM guild_market_shares WHERE status='dominant'", False),
    'active-retreat-sessions': Metric('active exclusive meditation retreat sessions worldwide',
                                      "SELECT count(*) FROM retreat_sessions WHERE status='active'", False),
    'open-trade-routes': Metric('maintained trade routes currently in open status',
                                "SELECT count(*) FROM trade_routes WHERE status='open'", False),
    'tended-lineage-memorials': Metric('physical founder memorials currently tended worldwide',
                                       "SELECT count(*) FROM lineage_memorials WHERE status='tended'", False),
    'active-tax-exemptions': Metric('active settlement tax exemptions and relief waivers',
                                    "SELECT count(*) FROM tax_exemptions WHERE status='active'", False),
    'breached-spiritual-oaths': Metric('binding spiritual oaths ending in breach',
                                       "SELECT count(*) FROM spiritual_oaths WHERE status='breached'", False),
    'broken-construct-units': Metric('autonomous construct units currently halted broken',
                                     "SELECT count(*) FROM construct_units WHERE status='broken'", False),
    'held-cultural-festivals': Metric('treasury-funded cultural festivals successfully held',
                                      "SELECT count(*) FROM cultural_festivals WHERE status='held'", False),
    'depleted-herb-patches': Metric('wild spiritual herb patches currently depleted',
                                    "SELECT count(*) FROM wild_herb_patches WHERE status='depleted'", False),
    'lost-courier-dispatches': Metric('physical courier dispatches lost in transit',
                                      "SELECT count(*) FROM courier_dispatches WHERE outcome='lost'", False),
    'dao-forum-consensus': Metric('formal Dao forum debates ending in consensus',
                                  "SELECT count(*) FROM dao_forum_sessions WHERE outcome='consensus'", False),
    'empty-granary-sites': Metric('settlements whose municipal granary reserve is empty',
                                  "SELECT count(*) FROM granary_reserves WHERE status='empty'", False),
    'active-mentor-contracts': Metric('active exclusive mentor-apprentice contracts worldwide',
                                      "SELECT count(*) FROM mentor_contracts WHERE status='active'", False),
    'exhausted-ore-deposits': Metric('non-renewable mineral deposits permanently exhausted',
                                     "SELECT count(*) FROM ore_deposits WHERE status='exhausted'", False),
    'enrolled-academy-students': Metric('students currently enrolled in academy curricula',
                                        "SELECT count(*) FROM academy_enrollments WHERE status='enrolled'", False),
    'unsafe-water-wells': Metric('settlements whose municipal well is dry or contaminated',
                                 "SELECT count(*) FROM water_wells WHERE status IN ('dry','contaminated')", False),
    'intact-scriptorium-copies': Metric('intact physical manuscript copies preserved worldwide',
                                        "SELECT count(*) FROM physical_scriptorium_copies WHERE status='intact'", False),
    'safe-caravan-escorts': Metric('armed caravan escort runs completed without skirmish',
                                   "SELECT count(*) FROM caravan_escorts WHERE outcome='safe'", False),
    'clinic-recoveries': Metric('clinic admissions ending in recovered or stabilized state',
                                "SELECT count(*) FROM strain_clinic_admissions WHERE outcome IN ('recovered','stabilized')", False),
    'closed-crossing-bridges': Metric('maintained crossing bridges currently closed for safety',
                                      "SELECT count(*) FROM crossing_bridges WHERE status='closed'", False),
    'escalated-watch-alarms': Metric('perimeter watch alarms ending in escalation',
                                     "SELECT count(*) FROM watch_alarms WHERE outcome='escalated'", False),
    'court-textile-batches': Metric('artisan textile batches earning court quality grade',
                                    "SELECT count(*) FROM textile_batches WHERE quality_grade='court'", False),
    'held-work-materials': Metric('units of workshop stock held for scheduled work worldwide',
                                  'SELECT coalesce(sum(quantity),0) FROM work_material_holds WHERE settled_tick IS NULL', False),
    'site-held-work-materials': Metric('units of workshop stock held for scheduled work in a settlement',
                                       '''SELECT coalesce(sum(h.quantity),0) FROM settlements s LEFT JOIN work_material_holds h
            ON h.settlement=s.id AND h.settled_tick IS NULL WHERE s.id=?'''),
    'object-work-interruptions': Metric('work orders interrupted by an ordinary object change worldwide',
                                        "SELECT count(*) FROM object_work_notices WHERE result='work interrupted'", False),
    'archived-event-count': Metric('distinct event IDs registered in history archives worldwide',
                                   'SELECT count(DISTINCT event) FROM history_archive_members', False),
    'craft-lessons-completed': Metric('completed ordinary craft lessons worldwide',
                                      "SELECT count(*) FROM craft_lessons WHERE outcome='learned'", False),
    'person-craft-lessons': Metric('completed ordinary craft lessons for a person',
                                   """SELECT count(*) FROM craft_lessons l JOIN people p ON p.id=l.student
            WHERE p.id=? AND l.outcome='learned'"""),
    'family-gatherings': Metric('recorded local family reunions worldwide',
                                'SELECT count(*) FROM family_gatherings', False),
    'site-facility-closures': Metric('recorded civic facility closures in a settlement',
                                     """SELECT count(*) FROM civic_facilities f JOIN settlements s ON s.id=f.settlement
            WHERE s.id=? AND f.closed IS NOT NULL"""),
    'site-service-shortfalls': Metric('recorded civic service unavailability in a settlement',
                                      """SELECT count(*) FROM facility_service_events e JOIN civic_facilities f ON f.id=e.facility
            JOIN settlements s ON s.id=f.settlement WHERE s.id=?"""),
    'municipal-credit-outstanding': Metric('outstanding municipal household advances worldwide',
                                           'SELECT coalesce(sum(balance),0) FROM household_advances WHERE closed IS NULL', False),
    'mortal-life-anchors': Metric('active mortal life anchors',
                                  'SELECT count(*) FROM mortal_anchors WHERE ended IS NULL', False),
    'life-chapters': Metric('recorded long-life chapters',
                            'SELECT count(*) FROM life_chapters', False),
    'gift-development-records': Metric('recorded innate gift development years',
                                       'SELECT count(*) FROM gift_expression_years', False),
    'local-chronicles': Metric('written local historical entries',
                               'SELECT count(*) FROM local_chronicles', False),
    'site-local-chronicles': Metric('written historical entries at a settlement',
                                    'SELECT count(*) FROM local_chronicles WHERE site=?'),
    'cosmic-tide-effects': Metric('recorded local cosmic tide effects',
                                  'SELECT count(*) FROM cosmic_local_effects', False),
    'archive-translations': Metric('recorded archive translations worldwide',
                                   'SELECT count(*) FROM archive_translations', False),
    'person-translated-readings': Metric('recorded translated readings by a person',
                                         'SELECT count(*) FROM translation_readings WHERE person=?'),
    'imprint-intensity': Metric('total remaining trace intensity at a settlement',
                                """SELECT coalesce((SELECT sum(intensity) FROM terrain_imprints
            WHERE site=s.id AND faded IS NULL),0) FROM settlements s WHERE s.id=?"""),
    'qi-debt': Metric('outstanding personal borrowed qi',
                      """SELECT coalesce((SELECT sum(principal-repaid) FROM spiritual_obligations
            WHERE beneficiary=p.id AND status='open'),0) FROM people p WHERE p.id=?"""),
    'failed-events': Metric('unresolved scheduler failures',
                            "SELECT count(*) FROM scheduled_events WHERE state='failed'", False),
    'active-work': Metric('active work orders worldwide',
                          "SELECT count(*) FROM work_orders WHERE status='active'", False),
    'open-research': Metric('open research projects worldwide',
                            "SELECT count(*) FROM research_projects WHERE state='open'", False),
    'active-research-teams': Metric('institution-backed research teams worldwide',
                                    'SELECT count(*) FROM research_partnerships WHERE ended IS NULL', False),
    'research-coins-spent': Metric('public coins spent on institution-backed research seasons',
                                   "SELECT coalesce(sum(amount),0) FROM research_season_costs WHERE outcome='funded'", False),
    'research-unfunded-seasons': Metric('institution-backed research seasons denied for lack of public funds',
                                        "SELECT count(*) FROM research_season_costs WHERE outcome='unfunded'", False),
    'site-research-coins-spent': Metric('public coins spent on institution-backed research at a settlement',
                                        "SELECT coalesce(sum(amount),0) FROM research_season_costs WHERE site=? AND outcome='funded'"),
    'active-reservations': Metric('active time reservations worldwide',
                                  'SELECT count(*) FROM practice_reservations WHERE released IS NULL', False),
    'technique-practice-records': Metric('recorded yearly cultivator technique choices',
                                         'SELECT count(*) FROM technique_practice_years', False),
    'technique-practice-strain': Metric('foundation strain added by practiced technique forms this year',
                                        '''SELECT coalesce(sum(foundation_strain),0) FROM technique_practice_years
            WHERE year=CAST((SELECT value FROM meta WHERE key='year') AS INTEGER)''', False),
    'public-care-dependents': Metric('children currently receiving public care in a settlement',
                                     "SELECT count(*) FROM care_placements WHERE settlement=? AND guardian IS NULL AND ended IS NULL"),
    'artisan-outputs': Metric('recorded artisan workshop orders by a person',
                              'SELECT count(*) FROM workshop_orders WHERE operator=?'),
    'compiled-process-designs': Metric('process designs accepted by the recipe compiler this year',
                                       '''SELECT count(*) FROM process_compile_checks c
            WHERE c.year=CAST((SELECT value FROM meta WHERE key='year') AS INTEGER)
              AND c.status='ready' ''', False),
    'rejected-process-designs': Metric('process designs rejected by the recipe compiler this year',
                                       '''SELECT count(*) FROM process_compile_checks c
            WHERE c.year=CAST((SELECT value FROM meta WHERE key='year') AS INTEGER)
              AND c.status='rejected' ''', False),
    'held-production-equipment': Metric('reusable tool units currently held by active production orders',
                                        'SELECT coalesce(sum(units),0) FROM process_equipment_holds WHERE released_year IS NULL', False),
    'site-held-production-equipment': Metric('reusable tool units held by active production at a settlement',
                                             'SELECT coalesce(sum(units),0) FROM process_equipment_holds WHERE site=? AND released_year IS NULL'),
    'research-evidence': Metric('research evidence records for a project',
                                'SELECT count(*) FROM research_evidence WHERE project=?'),
    'craft-experiment-evidence': Metric('recorded batch and use observations in craft experiments worldwide',
                                        'SELECT count(*) FROM research_experiment_sources', False),
    'alchemy-experiments': Metric('alchemy experiment projects, including closed histories',
                                  '''SELECT count(*) FROM research_experiments e JOIN research_experiment_projects x
            ON x.experiment=e.id WHERE e.discipline='alchemy' ''', False),
    'talisman-experiments': Metric('talisman experiment projects, including closed histories',
                                   '''SELECT count(*) FROM research_experiments e JOIN research_experiment_projects x
            ON x.experiment=e.id WHERE e.discipline='talisman' ''', False),
    'clinical-studies': Metric('descriptive clinical outcome studies worldwide',
                               'SELECT count(*) FROM clinical_studies', False),
    'clinical-case-evidence': Metric('treated illness outcomes recorded in clinical studies worldwide',
                                     'SELECT count(*) FROM clinical_study_cases', False),
    'site-clinical-studies': Metric('descriptive clinical outcome studies at a settlement',
                                    'SELECT count(*) FROM clinical_studies WHERE site=?'),
    'site-clinical-cases': Metric('treated illness outcomes recorded in clinical studies at a settlement',
                                  '''SELECT count(*) FROM clinical_study_cases c JOIN clinical_studies s ON s.id=c.study
            WHERE s.site=?'''),
    'herb-ecology-studies': Metric('observational herb ecology studies worldwide',
                                   'SELECT count(*) FROM herb_ecology_studies', False),
    'herb-ecology-observations': Metric('annual herb ecology records worldwide',
                                        'SELECT count(*) FROM herb_ecology_observations', False),
    'site-herb-ecology-studies': Metric('observational herb ecology studies at a settlement',
                                        'SELECT count(*) FROM herb_ecology_studies WHERE site=?'),
    'site-herb-ecology-observations': Metric('annual herb ecology records at a settlement',
                                             '''SELECT count(*) FROM herb_ecology_observations WHERE site=?'''),
    'geomancy-siting-studies': Metric('geomantic formation siting studies worldwide',
                                      'SELECT count(*) FROM formation_research_studies', False),
    'geomancy-siting-observations': Metric('formation operating records reviewed against geomantic site fit',
                                           'SELECT count(*) FROM formation_study_observations', False),
    'site-geomancy-siting-studies': Metric('geomantic formation siting studies at a settlement',
                                           'SELECT count(*) FROM formation_research_studies WHERE site=?'),
    'site-geomancy-siting-observations': Metric('formation operation reviews at a settlement',
                                                '''SELECT count(*) FROM formation_study_observations o
            JOIN formation_research_studies s ON s.id=o.study WHERE s.site=?'''),
    'forecast-calibration-studies': Metric('institutional studies of local forecast calibration worldwide',
                                           'SELECT count(*) FROM forecast_research_studies', False),
    'forecast-calibration-observations': Metric('forecast and climate comparisons reviewed as research worldwide',
                                                'SELECT count(*) FROM forecast_study_observations', False),
    'site-forecast-calibration-studies': Metric('local forecast calibration studies at a settlement',
                                                'SELECT count(*) FROM forecast_research_studies WHERE site=?'),
    'site-forecast-calibration-observations': Metric('forecast calibration research records at a settlement',
                                                     '''SELECT count(*) FROM forecast_study_observations WHERE settlement=?'''),
    'fauna-ecology-studies': Metric('longitudinal spirit-beast habitat studies worldwide',
                                    'SELECT count(*) FROM fauna_ecology_studies', False),
    'fauna-ecology-observations': Metric('annual spirit-beast habitat research records worldwide',
                                         'SELECT count(*) FROM fauna_ecology_observations', False),
    'fauna-ecology-interaction-observations': Metric('fauna research records with observed species interaction history',
                                                     'SELECT count(*) FROM fauna_ecology_observations WHERE interactions_known=1', False),
    'fauna-ecology-unknown-interactions': Metric('legacy fauna research records without recoverable interaction or beast-growth history',
                                                 'SELECT count(*) FROM fauna_ecology_observations WHERE interactions_known=0', False),
    'fauna-ecology-beast-advances': Metric('awakened-beast cultivation advances observed in habitat research',
                                           'SELECT coalesce(sum(beast_advances),0) FROM fauna_ecology_observations WHERE beast_growth_known=1', False),
    'site-fauna-ecology-studies': Metric('longitudinal spirit-beast habitat studies at a settlement',
                                         'SELECT count(*) FROM fauna_ecology_studies WHERE site=?'),
    'site-fauna-ecology-observations': Metric('annual spirit-beast habitat research records at a settlement',
                                              'SELECT count(*) FROM fauna_ecology_observations WHERE site=?'),
    'site-fauna-ecology-interaction-observations': Metric('fauna research records with observed interaction history at a settlement',
                                                          'SELECT count(*) FROM fauna_ecology_observations WHERE site=? AND interactions_known=1'),
    'site-fauna-ecology-unknown-interactions': Metric('legacy fauna research records without recoverable interaction or beast-growth history at a settlement',
                                                      'SELECT count(*) FROM fauna_ecology_observations WHERE site=? AND interactions_known=0'),
    'site-fauna-ecology-beast-advances': Metric('awakened-beast stage advances observed in habitat research at a settlement',
                                                'SELECT coalesce(sum(beast_advances),0) FROM fauna_ecology_observations WHERE site=? AND beast_growth_known=1'),
    'living-spirit-beasts': Metric('living awakened spirit beasts worldwide',
                                   'SELECT count(*) FROM spirit_beasts WHERE passed IS NULL', False),
    'cultivating-spirit-beasts': Metric('living spirit beasts above their newly awakened stage',
                                        '''SELECT count(*) FROM spirit_beast_training g JOIN spirit_beasts b ON b.id=g.beast
            WHERE g.stage>0 AND b.passed IS NULL''', False),
    'ancient-spirit-beasts': Metric('living ancient-stage spirit beasts',
                                    '''SELECT count(*) FROM spirit_beast_training g JOIN spirit_beasts b ON b.id=g.beast
            WHERE g.stage=3 AND b.passed IS NULL''', False),
    'beast-cultivation-records': Metric('dated annual qi growth records for awakened beasts',
                                        'SELECT count(*) FROM beast_training_years', False),
    'beast-cultivation-advancements': Metric('recorded spirit-beast stage advances worldwide',
                                             'SELECT count(*) FROM beast_training_years WHERE stage_after>stage_before', False),
    'site-beast-cultivation-records': Metric('dated annual beast growth records at a settlement',
                                             'SELECT count(*) FROM beast_training_years WHERE settlement=?'),
    'beast-husbandry-records': Metric('recorded professional spirit-beast care worldwide',
                                      'SELECT count(*) FROM beast_care_years', False),
    'site-beast-husbandry-records': Metric('professional spirit-beast care at a settlement',
                                           'SELECT count(*) FROM beast_care_years WHERE settlement=?'),
    'person-beast-husbandry-records': Metric('professional care performed by a keeper',
                                             'SELECT count(*) FROM beast_care_years WHERE keeper=?'),
    'beast-herb-symbioses': Metric('recorded wild beast and herb dispersal relationships worldwide',
                                   'SELECT count(*) FROM beast_herb_symbioses', False),
    'site-beast-herb-symbioses': Metric('recorded wild beast and herb dispersal relationships at a settlement',
                                        'SELECT count(*) FROM beast_herb_symbioses WHERE settlement=?'),
    'symbiosis-recruits': Metric('additional beast recruits supported by prior herb dispersal worldwide',
                                 'SELECT coalesce(sum(recruits),0) FROM symbiosis_recruitment', False),
    'beast-discipline-practitioners': Metric('living beasts with recorded cultivation disciplines',
                                             '''SELECT count(*) FROM beast_disciplines d JOIN spirit_beasts b ON b.id=d.beast
            WHERE b.passed IS NULL''', False),
    'beast-discipline-records': Metric('recorded nonhuman discipline practice years',
                                       'SELECT count(*) FROM beast_discipline_years', False),
    'site-beast-discipline-records': Metric('recorded nonhuman discipline practice at a settlement',
                                            'SELECT count(*) FROM beast_discipline_years WHERE settlement=?'),
    'living-treasures': Metric('artifacts that have reached the living-treasure stage',
                               'SELECT count(*) FROM artifact_growth WHERE stage=3', False),
    'site-living-treasures': Metric('living treasures owned by members resident at a settlement',
                                    '''SELECT count(*) FROM artifact_growth g JOIN artifacts a ON a.id=g.artifact
            JOIN people p ON p.id=a.owner WHERE g.stage=3 AND a.lost IS NULL AND p.death IS NULL AND p.home=?'''),
    'artifact-cultivation-records': Metric('dated artifact cultivation and refinement records worldwide',
                                           'SELECT count(*) FROM artifact_growth_history', False),
    'person-artifact-cultivation-records': Metric('dated artifact refinement actions by a cultivator',
                                                  'SELECT count(*) FROM artifact_growth_history WHERE owner=?'),
    'site-artifact-cultivation-records': Metric('dated artifact refinement actions at a settlement',
                                                'SELECT count(*) FROM artifact_growth_history WHERE settlement=?'),
    'artifact-refinement-resonance': Metric('total stored refinement resonance across artifacts',
                                            'SELECT coalesce(sum(resonance),0) FROM artifact_growth', False),
    'site-living-spirit-beasts': Metric('living awakened spirit beasts at a settlement',
                                        'SELECT count(*) FROM spirit_beasts WHERE settlement=? AND passed IS NULL'),
    'wild-habitat-population': Metric('total wild spirit-beast population worldwide',
                                      'SELECT coalesce(sum(population),0) FROM spirit_habitats', False),
    'site-wild-habitat-population': Metric('wild spirit-beast population at a settlement',
                                           'SELECT coalesce(sum(population),0) FROM spirit_habitats WHERE settlement=?'),
    'habitat-disturbance': Metric('mean disturbance across recorded wild habitats worldwide',
                                  'SELECT coalesce(round(avg(disturbance)),0) FROM spirit_habitats', False),
    'habitat-interactions': Metric('recorded annual competition and predation effects worldwide',
                                   'SELECT count(*) FROM habitat_interactions', False),
    'site-habitat-interactions': Metric('recorded annual competition and predation effects at a settlement',
                                        'SELECT count(*) FROM habitat_interactions WHERE settlement=?'),
    'habitat-interaction-pressure': Metric('current-year recorded species interaction pressure worldwide',
                                           '''SELECT coalesce(sum(pressure),0) FROM habitat_interactions WHERE year=
            CAST((SELECT value FROM meta WHERE key='year') AS INTEGER)''', False),
    'site-habitat-interaction-pressure': Metric('current-year recorded species interaction pressure at a settlement',
                                                '''SELECT coalesce(sum(pressure),0) FROM habitat_interactions WHERE settlement=? AND year=
            CAST((SELECT value FROM meta WHERE key='year') AS INTEGER)'''),
    'site-habitat-disturbance': Metric('mean disturbance across habitats at a settlement',
                                       'SELECT coalesce(round(avg(disturbance)),0) FROM spirit_habitats WHERE settlement=?'),
    'habitat-pollution': Metric('mean pollution in current-year habitat condition snapshots',
                                '''SELECT coalesce(round(avg(pollution)),0) FROM habitat_conditions WHERE pollution_known=1
            AND year=CAST((SELECT value FROM meta WHERE key='year') AS INTEGER)''', False),
    'site-habitat-pollution': Metric('mean current-year habitat pollution at a settlement',
                                     '''SELECT coalesce(round(avg(pollution)),0) FROM habitat_conditions WHERE settlement=?
            AND pollution_known=1 AND year=CAST((SELECT value FROM meta WHERE key='year') AS INTEGER)'''),
    'wildlife-migrations': Metric('number of logged wild spirit-beast habitat relocations this year',
                                  '''SELECT count(*) FROM habitat_migrations WHERE year=
            CAST((SELECT value FROM meta WHERE key='year') AS INTEGER)''', False),
    'site-wildlife-migrations-out': Metric('wild spirit-beast migrations away from a settlement this year',
                                           '''SELECT count(*) FROM habitat_migrations WHERE year=
            CAST((SELECT value FROM meta WHERE key='year') AS INTEGER) AND source=?'''),
    'site-wildlife-migrations-in': Metric('wild spirit-beast migrations into a settlement this year',
                                          '''SELECT count(*) FROM habitat_migrations WHERE year=
            CAST((SELECT value FROM meta WHERE key='year') AS INTEGER) AND destination=?'''),
    'beast-material-stock': Metric('naturally shed beast material currently in stock worldwide',
                                   'SELECT coalesce(sum(stock),0) FROM beast_materials', False),
    'site-beast-material-stock': Metric('naturally shed beast material currently in stock at a settlement',
                                        'SELECT coalesce(sum(stock),0) FROM beast_materials WHERE settlement=?'),
    'beast-material-infusions': Metric('recorded beast materials infused into artifacts worldwide',
                                       "SELECT coalesce(sum(units),0) FROM beast_material_movements WHERE action IN ('infused','legacy_infusion')", False),
    'site-beast-material-infusions': Metric('recorded beast materials infused at a settlement',
                                            "SELECT coalesce(sum(units),0) FROM beast_material_movements WHERE settlement=? AND action IN ('infused','legacy_infusion')"),
    'beast-material-overflow': Metric('naturally shed beast material lost to full local storage this year',
                                      '''SELECT coalesce(sum(units),0) FROM beast_material_movements WHERE action='overflow'
            AND year=CAST((SELECT value FROM meta WHERE key='year') AS INTEGER)''', False),
    'site-beast-material-overflow': Metric('beast material overflow lost at a settlement this year',
                                           '''SELECT coalesce(sum(units),0) FROM beast_material_movements WHERE settlement=?
            AND action='overflow' AND year=CAST((SELECT value FROM meta WHERE key='year') AS INTEGER)'''),
    'learning-access-records': Metric('dated learner access evidence across lectures, archives, vaults and discipleships',
                                      '''SELECT (SELECT count(*) FROM lecture_access_evidence)+
            (SELECT count(*) FROM archive_access_evidence)+
            (SELECT count(*) FROM sect_vault_access_evidence)+
            (SELECT count(*) FROM discipleship_access_evidence)''', False),
    'foundation-integrity': Metric('personal foundation integrity',
                                   'SELECT integrity FROM foundation_structures WHERE person=?'),
    'foundation-defects': Metric('personal hidden structural defects',
                                 'SELECT defects FROM foundation_structures WHERE person=?'),
    'consolidated': Metric('person has established the current structure',
                           "SELECT phase='established' FROM foundation_structures WHERE person=?"),
    'heart-severity': Metric('strongest unresolved personal heart trial',
                             """SELECT coalesce((SELECT max(severity) FROM heart_trials
            WHERE person=p.id AND ended IS NULL),0) FROM people p WHERE p.id=?"""),
    'reserved-qi': Metric('personal qi committed to work',
                          """SELECT coalesce((SELECT sum(quantity) FROM channel_escrow
            WHERE person=p.id AND released IS NULL),0) FROM people p WHERE p.id=?"""),
    'codified-arts': Metric('composite arts codified by a person',
                            """SELECT (SELECT count(codified) FROM composite_research
            WHERE researcher=p.id) FROM people p WHERE p.id=?"""),
    'population': Metric('world living population',
                         'SELECT population FROM yearly ORDER BY year DESC LIMIT 1', False),
    'cultivators': Metric('world cultivators',
                          'SELECT cultivators FROM yearly ORDER BY year DESC LIMIT 1', False),
    'town-population': Metric('settlement population',
                              'SELECT population FROM settlements WHERE id=?'),
    'shortage': Metric('settlement food shortage',
                       'SELECT shortage FROM settlements WHERE id=?'),
    'treasury': Metric('settlement treasury',
                       'SELECT treasury FROM settlement_economy WHERE settlement=?'),
    'realm': Metric('person cultivation realm',
                    'SELECT realm FROM people WHERE id=?'),
    'progress': Metric('person cultivation progress',
                       'SELECT progress FROM people WHERE id=?'),
    'alive': Metric('person is alive (1 or 0)',
                    'SELECT death IS NULL FROM people WHERE id=?'),
    'artifact-durability': Metric('artifact durability',
                                  'SELECT durability FROM artifacts WHERE id=?'),
    'technique-lost': Metric('technique is lost (1 or 0)',
                             'SELECT lost_year IS NOT NULL FROM techniques WHERE id=?'),
    'towns': Metric('number of settlements',
                    'SELECT count(*) FROM settlements', False),
    'active-pacts': Metric('number of active cooperation pacts',
                           'SELECT count(*) FROM regional_relations WHERE pact_since IS NOT NULL', False),
    'active-illnesses': Metric('people with unresolved illness episodes worldwide',
                               'SELECT count(*) FROM illness_episodes WHERE resolved IS NULL', False),
    'tonics-in-stock': Metric('unused alchemy doses worldwide',
                              'SELECT coalesce(sum(remaining),0) FROM alchemy_batches', False),
    'talismans-in-stock': Metric('unused talismans worldwide',
                                 'SELECT coalesce(sum(remaining),0) FROM talisman_batches', False),
    'expired-tonics': Metric('alchemy doses recorded as expired worldwide',
                             'SELECT coalesce(sum(quantity),0) FROM alchemy_batch_losses', False),
    'expired-talismans': Metric('talismans recorded as expired worldwide',
                                'SELECT coalesce(sum(quantity),0) FROM talisman_batch_losses', False),
    'expiring-tonics': Metric('unused alchemy doses that expire within the next world year',
                              '''SELECT coalesce(sum(remaining),0) FROM alchemy_batches
            WHERE remaining>0 AND expires BETWEEN
            CAST((SELECT value FROM meta WHERE key='year') AS INTEGER) AND
            CAST((SELECT value FROM meta WHERE key='year') AS INTEGER)+1''', False),
    'expiring-talismans': Metric('unused talismans that expire within the next world year',
                                 '''SELECT coalesce(sum(remaining),0) FROM talisman_batches
            WHERE remaining>0 AND expires BETWEEN
            CAST((SELECT value FROM meta WHERE key='year') AS INTEGER) AND
            CAST((SELECT value FROM meta WHERE key='year') AS INTEGER)+1''', False),
    'site-herbs': Metric('available medicinal herb units at a settlement',
                         'SELECT coalesce(sum(wild+stock),0) FROM herb_patches WHERE settlement=?'),
    'site-alchemy': Metric('unused alchemy doses held by a sect at a settlement',
                           '''SELECT coalesce(sum(b.remaining),0) FROM alchemy_batches b
            JOIN organizations o ON o.id=b.sect WHERE o.home=?'''),
    'site-illnesses': Metric('people with unresolved illness in a settlement',
                             '''SELECT count(*) FROM illness_episodes i JOIN people p ON p.id=i.person
            WHERE p.home=? AND i.resolved IS NULL'''),
    'site-commitments': Metric('active time reservations held by residents of a settlement',
                               '''SELECT count(*) FROM practice_reservations r JOIN people p ON p.id=r.person
            WHERE p.home=? AND r.released IS NULL'''),
    'active-disasters': Metric('unresolved regional disasters worldwide',
                               'SELECT count(*) FROM disasters WHERE resolved IS NULL', False),
    'site-disasters': Metric('unresolved disasters affecting a settlement',
                             'SELECT count(*) FROM disasters WHERE settlement=? AND resolved IS NULL'),
    'site-craft-stock': Metric('total recorded finished craft units at a settlement',
                               'SELECT coalesce(sum(units),0) FROM craft_stock WHERE settlement=?'),
    'pending-workshop-supply': Metric('open workshop material requisitions worldwide',
                                      'SELECT count(*) FROM workshop_requisitions WHERE closed IS NULL', False),
    'site-workshop-supply': Metric('open workshop material requisitions at a settlement',
                                   '''SELECT count(*) FROM workshop_requisitions q JOIN artisan_shops a ON a.id=q.workshop
            WHERE a.settlement=? AND q.closed IS NULL'''),
    'held-residue-units': Metric('trial residue units under active institutional custody',
                                 'SELECT coalesce(sum(remaining),0) FROM trial_residue_custody WHERE released IS NULL', False),
    'organization-residue-units': Metric('trial residue units held by an organization',
                                         'SELECT coalesce(sum(remaining),0) FROM trial_residue_custody WHERE organization=? AND released IS NULL'),
    'site-held-residue-units': Metric('trial residue units under active custody at a settlement',
                                      '''SELECT coalesce(sum(c.remaining),0) FROM trial_residue_custody c
            JOIN terrain_imprints i ON i.attempt=c.attempt
            WHERE i.site=? AND c.released IS NULL'''),
    'unopened-ruins': Metric('discovered ruins with unexhausted recoverable sites worldwide',
                             'SELECT count(*) FROM ruins WHERE exhausted IS NULL', False),
    'site-unopened-ruins': Metric('discovered ruins with unexhausted recoverable sites near a settlement',
                                  'SELECT count(*) FROM ruins WHERE settlement=? AND exhausted IS NULL'),
    'available-spirit-sites': Metric('discovered spirit sites ready for an expedition worldwide',
                                     '''SELECT count(*) FROM spirit_sites s WHERE s.cooldown_until<=
            CAST((SELECT value FROM meta WHERE key='year') AS INTEGER)
            AND NOT EXISTS(SELECT 1 FROM expeditions e WHERE e.site=s.id AND e.ended IS NULL)''', False),
    'site-spirit-sites': Metric('discovered spirit sites ready for an expedition near a settlement',
                                '''SELECT count(*) FROM spirit_sites s WHERE s.home=? AND s.cooldown_until<=
            CAST((SELECT value FROM meta WHERE key='year') AS INTEGER)
            AND NOT EXISTS(SELECT 1 FROM expeditions e WHERE e.site=s.id AND e.ended IS NULL)'''),
    'discovery-notices': Metric('unexpired local ruin and spirit-site discovery notices worldwide',
                                '''SELECT count(*) FROM news_notices WHERE subject='discovery' AND expires>=
            CAST((SELECT value FROM meta WHERE key='year') AS INTEGER)''', False),
    'discovery-couriers': Metric('undelivered couriers carrying ruin discovery notices',
                                 '''SELECT count(*) FROM news_couriers c JOIN news_notices n ON n.id=c.notice
            WHERE n.subject='discovery' AND c.arrived IS NULL''', False),
    'couriers-in-transit': Metric('undelivered public-news couriers worldwide',
                                  'SELECT count(*) FROM news_couriers WHERE arrived IS NULL', False),
    'site-couriers-in-transit': Metric('undelivered public-news couriers sent from a settlement',
                                       'SELECT count(*) FROM news_couriers WHERE sender=? AND arrived IS NULL'),
    'lost-knowledge-notices': Metric('unexpired local notices for techniques with no living holder or accessible source',
                                     '''SELECT count(*) FROM news_notices WHERE subject='lost knowledge' AND expires>=
            CAST((SELECT value FROM meta WHERE key='year') AS INTEGER)''', False),
    'local-loss-notices': Metric('unexpired courier notices for recorded local infrastructure failures',
                                 '''SELECT count(*) FROM news_notices n JOIN events e ON e.id=n.event
            WHERE e.kind IN ('formation_failed','civil_defense_failed','civic_facility_closed') AND n.expires>=
                CAST((SELECT value FROM meta WHERE key='year') AS INTEGER)''', False),
    'site-discovery-notices': Metric('unexpired ruin and spirit-site discovery notices from a settlement',
                                     '''SELECT count(*) FROM news_notices WHERE origin=? AND subject='discovery'
            AND expires>=CAST((SELECT value FROM meta WHERE key='year') AS INTEGER)'''),
    'site-lost-knowledge-notices': Metric('unexpired local lost-technique notices from a settlement',
                                          '''SELECT count(*) FROM news_notices WHERE origin=? AND subject='lost knowledge'
            AND expires>=CAST((SELECT value FROM meta WHERE key='year') AS INTEGER)'''),
    'site-local-loss-notices': Metric('unexpired infrastructure failure notices from a settlement',
                                      '''SELECT count(*) FROM news_notices n JOIN events e ON e.id=n.event
            WHERE n.origin=? AND e.kind IN ('formation_failed','civil_defense_failed','civic_facility_closed')
              AND n.expires>=CAST((SELECT value FROM meta WHERE key='year') AS INTEGER)'''),
    'forecast-error': Metric('mean absolute local climate forecast error worldwide',
                             'SELECT coalesce(round(avg(error)),0) FROM sky_forecasts WHERE resolved IS NOT NULL', False),
    'forecast-samples': Metric('resolved local climate forecasts worldwide',
                               'SELECT count(*) FROM sky_forecasts WHERE resolved IS NOT NULL', False),
    'site-forecast-error': Metric('latest resolved local climate forecast error at a settlement (-1 if none)',
                                  '''SELECT coalesce((SELECT error FROM sky_forecasts WHERE settlement=? AND resolved IS NOT NULL
            ORDER BY target_year DESC LIMIT 1),-1)'''),
    'site-forecast-samples': Metric('resolved local climate forecasts at a settlement',
                                    'SELECT count(*) FROM sky_forecasts WHERE settlement=? AND resolved IS NOT NULL'),
}


def metric_value(db, name, subject):
    """Metric value.

    Parameters: db, name, subject.
    """
    descriptor = METRICS[name]
    row = db.execute(descriptor.sql, (subject,) if descriptor.subject else ()).fetchone()
    if row is None:
        raise ValueError(f'Unknown subject #{subject} for {descriptor.description}.')
    return row[0]


def create(world, args):
    """Create.

    Parameters: world, args.
    """
    if not args or args[0] not in METRICS:
        raise ValueError('Use watch metrics to list available measures.')
    name = args[0]
    descriptor = METRICS[name]
    expected = 4 if descriptor.subject else 3
    if len(args) != expected or args[-2] not in COMPARATORS:
        raise ValueError('Use watch add METRIC [ID] COMPARISON THRESHOLD.')
    subject = int(args[1]) if descriptor.subject else 0
    comparator = args[-2]
    threshold = int(args[-1])
    with world.db:
        world.db.execute('BEGIN IMMEDIATE')
        year = world.year
        value = metric_value(world.db, name, subject)
        matched = COMPARATORS[comparator](value, threshold)
        existing = world.db.execute('''SELECT id FROM observer_watches
            WHERE metric=? AND subject=? AND comparator=? AND threshold=? AND disabled IS NULL
            ORDER BY id LIMIT 1''', (name, subject, comparator, threshold)).fetchone()
        if existing:
            print(f'Watch #{existing[0]} already exists.')
            return
        row = world.db.execute('''INSERT INTO observer_watches(metric,subject,comparator,threshold,created,last_value,matched)
            VALUES(?,?,?,?,?,?,?) ON CONFLICT(metric,subject,comparator,threshold,created) DO UPDATE
            SET disabled=NULL,last_value=excluded.last_value,matched=excluded.matched RETURNING id''',
                               (name, subject, comparator, threshold, year, value, matched)).fetchone()
        if matched:
            world.db.execute('INSERT OR IGNORE INTO watch_signals(watch,year,value) VALUES(?,?,?)',
                             (row[0], year, value))
        print(f'Watch #{row[0]} | current value {value:,}' +
              (' | already matches' if matched else ''))


def evaluate(db, year):
    """Evaluate.

    Parameters: db, year.
    """
    watches = db.execute('''SELECT
        id,
        metric,
        subject,
        comparator,
        threshold,
        matched,
        last_value
    FROM observer_watches WHERE disabled IS NULL ORDER BY id''').fetchall()
    values = {}
    for wid, name, subject, comparator, limit, previous, old_value in watches:
        key = (name, subject)
        if key not in values:
            values[key] = metric_value(db, *key)
        current = values[key]
        matched = COMPARATORS[comparator](current, limit)
        if current != old_value or matched != previous:
            db.execute('UPDATE observer_watches SET matched=?,last_value=? WHERE id=?',
                       (matched, current, wid))
        if matched and not previous:
            db.execute('INSERT INTO watch_signals(watch,year,value) VALUES(?,?,?)',
                       (wid, year, current))


def describe(db):
    """Describe.

    Parameters: db.
    """
    for wid, name, subject, comparator, limit, value, matched, disabled in db.execute('''SELECT
        id,
        metric,
        subject,
        comparator,
        threshold,
        last_value,
        matched,
        disabled
    FROM observer_watches
        ORDER BY disabled IS NOT NULL,id'''):
        label = f'{name} #{subject}' if subject else name
        status = 'disabled' if disabled is not None else ('matched' if matched else 'waiting')
        print(f'#{wid} {label} {comparator} {limit:,} | current {value:,} | {status}')


def print_signals(db, page=1, year=None):
    """Print signals.

    Parameters: db, page, year.
    """
    if page < 1 or page > 1000000:
        raise ValueError('Invalid page')
    rows = db.execute('''SELECT
        s.year,
        w.id,
        w.metric,
        w.subject,
        w.comparator,
        w.threshold,
        s.value
    FROM watch_signals s JOIN observer_watches w ON w.id=s.watch
        WHERE (? IS NULL OR s.year=?) ORDER BY s.year DESC,s.id DESC LIMIT 31 OFFSET ?''',
                      (year, year, (page - 1) * 30)).fetchall()
    if not rows:
        print('No watch signals on this page.')
    for signal_year, wid, metric, subject, comparator, threshold, value in rows[:30]:
        label = f'{metric} #{subject}' if subject else metric
        print(f'Year {signal_year} | watch #{wid} {label} {comparator} {threshold:,} | value {value:,}')
    if len(rows) > 30:
        print(f'More watch signals on page {page+1}.')


def command(world, args):
    """Command.

    Parameters: world, args.
    """
    if not args:
        describe(world.db)
        return
    action = args[0]
    if action == 'metrics':
        for name, metric in METRICS.items():
            print(f'{name}{" ID" if metric.subject else ""} | {metric.description}')
    elif action == 'signals':
        if len(args) > 3:
            raise ValueError('Use watch signals [PAGE] [YEAR].')
        page = int(args[1]) if len(args) > 1 else 1
        year = int(args[2]) if len(args) > 2 else None
        print_signals(world.db, page, year)
    elif action == 'add':
        create(world, args[1:])
    elif action == 'disable' and len(args) == 2:
        with world.db:
            updated = world.db.execute('UPDATE observer_watches SET disabled=? WHERE id=? AND disabled IS NULL',
                                       (world.year, int(args[1]))).rowcount
        print('Watch disabled.' if updated else 'No active watch with that ID.')
    else:
        raise ValueError(
            'Use watch, watch metrics, watch signals [PAGE] [YEAR], watch add or watch disable ID.')


def advance_until(world, watch_id, max_years):
    """Advance until.

    Parameters: world, watch_id, max_years.
    """
    if not 1 <= max_years <= 100000:
        raise ValueError('Use a year limit between 1 and 100000.')
    row = world.db.execute(
        'SELECT matched,disabled FROM observer_watches WHERE id=?', (watch_id,)).fetchone()
    if row is None or row[1] is not None:
        raise ValueError('Unknown or disabled watch.')
    if row[0]:
        print(f'Watch #{watch_id} already matches in year {world.year:,}.')
        return
    for _ in range(max_years):
        world.step()
        status = world.db.execute(
            'SELECT matched,disabled FROM observer_watches WHERE id=?', (watch_id,)).fetchone()
        if status[0]:
            print(f'Watch #{watch_id} matched in year {world.year:,}.')
            return
        if status[1] is not None:
            print(f'Watch #{watch_id} was disabled in year {world.year:,}.')
            return
    print(f'Year limit reached in year {world.year:,}. Watch #{watch_id} is still waiting.')
