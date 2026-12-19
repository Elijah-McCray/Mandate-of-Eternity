"""Species-specific vocations learned by awakened spirit beasts."""


SCHEMA = """
CREATE TABLE beast_disciplines(
    beast INTEGER PRIMARY KEY REFERENCES spirit_beasts(id),
    discipline TEXT NOT NULL,
    skill INTEGER NOT NULL CHECK(skill BETWEEN 0 AND 100),
    first_year INTEGER NOT NULL,
    last_year INTEGER NOT NULL CHECK(last_year>=first_year)
);
CREATE TABLE beast_discipline_years(
    beast INTEGER NOT NULL REFERENCES beast_disciplines(beast),
    year INTEGER NOT NULL,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    discipline TEXT NOT NULL,
    stage INTEGER NOT NULL CHECK(stage BETWEEN 1 AND 3),
    aptitude INTEGER NOT NULL CHECK(aptitude BETWEEN 0 AND 100),
    skill_before INTEGER NOT NULL CHECK(skill_before BETWEEN 0 AND 100),
    skill_after INTEGER NOT NULL CHECK(skill_after BETWEEN skill_before AND 100),
    vitality_restored INTEGER NOT NULL CHECK(vitality_restored>=0),
    PRIMARY KEY(beast,year)
);
CREATE INDEX beast_discipline_site_history ON beast_discipline_years(settlement,year DESC);
CREATE TABLE beast_discipline_guidance(
    expedition INTEGER PRIMARY KEY REFERENCES expedition_beast_guides(expedition),
    beast INTEGER NOT NULL REFERENCES beast_disciplines(beast),
    skill INTEGER NOT NULL CHECK(skill BETWEEN 40 AND 100),
    bonus INTEGER NOT NULL CHECK(bonus BETWEEN 1 AND 3)
);
"""

DISCIPLINES = {
    'Jade Stag': 'seed steward',
    'Cloud Crane': 'sky pathfinder',
    'Glass Lynx': 'shadow hunter',
    'Amber Carp': 'water steward',
}


def practice(db, year, beast, site, species, stage, qi, disturbance):
    """Practice.

    Parameters: db, year, beast, site, species, stage, qi, disturbance.
    """
    if stage < 1 or species not in DISCIPLINES:
        return
    discipline = DISCIPLINES[species]
    prior = db.execute('SELECT skill FROM beast_disciplines WHERE beast=?', (beast,)).fetchone()
    before = prior[0] if prior else 0
    if discipline == 'seed steward':
        aptitude = max(0, min(100, qi - disturbance // 2))
    elif discipline == 'sky pathfinder':
        aptitude = max(0, min(100, 90 - disturbance + stage * 3))
    elif discipline == 'shadow hunter':
        aptitude = max(0, min(100, 40 + disturbance // 2 + stage * 5))
    else:
        aptitude = max(0, min(100, qi + stage * 4 - disturbance // 3))
    gain = max(1, 1 + aptitude // 25 - before // 30)
    after = min(100, before + gain)
    restored = int(aptitude >= 55 and after >= 20) * stage
    if prior:
        db.execute('UPDATE beast_disciplines SET skill=?,last_year=? WHERE beast=?',
                   (after, year, beast))
    else:
        db.execute('INSERT INTO beast_disciplines VALUES(?,?,?,?,?)',
                   (beast, discipline, after, year, year))
    db.execute('INSERT INTO beast_discipline_years VALUES(?,?,?,?,?,?,?,?,?)',
               (beast, year, site, discipline, stage, aptitude, before, after, restored))
    if restored:
        db.execute('UPDATE spirit_beasts SET vitality=vitality+? WHERE id=?', (restored, beast))


def inspect(db, beast, page=1):
    """Inspect.

    Parameters: db, beast, page.
    """
    if not 1 <= page <= 1000000:
        raise ValueError('Invalid page')
    row = db.execute('''SELECT
        discipline,
        skill,
        first_year,
        last_year
    FROM beast_disciplines
        WHERE beast=?''', (beast,)).fetchone()
    if not row:
        print('No recorded beast discipline.')
        return
    discipline, skill, first, last = row
    print(f'Beast #{beast} | {discipline} | skill {skill}/100 | practiced {first} to {last}')
    rows = db.execute('''SELECT
        year,
        settlement,
        stage,
        aptitude,
        skill_before,
        skill_after,
        vitality_restored
    FROM beast_discipline_years WHERE beast=? ORDER BY year DESC LIMIT 16 OFFSET ?''',
                      (beast, (page - 1) * 15)).fetchall()
    for year, site, stage, aptitude, before, after, restored in rows[:15]:
        print(f'{year} | settlement #{site} | stage {stage} | aptitude {aptitude} '
              f'| skill {before}->{after} | vitality +{restored}')
    if len(rows) > 15:
        print(f'More discipline records on page {page+1}.')
    for expedition, year, skill, bonus in db.execute('''SELECT
        g.expedition,
        e.year,
        g.skill,
        g.bonus
    FROM beast_discipline_guidance g JOIN expedition_beast_guides e ON e.expedition=g.expedition
        WHERE g.beast=? ORDER BY e.year DESC,g.expedition DESC LIMIT 15''', (beast,)):
        print(f'{year} | expedition #{expedition} | pathfinding skill {skill} | guidance +{bonus}')
