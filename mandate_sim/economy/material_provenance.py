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


# A single available-stock relation for every material consumer. Physical lots
# remain conserved while an auction, carrier or private owner holds custody.
AVAILABILITY_SCHEMA = """
CREATE VIEW available_material_lots AS
SELECT l.* FROM material_lots l WHERE l.remaining_qty>0 AND l.status<>'exhausted'
  AND NOT EXISTS(SELECT 1 FROM freight_lot_holds f WHERE f.lot=l.id AND f.released_year IS NULL)
  AND NOT EXISTS(SELECT 1 FROM auction_escrow_lots a WHERE a.item_kind='material_lot' AND a.item_ref=l.id AND a.status='open')
  AND NOT EXISTS(SELECT 1 FROM auction_material_custody a WHERE a.material_lot=l.id AND a.released_year IS NULL);
"""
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

STORAGE_DECAY_SCHEMA = """
CREATE TABLE material_storage_decay_periods(
    lot INTEGER NOT NULL REFERENCES material_lots(id), year INTEGER NOT NULL,
    custody_kind TEXT NOT NULL CHECK(custody_kind IN ('available','market','auction','private')),
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    before_qty INTEGER NOT NULL CHECK(before_qty>0), spoiled_qty INTEGER NOT NULL CHECK(spoiled_qty>=0),
    after_qty INTEGER NOT NULL CHECK(after_qty>=0),
    PRIMARY KEY(lot,year), CHECK(before_qty=spoiled_qty+after_qty)
);
CREATE INDEX material_decay_year ON material_storage_decay_periods(year,lot);
"""

SOURCE_OUTPUT_SCHEMA = """
CREATE TABLE material_source_outputs(
    source_table TEXT NOT NULL CHECK(source_table IN ('herb_gardens','timber_yards','quarry_sites','mineral_veins','paper_mills','silk_looms')),
    source_id INTEGER NOT NULL, year INTEGER NOT NULL,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    material TEXT NOT NULL CHECK(material IN ('herb','timber','stone','ore','paper','silk')),
    grade INTEGER NOT NULL CHECK(grade BETWEEN 10 AND 100),
    gross_qty INTEGER NOT NULL CHECK(gross_qty>=0),
    lot_qty INTEGER NOT NULL CHECK(lot_qty>=0),
    aggregate_qty INTEGER NOT NULL CHECK(aggregate_qty>=0),
    other_qty INTEGER NOT NULL CHECK(other_qty>=0),
    lot INTEGER UNIQUE REFERENCES material_lots(id),
    detail TEXT NOT NULL,
    PRIMARY KEY(source_table,source_id,year),
    CHECK(gross_qty=lot_qty+aggregate_qty+other_qty),
    CHECK((lot IS NULL AND lot_qty=0) OR (lot IS NOT NULL AND lot_qty>0))
);
CREATE INDEX material_output_by_site ON material_source_outputs(settlement,year,material);
"""

FLOW_INDEX_SCHEMA = """
CREATE INDEX material_event_period ON material_lot_events(year,kind,target_site,lot);
CREATE INDEX market_transaction_period ON market_transactions(year,material,clearing);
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


def _lot_digest(site, material, year, qty, grade, source=None):
    payload = {'site': site, 'material': material, 'year': year, 'qty': qty, 'grade': grade, 'source': source}
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True, separators=(',', ':')).encode('utf-8')
    ).hexdigest()[:24]


def output_recorded(db, source_table, source_id, year):
    return db.execute('SELECT 1 FROM material_source_outputs WHERE source_table=? AND source_id=? AND year=?',
                      (source_table,source_id,year)).fetchone() is not None


def record_output(db, source_table, source_id, site, year, material, grade, gross_qty,
                  *, aggregate_qty=0, other_qty=0, detail=''):
    """Allocate actual producer output once, within the producer's transaction.

    Aggregate ore credited to settlement_economy is not also issued as a lot.
    Specialty goods outside the six-material lot catalog remain explicitly
    unallocated to physical lots. Older lots retain their original provenance.
    """
    if not 0<=aggregate_qty+other_qty<=gross_qty or min(aggregate_qty,other_qty)<0:
        raise ValueError('Invalid material output allocation')
    if source_table not in {s.source_table for s in SPECS}:
        raise ValueError('Unknown material producer')
    if not db.execute(f'SELECT 1 FROM {source_table} WHERE id=? AND settlement=?',(source_id,site)).fetchone():
        raise ValueError('Material output has no matching producer at its settlement')
    spec=next(s for s in SPECS if s.name==material)
    grade=max(10,min(100,grade))
    detail=str(detail)
    lot_qty=gross_qty-aggregate_qty-other_qty
    if not rules.get(db,'material-provenance-enabled'):
        other_qty+=lot_qty
        lot_qty=0
    prior=db.execute('''SELECT settlement,material,grade,gross_qty,lot_qty,aggregate_qty,other_qty,lot,detail
        FROM material_source_outputs WHERE source_table=? AND source_id=? AND year=?''',
        (source_table,source_id,year)).fetchone()
    if prior:
        if prior[:7]!=(site,material,grade,gross_qty,lot_qty,aggregate_qty,other_qty) or prior[8]!=detail:
            raise ValueError('Material source output already recorded with different quantities')
        return prior[7]
    lot=None
    db.execute('SAVEPOINT material_output_allocation')
    try:
        if lot_qty:
            digest=_lot_digest(site,material,year,lot_qty,grade,(source_table,source_id))
            lot=db.execute('''INSERT INTO material_lots(origin_site,current_site,material,renewable,grade,created_year,
                initial_qty,remaining_qty,lineage_digest,status) VALUES(?,?,?,?,?,?,?,?,?,'available')''',
                (site,site,material,spec.renewable,grade,year,lot_qty,lot_qty,digest)).lastrowid
            db.execute('''INSERT INTO material_lot_events(lot,year,kind,qty,target_site,note)
                VALUES(?,?,'created',?,?,?)''',(lot,year,lot_qty,site,f'Actual output of {source_table} #{source_id}: {detail}'))
        db.execute('''INSERT INTO material_source_outputs(source_table,source_id,year,settlement,material,grade,
            gross_qty,lot_qty,aggregate_qty,other_qty,lot,detail) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)''',
            (source_table,source_id,year,site,material,grade,gross_qty,lot_qty,aggregate_qty,other_qty,lot,detail))
    except BaseException:
        db.execute('ROLLBACK TO material_output_allocation')
        raise
    finally:
        db.execute('RELEASE material_output_allocation')
    return lot


def settle_storage_decay(db,year,seed):
    """Age actual stored perishable stock regardless of who holds its title.

    Freight remains under the carrier's own loss accounting. A sell order
    cannot promise the original quantity after spoilage; affected orders
    expire explicitly, and auction listings are validated against their
    recorded quantity before the buyer's escrow is released.
    """
    from mandate_sim.economy import market_clearing
    specs={spec.name:spec for spec in SPECS if spec.spoil_pct>0}
    rows=db.execute('''SELECT l.id,l.current_site,l.material,l.remaining_qty,m.order_id,
            CASE WHEN m.order_id IS NOT NULL THEN 'market'
                 WHEN EXISTS(SELECT 1 FROM auction_escrow_lots a WHERE a.item_kind='material_lot' AND a.item_ref=l.id AND a.status='open') THEN 'auction'
                 WHEN EXISTS(SELECT 1 FROM auction_material_custody c WHERE c.material_lot=l.id AND c.released_year IS NULL) THEN 'private'
                 ELSE 'available' END
        FROM material_lots l LEFT JOIN market_sell_lots m ON m.lot=l.id AND m.released_year IS NULL
        WHERE l.created_year<? AND l.remaining_qty>0 AND l.material IN ('herb','timber','paper','silk')
          AND NOT EXISTS(SELECT 1 FROM freight_lot_holds f WHERE f.lot=l.id AND f.released_year IS NULL)
          AND NOT EXISTS(SELECT 1 FROM material_storage_decay_periods d WHERE d.lot=l.id AND d.year=?)
        ORDER BY l.id''',(year,year)).fetchall()
    damaged_orders=set()
    for lot,site,material,qty,order,custody in rows:
        spec=specs[material]
        rng=rng_for(seed,'material-storage-decay',lot,year)
        loss=min(qty,max(1,qty*spec.spoil_pct//100)) if rng.randrange(100)<spec.spoil_pct*3 else 0
        if loss:
            if not db.execute('''UPDATE material_lots SET spoiled_qty=spoiled_qty+?,remaining_qty=remaining_qty-?,
                status=CASE WHEN remaining_qty=? THEN 'exhausted' ELSE 'partial' END WHERE id=? AND remaining_qty=?''',
                (loss,loss,loss,lot,qty)).rowcount:
                raise ValueError('Storage decay encountered a changed lot')
            db.execute("INSERT INTO material_lot_events(lot,year,kind,qty,target_site,note) VALUES(?,?,'spoiled',?,?,?)",
                       (lot,year,loss,site,f'Annual storage loss in {custody} custody.'))
            if order is not None:
                damaged_orders.add(order)
        db.execute('INSERT INTO material_storage_decay_periods VALUES(?,?,?,?,?,?,?)',
                   (lot,year,custody,site,qty,loss,qty-loss))
    for order in sorted(damaged_orders):
        row=db.execute("SELECT settlement FROM market_orders WHERE id=? AND status IN ('open','partial')",(order,)).fetchone()
        if row:
            market_clearing.expire_order(db,order,row[0],year,'Held physical lot changed through recorded storage spoilage.')


def step_provenance(db, year, seed):
    """Age storage; producers, actual consumers and markets own all stock flows."""
    settle_storage_decay(db,year,seed)


def step(world, year):
    if not rules.get(world.db, 'material-provenance-enabled'):
        settle_storage_decay(world.db,year,world.seed)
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
