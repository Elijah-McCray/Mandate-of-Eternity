"""Professional care of living spirit beasts and keeper experience."""

from mandate_sim.population import expertise
from mandate_sim.economy import labor_capacity
from mandate_sim.world.civilization import record


SCHEMA = """
CREATE TABLE beast_care_years(
    id INTEGER PRIMARY KEY,
    beast INTEGER NOT NULL REFERENCES spirit_beasts(id),
    keeper INTEGER NOT NULL REFERENCES people(id),
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    year INTEGER NOT NULL,
    skill INTEGER NOT NULL CHECK(skill BETWEEN 0 AND 100),
    vitality_before INTEGER NOT NULL CHECK(vitality_before>=0),
    basic_care INTEGER NOT NULL CHECK(basic_care>=0),
    treatment INTEGER NOT NULL CHECK(treatment IN (0,4)),
    vitality_after INTEGER NOT NULL CHECK(vitality_after=vitality_before+basic_care+treatment),
    UNIQUE(beast,year),
    UNIQUE(keeper,year)
);
CREATE INDEX beast_care_site_history ON beast_care_years(settlement,year DESC,id DESC);
CREATE INDEX beast_care_keeper_history ON beast_care_years(keeper,year DESC,id DESC);
"""


def step(world, year):
    """Step.

    Parameters: world, year.
    """
    db = world.db
    beasts = db.execute('''SELECT
        b.id,
        b.settlement,
        b.name,
        b.vitality
    FROM spirit_beasts b
        JOIN settlements s ON s.id=b.settlement WHERE b.passed IS NULL AND s.shortage=0
        ORDER BY b.vitality,b.id''').fetchall()
    used = set()
    for beast, site, name, vitality in beasts:
        keeper = db.execute('''SELECT p.id,coalesce(k.score,0),p.comprehension FROM people p
            LEFT JOIN vocational_expertise k ON k.person=p.id AND k.trade='beast keeper'
            WHERE p.home=? AND p.death IS NULL AND p.birth BETWEEN ?-75 AND ?-18
              AND (k.person IS NOT NULL OR EXISTS(SELECT 1 FROM professions f
                  WHERE f.person=p.id AND f.profession IN ('farmer','healer')))
              AND NOT EXISTS(SELECT 1 FROM away_residents a WHERE a.person=p.id)
              AND NOT EXISTS(SELECT 1 FROM illness_episodes i WHERE i.person=p.id AND i.resolved IS NULL)
            ORDER BY coalesce(k.score,0) DESC,p.comprehension DESC,p.id''', (site, year, year))
        candidates = [row for row in keeper if row[0] not in used]
        keeper.close()
        available = labor_capacity.service_slots(db, year, [row[0] for row in candidates],
                                                 'spirit beast husbandry', 4)
        if not available:
            continue
        pid = available[0]
        _, score, comprehension = next(row for row in candidates if row[0] == pid)
        used.add(pid)
        skill = min(100, score + comprehension // 5)
        basic = 1 + skill // 25
        treatment = 0
        if vitality < 65:
            paid = db.execute('''UPDATE herb_patches SET stock=stock-1
                WHERE settlement=? AND herb='silverleaf' AND stock>=4''', (site,)).rowcount
            if paid:
                treatment = 4
        after = vitality + basic + treatment
        db.execute('UPDATE spirit_beasts SET vitality=? WHERE id=?', (after, beast))
        care = db.execute('''INSERT INTO beast_care_years
            (beast,keeper,settlement,year,skill,vitality_before,basic_care,treatment,vitality_after)
            VALUES(?,?,?,?,?,?,?,?,?)''', (beast, pid, site, year, skill, vitality, basic, treatment, after)).lastrowid
        labor_capacity.record_service(db, year, pid, 'spirit beast husbandry', 'beast care', care)
        expertise.credit(db, pid, 'beast keeper', year, 'spirit beast care', 3 + int(treatment > 0))
        if score < 34 <= expertise.proficiency(db, pid, 'beast keeper'):
            record(db, year, 'beast_keeper_trained', pid,
                   f'Qualified in spirit-beast care through tending {name}')


def inspect(db, site, page=1):
    """Inspect.

    Parameters: db, site, page.
    """
    if not 1 <= page <= 1000000:
        raise ValueError('Invalid page')
    rows = db.execute('''SELECT
        h.year,
        h.beast,
        b.name,
        h.keeper,
        p.name,
        h.skill,
        h.vitality_before,
        h.basic_care,
        h.treatment,
        h.vitality_after
    FROM beast_care_years h
        JOIN spirit_beasts b ON b.id=h.beast JOIN people p ON p.id=h.keeper
        WHERE h.settlement=? ORDER BY h.year DESC,h.id DESC LIMIT 16 OFFSET ?''',
                      (site, (page - 1) * 15)).fetchall()
    for year, beast, name, keeper, person, skill, before, basic, treatment, after in rows[:15]:
        print(f'  Husbandry | {year} | {person} #{keeper} cared for {name} #{beast} '
              f'| skill {skill} | vitality {before}->{after} | treatment +{treatment}')
    if len(rows) > 15:
        print(f'More husbandry records on page {page+1}.')
