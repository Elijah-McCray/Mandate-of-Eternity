"""Maintained crossing bridges, toll receipts, flood wear, and closure safety.

Implements Sections 026, 052, and 076 of the Mandate of Eternity specification:
- Models physical river and gorge `crossing_bridges` owned by settlements
  with finite structural condition (`0..100`) and toll fees.
- Applies weather wear from `climate_year_states`, collects tolls into
  `settlement_economy.treasury`, and closes unsafe spans automatically.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE crossing_bridges(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    bridge_kind TEXT NOT NULL CHECK(bridge_kind IN ('stone_arch','timber_span','chain_gorge','ferry_cable')),
    toll_fee INTEGER NOT NULL CHECK(toll_fee>=1),
    condition_pct INTEGER NOT NULL CHECK(condition_pct BETWEEN 0 AND 100),
    tolls_collected_total INTEGER NOT NULL DEFAULT 0 CHECK(tolls_collected_total>=0),
    status TEXT NOT NULL CHECK(status IN ('open','restricted','closed')),
    updated_year INTEGER NOT NULL
);
CREATE INDEX cb_by_site_status ON crossing_bridges(settlement,status);
"""

KINDS = ('stone_arch', 'timber_span', 'chain_gorge', 'ferry_cable')


@dataclass(frozen=True)
class BridgeState:
    """Compact summary of a crossing bridge's condition and status."""
    condition_pct: int
    status: str


def _status_for(cond):
    if cond < 25:
        return 'closed'
    if cond < 55:
        return 'restricted'
    return 'open'


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _step_bridges(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id LIMIT 12').fetchall()
    for (site_id,) in sites:
        cnt = db.execute(
            'SELECT count(*) FROM crossing_bridges WHERE settlement=?', (site_id,)
        ).fetchone()[0]
        if cnt < 1:
            rng = rng_for(seed, 'bridge-seed', site_id)
            kind = KINDS[rng.randrange(len(KINDS))]
            fee = 1 + rng.randrange(2)
            db.execute(
                '''INSERT INTO crossing_bridges
                   (settlement,bridge_kind,toll_fee,condition_pct,tolls_collected_total,status,updated_year)
                   VALUES(?,?,?,92,0,'open',?)''',
                (site_id, kind, fee, year),
            )
    has_se = _has_table(db, 'settlement_economy')
    has_clim = _has_table(db, 'climate_year_states')
    rows = db.execute(
        'SELECT id,settlement,toll_fee,condition_pct,tolls_collected_total,status FROM crossing_bridges ORDER BY id LIMIT 24'
    ).fetchall()
    for bid, site_id, fee, cond, total, status in rows:
        wear = 3
        if has_clim:
            crow = db.execute(
                '''SELECT regime FROM climate_year_states
                   WHERE settlement=? AND year=? AND regime='monsoon' ''',
                (site_id, year),
            ).fetchone()
            if crow:
                wear = 12
        rng = rng_for(seed, 'bridge-step', bid, year)
        tolls = 0
        if status == 'open':
            tolls = fee * (2 + rng.randrange(4))
            if has_se and tolls > 0:
                db.execute(
                    'UPDATE settlement_economy SET treasury=treasury+? WHERE settlement=?',
                    (tolls, site_id),
                )
        repaired = False
        if cond < 60 and has_se:
            repaired = bool(
                db.execute(
                    'UPDATE settlement_economy SET treasury=treasury-2 WHERE settlement=? AND treasury>=6',
                    (site_id,),
                ).rowcount
            )
        after = max(0, min(100, cond - wear + (20 if repaired else 0)))
        db.execute(
            '''UPDATE crossing_bridges
               SET condition_pct=?,tolls_collected_total=?,status=?,updated_year=? WHERE id=?''',
            (after, total + tolls, _status_for(after), year, bid),
        )


def step(world, year):
    if not rules.get(world.db, 'bridge-tolls-enabled'):
        return
    _step_bridges(world.db, year, world.seed)


def inspect(db, page=1):
    """Display maintained crossing bridges, tolls, condition, and status."""
    for bid, site_id, kind, fee, cond, total, status, yr in page_rows(
        db,
        '''SELECT id,settlement,bridge_kind,toll_fee,condition_pct,tolls_collected_total,status,updated_year
           FROM crossing_bridges ORDER BY status='closed' DESC,id''',
        (),
        page,
    ):
        print(
            f'Bridge #{bid} | site #{site_id} ({kind}) | fee {fee} tot {total} | '
            f'cond {cond}% | {status} (yr {yr})'
        )
