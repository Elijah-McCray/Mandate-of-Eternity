"""Talisman inscription schools, symbolic families and substrate compatibility.

Implements Section 096 of the Mandate of Eternity specification:
- Named talisman schools specializing in ward, light, seal, messenger, or calm symbols
- Ink/substrate compatibility ratings and efficiency/durability evolution
- Master-disciple school transmission and revision tracking
- Paginated observer inspection for schools and practitioner registries
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules
from mandate_sim.world.civilization import record


SCHEMA = """
CREATE TABLE talisman_schools(
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    family TEXT NOT NULL CHECK(family IN ('ward','light','seal','messenger','calm')),
    substrate TEXT NOT NULL CHECK(substrate IN ('paper','bark','silk','jade_slip','bamboo')),
    origin_site INTEGER NOT NULL REFERENCES settlements(id),
    founder INTEGER NOT NULL REFERENCES people(id),
    founded_year INTEGER NOT NULL,
    efficiency INTEGER NOT NULL CHECK(efficiency BETWEEN 10 AND 100),
    durability INTEGER NOT NULL CHECK(durability BETWEEN 10 AND 100),
    members_count INTEGER NOT NULL DEFAULT 1,
    status TEXT NOT NULL CHECK(status IN ('active','dormant'))
);
CREATE INDEX talisman_schools_by_site ON talisman_schools(origin_site,status,id);
CREATE TABLE talisman_school_members(
    school INTEGER NOT NULL REFERENCES talisman_schools(id),
    person INTEGER NOT NULL REFERENCES people(id),
    joined_year INTEGER NOT NULL,
    mastery INTEGER NOT NULL DEFAULT 20 CHECK(mastery BETWEEN 0 AND 100),
    last_year INTEGER NOT NULL,
    PRIMARY KEY(school,person)
);
"""


@dataclass(frozen=True)
class SchoolTemplate:
    """School template data and behavior."""
    prefix: str
    family: str
    substrate: str
    eff: int
    dur: int


TEMPLATES = (
    SchoolTemplate('River-Ward Script', 'ward', 'paper', 42, 38),
    SchoolTemplate('Dawn-Lantern Glyph', 'light', 'bark', 36, 44),
    SchoolTemplate('Iron-Gate Seal', 'seal', 'jade_slip', 48, 56),
    SchoolTemplate('Wind-Fold Courier', 'messenger', 'silk', 40, 42),
    SchoolTemplate('Still-Water Charm', 'calm', 'bamboo', 38, 50),
)


def found_schools(db, year, seed):
    """Establish new talisman schools around literate scribes or artisans."""
    sites = db.execute(
        '''SELECT id FROM settlements WHERE population>=100 AND qi>=30
           AND (SELECT count(*) FROM talisman_schools s
                WHERE s.origin_site=settlements.id AND s.status='active')<2
           ORDER BY qi DESC,id LIMIT 6'''
    ).fetchall()
    created = 0
    for (site,) in sites:
        rng = rng_for(seed, 'talisman-school', site, year)
        if rng.randrange(100) >= 15:
            continue
        founder = db.execute(
            '''SELECT
                p.id,
                p.comprehension
            FROM people p JOIN professions f ON f.person=p.id
               WHERE p.home=? AND p.death IS NULL AND f.profession IN ('scribe','artisan')
               ORDER BY p.comprehension DESC,p.id LIMIT 1''',
            (site,),
        ).fetchone()
        if not founder:
            continue
        fid, comp = founder
        tpl = TEMPLATES[rng.randrange(len(TEMPLATES))]
        name = f'{tpl.prefix} (Site #{site})'
        if db.execute('SELECT 1 FROM talisman_schools WHERE name=?', (name,)).fetchone():
            continue
        sid = db.execute(
            '''INSERT INTO talisman_schools
            (name,family,substrate,origin_site,founder,founded_year,efficiency,durability,members_count,status)
            VALUES(?,?,?,?,?,?,?,?,1,'active')''',
            (name, tpl.family, tpl.substrate, site, fid, year,
             min(100, tpl.eff + comp // 10), min(100, tpl.dur + comp // 12)),
        ).lastrowid
        db.execute(
            'INSERT OR IGNORE INTO talisman_school_members VALUES(?,?,?,?,?)',
            (sid, fid, year, min(100, 30 + comp // 4), year),
        )
        record(db, year, 'talisman_school_founded', fid,
               f'Founded {name} (#{sid}) at settlement #{site}')
        created += 1
    return created


def advance_schools(db, year, seed):
    """Recruit local learners, advance mastery, and evolve school efficiency/durability."""
    schools = db.execute(
        '''SELECT
            id,
            origin_site,
            name,
            efficiency,
            durability
        FROM talisman_schools
           WHERE status='active' ORDER BY id'''
    ).fetchall()
    for sid, site, _name, eff, dur in schools:
        rng = rng_for(seed, 'talisman-adv', sid, year)
        recruit = db.execute(
            '''SELECT p.id FROM people p WHERE p.home=? AND p.death IS NULL AND ?-p.birth>=16
               AND NOT EXISTS (SELECT 1 FROM talisman_school_members m WHERE m.school=? AND m.person=p.id)
               ORDER BY p.comprehension DESC,p.id LIMIT 1''',
            (site, year, sid),
        ).fetchone()
        if recruit and rng.randrange(100) < 30:
            db.execute(
                'INSERT OR IGNORE INTO talisman_school_members VALUES(?,?,?,15,?)',
                (sid, recruit[0], year, year),
            )
        living = db.execute(
            '''SELECT
                m.person,
                m.mastery
            FROM talisman_school_members m
               JOIN people p ON p.id=m.person WHERE m.school=? AND p.death IS NULL''',
            (sid,),
        ).fetchall()
        if not living:
            db.execute("UPDATE talisman_schools SET status='dormant',members_count=0 WHERE id=?", (sid,))
            continue
        for pid, mast in living:
            new_m = min(100, mast + 2 + rng.randrange(3))
            db.execute(
                'UPDATE talisman_school_members SET mastery=?,last_year=? WHERE school=? AND person=?',
                (new_m, year, sid, pid),
            )
        new_eff = min(100, eff + int(rng.randrange(100) < 25))
        new_dur = min(100, dur + int(rng.randrange(100) < 20))
        db.execute(
            'UPDATE talisman_schools SET efficiency=?,durability=?,members_count=? WHERE id=?',
            (new_eff, new_dur, len(living), sid),
        )


def step(world, year):
    """Step.

    Parameters: world, year.
    """
    if not rules.get(world.db, 'talisman-schools-enabled'):
        return
    seed = int(world.meta('seed'))
    found_schools(world.db, year, seed)
    advance_schools(world.db, year, seed)


def inspect(db, site=None, page=1):
    """Inspect.

    Parameters: db, site, page.
    """
    if site is not None:
        sql = '''SELECT id,name,family,substrate,efficiency,durability,members_count,status,founded_year
                 FROM talisman_schools WHERE origin_site=? ORDER BY id DESC'''
        args = (site,)
    else:
        sql = '''SELECT id,name,family,substrate,efficiency,durability,members_count,status,founded_year
                 FROM talisman_schools ORDER BY id DESC'''
        args = ()
    for sid, name, fam, sub, eff, dur, cnt, status, yr in page_rows(db, sql, args, page):
        print(
            f'#{sid} {name} [{status}] | {fam}/{sub} | eff {eff} dur {dur} '
            f'| {cnt} members | yr {yr}'
        )
