"""Personal qi channels, safe capacity, and recovery after overextension."""

from dataclasses import dataclass

from mandate_sim.world.civilization import record
from mandate_sim.society.society import rng_for
from mandate_sim.cultivation import anatomy, ambient, energy


SCHEMA = """
CREATE TABLE qi_channels(
    person INTEGER NOT NULL REFERENCES people(id), channel TEXT NOT NULL,
    opened INTEGER NOT NULL, depth INTEGER NOT NULL CHECK(depth BETWEEN 1 AND 5),
    reserve INTEGER NOT NULL CHECK(reserve>=0), injury INTEGER NOT NULL CHECK(injury BETWEEN 0 AND 100),
    reviewed INTEGER NOT NULL, PRIMARY KEY(person,channel)
);
CREATE TABLE channel_changes(
    id INTEGER PRIMARY KEY, person INTEGER NOT NULL, channel TEXT NOT NULL, year INTEGER NOT NULL,
    change TEXT NOT NULL, earlier INTEGER NOT NULL, current INTEGER NOT NULL,
    FOREIGN KEY(person,channel) REFERENCES qi_channels(person,channel)
);
CREATE INDEX channels_by_person ON channel_changes(person,year DESC,id DESC);
CREATE TABLE channel_interventions(
    person INTEGER NOT NULL, channel TEXT NOT NULL, year INTEGER NOT NULL,
    settlement INTEGER NOT NULL REFERENCES settlements(id), dose INTEGER NOT NULL CHECK(dose>0),
    recovered INTEGER NOT NULL CHECK(recovered>0),
    PRIMARY KEY(person,channel,year), FOREIGN KEY(person,channel) REFERENCES qi_channels(person,channel)
);
"""


@dataclass(frozen=True)
class Channel:
    """Channel data and behavior."""
    name: str
    realm: int
    affinity: tuple
    qi: int
    growth: int


CHANNELS = (
    Channel('Root Gate', 1, (1, 2, 5), 46, 3),
    Channel('Breath Circuit', 1, (3, 4, 8), 50, 4),
    Channel('Jade Spine', 2, (5, 6, 7), 57, 5),
    Channel('Celestial Bridge', 3, (6, 8, 9), 69, 6),
)
BY_NAME = {channel.name: channel for channel in CHANNELS}


def changelog(db, pid, name, year, change, prior, value):
    """Changelog.

    Parameters: db, pid, name, year, change, prior, value.
    """
    db.execute('''INSERT INTO channel_changes(person,channel,year,change,earlier,current)
        VALUES(?,?,?,?,?,?)''', (pid, name, year, change, prior, value))


def open_channels(world, year):
    """Open channels.

    Parameters: world, year.
    """
    if year < 6:
        return
    db = world.db
    seed = int(world.meta('seed'))
    people = db.execute('''SELECT p.id,p.realm,p.root,p.bone,p.physique,p.aptitude,s.qi,p.home,
        coalesce((SELECT max(k.mastery) FROM knowledge k WHERE k.person=p.id),0)
        FROM people p JOIN settlements s ON s.id=p.home
        WHERE p.death IS NULL AND p.realm>=1 AND p.birth<=?-18 AND s.shortage=0
          AND (p.id*4099+?)%23=0
          AND NOT EXISTS(SELECT 1 FROM path_seals z WHERE z.person=p.id AND z.ended IS NULL)
          AND (p.realm=4 OR EXISTS(SELECT 1 FROM ordinary_practice a
              WHERE a.person=p.id AND a.year=? AND a.outcome='practiced'))
          AND NOT EXISTS (SELECT 1 FROM away_residents a WHERE a.person=p.id)
          AND NOT EXISTS (SELECT 1 FROM illness_episodes e WHERE e.person=p.id AND e.resolved IS NULL)
          AND NOT EXISTS (SELECT 1 FROM practice_reservations r WHERE r.person=p.id AND r.released IS NULL)
        ORDER BY p.realm DESC,p.id''', (year, year * 97 + seed % 100019, year)).fetchall()
    for pid, realm, root, bone, physique, talent, qi, home, mastery in people:
        seen = {name for (name,) in db.execute(
            'SELECT channel FROM qi_channels WHERE person=?', (pid,))}
        if len(seen) >= min(4, realm + 1) or (realm == 1 and mastery < 30):
            continue
        choices = [entry for entry in CHANNELS if entry.realm <= realm and entry.name not in seen and
                   qi + bone * 6 >= entry.qi and (root in entry.affinity or physique or mastery >= 78)]
        if not choices:
            continue
        rng = rng_for(seed, 'qi-channel', pid, year)
        if rng.randrange(100) > min(92, 23 + talent // 3 + mastery // 4 + bone * 8):
            continue
        channel = rng.choice(choices)
        requested = min(energy.limit(db, pid, channel.name, 1, realm),
                        12 + talent // 10 + channel.growth)
        reserve = ambient.draw(db, year, home, pid, root, 'channel opening',
                               channel.name, requested, minimum=6)
        if not reserve:
            continue
        db.execute('INSERT INTO qi_channels VALUES(?,?,?,1,?,0,?)',
                   (pid, channel.name, year, reserve, year))
        changelog(db, pid, channel.name, year, 'opened', 0, 1)
        record(db, year, 'qi_channel_opened', pid,
               f'Opened the {channel.name} with {reserve} reserve')


def recover(db, year):
    """Recover.

    Parameters: db, year.
    """
    patients = db.execute('''SELECT
        q.person,
        q.channel,
        q.injury,
        p.home,
        p.physique,
        m.doses
    FROM qi_channels q
        JOIN people p ON p.id=q.person JOIN medicine_stock m ON m.settlement=p.home
        WHERE p.death IS NULL AND q.injury>0 ORDER BY q.injury DESC,q.person,q.channel''').fetchall()
    for pid, name, injury, home, physique, _ in patients:
        recovery = 4 + physique
        if injury >= 24 and db.execute('UPDATE medicine_stock SET doses=doses-1 WHERE settlement=? AND doses>0',
                                       (home,)).rowcount:
            recovery += 10
            db.execute('INSERT INTO channel_interventions VALUES(?,?,?, ?,1,?)',
                       (pid, name, year, home, min(injury, recovery)))
        after = max(0, injury - recovery)
        db.execute('UPDATE qi_channels SET injury=? WHERE person=? AND channel=?', (after, pid, name))
        if not after:
            changelog(db, pid, name, year, 'healed', injury, after)
            record(db, year, 'qi_channel_healed', pid, f'The {name} recovered')


def refine(world, year):
    """Refine.

    Parameters: world, year.
    """
    db = world.db
    seed = int(world.meta('seed'))
    rows = db.execute('''SELECT q.person,q.channel,q.depth,q.reserve,q.injury,p.realm,p.aptitude,
        coalesce(f.strain,0),s.qi,p.home,p.root FROM qi_channels q JOIN people p ON p.id=q.person
        JOIN settlements s ON s.id=p.home LEFT JOIN cultivation_foundations f ON f.person=q.person
        WHERE p.death IS NULL AND q.opened<? AND (q.person+?)%3=0
            AND NOT EXISTS(SELECT 1 FROM path_seals z WHERE z.person=p.id AND z.ended IS NULL)
            AND (p.realm=4 OR EXISTS(SELECT 1 FROM ordinary_practice a
                WHERE a.person=p.id AND a.year=? AND a.outcome='practiced'))
            AND NOT EXISTS (SELECT 1 FROM away_residents a WHERE a.person=p.id)
            AND NOT EXISTS (SELECT 1 FROM illness_episodes e WHERE e.person=p.id AND e.resolved IS NULL)
            AND NOT EXISTS (SELECT 1 FROM practice_reservations r WHERE r.person=p.id AND r.released IS NULL)
        ORDER BY q.person,q.channel''', (year, year, year)).fetchall()
    for pid, name, depth, reserve, injury, realm, aptitude, strain, qi, home, root in rows:
        descriptor = BY_NAME[name]
        rng = rng_for(seed, 'channel-refinement', pid, name, year)
        risk = max(0, strain - depth * 9 - injury // 2)
        if risk and rng.randrange(100) < risk:
            damage = min(100, injury + 12 + risk // 4)
            db.execute(
                'UPDATE qi_channels SET injury=?,reviewed=? WHERE person=? AND channel=?', (damage, year, pid, name))
            changelog(db, pid, name, year, 'strained', injury, damage)
            continue
        if injury >= 15:
            continue
        limit = energy.limit(db, pid, name, depth, realm)
        request = min(limit - reserve, max(2, descriptor.growth + qi // 25 + aptitude // 30))
        gain = ambient.draw(db, year, home, pid, root, 'channel refinement',
                            name, request) if request > 0 else 0
        new = reserve + gain
        if new >= limit and depth < min(5, realm + 1) and rng.randrange(3) == 0:
            depth += 1
            changelog(db, pid, name, year, 'deepened', depth - 1, depth)
            record(db, year, 'qi_channel_deepened', pid, f'The {name} reached depth {depth}')
        db.execute('UPDATE qi_channels SET depth=?,reserve=?,reviewed=? WHERE person=? AND channel=?',
                   (depth, new, year, pid, name))


def training_bonus(db, year, preset):
    """Training bonus.

    Parameters: db, year, preset.
    """
    rows = db.execute("""SELECT q.person,sum(max(0,q.depth+q.reserve/35-q.injury/9)),
        a.days,a.desired_days FROM qi_channels q JOIN ordinary_practice a ON a.person=q.person
        JOIN people p ON p.id=q.person WHERE p.death IS NULL AND p.realm BETWEEN 1 AND 3
          AND a.year=? AND a.outcome='practiced' AND q.injury<15
        GROUP BY q.person ORDER BY q.person""", (year,)).fetchall()
    for person, benefit, days, desired in rows:
        gain = min(9, benefit) * days // desired
        if gain:
            spent = energy.spend(db, year, person, 'channel practice',
                                 (gain + 2) // 3, floor=4, partial=True)
            if spent:
                db.execute('UPDATE people SET progress=progress+? WHERE id=?',
                           (min(gain, spent * 3), person))


def step(world, year):
    """Step.

    Parameters: world, year.
    """
    recover(world.db, year)
    open_channels(world, year)
    anatomy.establish(world.db, year)
    refine(world, year)
    training_bonus(world.db, year, world.meta('preset'))
    anatomy.coordinate(world.db, year, world.meta('preset'))


def inspect(db, person):
    """Inspect.

    Parameters: db, person.
    """
    for name, opened, depth, reserve, injury in db.execute('''SELECT
        channel,
        opened,
        depth,
        reserve,
        injury
    FROM qi_channels WHERE person=? ORDER BY depth DESC,channel''', (person,)):
        print(f'{name} | opened {opened} | depth {depth} | reserve {reserve} | injury {injury}')
    for year, channel, change, earlier, value in db.execute('''SELECT
        year,
        channel,
        change,
        earlier,
        current
    FROM channel_changes
        WHERE person=? ORDER BY year DESC,id DESC LIMIT 20''', (person,)):
        print(f'  Year {year} | {channel} {change} | {earlier} to {value}')
