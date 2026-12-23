"""Civilization-wide cultivation frontier, regional realm aliases, and ascension boundary."""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world.civilization import record
from mandate_sim.world import rules
from mandate_sim.cultivation.realm_catalog import REALM_DEFAULTS, MAX_LOCAL_REALM

SCHEMA = """
CREATE TABLE realm_frontier(
    realm_rank INTEGER PRIMARY KEY CHECK(realm_rank BETWEEN 0 AND 11),
    canonical_name TEXT NOT NULL,
    reference_lifespan INTEGER NOT NULL,
    discovered_year INTEGER,
    first_attainer INTEGER REFERENCES people(id),
    origin_site INTEGER REFERENCES settlements(id),
    status TEXT NOT NULL CHECK(status IN ('unknown','observed','reproducible','boundary')),
    reproducible_count INTEGER NOT NULL DEFAULT 0 CHECK(reproducible_count>=0)
);
CREATE TABLE regional_realm_names(
    site INTEGER NOT NULL REFERENCES settlements(id),
    realm_rank INTEGER NOT NULL REFERENCES realm_frontier(realm_rank),
    local_alias TEXT NOT NULL,
    coined_year INTEGER NOT NULL,
    source_org INTEGER REFERENCES organizations(id),
    PRIMARY KEY(site,realm_rank)
);
CREATE TABLE ascension_departures(
    person INTEGER PRIMARY KEY REFERENCES people(id),
    departed_year INTEGER NOT NULL,
    origin_site INTEGER REFERENCES settlements(id),
    final_realm INTEGER NOT NULL,
    dao_depth INTEGER NOT NULL DEFAULT 0,
    estate_settled INTEGER NOT NULL DEFAULT 1 CHECK(estate_settled IN (0,1)),
    boundary_event INTEGER REFERENCES events(id),
    note TEXT NOT NULL
);
CREATE INDEX ascensions_by_year ON ascension_departures(departed_year DESC,person);
"""

# Canonical 12-stage reference ontology from Specification Section 013
REFERENCE_REALMS = tuple((rank, name, age) for rank, name, age, _ in REALM_DEFAULTS)

LOCAL_REALM_ALIASES = {
    1: ('Breath Awakening', 'Qi Gathering', 'Inner Spark', 'First Gate'),
    2: ('Pillar Building', 'Dao Base', 'Meridian Sea', 'Earthly Root'),
    3: ('Elixir Pill', 'Core Condensation', 'Radiant Pellet', 'Golden Seed'),
    4: ('Spirit Infant', 'Origin Spirit', 'Primordial Form', 'Soul Bud'),
}


def install(db, year, preset='mortals'):
    """Install.

    Parameters: db, year, preset.
    """
    if db.execute('SELECT 1 FROM realm_frontier LIMIT 1').fetchone():
        return
    max_present = db.execute('SELECT coalesce(max(realm),0) FROM people').fetchone()[0]
    for rank, name, life in REFERENCE_REALMS:
        if rank == 0:
            status = 'reproducible'
            disc = year
        elif rank == 11:
            status = 'boundary'
            disc = None
        elif preset == 'dawn':
            status = 'unknown'
            disc = None
        elif rank <= max_present:
            status = 'reproducible'
            disc = year
        else:
            status = 'unknown'
            disc = None
        count = db.execute('SELECT count(*) FROM people WHERE realm>=?',
                           (rank,)).fetchone()[0] if disc is not None else 0
        db.execute(
            '''INSERT OR IGNORE INTO realm_frontier
            (realm_rank,canonical_name,reference_lifespan,discovered_year,first_attainer,origin_site,status,reproducible_count)
            VALUES(?,?,?,?,NULL,NULL,?,?)''',
            (rank, name, life, disc, status, count),
        )


def step(w, year):
    """Step.

    Parameters: w, year.
    """
    db = w.db
    preset = w.meta('preset')
    seed = int(w.meta('seed'))
    install(db, year, preset)

    # 1. Update civilization-wide discovered frontier from actual living/historical attainments
    for rank, count in db.execute(
        'SELECT realm,count(*) FROM people WHERE realm BETWEEN 1 AND 10 GROUP BY realm ORDER BY realm'
    ).fetchall():
        row = db.execute(
            'SELECT status,discovered_year FROM realm_frontier WHERE realm_rank=?',
            (rank,),
        ).fetchone()
        if not row:
            continue
        status, disc = row
        if status == 'unknown':
            first = db.execute(
                'SELECT id,home FROM people WHERE realm>=? ORDER BY id LIMIT 1',
                (rank,),
            ).fetchone()
            new_status = 'reproducible' if count >= 3 else 'observed'
            db.execute(
                '''UPDATE realm_frontier SET discovered_year=?,first_attainer=?,origin_site=?,
                status=?,reproducible_count=? WHERE realm_rank=?''',
                (year, first[0] if first else None, first[1] if first else None,
                 new_status, count, rank),
            )
            if first:
                record(db, year, 'frontier_realm_discovered', first[0],
                       f'first demonstrated realm rank {rank} at settlement #{first[1]}')
        else:
            new_status = 'reproducible' if count >= 3 else status
            db.execute(
                'UPDATE realm_frontier SET status=?,reproducible_count=? WHERE realm_rank=?',
                (new_status, count, rank),
            )

        # Coin regional cultural aliases when a settlement has multiple practitioners of a newly reached rank
        if rank in LOCAL_REALM_ALIASES:
            sites = db.execute(
                '''SELECT home FROM people WHERE death IS NULL AND realm>=? AND home IS NOT NULL
                GROUP BY home HAVING count(*)>=2 ORDER BY home''',
                (rank,),
            ).fetchall()
            aliases = LOCAL_REALM_ALIASES[rank]
            for (site,) in sites:
                if db.execute(
                    'SELECT 1 FROM regional_realm_names WHERE site=? AND realm_rank=?',
                    (site, rank),
                ).fetchone():
                    continue
                rng = rng_for(seed, 'realm-alias', site * 17 + rank, year)
                alias = aliases[rng.randrange(len(aliases))]
                org = db.execute(
                    'SELECT id FROM organizations WHERE home=? AND dissolved IS NULL ORDER BY id LIMIT 1',
                    (site,),
                ).fetchone()
                db.execute(
                    'INSERT OR IGNORE INTO regional_realm_names VALUES(?,?,?,?,?)',
                    (site, rank, alias, year, org[0] if org else None),
                )



def depart(db, year, pid):
    """Commit a successful staged gate to the local-world lifecycle.

    The legacy death column is the inactive-person marker used by subsystems.
    The separate departure record supplies the actual outcome for observers.
    """
    row = db.execute("""SELECT p.home,p.realm,coalesce((SELECT max(understanding)
        FROM dao_insights WHERE person=p.id),0) FROM people p
        WHERE p.id=? AND p.death IS NULL AND p.realm=? AND p.home IS NOT NULL
        AND NOT EXISTS(SELECT 1 FROM ascension_departures WHERE person=p.id)""",
        (pid, MAX_LOCAL_REALM)).fetchone()
    if not row or row[2] < 80:
        return False
    site, realm, dao_depth = row
    ev = record(db, year, 'ascension_departure', pid,
                f'Passed boundary from settlement #{site} (realm {realm}, Dao {dao_depth})')
    db.execute('UPDATE people SET death=? WHERE id=? AND death IS NULL', (year, pid))
    from mandate_sim.runtime import dependencies, scheduler
    dependencies.publish(db, 'person', pid, scheduler.year_tick(year), 'ascended')
    scheduler.cancel_subject(db, 'person', pid, kind='natural_death')
    db.execute("""INSERT INTO ascension_departures
        (person,departed_year,origin_site,final_realm,dao_depth,estate_settled,boundary_event,note)
        VALUES(?,?,?,?,?,0,?,'lawful boundary departure; upper realm remains abstract')""",
        (pid, year, site, realm, dao_depth, ev))
    db.execute("""UPDATE realm_frontier SET discovered_year=coalesce(discovered_year,?),
        first_attainer=coalesce(first_attainer,?),origin_site=coalesce(origin_site,?),
        reproducible_count=reproducible_count+1 WHERE realm_rank=11""", (year, pid, site))
    return True


def inspect(db, page=1):
    """Inspect.

    Parameters: db, page.
    """
    for rank, name, life, st, dyr, first, site, cnt in page_rows(
        db,
        '''SELECT realm_rank,canonical_name,reference_lifespan,status,discovered_year,
        first_attainer,origin_site,reproducible_count
        FROM realm_frontier ORDER BY realm_rank''',
        (),
        page,
    ):
        disc = f'year {dyr} by #{first or "-"} at site #{site or "-"}' if dyr is not None else 'undiscovered'
        print(
            f'  Rank {rank:2d} {name:28s} | ref life {life:6,d} | [{st:12s}] | count {cnt:,} | {disc}')


def inspect_ascended(db, page=1):
    """Inspect ascended.

    Parameters: db, page.
    """
    for pid, name, yr, site, realm, dao, note in page_rows(
        db,
        '''SELECT a.person,p.name,a.departed_year,a.origin_site,a.final_realm,a.dao_depth,a.note
        FROM ascension_departures a JOIN people p ON p.id=a.person
        ORDER BY a.departed_year DESC,a.person''',
        (),
        page,
    ):
        print(f'  Person #{pid} {name} | departed year {yr} from site #{site or "-"} '
              f'| realm {realm} | Dao {dao} | {note}')
