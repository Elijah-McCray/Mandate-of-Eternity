"""Read-only checks for domain invariants and SQLite integrity."""

from dataclasses import dataclass
from time import perf_counter


@dataclass(frozen=True)
class Check:
    name: str
    query: str
    summary: str
    expensive: bool = False


@dataclass(frozen=True)
class Finding:
    name: str
    summary: str
    examples: tuple
    elapsed: float


CHECKS=(
    Check('resettlement payments','''SELECT a.placement,a.paid,coalesce(sum(p.funds),0)
        FROM resettlement_awards a LEFT JOIN resettlement_payments p ON p.placement=a.placement
        GROUP BY a.placement HAVING a.paid<>coalesce(sum(p.funds),0) LIMIT 5''',
          'resettlement awards differ from their payment records'),
    Check('relocation provision custody','''SELECT p.plan,p.packed,p.used,p.released
        FROM relocation_provisions p JOIN relocation_plans r ON r.id=p.plan
        LEFT JOIN relocation_provision_entries e ON e.plan=p.plan GROUP BY p.plan
        HAVING p.packed<>coalesce(sum(e.quantity) FILTER (WHERE e.action='packed'),0)
            OR p.used<>coalesce(sum(e.quantity) FILTER (WHERE e.action='used'),0)
            OR p.released<>coalesce(sum(e.quantity) FILTER (WHERE e.action='released'),0)
            OR p.settled IS NOT r.closed LIMIT 5''',
          'relocation food commitments differ from provision movements or plan closure'),
    Check('grain contract spoilage','''SELECT c.id,c.spoiled,coalesce(sum(d.spoiled),0)
        FROM grain_contracts c LEFT JOIN grain_contract_delays d ON d.contract=c.id
        GROUP BY c.id HAVING c.spoiled<>coalesce(sum(d.spoiled),0) LIMIT 5''',
          'grain contract spoilage differs from its delay records'),
    Check('latest census','''SELECT year,population,actual FROM (
        SELECT year,population,(SELECT count(*) FROM people WHERE death IS NULL) AS actual
        FROM yearly ORDER BY year DESC LIMIT 1
    ) WHERE population<>actual LIMIT 5''','latest world census differs from live records'),
    Check('population history','''SELECT y.year,y.population,p.population+y.births-y.deaths AS expected
        FROM yearly y JOIN yearly p ON p.year=y.year-1
        WHERE y.population<>p.population+y.births-y.deaths LIMIT 5''','annual births and deaths do not reconcile'),
    Check('settlement census','''WITH residents AS (
        SELECT home,count(*) AS alive FROM people WHERE death IS NULL GROUP BY home
    ) SELECT s.id,s.population,coalesce(r.alive,0) FROM settlements s LEFT JOIN residents r ON r.home=s.id
        WHERE s.population<>coalesce(r.alive,0) LIMIT 5''','settlement totals differ from resident assignments'),
    Check('resident location','''SELECT id FROM people WHERE death IS NULL AND home IS NULL LIMIT 5''',
          'living people have no settlement'),
    Check('household location','''SELECT m.household,m.person,h.home,p.home
        FROM household_members m JOIN households h ON h.id=m.household JOIN people p ON p.id=m.person
        WHERE m.departed IS NULL AND (p.death IS NOT NULL OR h.dissolved IS NOT NULL OR h.home<>p.home) LIMIT 5''',
          'active household members are dead, displaced or attached to a closed household'),
    Check('household stewards','''SELECT h.id,h.steward FROM households h
        WHERE h.dissolved IS NULL AND NOT EXISTS (
            SELECT 1 FROM household_members m WHERE m.household=h.id AND m.person=h.steward
                AND m.departed IS NULL) LIMIT 5''','an active household has no active steward'),
    Check('recorded kin','''SELECT c.id,c.mother,c.father FROM people c
        LEFT JOIN people a ON a.id=c.mother LEFT JOIN people b ON b.id=c.father
        WHERE a.birth>=c.birth OR b.birth>=c.birth LIMIT 5''','recorded parent chronology is impossible',True),
    Check('child care','''SELECT c.id,c.person,c.guardian FROM care_placements c
        JOIN people p ON p.id=c.person LEFT JOIN people g ON g.id=c.guardian
        WHERE c.ended IS NULL AND (p.death IS NOT NULL OR g.death IS NOT NULL OR g.home<>p.home) LIMIT 5''',
          'active placement has a deceased or absent participant'),
    Check('artifact ownership','''SELECT a.id,a.owner,p.death FROM artifacts a LEFT JOIN people p ON p.id=a.owner
        WHERE (a.lost IS NULL AND (a.owner IS NULL OR p.death IS NOT NULL)) OR
              (a.lost IS NOT NULL AND a.owner IS NOT NULL) LIMIT 5''','artifact ownership conflicts with its status'),
    Check('technique status','''SELECT t.id,t.lost_year FROM techniques t WHERE t.lost_year IS NOT NULL
        AND EXISTS (SELECT 1 FROM knowledge k JOIN people p ON p.id=k.person WHERE k.technique=t.id
            AND p.death IS NULL) LIMIT 5''','a technique marked lost has a living practitioner'),
    Check('active buildings','''SELECT f.id,f.condition FROM civic_facilities f
        WHERE f.closed IS NULL AND f.condition<=0 LIMIT 5''','closed facilities are marked active'),
    Check('standing leaders','''SELECT c.settlement,c.leader,p.home FROM councils c JOIN people p ON p.id=c.leader
        WHERE p.death IS NOT NULL OR p.home<>c.settlement LIMIT 5''','town councils are awaiting a replacement'),
    Check('ballots','''SELECT e.id,e.electorate,count(b.voter) FROM municipal_elections e
        LEFT JOIN municipal_ballots b ON b.election=e.id GROUP BY e.id
        HAVING count(b.voter)<>e.electorate LIMIT 5''','representative electorates differ from stored ballots'),
    Check('election totals','''SELECT m.election,m.person,m.votes,count(b.voter) FROM municipal_candidates m
        LEFT JOIN municipal_ballots b ON b.election=m.election AND b.candidate=m.person
        GROUP BY m.election,m.person HAVING count(b.voter)<>m.votes LIMIT 5''','candidate totals differ from ballots'),
    Check('water flow','''SELECT w.settlement,w.year FROM water_years w
        WHERE w.local_runoff+w.inflow<>w.used+w.outflow LIMIT 5''','water flow fails local accounting'),
    Check('drainage direction','''SELECT a.settlement,a.downstream,a.elevation,b.elevation FROM catchments a
        JOIN catchments b ON b.settlement=a.downstream WHERE b.elevation>=a.elevation LIMIT 5''',
          'water flows uphill between catchments'),
    Check('civic bond principal','''SELECT b.id,b.principal,coalesce(sum(s.contribution),0)
        FROM civic_bonds b LEFT JOIN bond_subscriptions s ON s.bond=b.id GROUP BY b.id
        HAVING b.principal<>coalesce(sum(s.contribution),0) LIMIT 5''','bond principal differs from subscriptions'),
    Check('sect endowments','''SELECT e.sect,e.balance,coalesce(sum(l.amount),0) FROM sect_endowments e
        LEFT JOIN sect_financial_entries l ON l.sect=e.sect GROUP BY e.sect
        HAVING e.balance<>coalesce(sum(l.amount),0) LIMIT 5''','endowment balances differ from their signed ledgers'),
    Check('civic motion ballots','''SELECT m.id,m.supporting,m.opposed FROM civic_motions m
        LEFT JOIN motion_votes v ON v.motion=m.id GROUP BY m.id
        HAVING m.supporting<>coalesce(sum(v.weight) FILTER (WHERE v.support=1),0)
            OR m.opposed<>coalesce(sum(v.weight) FILTER (WHERE v.support=0),0) LIMIT 5''',
          'recorded civic motion scores differ from ballot weights'),
    Check('household contract deliveries','''SELECT o.id,o.delivered,coalesce(sum(d.units),0) FROM local_contracts o
        LEFT JOIN contract_deliveries d ON d.contract=o.id GROUP BY o.id
        HAVING o.delivered<>coalesce(sum(d.units),0) OR
          (o.ended IS NULL AND o.reserve<>(o.units-o.delivered)*o.unit_price) LIMIT 5''',
        'contract deliveries or escrow differ from their ledger'),
    Check('working loan payments','''SELECT l.id,l.remaining,l.principal+l.fee-coalesce(sum(p.amount),0)
        FROM working_loans l LEFT JOIN working_loan_payments p ON p.loan=l.id GROUP BY l.id
        HAVING l.remaining<>l.principal+l.fee-coalesce(sum(p.amount),0) LIMIT 5''',
        'outstanding workshop credit differs from recorded payments'),
    Check('fair receipts','''SELECT f.festival,f.sales,f.transactions FROM trade_fairs f
        LEFT JOIN fair_receipts r ON r.festival=f.festival GROUP BY f.festival
        HAVING f.sales<>coalesce(sum(r.payment),0) OR f.transactions<>count(r.household) LIMIT 5''',
        'fair totals differ from recorded receipts'),
    Check('spirit well draws','''SELECT w.settlement,w.year,w.granted,coalesce(sum(d.units),0)
        FROM spirit_well_years w LEFT JOIN spirit_well_draws d ON d.settlement=w.settlement AND d.year=w.year
        GROUP BY w.settlement,w.year HAVING w.granted<>coalesce(sum(d.units),0) LIMIT 5''',
        'qi allocations differ from the recorded draws'),
    Check('personal estate balances','''SELECT e.person,e.balance,e.town_share+coalesce(sum(p.amount),0)
        FROM personal_estates e LEFT JOIN personal_distributions p ON p.estate=e.person
        GROUP BY e.person HAVING e.settlement IS NOT NULL
            AND e.balance<>e.town_share+coalesce(sum(p.amount),0) LIMIT 5''',
        'estate payments do not reconcile to its cash balance'),
    Check('clan pedigree links','''SELECT c.clan,c.person,c.linked_parent FROM clan_pedigrees c
        JOIN people p ON p.id=c.person LEFT JOIN clan_pedigrees a ON a.clan=c.clan AND a.person=c.linked_parent
        WHERE c.generation>0 AND (a.person IS NULL OR c.generation<>a.generation+1
            OR c.linked_parent NOT IN (coalesce(p.mother,-1),coalesce(p.father,-1))) LIMIT 5''',
        'recorded clan descent has an invalid parent or generation'),
    Check('warehouse stock','''SELECT c.settlement,c.product,c.amount,coalesce(sum(l.amount),0)
        FROM depot_cargo c LEFT JOIN depot_ledger l ON l.settlement=c.settlement AND l.product=c.product
        GROUP BY c.settlement,c.product HAVING c.amount<>coalesce(sum(l.amount),0) LIMIT 5''',
        'warehouse stock differs from warehouse movements'),
    Check('ferry capacity','''SELECT s.first,s.second,s.year,s.used,coalesce(sum(p.seats),0)
        FROM ferry_service s LEFT JOIN ferry_passage p ON p.first=s.first AND p.second=s.second AND p.year=s.year
        GROUP BY s.first,s.second,s.year HAVING s.used<>coalesce(sum(p.seats),0) LIMIT 5''',
        'ferry capacity used differs from recorded passages'),
    Check('river cargo','''SELECT s.id,s.loaded,s.afloat,coalesce(sum(e.quantity),0) FROM river_shipments s
        LEFT JOIN river_cargo_events e ON e.shipment=s.id AND e.event='water damage'
        GROUP BY s.id HAVING s.loaded<>s.afloat+coalesce(sum(e.quantity),0)
            OR s.escrow<>CASE WHEN s.closed IS NULL THEN s.loaded*s.unit_price ELSE 0 END LIMIT 5''',
        'river cargo or escrow does not match loading and water damage'),
    Check('grain lot balance','''SELECT l.id,l.original,l.remaining,coalesce(sum(m.quantity),0) FROM grain_lots l
        LEFT JOIN grain_movements m ON m.lot=l.id GROUP BY l.id
        HAVING l.original<>l.remaining+coalesce(sum(m.quantity),0) LIMIT 5''',
        'grain lot inventory differs from the recorded releases and losses'),
    Check('civil collections','''SELECT c.id,c.collected,coalesce(sum(r.amount),0) FROM civil_cases c
        LEFT JOIN restitution_payments r ON r.case_id=c.id GROUP BY c.id
        HAVING c.collected<>coalesce(sum(r.amount),0) LIMIT 5''','case collections differ from restitution records'),
    Check('caravan endpoints','''SELECT c.id,c.seller,c.buyer FROM caravan_contracts c
        WHERE c.seller<>(SELECT r.settlement FROM caravan_route r WHERE r.contract=c.id ORDER BY r.ordinal LIMIT 1)
            OR c.buyer<>(SELECT r.settlement FROM caravan_route r WHERE r.contract=c.id ORDER BY r.ordinal DESC LIMIT 1)
            OR NOT EXISTS (SELECT 1 FROM caravan_route r WHERE r.contract=c.id) LIMIT 5''',
          'freight route endpoints differ from its contract'),
    Check('ongoing expeditions','''SELECT m.expedition,m.person FROM expedition_members m
        JOIN expeditions e ON e.id=m.expedition
        WHERE m.released IS NULL AND e.ended IS NOT NULL LIMIT 5''','completed expeditions retain active participants'),
    Check('recorded illness','''SELECT e.id,e.person FROM illness_episodes e JOIN people p ON p.id=e.person
        WHERE e.resolved IS NULL AND p.death IS NOT NULL LIMIT 5''','unresolved illness belongs to a deceased person'),
    Check('school enrollment','''SELECT e.school,e.person FROM school_enrollment e JOIN schools s ON s.id=e.school
        JOIN people p ON p.id=e.person
        WHERE e.departed IS NULL AND (s.closed IS NOT NULL OR p.death IS NOT NULL OR p.home<>s.settlement) LIMIT 5''',
          'active student is absent or attached to a closed school'),
    Check('lease ownership','''SELECT l.plot,l.household FROM land_leases l JOIN farm_plots p ON p.id=l.plot
        JOIN households h ON h.id=l.household
        WHERE l.ended IS NULL AND h.home<>p.settlement LIMIT 5''','an active lease belongs to a household that moved'),
)


TRANSIENT={'standing leaders','lease ownership'}


def run(db, full=False):
    findings=[]
    for check in CHECKS:
        if check.expensive and not full:
            continue
        started=perf_counter()
        examples=tuple(db.execute(check.query))
        if examples:
            findings.append(Finding(check.name,check.summary,examples,perf_counter()-started))
    if full:
        start=perf_counter()
        orphaned=tuple(db.execute('SELECT * FROM pragma_foreign_key_check LIMIT 7'))
        if orphaned:
            findings.append(Finding('foreign keys','broken database references',orphaned,perf_counter()-start))
        start=perf_counter()
        integrity=tuple(row for row in db.execute('PRAGMA quick_check(7)') if row!=('ok',))
        if integrity:
            findings.append(Finding('sqlite quick check','possible storage damage',integrity,perf_counter()-start))
    return findings


def inspect(world, args):
    if args not in ([],['full']):
        raise ValueError('Use audit or audit full.')
    begin=perf_counter()
    with world.db:
        world.db.execute('BEGIN')
        current=world.year
        findings=run(world.db,bool(args))
    errors=sum(finding.name not in TRANSIENT for finding in findings)
    followups=len(findings)-errors
    print(f'Audit at year {current:,} | {errors} failed checks | {followups} pending updates '
          f'| {perf_counter()-begin:.2f}s')
    for result in findings:
        label='pending' if result.name in TRANSIENT else 'failed'
        print(f'  {label} | {result.name} | {result.summary}')
        for example in result.examples:
            print('   ',*example)
