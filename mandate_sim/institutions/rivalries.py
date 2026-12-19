"""Sect relations, disputed patronage, and negotiated cooperation."""

from dataclasses import dataclass

from mandate_sim.world.civilization import record
from mandate_sim.society.society import rng_for


SCHEMA = """
CREATE TABLE sect_relations(
    first INTEGER NOT NULL REFERENCES organizations(id), second INTEGER NOT NULL REFERENCES organizations(id),
    trust INTEGER NOT NULL CHECK(trust BETWEEN 0 AND 100),
    rivalry INTEGER NOT NULL CHECK(rivalry BETWEEN 0 AND 100),
    contact INTEGER NOT NULL, updated INTEGER NOT NULL,
    PRIMARY KEY(first,second), CHECK(first<second)
);
CREATE TABLE sect_disputes(
    id INTEGER PRIMARY KEY, first INTEGER NOT NULL, second INTEGER NOT NULL,
    initiator INTEGER NOT NULL REFERENCES organizations(id),
    issue TEXT NOT NULL, began INTEGER NOT NULL, resolved INTEGER,
    outcome TEXT CHECK(outcome IN ('compromise','escalated','expired')),
    mediator INTEGER REFERENCES people(id),
    FOREIGN KEY(first,second) REFERENCES sect_relations(first,second)
);
CREATE UNIQUE INDEX current_sect_dispute ON sect_disputes(first,second) WHERE resolved IS NULL;
CREATE TABLE sect_compacts(
    id INTEGER PRIMARY KEY, first INTEGER NOT NULL, second INTEGER NOT NULL,
    purpose TEXT NOT NULL, began INTEGER NOT NULL, expires INTEGER NOT NULL, ended INTEGER,
    FOREIGN KEY(first,second) REFERENCES sect_relations(first,second)
);
CREATE UNIQUE INDEX active_sect_compact ON sect_compacts(first,second) WHERE ended IS NULL;
CREATE TABLE sect_contact_history(
    first INTEGER NOT NULL, second INTEGER NOT NULL, year INTEGER NOT NULL,
    trust INTEGER NOT NULL, rivalry INTEGER NOT NULL, pressure INTEGER NOT NULL,
    benefit INTEGER NOT NULL, PRIMARY KEY(first,second,year),
    FOREIGN KEY(first,second) REFERENCES sect_relations(first,second)
);
"""


@dataclass(frozen=True)
class Contact:
    """Contact data and behavior."""
    first: int
    second: int
    trust: int
    rivalry: int
    home_a: int
    home_b: int
    doctrine_a: str
    doctrine_b: str
    friendship: int
    shortage: int


def discover(db, year):
    """Discover.

    Parameters: db, year.
    """
    db.execute('''INSERT OR IGNORE INTO sect_relations
        SELECT a.id,b.id, coalesce(r.trust,45), 24,?,?
        FROM organizations a JOIN regional_relations r ON r.first=a.home OR r.second=a.home
        JOIN organizations b ON b.home=CASE WHEN r.first=a.home THEN r.second ELSE r.first END
        WHERE a.id<b.id AND a.kind='sect' AND b.kind='sect'
          AND a.dissolved IS NULL AND b.dissolved IS NULL AND r.trust>=20''', (year, year))


def active(db):
    """Active.

    Parameters: db.
    """
    rows = db.execute('''SELECT r.first,r.second,r.trust,r.rivalry,a.home,b.home,
        coalesce(c.doctrine,'outreach'),coalesce(d.doctrine,'outreach'),
        coalesce(t.trust,40),(s.shortage>0)+(u.shortage>0)
        FROM sect_relations r JOIN organizations a ON a.id=r.first JOIN organizations b ON b.id=r.second
        JOIN settlements s ON s.id=a.home JOIN settlements u ON u.id=b.home
        LEFT JOIN sect_charters c ON c.organization=a.id LEFT JOIN sect_charters d ON d.organization=b.id
        LEFT JOIN regional_relations t ON t.first=min(a.home,b.home) AND t.second=max(a.home,b.home)
        WHERE a.dissolved IS NULL AND b.dissolved IS NULL ORDER BY r.first,r.second''')
    return [Contact(*row) for row in rows]


def standing(db, sect):
    """Standing.

    Parameters: db, sect.
    """
    row = db.execute('''SELECT count(*),coalesce(sum(p.realm),0)
        FROM memberships m JOIN people p ON p.id=m.person
        WHERE m.organization=? AND p.death IS NULL''', (sect,)).fetchone()
    return row


def exchanges(db, year, contact, sizes):
    """Exchanges.

    Parameters: db, year, contact, sizes.
    """
    a, b = contact.first, contact.second
    resources = db.execute('''SELECT count(*) FROM market_trades
        WHERE year=? AND ((buyer=? AND seller=?) OR (buyer=? AND seller=?))''',
                           (year, contact.home_a, contact.home_b, contact.home_b, contact.home_a)).fetchone()[0]
    interactions = db.execute('''SELECT count(*) FROM study_journeys j
        WHERE j.began>=? AND ((j.host=? AND j.origin=?) OR (j.host=? AND j.origin=?))''',
                              (year - 1, a, contact.home_b, b, contact.home_a)).fetchone()[0]
    left, right = sizes[a], sizes[b]
    competition = 2 + contact.shortage * 3
    equal = abs(left[1] - right[1]) <= max(2, (left[1] + right[1]) // 4)
    if equal and left[0] + right[0] >= 8:
        competition += 2
    if contact.doctrine_a == contact.doctrine_b in ('outreach', 'expeditions'):
        competition += 3
    cooperation = min(7, resources) + min(8, interactions * 3)
    cooperation += max(0, (contact.friendship - 45) // 11)
    if contact.doctrine_a == contact.doctrine_b == 'archives':
        cooperation += 2
    return competition, cooperation


def mediated_by(db, contact, year):
    """Mediated by.

    Parameters: db, contact, year.
    """
    return db.execute('''SELECT
        c.leader,
        p.comprehension,
        s.cohesion
    FROM councils c JOIN people p ON p.id=c.leader
        JOIN settlement_cohesion s ON s.settlement=c.settlement
        WHERE c.settlement IN (?,?) AND p.death IS NULL AND p.birth<=?-24
        ORDER BY p.comprehension+s.cohesion DESC,p.id LIMIT 1''', (contact.home_a, contact.home_b, year)).fetchone()


def resolve(db, year, contact, rng, trust, rivalry):
    """Resolve.

    Parameters: db, year, contact, rng, trust, rivalry.
    """
    dispute = db.execute('SELECT id,began FROM sect_disputes WHERE first=? AND second=? AND resolved IS NULL',
                         (contact.first, contact.second)).fetchone()
    if not dispute or year <= dispute[1]:
        return trust, rivalry, False
    panel = mediated_by(db, contact, year)
    merit = (panel[1] // 4 + panel[2] // 6 if panel else 0) + \
        trust - rivalry // 3 + rng.randint(-9, 8)
    if panel and merit >= 50:
        outcome = 'compromise'
        trust += 10
        rivalry -= 17
    elif year - dispute[1] >= 4:
        outcome = 'expired'
        rivalry -= 4
    elif merit < 22 and year - dispute[1] >= 2:
        outcome = 'escalated'
        trust -= 8
        rivalry += 9
    else:
        return trust, rivalry, True
    person = panel[0] if panel else None
    db.execute('UPDATE sect_disputes SET resolved=?,outcome=?,mediator=? WHERE id=?',
               (year, outcome, person, dispute[0]))
    detail = f'Dispute #{dispute[0]} between sect #{contact.first} and sect #{contact.second}: {outcome}'
    ev = record(db, year, 'sect_dispute_' + outcome, person, detail)
    if outcome in ('compromise', 'escalated') and db.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='news_notices'"
    ).fetchone():
        from mandate_sim.society import news
        news.add_notice(db, year, contact.home_a, 'sect affairs',
                        detail, event=ev, witness=person, lifetime=5)
        if contact.home_b != contact.home_a:
            news.add_notice(db, year, contact.home_b, 'sect affairs',
                            detail, event=None, witness=person, lifetime=5)
    return trust, rivalry, False


def agreements(db, year, contact, trust, rivalry):
    """Agreements.

    Parameters: db, year, contact, trust, rivalry.
    """
    first, second = contact.first, contact.second
    compact = db.execute('''SELECT
        id,
        expires
    FROM sect_compacts
        WHERE first=? AND second=? AND ended IS NULL''', (first, second)).fetchone()
    if compact and (year >= compact[1] or trust < 40 or rivalry > 70):
        db.execute('UPDATE sect_compacts SET ended=? WHERE id=?', (year, compact[0]))
        record(db, year, 'sect_compact_ended', None, f'Sect compact #{compact[0]} ended')
        return
    if compact or trust < 71 or rivalry >= 42:
        return
    purpose = 'archive exchange' if 'archives' in (contact.doctrine_a, contact.doctrine_b) else (
        'visiting disciples' if 'outreach' in (contact.doctrine_a, contact.doctrine_b) else 'shared expeditions')
    pact = db.execute('''INSERT INTO sect_compacts(first,second,purpose,began,expires)
        VALUES(?,?,?,?,?)''', (first, second, purpose, year, year + 8)).lastrowid
    record(db, year, 'sect_compact_signed', None,
           f'Sect #{first} and sect #{second} signed compact #{pact} for {purpose}')


def close_inactive(db, year):
    """Close inactive.

    Parameters: db, year.
    """
    for table, column in (('sect_compacts', 'ended'), ('sect_disputes', 'resolved')):
        extra = ",outcome='expired'" if table == 'sect_disputes' else ''
        db.execute(f'''UPDATE {table} SET {column}=? {extra} WHERE {column} IS NULL AND EXISTS (
            SELECT 1 FROM organizations o WHERE o.id IN ({table}.first,{table}.second)
                AND o.dissolved IS NOT NULL)''', (year,))


def step(world, year):
    """Step.

    Parameters: world, year.
    """
    db = world.db
    seed = int(world.meta('seed'))
    close_inactive(db, year)
    discover(db, year)
    contacts = active(db)
    sizes = {sect: standing(db, sect)
             for sect in {key for case in contacts for key in (case.first, case.second)}}
    for contact in contacts:
        rng = rng_for(seed, 'sect-contact', contact.first, contact.second, year)
        competition, cooperation = exchanges(db, year, contact, sizes)
        trust = contact.trust + cooperation - competition + rng.randint(-2, 2)
        rivalry = contact.rivalry + competition - cooperation + rng.randint(-2, 2)
        trust, rivalry, pending = resolve(db, year, contact, rng, trust, rivalry)
        first, second = contact.first, contact.second
        if rivalry >= 65 and trust < 49 and not pending and rng.randrange(3) == 0:
            recent = db.execute('''SELECT 1 FROM sect_disputes WHERE first=? AND second=? AND began>?
                ORDER BY id DESC LIMIT 1''', (first, second, year - 5)).fetchone()
            if not recent:
                issue = rng.choice(
                    ('disciple recruitment', 'disputed patronage', 'archive authorship'))
                claimant = first if sizes[first][0] <= sizes[second][0] else second
                identity = db.execute('''INSERT INTO sect_disputes(first,second,initiator,issue,began)
                    VALUES(?,?,?,?,?)''', (first, second, claimant, issue, year)).lastrowid
                record(db, year, 'sect_dispute_filed', None,
                       f'Sect #{claimant} opened dispute #{identity}: {issue}')
        trust = max(0, min(100, trust))
        rivalry = max(0, min(100, rivalry))
        db.execute('UPDATE sect_relations SET trust=?,rivalry=?,updated=? WHERE first=? AND second=?',
                   (trust, rivalry, year, first, second))
        db.execute('INSERT INTO sect_contact_history VALUES(?,?,?,?,?,?,?)',
                   (first, second, year, trust, rivalry, competition, cooperation))
        agreements(db, year, contact, trust, rivalry)


def inspect(db, sect=None):
    """Inspect.

    Parameters: db, sect.
    """
    for first, second, trust, rivalry, updated, purpose in db.execute('''SELECT
        r.first,
        r.second,
        r.trust,
        r.rivalry,
        r.updated,
        c.purpose
    FROM sect_relations r LEFT JOIN sect_compacts c ON c.first=r.first AND c.second=r.second
            AND c.ended IS NULL WHERE (? IS NULL OR r.first=? OR r.second=?)
        ORDER BY r.rivalry DESC,r.first,r.second LIMIT 40''', (sect, sect, sect)):
        print(f'Sect #{first} / #{second} | trust {trust} | rivalry {rivalry} | year {updated}' +
              (f' | compact for {purpose}' if purpose else ''))
    for identity, first, second, issue, began, outcome in db.execute('''SELECT
        id,
        first,
        second,
        issue,
        began,
        outcome
    FROM sect_disputes WHERE (? IS NULL OR first=? OR second=?) ORDER BY began DESC,id DESC LIMIT 20''',
                                                                     (sect, sect, sect)):
        print(
            f'Dispute #{identity} | sects #{first} and #{second} | {issue} | began {began} | {outcome or "pending"}')
