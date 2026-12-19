"""Religious movements, doctrines, adherents, schisms, and faith-law gating.

Implements Sections 028, 059, and 078 of the Mandate of Eternity specification:
- Records explicit `religious_movements` with founders, core doctrine, home
  region, adherent counts, and schism history (`religious_schisms`).
- Keeps belief purely social/cultural unless `faith-law-enabled` is explicitly
  turned on (default `0`), preventing silent supernatural power creep.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE religious_movements(
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    founder INTEGER NOT NULL REFERENCES people(id),
    origin_site INTEGER NOT NULL REFERENCES settlements(id),
    founded_year INTEGER NOT NULL,
    doctrine TEXT NOT NULL CHECK(doctrine IN ('ancestral','ascetic','harmony','mandate','mercy')),
    adherents INTEGER NOT NULL DEFAULT 1 CHECK(adherents>=0),
    faith_power INTEGER NOT NULL DEFAULT 0 CHECK(faith_power>=0),
    status TEXT NOT NULL CHECK(status IN ('active','fragmented','dormant'))
);
CREATE TABLE religious_schisms(
    id INTEGER PRIMARY KEY,
    parent_movement INTEGER NOT NULL REFERENCES religious_movements(id),
    year INTEGER NOT NULL,
    dispute_topic TEXT NOT NULL,
    departed_adherents INTEGER NOT NULL CHECK(departed_adherents>=0)
);
CREATE INDEX rm_by_status ON religious_movements(status,adherents DESC);
CREATE INDEX rs_by_parent ON religious_schisms(parent_movement,year DESC);
"""

DOCTRINES = ('ancestral', 'ascetic', 'harmony', 'mandate', 'mercy')
TITLES = ('Lantern Path', 'Jade Hearth', 'Still Water Order', 'Dawn Bell Sect', 'Iron Vow Faith', 'Cloud Ancestor Way')
DISPUTES = ('ritual calendar', 'scripture translation', 'offerings rule', 'succession lineage')


@dataclass(frozen=True)
class FaithState:
    """Compact summary separating social adherence from optional supernatural faith."""
    adherents: int
    faith_power: int


def _seed_movements(db, year, seed):
    existing = db.execute('SELECT count(*) FROM religious_movements').fetchone()[0]
    if existing >= 4:
        return
    founder = db.execute(
        '''SELECT id,home FROM people WHERE death IS NULL AND (?-birth)>=25
           ORDER BY realm DESC,id LIMIT 1''',
        (year,),
    ).fetchone()
    if not founder:
        return
    rng = rng_for(seed, 'religion-found', founder[0], year)
    if existing > 0 and rng.randrange(100) >= 18:
        return
    name = f'{TITLES[rng.randrange(len(TITLES))]} ({year})'
    doctrine = DOCTRINES[rng.randrange(len(DOCTRINES))]
    db.execute(
        '''INSERT OR IGNORE INTO religious_movements
           (name,founder,origin_site,founded_year,doctrine,adherents,faith_power,status)
           VALUES(?,?,?,?,?,12,0,'active')''',
        (name, founder[0], founder[1], year, doctrine),
    )


def _step_movements(db, year, seed):
    faith_enabled = bool(rules.get(db, 'faith-law-enabled'))
    rows = db.execute(
        '''SELECT id,adherents,faith_power,status FROM religious_movements
           WHERE status IN ('active','fragmented') ORDER BY id LIMIT 16'''
    ).fetchall()
    for mid, adherents, faith_p, status in rows:
        rng = rng_for(seed, 'religion-step', mid, year)
        delta = rng.randrange(7) - 2
        new_adh = max(0, adherents + delta)
        # Belief carries zero supernatural power unless faith law is explicitly enabled.
        new_fp = (faith_p + max(0, new_adh // 20)) if faith_enabled else 0
        if new_adh == 0:
            new_status = 'dormant'
        elif new_adh >= 45 and rng.randrange(100) < 6:
            departed = new_adh // 4
            new_adh -= departed
            new_status = 'fragmented'
            topic = DISPUTES[rng.randrange(len(DISPUTES))]
            db.execute(
                '''INSERT INTO religious_schisms(parent_movement,year,dispute_topic,departed_adherents)
                   VALUES(?,?,?,?)''',
                (mid, year, topic, departed),
            )
        else:
            new_status = status
        db.execute(
            '''UPDATE religious_movements
               SET adherents=?,faith_power=?,status=? WHERE id=?''',
            (new_adh, new_fp, new_status, mid),
        )


def step(world, year):
    if not rules.get(world.db, 'religion-doctrines-enabled'):
        return
    _seed_movements(world.db, year, world.seed)
    _step_movements(world.db, year, world.seed)


def inspect(db, page=1):
    """Display religious movements, doctrines, adherents, and faith-law state."""
    for mid, name, site_id, fy, doc, adh, fp, status in page_rows(
        db,
        '''SELECT id,name,origin_site,founded_year,doctrine,adherents,faith_power,status
           FROM religious_movements ORDER BY adherents DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Movement #{mid} | {name} (site #{site_id}, yr {fy}) | '
            f'{doc} | adherents {adh} | faith {fp} | {status}'
        )
