"""Oral history traditions, generational retellings and memory preservation.

Implements Section 078 of the Mandate of Eternity specification:
- Living oral traditions seeded from memorable local events
- Generational retellings with measurable fidelity drift and embellishment
- Scribe preservation into written record locking fidelity against further drift
- Natural fading when settlements lose living storytellers
- Paginated observer queries for traditions and retelling chains
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules
from mandate_sim.world.civilization import record


SCHEMA = """
CREATE TABLE oral_traditions(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    source_event INTEGER REFERENCES events(id),
    origin_year INTEGER NOT NULL,
    keeper INTEGER NOT NULL REFERENCES people(id),
    theme TEXT NOT NULL CHECK(theme IN (
        'founding','heroism','calamity','cultivation','craft','diplomacy'
    )),
    title TEXT NOT NULL,
    fidelity INTEGER NOT NULL CHECK(fidelity BETWEEN 0 AND 100),
    retellings INTEGER NOT NULL DEFAULT 1,
    written_down INTEGER NOT NULL DEFAULT 0 CHECK(written_down IN (0,1)),
    status TEXT NOT NULL CHECK(status IN ('living','preserved','faded')),
    last_told INTEGER NOT NULL
);
CREATE INDEX oral_by_site ON oral_traditions(settlement,status,id DESC);
CREATE TABLE oral_retellings(
    id INTEGER PRIMARY KEY,
    tradition INTEGER NOT NULL REFERENCES oral_traditions(id),
    year INTEGER NOT NULL,
    teller INTEGER NOT NULL REFERENCES people(id),
    fidelity_before INTEGER NOT NULL,
    fidelity_after INTEGER NOT NULL,
    shift_note TEXT NOT NULL
);
CREATE INDEX retellings_by_tradition ON oral_retellings(tradition,year DESC,id DESC);
"""

EVENT_THEMES = {
    'settlement_founded': ('founding', 'Tale of the First Hearth'),
    'breakthrough': ('cultivation', 'Ballad of the Ascending Gate'),
    'secret_domain_opened': ('cultivation', 'Song of the Hidden Court'),
    'habitat_restored': ('craft', 'Hymn of the Returning Springs'),
    'federation_founded': ('diplomacy', 'Chronicle of the Sworn Towns'),
    'road_closed': ('calamity', 'Lament of the Washed Ford'),
    'beast_advanced': ('cultivation', 'Lore of the Awakened Guardian'),
}


def seed_traditions(db, year, seed):
    """Turn notable current-year events into living oral traditions."""
    kinds = tuple(EVENT_THEMES)
    placeholders = ','.join('?' for _ in kinds)
    rows = db.execute(
        f'''SELECT e.id,e.kind,e.person,p.home FROM events e
            LEFT JOIN people p ON p.id=e.person
            WHERE e.year=? AND e.kind IN ({placeholders}) AND p.home IS NOT NULL
            ORDER BY e.id LIMIT 12''',
        (year, *kinds),
    ).fetchall()
    seeded = 0
    for ev_id, ekind, pid, site in rows:
        if db.execute(
            'SELECT 1 FROM oral_traditions WHERE source_event=?', (ev_id,)
        ).fetchone():
            continue
        rng = rng_for(seed, 'oral-seed', ev_id, year)
        if rng.randrange(100) >= 35:
            continue
        theme, base_title = EVENT_THEMES[ekind]
        title = f'{base_title} (yr {year})'
        tid = db.execute(
            '''INSERT INTO oral_traditions
            (settlement,source_event,origin_year,keeper,theme,title,fidelity,retellings,written_down,status,last_told)
            VALUES(?,?,?,?,?,?,90,1,0,'living',?)''',
            (site, ev_id, year, pid, theme, title, year),
        ).lastrowid
        db.execute(
            '''INSERT INTO oral_retellings(tradition,year,teller,fidelity_before,fidelity_after,shift_note)
               VALUES(?,?,?,100,90,'first oral telling')''',
            (tid, year, pid),
        )
        seeded += 1
    return seeded


def retell_and_preserve(db, year, seed):
    """Advance living oral traditions through retelling, drift, scribe preservation, or fading."""
    rows = db.execute(
        '''SELECT
            id,
            settlement,
            keeper,
            fidelity,
            retellings,
            last_told,
            title
        FROM oral_traditions WHERE status='living' ORDER BY id LIMIT 30'''
    ).fetchall()
    updated = 0
    for tid, site, keeper, fidelity, retellings, last_told, title in rows:
        if year - last_told < 4:
            continue
        teller = db.execute(
            '''SELECT
                p.id,
                f.profession,
                p.comprehension
            FROM people p
               LEFT JOIN professions f ON f.person=p.id
               WHERE p.home=? AND p.death IS NULL AND ?-p.birth>=18
               ORDER BY (f.profession='scribe') DESC,p.comprehension DESC,p.id LIMIT 1''',
            (site, year),
        ).fetchone()
        if not teller:
            if year - last_told >= 20:
                db.execute("UPDATE oral_traditions SET status='faded' WHERE id=?", (tid,))
            continue
        teller_id, prof, comp = teller
        rng = rng_for(seed, 'oral-retell', tid, year)
        if prof == 'scribe' and comp >= 55 and rng.randrange(100) < 35:
            db.execute(
                '''UPDATE oral_traditions SET keeper=?,written_down=1,status='preserved',
                   last_told=?,retellings=retellings+1 WHERE id=?''',
                (teller_id, year, tid),
            )
            db.execute(
                '''INSERT INTO oral_retellings(tradition,year,teller,fidelity_before,fidelity_after,shift_note)
                   VALUES(?,?,?,?,?,'copied to written chronicle')''',
                (tid, year, teller_id, fidelity, fidelity),
            )
            record(db, year, 'oral_history_preserved', teller_id,
                   f'Preserved oral tradition {title} (#{tid})')
        else:
            drift = max(2, 10 - comp // 15 + rng.randrange(4))
            new_fid = max(0, fidelity - drift)
            new_status = 'faded' if new_fid < 10 else 'living'
            db.execute(
                '''UPDATE oral_traditions SET keeper=?,fidelity=?,retellings=retellings+1,
                   status=?,last_told=? WHERE id=?''',
                (teller_id, new_fid, new_status, year, tid),
            )
            note = 'embellished in generational retelling' if new_fid >= 10 else 'faded beyond clear recall'
            db.execute(
                '''INSERT INTO oral_retellings(tradition,year,teller,fidelity_before,fidelity_after,shift_note)
                   VALUES(?,?,?,?,?,?)''',
                (tid, year, teller_id, fidelity, new_fid, note),
            )
        updated += 1
    return updated


def step(world, year):
    """Step.

    Parameters: world, year.
    """
    if not rules.get(world.db, 'oral-history-enabled'):
        return
    seed = int(world.meta('seed'))
    seed_traditions(world.db, year, seed)
    retell_and_preserve(world.db, year, seed)


def inspect(db, site, page=1):
    """Inspect.

    Parameters: db, site, page.
    """
    for tid, title, theme, fid, cnt, status, yr, last_yr in page_rows(
        db,
        '''SELECT id,title,theme,fidelity,retellings,status,origin_year,last_told
           FROM oral_traditions WHERE settlement=? ORDER BY last_told DESC,id DESC''',
        (site,),
        page,
    ):
        print(
            f'#{tid} {title} [{status}] ({theme}) | fidelity {fid}% | '
            f'{cnt} tellings | origin {yr}, last {last_yr}'
        )
