"""Lingering residual wills, inheritance markers and quiet dispersal.

Implements Sections 019, 088 and 092 of the Mandate of Eternity specification:
- Residual wills left by deceased high-realm cultivators at their home settlement
- Gradual cohesion decay and resonance checks with compatible living heirs
- Bounded Dao/practice insight transmission without resurrecting the deceased
- Permanent dispersal records preserving historical continuity
- Paginated observer inspection for residual wills and encounters
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules
from mandate_sim.world.civilization import record


SCHEMA = """
CREATE TABLE residual_wills(
    id INTEGER PRIMARY KEY,
    origin_person INTEGER NOT NULL UNIQUE REFERENCES people(id),
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    formed_year INTEGER NOT NULL,
    realm_at_death INTEGER NOT NULL CHECK(realm_at_death>=1),
    focus TEXT NOT NULL CHECK(focus IN (
        'cultivation','technique','craft','stewardship','warning'
    )),
    cohesion INTEGER NOT NULL CHECK(cohesion BETWEEN 0 AND 100),
    potency INTEGER NOT NULL CHECK(potency BETWEEN 1 AND 25),
    communions INTEGER NOT NULL DEFAULT 0,
    dispersed_year INTEGER,
    status TEXT NOT NULL CHECK(status IN ('lingering','fading','dispersed'))
);
CREATE INDEX residual_wills_by_site ON residual_wills(settlement,status,id DESC);
CREATE TABLE will_communions(
    id INTEGER PRIMARY KEY,
    will INTEGER NOT NULL REFERENCES residual_wills(id),
    person INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    resonance INTEGER NOT NULL CHECK(resonance BETWEEN 0 AND 100),
    insight_gain INTEGER NOT NULL DEFAULT 0,
    note TEXT NOT NULL
);
CREATE INDEX communions_by_will ON will_communions(will,year DESC,id DESC);
"""

FOCUSES = ('cultivation', 'technique', 'craft', 'stewardship', 'warning')


def _table_exists(db, name):
    """Table exists.

    Parameters: db, name.
    """
    return db.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
    ).fetchone() is not None


def form_wills(db, year, seed):
    """Form residual wills from recently deceased high-realm cultivators."""
    rows = db.execute(
        '''SELECT
            id,
            home,
            realm,
            comprehension
        FROM people
           WHERE death=? AND realm>=2 AND home IS NOT NULL
             AND NOT EXISTS (SELECT 1 FROM residual_wills w WHERE w.origin_person=people.id)
           ORDER BY realm DESC,id LIMIT 10''',
        (year,),
    ).fetchall()
    formed = 0
    for pid, site, realm, comp in rows:
        rng = rng_for(seed, 'residual-will', pid, year)
        if rng.randrange(100) >= 30 + realm * 10:
            continue
        focus = FOCUSES[rng.randrange(len(FOCUSES))]
        potency = max(2, min(25, realm * 4 + comp // 15))
        wid = db.execute(
            '''INSERT INTO residual_wills
            (origin_person,settlement,formed_year,realm_at_death,focus,cohesion,potency,status)
            VALUES(?,?,?,?,?,80,?,'lingering')''',
            (pid, site, year, realm, focus, potency),
        ).lastrowid
        detail = f'Residual will #{wid} ({focus}) lingered from person #{pid} at settlement #{site}'
        ev = record(db, year, 'residual_will_formed', pid, detail)
        if _table_exists(db, 'news_notices'):
            from mandate_sim.society import news
            news.add_notice(db, year, site, 'discovery', detail, event=ev, lifetime=7)
        formed += 1
    return formed


def commune_and_decay(db, year, seed):
    """Allow compatible living cultivators to commune with lingering wills as cohesion decays."""
    wills = db.execute(
        '''SELECT
            id,
            origin_person,
            settlement,
            realm_at_death,
            focus,
            cohesion,
            potency,
            communions
        FROM residual_wills WHERE status IN ('lingering','fading') ORDER BY id'''
    ).fetchall()
    for wid, origin_p, site, realm_d, focus, coh, pot, comms in wills:
        if coh <= 5:
            db.execute(
                "UPDATE residual_wills SET cohesion=0,dispersed_year=?,status='dispersed' WHERE id=?",
                (year, wid),
            )
            record(db, year, 'residual_will_dispersed', origin_p,
                   f'Residual will #{wid} quietly dispersed at settlement #{site}')
            continue
        rng = rng_for(seed, 'will-step', wid, year)
        visitor = db.execute(
            '''SELECT
                id,
                realm,
                comprehension
            FROM people
               WHERE home=? AND death IS NULL AND realm>=1 AND id<>?
               ORDER BY comprehension DESC,id LIMIT 1''',
            (site, origin_p),
        ).fetchone()
        coh_loss = 3 + rng.randrange(4)
        if visitor and rng.randrange(100) < 35:
            vid, v_realm, v_comp = visitor
            res = max(10, min(100, 25 + v_comp // 2 + v_realm * 8 + rng.randrange(-10, 12)))
            gain = max(1, (pot * res) // 120) if res >= 45 else 0
            note = f'Resonated with {focus} memory ({res}%)' if gain else f'Faint {focus} impression'
            db.execute(
                '''INSERT INTO will_communions(will,person,year,resonance,insight_gain,note)
                   VALUES(?,?,?,?,?,?)''',
                (wid, vid, year, res, gain, note),
            )
            if gain and v_realm < 10:
                db.execute('UPDATE people SET progress=progress+? WHERE id=? AND realm<10', (gain, vid))
            coh_loss += 6
            comms += 1
        new_coh = max(0, coh - coh_loss)
        new_status = 'dispersed' if new_coh == 0 else ('fading' if new_coh < 35 else 'lingering')
        db.execute(
            '''UPDATE residual_wills SET cohesion=?,communions=?,status=?,
               dispersed_year=CASE WHEN ?='dispersed' THEN ? ELSE dispersed_year END
               WHERE id=?''',
            (new_coh, comms, new_status, new_status, year, wid),
        )


def step(world, year):
    """Step.

    Parameters: world, year.
    """
    if not rules.get(world.db, 'residual-wills-enabled'):
        return
    seed = int(world.meta('seed'))
    form_wills(world.db, year, seed)
    commune_and_decay(world.db, year, seed)


def inspect(db, site, page=1):
    """Inspect.

    Parameters: db, site, page.
    """
    for wid, origin, realm_d, focus, coh, pot, comms, status, formed in page_rows(
        db,
        '''SELECT id,origin_person,realm_at_death,focus,cohesion,potency,communions,status,formed_year
           FROM residual_wills WHERE settlement=? ORDER BY formed_year DESC,id DESC''',
        (site,),
        page,
    ):
        print(
            f'#{wid} from #{origin} (R{realm_d}) [{status}] | {focus} '
            f'| cohesion {coh}% | potency {pot} | {comms} communions | yr {formed}'
        )
