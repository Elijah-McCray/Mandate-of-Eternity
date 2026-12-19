"""Public biographies, noteworthy lives, and sourced milestones."""

from dataclasses import dataclass

from mandate_sim.world.civilization import record


SCHEMA = """
CREATE TABLE memorials(
    person INTEGER PRIMARY KEY REFERENCES people(id), year INTEGER NOT NULL,
    settlement INTEGER REFERENCES settlements(id), distinction TEXT NOT NULL,
    age INTEGER NOT NULL, realm INTEGER NOT NULL, descendants INTEGER NOT NULL, techniques INTEGER NOT NULL
);
CREATE INDEX memorials_by_town ON memorials(settlement,year DESC,person);
CREATE INDEX memorials_by_year ON memorials(year DESC,person);
CREATE INDEX known_techniques_by_source ON knowledge(source,person) WHERE source IS NOT NULL;
CREATE INDEX organizations_by_founder ON organizations(founder);
CREATE INDEX artifacts_by_maker ON artifacts(maker);
"""


@dataclass(frozen=True)
class Contribution:
    """Contribution data and behavior."""
    label: str
    query: str
    weight: int = 1


CONTRIBUTIONS = (
    Contribution('techniques invented', 'SELECT count(*) FROM techniques WHERE founder=?', 10),
    Contribution('manuscripts archived', 'SELECT count(*) FROM manuscripts WHERE author=?', 3),
    Contribution('people taught', 'SELECT count(DISTINCT person) FROM knowledge WHERE source=?', 4),
    Contribution('town terms', 'SELECT count(*) FROM council_terms WHERE leader=?', 9),
    Contribution('organizations founded', 'SELECT count(*) FROM organizations WHERE founder=?', 8),
    Contribution('guild certifications',
                 'SELECT count(*) FROM guild_certifications WHERE person=?', 4),
    Contribution('qualified apprentices',
                 'SELECT count(*) FROM apprenticeships WHERE mentor=? AND result=\'qualified\'', 5),
    Contribution('Dao domains', 'SELECT count(*) FROM dao_domains WHERE person=?', 12),
    Contribution('showcase placements',
                 'SELECT count(*) FROM tournament_entries WHERE person=? AND placement<=3', 3),
    Contribution('recorded children',
                 'SELECT count(DISTINCT id) FROM people WHERE mother=? OR father=?', 1),
)


def summaries(db, person):
    """Summaries.

    Parameters: db, person.
    """
    return [
        (record_type.label, db.execute(record_type.query, (person,) * record_type.query.count('?')).fetchone()[0],
         record_type.weight)
        for record_type in CONTRIBUTIONS
    ]


def distinctions(db, pid, realm):
    """Distinctions.

    Parameters: db, pid, realm.
    """
    contribution = summaries(db, pid)
    first, count, _ = max(contribution, key=lambda marker: marker[1] * marker[2])
    return (f'{first}: {count}' if count else f'Attained cultivation realm {realm}'), contribution


def step(db, year):
    """Step.

    Parameters: db, year.
    """
    notable = db.execute('''SELECT p.id,p.home,p.death-p.birth,p.realm FROM people p WHERE p.death=? AND (
        p.realm>=2 OR EXISTS (SELECT 1 FROM council_terms c WHERE c.leader=p.id)
        OR EXISTS (SELECT 1 FROM techniques t WHERE t.founder=p.id)
        OR EXISTS (SELECT 1 FROM dao_domains d WHERE d.person=p.id)
        OR EXISTS (SELECT 1 FROM artifacts a WHERE a.maker=p.id)
    ) ORDER BY p.id''', (year,)).fetchall()
    for pid, home, age, realm in notable:
        distinction, contribution = distinctions(db, pid, realm)
        metrics = {label: count for label, count, _ in contribution}
        db.execute('INSERT INTO memorials VALUES(?,?,?,?,?,?,?,?)',
                   (pid, year, home, distinction, age, realm, metrics['recorded children'],
                    metrics['techniques invented']))
        record(db, year, 'memorial_recorded', pid, f'Memorialized after {age} years: {distinction}')


def inspect(db, person):
    """Inspect.

    Parameters: db, person.
    """
    identity = db.execute('''SELECT
        p.name,
        p.birth,
        p.death,
        p.realm,
        p.home,
        s.name
    FROM people p
        LEFT JOIN settlements s ON s.id=p.home WHERE p.id=?''', (person,)).fetchone()
    if not identity:
        print('No such person.')
        return
    name, born, death, realm, home, town = identity
    print(f'#{person} {name} | born {born} | cultivation realm {realm}' +
          (f' | died {death}' if death is not None else ' | living') +
          (f' | {town} #{home}' if home else ''))
    memorial = db.execute(
        'SELECT distinction,age FROM memorials WHERE person=?', (person,)).fetchone()
    if memorial:
        print(f'  Memorial | {memorial[0]} | {memorial[1]} years lived')
    for label, count, _ in summaries(db, person):
        if count:
            print(f'  {label} | {count:,}')
    for year, kind, detail in db.execute('''SELECT
        year,
        kind,
        detail
    FROM events WHERE person=?
        AND kind NOT IN ('birth','death','public_folio_read','aspiration_chosen')
        ORDER BY year,id LIMIT 16''', (person,)):
        print(f'  Year {year} | {kind} | {detail}')


def memorials(db, home=None, page=1):
    """Memorials.

    Parameters: db, home, page.
    """
    for pid, name, year, place, mark, age, realm in db.execute('''SELECT
        a.person,
        p.name,
        a.year,
        a.settlement,
        a.distinction,
        a.age,
        a.realm
    FROM memorials a JOIN people p ON p.id=a.person
        WHERE (? IS NULL OR a.settlement=?) ORDER BY a.year DESC,a.person LIMIT 30 OFFSET ?''',
                                                               (home, home, (page - 1) * 30)):
        print(f'#{pid} {name} | memorial year {year} | lived {age} years | realm {realm}' +
              (f' | settlement #{place}' if place else '') + f' | {mark}')


def list_command(db, args):
    """List command.

    Parameters: db, args.
    """
    if len(args) > 2:
        raise ValueError('Use memorials [SETTLEMENT_ID] [PAGE].')
    home = int(args[0]) if args else None
    page = int(args[1]) if len(args) > 1 else 1
    if page < 1:
        raise ValueError('Page must be positive.')
    memorials(db, home, page)
