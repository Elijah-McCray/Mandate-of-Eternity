"""Staged expeditions into spirit sites and recoverable technique lineages."""

from dataclasses import dataclass

from mandate_sim.world.civilization import record
from mandate_sim.cultivation.cultivation import compatible, learn
from mandate_sim.world.rules import get
from mandate_sim.society.society import rng_for
from mandate_sim.society import news
from mandate_sim.cultivation.talismans import use as use_talisman
from mandate_sim.cultivation.ruins import survey as survey_ruin, deliver as deliver_ruin
from mandate_sim.runtime import reservations, scheduler


SCHEMA = """
CREATE TABLE spirit_sites(
    id INTEGER PRIMARY KEY, home INTEGER NOT NULL REFERENCES settlements(id),
    name TEXT NOT NULL, kind TEXT NOT NULL, discovered INTEGER NOT NULL,
    danger INTEGER NOT NULL, richness INTEGER NOT NULL, cooldown_until INTEGER NOT NULL,
    visits INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX spirit_sites_by_home ON spirit_sites(home,cooldown_until);
CREATE TABLE expeditions(
    id INTEGER PRIMARY KEY, sect INTEGER NOT NULL REFERENCES organizations(id),
    site INTEGER NOT NULL REFERENCES spirit_sites(id), leader INTEGER NOT NULL REFERENCES people(id),
    started INTEGER NOT NULL, next_phase INTEGER NOT NULL,
    phase TEXT NOT NULL CHECK(phase IN ('outbound','survey','return','complete','abandoned')),
    ended INTEGER, reward TEXT, technique INTEGER REFERENCES techniques(id), amount INTEGER NOT NULL DEFAULT 0
);
CREATE UNIQUE INDEX active_expedition_by_sect ON expeditions(sect) WHERE ended IS NULL;
CREATE UNIQUE INDEX active_expedition_by_site ON expeditions(site) WHERE ended IS NULL;
CREATE INDEX expedition_due ON expeditions(next_phase) WHERE ended IS NULL;
CREATE TABLE expedition_members(
    expedition INTEGER NOT NULL REFERENCES expeditions(id), person INTEGER NOT NULL REFERENCES people(id),
    released INTEGER, PRIMARY KEY(expedition,person)
);
CREATE UNIQUE INDEX expedition_participant ON expedition_members(person) WHERE released IS NULL;
"""


@dataclass(frozen=True)
class SiteType:
    """Site type data and behavior."""
    prefix: str
    terrain: tuple
    herbs: str
    difficulty: int


SITE_TYPES = (
    SiteType('Overgrown Shrine', ('forest', 'grassland'), 'cloud moss', 38),
    SiteType('Flooded Reliquary', ('river valley', 'wetland'), 'red reed', 46),
    SiteType('Echo Cavern', ('highland', 'forest'), 'cloud moss', 52),
    SiteType('Hidden Spring', ('wetland', 'river valley', 'grassland'), 'silverleaf', 32),
)


def discover(world, year):
    """Discover.

    Parameters: world, year.
    """
    db = world.db
    seed = int(world.meta('seed'))
    for sid, name, terrain, qi in db.execute('''SELECT
        id,
        name,
        terrain,
        qi
    FROM settlements s
        WHERE qi>=42 AND s.population>=90 AND s.shortage=0 AND (s.id+?)%5=0
        AND EXISTS (SELECT 1 FROM organizations o WHERE o.home=s.id AND o.kind='sect' AND o.dissolved IS NULL)
        AND (SELECT count(*) FROM spirit_sites w WHERE w.home=s.id)<3 ORDER BY id''', (year,)).fetchall():
        rng = rng_for(seed, 'spirit-site', sid, year)
        if rng.randrange(3):
            continue
        descriptor = rng.choice([kind for kind in SITE_TYPES if terrain in kind.terrain])
        danger = max(15, min(85, descriptor.difficulty + qi // 7 + rng.randrange(-9, 10)))
        richness = 16 + qi // 2 + rng.randrange(15)
        title = f'{descriptor.prefix} of {name.split(" (",1)[0]}'
        site = db.execute('''INSERT INTO spirit_sites(home,name,kind,discovered,danger,richness,cooldown_until)
            VALUES(?,?,?,?,?,?,?)''', (sid, title, descriptor.prefix, year, danger, richness, year + 1)).lastrowid
        detail = f'{title} #{site} discovered near settlement #{sid}; local courier notice posted'
        event = record(db, year, 'spirit_site_discovered', None, detail)
        news.add_notice(db, year, sid, 'discovery', detail, event=event, lifetime=9)


def launch(db, year, seed):
    """Launch.

    Parameters: db, year, seed.
    """
    rate = get(db, 'expedition-rate')
    if not rate:
        return
    sects = db.execute('''SELECT
        o.id,
        o.home,
        c.doctrine
    FROM organizations o JOIN settlements t ON t.id=o.home
        LEFT JOIN sect_charters c ON c.organization=o.id
        WHERE o.kind='sect' AND o.dissolved IS NULL AND t.shortage=0
          AND NOT EXISTS (SELECT 1 FROM expeditions e WHERE e.sect=o.id AND e.ended IS NULL)
        ORDER BY o.id''').fetchall()
    for sect, home, doctrine in sects:
        cadence = 2 if doctrine == 'expeditions' else 6 if doctrine == 'seclusion' else 4
        if db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='town_news'"
        ).fetchone():
            from mandate_sim.society import news
            if news.opportunity_leads(db, home, year, min_confidence=50):
                cadence = max(1, cadence - 1)
        if rng_for(seed, 'expedition-launch', sect, year).randrange(100 * cadence) >= rate:
            continue
        site = db.execute('''SELECT
            w.id,
            w.danger
        FROM spirit_sites w WHERE w.home=? AND w.cooldown_until<=?
          AND NOT EXISTS (SELECT 1 FROM expeditions e WHERE e.site=w.id AND e.ended IS NULL)
          ORDER BY w.visits,w.richness DESC,w.id LIMIT 1''', (home, year)).fetchone()
        if site is None:
            continue
        team = db.execute('''SELECT p.id FROM memberships m JOIN people p ON p.id=m.person
            WHERE m.organization=? AND p.home=? AND p.death IS NULL AND p.realm>=1 AND ?-p.birth BETWEEN 18 AND 80
              AND NOT EXISTS (SELECT 1 FROM away_residents e WHERE e.person=p.id)
              AND NOT EXISTS (SELECT 1 FROM illness_episodes i WHERE i.person=p.id AND i.resolved IS NULL)
              AND NOT EXISTS (SELECT 1 FROM councils c WHERE c.leader=p.id)
            ORDER BY p.realm DESC,p.comprehension DESC,p.id''', (sect, home, year)).fetchall()
        team = [row for row in team if reservations.available(
            db, row[0], 'expedition travel', 'expedition', None)][:4]
        if len(team) < 2:
            continue
        cost = 6 + site[1] // 6
        db.execute('SAVEPOINT launch_expedition')
        if not db.execute('UPDATE settlements SET food=food-? WHERE id=? AND food>=?',
                          (cost, home, cost)).rowcount:
            db.execute('ROLLBACK TO launch_expedition')
            db.execute('RELEASE launch_expedition')
            continue
        leader = team[0][0]
        eid = db.execute('''INSERT INTO expeditions(sect,site,leader,started,next_phase,phase)
            VALUES(?,?,?,?,?,'outbound')''', (sect, site[0], leader, year, year + 1)).lastrowid
        db.executemany('INSERT INTO expedition_members VALUES(?,?,NULL)', ((eid, pid)
                       for (pid,) in team))
        due = scheduler.year_tick(year + 3)
        if not all(reservations.acquire(db, pid, 'expedition travel', 'expedition', eid,
                                        f'expedition #{eid}', scheduler.year_tick(year), due) for (pid,) in team):
            db.execute('ROLLBACK TO launch_expedition')
            db.execute('RELEASE launch_expedition')
            continue
        db.execute('RELEASE launch_expedition')
        record(db, year, 'expedition_departed', leader,
               f'Expedition #{eid} departed for spirit site #{site[0]}')


def participants(db, eid, home):
    """Participants.

    Parameters: db, eid, home.
    """
    return db.execute('''SELECT
        p.id,
        p.realm,
        p.root,
        p.physique,
        p.comprehension,
        p.aptitude
    FROM expedition_members m JOIN people p ON p.id=m.person
        WHERE m.expedition=? AND m.released IS NULL AND p.death IS NULL AND p.home=?
        AND NOT EXISTS (SELECT 1 FROM illness_episodes i WHERE i.person=p.id AND i.resolved IS NULL)
        ORDER BY p.realm DESC,p.comprehension DESC,p.id''', (eid, home)).fetchall()


def find_lost_method(db, home, team):
    """Find lost method.

    Parameters: db, home, team.
    """
    lost = db.execute('''SELECT DISTINCT t.id,t.affinity FROM techniques t
        JOIN knowledge k ON k.technique=t.id JOIN people p ON p.id=k.person
        WHERE t.lost_year IS NOT NULL AND p.home=?
        ORDER BY t.lost_year DESC,t.id LIMIT 15''', (home,)).fetchall()
    for technique, affinity in lost:
        if any(compatible(root, physique, affinity) for _, _, root, physique, _, _ in team):
            return technique
    return None


def survey(db, year, eid, home, danger, richness, site_type, team, rng):
    """Survey.

    Parameters: db, year, eid, home, danger, richness, site_type, team, rng.
    """
    from mandate_sim.cultivation.beast_bonds import assistance
    from mandate_sim.cultivation.spirit_senses import expedition_clues

    skill = sum(realm * 8 + comprehension // 9 + aptitude // 18 for _,
                realm, _, _, comprehension, aptitude in team)
    result = skill + rng.randrange(0, 45) - danger
    site = db.execute('SELECT site FROM expeditions WHERE id=?', (eid,)).fetchone()[0]
    result += expedition_clues(db, site, year)
    result += assistance(db, year, eid, home, team)
    result += use_talisman(db, year, eid, result)
    if result < 9:
        db.execute(
            "UPDATE expeditions SET phase='return',next_phase=?,reward='none' WHERE id=?", (year + 1, eid))
        record(db, year, 'expedition_retreat',
               team[0][0], f'Expedition #{eid} turned back in difficult terrain')
        return
    if survey_ruin(db, year, eid, team, result):
        db.execute(
            "UPDATE expeditions SET phase='return',next_phase=?,reward='ruin' WHERE id=?", (year + 1, eid))
        return
    if result > 44 and rng.randrange(3) == 0:
        technique = find_lost_method(db, home, team)
        if technique:
            db.execute("UPDATE expeditions SET phase='return',next_phase=?,reward='inscription',technique=? WHERE id=?",
                       (year + 1, technique, eid))
            return
    herb = next(kind.herbs for kind in SITE_TYPES if kind.prefix == site_type)
    amount = max(1, min(60, richness // 3 + result // 5))
    db.execute("UPDATE expeditions SET phase='return',next_phase=?,reward=?,amount=? WHERE id=?",
               (year + 1, herb, amount, eid))


def deliver(db, year, eid, home, rewards, team):
    """Deliver.

    Parameters: db, year, eid, home, rewards, team.
    """
    reward, technique, amount = rewards
    if reward == 'ruin':
        deliver_ruin(db, year, eid, team[0][0], home)
    elif reward == 'inscription':
        affinity = db.execute('SELECT affinity FROM techniques WHERE id=?',
                              (technique,)).fetchone()[0]
        for pid, _, root, physique, _, _ in team:
            if compatible(root, physique, affinity):
                if learn(db, year, pid, technique, mastery=25,
                         source_type='expedition', source_id=eid):
                    revived = db.execute('UPDATE techniques SET lost_year=NULL WHERE id=? AND lost_year IS NOT NULL',
                                         (technique,)).rowcount
                    if revived:
                        record(db, year, 'technique_rediscovered', pid,
                               f'Expedition #{eid} decoded an inscription of technique #{technique}')
                    return
    elif reward not in (None, 'none'):
        db.execute('UPDATE herb_patches SET stock=stock+? WHERE settlement=? AND herb=?',
                   (amount, home, reward))
        record(db, year, 'expedition_supplies', team[0][0],
               f'Expedition #{eid} brought back {amount} {reward}')


def progress(world, year):
    """Progress.

    Parameters: world, year.
    """
    db = world.db
    seed = int(world.meta('seed'))
    current = db.execute('''SELECT
        e.id,
        e.phase,
        e.reward,
        e.technique,
        e.amount,
        w.id,
        w.home,
        w.danger,
        w.richness,
        w.kind
    FROM expeditions e JOIN spirit_sites w ON w.id=e.site
        WHERE e.ended IS NULL AND e.next_phase<=? ORDER BY e.id''', (year,)).fetchall()
    for eid, phase, reward, technique, amount, site, home, danger, richness, kind in current:
        team = participants(db, eid, home)
        if not team or (phase != 'return' and len(team) < 2):
            close(db, year, eid, site, 'abandoned')
            record(db, year, 'expedition_abandoned', None,
                   f'Expedition #{eid} lost its available team')
        elif phase == 'outbound':
            db.execute("UPDATE expeditions SET phase='survey',next_phase=? WHERE id=?", (year + 1, eid))
        elif phase == 'survey':
            survey(db, year, eid, home, danger, richness, kind,
                   team, rng_for(seed, 'explore', eid, year))
        else:
            deliver(db, year, eid, home, (reward, technique, amount), team)
            close(db, year, eid, site, 'complete')
            record(db, year, 'expedition_returned',
                   team[0][0], f'Expedition #{eid} returned from spirit site #{site}')


def close(db, year, eid, site, phase):
    """Close.

    Parameters: db, year, eid, site, phase.
    """
    db.execute('UPDATE expeditions SET phase=?,ended=? WHERE id=?', (phase, year, eid))
    members = db.execute(
        'SELECT person FROM expedition_members WHERE expedition=? AND released IS NULL', (eid,)).fetchall()
    db.execute('UPDATE expedition_members SET released=? WHERE expedition=? AND released IS NULL', (year, eid))
    tick = scheduler.year_tick(year)
    for (person,) in members:
        reservations.release(db, person, 'expedition travel', 'expedition', eid, tick, phase)
    db.execute('UPDATE spirit_sites SET visits=visits+1,cooldown_until=? WHERE id=?', (year + 4, site))


def step(world, year):
    """Step.

    Parameters: world, year.
    """
    progress(world, year)
    discover(world, year)
    launch(world.db, year, int(world.meta('seed')))


def show_sites(db, home=None):
    """Show sites.

    Parameters: db, home.
    """
    for sid, name, place, discovered, danger, richness, visits, due in db.execute('''SELECT
        id,
        name,
        home,
        discovered,
        danger,
        richness,
        visits,
        cooldown_until
    FROM spirit_sites
        WHERE (? IS NULL OR home=?) ORDER BY discovered DESC,id DESC LIMIT 40''', (home, home)):
        print(f'#{sid} {name} | settlement #{place} | discovered {discovered} | danger {danger} '
              f'| richness {richness} | visits {visits} | return available {due}')


def inspect(db, eid=None):
    """Inspect.

    Parameters: db, eid.
    """
    for row in db.execute('''SELECT
        id,
        sect,
        site,
        leader,
        started,
        phase,
        ended,
        reward
    FROM expeditions
            WHERE (? IS NULL OR id=?) ORDER BY id DESC LIMIT 35''', (eid, eid)):
        identity, sect, site, leader, started, phase, ended, reward = row
        print(f'#{identity} | sect #{sect} | site #{site} | led by #{leader} | began {started} | {phase}' +
              (f' year {ended}' if ended is not None else '') + (f' | reward {reward}' if reward else ''))
    if eid is not None:
        for pid, name in db.execute('''SELECT
            p.id,
            p.name
        FROM expedition_members m JOIN people p ON p.id=m.person
            WHERE m.expedition=? ORDER BY p.id''', (eid,)):
            print(f'  Person #{pid} {name}')
