"""Regional review of civil judgments with bonds and independent hearing records."""

from mandate_sim.world.civilization import record
from mandate_sim.institutions.community import debit
from mandate_sim.economy import labor_capacity


SCHEMA = """
CREATE TABLE legal_appeals(
    case_id INTEGER PRIMARY KEY REFERENCES civil_cases(id), appellate_town INTEGER NOT NULL REFERENCES settlements(id),
    appellant INTEGER NOT NULL REFERENCES people(id), filed INTEGER NOT NULL,
    due INTEGER NOT NULL, deposit INTEGER NOT NULL CHECK(deposit>=0),
    decided INTEGER, reviewer INTEGER REFERENCES people(id),
    outcome TEXT CHECK(outcome IN ('upheld','reduced','returned')),
    old_award INTEGER NOT NULL CHECK(old_award>=0), new_award INTEGER,
    CHECK((decided IS NULL AND outcome IS NULL) OR (decided IS NOT NULL AND outcome IS NOT NULL))
);
CREATE INDEX legal_appeal_due ON legal_appeals(due,case_id) WHERE decided IS NULL;
CREATE TABLE recent_legal_review(
    settlement INTEGER PRIMARY KEY REFERENCES settlements(id), last_year INTEGER NOT NULL,
    affirmed INTEGER NOT NULL DEFAULT 0, modified INTEGER NOT NULL DEFAULT 0
);
"""


def review_town(db, home):
    """Review town.

    Parameters: db, home.
    """
    return db.execute('''WITH neighbors AS (
        SELECT CASE WHEN first=? THEN second ELSE first END home,trust
        FROM regional_relations WHERE (first=? OR second=?) AND pact_since IS NOT NULL
    ) SELECT c.settlement FROM neighbors n JOIN councils c ON c.settlement=n.home
        JOIN people p ON p.id=c.leader
        WHERE p.death IS NULL AND p.home=c.settlement ORDER BY n.trust DESC,c.settlement LIMIT 1''',
                      (home, home, home)).fetchone()


def filing(db, year):
    """Filing.

    Parameters: db, year.
    """
    for cid, home, claimant, respondent, award, assessment, ambition, loyalty in db.execute('''SELECT
        c.id,
        c.settlement,
        c.claimant,
        c.respondent,
        c.award,
        c.assessment,
        p.ambition,
        p.loyalty
    FROM civil_cases c JOIN people p ON p.id=c.respondent
        WHERE c.resolved=? AND c.verdict='liable' AND c.award>=5 AND p.death IS NULL
          AND p.ambition+p.loyalty>=120 AND NOT EXISTS (SELECT 1 FROM legal_appeals a WHERE a.case_id=c.id)
        ORDER BY c.id''', (year,)).fetchall():
        if ambition - loyalty < 5 and assessment > 73:
            continue
        venue = review_town(db, home)
        if not venue:
            continue
        deposit = debit(db, respondent, claimant, 2)
        if not deposit:
            continue
        db.execute('''INSERT INTO legal_appeals(case_id,appellate_town,appellant,filed,due,deposit,old_award)
            VALUES(?,?,?,?,?,?,?)''', (cid, venue[0], respondent, year, year + 1, deposit, award))
        record(db, year, 'legal_appeal_filed', respondent,
               f'Appealed case #{cid} to settlement #{venue[0]}')


def venue_available(db, first, second):
    """Venue available.

    Parameters: db, first, second.
    """
    return db.execute('SELECT 1 FROM regional_relations WHERE first=? AND second=? AND pact_since IS NOT NULL',
                      tuple(sorted((first, second)))).fetchone() is not None


def reviewer(db, home, appellant, claimant, year):
    """Reviewer.

    Parameters: db, home, appellant, claimant, year.
    """
    candidates = db.execute('''SELECT p.id,p.comprehension,p.loyalty,coalesce(n.reputation,50)
        FROM councils c JOIN people p ON p.home=c.settlement LEFT JOIN npc_state n ON n.person=p.id
        WHERE c.settlement=? AND p.death IS NULL AND ?-p.birth BETWEEN 28 AND 78
          AND p.id NOT IN (?,?) AND NOT EXISTS (SELECT 1 FROM illness_episodes i
              WHERE i.person=p.id AND i.resolved IS NULL)
        ORDER BY p.id=c.leader DESC,p.comprehension+p.loyalty DESC,p.id''',
                            (home, year, appellant, claimant)).fetchall()
    available = labor_capacity.service_slots(db, year, [row[0] for row in candidates],
                                             'civic deliberation', 12)
    if not available:
        return None
    official = available[0]
    return next(row for row in candidates if row[0] == official)


def reimburse(db, person, deposit):
    """Reimburse.

    Parameters: db, person, deposit.
    """
    if deposit:
        db.execute('''INSERT INTO personal_savings VALUES(?,?) ON CONFLICT(person) DO UPDATE SET
            amount=personal_savings.amount+excluded.amount''', (person, deposit))


def decide(db, year):
    """Decide.

    Parameters: db, year.
    """
    rows = db.execute('''SELECT
        a.case_id,
        a.appellate_town,
        a.appellant,
        a.filed,
        a.deposit,
        a.old_award,
        c.settlement,
        c.claimant,
        c.assessment,
        c.collected
    FROM legal_appeals a JOIN civil_cases c ON c.id=a.case_id
        WHERE a.decided IS NULL AND a.due<=? ORDER BY a.due,a.case_id''', (year,)).fetchall()
    for cid, venue, appellant, filed, deposit, old, home, claimant, assessment, collected in rows:
        panel = reviewer(db, venue, appellant, claimant,
                         year) if venue_available(db, venue, home) else None
        if panel is None:
            if year - filed < 4:
                db.execute('UPDATE legal_appeals SET due=? WHERE case_id=?', (year + 1, cid))
                continue
            outcome = 'returned'
            new = old
            official = None
        else:
            official, judgment, loyalty, standing = panel
            independent = judgment // 7 + loyalty // 9 + standing // 10
            reduction = max(0, (83 - (assessment or 0)) // 6) if independent >= 25 else 0
            new = max(collected, old - reduction)
            outcome = 'reduced' if new < old else 'upheld'
        if outcome == 'upheld':
            db.execute(
                'UPDATE settlement_economy SET treasury=treasury+? WHERE settlement=?', (deposit, venue))
        else:
            reimburse(db, appellant, deposit)
        db.execute('UPDATE civil_cases SET award=? WHERE id=?', (new, cid))
        db.execute('UPDATE legal_appeals SET decided=?,reviewer=?,outcome=?,new_award=? WHERE case_id=?',
                   (year, official, outcome, new, cid))
        if official is not None:
            labor_capacity.record_service(
                db, year, official, 'civic deliberation', 'legal appeal', cid)
        db.execute('''INSERT INTO recent_legal_review(settlement,last_year,affirmed,modified)
            VALUES(?,?,?,?) ON CONFLICT(settlement) DO UPDATE SET last_year=excluded.last_year,
            affirmed=affirmed+excluded.affirmed,modified=modified+excluded.modified''',
                   (venue, year, int(outcome == 'upheld'), int(outcome == 'reduced')))
        detail = f'Case #{cid} {outcome} on review; award {new} coins'
        ev = record(db, year, 'legal_appeal_decided', appellant, detail)
        if outcome in ('reduced', 'upheld') and db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='news_notices'"
        ).fetchone():
            from mandate_sim.society import news
            news.add_notice(db, year, venue, 'government', detail,
                            event=ev, witness=official, lifetime=5)
            if home != venue:
                news.add_notice(db, year, home, 'government', detail,
                                event=None, witness=official, lifetime=5)


def inspect(db, town=None):
    """Inspect.

    Parameters: db, town.
    """
    for cid, venue, appellant, filed, due, outcome, old, new in db.execute('''SELECT
        case_id,
        appellate_town,
        appellant,
        filed,
        due,
        outcome,
        old_award,
        new_award
    FROM legal_appeals
        WHERE (? IS NULL OR appellate_town=?) ORDER BY filed DESC,case_id DESC LIMIT 35''', (town, town)):
        print(f'Case #{cid} | appellate town #{venue} | appellant #{appellant} | filed {filed} ' +
              (f'| {outcome} | award {old} to {new}' if outcome else f'| pending until {due}'))
