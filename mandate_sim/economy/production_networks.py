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


def _has_table(db, name):
    return db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)).fetchone() is not None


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
-- Component stock is deliberately separate from raw material lots.  A lot is
-- consumed once at conversion; thereafter the resulting component can be
-- buffered, moved, substituted for, or used by a downstream profession.
CREATE TABLE supply_component_stock(
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    component_kind TEXT NOT NULL CHECK(component_kind IN ('refined_ingot','herb_extract','blank_scroll','cured_timber')),
    quantity INTEGER NOT NULL DEFAULT 0 CHECK(quantity>=0),
    quality INTEGER NOT NULL DEFAULT 10 CHECK(quality BETWEEN 1 AND 100),
    produced_qty INTEGER NOT NULL DEFAULT 0 CHECK(produced_qty>=0),
    consumed_qty INTEGER NOT NULL DEFAULT 0 CHECK(consumed_qty>=0),
    PRIMARY KEY(settlement,component_kind),
    CHECK(consumed_qty<=produced_qty)
);
CREATE TABLE supply_component_events(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    component_kind TEXT NOT NULL CHECK(component_kind IN ('refined_ingot','herb_extract','blank_scroll','cured_timber')),
    year INTEGER NOT NULL,
    kind TEXT NOT NULL CHECK(kind IN ('converted','dispatched','received','substituted','used')),
    quantity INTEGER NOT NULL CHECK(quantity>0),
    source_lot INTEGER REFERENCES material_lots(id),
    contract INTEGER REFERENCES supply_chain_contracts(id),
    note TEXT NOT NULL
);
CREATE INDEX scc_by_status ON supply_chain_contracts(status,supplier_site,buyer_site);
CREATE INDEX scd_by_contract ON supply_chain_deliveries(contract,year DESC,id DESC);
CREATE INDEX component_events_by_site ON supply_component_events(settlement,component_kind,year DESC,id DESC);
CREATE TABLE manufacturing_batches(
    id INTEGER PRIMARY KEY, settlement INTEGER NOT NULL REFERENCES settlements(id), year INTEGER NOT NULL,
    component_kind TEXT NOT NULL CHECK(component_kind IN ('refined_ingot','herb_extract','blank_scroll','cured_timber')),
    workers INTEGER NOT NULL CHECK(workers>0), tooling_units INTEGER NOT NULL CHECK(tooling_units>=0),
    capital_spent INTEGER NOT NULL CHECK(capital_spent>=0), input_units INTEGER NOT NULL CHECK(input_units>0),
    finished_units INTEGER NOT NULL CHECK(finished_units>=0), rejected_units INTEGER NOT NULL CHECK(rejected_units>=0),
    demand_signal TEXT NOT NULL CHECK(demand_signal IN ('local','scarce_market','contract')), quality INTEGER NOT NULL CHECK(quality BETWEEN 1 AND 100),
    CHECK(finished_units+rejected_units<=input_units)
);
CREATE TABLE production_traditions(
    settlement INTEGER NOT NULL REFERENCES settlements(id), component_kind TEXT NOT NULL,
    state TEXT NOT NULL CHECK(state IN ('functional','documented_unused','lost')), last_practiced_year INTEGER,
    evidence_note TEXT NOT NULL, PRIMARY KEY(settlement,component_kind)
);
CREATE INDEX manufacturing_batch_history ON manufacturing_batches(settlement,year DESC);
CREATE TABLE supply_chain_adaptations(
    id INTEGER PRIMARY KEY, contract INTEGER NOT NULL REFERENCES supply_chain_contracts(id), year INTEGER NOT NULL,
    kind TEXT NOT NULL CHECK(kind IN ('alternate_supplier','buffer_draw','outsourced_batch')),
    prior_supplier INTEGER REFERENCES settlements(id), replacement_supplier INTEGER REFERENCES settlements(id),
    cost INTEGER NOT NULL CHECK(cost>=0), note TEXT NOT NULL
);
CREATE INDEX supply_adaptation_history ON supply_chain_adaptations(contract,year DESC);
"""

COMPONENTS = ('refined_ingot', 'herb_extract', 'blank_scroll', 'cured_timber')
COMPONENT_INPUTS = {
    'refined_ingot': 'ore', 'herb_extract': 'herb',
    'blank_scroll': 'paper', 'cured_timber': 'timber',
}

# Additive migration for worlds created before component buffers existed.  The
# primary schema above remains the new-world definition; IF NOT EXISTS keeps a
# later feature migration safe on newly created worlds as well.
BUFFER_MIGRATION_SCHEMA = """
CREATE TABLE IF NOT EXISTS supply_component_stock(
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    component_kind TEXT NOT NULL CHECK(component_kind IN ('refined_ingot','herb_extract','blank_scroll','cured_timber')),
    quantity INTEGER NOT NULL DEFAULT 0 CHECK(quantity>=0), quality INTEGER NOT NULL DEFAULT 10 CHECK(quality BETWEEN 1 AND 100),
    produced_qty INTEGER NOT NULL DEFAULT 0 CHECK(produced_qty>=0), consumed_qty INTEGER NOT NULL DEFAULT 0 CHECK(consumed_qty>=0),
    PRIMARY KEY(settlement,component_kind), CHECK(consumed_qty<=produced_qty)
);
CREATE TABLE IF NOT EXISTS supply_component_events(
    id INTEGER PRIMARY KEY, settlement INTEGER NOT NULL REFERENCES settlements(id),
    component_kind TEXT NOT NULL CHECK(component_kind IN ('refined_ingot','herb_extract','blank_scroll','cured_timber')),
    year INTEGER NOT NULL, kind TEXT NOT NULL CHECK(kind IN ('converted','dispatched','received','substituted','used')),
    quantity INTEGER NOT NULL CHECK(quantity>0), source_lot INTEGER REFERENCES material_lots(id),
    contract INTEGER REFERENCES supply_chain_contracts(id), note TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS component_events_by_site ON supply_component_events(settlement,component_kind,year DESC,id DESC);
"""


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


def _change_stock(db, site, component, delta, year, kind, *, lot=None, contract=None, note='', quality=10):
    """Apply a bounded component movement and retain its local custody history."""
    row = db.execute(
        'SELECT quantity,quality,produced_qty,consumed_qty FROM supply_component_stock '
        'WHERE settlement=? AND component_kind=?', (site, component)
    ).fetchone()
    if delta < 0:
        available = row[0] if row else 0
        moved = min(available, -delta)
        if not moved:
            return 0
        db.execute('''UPDATE supply_component_stock SET quantity=quantity-?,consumed_qty=consumed_qty+?
                      WHERE settlement=? AND component_kind=?''', (moved, moved, site, component))
        quantity = moved
    else:
        quantity = delta
        if not quantity:
            return 0
        quality = quality if not row else max(quality, row[1])
        db.execute('''INSERT INTO supply_component_stock
                      (settlement,component_kind,quantity,quality,produced_qty,consumed_qty)
                      VALUES(?,?,?,?,?,0)
                      ON CONFLICT(settlement,component_kind) DO UPDATE SET
                        quantity=quantity+excluded.quantity,
                        quality=max(supply_component_stock.quality,excluded.quality),
                        produced_qty=produced_qty+excluded.produced_qty''',
                   (site, component, quantity, quality, quantity))
    db.execute('''INSERT INTO supply_component_events
                  (settlement,component_kind,year,kind,quantity,source_lot,contract,note)
                  VALUES(?,?,?,?,?,?,?,?)''',
               (site, component, year, kind, quantity, lot, contract, note))
    return quantity


def _convert_local_inputs(db, year):
    """Convert finite local raw lots into components before contracts may draw them.

    Conversion is a real custody boundary: the source lot is debited, and a
    component record carries the usable output.  This prevents a contract from
    meeting its quota through an unbounded annual random roll.
    """
    if not _has_table(db, 'material_lots'):
        return
    rows = db.execute('''SELECT id,current_site,material,grade,remaining_qty
                         FROM available_material_lots WHERE status IN ('available','partial')
                         AND remaining_qty>0 ORDER BY created_year,id LIMIT 96''').fetchall()
    reverse = {raw: component for component, raw in COMPONENT_INPUTS.items()}
    for lot, site, raw, grade, available in rows:
        component = reverse.get(raw)
        if not component:
            continue
        # Keep an inventory buffer; each conversion is deliberately modest.
        buffered = db.execute('''SELECT quantity FROM supply_component_stock
                                 WHERE settlement=? AND component_kind=?''', (site, component)).fetchone()
        if buffered and buffered[0] >= 18:
            continue
        used = min(available, 4)
        if not used:
            continue
        remaining = available - used
        status = 'exhausted' if remaining == 0 else 'partial'
        db.execute('''UPDATE material_lots SET consumed_qty=consumed_qty+?,remaining_qty=?,status=?
                      WHERE id=? AND remaining_qty>=?''', (used, remaining, status, lot, used))
        if not db.execute('SELECT changes()').fetchone()[0]:
            continue
        db.execute('''INSERT INTO material_lot_events(lot,year,kind,qty,target_site,note)
                      VALUES(?,?,'consumed',?,?,?)''',
                   (lot, year, used, site, f'Converted into {component} for production network.'))
        # Processing loss is encoded in the component yield, never silently restored.
        made = max(1, used - (1 if grade < 45 else 0))
        _change_stock(db, site, component, made, year, 'converted', lot=lot, quality=grade,
                      note=f'Converted {used} {raw} lot #{lot}; grade {grade}.')


def _consume_downstream(db, year):
    """Give buffers a bounded, recorded downstream use instead of free stockpiling."""
    consumers = (
        ('refined_ingot', 'kiln_works',
         "SELECT DISTINCT settlement FROM kiln_works WHERE status<>'closed'", (), 'tool and fitting maintenance'),
        ('herb_extract', 'spiritual_cases',
         'SELECT DISTINCT site FROM spiritual_cases WHERE ended IS NULL', (), 'clinical preparation'),
        ('blank_scroll', 'manuscript_editions',
         '''SELECT DISTINCT p.home FROM manuscript_editions e JOIN people p ON p.id=e.author
            WHERE p.home IS NOT NULL AND e.expires>=?''', (year,), 'copying and record issue'),
        ('cured_timber', 'construction_sites',
         '''SELECT DISTINCT p.settlement FROM construction_sites c JOIN civic_projects p ON p.id=c.project
            WHERE c.state='active' ''', (), 'construction fitting'),
    )
    for component, table, query, params, purpose in consumers:
        if not _has_table(db, table):
            continue
        # Only sites with a real local consumer draw stock; no global demand is invented.
        sites = db.execute(query + ' ORDER BY 1 LIMIT 32', params).fetchall()
        for (site,) in sites:
            _change_stock(db, site, component, -1, year, 'used',
                          note=f'Used by local {purpose}.')


def _ensure_manufacturing_schema(db):
    """Add batch and tradition evidence without replacing older supply data."""
    from mandate_sim.runtime.schema_migrations import execute_script
    execute_script(db, '''
    CREATE TABLE IF NOT EXISTS manufacturing_batches(id INTEGER PRIMARY KEY, settlement INTEGER NOT NULL REFERENCES settlements(id), year INTEGER NOT NULL, component_kind TEXT NOT NULL CHECK(component_kind IN ('refined_ingot','herb_extract','blank_scroll','cured_timber')), workers INTEGER NOT NULL CHECK(workers>0), tooling_units INTEGER NOT NULL CHECK(tooling_units>=0), capital_spent INTEGER NOT NULL CHECK(capital_spent>=0), input_units INTEGER NOT NULL CHECK(input_units>0), finished_units INTEGER NOT NULL CHECK(finished_units>=0), rejected_units INTEGER NOT NULL CHECK(rejected_units>=0), demand_signal TEXT NOT NULL CHECK(demand_signal IN ('local','scarce_market','contract')), quality INTEGER NOT NULL CHECK(quality BETWEEN 1 AND 100), CHECK(finished_units+rejected_units<=input_units));
    CREATE TABLE IF NOT EXISTS production_traditions(settlement INTEGER NOT NULL REFERENCES settlements(id), component_kind TEXT NOT NULL, state TEXT NOT NULL CHECK(state IN ('functional','documented_unused','lost')), last_practiced_year INTEGER, evidence_note TEXT NOT NULL, PRIMARY KEY(settlement,component_kind));
    CREATE INDEX IF NOT EXISTS manufacturing_batch_history ON manufacturing_batches(settlement,year DESC);
    CREATE TABLE IF NOT EXISTS supply_chain_adaptations(id INTEGER PRIMARY KEY, contract INTEGER NOT NULL REFERENCES supply_chain_contracts(id), year INTEGER NOT NULL, kind TEXT NOT NULL CHECK(kind IN ('alternate_supplier','buffer_draw','outsourced_batch')), prior_supplier INTEGER REFERENCES settlements(id), replacement_supplier INTEGER REFERENCES settlements(id), cost INTEGER NOT NULL CHECK(cost>=0), note TEXT NOT NULL);
    CREATE INDEX IF NOT EXISTS supply_adaptation_history ON supply_chain_adaptations(contract,year DESC);
    ''')


def _step_manufacturing(db, year, seed):
    """Turn buffered components into bounded batches only where labor, tools,
    capital, and a local demand signal coexist.

    Batch output is evidence, not a free inventory credit.  Inputs are removed
    from the component buffer first; rejected material stays recorded as a
    loss, while a dormant or lost tradition cannot manufacture merely because
    an old product survives somewhere.
    """
    _ensure_manufacturing_schema(db)
    rows = db.execute('''SELECT s.id,s.population,e.treasury,e.tools,b.component_kind,b.quantity,b.quality
                         FROM supply_component_stock b JOIN settlements s ON s.id=b.settlement
                         JOIN settlement_economy e ON e.settlement=s.id
                         WHERE b.quantity>=3 ORDER BY b.quantity DESC,s.id LIMIT 24''').fetchall()
    for site, population, treasury, tools, component, quantity, quality in rows:
        # Several component batches may share one settlement and therefore one
        # treasury. Re-read the balance after preceding batches in this year.
        treasury, tools = db.execute(
            'SELECT treasury,tools FROM settlement_economy WHERE settlement=?', (site,)
        ).fetchone()
        tradition = db.execute('SELECT state,last_practiced_year FROM production_traditions WHERE settlement=? AND component_kind=?', (site, component)).fetchone()
        if tradition and tradition[0] == 'lost':
            continue
        workers = max(1, min(8, population // 90))
        tooling = min(tools, max(1, workers // 2))
        capital = max(1, workers + tooling)
        scarcity = 0
        if _has_table(db, 'market_price_indices'):
            scarcity = db.execute("SELECT count(*) FROM market_price_indices WHERE settlement=? AND year=? AND state='scarce'", (site, year)).fetchone()[0]
        contracted = db.execute('SELECT count(*) FROM supply_chain_contracts WHERE supplier_site=? AND status=\'active\'', (site,)).fetchone()[0]
        if treasury < capital or (tooling == 0 and workers > 2):
            continue
        signal = 'contract' if contracted else 'scarce_market' if scarcity else 'local'
        input_units = min(quantity, max(2, workers * 2 + tooling))
        moved = _change_stock(db, site, component, -input_units, year, 'used',
                              note=f'Manufacturing batch using {workers} workers and {tooling} tools.')
        if not moved:
            continue
        rng = rng_for(seed, 'manufacturing-batch', site, component, year)
        defect = 1 if rng.randrange(100) >= min(94, 58 + quality // 2 + tooling * 3) else 0
        finished = max(0, moved - defect)
        if not db.execute('''UPDATE settlement_economy SET treasury=treasury-?,tools=tools-?
                             WHERE settlement=? AND treasury>=? AND tools>=?''',
                          (capital, tooling, site, capital, tooling)).rowcount:
            raise RuntimeError('Manufacturing inputs changed before settlement')
        db.execute('''INSERT INTO manufacturing_batches(settlement,year,component_kind,workers,tooling_units,capital_spent,input_units,finished_units,rejected_units,demand_signal,quality)
                      VALUES(?,?,?,?,?,?,?,?,?,?,?)''',
                   (site, year, component, workers, tooling, capital, moved, finished, defect, signal,
                    max(1, min(100, quality + tooling * 2 - defect * 12))))
        db.execute('''INSERT INTO production_traditions(settlement,component_kind,state,last_practiced_year,evidence_note)
                      VALUES(?,?,\'functional\',?,?)
                      ON CONFLICT(settlement,component_kind) DO UPDATE SET state='functional',last_practiced_year=excluded.last_practiced_year,evidence_note=excluded.evidence_note''',
                   (site, component, year, f'Batch practice recorded in year {year}.'))

    # A tradition is historical state rather than an inference from goods: a
    # documented practice slowly becomes lost only after a long observed lapse.
    db.execute('''UPDATE production_traditions SET state='documented_unused',evidence_note='No recorded batch for twelve years.'
                  WHERE state='functional' AND last_practiced_year<?''', (year - 12,))
    db.execute('''UPDATE production_traditions SET state='lost',evidence_note='Documented practice unperformed for forty years.'
                  WHERE state='documented_unused' AND last_practiced_year<?''', (year - 40,))


def _adapt_bottlenecks(db, year):
    """Let an observed shortage fund a concrete substitute or outsource path.

    The buyer pays before a replacement is adopted, and the new supplier must
    already possess a real component buffer.  Thus resilience is a response to
    actual production and cost rather than a narrative bypass of scarcity.
    """
    rows = db.execute('''SELECT id,supplier_site,buyer_site,component_kind,annual_quota
                         FROM supply_chain_contracts WHERE status='bottlenecked' AND missed_streak>=2
                         ORDER BY id LIMIT 12''').fetchall()
    for cid, old_supplier, buyer, component, quota in rows:
        alternate = db.execute('''SELECT b.settlement,b.quantity,e.treasury FROM supply_component_stock b
                                  JOIN settlement_economy e ON e.settlement=b.settlement
                                  WHERE b.component_kind=? AND b.settlement NOT IN (?,?) AND b.quantity>=?
                                  ORDER BY b.quantity DESC,b.settlement LIMIT 1''',
                               (component, old_supplier, buyer, quota)).fetchone()
        if not alternate:
            # A buyer with an existing buffer can explicitly survive one cycle.
            buffered = db.execute('SELECT quantity FROM supply_component_stock WHERE settlement=? AND component_kind=?',
                                  (buyer, component)).fetchone()
            if buffered and buffered[0] >= quota:
                db.execute('''INSERT INTO supply_chain_adaptations(contract,year,kind,prior_supplier,replacement_supplier,cost,note)
                              VALUES(?,?, 'buffer_draw', ?,NULL,0,?)''',
                           (cid, year, old_supplier, f'Buyer buffer covered contract #{cid} quota.'))
            continue
        new_supplier, available, _ = alternate
        switching_cost = max(1, quota // 2)
        paid = db.execute('''UPDATE settlement_economy SET treasury=treasury-?
                             WHERE settlement=? AND treasury>=?''',
                          (switching_cost, buyer, switching_cost)).rowcount
        if not paid:
            continue
        db.execute('''UPDATE supply_chain_contracts SET supplier_site=?,missed_streak=0,status='active' WHERE id=?''',
                   (new_supplier, cid))
        db.execute('''INSERT INTO supply_chain_adaptations(contract,year,kind,prior_supplier,replacement_supplier,cost,note)
                      VALUES(?,?, 'alternate_supplier', ?,?,?,?)''',
                   (cid, year, old_supplier, new_supplier, switching_cost,
                    f'Changed after repeated shortage; alternate had {available} buffered units.'))


def _step_deliveries(db, year, seed):
    rows = db.execute(
        '''SELECT id,supplier_site,buyer_site,component_kind,annual_quota,missed_streak,status
           FROM supply_chain_contracts WHERE status<>'severed' ORDER BY id LIMIT 24'''
    ).fetchall()
    full_cnt = 0
    part_cnt = 0
    short_cnt = 0
    for cid, supp, buyer, component, quota, streak, status in rows:
        # A contract can only promise what the supplier physically converted.
        # A deterministic small handling loss models packaging/inspection while
        # retaining the exact disposition in the event ledger.
        stock = db.execute('''SELECT quantity FROM supply_component_stock
                            WHERE settlement=? AND component_kind=?''', (supp, component)).fetchone()
        available = stock[0] if stock else 0
        rng = rng_for(seed, 'sc-deliver', cid, year)
        handling_loss = 1 if available and rng.randrange(100) < 9 else 0
        delivered = min(quota, max(0, available - handling_loss))
        if delivered >= quota:
            outcome = 'full'
            new_streak = 0
            new_status = 'active'
            full_cnt += 1
        elif delivered:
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
        moved = _change_stock(db, supp, component, -delivered, year, 'dispatched', contract=cid,
                              note=f'Contract #{cid} dispatch to site #{buyer}.')
        if moved:
            _change_stock(db, buyer, component, moved, year, 'received', contract=cid,
                          note=f'Contract #{cid} receipt from site #{supp}.')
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
    _convert_local_inputs(world.db, year)
    _step_deliveries(world.db, year, world.seed)
    _consume_downstream(world.db, year)
    _step_manufacturing(world.db, year, world.seed)
    _adapt_bottlenecks(world.db, year)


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
    print('Component buffers:')
    for site, component, qty, quality, produced, used in page_rows(
        db, '''SELECT settlement,component_kind,quantity,quality,produced_qty,consumed_qty
               FROM supply_component_stock ORDER BY quantity DESC,settlement,component_kind''', (), page
    ):
        print(f'  site #{site} {component}: {qty} on hand (Q{quality}; made {produced}, moved/used {used})')
    print('Manufacturing traditions:')
    for site, component, state, practiced in page_rows(
        db, 'SELECT settlement,component_kind,state,last_practiced_year FROM production_traditions ORDER BY state,settlement,component_kind', (), page
    ):
        print(f'  site #{site} {component}: {state} (last practiced {practiced or "never"})')
