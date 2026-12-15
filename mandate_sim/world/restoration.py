"""Funded field and habitat restoration with material and outcome records."""
from mandate_sim.world import fields
from mandate_sim.economy.workshops import adjust

SCHEMA = """
CREATE TABLE restoration_projects(
    id INTEGER PRIMARY KEY, site INTEGER NOT NULL REFERENCES settlements(id),
    year INTEGER NOT NULL, steward INTEGER NOT NULL REFERENCES people(id),
    coins INTEGER NOT NULL CHECK(coins>0), wood INTEGER NOT NULL CHECK(wood>0),
    tools INTEGER NOT NULL CHECK(tools>0), field_relief INTEGER NOT NULL CHECK(field_relief>=0),
    UNIQUE(site,year)
);
CREATE TABLE habitat_restorations(
    project INTEGER NOT NULL REFERENCES restoration_projects(id), species TEXT NOT NULL,
    before INTEGER NOT NULL CHECK(before BETWEEN 0 AND 100),
    after INTEGER NOT NULL CHECK(after BETWEEN 0 AND before), PRIMARY KEY(project,species)
);
"""


def step(db,year):
    fields.register(db,year)
    sites=db.execute("""SELECT f.site,f.condition,f.pollution,e.treasury,e.tools
        FROM field_sources f JOIN settlement_economy e ON e.settlement=f.site
        JOIN settlements s ON s.id=f.site WHERE s.shortage=0 AND e.treasury>=24 AND e.tools>=4
          AND (f.condition<85 OR f.pollution>=20 OR EXISTS(
            SELECT 1 FROM spirit_habitats h WHERE h.settlement=f.site AND h.disturbance>=55))
          AND (f.site+?)%4=0 ORDER BY f.site""",(year,)).fetchall()
    for site,condition,pollution,coins,tools in sites:
        steward=db.execute("""SELECT p.id FROM people p JOIN professions f ON f.person=p.id
            WHERE p.home=? AND p.death IS NULL AND f.profession IN ('farmer','healer','scribe')
              AND NOT EXISTS(SELECT 1 FROM away_residents a WHERE a.person=p.id)
              AND NOT EXISTS(SELECT 1 FROM illness_episodes i WHERE i.person=p.id AND i.resolved IS NULL)
            ORDER BY f.qualified DESC,p.comprehension DESC,p.id LIMIT 1""",(site,)).fetchone()
        if not steward or not adjust(db,site,'wood',-3):
            continue
        db.execute('UPDATE settlement_economy SET treasury=treasury-12,tools=tools-2 WHERE settlement=?',(site,))
        relief=3+min(6,pollution//10+(100-condition)//15)
        project=db.execute("""INSERT INTO restoration_projects(site,year,steward,coins,wood,tools,field_relief)
            VALUES(?,?,?,12,3,2,?)""",(site,year,steward[0],relief)).lastrowid
        fields.flux(db,site,year,'restoration project',project,restoration=relief)
        for species,before in db.execute('SELECT species,disturbance FROM spirit_habitats WHERE settlement=? ORDER BY species',(site,)).fetchall():
            after=max(0,before-2-relief//2)
            db.execute('UPDATE spirit_habitats SET disturbance=? WHERE settlement=? AND species=?',(after,site,species))
            db.execute('INSERT INTO habitat_restorations VALUES(?,?,?,?)',(project,species,before,after))


def inspect(db,site,page=1):
    if not 1<=page<=1000000:
        raise ValueError('Invalid page')
    rows=db.execute("""SELECT id,year,steward,field_relief FROM restoration_projects WHERE site=?
        ORDER BY year DESC LIMIT 16 OFFSET ?""",(site,(page-1)*15)).fetchall()
    for identity,year,steward,relief in rows[:15]:
        habitats=db.execute('SELECT count(*) FROM habitat_restorations WHERE project=?',(identity,)).fetchone()[0]
        print(f'{year} | project #{identity} | steward #{steward} | field relief {relief} | habitats {habitats}')
    if len(rows)>15:
        print(f'More projects on page {page+1}.')

