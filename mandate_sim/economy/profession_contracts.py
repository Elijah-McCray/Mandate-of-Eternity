"""Shared profession contract ledger enforcing escrow, stage progress, and refunds.

Implements Section 94 of the Mandate of Eternity specification:
- Provides a unified contract state machine (`reserved` -> `in_progress` ->
  `settled` | `refunded` | `defaulted`) across crafting and engineering jobs.
- Tracks exact integer escrow, refunded amounts, and settlement years so no
  contract silently drops funds or double-settles.
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE profession_contracts(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    discipline TEXT NOT NULL CHECK(discipline IN ('alchemy','talisman','formation','artifact','medicine','architecture','craft')),
    opened_year INTEGER NOT NULL,
    due_year INTEGER NOT NULL,
    escrow_amount INTEGER NOT NULL CHECK(escrow_amount>=0),
    settled_amount INTEGER NOT NULL DEFAULT 0 CHECK(settled_amount>=0),
    refunded_amount INTEGER NOT NULL DEFAULT 0 CHECK(refunded_amount>=0),
    status TEXT NOT NULL CHECK(status IN ('reserved','in_progress','settled','refunded','defaulted')),
    CHECK(due_year>=opened_year),
    CHECK(settled_amount+refunded_amount<=escrow_amount)
);
CREATE INDEX prof_contracts_by_status ON profession_contracts(status,due_year,id);
"""

DISCIPLINES = ('alchemy', 'talisman', 'formation', 'artifact', 'medicine', 'architecture', 'craft')


def step_contracts(db, year, seed):
    """Open escrowed profession contracts and settle or refund matured work."""
    sites = db.execute(
        '''SELECT s.id,e.treasury FROM settlements s
           JOIN settlement_economy e ON e.settlement=s.id
           WHERE s.population>=70 AND e.treasury>=24
           ORDER BY s.population DESC,s.id LIMIT 8'''
    ).fetchall()
    for site, _treas in sites:
        rng = rng_for(seed, 'prof-cont-new', site, year)
        if rng.randrange(100) >= 24:
            continue
        escrow = 3 + rng.randrange(5)
        if db.execute(
            'UPDATE settlement_economy SET treasury=treasury-? WHERE settlement=? AND treasury>=?',
            (escrow, site, escrow + 12),
        ).rowcount:
            disc = DISCIPLINES[rng.randrange(len(DISCIPLINES))]
            db.execute(
                '''INSERT INTO profession_contracts
                   (settlement,discipline,opened_year,due_year,escrow_amount,status)
                   VALUES(?,?,?,?,?,'reserved')''',
                (site, disc, year, year + 1 + rng.randrange(2), escrow),
            )

    open_rows = db.execute(
        '''SELECT id,settlement,due_year,escrow_amount,status
           FROM profession_contracts WHERE status IN ('reserved','in_progress') ORDER BY id'''
    ).fetchall()
    for cid, site, due, escrow, status in open_rows:
        rng = rng_for(seed, 'prof-cont-step', cid, year)
        if status == 'reserved':
            db.execute(
                "UPDATE profession_contracts SET status='in_progress' WHERE id=?", (cid,)
            )
            continue
        if year < due:
            continue
        roll = rng.randrange(100)
        if roll < 76:
            db.execute(
                '''UPDATE profession_contracts
                   SET settled_amount=?,refunded_amount=0,status='settled'
                   WHERE id=?''',
                (escrow, cid),
            )
        elif roll < 92:
            # Partial refund returned to settlement treasury on cancelled/incomplete job.
            refund = max(1, escrow // 2)
            settled = escrow - refund
            db.execute(
                '''UPDATE profession_contracts
                   SET settled_amount=?,refunded_amount=?,status='refunded'
                   WHERE id=?''',
                (settled, refund, cid),
            )
            db.execute(
                'UPDATE settlement_economy SET treasury=treasury+? WHERE settlement=?',
                (refund, site),
            )
        else:
            db.execute(
                '''UPDATE profession_contracts
                   SET settled_amount=0,refunded_amount=?,status='defaulted'
                   WHERE id=?''',
                (escrow, cid),
            )
            db.execute(
                'UPDATE settlement_economy SET treasury=treasury+? WHERE settlement=?',
                (escrow, site),
            )


def step(world, year):
    if not rules.get(world.db, 'profession-contracts-enabled'):
        return
    step_contracts(world.db, year, int(world.meta('seed')))


def inspect(db, page=1):
    for cid, site, disc, y0, y1, esc, setl, ref, status in page_rows(
        db,
        '''SELECT id,settlement,discipline,opened_year,due_year,escrow_amount,
                  settled_amount,refunded_amount,status
           FROM profession_contracts ORDER BY id DESC''',
        (),
        page,
    ):
        print(
            f'Contract #{cid} site #{site} {disc} [{status}] | {y0}->{y1} '
            f'| escrow {esc} (setl {setl}, ref {ref})'
        )
