"""Recorded offense ledger, warrants, fines, restitution, and enforcement outcomes.

Implements Sections 028, 059, and 075 of the Mandate of Eternity specification:
- Links every enforcement warrant directly to an explicit recorded offense row
  (`offense_records`) rather than abstract crime counters.
- Settles assessed fines strictly from live `household_budgets.savings` into
  `settlement_economy.treasury` and tracks unpaid arrears, pardons, and
  statute-of-limitations expirations transparently.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules
from mandate_sim.economy import person_cash


SCHEMA = """
CREATE TABLE offense_records(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    offender INTEGER NOT NULL REFERENCES people(id),
    offense_kind TEXT NOT NULL CHECK(offense_kind IN ('smuggling','contract_breach','poaching','trespass','tax_evasion')),
    occurred_year INTEGER NOT NULL,
    severity INTEGER NOT NULL CHECK(severity BETWEEN 1 AND 5),
    fine_due INTEGER NOT NULL CHECK(fine_due>0),
    fine_paid INTEGER NOT NULL DEFAULT 0 CHECK(fine_paid>=0),
    status TEXT NOT NULL CHECK(status IN ('open','warrant','settled','dismissed','expired')),
    CHECK(fine_paid<=fine_due)
);
CREATE TABLE enforcement_actions(
    id INTEGER PRIMARY KEY,
    offense INTEGER NOT NULL REFERENCES offense_records(id),
    year INTEGER NOT NULL,
    action_code TEXT NOT NULL CHECK(action_code IN ('WARRANT_ISSUED','FINE_COLLECTED','ARREARS_NOTED','DISMISSED','EXPIRED')),
    amount INTEGER NOT NULL DEFAULT 0 CHECK(amount>=0),
    detail TEXT NOT NULL
);
CREATE INDEX or_by_site_status ON offense_records(settlement,status,id);
CREATE INDEX ea_by_offense ON enforcement_actions(offense,year DESC,id DESC);
"""

OFFENSES = (
    ('smuggling', 3, 9),
    ('contract_breach', 2, 6),
    ('poaching', 2, 5),
    ('trespass', 1, 3),
    ('tax_evasion', 3, 8),
)


@dataclass(frozen=True)
class EnforcementSummary:
    """Compact summary of annual enforcement resolution."""
    warrants: int
    settled: int
    expired: int


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _record_new_offenses(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id').fetchall()
    for (site_id,) in sites:
        rng = rng_for(seed, 'offense-new', site_id, year)
        if rng.randrange(100) >= 22:
            continue
        eligible=db.execute("""SELECT count(*) FROM people
            WHERE home=? AND death IS NULL AND birth<=?""",(site_id,year-18)).fetchone()[0]
        if not eligible:
            continue
        person=db.execute("""SELECT id FROM people WHERE home=? AND death IS NULL AND birth<=?
            ORDER BY id LIMIT 1 OFFSET ?""",(site_id,year-18,rng.randrange(eligible))).fetchone()
        kind, sev, fine = OFFENSES[rng.randrange(len(OFFENSES))]
        db.execute(
            '''INSERT INTO offense_records
               (settlement,offender,offense_kind,occurred_year,severity,fine_due,fine_paid,status)
               VALUES(?,?,?,?,?,?,0,'open')''',
            (site_id, person[0], kind, year, sev, fine),
        )


def _process_enforcement(db, year, seed):
    rows = db.execute(
        '''SELECT o.id,o.settlement,o.offender,o.occurred_year,o.severity,o.fine_due,o.fine_paid,o.status,p.death
           FROM offense_records o
           JOIN people p ON p.id=o.offender
           WHERE o.status IN ('open','warrant')
           ORDER BY o.id'''
    ).fetchall()

    warrants = 0
    settled = 0
    expired = 0
    for oid, site_id, offender, occ_y, sev, fine_due, fine_paid, status, death in rows:
        if death is not None:
            db.execute("UPDATE offense_records SET status='dismissed' WHERE id=?", (oid,))
            db.execute(
                '''INSERT INTO enforcement_actions(offense,year,action_code,amount,detail)
                   VALUES(?,?,'DISMISSED',0,'Offender deceased; case closed.')''',
                (oid, year),
            )
            continue
        if year - occ_y >= 10:
            db.execute("UPDATE offense_records SET status='expired' WHERE id=?", (oid,))
            db.execute(
                '''INSERT INTO enforcement_actions(offense,year,action_code,amount,detail)
                   VALUES(?,?,'EXPIRED',0,'Statute of limitations reached.')''',
                (oid, year),
            )
            expired += 1
            continue
        if status == 'open':
            db.execute("UPDATE offense_records SET status='warrant' WHERE id=?", (oid,))
            db.execute(
                '''INSERT INTO enforcement_actions(offense,year,action_code,amount,detail)
                   VALUES(?,?,'WARRANT_ISSUED',0,'Formal warrant filed with local watch.')''',
                (oid, year),
            )
            warrants += 1
            continue
        owed = fine_due - fine_paid
        if owed <= 0:
            db.execute("UPDATE offense_records SET status='settled' WHERE id=?", (oid,))
            settled += 1
            continue
        paid_now=0
        if db.execute("SELECT 1 FROM settlement_economy WHERE settlement=?",(site_id,)).fetchone():
            paid_now=min(owed,person_cash.balance(db,offender))
            if paid_now and not person_cash.debit(db,offender,paid_now):
                paid_now=0
        if paid_now>0:
            if not db.execute("UPDATE settlement_economy SET treasury=treasury+? WHERE settlement=?",
                              (paid_now,site_id)).rowcount:
                raise ValueError('Municipal fine payment has no treasury recipient')
            new_paid = fine_paid + paid_now
            new_status = 'settled' if new_paid >= fine_due else 'warrant'
            db.execute(
                'UPDATE offense_records SET fine_paid=?,status=? WHERE id=?',
                (new_paid, new_status, oid),
            )
            receipt=db.execute(
                '''INSERT INTO enforcement_actions(offense,year,action_code,amount,detail)
                   VALUES(?,?,'FINE_COLLECTED',?,?)''',
                (oid, year, paid_now, f'Collected {paid_now} toward {fine_due} fine.'),
            ).lastrowid
            from mandate_sim.institutions import tribunal_records
            if rules.get(db,'tribunal-records-enabled'):
                tribunal_records.record_collection(db,receipt)
            if new_status == 'settled':
                settled += 1
        else:
            db.execute(
                '''INSERT INTO enforcement_actions(offense,year,action_code,amount,detail)
                   VALUES(?,?,'ARREARS_NOTED',0,'Insufficient household liquidity to collect fine.')''',
                (oid, year),
            )
    return EnforcementSummary(warrants, settled, expired)


def step(world, year):
    if not rules.get(world.db, 'law-enforcement-enabled'):
        return
    _record_new_offenses(world.db, year, world.seed)
    _process_enforcement(world.db, year, world.seed)


def inspect(db, page=1):
    """Display recorded offenses, active warrants, and fine collection totals."""
    for oid, site_id, offender, kind, occ_y, sev, due, paid, status in page_rows(
        db,
        '''SELECT id,settlement,offender,offense_kind,occurred_year,severity,fine_due,fine_paid,status
           FROM offense_records ORDER BY status='warrant' DESC,occurred_year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Offense #{oid} | site #{site_id} | person #{offender} | {kind} (S{sev}) yr {occ_y} | '
            f'fine {paid}/{due} | {status}'
        )
