"""Finite site flux shared by practice, regimens and channel refinement."""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.world import fields, rules


SCHEMA = """
CREATE TABLE ambient_cycles(
    site INTEGER NOT NULL REFERENCES field_sources(site), year INTEGER NOT NULL,
    source TEXT NOT NULL, capacity INTEGER NOT NULL, opening INTEGER NOT NULL,
    renewal INTEGER NOT NULL, drawn INTEGER NOT NULL DEFAULT 0, lost INTEGER NOT NULL DEFAULT 0,
    remaining INTEGER NOT NULL, purity INTEGER NOT NULL CHECK(purity BETWEEN 0 AND 100),
    rate INTEGER NOT NULL, PRIMARY KEY(site,year),
    CHECK(opening+renewal=drawn+remaining AND remaining BETWEEN 0 AND capacity),
    CHECK(opening>=0 AND renewal>=0 AND lost BETWEEN 0 AND drawn)
);
CREATE TABLE ambient_exchanges(
    id INTEGER PRIMARY KEY, site INTEGER NOT NULL, year INTEGER NOT NULL,
    person INTEGER NOT NULL REFERENCES people(id), use_kind TEXT NOT NULL,
    destination TEXT NOT NULL, energy_type TEXT NOT NULL, requested INTEGER NOT NULL CHECK(requested>0),
    consumed INTEGER NOT NULL, retained INTEGER NOT NULL, loss INTEGER NOT NULL CHECK(loss>=0),
    efficiency INTEGER NOT NULL CHECK(efficiency BETWEEN 0 AND 100),
    law TEXT NOT NULL, FOREIGN KEY(site,year) REFERENCES ambient_cycles(site,year),
    UNIQUE(person,year,use_kind,destination),
    CHECK(consumed=retained+loss AND retained>=0 AND retained<=requested)
);
CREATE INDEX ambient_draws_by_site ON ambient_exchanges(site,year,id);
CREATE INDEX ambient_draws_by_person ON ambient_exchanges(person,year DESC,id DESC);
"""


TERRAIN = {'river valley': 'water', 'wetland': 'yin',
           'forest': 'wood', 'highland': 'metal', 'grassland': 'earth'}
AFFINITIES = ('neutral', 'wood', 'fire', 'earth', 'metal',
              'water', 'yin', 'yang', 'body', 'neutral')
SUPPORTS = {'wood': 'fire', 'fire': 'earth', 'earth': 'metal', 'metal': 'water', 'water': 'wood'}
CONFLICTS = {'water': 'fire', 'fire': 'metal', 'metal': 'wood', 'wood': 'earth', 'earth': 'water'}


def open_cycle(db, year):
    """Open cycle.

    Parameters: db, year.
    """
    fields.register(db, year)
    scale = rules.get(db, 'ambient-renewal')
    rows = db.execute("""SELECT
        s.id,
        s.qi,
        s.terrain,
        f.condition,
        f.pollution,
        prior.remaining,
        prior.capacity
    FROM settlements s JOIN field_sources f ON f.site=s.id
        LEFT JOIN ambient_cycles prior ON prior.site=s.id AND prior.year=?-1
        WHERE NOT EXISTS(SELECT 1 FROM ambient_cycles a WHERE a.site=s.id AND a.year=?)
        ORDER BY s.id""", (year, year)).fetchall()
    for site, qi, terrain, condition, pollution, prior, limit in rows:
        source = TERRAIN.get(terrain, 'neutral')
        capacity = limit if limit is not None else max(40, qi * 12)
        opening = prior if prior is not None else capacity // 2
        rate = max(0, qi * 5 * scale // 100)
        replenished = min(capacity - opening, rate * max(0, condition - pollution // 2) // 100)
        purity = max(0, min(100, (condition + qi) // 2 - pollution // 2))
        db.execute("""INSERT INTO ambient_cycles
            (site,year,source,capacity,opening,renewal,remaining,purity,rate)
            VALUES(?,?,?,?,?,?,?,?,?)""",
                   (site, year, source, capacity, opening, replenished, opening + replenished, purity, rate))


def conversion(source, root, purity):
    """Conversion.

    Parameters: source, root, purity.
    """
    destination = AFFINITIES[root] if 0 <= root < len(AFFINITIES) else 'neutral'
    efficiency = 60 + purity // 4
    law = 'neutral refinement'
    if source == destination:
        efficiency += 14
        law = 'matching affinity'
    elif SUPPORTS.get(source) == destination:
        efficiency += 8
        law = 'generating cycle'
    elif CONFLICTS.get(source) == destination or CONFLICTS.get(destination) == source:
        efficiency -= 18
        law = 'elemental dissonance'
    elif {source, destination} == {'yin', 'yang'}:
        efficiency += 6
        destination = 'neutral'
        law = 'complementary polarity'
    return destination, min(100, efficiency), law


def draw(db, year, site, person, root, purpose, destination, requested, *, minimum=1):
    """Take only the stock needed for the retained units, recording losses separately."""
    if type(requested) is not int or not 1 <= minimum <= requested:
        raise ValueError('Invalid ambient energy request')
    row = db.execute("""SELECT
        source,
        purity,
        remaining
    FROM ambient_cycles
        WHERE site=? AND year=?""", (site, year)).fetchone()
    if not row:
        return 0
    source, purity, available = row
    kind, efficiency, law = conversion(source, root, purity)
    retained = min(requested, available * efficiency // 100)
    if retained < minimum:
        retained = 0
    cost = (100 * retained + efficiency - 1) // efficiency
    loss = cost - retained
    db.execute("""INSERT INTO ambient_exchanges(site,year,person,use_kind,destination,
        energy_type,requested,consumed,retained,loss,efficiency,law)
        VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",
               (site, year, person, purpose, destination, kind, requested, cost, retained, loss, efficiency, law))
    if cost and not db.execute("""UPDATE ambient_cycles SET drawn=drawn+?,lost=lost+?,
            remaining=remaining-? WHERE site=? AND year=? AND remaining>=?""",
                               (cost, loss, cost, site, year, cost)).rowcount:
        raise ValueError('Ambient reserve changed while allocating practice')
    return retained


def settle(db, year):
    """Settle.

    Parameters: db, year.
    """
    for site, drawn, loss, rate in db.execute("""SELECT
        site,
        drawn,
        lost,
        rate
    FROM ambient_cycles
            WHERE year=? AND drawn>0 ORDER BY site""", (year,)).fetchall():
        # Field pressure measures extraction relative to natural renewal.
        fields.flux(db, site, year, 'ambient practice', site,
                    pressure=min(25, drawn * 6 // max(1, rate)), taint=min(4, loss // 100))


def inspect(db, site, page=1):
    """Inspect.

    Parameters: db, site, page.
    """
    for row in page_rows(db, """SELECT c.year,c.source,c.capacity,c.opening,c.renewal,c.drawn,
        c.lost,c.remaining,c.purity,c.rate,coalesce(sum(e.requested-e.retained),0),
        count(DISTINCT e.person) FROM ambient_cycles c LEFT JOIN ambient_exchanges e
        ON e.site=c.site AND e.year=c.year WHERE c.site=?
        GROUP BY c.site,c.year ORDER BY c.year DESC""", (site,), page):
        year, source, capacity, opening, renewal, drawn, lost, remaining, purity, rate, deficit, people = row
        print(f'{year} | {source} | purity {purity} | opening {opening} | renewed {renewal}/{rate} | drawn {drawn}')
        print(
            f'  Remaining {remaining}/{capacity} | loss {lost} | unmet demand {deficit} | applicants {people}')


def inspect_person(db, person, page=1):
    """Inspect person.

    Parameters: db, person, page.
    """
    for row in page_rows(db, """SELECT e.id,e.year,e.site,e.use_kind,e.destination,c.source,
        e.energy_type,e.requested,e.consumed,e.retained,e.loss,e.law,e.efficiency
        FROM ambient_exchanges e JOIN ambient_cycles c ON c.site=e.site AND c.year=e.year
        WHERE e.person=? ORDER BY e.year DESC,e.id DESC""", (person,), page):
        identity, year, site, purpose, destination, source, kind, asked, spent, kept, loss, law, rate = row
        print(f'{year} | exchange #{identity} at #{site} | {purpose} {destination} | {source} to {kind}')
        print(f'  {law} {rate}% | used {spent} | retained {kept}/{asked} | dissipated {loss}')
