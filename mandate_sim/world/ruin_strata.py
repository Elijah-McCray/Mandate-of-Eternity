"""Multi-layer archaeological ruin strata preserving prior structures without retroactive edits.

Implements Sections 024, 057, and 079 of the Mandate of Eternity specification:
- Records layered `ruin_strata` per `excavation_sites` row with unique
  monotonic `layer_depth` (1 = newest topsoil, higher = older buried eras).
- Preserves prior structure labels and destruction causes cleanly without
  retroactively inserting artificial artifacts into older layers.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE ruin_strata(
    id INTEGER PRIMARY KEY,
    site INTEGER NOT NULL REFERENCES excavation_sites(id),
    layer_depth INTEGER NOT NULL CHECK(layer_depth>=1),
    prior_use TEXT NOT NULL CHECK(prior_use IN ('shrine','granary','scriptorium','watchtower','alchemy_hall','dwelling')),
    destruction_cause TEXT NOT NULL CHECK(destruction_cause IN ('abandonment','flood','fire','earthquake','conflict')),
    logged_year INTEGER NOT NULL,
    excavation_status TEXT NOT NULL CHECK(excavation_status IN ('buried','surveyed','excavated')),
    UNIQUE(site,layer_depth)
);
CREATE INDEX rs_by_site_depth ON ruin_strata(site,layer_depth);
"""

USES = ('shrine', 'granary', 'scriptorium', 'watchtower', 'alchemy_hall', 'dwelling')
CAUSES = ('abandonment', 'flood', 'fire', 'earthquake', 'conflict')


@dataclass(frozen=True)
class StratumInfo:
    """Compact summary of an archaeological stratum."""
    layer_depth: int
    status: str


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _step_strata(db, year, seed):
    if not _has_table(db, 'excavation_sites'):
        return
    sites = db.execute('SELECT id FROM excavation_sites ORDER BY id LIMIT 16').fetchall()
    for (site_id,) in sites:
        cnt = db.execute(
            'SELECT count(*) FROM ruin_strata WHERE site=?', (site_id,)
        ).fetchone()[0]
        if cnt == 0:
            rng = rng_for(seed, 'stratum-init', site_id)
            layers = 2 + rng.randrange(3)
            for depth in range(1, layers + 1):
                use = USES[rng.randrange(len(USES))]
                cause = CAUSES[rng.randrange(len(CAUSES))]
                status = 'surveyed' if depth == 1 else 'buried'
                db.execute(
                    '''INSERT OR IGNORE INTO ruin_strata
                       (site,layer_depth,prior_use,destruction_cause,logged_year,excavation_status)
                       VALUES(?,?,?,?,?,?)''',
                    (site_id, depth, use, cause, year, status),
                )
            continue
        rng = rng_for(seed, 'stratum-dig', site_id, year)
        if rng.randrange(100) < 18:
            nxt = db.execute(
                '''SELECT id,excavation_status FROM ruin_strata
                   WHERE site=? AND excavation_status<>'excavated'
                   ORDER BY layer_depth LIMIT 1''',
                (site_id,),
            ).fetchone()
            if nxt:
                sid, st = nxt
                new_st = 'surveyed' if st == 'buried' else 'excavated'
                db.execute(
                    'UPDATE ruin_strata SET excavation_status=? WHERE id=?',
                    (new_st, sid),
                )


def step(world, year):
    if not rules.get(world.db, 'ruin-strata-enabled'):
        return
    _step_strata(world.db, year, world.seed)


def inspect(db, page=1):
    """Display multi-layer archaeological ruin strata ordered by site and depth."""
    for sid, site_id, depth, use, cause, yr, status in page_rows(
        db,
        '''SELECT id,site,layer_depth,prior_use,destruction_cause,logged_year,excavation_status
           FROM ruin_strata ORDER BY site,layer_depth''',
        (),
        page,
    ):
        print(
            f'Stratum #{sid} | ruin #{site_id} depth {depth} | {use} '
            f'({cause}, yr {yr}) | {status}'
        )
