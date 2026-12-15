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

COMPARATORS={'>':gt,'>=':ge,'=':eq,'!=':ne,'<=':le,'<':lt}


@dataclass(frozen=True)
class Metric:
    description: str
    sql: str
    subject: bool = True


METRICS={
    'held-work-materials': Metric('units of workshop stock held for scheduled work worldwide',
        'SELECT coalesce(sum(quantity),0) FROM work_material_holds WHERE settled_tick IS NULL',False),
    'site-held-work-materials': Metric('units of workshop stock held for scheduled work in a settlement',
        '''SELECT coalesce(sum(h.quantity),0) FROM settlements s LEFT JOIN work_material_holds h
            ON h.settlement=s.id AND h.settled_tick IS NULL WHERE s.id=?'''),
    'object-work-interruptions': Metric('work orders interrupted by an ordinary object change worldwide',
        "SELECT count(*) FROM object_work_notices WHERE result='work interrupted'",False),
    'archived-event-count': Metric('distinct event IDs registered in history archives worldwide',
        'SELECT count(DISTINCT event) FROM history_archive_members',False),
    'craft-lessons-completed': Metric('completed ordinary craft lessons worldwide',
        "SELECT count(*) FROM craft_lessons WHERE outcome='learned'",False),
    'person-craft-lessons': Metric('completed ordinary craft lessons for a person',
        """SELECT count(*) FROM craft_lessons l JOIN people p ON p.id=l.student
            WHERE p.id=? AND l.outcome='learned'"""),
    'family-gatherings': Metric('recorded local family reunions worldwide',
        'SELECT count(*) FROM family_gatherings',False),
    'site-facility-closures': Metric('recorded civic facility closures in a settlement',
        """SELECT count(*) FROM civic_facilities f JOIN settlements s ON s.id=f.settlement
            WHERE s.id=? AND f.closed IS NOT NULL"""),
    'site-service-shortfalls': Metric('recorded civic service unavailability in a settlement',
        """SELECT count(*) FROM facility_service_events e JOIN civic_facilities f ON f.id=e.facility
            JOIN settlements s ON s.id=f.settlement WHERE s.id=?"""),
    'municipal-credit-outstanding': Metric('outstanding municipal household advances worldwide',
        'SELECT coalesce(sum(balance),0) FROM household_advances WHERE closed IS NULL',False),
    'mortal-life-anchors': Metric('active mortal life anchors',
        'SELECT count(*) FROM mortal_anchors WHERE ended IS NULL',False),
    'life-chapters': Metric('recorded long-life chapters',
        'SELECT count(*) FROM life_chapters',False),
    'gift-development-records': Metric('recorded innate gift development years',
        'SELECT count(*) FROM gift_expression_years',False),
    'local-chronicles': Metric('written local historical entries',
        'SELECT count(*) FROM local_chronicles',False),
    'site-local-chronicles': Metric('written historical entries at a settlement',
        'SELECT count(*) FROM local_chronicles WHERE site=?'),
    'cosmic-tide-effects': Metric('recorded local cosmic tide effects',
        'SELECT count(*) FROM cosmic_local_effects',False),
    'archive-translations': Metric('recorded archive translations worldwide',
        'SELECT count(*) FROM archive_translations',False),
    'person-translated-readings': Metric('recorded translated readings by a person',
        'SELECT count(*) FROM translation_readings WHERE person=?'),
    'imprint-intensity': Metric('total remaining trace intensity at a settlement',
        """SELECT coalesce((SELECT sum(intensity) FROM terrain_imprints
            WHERE site=s.id AND faded IS NULL),0) FROM settlements s WHERE s.id=?"""),
    'qi-debt': Metric('outstanding personal borrowed qi',
        """SELECT coalesce((SELECT sum(principal-repaid) FROM spiritual_obligations
            WHERE beneficiary=p.id AND status='open'),0) FROM people p WHERE p.id=?"""),
    'failed-events': Metric('unresolved scheduler failures',
        "SELECT count(*) FROM scheduled_events WHERE state='failed'",False),
    'active-work': Metric('active work orders worldwide',
        "SELECT count(*) FROM work_orders WHERE status='active'",False),
    'open-research': Metric('open research projects worldwide',
        "SELECT count(*) FROM research_projects WHERE state='open'",False),
    'active-research-teams': Metric('institution-backed research teams worldwide',
        'SELECT count(*) FROM research_partnerships WHERE ended IS NULL',False),
    'research-coins-spent': Metric('public coins spent on institution-backed research seasons',
        "SELECT coalesce(sum(amount),0) FROM research_season_costs WHERE outcome='funded'",False),
    'research-unfunded-seasons': Metric('institution-backed research seasons denied for lack of public funds',
        "SELECT count(*) FROM research_season_costs WHERE outcome='unfunded'",False),
    'site-research-coins-spent': Metric('public coins spent on institution-backed research at a settlement',
        "SELECT coalesce(sum(amount),0) FROM research_season_costs WHERE site=? AND outcome='funded'"),
    'active-reservations': Metric('active time reservations worldwide',
        'SELECT count(*) FROM practice_reservations WHERE released IS NULL',False),
    'technique-practice-records': Metric('recorded yearly cultivator technique choices',
        'SELECT count(*) FROM technique_practice_years',False),
    'technique-practice-strain': Metric('foundation strain added by practiced technique forms this year',
        '''SELECT coalesce(sum(foundation_strain),0) FROM technique_practice_years
            WHERE year=CAST((SELECT value FROM meta WHERE key='year') AS INTEGER)''',False),
    'public-care-dependents': Metric('children currently receiving public care in a settlement',
        "SELECT count(*) FROM care_placements WHERE settlement=? AND guardian IS NULL AND ended IS NULL"),
    'artisan-outputs': Metric('recorded artisan workshop orders by a person',
        'SELECT count(*) FROM workshop_orders WHERE operator=?'),
    'compiled-process-designs': Metric('process designs accepted by the recipe compiler this year',
        '''SELECT count(*) FROM process_compile_checks c
            WHERE c.year=CAST((SELECT value FROM meta WHERE key='year') AS INTEGER)
              AND c.status='ready' ''',False),
    'rejected-process-designs': Metric('process designs rejected by the recipe compiler this year',
        '''SELECT count(*) FROM process_compile_checks c
            WHERE c.year=CAST((SELECT value FROM meta WHERE key='year') AS INTEGER)
              AND c.status='rejected' ''',False),
    'held-production-equipment': Metric('reusable tool units currently held by active production orders',
        'SELECT coalesce(sum(units),0) FROM process_equipment_holds WHERE released_year IS NULL',False),
    'site-held-production-equipment': Metric('reusable tool units held by active production at a settlement',
        'SELECT coalesce(sum(units),0) FROM process_equipment_holds WHERE site=? AND released_year IS NULL'),
    'research-evidence': Metric('research evidence records for a project',
        'SELECT count(*) FROM research_evidence WHERE project=?'),
    'craft-experiment-evidence': Metric('recorded batch and use observations in craft experiments worldwide',
        'SELECT count(*) FROM research_experiment_sources',False),
    'alchemy-experiments': Metric('alchemy experiment projects, including closed histories',
        '''SELECT count(*) FROM research_experiments e JOIN research_experiment_projects x
            ON x.experiment=e.id WHERE e.discipline='alchemy' ''',False),
    'talisman-experiments': Metric('talisman experiment projects, including closed histories',
        '''SELECT count(*) FROM research_experiments e JOIN research_experiment_projects x
            ON x.experiment=e.id WHERE e.discipline='talisman' ''',False),
    'clinical-studies': Metric('descriptive clinical outcome studies worldwide',
        'SELECT count(*) FROM clinical_studies',False),
    'clinical-case-evidence': Metric('treated illness outcomes recorded in clinical studies worldwide',
        'SELECT count(*) FROM clinical_study_cases',False),
    'site-clinical-studies': Metric('descriptive clinical outcome studies at a settlement',
        'SELECT count(*) FROM clinical_studies WHERE site=?'),
    'site-clinical-cases': Metric('treated illness outcomes recorded in clinical studies at a settlement',
        '''SELECT count(*) FROM clinical_study_cases c JOIN clinical_studies s ON s.id=c.study
            WHERE s.site=?'''),
    'herb-ecology-studies': Metric('observational herb ecology studies worldwide',
        'SELECT count(*) FROM herb_ecology_studies',False),
    'herb-ecology-observations': Metric('annual herb ecology records worldwide',
        'SELECT count(*) FROM herb_ecology_observations',False),
    'site-herb-ecology-studies': Metric('observational herb ecology studies at a settlement',
        'SELECT count(*) FROM herb_ecology_studies WHERE site=?'),
    'site-herb-ecology-observations': Metric('annual herb ecology records at a settlement',
        '''SELECT count(*) FROM herb_ecology_observations WHERE site=?'''),
    'geomancy-siting-studies': Metric('geomantic formation siting studies worldwide',
        'SELECT count(*) FROM formation_research_studies',False),
    'geomancy-siting-observations': Metric('formation operating records reviewed against geomantic site fit',
        'SELECT count(*) FROM formation_study_observations',False),
    'site-geomancy-siting-studies': Metric('geomantic formation siting studies at a settlement',
        'SELECT count(*) FROM formation_research_studies WHERE site=?'),
    'site-geomancy-siting-observations': Metric('formation operation reviews at a settlement',
        '''SELECT count(*) FROM formation_study_observations o
            JOIN formation_research_studies s ON s.id=o.study WHERE s.site=?'''),
    'forecast-calibration-studies': Metric('institutional studies of local forecast calibration worldwide',
        'SELECT count(*) FROM forecast_research_studies',False),
    'forecast-calibration-observations': Metric('forecast and climate comparisons reviewed as research worldwide',
        'SELECT count(*) FROM forecast_study_observations',False),
    'site-forecast-calibration-studies': Metric('local forecast calibration studies at a settlement',
        'SELECT count(*) FROM forecast_research_studies WHERE site=?'),
    'site-forecast-calibration-observations': Metric('forecast calibration research records at a settlement',
        '''SELECT count(*) FROM forecast_study_observations WHERE settlement=?'''),
    'fauna-ecology-studies': Metric('longitudinal spirit-beast habitat studies worldwide',
        'SELECT count(*) FROM fauna_ecology_studies',False),
    'fauna-ecology-observations': Metric('annual spirit-beast habitat research records worldwide',
        'SELECT count(*) FROM fauna_ecology_observations',False),
    'fauna-ecology-interaction-observations': Metric('fauna research records with observed species interaction history',
        'SELECT count(*) FROM fauna_ecology_observations WHERE interactions_known=1',False),
    'fauna-ecology-unknown-interactions': Metric('legacy fauna research records without recoverable interaction or beast-growth history',
        'SELECT count(*) FROM fauna_ecology_observations WHERE interactions_known=0',False),
    'fauna-ecology-beast-advances': Metric('awakened-beast cultivation advances observed in habitat research',
        'SELECT coalesce(sum(beast_advances),0) FROM fauna_ecology_observations WHERE beast_growth_known=1',False),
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
        'SELECT count(*) FROM spirit_beasts WHERE passed IS NULL',False),
    'cultivating-spirit-beasts': Metric('living spirit beasts above their newly awakened stage',
        '''SELECT count(*) FROM spirit_beast_training g JOIN spirit_beasts b ON b.id=g.beast
            WHERE g.stage>0 AND b.passed IS NULL''',False),
    'ancient-spirit-beasts': Metric('living ancient-stage spirit beasts',
        '''SELECT count(*) FROM spirit_beast_training g JOIN spirit_beasts b ON b.id=g.beast
            WHERE g.stage=3 AND b.passed IS NULL''',False),
    'beast-cultivation-records': Metric('dated annual qi growth records for awakened beasts',
        'SELECT count(*) FROM beast_training_years',False),
    'beast-cultivation-advancements': Metric('recorded spirit-beast stage advances worldwide',
        'SELECT count(*) FROM beast_training_years WHERE stage_after>stage_before',False),
    'site-beast-cultivation-records': Metric('dated annual beast growth records at a settlement',
        'SELECT count(*) FROM beast_training_years WHERE settlement=?'),
    'beast-husbandry-records': Metric('recorded professional spirit-beast care worldwide',
        'SELECT count(*) FROM beast_care_years',False),
    'site-beast-husbandry-records': Metric('professional spirit-beast care at a settlement',
        'SELECT count(*) FROM beast_care_years WHERE settlement=?'),
    'person-beast-husbandry-records': Metric('professional care performed by a keeper',
        'SELECT count(*) FROM beast_care_years WHERE keeper=?'),
    'beast-herb-symbioses': Metric('recorded wild beast and herb dispersal relationships worldwide',
        'SELECT count(*) FROM beast_herb_symbioses',False),
    'site-beast-herb-symbioses': Metric('recorded wild beast and herb dispersal relationships at a settlement',
        'SELECT count(*) FROM beast_herb_symbioses WHERE settlement=?'),
    'symbiosis-recruits': Metric('additional beast recruits supported by prior herb dispersal worldwide',
        'SELECT coalesce(sum(recruits),0) FROM symbiosis_recruitment',False),
    'beast-discipline-practitioners': Metric('living beasts with recorded cultivation disciplines',
        '''SELECT count(*) FROM beast_disciplines d JOIN spirit_beasts b ON b.id=d.beast
            WHERE b.passed IS NULL''',False),
    'beast-discipline-records': Metric('recorded nonhuman discipline practice years',
        'SELECT count(*) FROM beast_discipline_years',False),
    'site-beast-discipline-records': Metric('recorded nonhuman discipline practice at a settlement',
        'SELECT count(*) FROM beast_discipline_years WHERE settlement=?'),
    'living-treasures': Metric('artifacts that have reached the living-treasure stage',
        'SELECT count(*) FROM artifact_growth WHERE stage=3',False),
    'site-living-treasures': Metric('living treasures owned by members resident at a settlement',
        '''SELECT count(*) FROM artifact_growth g JOIN artifacts a ON a.id=g.artifact
            JOIN people p ON p.id=a.owner WHERE g.stage=3 AND a.lost IS NULL AND p.death IS NULL AND p.home=?'''),
    'artifact-cultivation-records': Metric('dated artifact cultivation and refinement records worldwide',
        'SELECT count(*) FROM artifact_growth_history',False),
    'person-artifact-cultivation-records': Metric('dated artifact refinement actions by a cultivator',
        'SELECT count(*) FROM artifact_growth_history WHERE owner=?'),
    'site-artifact-cultivation-records': Metric('dated artifact refinement actions at a settlement',
        'SELECT count(*) FROM artifact_growth_history WHERE settlement=?'),
    'artifact-refinement-resonance': Metric('total stored refinement resonance across artifacts',
        'SELECT coalesce(sum(resonance),0) FROM artifact_growth',False),
    'site-living-spirit-beasts': Metric('living awakened spirit beasts at a settlement',
        'SELECT count(*) FROM spirit_beasts WHERE settlement=? AND passed IS NULL'),
    'wild-habitat-population': Metric('total wild spirit-beast population worldwide',
        'SELECT coalesce(sum(population),0) FROM spirit_habitats',False),
    'site-wild-habitat-population': Metric('wild spirit-beast population at a settlement',
        'SELECT coalesce(sum(population),0) FROM spirit_habitats WHERE settlement=?'),
    'habitat-disturbance': Metric('mean disturbance across recorded wild habitats worldwide',
        'SELECT coalesce(round(avg(disturbance)),0) FROM spirit_habitats',False),
    'habitat-interactions': Metric('recorded annual competition and predation effects worldwide',
        'SELECT count(*) FROM habitat_interactions',False),
    'site-habitat-interactions': Metric('recorded annual competition and predation effects at a settlement',
        'SELECT count(*) FROM habitat_interactions WHERE settlement=?'),
    'habitat-interaction-pressure': Metric('current-year recorded species interaction pressure worldwide',
        '''SELECT coalesce(sum(pressure),0) FROM habitat_interactions WHERE year=
            CAST((SELECT value FROM meta WHERE key='year') AS INTEGER)''',False),
    'site-habitat-interaction-pressure': Metric('current-year recorded species interaction pressure at a settlement',
        '''SELECT coalesce(sum(pressure),0) FROM habitat_interactions WHERE settlement=? AND year=
            CAST((SELECT value FROM meta WHERE key='year') AS INTEGER)'''),
    'site-habitat-disturbance': Metric('mean disturbance across habitats at a settlement',
        'SELECT coalesce(round(avg(disturbance)),0) FROM spirit_habitats WHERE settlement=?'),
    'habitat-pollution': Metric('mean pollution in current-year habitat condition snapshots',
        '''SELECT coalesce(round(avg(pollution)),0) FROM habitat_conditions WHERE pollution_known=1
            AND year=CAST((SELECT value FROM meta WHERE key='year') AS INTEGER)''',False),
    'site-habitat-pollution': Metric('mean current-year habitat pollution at a settlement',
        '''SELECT coalesce(round(avg(pollution)),0) FROM habitat_conditions WHERE settlement=?
            AND pollution_known=1 AND year=CAST((SELECT value FROM meta WHERE key='year') AS INTEGER)'''),
    'wildlife-migrations': Metric('number of logged wild spirit-beast habitat relocations this year',
        '''SELECT count(*) FROM habitat_migrations WHERE year=
            CAST((SELECT value FROM meta WHERE key='year') AS INTEGER)''',False),
    'site-wildlife-migrations-out': Metric('wild spirit-beast migrations away from a settlement this year',
        '''SELECT count(*) FROM habitat_migrations WHERE year=
            CAST((SELECT value FROM meta WHERE key='year') AS INTEGER) AND source=?'''),
    'site-wildlife-migrations-in': Metric('wild spirit-beast migrations into a settlement this year',
        '''SELECT count(*) FROM habitat_migrations WHERE year=
            CAST((SELECT value FROM meta WHERE key='year') AS INTEGER) AND destination=?'''),
    'beast-material-stock': Metric('naturally shed beast material currently in stock worldwide',
        'SELECT coalesce(sum(stock),0) FROM beast_materials',False),
    'site-beast-material-stock': Metric('naturally shed beast material currently in stock at a settlement',
        'SELECT coalesce(sum(stock),0) FROM beast_materials WHERE settlement=?'),
    'beast-material-infusions': Metric('recorded beast materials infused into artifacts worldwide',
        "SELECT coalesce(sum(units),0) FROM beast_material_movements WHERE action IN ('infused','legacy_infusion')",False),
    'site-beast-material-infusions': Metric('recorded beast materials infused at a settlement',
        "SELECT coalesce(sum(units),0) FROM beast_material_movements WHERE settlement=? AND action IN ('infused','legacy_infusion')"),
    'beast-material-overflow': Metric('naturally shed beast material lost to full local storage this year',
        '''SELECT coalesce(sum(units),0) FROM beast_material_movements WHERE action='overflow'
            AND year=CAST((SELECT value FROM meta WHERE key='year') AS INTEGER)''',False),
    'site-beast-material-overflow': Metric('beast material overflow lost at a settlement this year',
        '''SELECT coalesce(sum(units),0) FROM beast_material_movements WHERE settlement=?
            AND action='overflow' AND year=CAST((SELECT value FROM meta WHERE key='year') AS INTEGER)'''),
    'learning-access-records': Metric('dated learner access evidence across lectures, archives, vaults and discipleships',
        '''SELECT (SELECT count(*) FROM lecture_access_evidence)+
            (SELECT count(*) FROM archive_access_evidence)+
            (SELECT count(*) FROM sect_vault_access_evidence)+
            (SELECT count(*) FROM discipleship_access_evidence)''',False),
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
        'SELECT population FROM yearly ORDER BY year DESC LIMIT 1',False),
    'cultivators': Metric('world cultivators',
        'SELECT cultivators FROM yearly ORDER BY year DESC LIMIT 1',False),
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
        'SELECT count(*) FROM settlements',False),
    'active-pacts': Metric('number of active cooperation pacts',
        'SELECT count(*) FROM regional_relations WHERE pact_since IS NOT NULL',False),
    'active-illnesses': Metric('people with unresolved illness episodes worldwide',
        'SELECT count(*) FROM illness_episodes WHERE resolved IS NULL',False),
    'tonics-in-stock': Metric('unused alchemy doses worldwide',
        'SELECT coalesce(sum(remaining),0) FROM alchemy_batches',False),
    'talismans-in-stock': Metric('unused talismans worldwide',
        'SELECT coalesce(sum(remaining),0) FROM talisman_batches',False),
    'expired-tonics': Metric('alchemy doses recorded as expired worldwide',
        'SELECT coalesce(sum(quantity),0) FROM alchemy_batch_losses',False),
    'expired-talismans': Metric('talismans recorded as expired worldwide',
        'SELECT coalesce(sum(quantity),0) FROM talisman_batch_losses',False),
    'expiring-tonics': Metric('unused alchemy doses that expire within the next world year',
        '''SELECT coalesce(sum(remaining),0) FROM alchemy_batches
            WHERE remaining>0 AND expires BETWEEN
            CAST((SELECT value FROM meta WHERE key='year') AS INTEGER) AND
            CAST((SELECT value FROM meta WHERE key='year') AS INTEGER)+1''',False),
    'expiring-talismans': Metric('unused talismans that expire within the next world year',
        '''SELECT coalesce(sum(remaining),0) FROM talisman_batches
            WHERE remaining>0 AND expires BETWEEN
            CAST((SELECT value FROM meta WHERE key='year') AS INTEGER) AND
            CAST((SELECT value FROM meta WHERE key='year') AS INTEGER)+1''',False),
    'site-herbs': Metric('available medicinal herb units at a settlement',
        'SELECT coalesce(sum(wild+protected),0) FROM herb_patches WHERE settlement=?'),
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
        'SELECT count(*) FROM disasters WHERE resolved IS NULL',False),
    'site-disasters': Metric('unresolved disasters affecting a settlement',
        'SELECT count(*) FROM disasters WHERE settlement=? AND resolved IS NULL'),
    'site-craft-stock': Metric('total recorded finished craft units at a settlement',
        'SELECT coalesce(sum(units),0) FROM craft_stock WHERE settlement=?'),
    'pending-workshop-supply': Metric('open workshop material requisitions worldwide',
        'SELECT count(*) FROM workshop_requisitions WHERE closed IS NULL',False),
    'site-workshop-supply': Metric('open workshop material requisitions at a settlement',
        '''SELECT count(*) FROM workshop_requisitions q JOIN artisan_shops a ON a.id=q.workshop
            WHERE a.settlement=? AND q.closed IS NULL'''),
    'held-residue-units': Metric('trial residue units under active institutional custody',
        'SELECT coalesce(sum(remaining),0) FROM trial_residue_custody WHERE released IS NULL',False),
    'organization-residue-units': Metric('trial residue units held by an organization',
        'SELECT coalesce(sum(remaining),0) FROM trial_residue_custody WHERE organization=? AND released IS NULL'),
    'site-held-residue-units': Metric('trial residue units under active custody at a settlement',
        '''SELECT coalesce(sum(c.remaining),0) FROM trial_residue_custody c
            JOIN terrain_imprints i ON i.attempt=c.attempt
            WHERE i.site=? AND c.released IS NULL'''),
    'unopened-ruins': Metric('discovered ruins with unexhausted recoverable sites worldwide',
        'SELECT count(*) FROM ruins WHERE exhausted IS NULL',False),
    'site-unopened-ruins': Metric('discovered ruins with unexhausted recoverable sites near a settlement',
        'SELECT count(*) FROM ruins WHERE settlement=? AND exhausted IS NULL'),
    'available-spirit-sites': Metric('discovered spirit sites ready for an expedition worldwide',
        '''SELECT count(*) FROM spirit_sites s WHERE s.cooldown_until<=
            CAST((SELECT value FROM meta WHERE key='year') AS INTEGER)
            AND NOT EXISTS(SELECT 1 FROM expeditions e WHERE e.site=s.id AND e.ended IS NULL)''',False),
    'site-spirit-sites': Metric('discovered spirit sites ready for an expedition near a settlement',
        '''SELECT count(*) FROM spirit_sites s WHERE s.home=? AND s.cooldown_until<=
            CAST((SELECT value FROM meta WHERE key='year') AS INTEGER)
            AND NOT EXISTS(SELECT 1 FROM expeditions e WHERE e.site=s.id AND e.ended IS NULL)'''),
    'discovery-notices': Metric('unexpired local ruin and spirit-site discovery notices worldwide',
        '''SELECT count(*) FROM news_notices WHERE subject='discovery' AND expires>=
            CAST((SELECT value FROM meta WHERE key='year') AS INTEGER)''',False),
    'discovery-couriers': Metric('undelivered couriers carrying ruin discovery notices',
        '''SELECT count(*) FROM news_couriers c JOIN news_notices n ON n.id=c.notice
            WHERE n.subject='discovery' AND c.arrived IS NULL''',False),
    'couriers-in-transit': Metric('undelivered public-news couriers worldwide',
        'SELECT count(*) FROM news_couriers WHERE arrived IS NULL',False),
    'site-couriers-in-transit': Metric('undelivered public-news couriers sent from a settlement',
        'SELECT count(*) FROM news_couriers WHERE sender=? AND arrived IS NULL'),
    'lost-knowledge-notices': Metric('unexpired local notices for techniques with no living holder or accessible source',
        '''SELECT count(*) FROM news_notices WHERE subject='lost knowledge' AND expires>=
            CAST((SELECT value FROM meta WHERE key='year') AS INTEGER)''',False),
    'local-loss-notices': Metric('unexpired courier notices for recorded local infrastructure failures',
        '''SELECT count(*) FROM news_notices n JOIN events e ON e.id=n.event
            WHERE e.kind IN ('formation_failed','civil_defense_failed','civic_facility_closed') AND n.expires>=
                CAST((SELECT value FROM meta WHERE key='year') AS INTEGER)''',False),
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
        'SELECT coalesce(round(avg(error)),0) FROM sky_forecasts WHERE resolved IS NOT NULL',False),
    'forecast-samples': Metric('resolved local climate forecasts worldwide',
        'SELECT count(*) FROM sky_forecasts WHERE resolved IS NOT NULL',False),
    'site-forecast-error': Metric('latest resolved local climate forecast error at a settlement (-1 if none)',
        '''SELECT coalesce((SELECT error FROM sky_forecasts WHERE settlement=? AND resolved IS NOT NULL
            ORDER BY target_year DESC LIMIT 1),-1)'''),
    'site-forecast-samples': Metric('resolved local climate forecasts at a settlement',
        'SELECT count(*) FROM sky_forecasts WHERE settlement=? AND resolved IS NOT NULL'),
}


def metric_value(db, name, subject):
    descriptor=METRICS[name]
    row=db.execute(descriptor.sql,(subject,) if descriptor.subject else ()).fetchone()
    if row is None:
        raise ValueError(f'Unknown subject #{subject} for {descriptor.description}.')
    return row[0]


def create(world, args):
    if not args or args[0] not in METRICS:
        raise ValueError('Use watch metrics to list available measures.')
    name=args[0]
    descriptor=METRICS[name]
    expected=4 if descriptor.subject else 3
    if len(args)!=expected or args[-2] not in COMPARATORS:
        raise ValueError('Use watch add METRIC [ID] COMPARISON THRESHOLD.')
    subject=int(args[1]) if descriptor.subject else 0
    comparator=args[-2]
    threshold=int(args[-1])
    with world.db:
        world.db.execute('BEGIN IMMEDIATE')
        year=world.year
        value=metric_value(world.db,name,subject)
        matched=COMPARATORS[comparator](value,threshold)
        existing=world.db.execute('''SELECT id FROM observer_watches
            WHERE metric=? AND subject=? AND comparator=? AND threshold=? AND disabled IS NULL
            ORDER BY id LIMIT 1''',(name,subject,comparator,threshold)).fetchone()
        if existing:
            print(f'Watch #{existing[0]} already exists.')
            return
        row=world.db.execute('''INSERT INTO observer_watches(metric,subject,comparator,threshold,created,last_value,matched)
            VALUES(?,?,?,?,?,?,?) ON CONFLICT(metric,subject,comparator,threshold,created) DO UPDATE
            SET disabled=NULL,last_value=excluded.last_value,matched=excluded.matched RETURNING id''',
            (name,subject,comparator,threshold,year,value,matched)).fetchone()
        if matched:
            world.db.execute('INSERT OR IGNORE INTO watch_signals(watch,year,value) VALUES(?,?,?)',
                             (row[0],year,value))
        print(f'Watch #{row[0]} | current value {value:,}' + (' | already matches' if matched else ''))


def evaluate(db, year):
    watches=db.execute('''SELECT id,metric,subject,comparator,threshold,matched,last_value
        FROM observer_watches WHERE disabled IS NULL ORDER BY id''').fetchall()
    values={}
    for wid,name,subject,comparator,limit,previous,old_value in watches:
        key=(name,subject)
        if key not in values:
            values[key]=metric_value(db,*key)
        current=values[key]
        matched=COMPARATORS[comparator](current,limit)
        if current!=old_value or matched!=previous:
            db.execute('UPDATE observer_watches SET matched=?,last_value=? WHERE id=?',(matched,current,wid))
        if matched and not previous:
            db.execute('INSERT INTO watch_signals(watch,year,value) VALUES(?,?,?)',(wid,year,current))


def describe(db):
    for wid,name,subject,comparator,limit,value,matched,disabled in db.execute('''SELECT id,metric,
        subject,comparator,threshold,last_value,matched,disabled FROM observer_watches
        ORDER BY disabled IS NOT NULL,id'''):
        label=f'{name} #{subject}' if subject else name
        status='disabled' if disabled is not None else ('matched' if matched else 'waiting')
        print(f'#{wid} {label} {comparator} {limit:,} | current {value:,} | {status}')


def print_signals(db, page=1, year=None):
    if page<1 or page>1000000:
        raise ValueError('Invalid page')
    rows=db.execute('''SELECT s.year,w.id,w.metric,w.subject,w.comparator,w.threshold,s.value
        FROM watch_signals s JOIN observer_watches w ON w.id=s.watch
        WHERE (? IS NULL OR s.year=?) ORDER BY s.year DESC,s.id DESC LIMIT 31 OFFSET ?''',
        (year,year,(page-1)*30)).fetchall()
    if not rows:
        print('No watch signals on this page.')
    for signal_year,wid,metric,subject,comparator,threshold,value in rows[:30]:
        label=f'{metric} #{subject}' if subject else metric
        print(f'Year {signal_year} | watch #{wid} {label} {comparator} {threshold:,} | value {value:,}')
    if len(rows)>30:
        print(f'More watch signals on page {page+1}.')


def command(world, args):
    if not args:
        describe(world.db)
        return
    action=args[0]
    if action=='metrics':
        for name,metric in METRICS.items():
            print(f'{name}{" ID" if metric.subject else ""} | {metric.description}')
    elif action=='signals':
        if len(args)>3:
            raise ValueError('Use watch signals [PAGE] [YEAR].')
        page=int(args[1]) if len(args)>1 else 1
        year=int(args[2]) if len(args)>2 else None
        print_signals(world.db,page,year)
    elif action=='add':
        create(world,args[1:])
    elif action=='disable' and len(args)==2:
        with world.db:
            updated=world.db.execute('UPDATE observer_watches SET disabled=? WHERE id=? AND disabled IS NULL',
                                     (world.year,int(args[1]))).rowcount
        print('Watch disabled.' if updated else 'No active watch with that ID.')
    else:
        raise ValueError('Use watch, watch metrics, watch signals [PAGE] [YEAR], watch add or watch disable ID.')


def advance_until(world, watch_id, max_years):
    if not 1<=max_years<=100000:
        raise ValueError('Use a year limit between 1 and 100000.')
    row=world.db.execute('SELECT matched,disabled FROM observer_watches WHERE id=?',(watch_id,)).fetchone()
    if row is None or row[1] is not None:
        raise ValueError('Unknown or disabled watch.')
    if row[0]:
        print(f'Watch #{watch_id} already matches in year {world.year:,}.')
        return
    for _ in range(max_years):
        world.step()
        status=world.db.execute('SELECT matched,disabled FROM observer_watches WHERE id=?',(watch_id,)).fetchone()
        if status[0]:
            print(f'Watch #{watch_id} matched in year {world.year:,}.')
            return
        if status[1] is not None:
            print(f'Watch #{watch_id} was disabled in year {world.year:,}.')
            return
    print(f'Year limit reached in year {world.year:,}. Watch #{watch_id} is still waiting.')
