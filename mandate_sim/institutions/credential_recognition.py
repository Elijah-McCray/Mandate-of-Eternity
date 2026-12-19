"""Review professional credentials carried by residents who move between towns."""

from mandate_sim.world.civilization import record
from mandate_sim.economy import labor_capacity


SCHEMA = """
CREATE TABLE guild_credential_reviews(
    id INTEGER PRIMARY KEY, person INTEGER NOT NULL REFERENCES people(id),
    source INTEGER NOT NULL REFERENCES guilds(id), destination INTEGER NOT NULL REFERENCES guilds(id),
    move INTEGER NOT NULL REFERENCES resident_moves(id), requested INTEGER NOT NULL,
    due INTEGER NOT NULL, settled INTEGER, outcome TEXT CHECK(outcome IN ('recognized','withdrawn','expired')),
    fee INTEGER NOT NULL DEFAULT 0 CHECK(fee>=0),
    standing INTEGER CHECK(standing BETWEEN 0 AND 100),
    FOREIGN KEY(source,person) REFERENCES guild_certifications(guild,person),
    UNIQUE(person,destination,move), CHECK(source<>destination),
    CHECK((settled IS NULL)=(outcome IS NULL)),
    CHECK((outcome IS 'recognized')=(standing IS NOT NULL))
);
CREATE UNIQUE INDEX pending_credential_review ON guild_credential_reviews(person) WHERE settled IS NULL;
CREATE INDEX review_destination_history ON guild_credential_reviews(destination,requested);
CREATE INDEX review_schedule ON guild_credential_reviews(due,id) WHERE settled IS NULL;
"""


def applicants(db, guild, town, trade, year):
    """Applicants.

    Parameters: db, guild, town, trade, year.
    """
    return db.execute('''SELECT
        p.id,
        c.guild,
        x.id,
        c.merit
    FROM resident_moves x
        JOIN people p ON p.id=x.person JOIN professions f ON f.person=p.id
        JOIN guild_certifications c ON c.person=p.id AND c.profession=f.profession
        JOIN guilds g ON g.id=c.guild AND g.settlement=x.origin
        WHERE x.destination=? AND x.year BETWEEN ?-3 AND ? AND p.home=? AND p.death IS NULL
          AND f.profession=? AND f.qualified AND c.merit>=74
          AND NOT EXISTS (SELECT 1 FROM guild_members m WHERE m.person=p.id AND m.left IS NULL)
          AND NOT EXISTS (SELECT 1 FROM guild_credential_reviews q WHERE q.person=p.id
               AND (q.settled IS NULL OR (q.destination=? AND q.move=x.id)))
        ORDER BY x.year DESC,c.merit DESC,c.year DESC,p.id,c.guild,x.id LIMIT 1''',
                      (town, year, year, town, trade, guild)).fetchone()


def request(db, year):
    """Request.

    Parameters: db, year.
    """
    guilds = db.execute('''SELECT
        g.id,
        g.settlement,
        g.profession
    FROM guilds g
        JOIN settlements s ON s.id=g.settlement WHERE g.closed IS NULL AND s.shortage=0
          AND (SELECT count(*) FROM guild_credential_reviews q
               WHERE q.destination=g.id AND q.settled IS NULL)<2
        ORDER BY g.id''').fetchall()
    for guild, town, trade in guilds:
        applicant = applicants(db, guild, town, trade, year)
        if applicant is None:
            continue
        pid, source, move, _ = applicant
        identity = db.execute('''INSERT INTO guild_credential_reviews(person,source,destination,move,requested,due)
            VALUES(?,?,?,?,?,?)''', (pid, source, guild, move, year, year + 1)).lastrowid
        record(db, year, 'guild_credential_requested', pid,
               f'Guild #{guild} opened credential review #{identity}')


def review_queue(db, year):
    """Review queue.

    Parameters: db, year.
    """
    return db.execute('''SELECT q.id,q.person,q.destination,q.due,p.home,p.death,g.settlement,g.closed,g.leader,s.shortage,
        f.profession=g.profession AND f.qualified,c.merit,g0.settlement,
        coalesce(b.amount,0)
        FROM guild_credential_reviews q JOIN people p ON p.id=q.person
        JOIN guilds g ON g.id=q.destination JOIN guilds g0 ON g0.id=q.source
        JOIN settlements s ON s.id=g.settlement
        JOIN guild_certifications c ON c.guild=q.source AND c.person=q.person
        JOIN professions f ON f.person=p.id LEFT JOIN personal_savings b ON b.person=p.id
        WHERE q.settled IS NULL AND q.due<=? ORDER BY q.due,q.id''', (year,)).fetchall()


def close(db, year, identity, pid, outcome, fee=0, standing=None):
    """Close.

    Parameters: db, year, identity, pid, outcome, fee, standing.
    """
    db.execute('UPDATE guild_credential_reviews SET settled=?,outcome=?,fee=?,standing=? WHERE id=?',
               (year, outcome, fee, standing, identity))
    record(db, year, 'guild_credential_' + outcome, pid,
           f'Guild credential review #{identity} {outcome}')


def recognize(db, year, identity, guild, pid, merit, fee):
    """Recognize.

    Parameters: db, year, identity, guild, pid, merit, fee.
    """
    if fee:
        db.execute('UPDATE personal_savings SET amount=amount-? WHERE person=?', (fee, pid))
        db.execute('UPDATE guilds SET treasury=treasury+? WHERE id=?', (fee, guild))
    standing = min(73, max(56, merit - 12))
    db.execute('INSERT INTO guild_members(guild,person,joined,standing) VALUES(?,?,?,?)',
               (guild, pid, year, standing))
    close(db, year, identity, pid, 'recognized', fee, standing)


def settle(db, year):
    """Settle.

    Parameters: db, year.
    """
    for identity, pid, guild, due, home, death, town, closed, leader, shortage, qualified, merit, origin, wealth in review_queue(db, year):
        other = db.execute(
            'SELECT 1 FROM guild_members WHERE person=? AND left IS NULL', (pid,)).fetchone()
        if death is not None or home != town or closed is not None or not qualified or other:
            close(db, year, identity, pid, 'withdrawn')
        elif year > due + 2:
            close(db, year, identity, pid, 'expired')
        elif not shortage:
            if not labor_capacity.service_slots(db, year, [leader], 'guild administration', 8):
                db.execute('UPDATE guild_credential_reviews SET due=? WHERE id=?',
                           (year + 1, identity))
                continue
            allied = db.execute('''SELECT 1 FROM regional_relations
                WHERE first=min(?,?) AND second=max(?,?) AND pact_since IS NOT NULL''',
                                (town, origin, town, origin)).fetchone()
            recognize(db, year, identity, guild, pid, merit, min(wealth, 0 if allied else 3))
            labor_capacity.record_service(db, year, leader, 'guild administration',
                                          'credential review', identity)


def step(db, year):
    """Step.

    Parameters: db, year.
    """
    settle(db, year)
    request(db, year)


def inspect(db, guild):
    """Inspect.

    Parameters: db, guild.
    """
    for identity, pid, source, year, due, settled, outcome, fee, standing in db.execute('''SELECT
        id,
        person,
        source,
        requested,
        due,
        settled,
        outcome,
        fee,
        standing
    FROM guild_credential_reviews
        WHERE destination=? ORDER BY requested DESC,id DESC LIMIT 20''', (guild,)):
        status = f'{outcome} in {settled}' if outcome else f'due {due}'
        detail = f' | standing {standing}, fee {fee}' if standing is not None else ''
        print(
            f'Review #{identity} | year {year} | person #{pid} from guild #{source} | {status}{detail}')
