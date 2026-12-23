"""Multi-decade deep seclusion, world-drift snapshots and identity continuity.

Implements Sections 048, 071 and 088 of the Mandate of Eternity specification:
- Long secluded retreats for high-realm cultivators with finite provisions
- Identity continuity scores anchored by mortal ties and remembered names
- World-drift snapshots recorded at exit (changed settlement pop/qi, departed kin)
- Early awakening on health crisis, starvation, or death
- Paginated observer inspection for active and completed retreats
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules
from mandate_sim.world.civilization import record


SCHEMA = """
CREATE TABLE deep_seclusions(
    id INTEGER PRIMARY KEY,
    person INTEGER NOT NULL REFERENCES people(id),
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    entered_year INTEGER NOT NULL,
    planned_exit INTEGER NOT NULL,
    exited_year INTEGER,
    identity_score INTEGER NOT NULL CHECK(identity_score BETWEEN 0 AND 100),
    progress_gained INTEGER NOT NULL DEFAULT 0,
    dao_gained INTEGER NOT NULL DEFAULT 0,
    entry_population INTEGER NOT NULL,
    entry_qi INTEGER NOT NULL,
    exit_population INTEGER,
    exit_qi INTEGER,
    outcome TEXT CHECK(outcome IN ('completed','awakened_early','interrupted','deceased')),
    status TEXT NOT NULL CHECK(status IN ('active','ended'))
);
CREATE UNIQUE INDEX one_active_deep_seclusion ON deep_seclusions(person) WHERE status='active';
CREATE INDEX deep_seclusions_by_site ON deep_seclusions(settlement,status,id DESC);
CREATE TABLE seclusion_digests(
    seclusion INTEGER PRIMARY KEY REFERENCES deep_seclusions(id),
    years_elapsed INTEGER NOT NULL,
    population_delta INTEGER NOT NULL,
    qi_delta INTEGER NOT NULL,
    kin_lost INTEGER NOT NULL DEFAULT 0,
    summary TEXT NOT NULL
);
"""


def _table_exists(db, name):
    """Table exists.

    Parameters: db, name.
    """
    return db.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
    ).fetchone() is not None


def enter_retreats(db, year, seed):
    """Allow seasoned, unencumbered cultivators to begin long secluded retreats."""
    candidates = db.execute(
        '''SELECT
            p.id,
            p.home,
            p.realm,
            p.loyalty,
            s.population,
            s.qi
        FROM people p JOIN settlements s ON s.id=p.home
           WHERE p.death IS NULL AND p.realm>=2 AND p.realm<10 AND s.shortage=0
             AND NOT EXISTS (SELECT 1 FROM deep_seclusions d WHERE d.person=p.id AND d.status='active')
             AND NOT EXISTS (SELECT 1 FROM away_residents a WHERE a.person=p.id)
             AND NOT EXISTS (SELECT 1 FROM illness_episodes i WHERE i.person=p.id AND i.resolved IS NULL)
           ORDER BY p.realm DESC,p.progress DESC,p.id LIMIT 8'''
    ).fetchall()
    started = 0
    for pid, site, realm, loy, pop, qi in candidates:
        rng = rng_for(seed, 'deep-seclusion', pid, year)
        if rng.randrange(100) >= 12:
            continue
        duration = 8 + realm * 6 + rng.randrange(10)
        identity = max(55, min(100, 65 + loy // 4))
        sid = db.execute(
            '''INSERT INTO deep_seclusions
            (person,settlement,entered_year,planned_exit,identity_score,
             entry_population,entry_qi,status)
            VALUES(?,?,?,?,?,?,?,'active')''',
            (pid, site, year, year + duration, identity, pop, qi),
        ).lastrowid
        record(
            db, year, 'deep_seclusion_entered', pid,
            f'Entered deep seclusion #{sid} at settlement #{site} (planned exit yr {year + duration})',
        )
        started += 1
    return started


def advance_retreats(db, year):
    """Advance active retreats, track identity drift, and emit exit world-drift digests."""
    rows = db.execute(
        '''SELECT
            d.id,
            d.person,
            d.settlement,
            d.entered_year,
            d.planned_exit,
            d.identity_score,
            d.progress_gained,
            d.entry_population,
            d.entry_qi,
            p.death,
            p.realm,
            s.population,
            s.qi,
            s.shortage
        FROM deep_seclusions d
           JOIN people p ON p.id=d.person
           JOIN settlements s ON s.id=d.settlement
           WHERE d.status='active' ORDER BY d.id'''
    ).fetchall()
    for (did, pid, site, entered, planned, ident, prog_g, e_pop, e_qi,
         death, realm, pop, qi, shortage) in rows:
        has_anchor = False
        if _table_exists(db, 'mortal_anchors'):
            has_anchor = db.execute(
                'SELECT 1 FROM mortal_anchors WHERE person=? AND ended IS NULL LIMIT 1', (pid,)
            ).fetchone() is not None
        drift = -1 if not has_anchor else 0
        new_ident = max(10, min(100, ident + drift))

        if death is not None:
            outcome = 'deceased'
        elif shortage:
            outcome = 'awakened_early'
        elif year >= planned:
            outcome = 'completed'
        else:
            gain = max(1, 2 + qi // 35)
            if realm < 10:
                db.execute('UPDATE people SET progress=progress+? WHERE id=? AND realm<10', (gain, pid))
            db.execute(
                'UPDATE deep_seclusions SET identity_score=?,progress_gained=progress_gained+? WHERE id=?',
                (new_ident, gain, did),
            )
            continue

        kin_lost = db.execute(
            '''SELECT count(*) FROM people
               WHERE (mother=? OR father=?) AND death BETWEEN ? AND ?''',
            (pid, pid, entered, year),
        ).fetchone()[0]
        elapsed = max(0, year - entered)
        pop_delta = pop - e_pop
        qi_delta = qi - e_qi
        summary = (
            f'Returned after {elapsed} years ({outcome}); site pop {pop_delta:+d}, '
            f'qi {qi_delta:+d}, children lost {kin_lost}, identity {new_ident}%'
        )
        db.execute(
            '''UPDATE deep_seclusions SET exited_year=?,identity_score=?,
               exit_population=?,exit_qi=?,outcome=?,status='ended' WHERE id=?''',
            (year, new_ident, pop, qi, outcome, did),
        )
        db.execute(
            '''INSERT OR REPLACE INTO seclusion_digests
               (seclusion,years_elapsed,population_delta,qi_delta,kin_lost,summary)
               VALUES(?,?,?,?,?,?)''',
            (did, elapsed, pop_delta, qi_delta, kin_lost, summary),
        )
        detail = f'Deep seclusion #{did} ended ({outcome}): {summary}'
        ev = record(db, year, 'deep_seclusion_ended', pid, detail)
        if outcome == 'completed' and elapsed >= 15 and _table_exists(db, 'news_notices'):
            from mandate_sim.society import news
            news.add_notice(db, year, site, 'cultivation', detail,
                            event=ev, witness=pid, lifetime=6)


def step(world, year):
    """Step.

    Parameters: world, year.
    """
    if not rules.get(world.db, 'deep-seclusion-enabled'):
        return
    seed = int(world.meta('seed'))
    enter_retreats(world.db, year, seed)
    advance_retreats(world.db, year)


def inspect(db, person, page=1):
    """Inspect.

    Parameters: db, person, page.
    """
    for did, site, entered, planned, exited, ident, prog_g, outcome, status in page_rows(
        db,
        '''SELECT id,settlement,entered_year,planned_exit,exited_year,identity_score,
                  progress_gained,outcome,status
           FROM deep_seclusions WHERE person=? ORDER BY id DESC''',
        (person,),
        page,
    ):
        tail = f'exited {exited} ({outcome})' if exited is not None else f'planned {planned}'
        print(
            f'#{did} site #{site} [{status}] | entered {entered}, {tail} '
            f'| identity {ident}% | progress +{prog_g}'
        )
