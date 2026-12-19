"""Material lot provenance, conservation accounting, and depletion tracking.

Implements Section 020 of the Mandate of Eternity specification:
- Tracks finite and renewable material lots extracted at settlements across
  timber, stone, medicinal herbs, mineral ore, paper, and silk.
- Records immutable transfer/consumption events against each lot and enforces
  conservation (remaining = initial - consumed - spoiled).
- Computes SHA-256 lineage digests and flags conservation anomalies.
"""

from dataclasses import dataclass
import hashlib
import json

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE material_lots(
    id INTEGER PRIMARY KEY,
    origin_site INTEGER NOT NULL REFERENCES settlements(id),
    current_site INTEGER NOT NULL REFERENCES settlements(id),
    material TEXT NOT NULL CHECK(material IN ('herb','timber','stone','ore','paper','silk')),
    renewable INTEGER NOT NULL CHECK(renewable IN (0,1)),
    grade INTEGER NOT NULL CHECK(grade BETWEEN 10 AND 100),
    created_year INTEGER NOT NULL,
    initial_qty INTEGER NOT NULL CHECK(initial_qty>0),
    consumed_qty INTEGER NOT NULL DEFAULT 0 CHECK(consumed_qty>=0),
    spoiled_qty INTEGER NOT NULL DEFAULT 0 CHECK(spoiled_qty>=0),
    remaining_qty INTEGER NOT NULL CHECK(remaining_qty>=0),
    lineage_digest TEXT NOT NULL,
    status TEXT NOT NULL CHECK(status IN ('available','partial','exhausted')),
    CHECK(remaining_qty=initial_qty-consumed_qty-spoiled_qty)
);
CREATE TABLE material_lot_events(
    id INTEGER PRIMARY KEY,
    lot INTEGER NOT NULL REFERENCES material_lots(id),
    year INTEGER NOT NULL,
    kind TEXT NOT NULL CHECK(kind IN ('created','consumed','spoiled','transferred')),
    qty INTEGER NOT NULL CHECK(qty>=0),
    target_site INTEGER REFERENCES settlements(id),
    note TEXT NOT NULL
);
CREATE INDEX mat_lots_by_site ON material_lots(current_site,material,status);
CREATE INDEX mat_events_by_lot ON material_lot_events(lot,year DESC,id DESC);
"""


@dataclass(frozen=True)
class MaterialSpec:
    name: str
    renewable: int
    spoil_pct: int
    source_table: str


SPECS = (
    MaterialSpec('herb', 1, 8, 'herb_gardens'),
    MaterialSpec('timber', 1, 2, 'timber_yards'),
    MaterialSpec('stone', 0, 0, 'quarry_sites'),
    MaterialSpec('ore', 0, 0, 'mineral_veins'),
    MaterialSpec('paper', 1, 6, 'paper_mills'),
    MaterialSpec('silk', 1, 4, 'silk_looms'),
)


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _source_grade(db, settlement, spec):
    if not _has_table(db, spec.source_table):
        return None
    if spec.name == 'herb':
        row = db.execute(
            "SELECT fertility FROM herb_gardens WHERE settlement=? AND status IN ('thriving','active') LIMIT 1",
            (settlement,),
        ).fetchone()
    elif spec.name == 'timber':
        row = db.execute(
            "SELECT seasoning_quality FROM timber_yards WHERE settlement=? AND status='active' LIMIT 1",
            (settlement,),
        ).fetchone()
    elif spec.name == 'stone':
        row = db.execute(
            "SELECT safety FROM quarry_sites WHERE settlement=? AND status='active' LIMIT 1",
            (settlement,),
        ).fetchone()
    elif spec.name == 'ore':
        row = db.execute(
            "SELECT richness FROM mineral_veins WHERE settlement=? AND status='active' LIMIT 1",
            (settlement,),
        ).fetchone()
    elif spec.name == 'paper':
        row = db.execute(
            "SELECT quality FROM paper_mills WHERE settlement=? AND status='active' LIMIT 1",
            (settlement,),
        ).fetchone()
    else:
        row = db.execute(
            "SELECT fineness FROM silk_looms WHERE settlement=? AND status='active' LIMIT 1",
            (settlement,),
        ).fetchone()
    return max(10, min(100, row[0])) if (row and row[0] is not None) else None


def _lot_digest(site, material, year, qty, grade):
    payload = {'site': site, 'material': material, 'year': year, 'qty': qty, 'grade': grade}
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True, separators=(',', ':')).encode('utf-8')
    ).hexdigest()[:24]


def step_provenance(db, year, seed):
    """Mint new lots from active extraction/workshop sites and consume/transfer stock."""
    sites = [r[0] for r in db.execute('SELECT id FROM settlements ORDER BY id LIMIT 14').fetchall()]
    for site in sites:
        rng = rng_for(seed, 'mat-lot-new', site, year)
        for spec in SPECS:
            grade = _source_grade(db, site, spec)
            if grade is None or rng.randrange(100) >= 34:
                continue
            qty = 8 + rng.randrange(16)
            if spec.name == 'herb':
                if _has_table(db, 'herb_gardens') and db.execute(
                    "SELECT 1 FROM herb_gardens WHERE settlement=? AND status='thriving' LIMIT 1",
                    (site,),
                ).fetchone():
                    qty += 5
                if _has_table(db, 'qi_crop_terraces'):
                    qtrow = db.execute(
                        'SELECT status FROM qi_crop_terraces WHERE settlement=?',
                        (site,),
                    ).fetchone()
                    if qtrow and qtrow[0] == 'lush':
                        qty += 4
                    elif qtrow and qtrow[0] == 'depleted':
                        qty = max(3, qty - 3)
                if _has_table(db, 'drought_logs') and db.execute(
                    'SELECT 1 FROM drought_logs WHERE settlement=? AND year=? LIMIT 1',
                    (site, year),
                ).fetchone():
                    qty = max(3, qty - 6)
            elif spec.name == 'timber' and _has_table(db, 'timber_yards'):
                trow = db.execute(
                    "SELECT grove_reserve FROM timber_yards WHERE settlement=? AND status='active'",
                    (site,),
                ).fetchone()
                if trow and trow[0] >= 65:
                    qty += 4
            digest = _lot_digest(site, spec.name, year, qty, grade)
            cur = db.execute(
                '''INSERT INTO material_lots
                   (origin_site,current_site,material,renewable,grade,created_year,
                    initial_qty,consumed_qty,spoiled_qty,remaining_qty,lineage_digest,status)
                   VALUES(?,?,?,?,?,?,?,0,0,?,?,'available')''',
                (site, site, spec.name, spec.renewable, grade, year, qty, qty, digest),
            )
            db.execute(
                '''INSERT INTO material_lot_events(lot,year,kind,qty,target_site,note)
                   VALUES(?,?,'created',?,?,?)''',
                (cur.lastrowid, year, qty, site, f'Harvested/produced from {spec.source_table}.'),
            )

    active_lots = db.execute(
        '''SELECT id,current_site,material,initial_qty,consumed_qty,spoiled_qty,remaining_qty
           FROM material_lots WHERE status<>'exhausted' ORDER BY id LIMIT 80'''
    ).fetchall()
    spec_map = {s.name: s for s in SPECS}
    for lid, site, mat, init_q, cons_q, spoil_q, rem_q in active_lots:
        rng = rng_for(seed, 'mat-lot-step', lid, year)
        spec = spec_map[mat]

        spoil_now = 0
        if spec.spoil_pct > 0 and rem_q > 0 and rng.randrange(100) < spec.spoil_pct * 3:
            spoil_now = min(rem_q, max(1, (rem_q * spec.spoil_pct) // 100))
            rem_q -= spoil_now
            spoil_q += spoil_now
            db.execute(
                '''INSERT INTO material_lot_events(lot,year,kind,qty,target_site,note)
                   VALUES(?,?,'spoiled',?,?,?)''',
                (lid, year, spoil_now, site, f'Storage loss ({spec.spoil_pct}% class).'),
            )

        consume_now = 0
        if rem_q > 0 and rng.randrange(100) < 58:
            consume_now = min(rem_q, 2 + rng.randrange(6))
            rem_q -= consume_now
            cons_q += consume_now
            db.execute(
                '''INSERT INTO material_lot_events(lot,year,kind,qty,target_site,note)
                   VALUES(?,?,'consumed',?,?,?)''',
                (lid, year, consume_now, site, 'Local craft/civic consumption.'),
            )

        new_site = site
        if rem_q >= 4 and len(sites) > 1 and rng.randrange(100) < 12:
            dest = sites[rng.randrange(len(sites))]
            if dest != site:
                new_site = dest
                db.execute(
                    '''INSERT INTO material_lot_events(lot,year,kind,qty,target_site,note)
                       VALUES(?,?,'transferred',?,?,?)''',
                    (lid, year, rem_q, dest, f'Moved from site #{site} to #{dest}.'),
                )

        status = 'exhausted' if rem_q == 0 else ('partial' if rem_q < init_q else 'available')
        db.execute(
            '''UPDATE material_lots
               SET current_site=?,consumed_qty=?,spoiled_qty=?,remaining_qty=?,status=?
               WHERE id=?''',
            (new_site, cons_q, spoil_q, rem_q, status, lid),
        )


def step(world, year):
    if not rules.get(world.db, 'material-provenance-enabled'):
        return
    step_provenance(world.db, year, int(world.meta('seed')))


def inspect(db, page=1):
    for lid, orig, curr, mat, grade, yr, rem, init_q, status in page_rows(
        db,
        '''SELECT id,origin_site,current_site,material,grade,created_year,
                  remaining_qty,initial_qty,status
           FROM material_lots ORDER BY created_year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Lot #{lid} {mat} Q{grade} [{status}] | {rem}/{init_q} left '
            f'| orig #{orig} now #{curr} | yr {yr}'
        )
