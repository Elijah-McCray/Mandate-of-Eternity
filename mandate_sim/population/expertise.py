"""Individual vocational expertise earned through recorded work."""

from dataclasses import dataclass

from mandate_sim.world.civilization import record


SCHEMA = """
CREATE TABLE vocational_expertise(
    person INTEGER NOT NULL REFERENCES people(id), trade TEXT NOT NULL,
    score INTEGER NOT NULL CHECK(score BETWEEN 0 AND 100), first_year INTEGER NOT NULL,
    last_year INTEGER NOT NULL, rank TEXT NOT NULL, PRIMARY KEY(person,trade)
);
CREATE INDEX trade_expertise ON vocational_expertise(trade,score DESC,person);
CREATE TABLE vocational_experience(
    person INTEGER NOT NULL REFERENCES people(id), trade TEXT NOT NULL, year INTEGER NOT NULL,
    activity TEXT NOT NULL, points INTEGER NOT NULL CHECK(points>0),
    PRIMARY KEY(person,trade,year,activity)
);
"""


@dataclass(frozen=True)
class Experience:
    """Experience data and behavior."""
    trade: str
    points: int


ACTIVITIES = {
    'artifact_forged': Experience('artisan', 12),
    'artifact_repaired': Experience('artisan', 6),
    'manuscript_written': Experience('scribe', 8),
    'formation_built': Experience('scribe', 11),
    'talismans_written': Experience('scribe', 6),
    'tonic_brewed': Experience('healer', 8),
    'archivist_changed': Experience('scribe', 8),
    'workshop_opened': Experience('artisan', 8),
    'workshop_succession': Experience('artisan', 6),
    'guild_grant': Experience('artisan', 5),
}


def rank(score):
    """Rank.

    Parameters: score.
    """
    if score >= 84:
        return 'master'
    if score >= 62:
        return 'expert'
    if score >= 34:
        return 'practitioner'
    return 'trained'


def credit(db, person, trade, year, activity, points):
    """Credit.

    Parameters: db, person, trade, year, activity, points.
    """
    added = db.execute('''INSERT OR IGNORE INTO vocational_experience VALUES(?,?,?,?,?)''',
                       (person, trade, year, activity, points)).rowcount
    if not added:
        return
    prior = db.execute(
        'SELECT score,rank FROM vocational_expertise WHERE person=? AND trade=?', (person, trade)).fetchone()
    new_score = min(100, (prior[0] if prior else 0) + points)
    standing = rank(new_score)
    db.execute('''INSERT INTO vocational_expertise VALUES(?,?,?,?,?,?)
        ON CONFLICT(person,trade) DO UPDATE SET score=excluded.score,last_year=excluded.last_year,
        rank=excluded.rank''', (person, trade, new_score, year, year, standing))
    if prior and standing != prior[1]:
        record(db, year, 'vocational_rank', person, f'Reached {standing} rank as {trade}')


def record_work(db, year):
    """Record work.

    Parameters: db, year.
    """
    types = tuple(ACTIVITIES)
    for pid, kind in db.execute(f'''SELECT DISTINCT person,kind FROM events WHERE year=? AND person IS NOT NULL
        AND kind IN ({",".join("?" for _ in types)}) ORDER BY person,kind''', (year, *types)).fetchall():
        rule = ACTIVITIES[kind]
        credit(db, pid, rule.trade, year, kind, rule.points)
    for pid, trade in db.execute('''SELECT
        student,
        profession
    FROM apprenticeships
        WHERE ended=? AND result='qualified' ORDER BY student''', (year,)).fetchall():
        credit(db, pid, trade, year, 'apprenticeship', 24)
    for pid, trade, merit in db.execute('''SELECT
        person,
        profession,
        merit
    FROM guild_certifications
        WHERE year=? ORDER BY person,guild''', (year,)).fetchall():
        credit(db, pid, trade, year, 'guild certification', max(10, merit // 5))
    doctors = db.execute('''SELECT healer,count(*) FROM treatments WHERE year=? AND healer IS NOT NULL
        GROUP BY healer ORDER BY healer''', (year,)).fetchall()
    for pid, patients in doctors:
        credit(db, pid, 'healer', year, 'clinic service', min(12, 2 + patients // 3))


def practice(db, year):
    """Practice.

    Parameters: db, year.
    """
    people = db.execute('''SELECT
        e.person,
        e.trade,
        p.comprehension,
        e.score
    FROM vocational_expertise e
        JOIN people p ON p.id=e.person JOIN professions f ON f.person=p.id AND f.profession=e.trade
        JOIN settlements s ON s.id=p.home
        WHERE p.death IS NULL AND p.birth BETWEEN ?-70 AND ?-19 AND s.shortage=0
          AND e.score<100 AND e.last_year<?
          AND (e.person*313+?)%4=0
          AND NOT EXISTS (SELECT 1 FROM away_residents a WHERE a.person=p.id)
          AND NOT EXISTS (SELECT 1 FROM illness_episodes i WHERE i.person=p.id AND i.resolved IS NULL)
          AND NOT EXISTS (SELECT 1 FROM practice_reservations r WHERE r.person=p.id AND r.released IS NULL)
        ORDER BY e.person,e.trade''', (year, year, year, year)).fetchall()
    for pid, trade, skill, experience in people:
        growth = max(1, 3 + skill // 29 - experience // 28)
        credit(db, pid, trade, year, 'regular work', growth)


def step(db, year):
    """Step.

    Parameters: db, year.
    """
    record_work(db, year)
    practice(db, year)


def proficiency(db, pid, trade):
    """Proficiency.

    Parameters: db, pid, trade.
    """
    outcome = db.execute(
        'SELECT score FROM vocational_expertise WHERE person=? AND trade=?', (pid, trade)).fetchone()
    return outcome[0] if outcome else 0


def inspect(db, pid, page=1):
    """Inspect.

    Parameters: db, pid, page.
    """
    if not 1 <= page <= 1000000:
        raise ValueError('Invalid page')
    print(f'Vocational history for person #{pid}, page {page}')
    for trade, score, began, last, standing in db.execute('''SELECT
        trade,
        score,
        first_year,
        last_year,
        rank
    FROM vocational_expertise WHERE person=? ORDER BY score DESC,trade''', (pid,)):
        print(f'{trade} | {standing} | {score}/100 | first recorded {began} | recent work {last}')
    history = db.execute('''SELECT
        trade,
        year,
        activity,
        points
    FROM vocational_experience
        WHERE person=? ORDER BY year DESC,trade,activity LIMIT 21 OFFSET ?''', (pid, (page - 1) * 20)).fetchall()[:20]
    for trade, year, kind, points in history:
        print(f'  Year {year} | {trade}: {kind} (+{points})')
    if not history:
        print('No vocational experience on this page.')
    more = db.execute('SELECT 1 FROM vocational_experience WHERE person=? ORDER BY year DESC,trade,activity LIMIT 1 OFFSET ?',
                      (pid, page * 20)).fetchone()
    if more:
        print(f'More vocational records: expertise {pid} {page+1}')


def leaders(db, home, trade=None, page=1):
    """Leaders.

    Parameters: db, home, trade, page.
    """
    if not 1 <= page <= 1000000:
        raise ValueError('Invalid page')
    rows = db.execute('''SELECT
        e.person,
        p.name,
        e.trade,
        e.score,
        e.rank
    FROM vocational_expertise e JOIN people p ON p.id=e.person
        WHERE p.home=? AND p.death IS NULL AND (? IS NULL OR e.trade=?)
        ORDER BY e.score DESC,e.trade,p.id LIMIT 21 OFFSET ?''', (home, trade, trade, (page - 1) * 20)).fetchall()
    print(f'Skilled residents in settlement #{home} page {page}')
    if not rows:
        print('No skilled residents on this page.')
    for person, name, profession, merit, standing in rows[:20]:
        print(f'#{person} {name} | {profession} | {standing} | {merit}/100')
    if len(rows) > 20:
        label = trade if trade is not None else 'all'
        print(f'More skilled residents: skilled {home} {label} {page+1}')
