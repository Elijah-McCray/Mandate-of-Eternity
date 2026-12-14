"""Scribe-built formations that modify local training, harvests, or care."""

from dataclasses import dataclass

from mandate_sim.world.civilization import record
from mandate_sim.society import news
from mandate_sim.world import geomancy


SCHEMA = """
CREATE TABLE formations(
    id INTEGER PRIMARY KEY, settlement INTEGER NOT NULL REFERENCES settlements(id),
    sect INTEGER NOT NULL REFERENCES organizations(id), builder INTEGER NOT NULL REFERENCES people(id),
    pattern TEXT NOT NULL, constructed INTEGER NOT NULL,
    integrity INTEGER NOT NULL CHECK(integrity BETWEEN 0 AND 100),
    strength INTEGER NOT NULL CHECK(strength>0), retired INTEGER
);
CREATE UNIQUE INDEX active_formation_site ON formations(settlement) WHERE retired IS NULL;
CREATE TABLE formation_maintenance(
    formation INTEGER NOT NULL REFERENCES formations(id), year INTEGER NOT NULL,
    ore INTEGER NOT NULL, tools INTEGER NOT NULL, coins INTEGER NOT NULL,
    recovered INTEGER NOT NULL, PRIMARY KEY(formation,year)
);
CREATE TABLE formation_years(
    settlement INTEGER NOT NULL REFERENCES settlements(id), year INTEGER NOT NULL,
    formation INTEGER NOT NULL REFERENCES formations(id), training INTEGER NOT NULL,
    harvest INTEGER NOT NULL, healing INTEGER NOT NULL, PRIMARY KEY(settlement,year)
);
"""


@dataclass(frozen=True)
class Pattern:
    name: str
    ore: int
    tools: int
    coins: int
    training: int = 0
    harvest: int = 0
    healing: int = 0


PATTERNS={
    'growth':Pattern('Green Rain Array',20,16,27,harvest=8),
    'focus':Pattern('Gathering Qi Array',24,17,32,training=3),
    'care':Pattern('Quiet Breath Array',15,13,38,healing=100),
}

BY_NAME={pattern.name:pattern for pattern in PATTERNS.values()}


def pay(db, sid, ore, tools, coins):
    return db.execute('''UPDATE settlement_economy SET ore=ore-?,tools=tools-?,treasury=treasury-?
        WHERE settlement=? AND ore>=? AND tools>=? AND treasury>=?''',
        (ore,tools,coins,sid,ore,tools,coins)).rowcount==1


def active_pattern(db, sid, chart, policy, year):
    fragile=db.execute('''SELECT coalesce(sum(shortage),0) FROM settlement_years
        WHERE settlement=? AND year>=?''',(sid,year-4)).fetchone()[0]
    if policy=='clinics':
        return PATTERNS['care']
    if fragile or policy=='granaries' and chart!='seclusion':
        return PATTERNS['growth']
    return PATTERNS['focus']


def commission(db, year):
    sites=db.execute('''SELECT o.id,o.home,c.doctrine,a.policy,s.qi,s.population
        FROM organizations o JOIN sect_charters c ON c.organization=o.id
        JOIN councils a ON a.settlement=o.home JOIN settlements s ON s.id=o.home
        JOIN settlement_economy e ON e.settlement=o.home
        WHERE o.kind='sect' AND o.dissolved IS NULL AND o.leader IS NOT NULL AND s.shortage=0
          AND e.infrastructure>=18 AND s.qi>=45 AND s.population>=90 AND (o.id+?)%5=0
          AND NOT EXISTS (SELECT 1 FROM formations f WHERE f.settlement=o.home AND f.retired IS NULL)
        ORDER BY o.id''',(year,)).fetchall()
    for sect,sid,chart,policy,qi,pop in sites:
        architect=db.execute('''SELECT p.id,p.comprehension,f.qualified FROM people p
            JOIN professions f ON f.person=p.id WHERE p.home=? AND p.death IS NULL AND ?-p.birth BETWEEN 23 AND 75
              AND f.profession='scribe' AND p.comprehension>=70
              AND NOT EXISTS (SELECT 1 FROM illness_episodes i WHERE i.person=p.id AND i.resolved IS NULL)
              AND NOT EXISTS (SELECT 1 FROM expedition_members x WHERE x.person=p.id AND x.released IS NULL)
            ORDER BY f.qualified DESC,p.comprehension DESC,p.id LIMIT 1''',(sid,year)).fetchone()
        if architect is None:
            continue
        pattern=active_pattern(db,sid,chart,policy,year)
        if not pay(db,sid,pattern.ore,pattern.tools,pattern.coins+pop//90):
            continue
        pid,skill,qualified=architect
        strength=70+skill//3+qi//8+qualified*9
        identity=db.execute('''INSERT INTO formations(settlement,sect,builder,pattern,constructed,integrity,strength)
            VALUES(?,?,?,?,?,100,?)''',(sid,sect,pid,pattern.name,year,strength)).lastrowid
        fit,_confidence=geomancy.site_formation(db,identity,sid,year,pattern.name)
        if fit is not None:
            strength+=max(0,fit-55)//8
            db.execute('UPDATE formations SET strength=? WHERE id=?',(strength,identity))
        record(db,year,'formation_built',pid,f'Built {pattern.name} #{identity} in settlement #{sid}')


def wear_and_maintain(db, year):
    formations=db.execute('''SELECT f.id,f.settlement,f.pattern,f.integrity,f.strength,o.dissolved,
        coalesce(y.damage,0),s.shortage
        FROM formations f JOIN organizations o ON o.id=f.sect JOIN settlements s ON s.id=f.settlement
        LEFT JOIN climate_years y ON y.settlement=f.settlement AND y.year=?
        WHERE f.retired IS NULL AND f.constructed<? ORDER BY f.id''',(year,year)).fetchall()
    for identity,sid,name,integrity,strength,dissolved,damage,shortage in formations:
        remaining=max(0,integrity-5-damage*2-8*int(dissolved is not None))
        if dissolved is None and 8<=remaining<=74 and not shortage and pay(db,sid,4,5,8):
            regained=min(32,100-remaining)
            remaining+=regained
            db.execute('INSERT INTO formation_maintenance VALUES(?,?,?,?,?,?)',
                       (identity,year,4,5,8,regained))
        if not remaining:
            db.execute('UPDATE formations SET retired=?,integrity=0 WHERE id=?',(year,identity))
            detail=f'{name} #{identity} fell inactive in settlement #{sid}; local notice posted'
            event=record(db,year,'formation_failed',None,detail)
            news.add_notice(db,year,sid,'public works',detail,event=event,lifetime=6)
        else:
            db.execute('UPDATE formations SET integrity=? WHERE id=?',(remaining,identity))
            add_effects(db,year,sid,identity,name,strength,remaining)


def add_effects(db, year, sid, identity, name, strength, integrity):
    pattern=BY_NAME[name]
    power=strength*integrity
    db.execute('INSERT INTO formation_years VALUES(?,?,?,?,?,?)',(sid,year,identity,
        pattern.training*power//10000,pattern.harvest*power//10000,pattern.healing*power//10000))


def train(db, year, preset):
    if db.execute('SELECT 1 FROM formation_years WHERE year=? AND training>0 LIMIT 1',(year,)).fetchone() is None:
        return
    db.execute('''UPDATE people SET progress=progress+y.training FROM formation_years y
        WHERE y.settlement=people.home AND y.year=? AND y.training>0 AND death IS NULL
          AND realm<4 AND (root>0 OR physique>0) AND ?-birth>=14
          AND (?<>'dawn' OR EXISTS (SELECT 1 FROM knowledge n WHERE n.person=people.id AND n.mastery>=15))
          AND NOT EXISTS (SELECT 1 FROM illness_episodes i WHERE i.person=people.id AND i.resolved IS NULL)
          AND NOT EXISTS (SELECT 1 FROM expedition_members x WHERE x.person=people.id AND x.released IS NULL)''',
        (year,year,preset))


def inspect(db, sid):
    for identity,pattern,sect,builder,built,state,power,retired in db.execute('''SELECT id,pattern,
        sect,builder,constructed,integrity,strength,retired FROM formations WHERE settlement=?
        ORDER BY constructed DESC,id DESC LIMIT 20''',(sid,)):
        print(f'Formation #{identity} {pattern} | sect #{sect} | builder #{builder} | formed {built}'
              + (f' | failed {retired}' if retired is not None else f' | integrity {state} | strength {power}'))
    for year,training,harvest,healing in db.execute('''SELECT year,training,harvest,healing FROM formation_years
        WHERE settlement=? ORDER BY year DESC LIMIT 10''',(sid,)):
        print(f'Year {year} | training +{training} | harvest +{harvest}% | care +{healing}')
