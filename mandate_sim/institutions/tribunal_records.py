"""Local tribunal dockets, magistrates' rulings, and fine-collection ledgers.

Implements Sections 028, 056, and 069 of the Mandate of Eternity specification:
- Settlement tribunal benches adjudicating civil, trade, boundary, and craft disputes
- Docket backlog, hearing outcomes, fines levied, and public trust tracking
- Synergy with boundary markers when disputed borders exist
- Paginated observer inspection for tribunal benches and recent rulings
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE tribunal_benches(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL UNIQUE REFERENCES settlements(id),
    opened_year INTEGER NOT NULL,
    magistrate INTEGER REFERENCES people(id),
    trust INTEGER NOT NULL DEFAULT 68 CHECK(trust BETWEEN 0 AND 100),
    cases_heard INTEGER NOT NULL DEFAULT 0,
    fines_collected INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL CHECK(status IN ('active','backlogged','suspended'))
);
CREATE TABLE tribunal_rulings(
    id INTEGER PRIMARY KEY,
    bench INTEGER NOT NULL REFERENCES tribunal_benches(id),
    year INTEGER NOT NULL,
    docket TEXT NOT NULL CHECK(docket IN ('debt','contract','boundary','craft_defect','market_fraud')),
    verdict TEXT NOT NULL CHECK(verdict IN ('settled','fined','dismissed','deferred')),
    fine INTEGER NOT NULL DEFAULT 0 CHECK(fine>=0)
);
CREATE INDEX tribunal_rulings_by_bench ON tribunal_rulings(bench,year DESC,id DESC);
"""

DOCKETS = ('debt', 'contract', 'boundary', 'craft_defect', 'market_fraud')


def _has_table(db, name):
    """Has table.

    Parameters: db, name.
    """
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _has_disputed_border(db, settlement):
    """Has disputed border.

    Parameters: db, settlement.
    """
    if not _has_table(db, 'boundary_markers'):
        return False
    return bool(
        db.execute(
            '''SELECT 1 FROM boundary_markers
               WHERE disputed=1 AND (first_site=? OR second_site=?) LIMIT 1''',
            (settlement, settlement),
        ).fetchone()
    )


def step_tribunals(db, year, seed):
    """Establish settlement tribunals and process annual docket rulings."""
    sites = db.execute(
        '''SELECT
            s.id,
            e.treasury
        FROM settlements s
           JOIN settlement_economy e ON e.settlement=s.id
           WHERE s.population>=85 AND e.treasury>=24
             AND NOT EXISTS (SELECT 1 FROM tribunal_benches t WHERE t.settlement=s.id)
           ORDER BY s.population DESC,s.id'''
    ).fetchall()
    for site, _treas in sites:
        rng = rng_for(seed, 'tribunal-new', site, year)
        if rng.randrange(100) >= 25:
            continue
        mag = db.execute(
            'SELECT id FROM people WHERE home=? AND death IS NULL AND birth<=? ORDER BY birth ASC,id LIMIT 1',
            (site,year-18),
        ).fetchone()
        if not mag:
            continue
        db.execute(
            '''INSERT OR IGNORE INTO tribunal_benches(settlement,opened_year,magistrate,trust,status)
               VALUES(?,?,?,68,'active')''',
            (site, year, mag[0] if mag else None),
        )

    rows = db.execute(
        '''SELECT
            id,
            settlement,
            magistrate,
            trust,
            cases_heard,
            fines_collected
        FROM tribunal_benches WHERE status<>'suspended' ORDER BY id'''
    ).fetchall()
    for bid, site, mag, trust, heard, fines in rows:
        rng = rng_for(seed, 'tribunal-step', bid, year)
        alive = db.execute("SELECT 1 FROM people WHERE id=? AND home=? AND death IS NULL AND birth<=?",
                           (mag,site,year-18)).fetchone()
        if not alive:
            rep=db.execute("""SELECT id FROM people WHERE home=? AND death IS NULL AND birth<=?
                ORDER BY birth ASC,id LIMIT 1""",(site,year-18)).fetchone()
            mag=rep[0] if rep else None
        if mag is None:
            db.execute("UPDATE tribunal_benches SET magistrate=NULL,status='backlogged' WHERE id=?",(bid,))
            continue

        if _has_disputed_border(db, site) and rng.randrange(100) < 50:
            docket = 'boundary'
        elif (
            _has_table(db, 'household_budgets')
            and db.execute(
                "SELECT 1 FROM household_budgets WHERE settlement=? AND solvency='distressed' LIMIT 1",
                (site,),
            ).fetchone()
            and rng.randrange(100) < 45
        ):
            docket = 'debt'
        else:
            docket = DOCKETS[rng.randrange(len(DOCKETS))]
        if _has_table(db, 'watch_garrisons'):
            wg = db.execute(
                "SELECT status FROM watch_garrisons WHERE settlement=? AND status='vigilant' LIMIT 1",
                (site,),
            ).fetchone()
            if wg:
                trust = min(100, trust + 1)

        roll = rng.randrange(100)
        fine = 0
        if roll < 42:
            verdict = 'settled'
            trust = min(100, trust + 2)
        elif roll < 70:
            # This docket has no identified payer and no payment receipt.
            # A formal collection is recorded only by record_collection below.
            verdict = 'deferred'
            trust = max(0, trust - 1)
        elif roll < 88:
            verdict = 'dismissed'
        else:
            verdict = 'deferred'
            trust = max(0, trust - 3)

        heard += 1
        db.execute(
            '''INSERT INTO tribunal_rulings(bench,year,docket,verdict,fine)
               VALUES(?,?,?,?,?)''',
            (bid, year, docket, verdict, fine),
        )
        status = 'suspended' if trust == 0 else ('backlogged' if trust < 40 else 'active')
        db.execute(
            '''UPDATE tribunal_benches
               SET magistrate=?,trust=?,cases_heard=?,fines_collected=?,status=?
               WHERE id=?''',
            (mag, trust, heard, fines, status, bid),
        )


def record_collection(db, enforcement_action):
    """Attribute a real monetary receipt to a local tribunal, exactly once."""
    row=db.execute("""SELECT a.year,a.amount,o.settlement,o.offense_kind,b.id
        FROM enforcement_actions a JOIN offense_records o ON o.id=a.offense
        JOIN tribunal_benches b ON b.settlement=o.settlement AND b.status<>'suspended'
        WHERE a.id=? AND a.action_code='FINE_COLLECTED' AND a.amount>0
        AND NOT EXISTS(SELECT 1 FROM tribunal_fine_receipts r WHERE r.enforcement_action=a.id)""",
        (enforcement_action,)).fetchone()
    if not row:
        return False
    year,amount,site,kind,bench=row
    docket={'contract_breach':'contract','trespass':'boundary','smuggling':'market_fraud',
            'poaching':'boundary','tax_evasion':'debt'}[kind]
    ruling=db.execute("""INSERT INTO tribunal_rulings(bench,year,docket,verdict,fine)
        VALUES(?,?,?,'fined',?)""",(bench,year,docket,amount)).lastrowid
    db.execute("INSERT INTO tribunal_fine_receipts VALUES(?,?)",(enforcement_action,ruling))
    db.execute("""UPDATE tribunal_benches SET fines_collected=fines_collected+?,
        cases_heard=cases_heard+1 WHERE id=?""",(amount,bench))
    return True


def step(world, year):
    """Step.

    Parameters: world, year.
    """
    if not rules.get(world.db, 'tribunal-records-enabled'):
        return
    step_tribunals(world.db, year, int(world.meta('seed')))


def inspect(db, page=1):
    """Inspect.

    Parameters: db, page.
    """
    for bid, site, yr, mag, trust, heard, fines, status in page_rows(
        db,
        '''SELECT id,settlement,opened_year,magistrate,trust,cases_heard,fines_collected,status
           FROM tribunal_benches ORDER BY cases_heard DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Tribunal #{bid} site #{site} judge #{mag or "-"} [{status}] '
            f'| trust {trust}% | {heard} cases, {fines} fines | opened {yr}'
        )
