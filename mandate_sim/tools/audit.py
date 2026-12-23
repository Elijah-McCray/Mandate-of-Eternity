"""Read-only checks for domain invariants and SQLite integrity."""

from dataclasses import dataclass
from time import perf_counter


@dataclass(frozen=True)
class Check:
    """Check data and behavior."""
    name: str
    query: str
    summary: str
    expensive: bool = False


@dataclass(frozen=True)
class Finding:
    """Finding data and behavior."""
    name: str
    summary: str
    examples: tuple
    elapsed: float


CHECKS = (
    Check('replication evidence source', '''SELECT e.id,e.project,e.source_id
        FROM research_evidence e LEFT JOIN technique_replications r ON r.work=e.source_id
        WHERE e.source_type='technique replication' AND
          (r.work IS NULL OR r.project<>e.project OR r.practitioner<>e.person OR r.roll IS NULL)
        LIMIT 5''', 'replication evidence lacks a matching observed trial'),
    Check('replication report access', '''SELECT r.project,r.person,r.booking
        FROM replication_report_readings r JOIN replication_reports p ON p.project=r.project
        JOIN archive_bookings b ON b.id=r.booking WHERE b.folio<>p.folio OR b.person<>r.person
          OR r.year<p.published OR b.service_year IS NOT r.year OR b.state<>'fulfilled'
        LIMIT 5''', 'replication report reading lacks a fulfilled booking for the correct copy'),
    Check('manufactured input holds', '''SELECT l.id,l.reserved,coalesce(sum(h.units),0)
        FROM service_lots l LEFT JOIN service_lot_holds h ON h.lot=l.id AND h.settled_tick IS NULL
        GROUP BY l.id HAVING l.reserved<>coalesce(sum(h.units),0) LIMIT 5''',
          'reserved lot balance differs from open work holds'),
    Check('closed work material holds', '''SELECT w.id,h.material,w.status FROM work_material_holds h
        JOIN work_orders w ON w.id=h.work WHERE h.settled_tick IS NULL AND w.status<>'active' LIMIT 5''',
          'closed work still holds physical material'),
    Check('local instruction outcome', '''SELECT l.work,l.pupil,l.technique FROM local_technique_lessons l
        JOIN work_orders w ON w.id=l.work LEFT JOIN knowledge_provenance p
        ON p.person=l.pupil AND p.technique=l.technique AND p.source_person=w.actor
        WHERE l.outcome='completed' AND p.person IS NULL LIMIT 5''',
          'completed local lesson lacks the instructor citation'),
    Check('restoration funding evidence', '''SELECT p.id,p.site,p.year FROM restoration_projects p
        LEFT JOIN restoration_work w ON w.project=p.id
        WHERE NOT EXISTS(SELECT 1 FROM field_flux f WHERE f.site=p.site AND f.year=coalesce(w.field_year,p.year)
            AND f.issue='restoration project' AND f.origin=p.id AND f.restoration=p.field_relief) LIMIT 5''',
          'restoration project lacks its recorded field effect'),
    Check('archaeological evidence', '''SELECT s.id,s.ruin,s.depth,s.year FROM archaeological_studies s
        JOIN excavation_layers l ON l.ruin=s.ruin AND l.depth=s.depth
        WHERE l.excavated IS NULL OR s.year<=l.excavated LIMIT 5''',
          'archaeological study predates its source excavation'),
    Check('heirloom history', '''SELECT o.id,o.household,o.condition,h.condition FROM household_heirlooms o
        JOIN heirloom_history h ON h.object=o.id WHERE h.id=(SELECT max(x.id) FROM heirloom_history x
            WHERE x.object=o.id) AND (o.condition<>h.condition OR o.household IS NOT h.household) LIMIT 5''',
          'household object state differs from its latest provenance'),
    Check('mortal anchor state', '''SELECT a.id,a.person,a.kind,a.last_year FROM mortal_anchors a
        LEFT JOIN mortal_anchor_changes c ON c.anchor=a.id AND c.year=a.last_year
        WHERE c.anchor IS NULL OR a.strength<>c.after OR (a.ended IS NULL AND a.reason IS NOT NULL)
          OR (a.ended IS NOT NULL AND a.reason IS NULL) LIMIT 5''',
          'mortal anchor state lacks matching history'),
    Check('local chronicle provenance', '''SELECT c.id,c.site,c.event_year FROM local_chronicles c
        LEFT JOIN disasters d ON d.id=c.disaster LEFT JOIN festivals f ON f.id=c.festival
        LEFT JOIN civic_traditions t ON t.id=f.tradition LEFT JOIN memorials m ON m.person=c.memorial
        WHERE (c.disaster IS NOT NULL AND (d.settlement<>c.site OR d.began<>c.event_year))
           OR (c.festival IS NOT NULL AND (t.settlement<>c.site OR f.year<>c.event_year))
           OR (c.memorial IS NOT NULL AND (m.settlement<>c.site OR m.year<>c.event_year)) LIMIT 5''',
          'local chronicle source does not match its recorded place or date'),
    Check('cosmic tide provenance', '''SELECT e.site,e.year,e.pressure,e.restoration
        FROM cosmic_local_effects e WHERE NOT EXISTS(SELECT 1 FROM field_flux f
            WHERE f.site=e.site AND f.year=e.year AND f.issue='cosmic tide' AND f.origin=e.year
              AND f.pressure=e.pressure AND f.restoration=e.restoration) LIMIT 5''',
          'cosmic tide has no matching local field effect'),
    Check('life chapter provenance', '''SELECT c.id,c.person,c.source_event FROM life_chapters c
        JOIN events e ON e.id=c.source_event WHERE e.person<>c.person OR e.year<c.began OR e.year>c.ended
        LIMIT 5''', 'life chapter has an event outside its person or period'),
    Check('gift development continuity', '''SELECT g.person,g.reviewed,y.year FROM gift_expression g
        JOIN gift_expression_years y ON y.person=g.person WHERE y.year=g.reviewed
          AND (g.expression<>y.expression_after OR g.stability<>y.stability_after) LIMIT 5''',
          'gift state differs from the latest development record'),
    Check('gift development chronology', '''SELECT y.person,y.year,y.expression_before,y.expression_after,y.progress
        FROM gift_expression_years y JOIN gift_expression g ON g.person=y.person
        WHERE y.expression_after NOT BETWEEN y.expression_before AND 100
          OR y.stability_after NOT BETWEEN 0 AND 100 OR y.progress NOT BETWEEN 0 AND 3
          OR (y.year=g.reviewed AND (g.expression<>y.expression_after OR g.stability<>y.stability_after))
        LIMIT 5''', 'developmental gift state disagrees with its recorded history'),
    Check('clinical follow-up provenance', '''SELECT f.episode,f.year,f.protected_until FROM clinical_followups f
        JOIN illness_episodes e ON e.id=f.episode
        WHERE e.outcome<>'recovered' OR f.year<>e.resolved+1 OR f.protected_until<>e.resolved+12
          OR NOT EXISTS(SELECT 1 FROM treatments t WHERE t.episode=e.id) LIMIT 5''',
          'clinical follow-up lacks a recovered treated episode'),
    Check('spatial storage provenance', '''SELECT s.settlement,s.year,s.lot,s.capacity
        FROM depot_spatial_storage s JOIN service_lots l ON l.id=s.lot
        WHERE l.site<>s.settlement OR l.product<>'folded case'
          OR s.capacity<>max(0,s.quality-s.pollution)/2 OR NOT EXISTS(
            SELECT 1 FROM service_uses u WHERE u.lot=s.lot AND u.year=s.year
              AND u.purpose='spatial storage' AND u.subject=s.settlement) LIMIT 5''',
          'spatial storage lacks a matching local equipment use'),
    Check('festival arts consumption', '''SELECT a.festival,a.lot,f.year,l.product FROM festival_arts a
        JOIN festivals f ON f.id=a.festival JOIN service_lots l ON l.id=a.lot
        WHERE f.success<>1 OR NOT EXISTS(SELECT 1 FROM service_uses u WHERE u.lot=a.lot
            AND u.year=f.year AND u.purpose='festival' AND u.subject=f.id) LIMIT 5''',
          'festival arts lack matching service-lot consumption'),
    Check('scripture annotation readings', '''SELECT r.annotation,r.person,r.year,r.mastery_bonus
        FROM annotation_readings r JOIN scripture_annotations a ON a.id=r.annotation
        WHERE r.year<a.year OR r.mastery_bonus<>a.clarity OR NOT EXISTS(
          SELECT 1 FROM archive_access_evidence e WHERE e.person=r.person AND e.year=r.year
            AND e.folio=a.folio) AND NOT EXISTS(SELECT 1 FROM folio_loans l WHERE l.borrower=r.person
              AND l.closed=r.year AND l.folio=a.folio AND l.learned=1)
        LIMIT 5''', 'annotation reading lacks matching archive evidence'),
    Check('calligraphic edition provenance', '''SELECT c.folio,c.source,c.year,c.edition_condition
        FROM calligraphic_editions c JOIN folios f ON f.id=c.folio JOIN folios s ON s.id=c.source
        WHERE f.parent_folio<>c.source OR f.technique<>s.technique OR f.copied<>c.year
          OR c.edition_condition<=c.source_condition LIMIT 5''',
          'calligraphic edition does not preserve or improve its source'),
    Check('archive translation evidence', '''SELECT r.translation,r.person,r.year,t.year,t.source_skill
        FROM translation_readings r JOIN archive_translations t ON t.id=r.translation
        WHERE r.year<t.year OR t.source_skill<45 OR (NOT EXISTS(
            SELECT 1 FROM archive_access_evidence a WHERE a.person=r.person AND a.year=r.year
              AND a.folio=t.folio) AND NOT EXISTS(SELECT 1 FROM folio_loans l WHERE l.borrower=r.person
              AND l.closed=r.year AND l.folio=t.folio AND l.learned=1))
        LIMIT 5''', 'translated reading lacks a valid archive access record'),
    Check('construct component history', '''SELECT h.machine,h.year,h.component,h.before,h.after,h.fittings,h.result
        FROM construct_component_years h JOIN civic_constructs c ON c.id=h.machine
        WHERE h.year<=c.installed OR (c.retired IS NOT NULL AND h.year>=c.retired)
          OR h.fittings NOT IN (0,1) OR (h.fittings=1 AND h.before>=55)
          OR (h.fittings=0 AND h.result LIKE 'serviced%') LIMIT 5''',
          'construct component service has inconsistent dates or material use'),
    Check('construct component state', '''SELECT c.machine,c.component,c.integrity,h.after
        FROM construct_components c JOIN construct_component_years h
          ON h.machine=c.machine AND h.component=c.component
        WHERE h.year=(SELECT max(x.year) FROM construct_component_years x
            WHERE x.machine=c.machine AND x.component=c.component) AND c.integrity<>h.after LIMIT 5''',
          'construct component integrity differs from the latest recorded service'),
    Check('specialist dispersal', '''SELECT x.settlement,x.species,x.year,x.beast,x.bonus
        FROM symbiosis_discipline_bonus x JOIN beast_herb_symbioses s
          ON s.settlement=x.settlement AND s.species=x.species AND s.herb=x.herb AND s.year=x.year
        JOIN spirit_beasts b ON b.id=x.beast JOIN beast_disciplines d ON d.beast=x.beast
        WHERE b.species<>x.species OR d.discipline NOT IN ('seed steward','water steward')
          OR x.bonus>min(2,x.skill/40) OR x.bonus>s.herb_bonus LIMIT 5''',
          'specialist dispersal lacks matching beast discipline or growth evidence'),
    Check('nonhuman pathfinding guidance', '''SELECT g.expedition,g.beast,g.skill,g.bonus
        FROM beast_discipline_guidance g JOIN beast_disciplines d ON d.beast=g.beast
        JOIN expedition_beast_guides e ON e.expedition=g.expedition
        WHERE d.discipline<>'sky pathfinder' OR e.beast<>g.beast OR g.bonus<>min(3,g.skill/30)
          OR e.bonus<g.bonus+2 LIMIT 5''', 'expedition guidance has inconsistent beast discipline evidence'),
    Check('nonhuman discipline history', '''SELECT h.beast,h.year,h.discipline,h.skill_after,d.skill
        FROM beast_discipline_years h JOIN beast_disciplines d ON d.beast=h.beast
        LEFT JOIN beast_training_years t ON t.beast=h.beast AND t.year=h.year
        WHERE t.id IS NULL OR t.stage_after<>h.stage OR d.discipline<>h.discipline
          OR h.skill_after<>min(100,h.skill_before+max(1,1+h.aptitude/25-h.skill_before/30))
          OR h.vitality_restored<>CASE WHEN h.aptitude>=55 AND h.skill_after>=20 THEN h.stage ELSE 0 END
          OR (h.year=d.last_year AND h.skill_after<>d.skill) LIMIT 5''',
          'nonhuman discipline practice differs from cultivation stages or recorded skill'),
    Check('professional beast care', '''SELECT h.id,h.beast,h.keeper,h.year FROM beast_care_years h
        JOIN spirit_beasts b ON b.id=h.beast JOIN people p ON p.id=h.keeper
        WHERE h.year<b.awakened OR (b.passed IS NOT NULL AND h.year>=b.passed)
          OR (p.death IS NOT NULL AND h.year>p.death)
          OR h.basic_care<>1+h.skill/25 OR (h.treatment>0 AND h.vitality_before>=65)
          OR NOT EXISTS(SELECT 1 FROM vocational_experience v WHERE v.person=h.keeper
              AND v.trade='beast keeper' AND v.year=h.year AND v.activity='spirit beast care')
        LIMIT 5''', 'professional care has invalid dates, treatment or keeper experience'),
    Check('beast herb symbiosis', '''SELECT s.settlement,s.species,s.herb,s.year FROM beast_herb_symbioses s
        LEFT JOIN habitat_years h ON h.settlement=s.settlement AND h.species=s.species AND h.year=s.year
        WHERE h.settlement IS NULL OR s.herb_bonus>5 OR s.beast_population<5
          OR NOT ((s.species='Jade Stag' AND s.herb='silverleaf')
               OR (s.species IN ('Cloud Crane','Amber Carp') AND s.herb='red reed')
               OR (s.species='Glass Lynx' AND s.herb='cloud moss')) LIMIT 5''',
          'dispersal lacks a habitat record or has an invalid species pairing'),
    Check('symbiosis recruitment', '''SELECT r.settlement,r.species,r.year,r.recruits,s.herb_bonus,h.recruits
        FROM symbiosis_recruitment r JOIN beast_herb_symbioses s ON s.settlement=r.settlement
            AND s.species=r.species AND s.herb=r.herb AND s.year=r.source_year
        LEFT JOIN habitat_years h ON h.settlement=r.settlement AND h.species=r.species AND h.year=r.year
        WHERE r.recruits>s.herb_bonus OR h.settlement IS NULL OR r.recruits>h.recruits LIMIT 5''',
          'mutualistic recruitment exceeds the prior dispersal benefit or annual recruitment'),
    Check('resettlement payments', '''SELECT a.placement,a.paid,coalesce(sum(p.funds),0)
        FROM resettlement_awards a LEFT JOIN resettlement_payments p ON p.placement=a.placement
        GROUP BY a.placement HAVING a.paid<>coalesce(sum(p.funds),0) LIMIT 5''',
          'resettlement awards differ from their payment records'),
    Check('relocation provision custody', '''SELECT p.plan,p.packed,p.used,p.released
        FROM relocation_provisions p JOIN relocation_plans r ON r.id=p.plan
        LEFT JOIN relocation_provision_entries e ON e.plan=p.plan GROUP BY p.plan
        HAVING p.packed<>coalesce(sum(e.quantity) FILTER (WHERE e.action='packed'),0)
            OR p.used<>coalesce(sum(e.quantity) FILTER (WHERE e.action='used'),0)
            OR p.released<>coalesce(sum(e.quantity) FILTER (WHERE e.action='released'),0)
            OR p.settled IS NOT r.closed LIMIT 5''',
          'relocation food commitments differ from provision movements or plan closure'),
    Check('grain contract spoilage', '''SELECT c.id,c.spoiled,coalesce(sum(d.spoiled),0)
        FROM grain_contracts c LEFT JOIN grain_contract_delays d ON d.contract=c.id
        GROUP BY c.id HAVING c.spoiled<>coalesce(sum(d.spoiled),0) LIMIT 5''',
          'grain contract spoilage differs from its delay records'),
    Check('latest census', '''SELECT year,population,actual FROM (
        SELECT year,population,(SELECT count(*) FROM people WHERE death IS NULL) AS actual
        FROM yearly ORDER BY year DESC LIMIT 1
    ) WHERE population<>actual LIMIT 5''', 'latest world census differs from live records'),
    Check('population history', '''SELECT y.year,y.population,p.population+y.births-y.deaths AS expected
        FROM yearly y JOIN yearly p ON p.year=y.year-1
        WHERE y.population<>p.population+y.births-y.deaths LIMIT 5''', 'annual births and deaths do not reconcile'),
    Check('settlement census', '''WITH residents AS (
        SELECT home,count(*) AS alive FROM people WHERE death IS NULL GROUP BY home
    ) SELECT s.id,s.population,coalesce(r.alive,0) FROM settlements s LEFT JOIN residents r ON r.home=s.id
        WHERE s.population<>coalesce(r.alive,0) LIMIT 5''', 'settlement totals differ from resident assignments'),
    Check('resident location', '''SELECT id FROM people WHERE death IS NULL AND home IS NULL LIMIT 5''',
          'living people have no settlement'),
    Check('household location', '''SELECT m.household,m.person,h.home,p.home
        FROM household_members m JOIN households h ON h.id=m.household JOIN people p ON p.id=m.person
        WHERE m.departed IS NULL AND (p.death IS NOT NULL OR h.dissolved IS NOT NULL OR h.home<>p.home) LIMIT 5''',
          'active household members are dead, displaced or attached to a closed household'),
    Check('household stewards', '''SELECT h.id,h.steward FROM households h
        WHERE h.dissolved IS NULL AND NOT EXISTS (
            SELECT 1 FROM household_members m WHERE m.household=h.id AND m.person=h.steward
                AND m.departed IS NULL) LIMIT 5''', 'an active household has no active steward'),
    Check('recorded kin', '''SELECT c.id,c.mother,c.father FROM people c
        LEFT JOIN people a ON a.id=c.mother LEFT JOIN people b ON b.id=c.father
        WHERE a.birth>=c.birth OR b.birth>=c.birth LIMIT 5''', 'recorded parent chronology is impossible', True),
    Check('child care', '''SELECT c.id,c.person,c.guardian FROM care_placements c
        JOIN people p ON p.id=c.person LEFT JOIN people g ON g.id=c.guardian
        WHERE c.ended IS NULL AND (p.death IS NOT NULL OR g.death IS NOT NULL OR g.home<>p.home) LIMIT 5''',
          'active placement has a deceased or absent participant'),
    Check('artifact ownership', '''SELECT a.id,a.owner,p.death FROM artifacts a LEFT JOIN people p ON p.id=a.owner
        WHERE (a.lost IS NULL AND (a.owner IS NULL OR p.death IS NOT NULL)) OR
              (a.lost IS NOT NULL AND a.owner IS NOT NULL) LIMIT 5''', 'artifact ownership conflicts with its status'),
    Check('technique status', '''SELECT t.id,t.lost_year FROM techniques t WHERE t.lost_year IS NOT NULL
        AND EXISTS (SELECT 1 FROM knowledge k JOIN people p ON p.id=k.person WHERE k.technique=t.id
            AND p.death IS NULL) LIMIT 5''', 'a technique marked lost has a living practitioner'),
    Check('active buildings', '''SELECT f.id,f.condition FROM civic_facilities f
        WHERE f.closed IS NULL AND f.condition<=0 LIMIT 5''', 'closed facilities are marked active'),
    Check('standing leaders', '''SELECT c.settlement,c.leader,p.home FROM councils c JOIN people p ON p.id=c.leader
        WHERE p.death IS NOT NULL OR p.home<>c.settlement LIMIT 5''', 'town councils are awaiting a replacement'),
    Check('ballots', '''SELECT e.id,e.electorate,count(b.voter) FROM municipal_elections e
        LEFT JOIN municipal_ballots b ON b.election=e.id GROUP BY e.id
        HAVING count(b.voter)<>e.electorate LIMIT 5''', 'representative electorates differ from stored ballots'),
    Check('election totals', '''SELECT m.election,m.person,m.votes,count(b.voter) FROM municipal_candidates m
        LEFT JOIN municipal_ballots b ON b.election=m.election AND b.candidate=m.person
        GROUP BY m.election,m.person HAVING count(b.voter)<>m.votes LIMIT 5''', 'candidate totals differ from ballots'),
    Check('water flow', '''SELECT w.settlement,w.year FROM water_years w
        WHERE w.local_runoff+w.inflow<>w.used+w.outflow LIMIT 5''', 'water flow fails local accounting'),
    Check('drainage direction', '''SELECT a.settlement,a.downstream,a.elevation,b.elevation FROM catchments a
        JOIN catchments b ON b.settlement=a.downstream WHERE b.elevation>=a.elevation LIMIT 5''',
          'water flows uphill between catchments'),
    Check('civic bond principal', '''SELECT b.id,b.principal,coalesce(sum(s.contribution),0)
        FROM civic_bonds b LEFT JOIN bond_subscriptions s ON s.bond=b.id GROUP BY b.id
        HAVING b.principal<>coalesce(sum(s.contribution),0) LIMIT 5''', 'bond principal differs from subscriptions'),
    Check('sect endowments', '''SELECT e.sect,e.balance,coalesce(sum(l.amount),0) FROM sect_endowments e
        LEFT JOIN sect_financial_entries l ON l.sect=e.sect GROUP BY e.sect
        HAVING e.balance<>coalesce(sum(l.amount),0) LIMIT 5''', 'endowment balances differ from their signed ledgers'),
    Check('civic motion ballots', '''SELECT m.id,m.supporting,m.opposed FROM civic_motions m
        LEFT JOIN motion_votes v ON v.motion=m.id GROUP BY m.id
        HAVING m.supporting<>coalesce(sum(v.weight) FILTER (WHERE v.support=1),0)
            OR m.opposed<>coalesce(sum(v.weight) FILTER (WHERE v.support=0),0) LIMIT 5''',
          'recorded civic motion scores differ from ballot weights'),
    Check('household contract deliveries', '''SELECT o.id,o.delivered,coalesce(sum(d.units),0) FROM local_contracts o
        LEFT JOIN contract_deliveries d ON d.contract=o.id GROUP BY o.id
        HAVING o.delivered<>coalesce(sum(d.units),0) OR
          (o.ended IS NULL AND o.reserve<>(o.units-o.delivered)*o.unit_price) LIMIT 5''',
          'contract deliveries or escrow differ from their ledger'),
    Check('working loan payments', '''SELECT l.id,l.remaining,l.principal+l.fee-coalesce(sum(p.amount),0)
        FROM working_loans l LEFT JOIN working_loan_payments p ON p.loan=l.id GROUP BY l.id
        HAVING l.remaining<>l.principal+l.fee-coalesce(sum(p.amount),0) LIMIT 5''',
          'outstanding workshop credit differs from recorded payments'),
    Check('fair receipts', '''SELECT f.festival,f.sales,f.transactions FROM trade_fairs f
        LEFT JOIN fair_receipts r ON r.festival=f.festival GROUP BY f.festival
        HAVING f.sales<>coalesce(sum(r.payment),0) OR f.transactions<>count(r.household) LIMIT 5''',
          'fair totals differ from recorded receipts'),
    Check('spirit well draws', '''SELECT w.settlement,w.year,w.granted,coalesce(sum(d.units),0)
        FROM spirit_well_years w LEFT JOIN spirit_well_draws d ON d.settlement=w.settlement AND d.year=w.year
        GROUP BY w.settlement,w.year HAVING w.granted<>coalesce(sum(d.units),0) LIMIT 5''',
          'qi allocations differ from the recorded draws'),
    Check('personal estate balances', '''SELECT e.person,e.balance,e.town_share+coalesce(sum(p.amount),0)
        FROM personal_estates e LEFT JOIN personal_distributions p ON p.estate=e.person
        GROUP BY e.person HAVING e.settlement IS NOT NULL
            AND e.balance<>e.town_share+coalesce(sum(p.amount),0) LIMIT 5''',
          'estate payments do not reconcile to its cash balance'),
    Check('clan pedigree links', '''SELECT c.clan,c.person,c.linked_parent FROM clan_pedigrees c
        JOIN people p ON p.id=c.person LEFT JOIN clan_pedigrees a ON a.clan=c.clan AND a.person=c.linked_parent
        WHERE c.generation>0 AND (a.person IS NULL OR c.generation<>a.generation+1
            OR c.linked_parent NOT IN (coalesce(p.mother,-1),coalesce(p.father,-1))) LIMIT 5''',
          'recorded clan descent has an invalid parent or generation'),
    Check('warehouse stock', '''SELECT c.settlement,c.product,c.amount,coalesce(sum(l.amount),0)
        FROM depot_cargo c LEFT JOIN depot_ledger l ON l.settlement=c.settlement AND l.product=c.product
        GROUP BY c.settlement,c.product HAVING c.amount<>coalesce(sum(l.amount),0) LIMIT 5''',
          'warehouse stock differs from warehouse movements'),
    Check('ferry capacity', '''SELECT s.first,s.second,s.year,s.used,coalesce(sum(p.seats),0)
        FROM ferry_service s LEFT JOIN ferry_passage p ON p.first=s.first AND p.second=s.second AND p.year=s.year
        GROUP BY s.first,s.second,s.year HAVING s.used<>coalesce(sum(p.seats),0) LIMIT 5''',
          'ferry capacity used differs from recorded passages'),
    Check('river cargo', '''SELECT s.id,s.loaded,s.afloat,coalesce(sum(e.quantity),0) FROM river_shipments s
        LEFT JOIN river_cargo_events e ON e.shipment=s.id AND e.event='water damage'
        GROUP BY s.id HAVING s.loaded<>s.afloat+coalesce(sum(e.quantity),0)
            OR s.escrow<>CASE WHEN s.closed IS NULL THEN s.loaded*s.unit_price ELSE 0 END LIMIT 5''',
          'river cargo or escrow does not match loading and water damage'),
    Check('grain lot balance', '''SELECT l.id,l.original,l.remaining,coalesce(sum(m.quantity),0) FROM grain_lots l
        LEFT JOIN grain_movements m ON m.lot=l.id GROUP BY l.id
        HAVING l.original<>l.remaining+coalesce(sum(m.quantity),0) LIMIT 5''',
          'grain lot inventory differs from the recorded releases and losses'),
    Check('knowledge provenance coverage', '''SELECT k.person,k.technique,k.learned FROM knowledge k
        WHERE NOT EXISTS(SELECT 1 FROM knowledge_provenance p
            WHERE p.person=k.person AND p.technique=k.technique) LIMIT 5''',
          'a learned technique has no source-certainty record'),
    Check('unrecorded provenance certainty', '''SELECT person,technique,source_id,confidence FROM knowledge_provenance
        WHERE source_type='unrecorded' AND (source_id IS NOT NULL OR confidence<>0) LIMIT 5''',
          'an unknown technique origin carries unsupported source certainty'),
    Check('guided-practice research evidence', '''SELECT e.project,e.source_id,e.person,p.target,d.student,d.technique
        FROM research_evidence e JOIN research_projects p ON p.id=e.project
        LEFT JOIN guided_practice g ON g.rowid=e.source_id AND g.year=e.year
        LEFT JOIN discipleships d ON d.id=g.discipleship
        WHERE e.source_type='guided practice'
          AND (g.rowid IS NULL OR d.student<>e.person OR d.technique<>p.target OR p.kind<>'technique')
        LIMIT 5''', 'research evidence differs from its recorded discipleship practice'),
    Check('self-invention provenance', '''SELECT k.person,k.technique,k.learned,t.founder,t.year,p.source_id
        FROM knowledge_provenance p JOIN knowledge k USING(person,technique)
        JOIN techniques t ON t.id=k.technique
        WHERE p.source_type='self invention'
          AND (p.person<>t.founder OR p.learned<>t.year OR p.source_id<>t.id) LIMIT 5''',
          'original technique creation citation differs from its founding record'),
    Check('teacher technique provenance', '''SELECT p.person,p.technique,p.source_person,k.source
        FROM knowledge_provenance p JOIN knowledge k USING(person,technique)
        WHERE p.source_type='teacher' AND p.source_person IS NOT k.source LIMIT 5''',
          'teacher citation differs from the technique acquisition record'),
    Check('manuscript technique provenance', '''SELECT p.person,p.technique,p.source_manuscript,k.manuscript
        FROM knowledge_provenance p JOIN knowledge k USING(person,technique)
        WHERE p.source_type='manuscript' AND p.source_manuscript IS NOT k.manuscript LIMIT 5''',
          'manuscript citation differs from the technique acquisition record'),
    Check('public folio provenance', '''SELECT p.person,p.technique,p.source_folio
        FROM knowledge_provenance p LEFT JOIN folios f
          ON f.id=p.source_folio AND f.technique=p.technique
        LEFT JOIN archive_visits v ON v.person=p.person AND v.folio=p.source_folio
          AND v.year=p.learned
        WHERE p.source_type='public folio' AND (f.id IS NULL OR (v.person IS NULL AND NOT EXISTS(
            SELECT 1 FROM folio_loans l WHERE l.borrower=p.person AND l.folio=p.source_folio
              AND l.closed=p.learned AND l.learned=1))) LIMIT 5''',
          'public-folio technique citation lacks a matching folio and archive visit'),
    Check('sect vault provenance', '''SELECT k.person,k.technique,k.source_id FROM knowledge_provenance k
        LEFT JOIN sect_vault_copies v ON v.id=k.source_id AND v.technique=k.technique
        WHERE k.source_type='sect vault' AND v.id IS NULL LIMIT 5''',
          'sect-vault technique citations name no copy of the learned method'),
    Check('legacy cache provenance', '''SELECT k.person,k.technique,k.source_id FROM knowledge_provenance k
        LEFT JOIN legacy_caches c ON c.id=k.source_id AND c.technique=k.technique
        WHERE k.source_type='legacy cache' AND c.id IS NULL LIMIT 5''',
          'legacy-cache technique citations name no matching cache'),
    Check('expedition provenance', '''SELECT k.person,k.technique,k.source_id FROM knowledge_provenance k
        LEFT JOIN expeditions e ON e.id=k.source_id AND e.technique=k.technique
        WHERE k.source_type='expedition' AND e.id IS NULL LIMIT 5''',
          'expedition technique citations name no expedition record for that method'),
    Check('composite trial provenance', '''SELECT k.person,k.technique,k.source_id FROM knowledge_provenance k
        LEFT JOIN composite_research c ON c.prototype=k.source_id AND c.codified=k.technique
        WHERE k.source_type='composite trial' AND c.prototype IS NULL LIMIT 5''',
          'composite technique citations name no prototype that codified the method'),
    Check('soul echo provenance', '''SELECT k.person,k.technique,k.source_id FROM knowledge_provenance k
        LEFT JOIN rebirths r ON r.person=k.person AND r.previous=k.source_id AND r.technique=k.technique
        LEFT JOIN knowledge old ON old.person=k.source_id AND old.technique=k.technique
        WHERE k.source_type='soul echo' AND (r.person IS NULL OR old.person IS NULL) LIMIT 5''',
          'soul-echo technique citations lack a matching rebirth and prior-life method'),
    Check('visitor teaching provenance', '''SELECT k.person,k.technique,k.source_id FROM knowledge_provenance k
        LEFT JOIN visitor_audiences a ON a.visitor=k.source_id AND a.person=k.person AND a.technique=k.technique
        WHERE k.source_type='visitor teaching' AND a.id IS NULL LIMIT 5''',
          'visitor technique citations name no matching audience'),
    Check('oath teaching provenance', '''SELECT k.person,k.technique,k.source_id,o.id,o.receiver,o.technique
        FROM knowledge_provenance k LEFT JOIN personal_oaths o
          ON o.id=k.source_id AND o.receiver=k.person AND o.technique=k.technique
        WHERE k.source_type='oath teaching' AND o.id IS NULL LIMIT 5''',
          'technique citations name no matching instruction promise'),
    Check('workshop stock history', '''SELECT c.settlement,c.product,c.units,y.stock,y.year
        FROM craft_stock c JOIN craft_years y ON y.settlement=c.settlement AND y.product=c.product
        WHERE y.year=(SELECT max(r.year) FROM craft_years r
            WHERE r.settlement=c.settlement AND r.product=c.product)
          AND c.units<>y.stock LIMIT 5''',
          'current workshop stock differs from its latest year-end inventory record'),
    Check('herb patch history', '''SELECT p.settlement,p.herb,p.wild,y.remaining,y.year
        FROM herb_patches p JOIN herbal_years y ON y.settlement=p.settlement AND y.herb=p.herb
        WHERE y.year=(SELECT max(r.year) FROM herbal_years r
            WHERE r.settlement=p.settlement AND r.herb=p.herb)
          AND p.wild<>y.remaining LIMIT 5''',
          'current wild herb stock differs from its latest annual harvest record'),
    Check('workshop input origin', '''SELECT i.shop,i.year,i.source_settlement,w.settlement
        FROM workshop_order_inputs i JOIN artisan_shops w ON w.id=i.shop
        WHERE i.source_settlement<>w.settlement LIMIT 5''',
          'workshop recipe input claims a different settlement from its local stock source'),
    Check('workshop operator certainty', '''SELECT shop,year,operator,operator_certainty FROM workshop_orders
        WHERE (operator_certainty IN ('recorded','reconstructed') AND operator IS NULL)
            OR (operator_certainty='unknown' AND operator IS NOT NULL) LIMIT 5''',
          'workshop operator identity does not match its certainty label'),
    Check('workshop requisition purchase totals', '''SELECT q.id,q.bought,coalesce(sum(p.quantity),0),
            q.spent,coalesce(sum(p.quantity*p.unit_price),0)
        FROM workshop_requisitions q LEFT JOIN workshop_supply_purchases p ON p.requisition=q.id
        GROUP BY q.id HAVING q.bought<>coalesce(sum(p.quantity),0)
            OR q.spent<>coalesce(sum(p.quantity*p.unit_price),0) LIMIT 5''',
          'workshop supply requisition totals differ from its dated purchase records'),
    Check('alchemy input origin', '''SELECT i.batch,i.source_settlement,b.settlement
        FROM alchemy_batch_inputs i JOIN alchemy_batches b ON b.id=i.batch
        WHERE i.source_settlement<>b.settlement LIMIT 5''',
          'alchemy input source differs from the batch settlement'),
    Check('talisman input origin', '''SELECT i.batch,i.source_settlement,b.home
        FROM talisman_batch_inputs i JOIN talisman_batches b ON b.id=i.batch
        WHERE i.source_settlement<>b.home LIMIT 5''',
          'talisman input source differs from the writing settlement'),
    Check('alchemy batch accounting', '''SELECT b.id,b.produced,b.remaining,coalesce(c.used,0),coalesce(l.quantity,0)
        FROM alchemy_batches b
        LEFT JOIN (SELECT batch,count(*) used FROM tonic_consumption GROUP BY batch) c ON c.batch=b.id
        LEFT JOIN alchemy_batch_losses l ON l.batch=b.id
        WHERE b.remaining+coalesce(c.used,0)+coalesce(l.quantity,0)>b.produced
            OR (l.batch IS NOT NULL AND b.remaining<>0) LIMIT 5''',
          'alchemy stock, recorded consumption and expiry losses exceed batch output or retain expired stock'),
    Check('talisman batch accounting', '''SELECT b.id,b.produced,b.remaining,count(u.expedition),coalesce(l.quantity,0)
        FROM talisman_batches b LEFT JOIN talisman_use u ON u.batch=b.id
        LEFT JOIN talisman_batch_losses l ON l.batch=b.id GROUP BY b.id
        HAVING b.remaining+count(u.expedition)+coalesce(l.quantity,0)>b.produced
            OR (l.batch IS NOT NULL AND b.remaining<>0) LIMIT 5''',
          'talisman stock, recorded use and expiry losses exceed batch output or retain expired stock'),
    Check('alchemy expiry chronology', '''SELECT l.batch,l.year,b.expires,l.certainty
        FROM alchemy_batch_losses l JOIN alchemy_batches b ON b.id=l.batch
        WHERE l.year<=b.expires LIMIT 5''',
          'alchemy stock is recorded as expired before its shelf life ended'),
    Check('talisman expiry chronology', '''SELECT l.batch,l.year,b.expires,l.certainty
        FROM talisman_batch_losses l JOIN talisman_batches b ON b.id=l.batch
        WHERE l.year<=b.expires LIMIT 5''',
          'talisman stock is recorded as expired before its inscription lifetime ended'),
    Check('alchemy expiry chronicle', '''SELECT l.batch,l.year FROM alchemy_batch_losses l
        JOIN alchemy_batches b ON b.id=l.batch WHERE NOT EXISTS(
            SELECT 1 FROM events e WHERE e.year=l.year AND e.person=b.brewer
              AND e.kind=CASE l.certainty WHEN 'recorded' THEN 'tonic_expired'
                    ELSE 'tonic_expiry_reconstructed' END
              AND e.detail LIKE '%'||'batch #'||l.batch||'%') LIMIT 5''',
          'alchemy expiry loss has no matching dated chronicle entry'),
    Check('talisman expiry chronicle', '''SELECT l.batch,l.year FROM talisman_batch_losses l
        JOIN talisman_batches b ON b.id=l.batch WHERE NOT EXISTS(
            SELECT 1 FROM events e WHERE e.year=l.year AND e.person=b.scribe
              AND e.kind=CASE l.certainty WHEN 'recorded' THEN 'talisman_expired'
                    ELSE 'talisman_expiry_reconstructed' END
              AND e.detail LIKE '%'||'batch #'||l.batch||'%') LIMIT 5''',
          'talisman expiry loss has no matching dated chronicle entry'),
    Check('trial residue custody stock', '''SELECT c.attempt,c.remaining,r.left_units,c.units
        FROM trial_residue_custody c JOIN trial_residues r ON r.attempt=c.attempt
        WHERE c.remaining<>r.left_units OR c.remaining>c.units LIMIT 5''',
          'institution-held residue quantity differs from remaining physical stock'),
    Check('trial residue use ledger', '''SELECT r.attempt,r.spent,coalesce(sum(s.consumed),0)
        FROM trial_residues r LEFT JOIN imprint_studies s ON s.attempt=r.attempt
        GROUP BY r.attempt HAVING r.spent<>coalesce(sum(s.consumed),0) LIMIT 5''',
          'spent trial residue units differ from recorded study outcomes'),
    Check('lecture access snapshot', '''SELECT x.session,x.person,x.curriculum,x.version,c.version,
            x.access,s.public,x.prerequisite_mastery,x.required_mastery,x.mastery_before,a.prior
        FROM lecture_access_evidence x JOIN teaching_sessions s ON s.work=x.session
        JOIN curricula c ON c.id=x.curriculum
        JOIN curriculum_modules module ON module.curriculum=x.curriculum AND module.ordinal=s.ordinal
        LEFT JOIN curriculum_modules prerequisite ON prerequisite.curriculum=module.curriculum
            AND prerequisite.ordinal=module.requires
        JOIN lecture_attendance a
            ON a.session=x.session AND a.person=x.person
        WHERE s.curriculum<>x.curriculum OR c.version<>x.version
          OR (x.access='public' AND s.public<>1)
          OR x.prerequisite_mastery<x.required_mastery
          OR x.prerequisite_technique IS NOT prerequisite.technique
          OR x.required_mastery<>module.threshold
          OR x.mastery_before<>a.prior LIMIT 5''',
          'lecture access evidence disagrees with the curriculum version, recorded attendance or admission rule'),
    Check('public archive access snapshot', '''SELECT x.library,x.person,x.year,x.folio,x.technique,x.root,
            x.physique,x.comprehension,x.literacy,x.difficulty,x.affinity,x.condition_before
        FROM archive_access_evidence x JOIN folios f ON f.id=x.folio
        JOIN techniques t ON t.id=x.technique
        WHERE x.library<>f.library OR x.year<f.copied OR x.year>f.expires
          OR NOT EXISTS(SELECT 1 FROM archive_visits v WHERE v.library=x.library
                AND v.person=x.person AND v.year=x.year AND v.folio=x.folio AND v.discovered=1)
          OR x.technique<>f.technique OR x.condition_before<15
          OR x.difficulty>x.comprehension/2+x.literacy/2
          OR (x.comprehension<70 AND x.literacy<48)
          OR (x.physique<=0 AND (x.root<=0 OR x.affinity NOT IN (0,x.root)))
          OR x.difficulty<>t.difficulty OR x.affinity<>t.affinity
          OR x.source_manuscript IS NOT f.source_manuscript
          OR x.parent_folio IS NOT f.parent_folio
          OR NOT EXISTS(SELECT 1 FROM knowledge_provenance k WHERE k.person=x.person
              AND k.technique=x.technique AND k.learned=x.year AND k.source_type='public folio'
              AND k.source_folio=x.folio) LIMIT 5''',
          'public archive access evidence disagrees with the recorded visit, reader eligibility or folio version'),
    Check('sect vault access snapshot', '''SELECT x.copy,x.person,x.year,x.technique,x.source_manuscript,
            x.age,x.loyalty,x.membership_since,x.condition_before
        FROM sect_vault_access_evidence x JOIN sect_vault_copies c ON c.id=x.copy
        JOIN techniques t ON t.id=x.technique
        JOIN manuscripts m ON m.id=x.source_manuscript
        LEFT JOIN sect_vault_studies s ON s.copy=x.copy AND s.person=x.person AND s.year=x.year
        WHERE s.person IS NULL OR s.condition_before<>x.condition_before
          OR x.technique<>c.technique OR x.source_manuscript<>c.source
          OR m.technique<>x.technique
          OR x.age<18 OR x.loyalty<55 OR x.membership_since>x.year-2
          OR x.condition_before<20 OR x.required_difficulty<>t.difficulty
          OR x.affinity<>t.affinity
          OR (x.physique<=0 AND (x.root<=0 OR x.affinity NOT IN (0,x.root)))
          OR (2*x.comprehension+x.literacy)/3<x.required_difficulty
          OR NOT EXISTS(SELECT 1 FROM knowledge_provenance k WHERE k.person=x.person
              AND k.technique=x.technique AND k.learned=x.year AND k.source_type='sect vault'
              AND k.source_id=x.copy) LIMIT 5''',
          'restricted vault access evidence conflicts with its study record, source copy or admission rules'),
    Check('discipleship access snapshot', '''SELECT x.discipleship,x.access_type,x.year,x.mentor,x.student,
            x.technique,d.mentor,d.student,d.technique,x.student_age,x.technique_difficulty,
            t.difficulty,x.technique_affinity,t.affinity
        FROM discipleship_access_evidence x JOIN discipleships d ON d.id=x.discipleship
        JOIN techniques t ON t.id=x.technique
        LEFT JOIN sect_instruction_grants g ON g.discipleship=x.discipleship
        WHERE x.year<>d.founded OR x.mentor<>d.mentor OR x.student<>d.student OR x.technique<>d.technique
          OR x.student_age<0 OR x.technique_difficulty<>t.difficulty OR x.technique_affinity<>t.affinity
          OR x.starting_mastery>d.progress OR x.prior_mastery>x.starting_mastery
          OR (x.prior_mastery>0 AND x.starting_mastery<>x.prior_mastery)
          OR (x.prior_mastery=0 AND x.starting_mastery>0
                AND x.starting_mastery<>max(10,x.mentor_mastery/5))
          OR x.mentor_mastery<1
          OR (x.physique<=0 AND (x.root<=0 OR x.root<>x.technique_affinity AND x.technique_affinity<>0))
          OR (x.access_type='private' AND (x.student_age NOT BETWEEN 15 AND 38
                OR x.comprehension<46
                OR x.comprehension+x.loyalty/3<x.technique_difficulty+29
                OR x.mentor_mastery<58))
          OR (x.access_type='gift referral' AND (x.student_age<16
                OR x.comprehension+12<x.technique_difficulty OR x.mentor_mastery<60))
          OR (x.access_type='sect sponsored' AND (x.student_age NOT BETWEEN 15 AND 38
                OR x.loyalty<48 OR x.mentor_mastery<60 OR g.sect IS NULL
                OR NOT EXISTS(SELECT 1 FROM memberships m WHERE m.person=x.student
                    AND m.organization=g.sect AND m.kind='sect' AND m.joined<x.year)))
          OR (x.prior_mastery=0 AND x.starting_mastery>0 AND NOT EXISTS(
              SELECT 1 FROM knowledge_provenance k WHERE k.person=x.student
                AND k.technique=x.technique AND k.learned=x.year AND k.source_type='teacher'
                AND k.source_person=x.mentor)) LIMIT 5''',
          'discipleship admission evidence disagrees with the recorded teacher, learner, technique or starting mastery'),
    Check('craft experiment evidence', '''SELECT x.id,x.experiment,x.source_type,x.source_id,x.year,x.observer,
            e.discipline,p.id,e.site
        FROM research_experiment_sources x JOIN research_experiments e ON e.id=x.experiment
        JOIN research_experiment_projects m ON m.experiment=e.id
        JOIN research_projects p ON p.id=m.project
        WHERE p.kind<>'process' OR p.target<>-e.id OR p.site<>e.site
          OR (p.state='completed' AND p.result IS NOT e.id)
          OR (p.state<>'completed' AND p.result IS NOT NULL)
          OR NOT EXISTS(SELECT 1 FROM research_evidence r WHERE r.project=p.id
              AND r.source_type=e.discipline||' '||x.source_type AND r.source_id=x.id
              AND r.person=x.observer AND r.year=x.year AND r.confidence=x.quality)
          OR (e.discipline='alchemy' AND x.source_type='batch' AND NOT EXISTS(
              SELECT 1 FROM alchemy_batches b WHERE b.id=x.source_id AND b.settlement=e.site
                AND b.brewer=x.observer AND b.made=x.year AND b.quality=x.quality))
          OR (e.discipline='alchemy' AND x.source_type='use' AND NOT EXISTS(
              SELECT 1 FROM tonic_consumption c JOIN alchemy_batches b ON b.id=c.batch
              WHERE c.rowid=x.source_id AND c.person=x.observer AND c.year=x.year AND b.settlement=e.site
                AND min(100,35+c.progress*3)=x.quality))
          OR (e.discipline='talisman' AND x.source_type='batch' AND NOT EXISTS(
              SELECT 1 FROM talisman_batches b WHERE b.id=x.source_id AND b.home=e.site
                AND b.scribe=x.observer AND b.made=x.year AND min(100,b.power*3)=x.quality))
          OR (e.discipline='talisman' AND x.source_type='use' AND NOT EXISTS(
              SELECT 1 FROM talisman_use u JOIN talisman_batches b ON b.id=u.batch
              JOIN expeditions q ON q.id=u.expedition
              WHERE u.expedition=x.source_id AND q.leader=x.observer AND u.year=x.year
                AND b.home=e.site AND min(100,35+u.effect*2)=x.quality))
        LIMIT 5''', 'craft experiment evidence lacks its attributable batch/use or linked research finding'),
    Check('clinical study provenance', '''SELECT c.id,c.study,c.episode,c.healer,c.observed,c.began,c.resolved,c.outcome,
            s.site,s.illness,p.target,p.site,e.began,e.resolved,e.outcome,t.healer,person.birth
        FROM clinical_study_cases c JOIN clinical_studies s ON s.id=c.study
        JOIN illness_episodes e ON e.id=c.episode JOIN people person ON person.id=e.person
        JOIN treatments t ON t.episode=e.id
        JOIN clinical_study_projects x ON x.study=s.id JOIN research_projects p ON p.id=x.project
        WHERE p.kind<>'process' OR p.target<>-1000000000-s.id OR p.site<>s.site
          OR t.settlement<>s.site OR e.illness<>s.illness OR c.healer<>t.healer
          OR c.began<>e.began OR c.resolved<>e.resolved OR c.outcome<>e.outcome
          OR c.age_at_onset<>e.began-person.birth OR c.observed<>e.resolved
          OR NOT EXISTS(SELECT 1 FROM research_evidence r WHERE r.project=p.id
              AND r.source_type='clinical case' AND r.source_id=c.id
              AND r.person=c.analyst AND r.year=c.observed AND r.confidence=60)
          OR NOT EXISTS(SELECT 1 FROM research_members m WHERE m.project=p.id AND m.person=c.analyst
              AND m.joined<=c.observed AND (m.departed IS NULL OR m.departed>=c.observed))
        LIMIT 5''', 'clinical study case differs from its illness/treatment source or linked research evidence'),
    Check('clinical study project mapping', '''SELECT s.id,s.site,x.project,p.kind,p.target,p.site,p.state,p.result
        FROM clinical_studies s JOIN clinical_study_projects x ON x.study=s.id
        JOIN research_projects p ON p.id=x.project
        WHERE p.kind<>'process' OR p.target<>-1000000000-s.id OR p.site<>s.site
          OR (p.state='completed' AND p.result IS NOT s.id)
          OR (p.state<>'completed' AND p.result IS NOT NULL)
        LIMIT 5''', 'clinical study and reviewed project identity do not reconcile'),
    Check('herb ecology observation provenance', '''SELECT o.id,o.study,o.site,o.year,o.herb,o.analyst,
            h.settlement,h.year,h.herb,h.gathered,h.remaining,h.stored,p.target,p.site
        FROM herb_ecology_observations o JOIN herb_ecology_studies s ON s.id=o.study
        JOIN herbal_years h ON h.settlement=o.site AND h.year=o.year AND h.herb=o.herb
        JOIN herb_ecology_projects x ON x.study=s.id JOIN research_projects p ON p.id=x.project
        WHERE s.site<>o.site OR s.herb<>o.herb OR h.gathered<>o.gathered
          OR h.remaining<>o.wild_remaining OR h.stored<>o.stored
          OR p.kind<>'process' OR p.target<>-2000000000-s.id OR p.site<>s.site
          OR NOT EXISTS(SELECT 1 FROM research_members m WHERE m.project=p.id AND m.person=o.analyst
              AND m.joined<=o.year AND (m.departed IS NULL OR m.departed>=o.year))
          OR NOT EXISTS(SELECT 1 FROM research_evidence r WHERE r.project=p.id
              AND r.source_type='herb ecology ledger' AND r.source_id=o.id
              AND r.person=o.analyst AND r.year=o.year AND r.confidence=o.confidence)
        LIMIT 5''', 'herb ecology observation disagrees with its annual harvest ledger or project evidence'),
    Check('herb ecology project mapping', '''SELECT s.id,s.site,x.project,p.kind,p.target,p.site,p.state,p.result
        FROM herb_ecology_studies s JOIN herb_ecology_projects x ON x.study=s.id
        JOIN research_projects p ON p.id=x.project
        WHERE p.kind<>'process' OR p.target<>-2000000000-s.id OR p.site<>s.site
          OR (p.state='completed' AND p.result IS NOT s.id)
          OR (p.state<>'completed' AND p.result IS NOT NULL)
        LIMIT 5''', 'herb ecology study and reviewed project identity do not reconcile'),
    Check('formation siting observation provenance', '''SELECT o.id,o.study,o.formation,o.survey_year,o.observed,
            o.analyst,o.site_fit,s.site,s.pattern,f.settlement,f.pattern,fs.survey_year,fs.fit,
            y.training,y.harvest,y.healing
        FROM formation_study_observations o JOIN formation_research_studies s ON s.id=o.study
        JOIN formations f ON f.id=o.formation
        JOIN formation_siting fs ON fs.formation=f.id
        JOIN formation_years y ON y.formation=f.id AND y.year=o.observed
        JOIN formation_study_projects x ON x.study=s.id JOIN research_projects p ON p.id=x.project
        WHERE f.settlement<>s.site OR s.pattern<>f.pattern
          OR o.survey_year<>fs.survey_year OR o.site_fit<>fs.fit
          OR o.strength<>f.strength OR o.training<>y.training OR o.harvest<>y.harvest OR o.healing<>y.healing
          OR p.kind<>'process' OR p.target<>-3000000000-s.id OR p.site<>s.site
          OR NOT EXISTS(SELECT 1 FROM geomantic_surveys g WHERE g.settlement=s.site
              AND g.year=o.survey_year AND g.confidence=o.survey_confidence)
          OR NOT EXISTS(SELECT 1 FROM research_members m WHERE m.project=p.id AND m.person=o.analyst
              AND m.joined<=o.observed AND (m.departed IS NULL OR m.departed>=o.observed))
          OR NOT EXISTS(SELECT 1 FROM research_evidence r WHERE r.project=p.id
              AND r.source_type='geomantic operation review' AND r.source_id=o.id
              AND r.person=o.analyst AND r.year=o.observed AND r.confidence=o.confidence)
        LIMIT 5''', 'formation research observation differs from its site survey, operating ledger or project evidence'),
    Check('formation siting study mapping', '''SELECT s.id,s.site,x.project,p.kind,p.target,p.site,p.state,p.result
        FROM formation_research_studies s JOIN formation_study_projects x ON x.study=s.id
        JOIN research_projects p ON p.id=x.project
        WHERE p.kind<>'process' OR p.target<>-3000000000-s.id OR p.site<>s.site
          OR (p.state='completed' AND p.result IS NOT s.id)
          OR (p.state<>'completed' AND p.result IS NOT NULL)
        LIMIT 5''', 'formation research study and reviewed project identity do not reconcile'),
    Check('forecast calibration provenance', '''SELECT o.id,o.study,o.settlement,o.target_year,o.expected_moisture,
            o.actual_moisture,o.error,f.resolved,f.error,p.target,p.site,o.analyst
        FROM forecast_study_observations o JOIN forecast_research_studies s ON s.id=o.study
        JOIN sky_forecasts f ON f.settlement=o.settlement AND f.target_year=o.target_year
        JOIN forecast_study_projects x ON x.study=s.id JOIN research_projects p ON p.id=x.project
        WHERE s.site<>o.settlement OR f.issued<>o.issued OR f.conjunction<>o.conjunction
          OR f.resolved<>o.observed
          OR f.expected_moisture<>o.expected_moisture OR f.expected_temperature<>o.expected_temperature
          OR f.actual_moisture<>o.actual_moisture OR f.actual_temperature<>o.actual_temperature
          OR f.confidence<>o.confidence OR f.basis_years<>o.basis_years OR f.error<>o.error
          OR p.kind<>'process' OR p.target<>-4000000000-s.id OR p.site<>s.site
          OR NOT EXISTS(SELECT 1 FROM research_members m WHERE m.project=p.id AND m.person=o.analyst
              AND m.joined<=o.observed AND (m.departed IS NULL OR m.departed>=o.observed))
          OR NOT EXISTS(SELECT 1 FROM research_evidence r WHERE r.project=p.id
              AND r.source_type='forecast calibration' AND r.source_id=o.id
              AND r.person=o.analyst AND r.year=o.observed AND r.confidence=max(1,min(100,o.confidence)))
        LIMIT 5''', 'forecast research differs from its local forecast record or project evidence'),
    Check('forecast calibration study mapping', '''SELECT s.id,s.site,x.project,p.kind,p.target,p.site,p.state,p.result
        FROM forecast_research_studies s JOIN forecast_study_projects x ON x.study=s.id
        JOIN research_projects p ON p.id=x.project
        WHERE p.kind<>'process' OR p.target<>-4000000000-s.id OR p.site<>s.site
          OR (p.state='completed' AND p.result IS NOT s.id)
          OR (p.state<>'completed' AND p.result IS NOT NULL)
        LIMIT 5''', 'forecast calibration study and reviewed project identity do not reconcile'),
    Check('fauna habitat research provenance', '''SELECT o.id,o.study,o.site,o.species,o.year,o.population,h.population,
            o.disturbance,c.disturbance,o.pollution,c.pollution,o.pollution_known,c.pollution_known,
            o.interaction_count,o.competition_pressure,o.predation_pressure,o.recruitment_effect,o.loss_effect,
            o.interactions_known,o.beast_advances,o.beast_growth_known,o.analyst,p.target,p.site
        FROM fauna_ecology_observations o JOIN fauna_ecology_studies s ON s.id=o.study
        JOIN habitat_years h ON h.settlement=o.site AND h.species=o.species AND h.year=o.year
        JOIN habitat_conditions c ON c.settlement=o.site AND c.species=o.species AND c.year=o.year
        JOIN fauna_study_projects x ON x.study=s.id JOIN research_projects p ON p.id=x.project
        WHERE s.site<>o.site OR s.species<>o.species OR o.population<>h.population
          OR o.recruits<>h.recruits OR o.losses<>h.losses OR o.collected<>h.collected
          OR o.potential<>c.potential OR o.disturbance<>c.disturbance OR o.qi<>c.qi
          OR o.shortage<>c.shortage OR o.residents<>c.residents
          OR o.infrastructure<>c.infrastructure OR o.hazard_damage<>c.hazard_damage
          OR o.pollution<>c.pollution OR o.pollution_known<>c.pollution_known
          OR (o.interactions_known=1 AND NOT EXISTS(SELECT 1 FROM habitat_interaction_years y
              WHERE y.settlement=o.site AND y.year=o.year))
          OR (o.interactions_known=1 AND o.interaction_count<>(SELECT count(*) FROM habitat_interactions i WHERE i.settlement=o.site
              AND i.species=o.species AND i.year=o.year))
          OR (o.interactions_known=1 AND o.competition_pressure<>coalesce((SELECT sum(i.pressure) FROM habitat_interactions i
              WHERE i.settlement=o.site AND i.species=o.species AND i.year=o.year
                AND i.relationship='competition'),0))
          OR (o.interactions_known=1 AND o.predation_pressure<>coalesce((SELECT sum(i.pressure) FROM habitat_interactions i
              WHERE i.settlement=o.site AND i.species=o.species AND i.year=o.year
                AND i.relationship='predation'),0))
          OR (o.interactions_known=1 AND o.recruitment_effect<>coalesce((SELECT sum(i.recruitment_effect) FROM habitat_interactions i
              WHERE i.settlement=o.site AND i.species=o.species AND i.year=o.year),0))
          OR (o.interactions_known=1 AND o.loss_effect<>coalesce((SELECT sum(i.loss_effect) FROM habitat_interactions i
              WHERE i.settlement=o.site AND i.species=o.species AND i.year=o.year),0))
          OR o.beast_growth_known<>o.interactions_known
          OR (o.beast_growth_known=1 AND o.beast_advances<>(SELECT count(*) FROM beast_training_years t
              JOIN spirit_beasts b ON b.id=t.beast WHERE t.settlement=o.site AND b.species=o.species
                AND t.year=o.year AND t.stage_after>t.stage_before))
          OR p.kind<>'process' OR p.target<>-5000000000-s.id OR p.site<>s.site
          OR NOT EXISTS(SELECT 1 FROM research_members m WHERE m.project=p.id AND m.person=o.analyst
              AND m.joined<=o.year AND (m.departed IS NULL OR m.departed>=o.year))
          OR NOT EXISTS(SELECT 1 FROM research_evidence r WHERE r.project=p.id
              AND r.source_type='fauna habitat ledger' AND r.source_id=o.id
              AND r.person=o.analyst AND r.year=o.year AND r.confidence=o.confidence)
        LIMIT 5''', 'spirit-beast research differs from its annual habitat and environment records'),
    Check('habitat interaction calculations', '''SELECT i.id,i.relationship,i.species,i.other_species,
            i.species_population,i.species_potential,i.other_population,i.other_potential,
            i.relationship_weight,i.pressure,i.recruitment_effect,i.loss_effect
        FROM habitat_interactions i
        JOIN habitat_conditions c ON c.settlement=i.settlement AND c.species=i.species AND c.year=i.year
        JOIN habitat_conditions o ON o.settlement=i.settlement AND o.species=i.other_species AND o.year=i.year
        WHERE i.species_potential<>c.potential OR i.other_potential<>o.potential
          OR i.relationship_weight<>CASE
              WHEN i.relationship='predation' AND
                ((i.species='Jade Stag' AND i.other_species='Glass Lynx') OR
                 (i.species='Glass Lynx' AND i.other_species='Jade Stag')) THEN 24
              WHEN i.relationship='predation' AND
                ((i.species='Amber Carp' AND i.other_species='Cloud Crane') OR
                 (i.species='Cloud Crane' AND i.other_species='Amber Carp')) THEN 14
              WHEN i.relationship='competition' AND
                ((i.species='Amber Carp' AND i.other_species='Cloud Crane') OR
                 (i.species='Cloud Crane' AND i.other_species='Amber Carp')) THEN 18
              ELSE -1 END
          OR i.pressure<>CASE i.relationship
              WHEN 'competition' THEN min(100,i.other_population*100/max(1,i.other_potential))
              ELSE min(100,i.other_population*100/max(1,i.other_potential))*i.relationship_weight/100 END
          OR i.recruitment_effect<>CASE
              WHEN i.relationship='competition' THEN -min(7,i.pressure*i.relationship_weight/100)
              WHEN i.species IN ('Jade Stag','Amber Carp') THEN -min(8,i.pressure)
              ELSE min(3,i.pressure) END
          OR i.loss_effect<>CASE WHEN i.relationship='predation' AND i.species IN ('Jade Stag','Amber Carp')
              THEN min(8,i.pressure) ELSE 0 END
        LIMIT 5''', 'annual wildlife recruitment and loss effects do not match their recorded interaction inputs'),
    Check('habitat interaction coverage', '''WITH expected AS (
            SELECT a.settlement,a.year,'Jade Stag' AS species,'Glass Lynx' AS other_species,'predation' AS relationship
            FROM habitat_years a JOIN habitat_years b ON b.settlement=a.settlement AND b.year=a.year
            JOIN habitat_interaction_years iy ON iy.settlement=a.settlement AND iy.year=a.year
            WHERE a.species='Jade Stag' AND b.species='Glass Lynx'
            UNION ALL SELECT a.settlement,a.year,'Glass Lynx','Jade Stag','predation'
            FROM habitat_years a JOIN habitat_years b ON b.settlement=a.settlement AND b.year=a.year
            JOIN habitat_interaction_years iy ON iy.settlement=a.settlement AND iy.year=a.year
            WHERE a.species='Jade Stag' AND b.species='Glass Lynx'
            UNION ALL SELECT a.settlement,a.year,'Amber Carp','Cloud Crane','predation'
            FROM habitat_years a JOIN habitat_years b ON b.settlement=a.settlement AND b.year=a.year
            JOIN habitat_interaction_years iy ON iy.settlement=a.settlement AND iy.year=a.year
            WHERE a.species='Cloud Crane' AND b.species='Amber Carp'
            UNION ALL SELECT a.settlement,a.year,'Cloud Crane','Amber Carp','predation'
            FROM habitat_years a JOIN habitat_years b ON b.settlement=a.settlement AND b.year=a.year
            JOIN habitat_interaction_years iy ON iy.settlement=a.settlement AND iy.year=a.year
            WHERE a.species='Cloud Crane' AND b.species='Amber Carp'
            UNION ALL SELECT a.settlement,a.year,'Cloud Crane','Amber Carp','competition'
            FROM habitat_years a JOIN habitat_years b ON b.settlement=a.settlement AND b.year=a.year
            JOIN habitat_interaction_years iy ON iy.settlement=a.settlement AND iy.year=a.year
            WHERE a.species='Cloud Crane' AND b.species='Amber Carp'
            UNION ALL SELECT a.settlement,a.year,'Amber Carp','Cloud Crane','competition'
            FROM habitat_years a JOIN habitat_years b ON b.settlement=a.settlement AND b.year=a.year
            JOIN habitat_interaction_years iy ON iy.settlement=a.settlement AND iy.year=a.year
            WHERE a.species='Cloud Crane' AND b.species='Amber Carp'
        ) SELECT e.* FROM expected e LEFT JOIN habitat_interactions i
            ON i.settlement=e.settlement AND i.year=e.year AND i.species=e.species
              AND i.other_species=e.other_species AND i.relationship=e.relationship
        WHERE i.id IS NULL LIMIT 5''', 'co-located species pair lacks one of its annual interaction records'),
    Check('habitat interaction year totals', '''SELECT y.settlement,y.year,y.interaction_count,count(i.id)
        FROM habitat_interaction_years y LEFT JOIN habitat_interactions i
          ON i.settlement=y.settlement AND i.year=y.year
        GROUP BY y.settlement,y.year
        HAVING y.interaction_count<>count(i.id) LIMIT 5''',
          'annual habitat interaction marker does not match its recorded interaction rows'),
    Check('habitat interaction marker coverage', '''SELECT i.id,i.settlement,i.year FROM habitat_interactions i
        LEFT JOIN habitat_interaction_years y ON y.settlement=i.settlement AND y.year=i.year
        WHERE y.settlement IS NULL LIMIT 5''',
          'recorded species interactions are missing their annual completeness marker'),
    Check('fauna ecology study mapping', '''SELECT s.id,s.site,x.project,p.kind,p.target,p.site,p.state,p.result
        FROM fauna_ecology_studies s JOIN fauna_study_projects x ON x.study=s.id
        JOIN research_projects p ON p.id=x.project
        WHERE p.kind<>'process' OR p.target<>-5000000000-s.id OR p.site<>s.site
          OR (p.state='completed' AND p.result IS NOT s.id)
          OR (p.state<>'completed' AND p.result IS NOT NULL)
        LIMIT 5''', 'fauna ecology study and reviewed project identity do not reconcile'),
    Check('beast material stock balance', '''WITH moves AS (
        SELECT settlement,material,sum(delta) AS balance FROM (
          SELECT settlement,material,CASE action WHEN 'shed' THEN units WHEN 'infused' THEN -units ELSE 0 END AS delta
          FROM beast_material_movements
          UNION ALL SELECT settlement,material,CASE direction WHEN 'created' THEN units ELSE -units END
          FROM habitat_mutation_movements
        ) GROUP BY settlement,material)
        SELECT b.settlement,b.material,b.stock,coalesce(o.stock,0),coalesce(o.stock,0)+coalesce(m.balance,0) AS expected
        FROM beast_materials b LEFT JOIN beast_material_openings o ON o.settlement=b.settlement AND o.material=b.material
        LEFT JOIN moves m ON m.settlement=b.settlement AND m.material=b.material
        WHERE b.stock<>coalesce(o.stock,0)+coalesce(m.balance,0) LIMIT 5''', 'living beast-material stocks differ from opening balances and actual mutations/movements'),
    Check('beast material harvest accounting', '''SELECT h.settlement,h.species,h.year,h.collected,
            coalesce(sum(m.units),0) AS accounted
        FROM habitat_years h JOIN habitat_conditions c
          ON c.settlement=h.settlement AND c.species=h.species AND c.year=h.year
        LEFT JOIN beast_material_movements m ON m.settlement=h.settlement AND m.species=h.species
          AND m.habitat_year=h.year AND m.action IN ('shed','overflow')
        GROUP BY h.settlement,h.species,h.year
        HAVING h.collected<>accounted OR sum(CASE WHEN m.id IS NOT NULL AND m.year<>h.year
            THEN 1 ELSE 0 END)>0 LIMIT 5''',
          'recorded animal shedding differs from stored/overflow movements or their source year'),
    Check('beast material movement chronology', '''SELECT m.id,m.settlement,m.material,m.year,o.baseline_year,m.action
        FROM beast_material_movements m JOIN beast_material_openings o
          ON o.settlement=m.settlement AND o.material=m.material
        WHERE m.action<>'legacy_infusion' AND m.year<o.baseline_year LIMIT 5''',
          'new beast-material movement predates its recorded opening balance'),
    Check('beast infusion provenance', '''SELECT m.id,m.artifact,m.settlement,m.material,m.year,
            a.settlement,a.material,a.year,b.stock
        FROM beast_material_movements m JOIN artifact_materials a ON a.artifact=m.artifact
        JOIN beast_materials b ON b.settlement=m.settlement AND b.material=m.material
        WHERE m.action IN ('infused','legacy_infusion') AND (m.units<>1 OR a.settlement<>m.settlement
          OR a.material<>m.material OR a.year<>m.year) LIMIT 5''',
          'artifact infusion movements disagree with artifact material source records'),
    Check('artifact material movement coverage', '''SELECT a.artifact,a.settlement,a.material,a.year
        FROM artifact_materials a LEFT JOIN beast_material_movements m
          ON m.artifact=a.artifact AND m.action IN ('infused','legacy_infusion')
        WHERE m.id IS NULL LIMIT 5''', 'artifact material origins lack corresponding stock-use movements'),
    Check('artifact relocation provenance', '''SELECT p.id,p.artifact,p.person,p.year,p.settlement,prior.settlement
        FROM artifact_provenance p LEFT JOIN artifact_provenance prior ON prior.id=(
            SELECT max(x.id) FROM artifact_provenance x WHERE x.artifact=p.artifact AND x.id<p.id
                AND x.settlement IS NOT NULL)
        WHERE p.action='relocated' AND (prior.id IS NULL OR prior.settlement=p.settlement
            OR p.person IS NULL) LIMIT 5''',
          'artifact relocation does not follow a dated prior location and named owner'),
    Check('artifact refinement state', '''SELECT a.id,a.created,g.stage,g.resonance,g.last_year,g.certainty,
            h.year,h.stage_after
        FROM artifacts a JOIN artifact_growth g ON g.artifact=a.id
        LEFT JOIN artifact_growth_history h ON h.artifact=a.id AND h.year=(SELECT max(x.year)
            FROM artifact_growth_history x WHERE x.artifact=a.id)
        WHERE g.last_year<a.created OR (h.year IS NULL AND (g.stage<>0 OR g.resonance<>0
                OR g.last_year<>a.created))
          OR (h.year IS NOT NULL AND (g.last_year<>h.year OR g.stage<>h.stage_after
                OR g.certainty<>'observed')) LIMIT 5''',
          'artifact refinement state disagrees with its dated cultivation lineage'),
    Check('artifact refinement coverage', '''SELECT a.id,a.name FROM artifacts a
        LEFT JOIN artifact_growth g ON g.artifact=a.id WHERE g.artifact IS NULL LIMIT 5''',
          'artifact lacks an observed or reconstructed refinement baseline'),
    Check('artifact refinement chronology', '''SELECT h.id,h.artifact,h.year,h.owner,h.settlement,h.resonance_gain,
            h.resonance_before,h.resonance_after,h.stage_before,h.stage_after,a.created
        FROM artifact_growth_history h JOIN artifacts a ON a.id=h.artifact
        WHERE h.year<a.created OR h.resonance_after<>min(100,h.resonance_before+h.resonance_gain)
          OR h.resonance_gain<>1+h.owner_realm+h.quality/20
          OR h.stage_after<h.stage_before
          OR h.stage_after>h.stage_before+1
          OR (h.stage_after>h.stage_before AND h.resonance_after<CASE h.stage_after
              WHEN 1 THEN 20 WHEN 2 THEN 45 ELSE 75 END)
          OR (h.stage_after=3 AND h.owner_realm<2)
          OR NOT EXISTS(SELECT 1 FROM artifact_provenance p WHERE p.artifact=h.artifact
              AND p.person=h.owner AND p.year<=h.year)
        LIMIT 5''', 'artifact cultivation lineage has invalid dates, resonance, thresholds or owner provenance'),
    Check('living treasure awakening provenance', '''SELECT g.artifact,g.stage,h.year,h.owner
        FROM artifact_growth g JOIN artifact_growth_history h ON h.artifact=g.artifact AND h.stage_after=3
        WHERE NOT EXISTS(SELECT 1 FROM artifact_provenance p WHERE p.artifact=g.artifact
            AND p.year=h.year AND p.person=h.owner AND p.action='awakened') LIMIT 5''',
          'living treasure stage lacks its dated awakening provenance'),
    Check('spirit beast cultivation coverage', '''SELECT b.id,b.species,b.awakened FROM spirit_beasts b
        LEFT JOIN spirit_beast_training g ON g.beast=b.id WHERE g.beast IS NULL LIMIT 5''',
          'spirit beast lacks an observed or reconstructed cultivation baseline'),
    Check('spirit beast cultivation state', '''SELECT b.id,b.awakened,g.stage,g.qi_progress,g.last_year,
            h.year,h.stage_after,h.progress_after
        FROM spirit_beasts b JOIN spirit_beast_training g ON g.beast=b.id
        LEFT JOIN beast_training_years h ON h.beast=b.id AND h.year=(SELECT max(x.year)
            FROM beast_training_years x WHERE x.beast=b.id)
        WHERE g.last_year<b.awakened OR (h.year IS NULL AND (g.stage<>0 OR g.qi_progress<>min(999,coalesce((
                SELECT sum(y.beast_bonus) FROM beast_bond_years y JOIN beast_bonds z ON z.id=y.bond
                WHERE z.beast=b.id),0))
                OR g.last_year<>b.awakened))
          OR (h.year IS NOT NULL AND (g.last_year<>h.year OR g.stage<>h.stage_after
                OR g.qi_progress<>min(999,h.progress_after+coalesce((
                    SELECT sum(y.beast_bonus) FROM beast_bond_years y JOIN beast_bonds z ON z.id=y.bond
                    WHERE z.beast=b.id AND y.year>=h.year),0)))) LIMIT 5''',
          'spirit-beast cultivation state differs from its dated habitat training records'),
    Check('spirit beast cultivation chronology', '''SELECT h.id,h.beast,h.year,h.settlement,h.qi,h.disturbance,
            h.qi_gain,h.progress_before,h.progress_after,h.stage_before,h.stage_after
        FROM beast_training_years h JOIN spirit_beasts b ON b.id=h.beast
        LEFT JOIN habitat_conditions c ON c.settlement=h.settlement AND c.species=b.species AND c.year=h.year
        WHERE h.year<b.awakened OR h.year>b.passed AND b.passed IS NOT NULL
          OR c.settlement IS NULL OR h.qi<>c.qi OR h.disturbance<>c.disturbance
          OR h.qi_gain<>CASE b.species
              WHEN 'Jade Stag' THEN CASE WHEN h.qi>=44 THEN max(0,1+(h.qi-44)/6-h.disturbance/25) ELSE 0 END
              WHEN 'Cloud Crane' THEN CASE WHEN h.qi>=49 THEN max(0,1+(h.qi-49)/6-h.disturbance/25) ELSE 0 END
              WHEN 'Glass Lynx' THEN CASE WHEN h.qi>=61 THEN max(0,1+(h.qi-61)/6-h.disturbance/25) ELSE 0 END
              WHEN 'Amber Carp' THEN CASE WHEN h.qi>=42 THEN max(0,1+(h.qi-42)/6-h.disturbance/25) ELSE 0 END
              ELSE -1 END
          OR h.stage_after<h.stage_before OR h.stage_after>h.stage_before+1
          OR (h.stage_after>h.stage_before AND h.progress_before+h.qi_gain<40+h.stage_before*30)
          OR (h.stage_before<3 AND h.progress_before+h.qi_gain>=40+h.stage_before*30
              AND h.stage_after<>h.stage_before+1)
          OR (h.stage_before<3 AND h.progress_before+h.qi_gain<40+h.stage_before*30
              AND h.stage_after<>h.stage_before)
          OR h.progress_after<>CASE WHEN h.stage_after>h.stage_before
              THEN min(999,h.progress_before+h.qi_gain)-(40+h.stage_before*30)
              ELSE min(999,h.progress_before+h.qi_gain) END
          OR (h.stage_after>h.stage_before AND NOT EXISTS(SELECT 1 FROM beast_sightings s
              WHERE s.beast=h.beast AND s.year=h.year AND s.kind='advanced'))
          OR (h.stage_after>h.stage_before AND NOT EXISTS(SELECT 1 FROM events e
              WHERE e.year=h.year AND e.kind='beast_advanced'
                AND e.detail LIKE '%'||'#'||h.beast||' advanced to %'))
        LIMIT 5''', 'spirit-beast stage, qi gain, habitat source or progress does not match its annual record'),
    Check('habitat migration provenance', '''SELECT m.id,m.species,m.year,m.source,m.destination,m.units,
            m.source_disturbance,sc.disturbance,m.destination_disturbance,dc.disturbance,
            m.source_after,sh.population,m.destination_after,dh.population
        FROM habitat_migrations m
        JOIN habitat_conditions sc ON sc.settlement=m.source AND sc.species=m.species AND sc.year=m.year
        JOIN habitat_conditions dc ON dc.settlement=m.destination AND dc.species=m.species AND dc.year=m.year
        JOIN settlements a ON a.id=m.source JOIN settlements b ON b.id=m.destination
        JOIN habitat_years sh ON sh.settlement=m.source AND sh.species=m.species AND sh.year=m.year
        JOIN habitat_years dh ON dh.settlement=m.destination AND dh.species=m.species AND dh.year=m.year
        WHERE m.source_disturbance<>sc.disturbance OR m.destination_disturbance<>dc.disturbance
          OR abs(a.x-b.x)+abs(a.y-b.y)<>1 OR m.source_after<>sh.population
          OR m.destination_after<>dh.population LIMIT 5''',
          'wildlife migration differs from its local habitat, disturbance or population snapshots'),
    Check('habitat migration site exclusivity', '''WITH participants AS (
            SELECT species,year,source AS site FROM habitat_migrations
            UNION ALL SELECT species,year,destination AS site FROM habitat_migrations
        ) SELECT species,year,site,count(*) FROM participants
        GROUP BY species,year,site HAVING count(*)>1 LIMIT 5''',
          'a wild habitat both sends or receives multiple population transfers in one year'),
    Check('current wild habitat population', '''SELECT h.settlement,h.species,h.population,y.population,y.year
        FROM spirit_habitats h JOIN habitat_years y ON y.settlement=h.settlement AND y.species=h.species
        WHERE y.year=(SELECT max(z.year) FROM habitat_years z
            WHERE z.settlement=h.settlement AND z.species=h.species)
          AND h.population<>y.population LIMIT 5''',
          'current wild habitat population differs from its latest dated annual record'),
    Check('habitat disturbance accounting', '''SELECT c.settlement,c.species,c.year,c.disturbance,p.disturbance,
            c.infrastructure,c.hazard_damage,c.pollution,c.shortage
        FROM habitat_conditions c JOIN habitat_conditions p ON p.settlement=c.settlement
          AND p.species=c.species AND p.year=c.year-1
        LEFT JOIN habitat_disturbance_inputs i ON i.settlement=c.settlement AND i.species=c.species AND i.year=c.year
        WHERE c.condition_model=1 AND c.pollution_known=1 AND p.pollution_known=1
          AND c.disturbance<>max(0,min(100,coalesce(i.before_disturbance,p.disturbance)-4+c.infrastructure/18+
              c.hazard_damage*2+c.pollution/20+min(8,c.residents/250)+c.shortage))
          AND (i.before_disturbance IS NOT NULL OR NOT EXISTS(
              SELECT 1 FROM habitat_restorations h JOIN restoration_projects r ON r.id=h.project
              WHERE r.site=c.settlement AND h.species=c.species AND r.year BETWEEN p.year AND c.year
                AND h.before=p.disturbance AND c.disturbance=max(0,min(100,h.after-4+c.infrastructure/18+
                    c.hazard_damage*2+c.pollution/20+min(8,c.residents/250)+c.shortage)))) LIMIT 5''',
          'habitat disturbance does not reconcile with prior disturbance and current pressure factors'),
    Check('habitat restoration transition', '''SELECT c.settlement,c.species,c.year,p.disturbance,i.before_disturbance
        FROM habitat_disturbance_inputs i JOIN habitat_conditions c USING(settlement,species,year)
        JOIN habitat_conditions p ON p.settlement=c.settlement AND p.species=c.species AND p.year=c.year-1
        WHERE i.before_disturbance<>p.disturbance AND NOT EXISTS(
           SELECT 1 FROM habitat_restorations h JOIN restoration_projects r ON r.id=h.project
           WHERE r.site=c.settlement AND h.species=c.species AND r.year BETWEEN p.year AND c.year
             AND h.before=p.disturbance AND h.after=i.before_disturbance) LIMIT 5''',
          'recorded starting habitat disturbance changed since the prior observation without a restoration receipt'),
    Check('habitat interaction source snapshots', '''SELECT i.id,i.settlement,i.year,i.species,i.other_species,
            i.species_population,i.other_population
        FROM habitat_interactions i
        LEFT JOIN habitat_conditions a ON a.settlement=i.settlement AND a.species=i.species AND a.year=i.year
        LEFT JOIN habitat_conditions b ON b.settlement=i.settlement AND b.species=i.other_species AND b.year=i.year
        WHERE a.settlement IS NULL OR b.settlement IS NULL OR i.species=i.other_species
          OR i.species NOT IN ('Jade Stag','Cloud Crane','Glass Lynx','Amber Carp')
          OR i.other_species NOT IN ('Jade Stag','Cloud Crane','Glass Lynx','Amber Carp')
        LIMIT 5''', 'recorded species interactions lack a same-year habitat source for each participant'),
    Check('technique practice evidence', '''SELECT y.person,y.year,y.technique,y.mastery,y.power,y.root,y.coherence,
            y.efficiency,y.form_strain,y.foundation_strain,y.progress_gain,y.applied
        FROM technique_practice_years y JOIN techniques t ON t.id=y.technique
        LEFT JOIN ordinary_practice a ON a.person=y.person AND a.year=y.year
        LEFT JOIN technique_practice_calculations c ON c.person=y.person AND c.year=y.year
        WHERE y.mastery<15 OR y.year<(SELECT birth+14 FROM people WHERE id=y.person)
          OR y.coherence NOT BETWEEN 0 AND 100 OR y.efficiency NOT BETWEEN 0 AND 100
          OR y.form_strain NOT BETWEEN 0 AND 100
          OR (a.person IS NOT NULL AND (y.progress_gain<>a.method_gain OR y.foundation_strain<>a.strain))
          OR (c.person IS NOT NULL AND (a.person IS NULL OR c.potential<>1+y.mastery/18+y.power/5+c.affinity_match*2+(y.coherence+y.efficiency)/50
              OR y.progress_gain<>max(0,c.potential*c.compatibility_pct/100*a.days/a.desired_days-c.interference_penalty)
              OR y.foundation_strain<>max(0,(y.form_strain-35)/12)*a.days/a.desired_days))
          OR y.applied<>1 LIMIT 5''',
          'yearly technique practice does not reconcile with its saved form and training effect'),
    Check('process compiler history', '''SELECT c.design,c.year,c.status,c.issue,d.year
        FROM process_compile_checks c JOIN process_designs d ON d.id=c.design
        WHERE c.year<d.year OR (c.status='ready' AND c.issue<>'recipe accepted')
          OR (c.status='rejected' AND c.issue='recipe accepted') LIMIT 5''',
          'recipe compiler result has invalid chronology or a contradictory reason'),
    Check('production equipment custody', '''SELECT h.work,h.site,h.units,d.equipment,h.held_year,h.released_year,
            h.release_reason,w.status
        FROM process_equipment_holds h JOIN work_orders w ON w.id=h.work
        JOIN production_orders o ON o.work=h.work
        JOIN process_designs d ON d.id=o.design
        WHERE h.units<=0 OR h.units<>d.equipment OR h.site<>o.site OR h.held_year>w.due/365
          OR (h.released_year IS NULL AND w.status<>'active')
          OR (h.released_year IS NOT NULL AND w.status='active')
          OR (h.released_year IS NOT NULL AND h.released_year<h.held_year)
          OR (h.released_year IS NULL AND o.settled IS NOT NULL)
          OR (h.released_year IS NOT NULL AND o.settled IS NULL) LIMIT 5''',
          'reusable craft equipment is held across inactive work or has inconsistent settlement history'),
    Check('research season funding', '''SELECT c.project,c.year,c.institution,c.site,c.amount,
            c.treasury_before,c.treasury_after,c.outcome
        FROM research_season_costs c JOIN research_projects p ON p.id=c.project
        WHERE c.site<>p.site OR c.year<=p.opened
          OR (c.outcome='funded' AND c.treasury_before-c.treasury_after<>c.amount)
          OR (c.outcome='unfunded' AND (c.amount<=c.treasury_before
              OR c.treasury_before<>c.treasury_after))
          OR NOT EXISTS(SELECT 1 FROM research_partnership_seasons s
              WHERE s.project=c.project AND s.year=c.year
                AND s.outcome=CASE c.outcome WHEN 'funded' THEN 'evidence' ELSE 'unfunded' END)
          OR NOT EXISTS(SELECT 1 FROM (
              SELECT institution,started,ended FROM research_partnerships WHERE project=c.project
              UNION ALL
              SELECT institution,started,ended FROM research_partnership_history WHERE project=c.project
          ) t WHERE t.institution=c.institution AND t.started<c.year
              AND (t.ended IS NULL OR t.ended>=c.year))
        LIMIT 5''', 'research team season costs do not reconcile with treasury movement and team history'),
    Check('trial residue custody site', '''SELECT c.attempt,c.organization,o.home,i.site,c.since,c.released
        FROM trial_residue_custody c JOIN organizations o ON o.id=c.organization
        JOIN terrain_imprints i ON i.attempt=c.attempt
        WHERE o.home<>i.site OR (c.released IS NOT NULL AND c.released<c.since) LIMIT 5''',
          'trial residue custody is assigned away from its site or released before assignment'),
    Check('trial residue custody chronicle', '''SELECT c.attempt,c.organization,c.since,c.certainty
        FROM trial_residue_custody c JOIN breakthrough_attempts a ON a.id=c.attempt
        WHERE NOT EXISTS (SELECT 1 FROM events e WHERE e.year=c.since AND e.person=a.person
            AND e.kind=CASE c.certainty WHEN 'recorded' THEN 'residue_custody_assigned'
                ELSE 'residue_custody_reconstructed' END
            AND e.detail LIKE '%'||'organization #'||c.organization||'%'
            AND e.detail LIKE '%'||'residue #'||c.attempt||'%') LIMIT 5''',
          'trial residue custody has no matching dated assignment record'),
    Check('ruin discovery convergence', '''SELECT e.ruin,e.source_type,e.source_id,e.chance,e.roll,e.site,r.site
        FROM ruin_discovery_evidence e JOIN ruins r ON r.id=e.ruin
        WHERE e.site<>r.settlement OR e.year<r.discovered
          OR (e.certainty<>'unknown' AND e.roll>=e.chance)
          OR (e.source_type='spirit site' AND e.source_id<>r.site)
          OR (e.source_type='settlement qi' AND e.source_id<>r.settlement)
          OR (e.source_type='geomantic survey' AND NOT EXISTS(
              SELECT 1 FROM geomantic_surveys g WHERE g.settlement=e.site AND g.year=e.source_id))
          OR (e.source_type='terrain imprint' AND NOT EXISTS(
              SELECT 1 FROM terrain_imprints i WHERE i.attempt=e.source_id AND i.site=e.site
                  AND i.formed<=e.year))
          OR (e.source_type='celestial observation' AND NOT EXISTS(
              SELECT 1 FROM sky_observations o WHERE o.settlement=e.site AND o.year=e.source_id))
          OR ((e.source_type='legacy unknown')<>(e.certainty='unknown')) LIMIT 5''',
          'ruin discovery evidence does not match its site, date, source records or successful roll'),
    Check('ruin discovery local notice', '''SELECT r.id,r.settlement,r.discovered,e.id
        FROM ruins r LEFT JOIN events e ON e.kind='ruin_discovered'
            AND e.year=r.discovered AND e.detail LIKE '%'||'Ruin #'||r.id||' recorded%'
        WHERE EXISTS(SELECT 1 FROM ruin_discovery_evidence d
                WHERE d.ruin=r.id AND d.certainty='recorded')
          AND (e.id IS NULL OR NOT EXISTS(
            SELECT 1 FROM news_notices n WHERE n.event=e.id AND n.origin=r.settlement))
        LIMIT 5''', 'discovered ruin has no local public notice for downstream courier delivery'),
    Check('spirit site discovery local notice', '''SELECT e.id,e.year,e.detail
        FROM events e WHERE e.kind='spirit_site_discovered'
          AND e.detail LIKE '%local courier notice posted'
          AND NOT EXISTS(SELECT 1 FROM news_notices n WHERE n.event=e.id
              AND n.subject='discovery'
              AND e.detail LIKE '%'||'settlement #'||n.origin||'; local courier notice posted')
        LIMIT 5''', 'discovered spirit site has no local notice for downstream courier delivery'),
    Check('formation failure local notice', '''SELECT e.id,e.year,e.detail
        FROM events e WHERE e.kind='formation_failed' AND e.detail LIKE '%; local notice posted'
          AND NOT EXISTS(SELECT 1 FROM news_notices n WHERE n.event=e.id
              AND n.subject='public works'
              AND e.detail LIKE '%'||'settlement #'||n.origin||'; local notice posted')
        LIMIT 5''', 'failed settlement formation has no matching local notice'),
    Check('civil defense failure local notice', '''SELECT e.id,e.year,e.detail
        FROM events e WHERE e.kind='civil_defense_failed' AND e.detail LIKE '%; local notice posted'
          AND NOT EXISTS(SELECT 1 FROM news_notices n WHERE n.event=e.id
              AND n.subject='public works'
              AND e.detail LIKE '%'||'settlement #'||n.origin||'; local notice posted')
        LIMIT 5''', 'failed civil defense has no matching local notice'),
    Check('lost technique recovery notice', '''SELECT e.id,e.year,e.detail
        FROM events e WHERE e.kind='technique_lost'
          AND e.detail LIKE '%last recorded at settlement #%'
          AND NOT EXISTS(SELECT 1 FROM news_notices n WHERE n.event=e.id
              AND n.subject='lost knowledge'
              AND e.detail LIKE '%'||'last recorded at settlement #'||n.origin||' after holder #%') LIMIT 5''',
          'a locally traceable technique loss has no notice to support rediscovery'),
    Check('observer signal timing and threshold', '''SELECT s.id,s.year,w.created,w.comparator,w.threshold,s.value
        FROM watch_signals s JOIN observer_watches w ON w.id=s.watch
        WHERE s.year<w.created OR CASE w.comparator
            WHEN '>' THEN NOT(s.value>w.threshold) WHEN '>=' THEN NOT(s.value>=w.threshold)
            WHEN '=' THEN NOT(s.value=w.threshold) WHEN '!=' THEN NOT(s.value<>w.threshold)
            WHEN '<=' THEN NOT(s.value<=w.threshold) WHEN '<' THEN NOT(s.value<w.threshold)
            ELSE 1 END LIMIT 5''',
          'observer watch signal predates its watch or failed its configured threshold'),
    Check('civil collections', '''SELECT c.id,c.collected,coalesce(sum(r.amount),0) FROM civil_cases c
        LEFT JOIN restitution_payments r ON r.case_id=c.id GROUP BY c.id
        HAVING c.collected<>coalesce(sum(r.amount),0) LIMIT 5''', 'case collections differ from restitution records'),
    Check('caravan endpoints', '''SELECT c.id,c.seller,c.buyer FROM caravan_contracts c
        WHERE c.seller<>(SELECT r.settlement FROM caravan_route r WHERE r.contract=c.id ORDER BY r.ordinal LIMIT 1)
            OR c.buyer<>(SELECT r.settlement FROM caravan_route r WHERE r.contract=c.id ORDER BY r.ordinal DESC LIMIT 1)
            OR NOT EXISTS (SELECT 1 FROM caravan_route r WHERE r.contract=c.id) LIMIT 5''',
          'freight route endpoints differ from its contract'),
    Check('reservation revision chain', '''SELECT c.reservation,c.tick,c.prior_due,c.due,r.started,r.due
        FROM practice_reservation_changes c JOIN practice_reservations r ON r.id=c.reservation
        WHERE c.tick<r.started OR c.due<=c.tick OR c.prior_due<=r.started
           OR c.tick<(SELECT p.tick FROM practice_reservation_changes p
                WHERE p.reservation=c.reservation AND p.id<c.id ORDER BY p.id DESC LIMIT 1)
           OR c.due<>(SELECT n.prior_due FROM practice_reservation_changes n
                WHERE n.reservation=c.reservation AND n.id>c.id ORDER BY n.id LIMIT 1)
        LIMIT 5''', 'reservation deadline revisions do not form a valid chronological chain'),
    Check('reservation current deadline', '''SELECT r.id,r.due,c.due FROM practice_reservations r
        JOIN practice_reservation_changes c ON c.reservation=r.id
        WHERE c.id=(SELECT max(n.id) FROM practice_reservation_changes n WHERE n.reservation=r.id)
          AND r.due<>c.due LIMIT 5''', 'a reservation deadline differs from its latest revision'),
    Check('research review evidence snapshot', '''SELECT r.project,r.year,r.evidence,
            (SELECT count(*) FROM research_evidence e WHERE e.project=r.project AND e.year<=r.year)
        FROM research_reviews r
        WHERE r.evidence<>(SELECT count(*) FROM research_evidence e
            WHERE e.project=r.project AND e.year<=r.year) LIMIT 5''',
          'research review observation totals differ from evidence available at review time'),
    Check('research project review state', '''SELECT p.id,p.state,r.decision,p.result
        FROM research_projects p LEFT JOIN research_reviews r ON r.project=p.id
        WHERE p.state IN ('completed','stalled')
          AND (r.project IS NULL OR (p.state='completed' AND (r.decision<>'codify' OR p.result IS NULL))
            OR (p.state='stalled' AND p.result IS NOT NULL)) LIMIT 5''',
          'closed research outcome does not match its recorded review'),
    Check('research evidence membership dates', '''SELECT e.project,e.person,e.year,m.joined,m.departed
        FROM research_evidence e LEFT JOIN research_members m
          ON m.project=e.project AND m.person=e.person AND m.joined<=e.year
             AND (m.departed IS NULL OR m.departed>=e.year)
        WHERE m.person IS NULL LIMIT 5''',
          'research evidence was submitted outside the contributor membership dates'),
    Check('active reservation owner alignment', '''WITH work_participants(work,person,slot) AS (
          SELECT id,actor,slot FROM work_orders WHERE status='active'
          UNION ALL SELECT work,pupil,'instruction' FROM local_technique_lessons WHERE closed_tick IS NULL
          UNION ALL SELECT work,student,'instruction' FROM architecture_lessons WHERE closed IS NULL
          UNION ALL SELECT work,student,'instruction' FROM craft_lessons WHERE closed IS NULL
          UNION ALL SELECT work,peer,'instruction' FROM colloquia WHERE closed IS NULL
          UNION ALL SELECT work,pupil,'instruction' FROM school_tutoring WHERE closed IS NULL
          UNION ALL SELECT work,teacher,'instruction' FROM technique_replications WHERE closed_tick IS NULL AND teacher IS NOT NULL
          UNION ALL SELECT work,patient,'inner practice' FROM spiritual_appointments WHERE closed IS NULL
          UNION ALL SELECT work,person,'inner practice' FROM group_places WHERE accepted=1 AND ended IS NULL
        ) SELECT r.id,r.person,r.owner_type,r.owner_id FROM practice_reservations r
        LEFT JOIN work_orders w ON r.owner_type='work' AND w.id=r.owner_id
        LEFT JOIN cultivation_regimens c ON r.owner_type='regimen' AND c.id=r.owner_id
        LEFT JOIN secluded_studies d ON r.owner_type='seclusion' AND d.id=r.owner_id
        LEFT JOIN expedition_members m ON r.owner_type='expedition' AND m.expedition=r.owner_id
            AND m.person=r.person AND m.released IS NULL
        LEFT JOIN expeditions e ON e.id=r.owner_id
        LEFT JOIN study_journeys j ON r.owner_type='journey' AND j.id=r.owner_id
        LEFT JOIN research_partnerships p ON r.owner_type='research' AND p.project=r.owner_id
        WHERE r.released IS NULL AND (
            (r.owner_type='work' AND (w.id IS NULL OR w.status<>'active' OR NOT EXISTS (
                SELECT 1 FROM work_participants p WHERE p.work=r.owner_id AND p.person=r.person AND p.slot=r.slot)))
            OR (r.owner_type='regimen' AND (c.id IS NULL OR c.person<>r.person OR c.ended IS NOT NULL OR r.slot<>'inner practice'))
            OR (r.owner_type='seclusion' AND (d.id IS NULL OR d.person<>r.person OR d.ended IS NOT NULL OR r.slot<>'inner practice'))
            OR (r.owner_type='expedition' AND (m.person IS NULL OR e.ended IS NOT NULL OR r.slot<>'expedition travel'))
            OR (r.owner_type='journey' AND (j.id IS NULL OR j.person<>r.person OR j.ended IS NOT NULL OR r.slot<>'journey travel'))
            OR (r.owner_type='research' AND (p.project IS NULL OR p.ended IS NOT NULL
                OR r.slot<>'research' OR r.person NOT IN (p.mentor,p.apprentice)))
        ) LIMIT 5''', 'active time reservations do not match their live owning activity'),
    Check('active research reservation owner', '''SELECT r.id,r.owner_id FROM practice_reservations r
        LEFT JOIN research_partnerships p ON p.project=r.owner_id
        WHERE r.owner_type='research' AND r.released IS NULL
          AND (p.project IS NULL OR p.ended IS NOT NULL) LIMIT 5''',
          'active research reservations have no active partnership'),
    Check('research partnership reservation pair', '''SELECT p.project,p.mentor,p.apprentice
        FROM research_partnerships p JOIN research_projects q ON q.id=p.project
        JOIN settlements s ON s.id=q.site
        WHERE p.ended IS NULL AND q.state='open' AND s.shortage=0
          AND NOT EXISTS(SELECT 1 FROM illness_episodes i WHERE i.person=p.mentor AND i.resolved IS NULL)
          AND NOT EXISTS(SELECT 1 FROM illness_episodes i WHERE i.person=p.apprentice AND i.resolved IS NULL)
          AND (NOT EXISTS(SELECT 1 FROM practice_reservations r WHERE r.person=p.mentor
                    AND r.slot='research' AND r.owner_type='research' AND r.owner_id=p.project AND r.released IS NULL)
            OR NOT EXISTS(SELECT 1 FROM practice_reservations r WHERE r.person=p.apprentice
                    AND r.slot='research' AND r.owner_type='research' AND r.owner_id=p.project AND r.released IS NULL))
        LIMIT 5''', 'an available research pair is missing one or both time reservations'),
    Check('research apprenticeship alignment', '''SELECT p.project,p.mentor,p.apprentice,p.apprenticeship,a.mentor,a.settlement,q.site
        FROM research_partnerships p JOIN research_projects q ON q.id=p.project
        LEFT JOIN apprenticeships a ON a.student=p.apprentice AND a.ended IS NULL
        WHERE p.ended IS NULL AND (a.student IS NULL OR a.mentor<>p.mentor
            OR a.settlement<>q.site OR p.apprenticeship<>p.apprentice)
        LIMIT 5''', 'active research teams lack the matching local mentor-apprentice relationship'),
    Check('research cycle chronology', '''SELECT h.project,h.started,h.ended,p.started,p.ended
        FROM research_partnership_history h JOIN research_partnerships p ON p.project=h.project
        WHERE h.ended<h.started OR h.started>=p.started
           OR EXISTS(SELECT 1 FROM research_partnership_history n WHERE n.project=h.project
                AND n.started<h.started AND n.ended>=h.started)
        LIMIT 5''', 'research team cycles overlap or are out of chronological order'),
    Check('research season team attribution', '''SELECT s.project,s.year,s.mentor,s.apprentice
        FROM research_partnership_seasons s JOIN research_partnerships p ON p.project=s.project
        WHERE NOT ((s.mentor=p.mentor AND s.apprentice=p.apprentice
                    AND s.year>=p.started AND (p.ended IS NULL OR s.year<=p.ended))
            OR EXISTS(SELECT 1 FROM research_partnership_history h WHERE h.project=s.project
                AND h.mentor=s.mentor AND h.apprentice=s.apprentice
                AND s.year>=h.started AND s.year<=h.ended))
        LIMIT 5''', 'research seasons do not belong to a recorded team cycle'),
    Check('world day clock', '''SELECT CAST((SELECT value FROM meta WHERE key='year') AS INTEGER),
            CAST((SELECT value FROM meta WHERE key='day_tick') AS INTEGER)
        WHERE CAST((SELECT value FROM meta WHERE key='day_tick') AS INTEGER)<
                CAST((SELECT value FROM meta WHERE key='year') AS INTEGER)*365
           OR CAST((SELECT value FROM meta WHERE key='day_tick') AS INTEGER)>=
                (CAST((SELECT value FROM meta WHERE key='year') AS INTEGER)+1)*365 LIMIT 5''',
          'world year and within-year event clock disagree'),
    Check('overdue pending event', '''SELECT id,kind,due_tick FROM scheduled_events
        WHERE state='pending' AND due_tick<CAST((SELECT value FROM meta WHERE key='day_tick') AS INTEGER)
        LIMIT 5''', 'pending events were left behind the committed world clock'),
    Check('rumor version coverage', '''SELECT t.notice,t.settlement,t.confidence,t.received,v.id
        FROM town_news t LEFT JOIN rumor_versions v ON v.notice=t.notice
            AND v.settlement=t.settlement AND v.current=1
        WHERE v.id IS NULL LIMIT 5''',
          'a settlement notice has no current retelling record'),
    Check('notice origin delivery', '''SELECT n.id,n.origin,n.published,n.expires,t.received,t.hops
        FROM news_notices n LEFT JOIN town_news t ON t.notice=n.id AND t.settlement=n.origin
        WHERE n.expires<n.published OR t.notice IS NULL OR t.received<>n.published OR t.hops<>0
        LIMIT 5''', 'a public notice lacks its dated origin-town record'),
    Check('courier timing and delivery', '''SELECT c.notice,c.sender,c.recipient,c.departed,c.due,c.arrived,n.expires
        FROM news_couriers c JOIN news_notices n ON n.id=c.notice
        WHERE c.due<c.departed OR (c.arrived IS NOT NULL AND c.arrived<c.due)
           OR (c.arrived IS NOT NULL AND c.arrived<=n.expires AND NOT EXISTS(
               SELECT 1 FROM town_news t WHERE t.notice=c.notice AND t.settlement=c.recipient))
        LIMIT 5''', 'courier timing or a successful in-time delivery is not reflected in town news'),
    Check('captured courier wording', '''SELECT notice,sender,recipient,headline,mutation FROM news_couriers
        WHERE headline IS NULL OR mutation IS NULL LIMIT 5''',
          'a courier record does not preserve the wording sent'),
    Check('current rumor version', '''SELECT v.notice,v.settlement,v.confidence,t.confidence,v.received,t.received
        FROM rumor_versions v JOIN town_news t ON t.notice=v.notice AND t.settlement=v.settlement
        WHERE v.current=1 AND (v.confidence<>t.confidence OR v.received<>t.received) LIMIT 5''',
          'current rumor text differs from the public notice confidence or arrival record'),
    Check('rumor parent lineage', '''SELECT v.id,v.notice,v.source_settlement,p.notice,p.settlement
        FROM rumor_versions v LEFT JOIN rumor_versions p ON p.id=v.parent
        WHERE v.parent IS NOT NULL AND (p.id IS NULL OR p.notice<>v.notice
            OR p.settlement<>v.source_settlement) LIMIT 5''',
          'rumor retelling does not descend from the recorded sender version'),
    Check('courier rumor snapshot', '''SELECT c.notice,c.sender,c.recipient,c.departed,c.source_version,
            v.notice,v.settlement,v.received
        FROM news_couriers c LEFT JOIN rumor_versions v ON v.id=c.source_version
        WHERE c.source_version IS NOT NULL AND (v.id IS NULL OR v.notice<>c.notice
            OR v.settlement<>c.sender OR v.received>c.departed) LIMIT 5''',
          'courier snapshot points to a different notice, sender town, or future rumor version'),
    Check('event cause chronology', '''SELECT c.event,c.parent,c.requested_tick,e.due_tick,p.due_tick,e.created_tick
        FROM event_causes c JOIN scheduled_events e ON e.id=c.event
        JOIN scheduled_events p ON p.id=c.parent
        WHERE e.due_tick<p.due_tick OR e.created_tick<p.due_tick
           OR c.requested_tick<e.created_tick LIMIT 5''',
          'scheduled consequences precede their cause or creation time'),
    Check('event dispatch state', '''SELECT id,kind,state,due_tick,processed_tick,attempts,last_error
        FROM scheduled_events
        WHERE (state='processed' AND (processed_tick IS NULL OR processed_tick<due_tick))
           OR (state='failed' AND (attempts=0 OR last_error IS NULL))
           OR (state IN ('pending','cancelled') AND processed_tick IS NOT NULL)
        LIMIT 5''', 'scheduled event status fields do not reconcile'),
    Check('event failure attempts', '''SELECT e.id,e.attempts,count(f.attempt)
        FROM scheduled_events e LEFT JOIN event_failures f ON f.event=e.id
        GROUP BY e.id HAVING count(f.attempt)>e.attempts LIMIT 5''',
          'event failure history contains more attempts than the event record'),
    Check('recurring event ownership', '''SELECT e.id,e.series_id,s.id,e.kind,s.kind
        FROM scheduled_events e LEFT JOIN event_series s ON s.id=e.series_id
        WHERE (e.series_id IS NOT NULL AND (s.id IS NULL OR e.kind<>s.kind))
           OR (e.series_id IS NULL AND e.dedupe_key LIKE 'series:%') LIMIT 5''',
          'recurring occurrence identity differs from its series'),
    Check('recurring series counts', '''SELECT s.id,s.completed_occurrences,
            (SELECT count(*) FROM scheduled_events e WHERE e.series_id=s.id AND e.state='processed')
        FROM event_series s
        WHERE s.completed_occurrences<>(SELECT count(*) FROM scheduled_events e
            WHERE e.series_id=s.id AND e.state='processed') LIMIT 5''',
          'recurring-series completion totals differ from processed occurrences'),
    Check('ongoing expeditions', '''SELECT m.expedition,m.person FROM expedition_members m
        JOIN expeditions e ON e.id=m.expedition
        WHERE m.released IS NULL AND e.ended IS NOT NULL LIMIT 5''', 'completed expeditions retain active participants'),
    Check('recorded illness', '''SELECT e.id,e.person FROM illness_episodes e JOIN people p ON p.id=e.person
        WHERE e.resolved IS NULL AND p.death IS NOT NULL LIMIT 5''', 'unresolved illness belongs to a deceased person'),
    Check('school enrollment', '''SELECT e.school,e.person FROM school_enrollment e JOIN schools s ON s.id=e.school
        JOIN people p ON p.id=e.person
        WHERE e.departed IS NULL AND (s.closed IS NOT NULL OR p.death IS NOT NULL OR p.home<>s.settlement) LIMIT 5''',
          'active student is absent or attached to a closed school'),
    Check('lease ownership', '''SELECT l.plot,l.household FROM land_leases l JOIN farm_plots p ON p.id=l.plot
        JOIN households h ON h.id=l.household
        WHERE l.ended IS NULL AND h.home<>p.settlement LIMIT 5''', 'an active lease belongs to a household that moved'),
    Check('restoration research evidence', '''SELECT e.project,e.source_id FROM research_evidence e
        WHERE e.source_type='habitat restoration'
          AND NOT EXISTS (SELECT 1 FROM restoration_projects r WHERE r.id=e.source_id) LIMIT 5''',
          'habitat restoration research evidence references a missing restoration project'),
    Check('settled auction integrity', '''SELECT id,reserve_price,winning_bid FROM auctions
        WHERE status='settled' AND (winner_settlement IS NULL OR winning_bid IS NULL OR winning_bid<reserve_price) LIMIT 5''',
          'settled auction is missing winner or closed below reserve'),
    Check('encounter witness links', '''SELECT w.encounter,w.person FROM encounter_witnesses w
        LEFT JOIN spiritual_encounters e ON e.id=w.encounter
        WHERE e.id IS NULL LIMIT 5''',
          'encounter witness references a missing encounter'),
    Check('principle self equivalence', '''SELECT id,independent_of FROM discovered_principles
        WHERE independent_of=id LIMIT 5''',
          'discovered principle marks itself as an independent equivalent'),
    Check('style practitioner links', '''SELECT sp.style,sp.person FROM style_practitioners sp
        LEFT JOIN personal_styles ps ON ps.id=sp.style
        WHERE ps.id IS NULL LIMIT 5''',
          'style practitioner record references a missing personal style'),
    Check('news event links', '''SELECT n.id,n.event FROM news_notices n
        LEFT JOIN events e ON e.id=n.event
        WHERE n.event IS NOT NULL AND e.id IS NULL LIMIT 5''',
          'news notice references a missing event'),
    Check('election winner candidacy', '''SELECT e.id,e.winner FROM municipal_elections e
        WHERE e.winner IS NOT NULL AND NOT EXISTS (
            SELECT 1 FROM municipal_candidates c WHERE c.election=e.id AND c.person=e.winner
        ) LIMIT 5''',
          'municipal election winner is missing from its candidate slate'),
    Check('puppet custody integrity', '''SELECT id,owner_person,owner_org FROM spiritual_puppets
        WHERE status<>'decommissioned' AND owner_person IS NULL AND owner_org IS NULL LIMIT 5''',
          'active spiritual puppet has no custodian'),
    Check('puppet assignment role integrity', '''SELECT a.id,a.puppet,a.task_role,p.role FROM puppet_assignments a
        JOIN spiritual_puppets p ON p.id=a.puppet WHERE a.task_role<>p.role LIMIT 5''',
          'puppet assignment asks the unit to execute a role outside its blueprint'),
    Check('puppet controller bandwidth', '''SELECT controller,year,count(*) AS used,max(command_slot) AS slot
        FROM puppet_assignments WHERE outcome IN ('assigned','completed') GROUP BY controller,year
        HAVING controller IS NULL OR used>(SELECT command_bandwidth FROM puppet_controllers c WHERE c.id=controller)
            OR slot>used LIMIT 5''',
          'puppet controller allocation exceeds its finite command bandwidth'),
    Check('puppet component recovery', '''SELECT p.id,p.status,coalesce(sum(l.recovered_ore),0),e.ore
        FROM spiritual_puppets p JOIN puppet_component_ledger l ON l.puppet=p.id
        JOIN settlement_economy e ON e.settlement=p.settlement WHERE l.action='salvage'
        GROUP BY p.id HAVING p.status<>'decommissioned' LIMIT 5''',
          'construct salvage ledger exists for a construct that was not retired'),
    Check('spiritual art bounds', '''SELECT id,remaining,quantity FROM spiritual_art_works
        WHERE remaining<0 OR remaining>quantity LIMIT 5''',
          'spiritual art work stock is out of bounds'),
    Check('everyday ritual host links', '''SELECT r.id,r.host FROM everyday_rituals r
        LEFT JOIN people p ON p.id=r.host WHERE p.id IS NULL LIMIT 5''',
          'everyday ritual references a missing host'),
    Check('karma balance consistency', '''SELECT b.person,b.net,b.merit-b.burden FROM karma_balances b
        WHERE b.net<>b.merit-b.burden LIMIT 5''',
          'karma net balance disagrees with merit minus burden'),
    Check('beast bond links', '''SELECT x.id,x.beast,x.handler FROM beast_bonds x
        LEFT JOIN spirit_beasts b ON b.id=x.beast
        LEFT JOIN people p ON p.id=x.handler
        WHERE b.id IS NULL OR p.id IS NULL LIMIT 5''',
          'beast bond references a missing beast or handler'),
    Check('standard adoption links', '''SELECT a.standard,a.settlement FROM standard_adoptions a
        LEFT JOIN technical_standards t ON t.id=a.standard
        WHERE t.id IS NULL LIMIT 5''',
          'standard adoption references a missing standard'),
    Check('byproduct stock bounds', '''SELECT id,remaining,units FROM tribulation_byproducts
        WHERE remaining<0 OR remaining>units LIMIT 5''',
          'tribulation byproduct remaining stock is out of bounds'),
    Check('secret domain layer bounds', '''SELECT id,layers_cleared,stability FROM secret_domains
        WHERE layers_cleared<0 OR layers_cleared>4 OR stability<0 OR stability>100 LIMIT 5''',
          'secret domain layer or stability value is out of bounds'),
    Check('oral tradition fidelity bounds', '''SELECT id,fidelity FROM oral_traditions
        WHERE fidelity<0 OR fidelity>100 LIMIT 5''',
          'oral tradition fidelity is out of bounds'),
    Check('unorthodox taint bounds', '''SELECT tradition,person,taint FROM unorthodox_practitioners
        WHERE taint<0 OR taint>100 LIMIT 5''',
          'unorthodox practitioner taint is out of bounds'),
    Check('spatial node stability bounds', '''SELECT id,stability FROM spatial_nodes
        WHERE stability<0 OR stability>100 LIMIT 5''',
          'spatial node stability is out of bounds'),
    Check('translation accuracy bounds', '''SELECT id,accuracy FROM scripture_translations
        WHERE accuracy<10 OR accuracy>100 LIMIT 5''',
          'scripture translation accuracy is out of bounds'),
    Check('deep seclusion identity bounds', '''SELECT id,identity_score FROM deep_seclusions
        WHERE identity_score<0 OR identity_score>100 LIMIT 5''',
          'deep seclusion identity score is out of bounds'),
    Check('ancestral legacy shrine bounds', '''SELECT id,shrine_condition FROM ancestral_legacies
        WHERE shrine_condition<0 OR shrine_condition>100 LIMIT 5''',
          'ancestral legacy shrine condition is out of bounds'),
    Check('spirit terrace soil qi bounds', '''SELECT id,soil_qi FROM spirit_terraces
        WHERE soil_qi<0 OR soil_qi>100 LIMIT 5''',
          'spirit terrace soil qi is out of bounds'),
    Check('residual will cohesion bounds', '''SELECT id,cohesion FROM residual_wills
        WHERE cohesion<0 OR cohesion>100 LIMIT 5''',
          'residual will cohesion is out of bounds'),
    Check('sect alliance trust bounds', '''SELECT id,trust FROM sect_alliances
        WHERE trust<0 OR trust>100 LIMIT 5''',
          'sect alliance trust is out of bounds'),
    Check('guild charter reserve bounds', '''SELECT id,guarantee_reserve,trust_rating FROM guild_charters
        WHERE guarantee_reserve<0 OR trust_rating<0 OR trust_rating>100 LIMIT 5''',
          'guild charter reserve or trust is out of bounds'),
    Check('alchemy lineage bounds', '''SELECT id,potency,stability FROM alchemy_lineages
        WHERE potency<10 OR potency>100 OR stability<10 OR stability>100 LIMIT 5''',
          'alchemy lineage potency or stability is out of bounds'),
    Check('talisman school bounds', '''SELECT id,efficiency,durability FROM talisman_schools
        WHERE efficiency<10 OR efficiency>100 OR durability<10 OR durability>100 LIMIT 5''',
          'talisman school efficiency or durability is out of bounds'),
    Check('blueprint install bounds', '''SELECT id,condition FROM blueprint_installations
        WHERE condition<0 OR condition>100 LIMIT 5''',
          'formation blueprint installation condition is out of bounds'),
    Check('masterwork quality bounds', '''SELECT id,quality,resonance FROM forged_masterworks
        WHERE quality<1 OR quality>100 OR resonance<0 OR resonance>100 LIMIT 5''',
          'forged masterwork quality or resonance is out of bounds'),
    Check('clinical protocol bounds', '''SELECT id,efficacy_rating,adverse_rate FROM clinical_protocols
        WHERE efficacy_rating<10 OR efficacy_rating>100 OR adverse_rate<0 OR adverse_rate>50 LIMIT 5''',
          'clinical protocol efficacy or adverse rate is out of bounds'),
    Check('divination calibration bounds', '''SELECT id,calibration FROM divination_instruments
        WHERE calibration<10 OR calibration>100 LIMIT 5''',
          'divination instrument calibration is out of bounds'),
    Check('martial curriculum counts', '''SELECT id,enrolled_total,graduated_total FROM martial_curricula
        WHERE graduated_total>enrolled_total LIMIT 5''',
          'martial curriculum graduated count exceeds enrolled total'),
    Check('rare phenomenon years', '''SELECT id,start_year,end_year FROM rare_phenomena
        WHERE end_year<start_year LIMIT 5''',
          'rare phenomenon ends before it starts'),
    Check('merchant caravan endpoints', '''SELECT id,origin,destination FROM merchant_caravans
        WHERE origin=destination LIMIT 5''',
          'merchant caravan has identical origin and destination'),
    Check('innate gift expression bounds', '''SELECT id,expression FROM innate_gifts
        WHERE expression<1 OR expression>100 LIMIT 5''',
          'innate gift expression is out of bounds'),
    Check('public work progress bounds', '''SELECT id,progress,condition FROM public_works
        WHERE progress<0 OR progress>100 OR condition<0 OR condition>100 LIMIT 5''',
          'public work progress or condition is out of bounds'),
    Check('academy prestige bounds', '''SELECT id,endowment,prestige FROM scholarly_academies
        WHERE endowment<0 OR prestige<0 OR prestige>100 LIMIT 5''',
          'scholarly academy endowment or prestige is out of bounds'),
    Check('dao debate speakers', '''SELECT id,first_speaker,second_speaker FROM dao_debates
        WHERE first_speaker=second_speaker LIMIT 5''',
          'dao debate lists identical speakers'),
    Check('ecological ledger bounds', '''SELECT settlement,resource,reserve,pollution FROM ecological_ledgers
        WHERE reserve<0 OR reserve>100 OR pollution<0 OR pollution>100 LIMIT 5''',
          'ecological ledger reserve or pollution is out of bounds'),
    Check('festival calendar quality', '''SELECT id,quality FROM festival_calendar
        WHERE quality<10 OR quality>100 LIMIT 5''',
          'festival calendar quality is out of bounds'),
    Check('family chronicle prestige', '''SELECT id,prestige FROM family_chronicles
        WHERE prestige<0 OR prestige>100 LIMIT 5''',
          'family chronicle prestige is out of bounds'),
    Check('law codex compliance', '''SELECT id,compliance FROM law_codices
        WHERE compliance<0 OR compliance>100 LIMIT 5''',
          'law codex compliance is out of bounds'),
    Check('courier relay counts', '''SELECT id,dispatches_total,delivered_total FROM courier_relays
        WHERE delivered_total>dispatches_total LIMIT 5''',
          'courier relay delivered count exceeds dispatches'),
    Check('scriptorium condition bounds', '''SELECT id,condition FROM sect_scriptoria
        WHERE condition<0 OR condition>100 LIMIT 5''',
          'sect scriptorium condition is out of bounds'),
    Check('climate anomaly years', '''SELECT id,start_year,end_year FROM climate_anomalies
        WHERE end_year<start_year LIMIT 5''',
          'climate anomaly ends before it starts'),
    Check('price index bounds', '''SELECT settlement,year,grain_index FROM market_price_indexes
        WHERE grain_index<20 OR grain_index>400 LIMIT 5''',
          'market price index grain value is out of bounds'),
    Check('meridian diagram accuracy', '''SELECT id,accuracy FROM meridian_diagrams
        WHERE accuracy<15 OR accuracy>100 LIMIT 5''',
          'meridian diagram accuracy is out of bounds'),
    Check('irrigation silt bounds', '''SELECT id,silt,condition FROM irrigation_networks
        WHERE silt<0 OR silt>100 OR condition<0 OR condition>100 LIMIT 5''',
          'irrigation network silt or condition is out of bounds'),
    Check('dialect divergence bounds', '''SELECT settlement,divergence FROM settlement_dialects
        WHERE divergence<0 OR divergence>100 LIMIT 5''',
          'settlement dialect divergence is out of bounds'),
    Check('tempered vessel bounds', '''SELECT person,layer,capacity,wear FROM tempered_vessels
        WHERE capacity<1 OR capacity>200 OR wear<0 OR wear>100 LIMIT 5''',
          'tempered vessel capacity or wear is out of bounds'),
    Check('commodity work reserve bounds', '''SELECT id,reserve FROM commodity_works
        WHERE reserve<0 OR reserve>100 LIMIT 5''',
          'commodity work reserve is out of bounds'),
    Check('charity hall fund bounds', '''SELECT id,fund FROM charity_halls
        WHERE fund<0 LIMIT 5''',
          'charity hall fund is negative'),
    Check('dao treatise clarity bounds', '''SELECT id,clarity FROM dao_treatises
        WHERE clarity<15 OR clarity>100 LIMIT 5''',
          'dao treatise clarity is out of bounds'),
    Check('river barge hull bounds', '''SELECT id,hull FROM river_barges
        WHERE hull<0 OR hull>100 LIMIT 5''',
          'river barge hull condition is out of bounds'),
    Check('troupe visit reception bounds', '''SELECT id,reception FROM traveling_troupe_visits
        WHERE reception<1 OR reception>100 LIMIT 5''',
          'traveling troupe visit reception is out of bounds'),
    Check('sect relic condition bounds', '''SELECT id,condition,prestige FROM sect_relics
        WHERE condition<0 OR condition>100 OR prestige<0 OR prestige>100 LIMIT 5''',
          'sect relic condition or prestige is out of bounds'),
    Check('teahouse revenue bounds', '''SELECT id,revenue_total FROM local_teahouses
        WHERE revenue_total<0 LIMIT 5''',
          'local teahouse revenue is negative'),
    Check('mineral vein reserve bounds', '''SELECT id,reserve FROM mineral_veins
        WHERE reserve<0 OR reserve>100 LIMIT 5''',
          'mineral vein reserve is out of bounds'),
    Check('meditation hall condition bounds', '''SELECT id,resonance,condition FROM meditation_halls
        WHERE resonance<0 OR resonance>100 OR condition<0 OR condition>100 LIMIT 5''',
          'meditation hall resonance or condition is out of bounds'),
    Check('paper mill quality bounds', '''SELECT id,quality,condition FROM paper_mills
        WHERE quality<10 OR quality>100 OR condition<0 OR condition>100 LIMIT 5''',
          'paper mill quality or condition is out of bounds'),
    Check('boundary marker condition bounds', '''SELECT id,condition FROM boundary_markers
        WHERE condition<0 OR condition>100 LIMIT 5''',
          'boundary marker condition is out of bounds'),
    Check('sect infirmary readiness bounds', '''SELECT id,herb_stock,readiness FROM sect_infirmaries
        WHERE herb_stock<0 OR readiness<0 OR readiness>100 LIMIT 5''',
          'sect infirmary herb stock or readiness is out of bounds'),
    Check('herb garden fertility bounds', '''SELECT id,fertility FROM herb_gardens
        WHERE fertility<0 OR fertility>100 LIMIT 5''',
          'herb garden fertility is out of bounds'),
    Check('watch garrison readiness bounds', '''SELECT id,readiness,morale FROM watch_garrisons
        WHERE readiness<0 OR readiness>100 OR morale<0 OR morale>100 LIMIT 5''',
          'watch garrison readiness or morale is out of bounds'),
    Check('body tempering bounds', '''SELECT id,stage,conditioning,strain FROM body_tempering_regimens
        WHERE stage<1 OR stage>5 OR conditioning<0 OR conditioning>100 OR strain<0 OR strain>100 LIMIT 5''',
          'body tempering stage, conditioning, or strain is out of bounds'),
    Check('timber yard reserve bounds', '''SELECT id,grove_reserve,seasoning_quality FROM timber_yards
        WHERE grove_reserve<0 OR grove_reserve>100 OR seasoning_quality<10 OR seasoning_quality>100 LIMIT 5''',
          'timber yard reserve or quality is out of bounds'),
    Check('river flood bounds', '''SELECT id,crest_level,levee_integrity FROM river_flood_events
        WHERE crest_level<1 OR crest_level>5 OR levee_integrity<0 OR levee_integrity>100 LIMIT 5''',
          'river flood crest or levee integrity is out of bounds'),
    Check('dao pavilion clarity bounds', '''SELECT id,stele_clarity,condition FROM dao_pavilions
        WHERE stele_clarity<0 OR stele_clarity>100 OR condition<0 OR condition>100 LIMIT 5''',
          'dao pavilion clarity or condition is out of bounds'),
    Check('kiln work integrity bounds', '''SELECT id,quality,integrity FROM kiln_works
        WHERE quality<10 OR quality>100 OR integrity<0 OR integrity>100 LIMIT 5''',
          'kiln work quality or integrity is out of bounds'),
    Check('tribunal trust bounds', '''SELECT id,trust FROM tribunal_benches
        WHERE trust<0 OR trust>100 LIMIT 5''',
          'tribunal bench trust is out of bounds'),
    Check('granary stock bounds', '''SELECT id,grain_stock,capacity,spoilage_rate FROM granary_ledgers
        WHERE grain_stock<0 OR grain_stock>capacity OR spoilage_rate<1 OR spoilage_rate>25 LIMIT 5''',
          'granary grain stock or spoilage rate is out of bounds'),
    Check('toll bridge condition bounds', '''SELECT id,condition,toll_rate FROM toll_bridges
        WHERE condition<0 OR condition>100 OR toll_rate<0 OR toll_rate>5 LIMIT 5''',
          'toll bridge condition or toll rate is out of bounds'),
    Check('apprenticeship skill bounds', '''SELECT id,skill FROM artisan_apprenticeships
        WHERE skill<0 OR skill>100 LIMIT 5''',
          'artisan apprenticeship skill is out of bounds'),
    Check('civic census accuracy bounds', '''SELECT id,accuracy FROM civic_census_rolls
        WHERE accuracy<20 OR accuracy>100 LIMIT 5''',
          'civic census accuracy is out of bounds'),
    Check('archive catalog bounds', '''SELECT id,preservation,accuracy FROM archive_catalogs
        WHERE preservation<0 OR preservation>100 OR accuracy<0 OR accuracy>100 LIMIT 5''',
          'archive catalog preservation or accuracy is out of bounds'),
    Check('local legend bounds', '''SELECT id,renown,fidelity FROM local_legends
        WHERE renown<0 OR renown>100 OR fidelity<0 OR fidelity>100 LIMIT 5''',
          'local legend renown or fidelity is out of bounds'),
    Check('lineage rite bounds', '''SELECT id,observance FROM lineage_rites
        WHERE observance<0 OR observance>100 LIMIT 5''',
          'lineage rite observance is out of bounds'),
    Check('craft song bounds', '''SELECT id,popularity,mnemonic_value FROM craft_songs
        WHERE popularity<0 OR popularity>100 OR mnemonic_value<0 OR mnemonic_value>100 LIMIT 5''',
          'craft song popularity or mnemonic value is out of bounds'),
    Check('land survey bounds', '''SELECT id,arable_grade,accuracy FROM land_surveys
        WHERE arable_grade<0 OR arable_grade>100 OR accuracy<20 OR accuracy>100 LIMIT 5''',
          'land survey grade or accuracy is out of bounds'),
    Check('spirit spring bounds', '''SELECT id,flow_rate,purity FROM spirit_springs
        WHERE flow_rate<0 OR flow_rate>100 OR purity<0 OR purity>100 LIMIT 5''',
          'spirit spring flow rate or purity is out of bounds'),
    Check('midwife post bounds', '''SELECT id,skill,supplies FROM midwife_posts
        WHERE skill<10 OR skill>100 OR supplies<0 OR supplies>100 LIMIT 5''',
          'midwife post skill or supplies is out of bounds'),
    Check('elder council harmony bounds', '''SELECT id,harmony,seats FROM elder_councils
        WHERE harmony<0 OR harmony>100 OR seats<3 OR seats>11 LIMIT 5''',
          'elder council harmony or seats is out of bounds'),
    Check('orphan ward care bounds', '''SELECT id,care_quality,residents FROM orphan_wards
        WHERE care_quality<0 OR care_quality>100 OR residents<0 LIMIT 5''',
          'orphan ward care quality or resident count is out of bounds'),
    Check('pill furnace bounds', '''SELECT id,heat_control,integrity FROM pill_furnaces
        WHERE heat_control<0 OR heat_control>100 OR integrity<0 OR integrity>100 LIMIT 5''',
          'pill furnace heat control or integrity is out of bounds'),
    Check('sword grave resonance bounds', '''SELECT id,resonance FROM sword_graves
        WHERE resonance<0 OR resonance>100 LIMIT 5''',
          'sword grave resonance is out of bounds'),
    Check('beast pen bounds', '''SELECT id,fodder,temperament,headcount FROM beast_pens
        WHERE fodder<0 OR fodder>100 OR temperament<0 OR temperament>100 OR headcount<0 LIMIT 5''',
          'beast pen fodder, temperament, or headcount is out of bounds'),
    Check('incense shrine bounds', '''SELECT id,devotion,condition FROM incense_shrines
        WHERE devotion<0 OR devotion>100 OR condition<0 OR condition>100 LIMIT 5''',
          'incense shrine devotion or condition is out of bounds'),
    Check('jade slip bounds', '''SELECT id,clarity,uses_remaining FROM jade_slips
        WHERE clarity<0 OR clarity>100 OR uses_remaining<0 LIMIT 5''',
          'jade slip clarity or remaining uses is out of bounds'),
    Check('dye work bounds', '''SELECT id,fastness,condition FROM dye_works
        WHERE fastness<10 OR fastness>100 OR condition<0 OR condition>100 LIMIT 5''',
          'dye work fastness or condition is out of bounds'),
    Check('silk loom bounds', '''SELECT id,fineness,condition FROM silk_looms
        WHERE fineness<10 OR fineness>100 OR condition<0 OR condition>100 LIMIT 5''',
          'silk loom fineness or condition is out of bounds'),
    Check('quarry site bounds', '''SELECT id,reserve,safety FROM quarry_sites
        WHERE reserve<0 OR reserve>100 OR safety<0 OR safety>100 LIMIT 5''',
          'quarry reserve or safety is out of bounds'),
    Check('fish pond bounds', '''SELECT id,stock_level,water_clarity FROM fish_ponds
        WHERE stock_level<0 OR stock_level>100 OR water_clarity<0 OR water_clarity>100 LIMIT 5''',
          'fish pond stock or clarity is out of bounds'),
    Check('ice house bounds', '''SELECT id,ice_stock,capacity,insulation FROM ice_houses
        WHERE ice_stock<0 OR ice_stock>capacity OR insulation<0 OR insulation>100 LIMIT 5''',
          'ice house stock or insulation is out of bounds'),
    Check('signal beacon bounds', '''SELECT id,fuel_stock,condition FROM signal_beacons
        WHERE fuel_stock<0 OR fuel_stock>100 OR condition<0 OR condition>100 LIMIT 5''',
          'signal beacon fuel stock or condition is out of bounds'),
    Check('post house bounds', '''SELECT id,mounts,readiness FROM post_houses
        WHERE mounts<0 OR readiness<0 OR readiness>100 LIMIT 5''',
          'post house mounts or readiness is out of bounds'),
    Check('night watch bounds', '''SELECT id,reliability FROM night_watches
        WHERE reliability<0 OR reliability>100 LIMIT 5''',
          'night watch reliability is out of bounds'),
    Check('water court bounds', '''SELECT id,fairness FROM water_courts
        WHERE fairness<0 OR fairness>100 LIMIT 5''',
          'water court fairness is out of bounds'),
    Check('drought log bounds', '''SELECT id,severity,days_dry FROM drought_logs
        WHERE severity<1 OR severity>5 OR days_dry<=0 LIMIT 5''',
          'drought log severity or days dry is out of bounds'),
    Check('chess circle bounds', '''SELECT id,members,renown FROM chess_circles
        WHERE members<0 OR renown<0 OR renown>100 LIMIT 5''',
          'chess circle members or renown is out of bounds'),
    Check('lantern guild bounds', '''SELECT id,craft FROM lantern_guilds
        WHERE craft<10 OR craft>100 LIMIT 5''',
          'lantern guild craft rating is out of bounds'),
    Check('reading circle bounds', '''SELECT id,members,activity FROM reading_circles
        WHERE members<0 OR activity<0 OR activity>100 LIMIT 5''',
          'reading circle members or activity is out of bounds'),
    Check('earthquake magnitude bounds', '''SELECT id,magnitude,aftershocks FROM earthquake_records
        WHERE magnitude<1 OR magnitude>5 OR aftershocks<0 LIMIT 5''',
          'earthquake magnitude or aftershock count is out of bounds'),
    Check('star shower brilliance bounds', '''SELECT id,brilliance,fragments_found FROM star_shower_records
        WHERE brilliance<1 OR brilliance>5 OR fragments_found<0 LIMIT 5''',
          'star shower brilliance or fragment count is out of bounds'),
    Check('graveyard register bounds', '''SELECT id,interred_count,plots_total,upkeep FROM graveyard_registers
        WHERE interred_count<0 OR interred_count>plots_total OR upkeep<0 OR upkeep>100 LIMIT 5''',
          'graveyard register plots or upkeep is out of bounds'),
    Check('forest fire bounds', '''SELECT id,intensity,acres_burned FROM forest_fire_logs
        WHERE intensity<1 OR intensity>5 OR acres_burned<=0 LIMIT 5''',
          'forest fire intensity or acres burned is out of bounds'),
    Check('shrine fair bounds', '''SELECT id,stalls,attendance,revenue FROM shrine_fairs
        WHERE stalls<=0 OR attendance<=0 OR revenue<0 LIMIT 5''',
          'shrine fair stalls, attendance, or revenue is out of bounds'),
    Check('kin migration bounds', '''SELECT id,households FROM kin_migrations
        WHERE households<=0 OR from_site=to_site LIMIT 5''',
          'kin migration household count or endpoints are invalid'),
    Check('technique manifest bounds', '''SELECT id,meridian_load,stability_score,qi_budget FROM technique_manifests
        WHERE meridian_load<0 OR meridian_load>100 OR stability_score<0 OR stability_score>100 OR qi_budget<0 LIMIT 5''',
          'technique manifest load, stability, or qi budget is out of bounds'),
    Check('causal edge depth bounds', '''SELECT id,depth FROM causal_edges
        WHERE depth<1 OR depth>12 LIMIT 5''',
          'causal edge depth is out of bounds'),
    Check('integrity snapshot violations', '''SELECT year,violations_total FROM integrity_snapshots
        WHERE violations_total>0 LIMIT 5''',
          'integrity snapshot recorded non-zero balance violations'),
    Check('breakthrough assessment bounds', '''SELECT id,preparation,structural_debt,success_probability,backlash_risk FROM breakthrough_assessments
        WHERE preparation<0 OR preparation>100 OR structural_debt<0 OR structural_debt>100
           OR success_probability<0 OR success_probability>100 OR backlash_risk<0 OR backlash_risk>100 LIMIT 5''',
          'breakthrough assessment metrics are out of bounds'),
    Check('cognitive profile bounds', '''SELECT person,clarity,resolve,fatigue,grief,urgency FROM cognitive_profiles
        WHERE clarity<0 OR clarity>100 OR resolve<0 OR resolve>100 OR fatigue<0 OR fatigue>100
           OR grief<0 OR grief>100 OR urgency<0 OR urgency>100 LIMIT 5''',
          'cognitive profile metrics are out of bounds'),
    Check('formula experiment bounds', '''SELECT id,purity,volatility,shelf_life_years FROM formula_experiments
        WHERE purity<0 OR purity>100 OR volatility<0 OR volatility>100 OR shelf_life_years<1 LIMIT 5''',
          'formula experiment purity, volatility, or shelf life is out of bounds'),
    Check('formation network bounds', '''SELECT id,healthy_nodes,node_count,load_factor,anchor_integrity,fault_risk FROM formation_networks
        WHERE healthy_nodes<0 OR healthy_nodes>node_count OR load_factor<0 OR load_factor>100
           OR anchor_integrity<0 OR anchor_integrity>100 OR fault_risk<0 OR fault_risk>100 LIMIT 5''',
          'formation network node count, load, anchor, or fault risk is out of bounds'),
    Check('scheduled seclusion plan target bounds', '''SELECT id,start_year,target_year,progress_accumulated FROM scheduled_seclusion_plans
        WHERE target_year<=start_year OR progress_accumulated<0 LIMIT 5''',
          'scheduled seclusion plan dates or accumulated progress are invalid'),
    Check('convergence lead confidence bounds', '''SELECT id,confidence,signal_count FROM convergence_leads
        WHERE confidence<0 OR confidence>100 OR signal_count<1 LIMIT 5''',
          'convergence lead confidence or signal count is out of bounds'),
    Check('calibration summary bounds', '''SELECT settlement,mean_brier,resolved_count FROM calibration_summaries
        WHERE mean_brier<0 OR mean_brier>10000 OR resolved_count<0 LIMIT 5''',
          'forecast calibration summary metrics are out of bounds'),
    Check('material lot conservation', '''SELECT id,initial_qty,consumed_qty,spoiled_qty,remaining_qty FROM material_lots
        WHERE remaining_qty<>(initial_qty-consumed_qty-spoiled_qty) OR remaining_qty<0 LIMIT 5''',
          'material lot quantities violate conservation invariant'),
    Check('material source output allocation', '''SELECT o.source_table,o.source_id,o.year,o.gross_qty,o.lot_qty,o.lot
        FROM material_source_outputs o LEFT JOIN material_lots l ON l.id=o.lot
        WHERE o.gross_qty<>o.lot_qty+o.aggregate_qty+o.other_qty
          OR (o.lot_qty>0 AND (l.id IS NULL OR l.initial_qty<>o.lot_qty OR l.origin_site<>o.settlement
              OR l.material<>o.material OR l.created_year<>o.year OR l.grade<>o.grade
              OR NOT EXISTS(SELECT 1 FROM material_lot_events e WHERE e.lot=l.id AND e.kind='created'
                 AND e.year=o.year AND e.qty=o.lot_qty AND e.target_site=o.settlement)))
          OR (o.lot_qty=0 AND o.lot IS NOT NULL) LIMIT 5''',
          'producer output does not match the actual conserved physical lot'),
    Check('quarry output reconciliation', '''SELECT o.source_id,o.year,o.gross_qty,o.lot_qty,q.raw_blocks,q.usable_blocks
        FROM material_source_outputs o LEFT JOIN quarry_extraction_ledger q ON q.quarry=o.source_id AND q.year=o.year
        WHERE o.source_table='quarry_sites' AND (q.id IS NULL OR o.gross_qty<>q.raw_blocks
           OR o.aggregate_qty<>0 OR o.other_qty<q.waste_blocks OR o.lot_qty>q.usable_blocks) LIMIT 5''',
          'quarry producer allocation contradicts the extraction ledger'),
    Check('material producer identity', '''WITH sources(source_table,source_id,settlement) AS (
          SELECT 'herb_gardens',id,settlement FROM herb_gardens UNION ALL
          SELECT 'timber_yards',id,settlement FROM timber_yards UNION ALL
          SELECT 'quarry_sites',id,settlement FROM quarry_sites UNION ALL
          SELECT 'mineral_veins',id,settlement FROM mineral_veins UNION ALL
          SELECT 'paper_mills',id,settlement FROM paper_mills UNION ALL
          SELECT 'silk_looms',id,settlement FROM silk_looms)
        SELECT o.source_table,o.source_id,o.year,o.settlement FROM material_source_outputs o
        LEFT JOIN sources s ON s.source_table=o.source_table AND s.source_id=o.source_id
        WHERE s.source_id IS NULL OR o.settlement<>s.settlement LIMIT 5''',
          'a material lot creation receipt has no matching producer identity or origin'),
    Check('storage decay evidence', '''SELECT d.lot,d.year,d.spoiled_qty,coalesce(sum(e.qty),0)
        FROM material_storage_decay_periods d LEFT JOIN material_lot_events e ON e.lot=d.lot AND e.year=d.year
         AND e.kind='spoiled' AND e.note='Annual storage loss in '||d.custody_kind||' custody.'
        GROUP BY d.lot,d.year HAVING d.spoiled_qty<>coalesce(sum(e.qty),0) LIMIT 5''',
          'annual storage losses do not match actual material movement entries'),
    Check('household budget bounds', '''SELECT id,savings,debt,income FROM household_budgets
        WHERE savings<0 OR debt<0 OR income<0 LIMIT 5''',
          'household budget savings, debt, or income is negative'),
    Check('quality scorecard bounds', '''SELECT year,cultivation_score,civic_score,science_score,integrity_score,composite_score FROM quality_scorecards
        WHERE cultivation_score<0 OR cultivation_score>100 OR civic_score<0 OR civic_score>100
           OR science_score<0 OR science_score>100 OR integrity_score<0 OR integrity_score>100
           OR composite_score<0 OR composite_score>100 LIMIT 5''',
          'world quality scorecard values are out of bounds'),
    Check('archive bundle verification', '''SELECT id,from_year,to_year FROM archive_bundle_manifests
        WHERE verified=0 OR to_year<from_year LIMIT 5''',
          'archive bundle manifest failed verification or span check'),
    Check('craft order quality bounds', '''SELECT id,quality_score FROM craft_orders
        WHERE quality_score IS NOT NULL AND (quality_score<0 OR quality_score>100) LIMIT 5''',
          'craft order quality score is out of bounds'),
    Check('demographic snapshot totals', '''SELECT settlement,year,living_total,youth_count,adult_count,elder_count FROM demographic_snapshots
        WHERE living_total<>(youth_count+adult_count+elder_count) LIMIT 5''',
          'demographic cohort counts do not sum to living total'),
    Check('tracked artifact bounds', '''SELECT id,grade,integrity,attunement FROM tracked_artifacts
        WHERE grade<10 OR grade>100 OR integrity<0 OR integrity>100 OR attunement<0 OR attunement>100 LIMIT 5''',
          'tracked artifact grade, integrity, or attunement is out of bounds'),
    Check('habitat zone bounds', '''SELECT id,fauna_population,carrying_capacity,forage_index,disturbance FROM habitat_zones
        WHERE fauna_population<0 OR carrying_capacity<=0 OR forage_index<0 OR forage_index>100
           OR disturbance<0 OR disturbance>100 LIMIT 5''',
          'habitat zone population, forage, or disturbance is out of bounds'),
    Check('excavation site bounds', '''SELECT id,progress,shoring_integrity FROM excavation_sites
        WHERE progress<0 OR progress>100 OR shoring_integrity<0 OR shoring_integrity>100 LIMIT 5''',
          'excavation site progress or shoring integrity is out of bounds'),
    Check('schema contract violations', '''SELECT year,fk_violations,meta_ok FROM schema_contract_receipts
        WHERE fk_violations>0 OR meta_ok=0 LIMIT 5''',
          'schema contract receipt recorded FK or meta violation'),
    Check('aptitude profile bounds', '''SELECT person,elasticity,comprehension,constitution,expression FROM aptitude_profiles
        WHERE elasticity<10 OR elasticity>100 OR comprehension<10 OR comprehension>100
           OR constitution<10 OR constitution>100 OR expression<0 OR expression>100 LIMIT 5''',
          'aptitude profile traits or expression are out of bounds'),
    Check('anatomy plan bounds', '''SELECT person,channels_open,channels_max,flow_capacity,integrity FROM anatomy_plans
        WHERE channels_open<1 OR channels_open>channels_max OR flow_capacity<10 OR flow_capacity>100
           OR integrity<0 OR integrity>100 LIMIT 5''',
          'anatomy plan channel count, flow capacity, or integrity is out of bounds'),
    Check('org governance bounds', '''SELECT organization,year,succession_readiness,institution_score FROM org_governance_snapshots
        WHERE succession_readiness<0 OR succession_readiness>100
           OR institution_score<0 OR institution_score>100 LIMIT 5''',
          'organization governance snapshot scores are out of bounds'),
    Check('diplomatic relation bounds', '''SELECT id,trust,first_site,second_site FROM diplomatic_relations
        WHERE trust<0 OR trust>100 OR first_site>=second_site LIMIT 5''',
          'diplomatic relation trust or endpoint ordering is invalid'),
    Check('market clearing bounds', '''SELECT id,quantity,unit_price,tariff,seller_site,buyer_site FROM market_clearings
        WHERE quantity<=0 OR unit_price<1 OR tariff<0 OR seller_site=buyer_site LIMIT 5''',
          'market clearing quantity, price, tariff, or endpoints are invalid'),
    Check('market order escrow', '''SELECT id,side,status,quantity,filled_qty,escrow_currency FROM market_orders
        WHERE filled_qty>quantity OR escrow_currency<0 OR (side='sell' AND escrow_currency<>0)
           OR (status IN ('filled','expired','cancelled') AND escrow_currency<>0)
           OR (status IN ('open','partial') AND side='buy' AND escrow_currency<(quantity-filled_qty)*limit_price)
        LIMIT 5''', 'open order escrow is insufficient or closed order retained funds'),
    Check('market reserved lot ownership', '''SELECT h.order_id,h.lot,h.quantity,l.remaining_qty,l.current_site
        FROM market_sell_lots h JOIN market_orders o ON o.id=h.order_id JOIN material_lots l ON l.id=h.lot
        WHERE h.released_year IS NULL AND (o.side<>'sell' OR o.status NOT IN ('open','partial')
          OR o.material<>l.material OR l.current_site<>o.settlement OR h.quantity<>l.remaining_qty
          OR EXISTS(SELECT 1 FROM freight_lot_holds f WHERE f.lot=h.lot AND f.released_year IS NULL)
          OR EXISTS(SELECT 1 FROM auction_escrow_lots a WHERE a.item_kind='material_lot' AND a.item_ref=h.lot AND a.status='open')
          OR EXISTS(SELECT 1 FROM auction_material_custody a WHERE a.material_lot=h.lot AND a.released_year IS NULL)) LIMIT 5''',
          'active sell order holds a stale, incompatible or multiply reserved physical lot'),
    Check('market reserved lot settlement', '''SELECT o.id,o.quantity,o.filled_qty,sum(h.quantity),
        sum(CASE WHEN h.disposition='delivered' THEN h.quantity ELSE 0 END)
        FROM market_orders o JOIN market_sell_lots h ON h.order_id=o.id GROUP BY o.id
        HAVING o.quantity<>sum(h.quantity) OR o.filled_qty<>sum(CASE WHEN h.disposition='delivered' THEN h.quantity ELSE 0 END) LIMIT 5''',
          'order quantity or physical fills differ from its reserved lot history'),
    Check('market match evidence', '''SELECT m.clearing,b.id,s.id,c.quantity,t.total_paid FROM market_order_matches m
        JOIN market_orders b ON b.id=m.buy_order JOIN market_orders s ON s.id=m.sell_order
        JOIN market_clearings c ON c.id=m.clearing LEFT JOIN market_transactions t ON t.clearing=c.id
        LEFT JOIN market_delivery_contracts d ON d.clearing=c.id
        WHERE b.side<>'buy' OR s.side<>'sell' OR b.settlement<>c.buyer_site OR s.settlement<>c.seller_site
           OR b.material<>c.material OR s.material<>c.material OR c.unit_price NOT BETWEEN s.limit_price AND b.limit_price
           OR (d.clearing IS NULL AND (t.clearing IS NULL OR t.total_paid<>c.quantity*c.unit_price+c.tariff))
           OR (d.clearing IS NOT NULL AND t.clearing IS NOT NULL AND t.total_paid<>t.quantity*c.unit_price+c.tariff)
        LIMIT 5''', 'clearing differs from matched orders or paid currency'),
    Check('market freight delivery escrow', '''SELECT d.clearing,d.manifest,d.goods_escrow,d.seller_paid,d.buyer_refund,m.status
        FROM market_delivery_contracts d JOIN market_clearings c ON c.id=d.clearing JOIN freight_manifests m ON m.id=d.manifest
        LEFT JOIN market_transactions t ON t.clearing=d.clearing
        LEFT JOIN market_order_matches o ON o.clearing=d.clearing
        LEFT JOIN market_sell_lots h ON h.order_id=o.sell_order AND h.lot=m.material_lot
        WHERE d.goods_escrow<>c.quantity*c.unit_price OR m.quantity<>c.quantity OR m.cargo_kind<>c.material
           OR m.origin_site<>c.seller_site OR m.dest_site<>c.buyer_site OR m.toll_paid<>c.tariff
           OR h.lot IS NULL OR h.disposition<>'delivered' OR h.quantity<>m.quantity OR h.released_year<>m.dispatched_year
           OR (d.resolved_year IS NULL AND (m.status NOT IN ('in_transit','delayed') OR t.clearing IS NOT NULL))
           OR (d.resolved_year IS NOT NULL AND (m.resolved_year IS NOT d.resolved_year OR m.delivered_qty+m.spoiled_qty<>c.quantity
               OR d.seller_paid<>m.delivered_qty*c.unit_price OR d.buyer_refund<>m.spoiled_qty*c.unit_price
               OR (m.delivered_qty>0 AND (t.clearing IS NULL OR t.quantity<>m.delivered_qty OR t.year<>m.resolved_year))
               OR (m.delivered_qty=0 AND t.clearing IS NOT NULL))) LIMIT 5''',
        'market carrier custody, actual delivery and escrow disposition disagree'),
    Check('material custody conflicts', '''SELECT f.lot,f.manifest,a.auction FROM freight_lot_holds f
        JOIN auction_material_custody a ON a.material_lot=f.lot
        WHERE f.released_year IS NULL AND a.released_year IS NULL LIMIT 5''', 'a physical material lot has two simultaneous custodians'),
    Check('private material title history', '''SELECT e.id,e.custody,e.prior_owner,e.heir,e.disposition
        FROM auction_material_title_events e JOIN auction_material_custody c ON c.auction=e.custody
        WHERE e.year<c.acquired_year OR e.prior_owner<>coalesce((SELECT p.heir FROM auction_material_title_events p
            WHERE p.custody=e.custody AND p.id<e.id ORDER BY p.id DESC LIMIT 1),c.owner_person)
          OR EXISTS(SELECT 1 FROM auction_material_title_events p WHERE p.custody=e.custody AND p.id<e.id
                 AND (p.year>e.year OR p.disposition<>'inherited'))
          OR (e.disposition='inherited' AND e.quantity<=0)
          OR (e.disposition<>'inherited' AND c.released_year IS NOT e.year) LIMIT 5''',
          'private title succession is not a valid chain from the original purchaser'),
    Check('private auction sale custody', '''SELECT a.id,l.seller_custody,l.seller_person,a.winner_person
        FROM auction_material_listings l JOIN auction_escrow_lots a ON a.id=l.auction
        LEFT JOIN auction_material_custody prior ON prior.auction=l.seller_custody
        LEFT JOIN auction_material_custody received ON received.auction=a.id
        WHERE a.status='sold' AND (received.auction IS NULL OR received.material_lot<>a.item_ref
          OR received.owner_person<>a.winner_person OR (l.seller_person IS NOT NULL AND
            (prior.material_lot<>a.item_ref OR prior.released_year IS NOT received.acquired_year OR a.winner_person=l.seller_person))) LIMIT 5''',
          'sold material auction does not preserve ownership transfer and actual seller identity'),
    Check('technique draft bounds', '''SELECT id,novelty,coherence,strain_est FROM technique_drafts
        WHERE novelty<0 OR novelty>100 OR coherence<0 OR coherence>100 OR strain_est<0 OR strain_est>100 LIMIT 5''',
          'technique draft novelty, coherence, or strain estimate is out of bounds'),
    Check('domain equilibrium bounds', '''SELECT settlement,year,equilibrium_index FROM domain_equilibrium_logs
        WHERE equilibrium_index<0 OR equilibrium_index>100 LIMIT 5''',
          'domain equilibrium index is out of bounds'),
    Check('spiritual tide bounds', '''SELECT year,base_wave,effective_tide FROM spiritual_tide_cycles
        WHERE base_wave<0 OR base_wave>100 OR effective_tide<0 OR effective_tide>100 LIMIT 5''',
          'spiritual tide wave or effective tide is out of bounds'),
    Check('education record bounds', '''SELECT person,literacy,numeracy,trade_readiness FROM education_records
        WHERE literacy<0 OR literacy>100 OR numeracy<0 OR numeracy>100
           OR trade_readiness<0 OR trade_readiness>100 LIMIT 5''',
          'education record literacy, numeracy, or trade readiness is out of bounds'),
    Check('specialization score bounds', '''SELECT settlement,year,agrarian_score,forestry_score,mining_score,artisan_score,mercantile_score FROM specialization_profiles
        WHERE agrarian_score<0 OR forestry_score<0 OR mining_score<0
           OR artisan_score<0 OR mercantile_score<0 LIMIT 5''',
          'economic specialization profile score is negative'),
    Check('research quality bounds', '''SELECT settlement,year,rigor_score,transmission_score FROM research_quality_reports
        WHERE rigor_score<0 OR rigor_score>100 OR transmission_score<0 OR transmission_score>100 LIMIT 5''',
          'research quality rigor or transmission score is out of bounds'),
    Check('failure cascade bounds', '''SELECT id,severity,hops_recorded FROM failure_cascades
        WHERE severity<1 OR severity>5 OR hops_recorded<0 LIMIT 5''',
          'failure cascade severity or hop count is out of bounds'),
    Check('social value bounds', '''SELECT person,duty_weight,kinship_weight,curiosity_weight,ambition_weight FROM social_value_ties
        WHERE duty_weight<0 OR duty_weight>100 OR kinship_weight<0 OR kinship_weight>100
           OR curiosity_weight<0 OR curiosity_weight>100 OR ambition_weight<0 OR ambition_weight>100 LIMIT 5''',
          'social value tie weights are out of bounds'),
    Check('reasoning budget bounds', '''SELECT year,calls_cap,calls_used,tokens_used FROM reasoning_budgets
        WHERE calls_cap<0 OR calls_used<0 OR tokens_used<0 LIMIT 5''',
          'reasoning budget counters are negative'),
    Check('engineered construct bounds', '''SELECT id,charge,integrity FROM engineered_constructs
        WHERE charge<0 OR charge>100 OR integrity<0 OR integrity>100 LIMIT 5''',
          'engineered construct charge or integrity is out of bounds'),
    Check('continuity anchor bounds', '''SELECT person,continuity_score FROM continuity_anchors
        WHERE continuity_score<0 OR continuity_score>100 LIMIT 5''',
          'continuity anchor score is out of bounds'),
    Check('pocket domain bounds', '''SELECT id,occupants,capacity,stability,time_ratio_x10 FROM pocket_domains
        WHERE occupants<0 OR occupants>capacity OR stability<0 OR stability>100
           OR time_ratio_x10<5 OR time_ratio_x10>50 LIMIT 5''',
          'pocket domain occupancy, stability, or time ratio is out of bounds'),
    Check('insight seminar bounds', '''SELECT id,clarity,progress_gain FROM insight_seminars
        WHERE clarity<0 OR clarity>100 OR progress_gain<0 LIMIT 5''',
          'insight seminar clarity or progress gain is out of bounds'),
    Check('cultural craft bounds', '''SELECT id,craft_quality,prestige FROM cultural_craft_houses
        WHERE craft_quality<10 OR craft_quality>100 OR prestige<0 OR prestige>100 LIMIT 5''',
          'cultural craft house quality or prestige is out of bounds'),
    Check('logistics dispatch bounds', '''SELECT id,quantity,delay_penalty,from_site,to_site FROM logistics_dispatches
        WHERE quantity<=0 OR delay_penalty<0 OR from_site=to_site LIMIT 5''',
          'logistics dispatch quantity, delay, or endpoints are invalid'),
    Check('logistics manifest projection', '''SELECT d.id,m.id,d.status,m.status FROM logistics_manifest_links l
        JOIN logistics_dispatches d ON d.id=l.dispatch JOIN freight_manifests m ON m.id=l.manifest
        WHERE d.from_site<>m.origin_site OR d.to_site<>m.dest_site OR d.material<>m.cargo_kind OR d.quantity<>m.quantity
          OR d.eta_year<>m.eta_year OR d.delay_penalty<>m.delay_penalty OR d.dispatched_year<>m.dispatched_year
          OR d.status<>CASE WHEN m.status='partial_loss' THEN CASE WHEN m.delivered_qty>0 THEN 'delivered' ELSE 'lost' END ELSE m.status END
          OR d.delivered_year IS NOT CASE WHEN m.delivered_qty>0 THEN m.resolved_year END LIMIT 5''',
          'relay observer projection differs from actual freight state'),
    Check('charter audit bounds', '''SELECT settlement,year,mean_quality,defects_flagged FROM charter_compliance_audits
        WHERE mean_quality<0 OR mean_quality>100 OR defects_flagged<0 LIMIT 5''',
          'charter compliance audit quality or defects are out of bounds'),
    Check('karma account bounds', '''SELECT person,merit_points,debt_points,net_karma FROM karma_accounts
        WHERE merit_points<0 OR debt_points<0 OR net_karma<>(merit_points-debt_points) LIMIT 5''',
          'karma account net balance does not match merit minus debt'),
    Check('discovered realm bounds', '''SELECT id,base_realm,target_rank,stability_index FROM discovered_realm_paths
        WHERE target_rank<=base_realm OR stability_index<0 OR stability_index>100 LIMIT 5''',
          'discovered realm rank ordering or stability index is invalid'),
    Check('composite art bounds', '''SELECT id,synergy_score,complexity,practitioners FROM composite_arts
        WHERE synergy_score<0 OR synergy_score>100 OR complexity<1 OR complexity>5 OR practitioners<0 LIMIT 5''',
          'composite art synergy, complexity, or practitioner count is out of bounds'),
    Check('site residue bounds', '''SELECT id,intensity,purity FROM site_spiritual_residues
        WHERE intensity<0 OR intensity>100 OR purity<0 OR purity>100 LIMIT 5''',
          'site spiritual residue intensity or purity is out of bounds'),
    Check('everyday ritual object bounds', '''SELECT id,condition,transfers_total,ritual_uses FROM everyday_ritual_objects
        WHERE condition<0 OR condition>100 OR transfers_total<0 OR ritual_uses<0 LIMIT 5''',
          'everyday ritual object condition or usage count is out of bounds'),
    Check('profession contract escrow balance', '''SELECT id,escrow_amount,settled_amount,refunded_amount FROM profession_contracts
        WHERE settled_amount<0 OR refunded_amount<0 OR settled_amount+refunded_amount>escrow_amount LIMIT 5''',
          'profession contract settlement and refund exceed escrow'),
    Check('engineered talisman bounds', '''SELECT id,potency,charges_left,charges_max,inscribed_year,expires_year FROM engineered_talismans
        WHERE potency<10 OR potency>100 OR charges_left<0 OR charges_left>charges_max OR expires_year<=inscribed_year LIMIT 5''',
          'engineered talisman potency, charges, or expiry are invalid'),
    Check('custody vault bounds', '''SELECT id,stored_items,capacity,seal_integrity,preservation_grade FROM custody_vaults
        WHERE stored_items<0 OR stored_items>capacity OR seal_integrity<0 OR seal_integrity>100
           OR preservation_grade<0 OR preservation_grade>100 LIMIT 5''',
          'custody vault occupancy, seal, or preservation grade is out of bounds'),
    Check('energy resonance bounds', '''SELECT person,harmony,dissipation_pct,overload_risk FROM energy_resonance_states
        WHERE harmony<0 OR harmony>100 OR dissipation_pct<0 OR dissipation_pct>100 OR overload_risk<0 OR overload_risk>100 LIMIT 5''',
          'energy resonance harmony, dissipation, or overload risk is out of bounds'),
    Check('gift curse bounds', '''SELECT id,intensity,stability FROM personal_gifts_curses
        WHERE intensity<1 OR intensity>100 OR stability<0 OR stability>100 LIMIT 5''',
          'gift or curse intensity/stability is out of bounds'),
    Check('institutional tradition bounds', '''SELECT id,adherence,streak_years FROM institutional_traditions
        WHERE adherence<0 OR adherence>100 OR streak_years<0 LIMIT 5''',
          'institutional tradition adherence or streak is out of bounds'),
    Check('insolvency event bounds', '''SELECT id,amount_adjusted FROM insolvency_events
        WHERE amount_adjusted<0 LIMIT 5''',
          'insolvency event adjustment amount is negative'),
    Check('territorial charter bounds', '''SELECT settlement,public_budget,authority_score,border_disputes FROM territorial_charters
        WHERE public_budget<0 OR authority_score<0 OR authority_score>100 OR border_disputes<0 LIMIT 5''',
          'territorial charter budget, authority, or disputes are out of bounds'),
    Check('climate regime bounds', '''SELECT settlement,year,travel_risk,harvest_outlook FROM climate_regime_states
        WHERE travel_risk<0 OR travel_risk>100 OR harvest_outlook<0 OR harvest_outlook>100 LIMIT 5''',
          'climate regime travel risk or harvest outlook is out of bounds'),
    Check('martial school bounds', '''SELECT id,tier,students,reputation FROM martial_schools
        WHERE tier<1 OR tier>5 OR students<0 OR reputation<0 OR reputation>100 LIMIT 5''',
          'martial school tier, students, or reputation is out of bounds'),
    Check('tech adoption bounds', '''SELECT id,adoption_pct FROM tech_adoptions
        WHERE adoption_pct<0 OR adoption_pct>100 LIMIT 5''',
          'technology adoption percentage is out of bounds'),
    Check('site restoration bounds', '''SELECT id,progress,funding_spent FROM site_restoration_projects
        WHERE progress<0 OR progress>100 OR funding_spent<0 LIMIT 5''',
          'site restoration project progress or funding is out of bounds'),
    Check('pollution transport bounds', '''SELECT id,load_moved,loss_in_transit,arrival_load
        FROM pollution_transport_logs WHERE load_moved<1 OR load_moved>12 OR loss_in_transit<0
           OR loss_in_transit>=load_moved OR arrival_load<>load_moved-loss_in_transit LIMIT 5''',
          'pollution transport conservation values are out of bounds'),
    Check('pollution transport loss linkage', '''SELECT l.transfer,l.load_lost,t.loss_in_transit
        FROM pollution_transport_losses l JOIN pollution_transport_logs t ON t.id=l.transfer
        WHERE l.load_lost<>t.loss_in_transit LIMIT 5''',
          'pollution transfer loss does not match its documented transport loss'),
    Check('geomantic recommendation outcome linkage', '''SELECT o.recommendation,o.linked_id
        FROM geomantic_recommendation_outcomes o LEFT JOIN geomantic_recommendations r ON r.id=o.recommendation
        WHERE r.id IS NULL OR (o.outcome_kind='restoration_opened' AND NOT EXISTS(
            SELECT 1 FROM site_restoration_projects p WHERE p.id=o.linked_id)) LIMIT 5''',
          'geomantic recommendation outcome lacks its source or restoration project'),
    Check('qi crop terrace bounds', '''SELECT id,soil_qi,tiers FROM qi_crop_terraces
        WHERE soil_qi<0 OR soil_qi>100 OR tiers<1 OR tiers>8 LIMIT 5''',
          'qi crop terrace soil qi or tier count is out of bounds'),
    Check('husbandry assignment bounds', '''SELECT id,trust,missions_completed FROM husbandry_assignments
        WHERE trust<0 OR trust>100 OR missions_completed<0 LIMIT 5''',
          'husbandry assignment trust or missions count is out of bounds'),
    Check('clinical triage bounds', '''SELECT id,diagnostic_confidence,remedy_purity,efficacy_score FROM clinical_triage_records
        WHERE diagnostic_confidence<0 OR diagnostic_confidence>100 OR remedy_purity<0 OR remedy_purity>100
           OR efficacy_score<0 OR efficacy_score>100 LIMIT 5''',
          'clinical triage record scores are out of bounds'),
    Check('scripture edition bounds', '''SELECT id,fidelity,errata_count,copies_circulated FROM scripture_editions
        WHERE fidelity<0 OR fidelity>100 OR errata_count<0 OR copies_circulated<1 LIMIT 5''',
          'scripture edition fidelity, errata, or copy count is out of bounds'),
    Check('observatory instrument bounds', '''SELECT id,precision,condition FROM observatory_instruments
        WHERE precision<0 OR precision>100 OR condition<0 OR condition>100 LIMIT 5''',
          'observatory instrument precision or condition is out of bounds'),
    Check('instrument observation bounds', '''SELECT id,observed_value,uncertainty FROM instrument_observations
        WHERE observed_value<0 OR observed_value>100 OR uncertainty<1 OR uncertainty>80 LIMIT 5''',
          'instrument observation value or uncertainty is out of bounds'),
    Check('artifact refinement bounds', '''SELECT id,grade_before,grade_after FROM artifact_refinements
        WHERE grade_before<10 OR grade_before>100 OR grade_after<10 OR grade_after>100 LIMIT 5''',
          'artifact refinement grade values are out of bounds'),
    Check('alchemy recipe version bounds', '''SELECT id,revision,purity FROM alchemy_recipe_versions
        WHERE revision<1 OR purity<0 OR purity>100 LIMIT 5''',
          'alchemy recipe version revision or purity is out of bounds'),
    Check('soul lamp signal bounds', '''SELECT id,signal_strength FROM soul_lamp_bonds
        WHERE signal_strength<0 OR signal_strength>100 LIMIT 5''',
          'soul lamp signal strength is out of bounds'),
    Check('freight manifest conservation', '''SELECT id,quantity,delivered_qty,spoiled_qty FROM freight_manifests
        WHERE delivered_qty<0 OR spoiled_qty<0 OR delivered_qty+spoiled_qty>quantity LIMIT 5''',
          'freight manifest delivered+spoiled exceeds dispatched quantity'),
    Check('freight physical hold conservation', '''SELECT h.manifest,h.lot,h.held_qty,m.spoiled_qty,l.remaining_qty
        FROM freight_lot_holds h JOIN freight_manifests m ON m.id=h.manifest JOIN material_lots l ON l.id=h.lot
        WHERE h.held_qty<>m.quantity OR m.material_lot IS NOT h.lot
          OR (h.released_year IS NULL AND (m.status NOT IN ('in_transit','delayed')
              OR l.remaining_qty<>h.held_qty-m.spoiled_qty OR l.current_site<>h.origin_site))
          OR (h.released_year IS NOT NULL AND m.status IN ('in_transit','delayed')) LIMIT 5''',
          'carrier custody does not match its actual remaining physical cargo'),
    Check('succession legitimacy bounds', '''SELECT id,legitimacy_score FROM succession_proceedings
        WHERE legitimacy_score<0 OR legitimacy_score>100 LIMIT 5''',
          'succession proceeding legitimacy score is out of bounds'),
    Check('rumor confidence bounds', '''SELECT id,confidence FROM rumor_deliveries
        WHERE confidence<0 OR confidence>100 LIMIT 5''',
          'rumor delivery confidence score is out of bounds'),
    Check('auction reserve enforcement', '''SELECT id,hammer_price,reserve_price FROM auction_escrow_lots
        WHERE status='sold' AND (hammer_price IS NULL OR hammer_price<reserve_price) LIMIT 5''',
          'sold auction lot hammer price is below reserve price'),
    Check('estate probate conservation', '''SELECT id,gross_debt,debt_paid,debt_written_off FROM estate_probate_cases
        WHERE debt_paid+debt_written_off<>gross_debt LIMIT 5''',
          'estate probate debt reconciliation failed'),
    Check('contribution balance bounds', '''SELECT organization,person,balance,earned_total FROM contribution_accounts
        WHERE balance<0 OR balance>earned_total LIMIT 5''',
          'contribution account balance exceeds earned total or is negative'),
    Check('expedition map bounds', '''SELECT id,coverage_pct,confidence_pct FROM expedition_map_entries
        WHERE coverage_pct<0 OR coverage_pct>100 OR confidence_pct<0 OR confidence_pct>100 LIMIT 5''',
          'expedition map coverage or confidence is out of bounds'),
    Check('dao synthesis coherence bounds', '''SELECT id,coherence,local_modifier_cap FROM dao_synthesis_works
        WHERE coherence<0 OR coherence>100 OR local_modifier_cap<1 OR local_modifier_cap>15 LIMIT 5''',
          'dao synthesis coherence or modifier cap is out of bounds'),
    Check('labor payroll conservation', '''SELECT id,wage_due,wage_paid FROM labor_payroll_entries
        WHERE wage_paid<0 OR wage_paid>wage_due LIMIT 5''',
          'labor payroll paid amount exceeds wage due'),
    Check('ruin weathering bounds', '''SELECT id,integrity_before,integrity_after FROM ruin_weathering_logs
        WHERE integrity_before<0 OR integrity_before>100 OR integrity_after<0 OR integrity_after>100 LIMIT 5''',
          'ruin weathering integrity score is out of bounds'),
    Check('treaty ordering and expiry', '''SELECT id,first_org,second_org,ratified_year,expires_year FROM treaty_instruments
        WHERE first_org>=second_org OR expires_year<=ratified_year LIMIT 5''',
          'treaty organization ordering or expiry year is invalid'),
    Check('energy vessel charge bounds', '''SELECT id,current_charge,max_charge FROM energy_vessels
        WHERE current_charge<0 OR current_charge>max_charge OR physical_weight_g<=0 LIMIT 5''',
          'energy vessel charge or physical weight is out of bounds'),
    Check('charter amendment version', '''SELECT a.id,a.version_after FROM charter_amendments a
        JOIN institution_charters c ON c.id=a.charter
        WHERE a.version_after<2 OR a.version_after>c.version LIMIT 5''',
          'charter amendment version exceeds or precedes valid charter range'),
    Check('service booking bounds', '''SELECT id,start_year,end_year,fee_paid,refund_amount FROM service_reservations
        WHERE end_year<start_year OR refund_amount<0 OR refund_amount>fee_paid LIMIT 5''',
          'service reservation dates or refund exceeds fee paid'),
    Check('technique lineage temporal order', '''SELECT e.parent_node,e.child_node FROM technique_lineage_edges e
        JOIN technique_lineage_nodes p ON p.id=e.parent_node
        JOIN technique_lineage_nodes c ON c.id=e.child_node
        WHERE e.parent_node=e.child_node OR p.created_year>c.created_year LIMIT 5''',
          'technique lineage edge is cyclic or child predates parent'),
    Check('asset lease term bounds', '''SELECT id,start_year,end_year,annual_rent FROM asset_leases
        WHERE end_year<=start_year OR annual_rent<=0 LIMIT 5''',
          'asset lease end year precedes start or rent is non-positive'),
    Check('personal commitment bounds', '''SELECT id,created_year,deadline_year,progress_pct FROM personal_commitments
        WHERE deadline_year<=created_year OR progress_pct<0 OR progress_pct>100 LIMIT 5''',
          'personal commitment deadline or progress is out of bounds'),
    Check('tribunal receipt linkage', """SELECT r.enforcement_action,r.ruling,a.amount,t.fine
        FROM tribunal_fine_receipts r JOIN enforcement_actions a ON a.id=r.enforcement_action
        JOIN tribunal_rulings t ON t.id=r.ruling JOIN tribunal_benches b ON b.id=t.bench
        JOIN offense_records o ON o.id=a.offense
        WHERE a.action_code<>'FINE_COLLECTED' OR a.amount<>t.fine OR a.year<>t.year
        OR b.settlement<>o.settlement OR t.verdict<>'fined' LIMIT 5""",
          'tribunal collection must mirror a real local enforcement receipt exactly once'),
    Check('verified tribunal offense locality', """SELECT r.id,r.offense_id,r.settlement
        FROM institutional_tribunal_rulings r LEFT JOIN offense_records o ON o.id=r.offense_id
        WHERE r.offense_link_verified=1 AND (o.id IS NULL OR o.settlement<>r.settlement
        OR o.occurred_year>r.year) LIMIT 5""",
          'a verified ruling must reference a real offense from its own jurisdiction'),
    Check('pill audit source locality', """SELECT a.id,a.batch,a.settlement FROM pill_audit_logs a
        JOIN alchemy_batches b ON b.id=a.batch
        WHERE a.settlement<>b.settlement OR a.year<b.made OR a.year>=b.expires LIMIT 5""",
          'a source-linked pill audit must inspect an actual local unexpired batch'),
    Check('furnace audit source locality', """SELECT a.id,a.furnace,a.settlement FROM alchemy_audit_logs a
        JOIN pill_furnaces f ON f.id=a.furnace WHERE a.settlement<>f.settlement OR a.year<f.cast_year LIMIT 5""",
          'a source-linked furnace audit must refer to a real local furnace'),
    Check('offense fine bounds', '''SELECT id,fine_due,fine_paid FROM offense_records
        WHERE fine_due<=0 OR fine_paid<0 OR fine_paid>fine_due LIMIT 5''',
          'offense record fine paid exceeds fine due'),
    Check('pollution load bounds', '''SELECT id,pollution_load FROM ecological_pollution_sites
        WHERE pollution_load<0 OR pollution_load>100 LIMIT 5''',
          'ecological pollution load is out of bounds'),
    Check('loan contract bounds', '''SELECT id,issued_year,maturity_year,principal,interest_bps,balance_due FROM loan_contracts
        WHERE maturity_year<=issued_year OR principal<=0 OR interest_bps<0 OR balance_due<0 LIMIT 5''',
          'loan contract dates, principal, rate, or balance is invalid'),
    Check('funded loan disbursement identity', '''SELECT l.id,l.borrower,d.amount,b.head_person
        FROM loan_disbursements d JOIN loan_contracts l ON l.id=d.loan
        JOIN household_budgets b ON b.id=d.budget
        WHERE d.year<>l.issued_year OR d.amount<>l.principal OR b.head_person<>l.borrower OR l.lender_org IS NOT NULL LIMIT 5''',
          'new municipal loan disbursement does not match the actual borrower and principal'),
    Check('funded loan payment reconciliation', '''SELECT l.id,l.balance_due,l.paid_total,
          d.amount+coalesce(sum(p.interest_accrued-p.payment_amount),0),coalesce(sum(p.payment_amount),0)
        FROM loan_disbursements d JOIN loan_contracts l ON l.id=d.loan LEFT JOIN loan_payments p ON p.loan=l.id
        GROUP BY l.id HAVING l.balance_due<>d.amount+coalesce(sum(p.interest_accrued-p.payment_amount),0)
            OR l.paid_total<>coalesce(sum(p.payment_amount),0) LIMIT 5''',
          'new funded loan balance or repayments do not reconcile with recorded events'),
    Check('individual wage source accounting', '''SELECT w.year,w.person,w.earned,w.saved,w.tax,w.subsistence
        FROM individual_wage_periods w LEFT JOIN economic_labor_periods l ON l.year=w.year AND l.person=w.person
        WHERE l.person IS NULL OR w.earned<>w.saved+w.tax+w.subsistence
          OR EXISTS(SELECT 1 FROM household_members m WHERE m.person=w.person AND m.joined<=w.year
              AND (m.departed IS NULL OR m.departed>w.year)) LIMIT 5''',
          'individual wage was not matched to an exclusive annual labor source'),
    Check('supplemental estate distribution balance', '''SELECT r.id,r.amount,coalesce(sum(d.amount),0)
        FROM estate_supplemental_receipts r LEFT JOIN estate_supplemental_distributions d ON d.receipt=r.id
        GROUP BY r.id HAVING r.amount<>coalesce(sum(d.amount),0) LIMIT 5''',
          'late estate receipt has not been completely distributed'),
    Check('meridian strain bounds', '''SELECT person,strain_load,blockage_count FROM meridian_strain_records
        WHERE strain_load<0 OR strain_load>100 OR blockage_count<0 LIMIT 5''',
          'meridian strain load or blockage count is out of bounds'),
    Check('bloodline purity bounds', '''SELECT id,purity_pct,generation FROM bloodline_expressions
        WHERE purity_pct<5 OR purity_pct>100 OR generation<1 LIMIT 5''',
          'bloodline purity percentage or generation is out of bounds'),
    Check('trade escrow balance', '''SELECT id,escrow_locked,payout_released,refund_released,qty_ordered,qty_filled FROM trade_escrow_orders
        WHERE payout_released+refund_released>escrow_locked OR qty_filled>qty_ordered LIMIT 5''',
          'trade escrow payouts plus refunds exceed locked escrow or filled qty'),
    Check('social tie bounds', '''SELECT actor,target,familiarity,trust,respect,rivalry,obligation FROM social_ties
        WHERE actor=target OR trust<0 OR trust>100 OR obligation<0 OR obligation>100 LIMIT 5''',
          'social tie is self-referential or metric out of bounds'),
    Check('inner world stability', '''SELECT id,stability,aperture_tier FROM inner_world_apertures
        WHERE stability<0 OR stability>100 OR aperture_tier<1 OR aperture_tier>5 LIMIT 5''',
          'inner world stability or aperture tier is out of bounds'),
    Check('storage container bounds', '''SELECT id,used_weight_g,max_weight_g,parent_container FROM storage_containers
        WHERE used_weight_g<0 OR used_weight_g>max_weight_g OR parent_container=id LIMIT 5''',
          'storage container weight exceeds capacity or self-contains'),
    Check('dissolution settlement counts', '''SELECT id,charters_archived,schisms_closed,treaties_expired FROM dissolution_settlements
        WHERE charters_archived<0 OR schisms_closed<0 OR treaties_expired<0 LIMIT 5''',
          'dissolution settlement recorded negative cascade counts'),
    Check('redenomination bounds', '''SELECT id,old_denomination,new_denomination,old_amount,new_amount,rounding_dust FROM redenomination_events
        WHERE old_denomination=new_denomination OR old_amount<0 OR new_amount<0 OR rounding_dust<0 LIMIT 5''',
          'redenomination event has invalid denominations or negative amounts'),
    Check('legacy will participants', '''SELECT id,testator,beneficiary,amount_allocated FROM legacy_wills
        WHERE testator=beneficiary OR amount_allocated<0 LIMIT 5''',
          'legacy will is self-addressed or has negative allocation'),
    Check('site discovery confidence', '''SELECT id,confidence_pct FROM site_discoveries
        WHERE confidence_pct<10 OR confidence_pct>100 LIMIT 5''',
          'site discovery confidence is out of bounds'),
    Check('research project bounds', '''SELECT id,funding_allocated,progress_pct FROM research_team_projects
        WHERE funding_allocated<0 OR progress_pct<0 OR progress_pct>100 LIMIT 5''',
          'research project funding or progress is out of bounds'),
    Check('transmission event bounds', '''SELECT id,teacher,recipient,chapters_bitmask,trust_snapshot FROM transmission_events
        WHERE teacher=recipient OR chapters_bitmask<0 OR chapters_bitmask>15 OR trust_snapshot<0 OR trust_snapshot>100 LIMIT 5''',
          'transmission event is self-directed or has invalid mask/trust'),
    Check('profession license bounds', '''SELECT id,issued_year,expires_year FROM profession_licenses
        WHERE expires_year<=issued_year LIMIT 5''',
          'profession license expires on or before issue year'),
    Check('religious movement bounds', '''SELECT id,adherents,faith_power FROM religious_movements
        WHERE adherents<0 OR faith_power<0 LIMIT 5''',
          'religious movement recorded negative adherents or faith power'),
    Check('spatial corridor bounds', '''SELECT id,origin_site,dest_site,used_units,capacity_units,stability FROM spatial_corridors
        WHERE origin_site=dest_site OR used_units>capacity_units OR stability<0 OR stability>100 LIMIT 5''',
          'spatial corridor endpoints, capacity, or stability is invalid'),
    Check('spatial freight actual dispatch', '''SELECT l.manifest,l.dispatch,l.corridor,l.units,d.outcome,m.status
        FROM spatial_freight_manifest_links l JOIN spatial_dispatches d ON d.id=l.dispatch
        JOIN spatial_corridors c ON c.id=l.corridor JOIN freight_manifests m ON m.id=l.manifest
        LEFT JOIN spatial_corridor_periods p ON p.corridor=l.corridor AND p.year=l.year
        WHERE p.corridor IS NULL OR d.corridor<>l.corridor OR d.year<>l.year OR d.units<>l.units OR l.units<>m.quantity
           OR m.dispatched_year<>l.year OR c.origin_site<>m.origin_site OR c.dest_site<>m.dest_site
           OR l.initial_stability<>p.stability_after
           OR d.outcome<>CASE WHEN m.status IN ('delivered','partial_loss') AND m.delivered_qty>0 THEN 'delivered'
               WHEN m.status IN ('lost','partial_loss') THEN 'blocked' ELSE 'delayed' END LIMIT 5''',
          'spatial freight history contradicts the single actual carrier manifest'),
    Check('spatial freight annual capacity', '''SELECT p.corridor,p.year,p.capacity,coalesce(sum(l.units),0),c.used_units
        FROM spatial_corridor_periods p JOIN spatial_corridors c ON c.id=p.corridor
        LEFT JOIN spatial_freight_manifest_links l ON l.corridor=p.corridor AND l.year=p.year
        GROUP BY p.corridor,p.year HAVING coalesce(sum(l.units),0)>p.capacity
        OR (p.year=(SELECT max(q.year) FROM spatial_corridor_periods q WHERE q.corridor=p.corridor)
            AND c.used_units<>coalesce(sum(l.units),0)) LIMIT 5''',
          'spatial corridor used units do not reconcile with actual reserved shipment volume'),
    Check('episodic memory bounds', '''SELECT id,salience,valence FROM episodic_memories
        WHERE salience<0 OR salience>100 OR valence<-5 OR valence>5 LIMIT 5''',
          'episodic memory salience or valence is out of bounds'),
    Check('supply chain bounds', '''SELECT id,supplier_site,buyer_site,annual_quota FROM supply_chain_contracts
        WHERE supplier_site=buyer_site OR annual_quota<=0 LIMIT 5''',
          'supply chain contract is self-referential or quota non-positive'),
    Check('supply component conservation', '''SELECT settlement,component_kind,quantity,produced_qty,consumed_qty
        FROM supply_component_stock WHERE quantity<0 OR produced_qty<0 OR consumed_qty<0 OR consumed_qty>produced_qty
        LIMIT 5''', 'supply component stock has an invalid quantity or custody total'),
    Check('ordinary object event bounds', '''SELECT e.id FROM everyday_object_events e
        LEFT JOIN everyday_ritual_objects o ON o.id=e.object_id
        WHERE o.id IS NULL OR e.condition_before<0 OR e.condition_after<0 LIMIT 5''',
          'ordinary object history has a missing object or invalid condition'),
    Check('realm ceiling age bounds', '''SELECT rank_index,ceiling_age FROM realm_definitions
        WHERE rank_index<0 OR rank_index>11 OR ceiling_age<=0 LIMIT 5''',
          'realm definition rank or ceiling age is invalid'),
    Check('formation instance bounds', '''SELECT id,condition_pct,parent_instance FROM formation_instances
        WHERE condition_pct<0 OR condition_pct>100 OR parent_instance=id LIMIT 5''',
          'formation instance condition out of bounds or self-nested'),
    Check('artifact maintenance bounds', '''SELECT id,condition_before,condition_after,cost_paid FROM artifact_maintenance_logs
        WHERE condition_before<0 OR condition_before>100 OR condition_after<0 OR condition_after>100 OR cost_paid<0 LIMIT 5''',
          'artifact maintenance condition or cost is out of bounds'),
    Check('standard certification bounds', '''SELECT id,measured_score,threshold_score FROM standard_certifications
        WHERE measured_score<0 OR measured_score>100 OR threshold_score<1 OR threshold_score>100 LIMIT 5''',
          'standard certification score or threshold is out of bounds'),
    Check('household obligation participants', '''SELECT id,sponsor,beneficiary,annual_cost FROM household_obligations
        WHERE sponsor=beneficiary OR annual_cost<=0 LIMIT 5''',
          'household obligation is self-directed or has non-positive cost'),
    Check('climate state bounds', '''SELECT id,rainfall_idx,harvest_mod_bps FROM climate_year_states
        WHERE rainfall_idx<0 OR rainfall_idx>100 OR harvest_mod_bps<5000 OR harvest_mod_bps>14000 LIMIT 5''',
          'climate year state rainfall or harvest modifier is out of bounds'),
    Check('talisman batch bounds', '''SELECT id,charges_left,charges_total,crafted_year,expires_year FROM talisman_charge_batches
        WHERE charges_left<0 OR charges_left>charges_total OR expires_year<=crafted_year LIMIT 5''',
          'talisman batch charge count or expiry year is invalid'),
    Check('diplomatic offer bounds', '''SELECT id,sender_org,recipient_org,opened_year,expires_year FROM diplomatic_offers
        WHERE sender_org=recipient_org OR expires_year<=opened_year LIMIT 5''',
          'diplomatic offer is self-addressed or has invalid expiry'),
    Check('alchemy batch bounds', '''SELECT b.id,p.purity_pct,p.toxicity_pct,b.remaining,b.produced,b.made,b.expires
        FROM alchemy_batches b LEFT JOIN alchemy_batch_profiles p ON p.batch=b.id
        WHERE b.remaining>b.produced OR b.expires<=b.made OR p.purity_pct>100 OR p.toxicity_pct>100 LIMIT 5''',
          'alchemy batch count, expiry, purity, or toxicity is invalid'),
    Check('ruin strata depth', '''SELECT id,layer_depth FROM ruin_strata
        WHERE layer_depth<1 LIMIT 5''',
          'ruin stratum layer depth must be >= 1'),
    Check('public budget funding bounds', '''SELECT id,amount_requested,amount_funded FROM public_budget_allocations
        WHERE amount_funded<0 OR amount_funded>amount_requested LIMIT 5''',
          'public budget funded amount exceeds requested amount'),
    Check('tribulation trial bounds', '''SELECT id,waves,intensity,readiness_snapshot FROM tribulation_records
        WHERE waves<1 OR waves>9 OR intensity<10 OR intensity>100 OR readiness_snapshot>100 LIMIT 5''',
          'tribulation trial wave, intensity, or readiness out of bounds'),
    Check('ascension readiness bounds', '''SELECT id,readiness_score FROM ascension_attempts
        WHERE readiness_score<0 OR readiness_score>100 LIMIT 5''',
          'ascension attempt readiness score out of bounds'),
    Check('insurance pool balance', '''SELECT id,reserve_balance,premium_rate FROM insurance_pools
        WHERE reserve_balance<0 OR premium_rate<=0 LIMIT 5''',
          'insurance pool reserve balance negative or premium non-positive'),
    Check('trade tariff bounds', '''SELECT id,origin_site,dest_site,rate_bps FROM trade_tariffs
        WHERE origin_site=dest_site OR rate_bps<0 OR rate_bps>2000 LIMIT 5''',
          'trade tariff is self-routed or rate out of bounds'),
    Check('sect exam score bounds', '''SELECT id,score,contrib_snapshot FROM sect_rank_exams
        WHERE score<0 OR score>100 OR contrib_snapshot<0 LIMIT 5''',
          'sect rank exam score or contribution snapshot out of bounds'),
    Check('migration sites distinct', '''SELECT id,origin_site,dest_site FROM migration_records
        WHERE origin_site=dest_site LIMIT 5''',
          'migration record origin equals destination'),
    Check('pill consumption toxicity', '''SELECT id,toxicity_snapshot FROM pill_consumption_logs
        WHERE toxicity_snapshot<0 OR toxicity_snapshot>100 LIMIT 5''',
          'pill consumption toxicity snapshot out of bounds'),
    Check('harvest record bounds', '''SELECT id,base_yield,actual_yield,pollution_penalty_pct FROM harvest_records
        WHERE base_yield<=0 OR actual_yield<0 OR pollution_penalty_pct>40 LIMIT 5''',
          'harvest record yield or pollution penalty out of bounds'),
    Check('beast pedigree acyclicity', '''SELECT beast,parent_a,parent_b,aptitude_score FROM beast_pedigrees
        WHERE parent_a=beast OR parent_b=beast OR (parent_a IS NOT NULL AND parent_a=parent_b)
           OR aptitude_score<1 OR aptitude_score>100 LIMIT 5''',
          'beast pedigree is self-parented or aptitude out of bounds'),
    Check('archive integrity bounds', '''SELECT id,integrity_pct FROM archive_records
        WHERE integrity_pct<0 OR integrity_pct>100 LIMIT 5''',
          'archive record integrity percentage out of bounds'),
    Check('workshop queue duration', '''SELECT id,duration_years FROM workshop_queue_jobs
        WHERE duration_years<1 OR duration_years>4 LIMIT 5''',
          'workshop queue job duration out of bounds'),
    Check('llm budget bounds', '''SELECT year,calls_used,call_limit,tokens_used,token_limit FROM llm_budget_windows
        WHERE calls_used>call_limit OR tokens_used>token_limit LIMIT 5''',
          'llm advice budget usage exceeds configured annual limit'),
    Check('sect tribute distinct orgs', '''SELECT id,payer_org,receiver_org,annual_due FROM sect_tribute_obligations
        WHERE payer_org=receiver_org OR annual_due<=0 LIMIT 5''',
          'sect tribute obligation is self-directed or non-positive'),
    Check('guild market share bounds', '''SELECT id,share_bps FROM guild_market_shares
        WHERE share_bps<0 OR share_bps>10000 LIMIT 5''',
          'guild market share basis points out of bounds'),
    Check('retreat session bounds', '''SELECT id,started_year,planned_end_year,progress_gained FROM retreat_sessions
        WHERE planned_end_year<=started_year OR progress_gained<0 LIMIT 5''',
          'retreat session dates or progress invalid'),
    Check('trade route bounds', '''SELECT id,origin_site,dest_site,condition_pct,safety_pct FROM trade_routes
        WHERE origin_site=dest_site OR condition_pct<0 OR condition_pct>100 OR safety_pct>100 LIMIT 5''',
          'trade route endpoints, condition, or safety out of bounds'),
    Check('lineage memorial condition', '''SELECT id,condition_pct FROM lineage_memorials
        WHERE condition_pct<0 OR condition_pct>100 LIMIT 5''',
          'lineage memorial condition percentage out of bounds'),
    Check('tax exemption bounds', '''SELECT id,granted_year,expires_year,annual_waiver FROM tax_exemptions
        WHERE expires_year<=granted_year OR annual_waiver<=0 LIMIT 5''',
          'tax exemption dates or annual waiver invalid'),
    Check('spiritual oath bounds', '''SELECT id,sworn_year,expires_year,backlash_strain FROM spiritual_oaths
        WHERE expires_year<=sworn_year OR backlash_strain<5 OR backlash_strain>30 LIMIT 5''',
          'spiritual oath dates or backlash strain out of bounds'),
    Check('construct unit bounds', '''SELECT id,charge_pct,integrity_pct FROM construct_units
        WHERE charge_pct<0 OR charge_pct>100 OR integrity_pct<0 OR integrity_pct>100 LIMIT 5''',
          'construct unit charge or integrity out of bounds'),
    Check('cultural festival bounds', '''SELECT id,cost_spent,attendance,cohesion_gain FROM cultural_festivals
        WHERE cost_spent<0 OR attendance<0 OR cohesion_gain>10 LIMIT 5''',
          'cultural festival cost, attendance, or cohesion gain out of bounds'),
    Check('wild herb patch stock', '''SELECT id,stock_units,max_units FROM wild_herb_patches
        WHERE stock_units<0 OR stock_units>max_units LIMIT 5''',
          'wild herb patch stock exceeds capacity or is negative'),
    Check('courier dispatch sites', '''SELECT id,origin_site,dest_site,transit_days FROM courier_dispatches
        WHERE origin_site=dest_site OR transit_days<1 LIMIT 5''',
          'courier dispatch origin equals destination or transit days invalid'),
    Check('dao forum participants', '''SELECT id,participant_count,insight_score FROM dao_forum_sessions
        WHERE participant_count<2 OR insight_score>100 LIMIT 5''',
          'dao forum session has too few participants or invalid insight score'),
    Check('granary reserve bounds', '''SELECT settlement,stock_units,capacity FROM granary_reserves
        WHERE stock_units<0 OR stock_units>capacity LIMIT 5''',
          'granary reserve stock exceeds capacity or is negative'),
    Check('mentor contract bounds', '''SELECT id,mentor,apprentice,progress_pct FROM mentor_contracts
        WHERE mentor=apprentice OR progress_pct<0 OR progress_pct>100 LIMIT 5''',
          'mentor contract self-paired or progress out of bounds'),
    Check('ore deposit reserve bounds', '''SELECT id,remaining_units,initial_units FROM ore_deposits
        WHERE remaining_units<0 OR remaining_units>initial_units LIMIT 5''',
          'ore deposit remaining units exceed initial reserve'),
    Check('academy enrollment tuition', '''SELECT id,tuition_paid,years_completed FROM academy_enrollments
        WHERE tuition_paid<0 OR years_completed<0 LIMIT 5''',
          'academy enrollment tuition or years completed negative'),
    Check('water well bounds', '''SELECT settlement,water_level_pct,contamination_pct FROM water_wells
        WHERE water_level_pct<0 OR water_level_pct>100 OR contamination_pct<0 OR contamination_pct>100 LIMIT 5''',
          'water well level or contamination percentage out of bounds'),
    Check('scriptorium copy bounds', '''SELECT id,parent_copy,fidelity_pct,condition_pct FROM physical_scriptorium_copies
        WHERE parent_copy=id OR fidelity_pct>100 OR condition_pct>100 LIMIT 5''',
          'scriptorium copy self-parented or fidelity/condition out of bounds'),
    Check('caravan escort bounds', '''SELECT id,origin_site,dest_site,wage_paid FROM caravan_escorts
        WHERE origin_site=dest_site OR wage_paid<0 LIMIT 5''',
          'caravan escort endpoints identical or negative wage'),
    Check('clinic admission bounds', '''SELECT id,fee_paid,strain_before,strain_after FROM strain_clinic_admissions
        WHERE fee_paid<0 OR strain_before>100 OR strain_after>100 LIMIT 5''',
          'clinic admission fee or strain out of bounds'),
    Check('crossing bridge bounds', '''SELECT id,toll_fee,condition_pct FROM crossing_bridges
        WHERE toll_fee<1 OR condition_pct<0 OR condition_pct>100 LIMIT 5''',
          'crossing bridge toll fee or condition out of bounds'),
    Check('watch alarm severity', '''SELECT id,severity FROM watch_alarms
        WHERE severity<1 OR severity>5 LIMIT 5''',
          'watch alarm severity out of bounds'),
    Check('textile batch units', '''SELECT id,units_made FROM textile_batches
        WHERE units_made<=0 LIMIT 5''',
          'textile batch recorded non-positive units'),
    Check('cuisine batch bounds', '''SELECT id,portions_made,shelf_years FROM cuisine_batches
        WHERE portions_made<=0 OR shelf_years<1 LIMIT 5''',
          'cuisine batch recorded invalid portions or shelf life'),
    Check('divination confidence bounds', '''SELECT id,confidence_pct FROM divination_logs
        WHERE confidence_pct<1 OR confidence_pct>100 LIMIT 5''',
          'divination reading confidence out of bounds'),
    Check('translation fidelity bounds', '''SELECT id,fidelity_pct FROM translation_editions
        WHERE fidelity_pct<1 OR fidelity_pct>100 LIMIT 5''',
          'translation edition fidelity out of bounds'),
    Check('tribunal restitution bounds', '''SELECT id,restitution FROM institutional_tribunal_rulings
        WHERE restitution<0 LIMIT 5''',
          'tribunal ruling recorded negative restitution'),
    Check('music performance bounds', '''SELECT id,attendance,patronage FROM music_performances
        WHERE attendance<1 OR patronage<0 LIMIT 5''',
          'music performance attendance or patronage out of bounds'),
    Check('formation calibration drift bounds', '''SELECT id,drift_before,drift_after FROM formation_calibrations
        WHERE drift_before<0 OR drift_before>100 OR drift_after<0 OR drift_after>100 LIMIT 5''',
          'formation calibration drift out of bounds'),
    Check('guild auction price bounds', '''SELECT id,reserve_price,hammer_price FROM guild_auction_lots
        WHERE reserve_price<1 OR hammer_price<0 LIMIT 5''',
          'guild auction lot reserve or hammer price out of bounds'),
    Check('ruin expedition bounds', '''SELECT id,crew_size,relic_units FROM ruin_expeditions
        WHERE crew_size<1 OR relic_units<0 LIMIT 5''',
          'ruin expedition crew or relic count out of bounds'),
    Check('boundary inspection upkeep', '''SELECT id,upkeep_spent FROM boundary_inspections
        WHERE upkeep_spent<0 LIMIT 5''',
          'boundary inspection recorded negative upkeep'),
    Check('talisman QA stability bounds', '''SELECT id,stability_pct FROM talisman_qa_tests
        WHERE stability_pct<1 OR stability_pct>100 LIMIT 5''',
          'talisman QA stability out of bounds'),
    Check('pill trial bounds', '''SELECT id,yield_count,impurity_pct FROM pill_trials
        WHERE yield_count<0 OR impurity_pct<0 OR impurity_pct>100 LIMIT 5''',
          'pill trial yield or impurity out of bounds'),
    Check('ferry crossing bounds', '''SELECT id,passengers,fare_revenue FROM ferry_crossings
        WHERE passengers<0 OR fare_revenue<0 LIMIT 5''',
          'ferry crossing passenger or revenue out of bounds'),
    Check('orphan placement stipend', '''SELECT id,stipend FROM orphan_placements
        WHERE stipend<0 LIMIT 5''',
          'orphan placement recorded negative stipend'),
    Check('beacon transmission hops', '''SELECT id,hops FROM beacon_transmissions
        WHERE hops<1 LIMIT 5''',
          'beacon transmission recorded non-positive hops'),
    Check('canal dredging bounds', '''SELECT id,silt_cleared,cost_spent FROM canal_dredging_logs
        WHERE silt_cleared<0 OR cost_spent<0 LIMIT 5''',
          'canal dredging silt or cost out of bounds'),
    Check('artifact appraisal bounds', '''SELECT id,flaw_count,appraised_value FROM artifact_provenance_appraisals
        WHERE flaw_count<0 OR appraised_value<0 LIMIT 5''',
          'artifact appraisal flaw count or value out of bounds'),
    Check('night patrol bounds', '''SELECT id,incidents,detentions FROM night_patrol_logs
        WHERE incidents<0 OR detentions<0 LIMIT 5''',
          'night patrol incident or detention count out of bounds'),
    Check('timber grove bounds', '''SELECT id,timber_cut,saplings_planted FROM timber_grove_logs
        WHERE timber_cut<0 OR saplings_planted<0 LIMIT 5''',
          'timber grove cut or replant count out of bounds'),
    Check('census audit counts', '''SELECT id,actual_count,reported_count FROM census_audit_logs
        WHERE actual_count<0 OR reported_count<0 LIMIT 5''',
          'census audit recorded negative population counts'),
    Check('salt batch bounds', '''SELECT id,units_made,duty_paid FROM salt_batches
        WHERE units_made<1 OR duty_paid<0 LIMIT 5''',
          'salt batch recorded invalid units or duty'),
    Check('relic audit integrity', '''SELECT id,integrity_pct,upkeep_spent FROM relic_audit_logs
        WHERE integrity_pct<0 OR integrity_pct>100 OR upkeep_spent<0 LIMIT 5''',
          'relic audit integrity or upkeep out of bounds'),
    Check('paper batch sheets', '''SELECT id,sheets_made FROM paper_batches
        WHERE sheets_made<1 LIMIT 5''',
          'paper batch recorded non-positive sheets'),
    Check('guild election bounds', '''SELECT id,turnout,margin FROM guild_election_logs
        WHERE turnout<1 OR margin<0 LIMIT 5''',
          'guild election turnout or margin out of bounds'),
    Check('river gauge bounds', '''SELECT id,crest_cm,silt_index FROM river_gauge_readings
        WHERE crest_cm<0 OR silt_index<0 OR silt_index>100 LIMIT 5''',
          'river gauge crest or silt index out of bounds'),
    Check('archive vault audit bounds', '''SELECT id,volumes_checked,restoration_spent FROM archive_vault_audits
        WHERE volumes_checked<1 OR restoration_spent<0 LIMIT 5''',
          'archive vault audit volume or spend out of bounds'),
    Check('granary audit spoilage', '''SELECT id,spoilage_units FROM granary_audit_logs
        WHERE spoilage_units<0 LIMIT 5''',
          'granary audit recorded negative spoilage'),
    Check('charter review quorum', '''SELECT id,quorum_count FROM charter_review_logs
        WHERE quorum_count<1 LIMIT 5''',
          'charter review recorded non-positive quorum'),
    Check('spring audit bounds', '''SELECT id,flow_index,purity_pct FROM spring_audit_logs
        WHERE flow_index<0 OR flow_index>100 OR purity_pct<0 OR purity_pct>100 LIMIT 5''',
          'spring audit flow or purity out of bounds'),
    Check('dye harvest units', '''SELECT id,units_gathered FROM dye_harvest_logs
        WHERE units_gathered<0 LIMIT 5''',
          'dye harvest recorded negative units'),
    Check('courier station bounds', '''SELECT id,mounts_ready,upkeep_spent FROM courier_station_logs
        WHERE mounts_ready<0 OR upkeep_spent<0 LIMIT 5''',
          'courier station mounts or upkeep out of bounds'),
    Check('herb curing bounds', '''SELECT id,bundles_in,bundles_cured FROM herb_curing_logs
        WHERE bundles_in<1 OR bundles_cured<0 LIMIT 5''',
          'herb curing bundle count out of bounds'),
    Check('tax remittance bounds', '''SELECT id,assessed_due,amount_paid FROM tax_remittance_logs
        WHERE assessed_due<1 OR amount_paid<0 LIMIT 5''',
          'tax remittance due or payment out of bounds'),
    Check('levee repair spend', '''SELECT id,work_spent FROM levee_repair_logs
        WHERE work_spent<0 LIMIT 5''',
          'levee repair recorded negative spend'),
    Check('scholar debate attendees', '''SELECT id,attendees FROM scholar_debate_logs
        WHERE attendees<2 LIMIT 5''',
          'scholar debate recorded fewer than two attendees'),
    Check('tomb watch bounds', '''SELECT id,ward_pct,incense_spent FROM tomb_watch_logs
        WHERE ward_pct<0 OR ward_pct>100 OR incense_spent<0 LIMIT 5''',
          'tomb watch ward or incense spend out of bounds'),
    Check('smelting batch ingots', '''SELECT id,ingots_made FROM smelting_batches
        WHERE ingots_made<0 LIMIT 5''',
          'smelting batch recorded negative ingots'),
    Check('almanac edition copies', '''SELECT id,copies_printed FROM almanac_editions
        WHERE copies_printed<1 LIMIT 5''',
          'almanac edition recorded non-positive copies'),
    Check('granary transfer units', '''SELECT id,grain_units FROM granary_transfer_logs
        WHERE grain_units<1 LIMIT 5''',
          'granary transfer recorded non-positive grain'),
    Check('pill audit potency', '''SELECT id,potency_pct FROM pill_audit_logs
        WHERE potency_pct<0 OR potency_pct>100 LIMIT 5''',
          'pill audit potency out of bounds'),
    Check('warehouse audit shrinkage', '''SELECT id,shrinkage_units FROM warehouse_audit_logs
        WHERE shrinkage_units<0 LIMIT 5''',
          'warehouse audit recorded negative shrinkage'),
    Check('drought ration bounds', '''SELECT id,allocation_pct FROM drought_ration_logs
        WHERE allocation_pct<10 OR allocation_pct>100 LIMIT 5''',
          'drought ration allocation out of bounds'),
    Check('apprentice exam score', '''SELECT id,score FROM apprentice_exam_logs
        WHERE score<0 OR score>100 LIMIT 5''',
          'apprentice exam score out of bounds'),
    Check('scripture exam score', '''SELECT id,score FROM scripture_exam_logs
        WHERE score<0 OR score>100 LIMIT 5''',
          'scripture exam score out of bounds'),
    Check('guild fine amount', '''SELECT id,fine_amount FROM guild_fine_logs
        WHERE fine_amount<1 LIMIT 5''',
          'guild fine recorded non-positive amount'),
    Check('clinic supply reserve days', '''SELECT id,reserve_days FROM clinic_supply_logs
        WHERE reserve_days<0 LIMIT 5''',
          'clinic supply audit recorded negative reserve days'),
    Check('quarry audit stability', '''SELECT id,stability_pct FROM quarry_audit_logs
        WHERE stability_pct<0 OR stability_pct>100 LIMIT 5''',
          'quarry audit stability out of bounds'),
    Check('alchemy order bounds', '''SELECT id,qty_ordered,qty_delivered FROM alchemy_order_logs
        WHERE qty_ordered<1 OR qty_delivered<0 LIMIT 5''',
          'alchemy order quantity out of bounds'),
    Check('toll audit bounds', '''SELECT id,expected_toll,collected_toll FROM toll_audit_logs
        WHERE expected_toll<0 OR collected_toll<0 LIMIT 5''',
          'toll audit recorded negative values'),
    Check('school audit cohort', '''SELECT id,cohort_size FROM school_audit_logs
        WHERE cohort_size<0 LIMIT 5''',
          'school audit recorded negative cohort size'),
    Check('well repair cost', '''SELECT id,cost_spent FROM well_repair_logs
        WHERE cost_spent<0 LIMIT 5''',
          'well repair recorded negative cost'),
    Check('fire watch brigade', '''SELECT id,brigade_size FROM fire_watch_logs
        WHERE brigade_size<1 LIMIT 5''',
          'fire watch recorded non-positive brigade size'),
    Check('guild audit reserve', '''SELECT id,reserve_coin FROM guild_audit_logs
        WHERE reserve_coin<0 LIMIT 5''',
          'guild audit recorded negative reserve'),
    Check('ward patrol strength', '''SELECT id,ward_strength FROM ward_patrol_logs
        WHERE ward_strength<0 OR ward_strength>100 LIMIT 5''',
          'ward patrol strength out of bounds'),
    Check('relief audit parcels', '''SELECT id,parcels_checked FROM relief_audit_logs
        WHERE parcels_checked<0 LIMIT 5''',
          'relief audit recorded negative parcels'),
    Check('tribulation prep readiness', '''SELECT id,readiness_pct FROM tribulation_prep_logs
        WHERE readiness_pct<0 OR readiness_pct>100 LIMIT 5''',
          'tribulation prep readiness out of bounds'),
    Check('climate audit anomaly', '''SELECT id,anomaly_index FROM climate_audit_logs
        WHERE anomaly_index<0 OR anomaly_index>100 LIMIT 5''',
          'climate audit anomaly index out of bounds'),
    Check('caravan audit intact pct', '''SELECT id,intact_pct FROM caravan_audit_logs
        WHERE intact_pct<0 OR intact_pct>100 LIMIT 5''',
          'caravan audit intact percentage out of bounds'),
    Check('karma audit burden score', '''SELECT id,burden_score FROM karma_audit_logs
        WHERE burden_score<0 OR burden_score>100 LIMIT 5''',
          'karma audit burden score out of bounds'),
    Check('site audit preservation', '''SELECT id,preservation_pct FROM site_audit_logs
        WHERE preservation_pct<0 OR preservation_pct>100 LIMIT 5''',
          'site audit preservation percentage out of bounds'),
    Check('charity audit households', '''SELECT id,households_aided FROM charity_audit_logs
        WHERE households_aided<0 LIMIT 5''',
          'charity audit recorded negative households aided'),
    Check('mint audit purity', '''SELECT id,purity_pct FROM mint_audit_logs
        WHERE purity_pct<0 OR purity_pct>100 LIMIT 5''',
          'mint audit purity percentage out of bounds'),
    Check('treaty audit compliance', '''SELECT id,compliance_pct FROM treaty_audit_logs
        WHERE compliance_pct<0 OR compliance_pct>100 LIMIT 5''',
          'treaty audit compliance percentage out of bounds'),
    Check('disciple audit morale', '''SELECT id,morale_pct FROM disciple_audit_logs
        WHERE morale_pct<0 OR morale_pct>100 LIMIT 5''',
          'disciple audit morale percentage out of bounds'),
    Check('bridge audit integrity', '''SELECT id,integrity_pct FROM bridge_audit_logs
        WHERE integrity_pct<0 OR integrity_pct>100 LIMIT 5''',
          'bridge audit integrity percentage out of bounds'),
    Check('lineage audit continuity', '''SELECT id,continuity_pct FROM lineage_audit_logs
        WHERE continuity_pct<0 OR continuity_pct>100 LIMIT 5''',
          'lineage audit continuity percentage out of bounds'),
    Check('foundation audit stability', '''SELECT id,stability_pct FROM foundation_audit_logs
        WHERE stability_pct<0 OR stability_pct>100 LIMIT 5''',
          'foundation audit stability percentage out of bounds'),
    Check('market audit stability', '''SELECT id,stability_pct FROM market_audit_logs
        WHERE stability_pct<0 OR stability_pct>100 LIMIT 5''',
          'market audit stability percentage out of bounds'),
    Check('meridian audit flow', '''SELECT id,flow_pct FROM meridian_audit_logs
        WHERE flow_pct<0 OR flow_pct>100 LIMIT 5''',
          'meridian audit flow percentage out of bounds'),
    Check('soil audit fertility', '''SELECT id,fertility_pct FROM soil_audit_logs
        WHERE fertility_pct<0 OR fertility_pct>100 LIMIT 5''',
          'soil audit fertility percentage out of bounds'),
    Check('prison audit occupancy', '''SELECT id,occupancy_pct FROM prison_audit_logs
        WHERE occupancy_pct<0 OR occupancy_pct>100 LIMIT 5''',
          'prison audit occupancy percentage out of bounds'),
    Check('workshop audit throughput', '''SELECT id,throughput_pct FROM workshop_audit_logs
        WHERE throughput_pct<0 OR throughput_pct>100 LIMIT 5''',
          'workshop audit throughput percentage out of bounds'),
    Check('sparring audit safety', '''SELECT id,safety_pct FROM sparring_audit_logs
        WHERE safety_pct<0 OR safety_pct>100 LIMIT 5''',
          'sparring audit safety percentage out of bounds'),
    Check('beast health vitality', '''SELECT id,vitality_pct FROM beast_health_logs
        WHERE vitality_pct<0 OR vitality_pct>100 LIMIT 5''',
          'beast health vitality percentage out of bounds'),
    Check('academy audit score', '''SELECT id,score_pct FROM academy_audit_logs
        WHERE score_pct<0 OR score_pct>100 LIMIT 5''',
          'academy audit score percentage out of bounds'),
    Check('dock audit readiness', '''SELECT id,readiness_pct FROM dock_audit_logs
        WHERE readiness_pct<0 OR readiness_pct>100 LIMIT 5''',
          'dock audit readiness percentage out of bounds'),
    Check('technique audit reliability', '''SELECT id,reliability_pct FROM technique_audit_logs
        WHERE reliability_pct<0 OR reliability_pct>100 LIMIT 5''',
          'technique audit reliability percentage out of bounds'),
    Check('storage audit seal', '''SELECT id,seal_pct FROM storage_audit_logs
        WHERE seal_pct<0 OR seal_pct>100 LIMIT 5''',
          'storage audit seal percentage out of bounds'),
    Check('pollution audit cleanliness', '''SELECT id,cleanliness_pct FROM pollution_audit_logs
        WHERE cleanliness_pct<0 OR cleanliness_pct>100 LIMIT 5''',
          'pollution audit cleanliness percentage out of bounds'),
    Check('insurance audit coverage', '''SELECT id,coverage_pct FROM insurance_audit_logs
        WHERE coverage_pct<0 OR coverage_pct>100 LIMIT 5''',
          'insurance audit coverage percentage out of bounds'),
    Check('inner world coherence', '''SELECT id,coherence_pct FROM inner_world_audits
        WHERE coherence_pct<0 OR coherence_pct>100 LIMIT 5''',
          'inner world audit coherence percentage out of bounds'),
    Check('archive integrity pct', '''SELECT id,integrity_pct FROM archive_integrity_logs
        WHERE integrity_pct<0 OR integrity_pct>100 LIMIT 5''',
          'archive integrity percentage out of bounds'),
    Check('bloodline vitality pct', '''SELECT id,vitality_pct FROM bloodline_audit_logs
        WHERE vitality_pct<0 OR vitality_pct>100 LIMIT 5''',
          'bloodline audit vitality percentage out of bounds'),
    Check('credit coverage pct', '''SELECT id,coverage_pct FROM credit_audit_logs
        WHERE coverage_pct<0 OR coverage_pct>100 LIMIT 5''',
          'credit audit coverage percentage out of bounds'),
    Check('mine safety pct', '''SELECT id,safety_pct FROM mine_audit_logs
        WHERE safety_pct<0 OR safety_pct>100 LIMIT 5''',
          'mine audit safety percentage out of bounds'),
    Check('clinic hygiene pct', '''SELECT id,hygiene_pct FROM clinic_audit_logs
        WHERE hygiene_pct<0 OR hygiene_pct>100 LIMIT 5''',
          'clinic audit hygiene percentage out of bounds'),
    Check('formation alignment pct', '''SELECT id,alignment_pct FROM formation_audit_logs
        WHERE alignment_pct<0 OR alignment_pct>100 LIMIT 5''',
          'formation audit alignment percentage out of bounds'),
    Check('freight throughput pct', '''SELECT id,throughput_pct FROM freight_audit_logs
        WHERE throughput_pct<0 OR throughput_pct>100 LIMIT 5''',
          'freight audit throughput percentage out of bounds'),
    Check('law compliance pct', '''SELECT id,compliance_pct FROM law_audit_logs
        WHERE compliance_pct<0 OR compliance_pct>100 LIMIT 5''',
          'law audit compliance percentage out of bounds'),
    Check('tariff collection pct', '''SELECT id,collection_pct FROM tariff_audit_logs
        WHERE collection_pct<0 OR collection_pct>100 LIMIT 5''',
          'tariff audit collection percentage out of bounds'),
    Check('alchemy purity pct', '''SELECT id,purity_pct FROM alchemy_audit_logs
        WHERE purity_pct<0 OR purity_pct>100 LIMIT 5''',
          'alchemy audit purity percentage out of bounds'),
    Check('ruin containment pct', '''SELECT id,containment_pct FROM ruin_audit_logs
        WHERE containment_pct<0 OR containment_pct>100 LIMIT 5''',
          'ruin audit containment percentage out of bounds'),
    Check('patrol coverage pct', '''SELECT id,coverage_pct FROM patrol_audit_logs
        WHERE coverage_pct<0 OR coverage_pct>100 LIMIT 5''',
          'patrol audit coverage percentage out of bounds'),
    Check('talisman reliability pct', '''SELECT id,reliability_pct FROM talisman_audit_logs
        WHERE reliability_pct<0 OR reliability_pct>100 LIMIT 5''',
          'talisman audit reliability percentage out of bounds'),
    Check('diplomacy goodwill pct', '''SELECT id,goodwill_pct FROM diplomacy_audit_logs
        WHERE goodwill_pct<0 OR goodwill_pct>100 LIMIT 5''',
          'diplomacy audit goodwill percentage out of bounds'),
    Check('artifact integrity pct', '''SELECT id,integrity_pct FROM artifact_audit_logs
        WHERE integrity_pct<0 OR integrity_pct>100 LIMIT 5''',
          'artifact audit integrity percentage out of bounds'),
    Check('timber canopy pct', '''SELECT id,canopy_pct FROM timber_audit_logs
        WHERE canopy_pct<0 OR canopy_pct>100 LIMIT 5''',
          'timber audit canopy percentage out of bounds'),
    Check('granary reserve pct', '''SELECT id,reserve_pct FROM granary_supply_logs
        WHERE reserve_pct<0 OR reserve_pct>100 LIMIT 5''',
          'granary supply reserve percentage out of bounds'),
    Check('succession continuity pct', '''SELECT id,continuity_pct FROM succession_audit_logs
        WHERE continuity_pct<0 OR continuity_pct>100 LIMIT 5''',
          'succession audit continuity percentage out of bounds'),
    Check('doctrine orthodoxy pct', '''SELECT id,orthodoxy_pct FROM doctrine_audit_logs
        WHERE orthodoxy_pct<0 OR orthodoxy_pct>100 LIMIT 5''',
          'doctrine audit orthodoxy percentage out of bounds'),
    Check('household resilience pct', '''SELECT id,resilience_pct FROM household_audit_logs
        WHERE resilience_pct<0 OR resilience_pct>100 LIMIT 5''',
          'household audit resilience percentage out of bounds'),
    Check('waterway navigability pct', '''SELECT id,navigability_pct FROM waterway_audit_logs
        WHERE navigability_pct<0 OR navigability_pct>100 LIMIT 5''',
          'waterway audit navigability percentage out of bounds'),
    Check('seclusion safety pct', '''SELECT id,safety_pct FROM seclusion_audit_logs
        WHERE safety_pct<0 OR safety_pct>100 LIMIT 5''',
          'seclusion audit safety percentage out of bounds'),
    Check('guild charter compliance pct', '''SELECT id,compliance_pct FROM guild_charter_audit_logs
        WHERE compliance_pct<0 OR compliance_pct>100 LIMIT 5''',
          'guild charter audit compliance percentage out of bounds'),
    Check('spring vein vitality pct', '''SELECT id,vitality_pct FROM spring_vein_audits
        WHERE vitality_pct<0 OR vitality_pct>100 LIMIT 5''',
          'spring vein audit vitality percentage out of bounds'),
    Check('relief fund solvency pct', '''SELECT id,solvency_pct FROM relief_fund_audits
        WHERE solvency_pct<0 OR solvency_pct>100 LIMIT 5''',
          'relief fund audit solvency percentage out of bounds'),
    Check('school funding pct', '''SELECT id,funding_pct FROM school_funding_audits
        WHERE funding_pct<0 OR funding_pct>100 LIMIT 5''',
          'school funding audit percentage out of bounds'),
    Check('workshop safety pct', '''SELECT id,safety_pct FROM workshop_safety_audits
        WHERE safety_pct<0 OR safety_pct>100 LIMIT 5''',
          'workshop safety audit percentage out of bounds'),
    Check('scripture vault preservation pct', '''SELECT id,preservation_pct FROM scripture_vault_audits
        WHERE preservation_pct<0 OR preservation_pct>100 LIMIT 5''',
          'scripture vault preservation percentage out of bounds'),
    Check('river bank stability pct', '''SELECT id,stability_pct FROM river_bank_audits
        WHERE stability_pct<0 OR stability_pct>100 LIMIT 5''',
          'river bank stability percentage out of bounds'),
    Check('courier reliability pct', '''SELECT id,reliability_pct FROM courier_audit_logs
        WHERE reliability_pct<0 OR reliability_pct>100 LIMIT 5''',
          'courier audit reliability percentage out of bounds'),
    Check('mint reserve backing pct', '''SELECT id,backing_pct FROM mint_reserve_audits
        WHERE backing_pct<0 OR backing_pct>100 LIMIT 5''',
          'mint reserve backing percentage out of bounds'),
    Check('cadastral accuracy pct', '''SELECT id,accuracy_pct FROM cadastral_audit_logs
        WHERE accuracy_pct<0 OR accuracy_pct>100 LIMIT 5''',
          'cadastral audit accuracy percentage out of bounds'),
    Check('herb garden vitality pct', '''SELECT id,vitality_pct FROM herb_garden_audits
        WHERE vitality_pct<0 OR vitality_pct>100 LIMIT 5''',
          'herb garden vitality percentage out of bounds'),
    Check('festival observance pct', '''SELECT id,observance_pct FROM festival_audit_logs
        WHERE observance_pct<0 OR observance_pct>100 LIMIT 5''',
          'festival audit observance percentage out of bounds'),
    Check('auction integrity pct', '''SELECT id,integrity_pct FROM auction_audit_logs
        WHERE integrity_pct<0 OR integrity_pct>100 LIMIT 5''',
          'auction audit integrity percentage out of bounds'),
    Check('climate station calibration pct', '''SELECT id,calibration_pct FROM climate_station_audits
        WHERE calibration_pct<0 OR calibration_pct>100 LIMIT 5''',
          'climate station calibration percentage out of bounds'),
    Check('pill vault retention pct', '''SELECT id,retention_pct FROM pill_vault_audits
        WHERE retention_pct<0 OR retention_pct>100 LIMIT 5''',
          'pill vault retention percentage out of bounds'),
    Check('orphanage care pct', '''SELECT id,care_pct FROM orphanage_audit_logs
        WHERE care_pct<0 OR care_pct>100 LIMIT 5''',
          'orphanage audit care percentage out of bounds'),
    Check('salt reserve integrity pct', '''SELECT id,integrity_pct FROM salt_reserve_audits
        WHERE integrity_pct<0 OR integrity_pct>100 LIMIT 5''',
          'salt reserve audit integrity percentage out of bounds'),
    Check('tomb seal pct', '''SELECT id,seal_pct FROM tomb_audit_logs
        WHERE seal_pct<0 OR seal_pct>100 LIMIT 5''',
          'tomb audit seal percentage out of bounds'),
    Check('boundary post readiness pct', '''SELECT id,readiness_pct FROM boundary_post_audits
        WHERE readiness_pct<0 OR readiness_pct>100 LIMIT 5''',
          'boundary post audit readiness percentage out of bounds'),
)


TRANSIENT = {'standing leaders', 'lease ownership'}


def run(db, full=False):
    """Run.

    Parameters: db, full.
    """
    findings = []
    for check in CHECKS:
        if check.expensive and not full:
            continue
        started = perf_counter()
        examples = tuple(db.execute(check.query))
        if examples:
            findings.append(Finding(check.name, check.summary, examples, perf_counter() - started))
    if full:
        start = perf_counter()
        orphaned = tuple(db.execute('SELECT * FROM pragma_foreign_key_check LIMIT 7'))
        if orphaned:
            findings.append(Finding('foreign keys', 'broken database references',
                            orphaned, perf_counter() - start))
        start = perf_counter()
        integrity = tuple(row for row in db.execute('PRAGMA quick_check(7)') if row != ('ok',))
        if integrity:
            findings.append(Finding('sqlite quick check', 'possible storage damage',
                            integrity, perf_counter() - start))
    return findings


def inspect(world, args):
    """Inspect.

    Parameters: world, args.
    """
    if args not in ([], ['full']):
        raise ValueError('Use audit or audit full.')
    begin = perf_counter()
    with world.db:
        world.db.execute('BEGIN')
        current = world.year
        findings = run(world.db, bool(args))
    errors = sum(finding.name not in TRANSIENT for finding in findings)
    followups = len(findings) - errors
    print(f'Audit at year {current:,} | {errors} failed checks | {followups} pending updates '
          f'| {perf_counter()-begin:.2f}s')
    for result in findings:
        label = 'pending' if result.name in TRANSIENT else 'failed'
        print(f'  {label} | {result.name} | {result.summary}')
        for example in result.examples:
            print('   ', *example)
