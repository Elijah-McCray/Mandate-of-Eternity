"""Finite non-renewable mineral and spirit-ore deposits with extraction depletion logs.

Implements Sections 020, 023, and 090 of the Mandate of Eternity specification:
- Models non-renewable `ore_deposits` with strict finite reserves
  (`remaining_units<=initial_units`) and zero artificial regeneration.
- Logs annual extraction (`ore_extraction_logs`) and transitions mined-out
  deposits permanently to `exhausted`.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE ore_deposits(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    mineral_kind TEXT NOT NULL CHECK(mineral_kind IN ('iron_ore','jade_vein','spirit_quartz','copper_lode','obsidian')),
    initial_units INTEGER NOT NULL CHECK(initial_units>0),
    remaining_units INTEGER NOT NULL CHECK(remaining_units>=0 AND remaining_units<=initial_units),
    status TEXT NOT NULL CHECK(status IN ('rich','low','exhausted')),
    discovered_year INTEGER NOT NULL
);
CREATE TABLE ore_extraction_logs(
    id INTEGER PRIMARY KEY,
    deposit INTEGER NOT NULL REFERENCES ore_deposits(id),
    year INTEGER NOT NULL,
    extracted_units INTEGER NOT NULL CHECK(extracted_units>=0),
    remaining_after INTEGER NOT NULL CHECK(remaining_after>=0)
);
CREATE INDEX od_by_site_status ON ore_deposits(settlement,status);
CREATE INDEX oel_by_deposit_yr ON ore_extraction_logs(deposit,year DESC,id DESC);
"""

MINERALS = ('iron_ore', 'jade_vein', 'spirit_quartz', 'copper_lode', 'obsidian')


@dataclass(frozen=True)
class ExtractionResult:
    """Compact outcome of mining a finite mineral deposit."""
    extracted: int
    remaining: int
    status: str


def _status_for(rem, init_u):
    if rem <= 0:
        return 'exhausted'
    if rem <= init_u // 4:
        return 'low'
    return 'rich'


def _step_deposits(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id LIMIT 10').fetchall()
    for (site_id,) in sites:
        cnt = db.execute(
            'SELECT count(*) FROM ore_deposits WHERE settlement=?', (site_id,)
        ).fetchone()[0]
        if cnt < 2:
            rng = rng_for(seed, 'ore-seed', site_id, year)
            mineral = MINERALS[rng.randrange(len(MINERALS))]
            init_u = 80 + rng.randrange(121)
            db.execute(
                '''INSERT INTO ore_deposits
                   (settlement,mineral_kind,initial_units,remaining_units,status,discovered_year)
                   VALUES(?,?,?,?,'rich',?)''',
                (site_id, mineral, init_u, init_u, year),
            )
    rows = db.execute(
        "SELECT id,initial_units,remaining_units FROM ore_deposits WHERE status<>'exhausted' ORDER BY id LIMIT 32"
    ).fetchall()
    for did, init_u, rem in rows:
        rng = rng_for(seed, 'ore-mine', did, year)
        want = 4 + rng.randrange(9)
        ext = min(rem, want)
        after = rem - ext
        st = _status_for(after, init_u)
        db.execute(
            'UPDATE ore_deposits SET remaining_units=?,status=? WHERE id=?',
            (after, st, did),
        )
        db.execute(
            '''INSERT INTO ore_extraction_logs(deposit,year,extracted_units,remaining_after)
               VALUES(?,?,?,?)''',
            (did, year, ext, after),
        )


def step(world, year):
    if not rules.get(world.db, 'mineral-quarries-enabled'):
        return
    _step_deposits(world.db, year, world.seed)


def inspect(db, page=1):
    """Display finite mineral and spirit-ore deposits and depletion status."""
    for did, site_id, mineral, rem, init_u, status, dy in page_rows(
        db,
        '''SELECT id,settlement,mineral_kind,remaining_units,initial_units,status,discovered_year
           FROM ore_deposits ORDER BY status='exhausted' DESC,id''',
        (),
        page,
    ):
        print(
            f'Deposit #{did} | site #{site_id} | {mineral:13s} | '
            f'{rem}/{init_u} (disc yr {dy}) | {status}'
        )
