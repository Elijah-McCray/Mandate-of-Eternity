"""Finite-charge talisman batch inventory, potency decay, consumption, and expiry.

Implements Sections 021, 056, and 096 of the Mandate of Eternity specification:
- Models talismans as consumable finite-charge batches (`talisman_charge_batches`)
  with explicit substrate grade, ink affinity, potency, charge count, and
  shelf-life expiry year.
- Consumes charges deterministically during annual watch/ward cycles and
  retires exhausted or expired batches without deleting provenance records.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE talisman_charge_batches(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    maker INTEGER NOT NULL REFERENCES people(id),
    talisman_kind TEXT NOT NULL CHECK(talisman_kind IN ('ward','flame','healing','signal','binding')),
    ink_affinity TEXT NOT NULL CHECK(ink_affinity IN ('wood','fire','earth','metal','water','neutral')),
    potency INTEGER NOT NULL CHECK(potency BETWEEN 1 AND 100),
    charges_total INTEGER NOT NULL CHECK(charges_total>0),
    charges_left INTEGER NOT NULL CHECK(charges_left>=0 AND charges_left<=charges_total),
    crafted_year INTEGER NOT NULL,
    expires_year INTEGER NOT NULL,
    status TEXT NOT NULL CHECK(status IN ('active','spent','expired')),
    CHECK(expires_year>crafted_year)
);
CREATE INDEX tb_by_site_status ON talisman_charge_batches(settlement,status,expires_year);
"""

KINDS = ('ward', 'flame', 'healing', 'signal', 'binding')
AFFINITIES = ('wood', 'fire', 'earth', 'metal', 'water', 'neutral')


@dataclass(frozen=True)
class BatchState:
    """Compact status snapshot of a talisman batch."""
    charges_left: int
    status: str


def consume_ward_charge(db, settlement, year):
    """Spend one usable ward charge and return its bounded defensive value.

    A ward is not a permanent passive bonus: it is consumed only when an
    actual hostile incident reaches a garrison.  The conditional update makes
    the inventory change safe if another annual system has already spent it.
    """
    row = db.execute(
        '''SELECT id,potency,charges_left FROM talisman_charge_batches
           WHERE settlement=? AND talisman_kind='ward' AND status='active'
             AND charges_left>0 AND expires_year>?
           ORDER BY potency DESC,id LIMIT 1''',
        (settlement, year),
    ).fetchone()
    if not row:
        return 0, None
    bid, potency, left = row
    status = 'spent' if left == 1 else 'active'
    changed = db.execute(
        '''UPDATE talisman_charge_batches SET charges_left=charges_left-1,status=?
           WHERE id=? AND status='active' AND charges_left>0''',
        (status, bid),
    ).rowcount
    return (min(10, max(1, potency // 12)), bid) if changed else (0, None)


def _step_batches(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id LIMIT 12').fetchall()
    for (site_id,) in sites:
        active_cnt = db.execute(
            "SELECT count(*) FROM talisman_charge_batches WHERE settlement=? AND status='active'",
            (site_id,),
        ).fetchone()[0]
        if active_cnt < 2:
            maker = db.execute(
                'SELECT id FROM people WHERE home=? AND death IS NULL ORDER BY id DESC LIMIT 1',
                (site_id,),
            ).fetchone()
            if maker:
                rng = rng_for(seed, 'talisman-craft', site_id, year)
                kind = KINDS[rng.randrange(len(KINDS))]
                aff = AFFINITIES[rng.randrange(len(AFFINITIES))]
                pot = 40 + rng.randrange(55)
                charges = 3 + rng.randrange(5)
                shelf = 4 + rng.randrange(6)
                db.execute(
                    '''INSERT INTO talisman_charge_batches
                       (settlement,maker,talisman_kind,ink_affinity,potency,charges_total,
                        charges_left,crafted_year,expires_year,status)
                       VALUES(?,?,?,?,?,?,?,?,?,'active')''',
                    (site_id, maker[0], kind, aff, pot, charges, charges, year, year + shelf),
                )
    rows = db.execute(
        '''SELECT id,charges_left,expires_year FROM talisman_charge_batches
           WHERE status='active' ORDER BY id LIMIT 48'''
    ).fetchall()
    for bid, left, exp_y in rows:
        if year >= exp_y:
            db.execute("UPDATE talisman_charge_batches SET status='expired' WHERE id=?", (bid,))
            continue
        rng = rng_for(seed, 'talisman-use', bid, year)
        if rng.randrange(100) < 42:
            after = max(0, left - 1)
            new_status = 'spent' if after == 0 else 'active'
            db.execute(
                'UPDATE talisman_charge_batches SET charges_left=?,status=? WHERE id=?',
                (after, new_status, bid),
            )


def step(world, year):
    if not rules.get(world.db, 'talisman-stocks-enabled'):
        return
    _step_batches(world.db, year, world.seed)


def inspect(db, page=1):
    """Display active, spent, and expired finite-charge talisman batches."""
    for bid, site_id, kind, aff, pot, left, tot, exp_y, status in page_rows(
        db,
        '''SELECT id,settlement,talisman_kind,ink_affinity,potency,charges_left,charges_total,expires_year,status
           FROM talisman_charge_batches ORDER BY status='active' DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Talisman #{bid} | site #{site_id} | {kind} ({aff}, P{pot}) | '
            f'charges {left}/{tot} | exp yr {exp_y} | {status}'
        )
