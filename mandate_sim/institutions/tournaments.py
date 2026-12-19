"""Cultivation showcases with transparent scoring and funded prizes."""

from dataclasses import dataclass

from mandate_sim.world.civilization import record
from mandate_sim.society.society import rng_for
from mandate_sim.economy import labor_capacity
from mandate_sim.cultivation import capability


SCHEMA = """
CREATE TABLE tournaments(
    id INTEGER PRIMARY KEY, settlement INTEGER NOT NULL REFERENCES settlements(id),
    organizer INTEGER NOT NULL REFERENCES people(id), sect INTEGER NOT NULL REFERENCES organizations(id),
    discipline TEXT NOT NULL, announced INTEGER NOT NULL, held INTEGER NOT NULL,
    purse INTEGER NOT NULL CHECK(purse>=0), winning_person INTEGER REFERENCES people(id),
    completed INTEGER NOT NULL DEFAULT 0 CHECK(completed IN (0,1))
);
CREATE UNIQUE INDEX current_tournament_at_town ON tournaments(settlement) WHERE completed=0;
CREATE TABLE tournament_entries(
    tournament INTEGER NOT NULL REFERENCES tournaments(id), person INTEGER NOT NULL REFERENCES people(id),
    source INTEGER NOT NULL REFERENCES settlements(id), enrolled INTEGER NOT NULL,
    score INTEGER, placement INTEGER, prize INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY(tournament,person)
);
CREATE INDEX placements_by_person ON tournament_entries(person,tournament);
"""


@dataclass(frozen=True)
class Discipline:
    """Discipline data and behavior."""
    title: str
    focus: str
    exposure: str


DISCIPLINES = (
    Discipline('Demonstration of Forms', 'comprehension', 'local'),
    Discipline('Stillness Trial', 'loyalty', 'local'),
    Discipline('Exhibition of Meridian Control', 'aptitude', 'regional'),
)

BY_TITLE = {item.title: item for item in DISCIPLINES}


def announce(world, year):
    """Announce.

    Parameters: world, year.
    """
    db = world.db
    if year < 10:
        return
    seed = int(world.meta('seed'))
    for sect, home, host, qi, cohesion in db.execute('''SELECT
        o.id,
        o.home,
        o.leader,
        s.qi,
        k.cohesion
    FROM organizations o JOIN settlements s ON s.id=o.home
        JOIN settlement_cohesion k ON k.settlement=s.id JOIN people p ON p.id=o.leader
        WHERE o.kind='sect' AND o.dissolved IS NULL AND p.death IS NULL AND p.home=o.home
          AND s.shortage=0 AND s.population>=120 AND k.cohesion>=48 AND (o.id+?)%7=0
          AND NOT EXISTS (SELECT 1 FROM tournaments t WHERE t.settlement=o.home AND t.completed=0)
        ORDER BY o.id''', (year,)).fetchall():
        rng = rng_for(seed, 'tournament', sect, year)
        eligible = DISCIPLINES if qi >= 60 else DISCIPLINES[:2]
        contest = rng.choice(eligible)
        purse = max(7, min(24, 9 + cohesion // 8))
        if not labor_capacity.service_slots(db, year, [host], 'tournament administration', 4):
            continue
        if not db.execute('UPDATE settlement_economy SET treasury=treasury-? WHERE settlement=? AND treasury>=?',
                          (purse, home, purse)).rowcount:
            continue
        identity = db.execute('''INSERT INTO tournaments(settlement,organizer,sect,discipline,announced,held,purse)
            VALUES(?,?,?,?,?,?,?)''', (home, host, sect, contest.title, year, year + 1, purse)).lastrowid
        # The purse belongs to the contest. Organizing earns no separate wage.
        labor_capacity.record_service(
            db, year, host, 'tournament administration', 'tournament', identity)
        record(db, year, 'tournament_announced', host,
               f'{contest.title} #{identity} scheduled in settlement #{home}')


def reception(db, year, sid, discipline):
    """Reception.

    Parameters: db, year, sid, discipline.
    """
    sources = [sid]
    if discipline.exposure == 'regional':
        sources.extend(other for (other,) in db.execute('''SELECT CASE WHEN d.first=? THEN d.second ELSE d.first END
            FROM roads d JOIN regional_relations r ON r.first=d.first AND r.second=d.second
            WHERE (d.first=? OR d.second=?) AND d.blocked_until<? AND d.condition>=36
                AND r.pact_since IS NOT NULL ORDER BY d.condition DESC,1 LIMIT 4''', (sid, sid, sid, year)))
    return sources


def register(db, year, contest, home, organizer, discipline, seed):
    """Register.

    Parameters: db, year, contest, home, organizer, discipline, seed.
    """
    for source in reception(db, year, home, discipline):
        entrants = db.execute('''SELECT p.id FROM people p WHERE p.home=? AND p.id<>? AND p.death IS NULL
          AND p.realm>=1 AND p.birth<=?-16
          AND NOT EXISTS (SELECT 1 FROM path_seals z WHERE z.person=p.id AND z.ended IS NULL)
          AND NOT EXISTS (SELECT 1 FROM practice_reservations r WHERE r.person=p.id AND r.released IS NULL)
          AND NOT EXISTS (SELECT 1 FROM away_residents x WHERE x.person=p.id)
          AND NOT EXISTS (SELECT 1 FROM illness_episodes i WHERE i.person=p.id AND i.resolved IS NULL)
          AND NOT EXISTS (SELECT 1 FROM tournament_entries e JOIN tournaments t ON t.id=e.tournament
              WHERE e.person=p.id AND t.held>=?)
          ORDER BY (p.id*5953+?)%100003,p.id LIMIT ?''',
                              (source, organizer, year, year - 3, seed % 100003 + contest * 797, 12 if source == home else 4)).fetchall()
        db.executemany('INSERT INTO tournament_entries(tournament,person,source,enrolled) VALUES(?,?,?,?)',
                       ((contest, person, source, year) for (person,) in entrants))


def score(db, contest, discipline, seed, year):
    """Score.

    Parameters: db, contest, discipline, seed, year.
    """
    ranks = []
    # The attribute selected here is defined by the fixed discipline catalog.
    rows = db.execute(f'''SELECT p.id,p.realm,p.{discipline.focus},p.root,p.physique,
            coalesce((SELECT max(k.mastery) FROM knowledge k WHERE k.person=p.id),0),
            coalesce((SELECT max(i.understanding) FROM dao_insights i WHERE i.person=p.id),0)
        FROM tournament_entries e JOIN people p ON p.id=e.person WHERE e.tournament=? ORDER BY p.id''',
                      (contest,)).fetchall()
    for pid, realm, specialty, root, physique, mastery, dao in rows:
        roll = rng_for(seed, 'showcase', contest, pid, year).randrange(-10, 15)
        profile = capability.snapshot(db, pid)
        capability.public_assessment(db, year, seed, contest, pid, profile)
        style_edge = 0
        if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='style_practitioners'").fetchone():
            st_row = db.execute(
                '''SELECT
                    ps.coherence,
                    sp.proficiency
                FROM style_practitioners sp
                   JOIN personal_styles ps ON ps.id=sp.style
                   WHERE sp.person=? AND ps.status<>'dormant'
                   ORDER BY sp.proficiency DESC,ps.coherence DESC LIMIT 1''', (pid,)
            ).fetchone()
            if st_row:
                style_edge = min(4, (st_row[0] * st_row[1]) // 2500)
        result = profile.active * 9 + specialty // 4 + profile.method // 5 + \
            dao // 8 + roll + 2 * int(physique > 0 or root >= 6) + style_edge
        ranks.append((pid, result))
    return sorted(ranks, key=lambda item: (-item[1], item[0]))


def awards(db, year, contest, home, fund, rankings):
    """Awards.

    Parameters: db, year, contest, home, fund, rankings.
    """
    winners = min(3, len(rankings))
    reserved = 0
    for position, (pid, value) in enumerate(rankings, 1):
        prize = 0
        if position <= winners:
            prize = fund * (4 - position) // (6 if winners == 3 else 5 if winners == 2 else 3)
            reserved += prize
            if prize:
                db.execute('''INSERT INTO personal_savings VALUES(?,?) ON CONFLICT(person) DO UPDATE SET
                    amount=personal_savings.amount+excluded.amount''', (pid, prize))
            db.execute(
                'UPDATE npc_state SET reputation=min(100,reputation+?) WHERE person=?', (5 - position, pid))
            record(db, year, 'showcase_placement', pid,
                   f'Placed {position} in cultivation showcase #{contest}')
        db.execute('UPDATE tournament_entries SET score=?,placement=?,prize=? WHERE tournament=? AND person=?',
                   (value, position, prize, contest, pid))
    db.execute('UPDATE settlement_economy SET treasury=treasury+? WHERE settlement=?',
               (fund - reserved, home))


def hold(world, year):
    """Hold.

    Parameters: world, year.
    """
    db = world.db
    seed = int(world.meta('seed'))
    for contest, home, organizer, title, funds, shortage, dissolved in db.execute('''SELECT
        t.id,
        t.settlement,
        t.organizer,
        t.discipline,
        t.purse,
        s.shortage,
        o.dissolved
    FROM tournaments t JOIN settlements s ON s.id=t.settlement
        JOIN organizations o ON o.id=t.sect WHERE t.completed=0 AND t.held<=? ORDER BY t.id''', (year,)).fetchall():
        present = db.execute("""SELECT 1 FROM people p WHERE p.id=? AND p.death IS NULL AND p.home=?
            AND NOT EXISTS(SELECT 1 FROM away_residents a WHERE a.person=p.id)
            AND NOT EXISTS(SELECT 1 FROM secluded_studies d WHERE d.person=p.id AND d.ended IS NULL)""",
                             (organizer, home)).fetchone()
        if shortage or dissolved is not None or not present:
            awards(db, year, contest, home, funds, [])
            db.execute('UPDATE tournaments SET completed=1 WHERE id=?', (contest,))
            record(db, year, 'tournament_cancelled', organizer, f'Showcase #{contest} cancelled')
            continue
        discipline = BY_TITLE[title]
        register(db, year, contest, home, organizer, discipline, seed)
        rankings = score(db, contest, discipline, seed, year)
        awards(db, year, contest, home, funds, rankings)
        db.execute('UPDATE tournaments SET completed=1,winning_person=? WHERE id=?',
                   (rankings[0][0] if rankings else None, contest))
        record(db, year, 'tournament_held', organizer,
               f'Showcase #{contest} received {len(rankings)} demonstrations')


def step(world, year):
    """Step.

    Parameters: world, year.
    """
    hold(world, year)
    announce(world, year)


def inspect(db, requested=None):
    """Inspect.

    Parameters: db, requested.
    """
    for event, home, discipline, announced, held, winner, done in db.execute('''SELECT
        id,
        settlement,
        discipline,
        announced,
        held,
        winning_person,
        completed
    FROM tournaments WHERE (? IS NULL OR id=?)
        ORDER BY announced DESC,id DESC LIMIT 30''', (requested, requested)):
        print(f'Showcase #{event} {discipline} | settlement #{home} | year {held}' +
              (f' | winner #{winner}' if winner else ' | completed without winners' if done else ' | scheduled'))
    if requested is not None:
        for pid, home, score, placement, prize in db.execute('''SELECT
            person,
            source,
            score,
            placement,
            prize
        FROM tournament_entries WHERE tournament=? ORDER BY placement,person''', (requested,)):
            print(f'  {placement} | person #{pid} | town #{home} | score {score} | prize {prize} coins')
