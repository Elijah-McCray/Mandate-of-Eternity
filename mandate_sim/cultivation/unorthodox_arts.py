"""Unorthodox cultivation traditions, taint accumulation and recovery paths.

Implements Section 092 of the Mandate of Eternity specification:
- Unorthodox paths trading faster short-term progress for spiritual taint and risk
- Practitioner registries, secrecy/exposure levels, and local sect scrutiny
- Periodic purification/recovery actions reducing accumulated taint
- Causal karma and news consequences when exposed practices cause harm
- Paginated observer inspection for traditions and practitioners
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules
from mandate_sim.world.civilization import record


SCHEMA = """
CREATE TABLE unorthodox_traditions(
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    school TEXT NOT NULL CHECK(school IN (
        'blood_refining','corpse_tempering','ghost_lantern','resonance_siphon','shadow_pill'
    )),
    origin_site INTEGER NOT NULL REFERENCES settlements(id),
    founder INTEGER NOT NULL REFERENCES people(id),
    founded_year INTEGER NOT NULL,
    speed_bonus INTEGER NOT NULL CHECK(speed_bonus BETWEEN 2 AND 10),
    taint_rate INTEGER NOT NULL CHECK(taint_rate BETWEEN 2 AND 12),
    secrecy INTEGER NOT NULL CHECK(secrecy BETWEEN 0 AND 100),
    status TEXT NOT NULL CHECK(status IN ('hidden','rumored','exposed','dormant'))
);
CREATE TABLE unorthodox_practitioners(
    tradition INTEGER NOT NULL REFERENCES unorthodox_traditions(id),
    person INTEGER NOT NULL REFERENCES people(id),
    joined_year INTEGER NOT NULL,
    taint INTEGER NOT NULL DEFAULT 0 CHECK(taint BETWEEN 0 AND 100),
    purified_count INTEGER NOT NULL DEFAULT 0,
    last_practice INTEGER NOT NULL,
    status TEXT NOT NULL CHECK(status IN ('active','recovering','reformed','deceased')),
    PRIMARY KEY(tradition,person)
);
CREATE INDEX unorthodox_by_person ON unorthodox_practitioners(person,status);
CREATE TABLE taint_recoveries(
    id INTEGER PRIMARY KEY,
    tradition INTEGER NOT NULL REFERENCES unorthodox_traditions(id),
    person INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    method TEXT NOT NULL CHECK(method IN ('seclusion','healer_care','purification_array','renunciation')),
    taint_before INTEGER NOT NULL,
    taint_after INTEGER NOT NULL
);
"""


@dataclass(frozen=True)
class SchoolSpec:
    """School spec data and behavior."""
    school: str
    title: str
    speed: int
    taint: int


SCHOOL_SPECS = (
    SchoolSpec('blood_refining', 'Crimson Marrow Method', 6, 7),
    SchoolSpec('corpse_tempering', 'Iron-Husk Tempering', 5, 5),
    SchoolSpec('ghost_lantern', 'Pale Lantern Soul Art', 4, 6),
    SchoolSpec('resonance_siphon', 'Hollow Meridian Draw', 7, 8),
    SchoolSpec('shadow_pill', 'Ashen Furnace Regimen', 5, 6),
)


def _table_exists(db, name):
    """Table exists.

    Parameters: db, name.
    """
    return db.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
    ).fetchone() is not None


def found_or_recruit(db, year, seed):
    """Rarely seed an unorthodox tradition or recruit an ambitious struggling cultivator."""
    candidates = db.execute(
        '''SELECT
            id,
            home,
            realm,
            ambition,
            loyalty
        FROM people
           WHERE death IS NULL AND home IS NOT NULL AND realm>=1 AND realm<10 AND ambition>=65
           ORDER BY ambition DESC,id LIMIT 15'''
    ).fetchall()
    created = 0
    for pid, site, realm, amb, loy in candidates:
        rng = rng_for(seed, 'unorthodox-pick', pid, year)
        if rng.randrange(100) >= 8:
            continue
        if db.execute(
            "SELECT 1 FROM unorthodox_practitioners WHERE person=? AND status='active'", (pid,)
        ).fetchone():
            continue
        existing = db.execute(
            "SELECT id FROM unorthodox_traditions WHERE origin_site=? AND status<>'dormant' LIMIT 1",
            (site,),
        ).fetchone()
        if existing:
            tid = existing[0]
        else:
            spec = SCHOOL_SPECS[rng.randrange(len(SCHOOL_SPECS))]
            name = f'{spec.title} (Site #{site})'
            if db.execute('SELECT 1 FROM unorthodox_traditions WHERE name=?', (name,)).fetchone():
                continue
            tid = db.execute(
                '''INSERT INTO unorthodox_traditions
                (name,school,origin_site,founder,founded_year,speed_bonus,taint_rate,secrecy,status)
                VALUES(?,?,?,?,?,?,?,80,'hidden')''',
                (name, spec.school, site, pid, year, spec.speed, spec.taint),
            ).lastrowid
        db.execute(
            '''INSERT OR IGNORE INTO unorthodox_practitioners
            (tradition,person,joined_year,taint,purified_count,last_practice,status)
            VALUES(?,?,?,0,0,?,'active')''',
            (tid, pid, year, year),
        )
        created += 1
    return created


def practice_and_recover(db, year, seed):
    """Advance active practitioners, accumulate taint, trigger exposure, or run recovery."""
    rows = db.execute(
        '''SELECT
            p.tradition,
            p.person,
            p.taint,
            p.status,
            t.speed_bonus,
            t.taint_rate,
            t.secrecy,
            t.status,
            t.origin_site,
            t.name,
            pe.death,
            pe.realm
        FROM unorthodox_practitioners p
           JOIN unorthodox_traditions t ON t.id=p.tradition
           JOIN people pe ON pe.id=p.person
           WHERE p.status IN ('active','recovering')
           ORDER BY p.tradition,p.person'''
    ).fetchall()
    for (tid, pid, taint, p_status, speed, t_rate, secrecy, t_status, site, name, death, realm) in rows:
        if death is not None:
            db.execute(
                "UPDATE unorthodox_practitioners SET status='deceased' WHERE tradition=? AND person=?",
                (tid, pid),
            )
            continue
        rng = rng_for(seed, 'unorthodox-step', tid, pid, year)
        if p_status == 'recovering' or taint >= 65:
            method = 'renunciation' if taint >= 85 else (
                'healer_care' if rng.randrange(2) == 0 else 'seclusion')
            relief = 18 if method == 'renunciation' else (14 if method == 'healer_care' else 10)
            after = max(0, taint - relief)
            next_status = 'reformed' if (method == 'renunciation' and after <= 20) else (
                'active' if after <= 25 else 'recovering'
            )
            db.execute(
                '''UPDATE unorthodox_practitioners SET taint=?,purified_count=purified_count+1,
                   status=?,last_practice=? WHERE tradition=? AND person=?''',
                (after, next_status, year, tid, pid),
            )
            db.execute(
                '''INSERT INTO taint_recoveries(tradition,person,year,method,taint_before,taint_after)
                   VALUES(?,?,?,?,?,?)''',
                (tid, pid, year, method, taint, after),
            )
            continue

        new_taint = min(100, taint + t_rate)
        if realm < 10:
            db.execute('UPDATE people SET progress=progress+? WHERE id=? AND realm<10', (speed, pid))
        new_secrecy = max(0, secrecy - 3 - int(new_taint >= 50) * 4)
        new_t_status = 'exposed' if new_secrecy <= 20 else (
            'rumored' if new_secrecy <= 50 else 'hidden')
        db.execute(
            '''UPDATE unorthodox_practitioners SET taint=?,last_practice=? WHERE tradition=? AND person=?''',
            (new_taint, year, tid, pid),
        )
        db.execute(
            'UPDATE unorthodox_traditions SET secrecy=?,status=? WHERE id=?',
            (new_secrecy, new_t_status, tid),
        )
        if new_t_status == 'exposed' and t_status != 'exposed':
            detail = f'Unorthodox tradition {name} (#{tid}) exposed at settlement #{site}'
            ev = record(db, year, 'unorthodox_exposed', pid, detail)
            if _table_exists(db, 'news_notices'):
                from mandate_sim.society import news
                news.add_notice(db, year, site, 'hazard', detail, event=ev, lifetime=6)
            if _table_exists(db, 'karma_ledger'):
                from mandate_sim.cultivation import karma
                karma.post_entry(db, pid, year, 'harm', -4, detail, settlement=site, event=ev)

    # Mark traditions with no living active/recovering practitioners dormant
    db.execute(
        '''UPDATE unorthodox_traditions SET status='dormant'
           WHERE status<>'dormant' AND NOT EXISTS (
               SELECT 1 FROM unorthodox_practitioners p
               WHERE p.tradition=unorthodox_traditions.id AND p.status IN ('active','recovering')
           )'''
    )


def step(world, year):
    """Step.

    Parameters: world, year.
    """
    if not rules.get(world.db, 'unorthodox-enabled'):
        return
    seed = int(world.meta('seed'))
    found_or_recruit(world.db, year, seed)
    practice_and_recover(world.db, year, seed)


def inspect(db, page=1):
    """Inspect.

    Parameters: db, page.
    """
    for tid, name, school, site, speed, t_rate, secrecy, status, members in page_rows(
        db,
        '''SELECT t.id,t.name,t.school,t.origin_site,t.speed_bonus,t.taint_rate,
                  t.secrecy,t.status,
                  (SELECT count(*) FROM unorthodox_practitioners p
                   WHERE p.tradition=t.id AND p.status IN ('active','recovering'))
           FROM unorthodox_traditions t ORDER BY t.id DESC''',
        (),
        page,
    ):
        print(
            f'#{tid} {name} [{status}] ({school}) | site #{site} | speed +{speed} '
            f'| taint +{t_rate} | secrecy {secrecy}% | {members} active'
        )
