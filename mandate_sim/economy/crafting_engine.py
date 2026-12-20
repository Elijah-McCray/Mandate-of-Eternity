"""Shared profession and crafting engine with factorized quality accounting.

Implements Sections 016 and 021 of the Mandate of Eternity specification:
- Executes versioned craft orders across trades (`smithing`, `carpentry`,
  `textile`, `ceramic`, `alchemy_vessel`, `inscription`).
- Pulls live quality bonuses from `material_lots`, `artisan_apprenticeships`,
  `silk_looms`, `dye_works`, and `kiln_works` where available.
- Records itemized quality factors and defect notes per completed work order.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE craft_orders(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    trade TEXT NOT NULL CHECK(trade IN ('smithing','carpentry','textile','ceramic','alchemy_vessel','inscription')),
    material_lot INTEGER REFERENCES material_lots(id),
    opened_year INTEGER NOT NULL,
    completed_year INTEGER,
    revision INTEGER NOT NULL DEFAULT 1 CHECK(revision>=1),
    quality_score INTEGER CHECK(quality_score BETWEEN 0 AND 100),
    grade TEXT CHECK(grade IN ('master','fine','sound','flawed','rejected')),
    status TEXT NOT NULL CHECK(status IN ('queued','completed','cancelled'))
);
CREATE TABLE craft_order_factors(
    id INTEGER PRIMARY KEY,
    order_id INTEGER NOT NULL REFERENCES craft_orders(id),
    factor_code TEXT NOT NULL,
    delta INTEGER NOT NULL,
    detail TEXT NOT NULL
);
CREATE INDEX craft_orders_by_site ON craft_orders(settlement,status,opened_year DESC);
CREATE INDEX craft_factors_by_order ON craft_order_factors(order_id,factor_code);
CREATE TABLE craft_order_outcomes(
    order_id INTEGER PRIMARY KEY REFERENCES craft_orders(id), year INTEGER NOT NULL,
    intended_units INTEGER NOT NULL CHECK(intended_units>0), finished_units INTEGER NOT NULL CHECK(finished_units>=0),
    incomplete_units INTEGER NOT NULL CHECK(incomplete_units>=0), byproduct_units INTEGER NOT NULL CHECK(byproduct_units>=0),
    knowledge_retained INTEGER NOT NULL CHECK(knowledge_retained IN (0,1)), failure_note TEXT NOT NULL,
    CHECK(intended_units=finished_units+incomplete_units)
);
CREATE TABLE craft_trial_findings(
    id INTEGER PRIMARY KEY, order_id INTEGER NOT NULL REFERENCES craft_orders(id), year INTEGER NOT NULL,
    finding TEXT NOT NULL, usable_for_revision INTEGER NOT NULL CHECK(usable_for_revision IN (0,1))
);
"""

TRADES = ('smithing', 'carpentry', 'textile', 'ceramic', 'alchemy_vessel', 'inscription')

_TRADE_MATERIAL = {
    'smithing': 'ore',
    'carpentry': 'timber',
    'textile': 'silk',
    'ceramic': 'stone',
    'alchemy_vessel': 'herb',
    'inscription': 'paper',
}


@dataclass(frozen=True)
class QualityFactor:
    code: str
    delta: int
    detail: str


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _ensure_outcome_schema(db):
    from mandate_sim.runtime.schema_migrations import execute_script
    execute_script(db, '''
    CREATE TABLE IF NOT EXISTS craft_order_outcomes(order_id INTEGER PRIMARY KEY REFERENCES craft_orders(id), year INTEGER NOT NULL, intended_units INTEGER NOT NULL CHECK(intended_units>0), finished_units INTEGER NOT NULL CHECK(finished_units>=0), incomplete_units INTEGER NOT NULL CHECK(incomplete_units>=0), byproduct_units INTEGER NOT NULL CHECK(byproduct_units>=0), knowledge_retained INTEGER NOT NULL CHECK(knowledge_retained IN (0,1)), failure_note TEXT NOT NULL, CHECK(intended_units=finished_units+incomplete_units));
    CREATE TABLE IF NOT EXISTS craft_trial_findings(id INTEGER PRIMARY KEY, order_id INTEGER NOT NULL REFERENCES craft_orders(id), year INTEGER NOT NULL, finding TEXT NOT NULL, usable_for_revision INTEGER NOT NULL CHECK(usable_for_revision IN (0,1)));
    ''')


def _evaluate_order(db, settlement, trade, lot_id, seed, year, oid):
    """Score a craft order from live material, workshop, and artisan context."""
    rng = rng_for(seed, 'craft-order-eval', oid, year)
    factors = []
    base = 48 + rng.randint(-6, 8)
    factors.append(QualityFactor('BASE_BENCHMARK', base, 'Baseline workshop standard.'))

    if lot_id is not None and _has_table(db, 'material_lots'):
        row = db.execute('SELECT grade,material FROM material_lots WHERE id=?', (lot_id,)).fetchone()
        if row:
            bonus = (row[0] - 50) // 3
            factors.append(QualityFactor('MATERIAL_LOT_GRADE', bonus, f'{row[1]} lot Q{row[0]}.'))

    if _has_table(db, 'artisan_apprenticeships'):
        row = db.execute(
            '''SELECT max(skill) FROM artisan_apprenticeships
               WHERE settlement=? AND status IN ('active','graduated')''',
            (settlement,),
        ).fetchone()
        if row and row[0] is not None:
            bonus = max(0, (row[0] - 40) // 5)
            if bonus:
                factors.append(QualityFactor('ARTISAN_SKILL', bonus, f'Peak local artisan skill {row[0]}%.'))

    if trade == 'textile' and _has_table(db, 'dye_works'):
        row = db.execute(
            "SELECT fastness FROM dye_works WHERE settlement=? AND status='active'",
            (settlement,),
        ).fetchone()
        if row:
            bonus = max(0, (row[0] - 45) // 6)
            factors.append(QualityFactor('DYE_FASTNESS', bonus, f'Local dye fastness {row[0]}%.'))

    if trade == 'ceramic' and _has_table(db, 'kiln_works'):
        row = db.execute(
            "SELECT quality FROM kiln_works WHERE settlement=? AND status='firing'",
            (settlement,),
        ).fetchone()
        if row:
            bonus = max(0, (row[0] - 45) // 5)
            factors.append(QualityFactor('KILN_CONTROL', bonus, f'Active kiln quality Q{row[0]}.'))

    if trade == 'alchemy_vessel' and _has_table(db, 'pill_furnaces'):
        row = db.execute(
            "SELECT max(heat_control) FROM pill_furnaces WHERE settlement=? AND status='ready'",
            (settlement,),
        ).fetchone()
        if row and row[0] is not None:
            bonus = max(0, (row[0] - 45) // 5)
            factors.append(QualityFactor('FURNACE_TUNING', bonus, f'Furnace heat control {row[0]}%.'))
    if trade == 'alchemy_vessel' and _has_table(db, 'alchemy_recipe_versions'):
        row = db.execute(
            "SELECT max(purity) FROM alchemy_recipe_versions WHERE settlement=? AND status='adopted'",
            (settlement,),
        ).fetchone()
        if row and row[0] is not None:
            bonus = max(0, (row[0] - 50) // 6)
            factors.append(QualityFactor('RECIPE_LINEAGE', bonus, f'Adopted recipe purity {row[0]}%.'))
    if _has_table(db, 'artifact_refinements'):
        row = db.execute(
            '''SELECT count(*) FROM artifact_refinements ar
               JOIN tracked_artifacts ta ON ta.id=ar.artifact
               WHERE ta.current_site=? AND ar.outcome='upgraded' ''',
            (settlement,),
        ).fetchone()
        if row and row[0] > 0:
            factors.append(QualityFactor('REFINERY_PEDIGREE', min(5, row[0] * 2), f'{row[0]} upgraded local artifact(s).'))

    score = max(0, min(100, sum(f.delta for f in factors)))
    if score >= 82:
        grade = 'master'
    elif score >= 68:
        grade = 'fine'
    elif score >= 48:
        grade = 'sound'
    elif score >= 30:
        grade = 'flawed'
    else:
        grade = 'rejected'
    return score, grade, factors


def step_crafting(db, year, seed):
    """Queue new craft orders and complete existing queued orders with factor logs."""
    _ensure_outcome_schema(db)
    sites = db.execute(
        'SELECT id FROM settlements WHERE population>=65 ORDER BY population DESC,id LIMIT 10'
    ).fetchall()
    for (site,) in sites:
        rng = rng_for(seed, 'craft-order-new', site, year)
        if rng.randrange(100) >= 30:
            continue
        trade = TRADES[rng.randrange(len(TRADES))]
        mat = _TRADE_MATERIAL[trade]
        lot_id = None
        if _has_table(db, 'material_lots'):
            row = db.execute(
                '''SELECT id FROM available_material_lots
                   WHERE current_site=? AND material=? AND status<>'exhausted'
                   ORDER BY grade DESC,id LIMIT 1''',
                (site, mat),
            ).fetchone()
            lot_id = row[0] if row else None
        db.execute(
            '''INSERT INTO craft_orders(settlement,trade,material_lot,opened_year,revision,status)
               VALUES(?,?,?,?,1,'queued')''',
            (site, trade, lot_id, year),
        )

    queued = db.execute(
        '''SELECT id,settlement,trade,material_lot FROM craft_orders
           WHERE status='queued' ORDER BY id LIMIT 30'''
    ).fetchall()
    for oid, site, trade, lot_id in queued:
        if lot_id is not None and _has_table(db, 'material_lots'):
            consumed = db.execute(
                '''UPDATE material_lots
                   SET consumed_qty=consumed_qty+1,
                       remaining_qty=remaining_qty-1,
                       status=CASE WHEN remaining_qty-1=0 THEN 'exhausted' ELSE 'partial' END
                   WHERE id=? AND remaining_qty>=1''',
                (lot_id,),
            ).rowcount
            if not consumed:
                db.execute("UPDATE craft_orders SET status='cancelled' WHERE id=?", (oid,))
                continue
            db.execute(
                '''INSERT INTO material_lot_events(lot,year,kind,qty,target_site,note)
                   VALUES(?,?,'consumed',1,?,?)''',
                (lot_id, year, site, f'Consumed by craft order #{oid} ({trade}).'),
            )
        score, grade, factors = _evaluate_order(db, site, trade, lot_id, seed, year, oid)
        # One order promises one item.  A poor trial cannot silently produce a
        # finished object: it leaves incomplete work and, sometimes, a real
        # salvageable byproduct.  The diagnostic remains useful knowledge.
        finished = 1 if grade != 'rejected' else 0
        incomplete = 1 - finished
        byproduct = 1 if grade in ('flawed', 'rejected') else 0
        retained = 1 if grade in ('flawed', 'rejected') else 0
        note = ('completed to specification' if finished else
                'trial failed before a usable finished item existed')
        db.execute(
            '''UPDATE craft_orders
               SET completed_year=?,quality_score=?,grade=?,status='completed'
               WHERE id=?''',
            (year, score, grade, oid),
        )
        db.execute('''INSERT INTO craft_order_outcomes
                      (order_id,year,intended_units,finished_units,incomplete_units,byproduct_units,knowledge_retained,failure_note)
                      VALUES(?,?,?,?,?,?,?,?)''',
                   (oid, year, 1, finished, incomplete, byproduct, retained, note))
        if retained:
            db.execute('''INSERT INTO craft_trial_findings(order_id,year,finding,usable_for_revision)
                          VALUES(?,?,?,1)''',
                       (oid, year, f'{trade} trial #{oid}: {grade} result Q{score}; material and process factors retained.'))
        for factor in factors:
            db.execute(
                '''INSERT INTO craft_order_factors(order_id,factor_code,delta,detail)
                   VALUES(?,?,?,?)''',
                (oid, factor.code, factor.delta, factor.detail),
            )
        if grade in ('master', 'fine'):
            db.execute(
                'UPDATE settlement_economy SET treasury=treasury+? WHERE settlement=?',
                (2 if grade == 'master' else 1, site),
            )


def step(world, year):
    if not rules.get(world.db, 'crafting-engine-enabled'):
        return
    step_crafting(world.db, year, int(world.meta('seed')))


def inspect(db, page=1):
    for oid, site, trade, lot_id, y0, y1, score, grade, status in page_rows(
        db,
        '''SELECT id,settlement,trade,material_lot,opened_year,completed_year,
                  quality_score,grade,status
           FROM craft_orders ORDER BY id DESC''',
        (),
        page,
    ):
        g = grade or '-'
        s = f'{score}%' if score is not None else '-'
        print(
            f'Order #{oid} site #{site} {trade} lot #{lot_id or "-"} [{status}/{g}] '
            f'| Q {s} | {y0}->{y1 or "-"}'
        )
