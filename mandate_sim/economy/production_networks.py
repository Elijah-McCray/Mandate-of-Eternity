"""Multi-tier supply-chain production networks, component deliveries, and bottleneck logs.

Implements Sections 058, 094, and 107 of the Mandate of Eternity specification:
- Models recurring upstream-to-downstream `supply_chain_contracts` between
  settlements (`ore->ingot`, `spirit_herb->extract`, `talisman_paper->blank_scroll`,
  `timber->frame`).
- Records explicit annual deliveries vs shortages (`supply_chain_deliveries`)
  and feeds `failure_propagation.py` (`'SUPPLY_CHAIN_BOTTLENECK'`) when upstream
  partners miss quotas.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE supply_chain_contracts(
    id INTEGER PRIMARY KEY,
    supplier_site INTEGER NOT NULL REFERENCES settlements(id),
    buyer_site INTEGER NOT NULL REFERENCES settlements(id),
    component_kind TEXT NOT NULL CHECK(component_kind IN ('refined_ingot','herb_extract','blank_scroll','cured_timber')),
    annual_quota INTEGER NOT NULL CHECK(annual_quota>0),
    missed_streak INTEGER NOT NULL DEFAULT 0 CHECK(missed_streak>=0),
    status TEXT NOT NULL CHECK(status IN ('active','bottlenecked','severed')),
    CHECK(supplier_site<>buyer_site)
);
CREATE TABLE supply_chain_deliveries(
    id INTEGER PRIMARY KEY,
    contract INTEGER NOT NULL REFERENCES supply_chain_contracts(id),
    year INTEGER NOT NULL,
    qty_promised INTEGER NOT NULL CHECK(qty_promised>0),
    qty_delivered INTEGER NOT NULL CHECK(qty_delivered>=0 AND qty_delivered<=qty_promised),
    outcome TEXT NOT NULL CHECK(outcome IN ('full','partial','shortage'))
);
CREATE INDEX scc_by_status ON supply_chain_contracts(status,supplier_site,buyer_site);
CREATE INDEX scd_by_contract ON supply_chain_deliveries(contract,year DESC,id DESC);
"""

COMPONENTS = ('refined_ingot', 'herb_extract', 'blank_scroll', 'cured_timber')


@dataclass(frozen=True)
class DeliverySummary:
    """Compact outcome summary for one annual supply-network pass."""
    full: int
    partial: int
    shortage: int


def _seed_contracts(db, year, seed):
    existing = db.execute('SELECT count(*) FROM supply_chain_contracts').fetchone()[0]
    if existing >= 4:
        return
    sites = [r[0] for r in db.execute('SELECT id FROM settlements ORDER BY id LIMIT 8').fetchall()]
    if len(sites) < 2:
        return
    for i in range(len(sites) - 1):
        a, b = sites[i], sites[i + 1]
        if db.execute(
            'SELECT 1 FROM supply_chain_contracts WHERE supplier_site=? AND buyer_site=? LIMIT 1',
            (a, b),
        ).fetchone():
            continue
        rng = rng_for(seed, 'sc-seed', a, b, year)
        comp = COMPONENTS[rng.randrange(len(COMPONENTS))]
        quota = 4 + rng.randrange(7)
        db.execute(
            '''INSERT INTO supply_chain_contracts
               (supplier_site,buyer_site,component_kind,annual_quota,missed_streak,status)
               VALUES(?,?,?,?,0,'active')''',
            (a, b, comp, quota),
        )
        if db.execute('SELECT count(*) FROM supply_chain_contracts').fetchone()[0] >= 4:
            break


def _step_deliveries(db, year, seed):
    rows = db.execute(
        '''SELECT id,supplier_site,annual_quota,missed_streak,status
           FROM supply_chain_contracts WHERE status<>'severed' ORDER BY id LIMIT 24'''
    ).fetchall()
    full_cnt = 0
    part_cnt = 0
    short_cnt = 0
    for cid, supp, quota, streak, status in rows:
        rng = rng_for(seed, 'sc-deliver', cid, year)
        roll = rng.randrange(100)
        if roll < 62:
            delivered = quota
            outcome = 'full'
            new_streak = 0
            new_status = 'active'
            full_cnt += 1
        elif roll < 88:
            delivered = max(1, quota // 2)
            outcome = 'partial'
            new_streak = streak + 1
            new_status = 'bottlenecked' if new_streak >= 2 else 'active'
            part_cnt += 1
        else:
            delivered = 0
            outcome = 'shortage'
            new_streak = streak + 1
            new_status = 'severed' if new_streak >= 4 else 'bottlenecked'
            short_cnt += 1
        db.execute(
            'UPDATE supply_chain_contracts SET missed_streak=?,status=? WHERE id=?',
            (new_streak, new_status, cid),
        )
        db.execute(
            '''INSERT INTO supply_chain_deliveries(contract,year,qty_promised,qty_delivered,outcome)
               VALUES(?,?,?,?,?)''',
            (cid, year, quota, delivered, outcome),
        )
    return DeliverySummary(full_cnt, part_cnt, short_cnt)


def step(world, year):
    if not rules.get(world.db, 'production-networks-enabled'):
        return
    _seed_contracts(world.db, year, world.seed)
    _step_deliveries(world.db, year, world.seed)


def inspect(db, page=1):
    """Display active, bottlenecked, and severed supply-chain contracts."""
    for cid, supp, buyer, comp, quota, streak, status in page_rows(
        db,
        '''SELECT id,supplier_site,buyer_site,component_kind,annual_quota,missed_streak,status
           FROM supply_chain_contracts ORDER BY status='bottlenecked' DESC,id''',
        (),
        page,
    ):
        print(
            f'SupplyLink #{cid} | #{supp}->#{buyer} | {comp} (quota {quota}/yr) | '
            f'missed {streak} | {status}'
        )
