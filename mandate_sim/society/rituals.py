"""Collective sect rites with preparation, consumed materials, and recorded outcomes."""

from dataclasses import dataclass

from mandate_sim.world.civilization import record
from mandate_sim.society.society import rng_for
from mandate_sim.economy.workshops import adjust


SCHEMA = """
CREATE TABLE sect_rites(
    id INTEGER PRIMARY KEY, sect INTEGER NOT NULL REFERENCES organizations(id),
    settlement INTEGER NOT NULL REFERENCES settlements(id), organizer INTEGER NOT NULL REFERENCES people(id),
    rite TEXT NOT NULL, began INTEGER NOT NULL, scheduled INTEGER NOT NULL,
    ended INTEGER, outcome TEXT CHECK(outcome IN ('completed','failed','cancelled')), result INTEGER,
    CHECK((ended IS NULL AND outcome IS NULL) OR (ended IS NOT NULL AND outcome IS NOT NULL))
);
CREATE UNIQUE INDEX active_town_rite ON sect_rites(settlement) WHERE ended IS NULL;
CREATE TABLE rite_participants(
    rite INTEGER NOT NULL REFERENCES sect_rites(id), person INTEGER NOT NULL REFERENCES people(id),
    affinity INTEGER NOT NULL, attended INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY(rite,person)
);
CREATE TABLE rite_blessings(
    rite INTEGER PRIMARY KEY REFERENCES sect_rites(id), settlement INTEGER NOT NULL REFERENCES settlements(id),
    kind TEXT NOT NULL, strength INTEGER NOT NULL CHECK(strength>0), began INTEGER NOT NULL, expires INTEGER NOT NULL
);
CREATE INDEX active_rite_blessings ON rite_blessings(settlement,kind,expires);
"""


@dataclass(frozen=True)
class Rite:
    """Rite data and behavior."""
    name: str
    kind: str
    herb: str
    amount: int
    product: str
    product_amount: int
    threshold: int


RITES = (
    Rite('Gathering of Quiet Lamps', 'cultivation', 'cloud moss', 6, 'paper', 3, 68),
    Rite('Welcoming the Rain', 'harvest', 'red reed', 7, 'ceramics', 2, 61),
    Rite('Respite at First Light', 'healing', 'silverleaf', 8, 'cloth', 2, 63),
)

BY_NAME = {rite.name: rite for rite in RITES}


def choose(policy, doctrine):
    """Choose.

    Parameters: policy, doctrine.
    """
    if policy == 'clinics':
        return RITES[2]
    if policy == 'granaries' and doctrine != 'seclusion':
        return RITES[1]
    return RITES[0]


def sponsor(db, year):
    """Sponsor.

    Parameters: db, year.
    """
    candidates = db.execute('''SELECT
        o.id,
        o.home,
        o.leader,
        c.doctrine,
        a.policy,
        s.qi
    FROM organizations o
        JOIN sect_charters c ON c.organization=o.id JOIN councils a ON a.settlement=o.home
        JOIN settlements s ON s.id=o.home JOIN people p ON p.id=o.leader
        WHERE o.kind='sect' AND o.dissolved IS NULL AND p.death IS NULL AND p.realm>=1 AND p.home=o.home
          AND s.qi>=55 AND s.shortage=0 AND (o.id+?)%6=0
          AND NOT EXISTS (SELECT 1 FROM sect_rites r WHERE r.settlement=o.home AND r.ended IS NULL)
          AND NOT EXISTS (SELECT 1 FROM rite_blessings b WHERE b.settlement=o.home AND b.expires>=?)
        ORDER BY o.id''', (year, year)).fetchall()
    for sect, home, leader, doctrine, policy, qi in candidates:
        rite = choose(policy, doctrine)
        plant = db.execute(
            'SELECT stock FROM herb_patches WHERE settlement=? AND herb=?', (home, rite.herb)).fetchone()
        if not plant or plant[0] < rite.amount:
            continue
        team = db.execute('''SELECT
            p.id,
            p.root
        FROM memberships m JOIN people p ON p.id=m.person
            WHERE m.organization=? AND p.home=? AND p.death IS NULL AND ?-p.birth>=18 AND p.realm>=1
              AND NOT EXISTS (SELECT 1 FROM away_residents x WHERE x.person=p.id)
              AND NOT EXISTS (SELECT 1 FROM illness_episodes i WHERE i.person=p.id AND i.resolved IS NULL)
            ORDER BY p.realm DESC,p.comprehension DESC,p.id LIMIT 6''', (sect, home, year)).fetchall()
        if len(team) < 3 or not adjust(db, home, rite.product, -rite.product_amount):
            continue
        db.execute('UPDATE herb_patches SET stock=stock-? WHERE settlement=? AND herb=?',
                   (rite.amount, home, rite.herb))
        identity = db.execute('''INSERT INTO sect_rites(sect,settlement,organizer,rite,began,scheduled)
            VALUES(?,?,?,?,?,?)''', (sect, home, leader, rite.name, year, year + 1)).lastrowid
        db.executemany('INSERT INTO rite_participants(rite,person,affinity) VALUES(?,?,?)',
                       ((identity, pid, affinity) for pid, affinity in team))
        record(db, year, 'rite_prepared', leader, f'Sect #{sect} prepared {rite.name} #{identity}')


def qualify(db, home, identity):
    """Qualify.

    Parameters: db, home, identity.
    """
    return db.execute('''SELECT p.id,p.realm,p.comprehension,t.affinity,
        coalesce(r.merit,0) FROM rite_participants t JOIN people p ON p.id=t.person
        JOIN sect_rites s ON s.id=t.rite
        LEFT JOIN sect_responsibilities r ON r.organization=s.sect AND r.person=p.id
        WHERE t.rite=? AND p.home=? AND p.death IS NULL
          AND NOT EXISTS (SELECT 1 FROM illness_episodes i WHERE i.person=p.id AND i.resolved IS NULL)
          AND NOT EXISTS (SELECT 1 FROM away_residents a WHERE a.person=p.id)
        ORDER BY p.id''', (identity, home)).fetchall()


def conduct(world, year):
    """Conduct.

    Parameters: world, year.
    """
    db = world.db
    seed = int(world.meta('seed'))
    current = db.execute('''SELECT
        r.id,
        r.sect,
        r.settlement,
        r.organizer,
        r.rite,
        s.qi,
        s.shortage,
        o.dissolved
    FROM sect_rites r JOIN settlements s ON s.id=r.settlement JOIN organizations o ON o.id=r.sect
        WHERE r.ended IS NULL AND r.scheduled<=? ORDER BY r.id''', (year,)).fetchall()
    for identity, sect, home, organizer, name, qi, shortage, dissolved in current:
        rite = BY_NAME[name]
        team = qualify(db, home, identity)
        if len(team) < 3 or shortage or dissolved is not None:
            result = None
            outcome = 'cancelled'
        else:
            roll = rng_for(seed, 'communal-rite', identity, year).randrange(-10, 16)
            diversity = len({affinity for _, _, _, affinity, _ in team})
            result = qi // 3 + roll + diversity * 3 + \
                sum(realm * 3 + skill // 16 + merit // 20 for _, realm, skill, _, merit in team)
            success = result >= rite.threshold
            outcome = 'completed' if success else 'failed'
            db.executemany('UPDATE rite_participants SET attended=1 WHERE rite=? AND person=?',
                           ((identity, pid) for pid, *_ in team))
            if success:
                strength = min(12, 3 + (result - rite.threshold) // 6)
                db.execute('INSERT INTO rite_blessings VALUES(?,?,?,?,?,?)',
                           (identity, home, rite.kind, strength, year, year + 2))
        db.execute('UPDATE sect_rites SET ended=?,outcome=?,result=? WHERE id=?',
                   (year, outcome, result, identity))
        record(db, year, 'rite_' + outcome, organizer,
               f'{name} #{identity} at settlement #{home} {outcome}')


def cultivate(db, year, preset):
    """Cultivate.

    Parameters: db, year, preset.
    """
    db.execute('''WITH blessings AS MATERIALIZED (
        SELECT settlement,max(strength) strength FROM rite_blessings WHERE kind='cultivation'
            AND began<? AND expires>=? GROUP BY settlement
    ) UPDATE people SET progress=progress+b.strength FROM blessings b WHERE people.home=b.settlement
      AND EXISTS(SELECT 1 FROM ordinary_practice pr WHERE pr.person=people.id
                 AND pr.year=? AND pr.outcome='practiced')
      AND death IS NULL AND realm<10 AND ?-birth>=14 AND (root>0 OR physique>0)
      AND NOT EXISTS (SELECT 1 FROM away_residents a WHERE a.person=people.id)
      AND NOT EXISTS (SELECT 1 FROM illness_episodes i WHERE i.person=people.id AND i.resolved IS NULL)
      AND (?<>'dawn' OR EXISTS (SELECT 1 FROM knowledge k WHERE k.person=people.id AND k.mastery>=15))''',
               (year, year, year, year, preset))


def step(world, year):
    """Step.

    Parameters: world, year.
    """
    conduct(world, year)
    sponsor(world.db, year)


def inspect(db, sid=None):
    """Inspect.

    Parameters: db, sid.
    """
    for rite, name, home, began, scheduled, outcome, result in db.execute('''SELECT
        id,
        rite,
        settlement,
        began,
        scheduled,
        outcome,
        result
    FROM sect_rites WHERE (? IS NULL OR settlement=?)
        ORDER BY began DESC,id DESC LIMIT 35''', (sid, sid)):
        print(f'Rite #{rite} {name} | settlement #{home} | prepared {began} ' +
              (f'| {outcome} | performance {result}' if outcome else f'| scheduled {scheduled}'))
