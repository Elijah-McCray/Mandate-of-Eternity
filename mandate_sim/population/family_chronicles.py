"""Family chronicles, generational milestones and household prestige.

Implements Sections 009, 053 and 073 of the Mandate of Eternity specification:
- Persistent chronicles tied to established households
- Recorded milestone entries (founding, office, breakthrough, craftwork, relocation)
- Prestige accumulation and generational continuity
- Paginated observer inspection for family chronicles
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE family_chronicles(
    id INTEGER PRIMARY KEY,
    household INTEGER NOT NULL UNIQUE REFERENCES households(id),
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    founded_year INTEGER NOT NULL,
    prestige INTEGER NOT NULL DEFAULT 10 CHECK(prestige BETWEEN 0 AND 100),
    entries_count INTEGER NOT NULL DEFAULT 0,
    last_year INTEGER NOT NULL
);
CREATE INDEX family_chron_by_site ON family_chronicles(settlement,prestige DESC,id DESC);
CREATE TABLE family_chronicle_entries(
    id INTEGER PRIMARY KEY,
    chronicle INTEGER NOT NULL REFERENCES family_chronicles(id),
    year INTEGER NOT NULL,
    person INTEGER REFERENCES people(id),
    kind TEXT NOT NULL,
    detail TEXT NOT NULL
);
CREATE INDEX family_entries_by_chron ON family_chronicle_entries(chronicle,year DESC,id DESC);
"""

TRACKED_EVENTS = (
    'breakthrough',
    'council_election',
    'artifact_forged',
    'household_moved',
    'local_technique_lesson_completed',
    'gift_awakened',
)


def update_chronicles(db, year):
    """Initialize family chronicles and record tracked current-year milestones."""
    hh_rows = db.execute(
        '''SELECT
            id,
            home,
            founded
        FROM households
           WHERE dissolved IS NULL
             AND NOT EXISTS (SELECT 1 FROM family_chronicles c WHERE c.household=households.id)
           ORDER BY id LIMIT 20'''
    ).fetchall()
    for hid, site, founded in hh_rows:
        db.execute(
            '''INSERT OR IGNORE INTO family_chronicles(household,settlement,founded_year,prestige,entries_count,last_year)
               VALUES(?,?,?,10,0,?)''',
            (hid, site, founded, year),
        )

    placeholders = ','.join('?' for _ in TRACKED_EVENTS)
    events = db.execute(
        f'''SELECT e.person,e.kind,e.detail,m.household FROM events e
            JOIN household_members m ON m.person=e.person AND m.departed IS NULL
            WHERE e.year=? AND e.person IS NOT NULL AND e.kind IN ({placeholders})
            ORDER BY e.id LIMIT 60''',
        (year, *TRACKED_EVENTS),
    ).fetchall()
    for pid, ekind, detail, hid in events:
        chron = db.execute(
            'SELECT id,prestige,entries_count FROM family_chronicles WHERE household=?',
            (hid,),
        ).fetchone()
        if not chron:
            continue
        cid, prest, cnt = chron
        db.execute(
            '''INSERT INTO family_chronicle_entries(chronicle,year,person,kind,detail)
               VALUES(?,?,?,?,?)''',
            (cid, year, pid, ekind, detail),
        )
        gain = 4 if ekind == 'breakthrough' else (
            3 if ekind in ('council_election', 'artifact_forged') else 2)
        db.execute(
            'UPDATE family_chronicles SET prestige=?,entries_count=?,last_year=? WHERE id=?',
            (min(100, prest + gain), cnt + 1, year, cid),
        )


def step(world, year):
    """Step.

    Parameters: world, year.
    """
    if not rules.get(world.db, 'family-chronicles-enabled'):
        return
    update_chronicles(world.db, year)


def inspect(db, site=None, page=1):
    """Inspect.

    Parameters: db, site, page.
    """
    if site is not None:
        sql = '''SELECT id,household,settlement,founded_year,prestige,entries_count,last_year
                 FROM family_chronicles WHERE settlement=? ORDER BY prestige DESC,id DESC'''
        args = (site,)
    else:
        sql = '''SELECT id,household,settlement,founded_year,prestige,entries_count,last_year
                 FROM family_chronicles ORDER BY prestige DESC,id DESC'''
        args = ()
    for cid, hid, s_id, fyr, prest, cnt, lyr in page_rows(db, sql, args, page):
        print(
            f'#{cid} hh #{hid} site #{s_id} | prestige {prest} '
            f'| {cnt} entries | founded {fyr}, updated {lyr}'
        )
