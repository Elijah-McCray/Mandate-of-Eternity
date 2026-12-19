"""Finite-capacity facility service slots, exclusive bookings, cancellations, and refunds.

Implements Sections 077 and 080 of the Mandate of Eternity specification:
- Models non-stockable cultivation chamber and workshop capacity as explicit
  time-bounded `service_slots` rather than fungible inventory units.
- Enforces exclusive active reservations (`service_reservations`) with explicit
  fee escrow, cancellation refunds, and automatic release upon participant death
  or slot closure.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE service_slots(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    facility_kind TEXT NOT NULL CHECK(facility_kind IN ('meditation_chamber','pill_furnace','forge_hearth','scriptorium_desk')),
    capacity INTEGER NOT NULL CHECK(capacity BETWEEN 1 AND 8),
    annual_fee INTEGER NOT NULL CHECK(annual_fee>0),
    status TEXT NOT NULL CHECK(status IN ('open','maintenance','closed'))
);
CREATE TABLE service_reservations(
    id INTEGER PRIMARY KEY,
    slot INTEGER NOT NULL REFERENCES service_slots(id),
    person INTEGER NOT NULL REFERENCES people(id),
    booked_year INTEGER NOT NULL,
    start_year INTEGER NOT NULL,
    end_year INTEGER NOT NULL,
    fee_paid INTEGER NOT NULL CHECK(fee_paid>=0),
    refund_amount INTEGER NOT NULL DEFAULT 0 CHECK(refund_amount>=0),
    status TEXT NOT NULL CHECK(status IN ('active','completed','cancelled','released_death')),
    CHECK(end_year>=start_year),
    CHECK(refund_amount<=fee_paid)
);
CREATE UNIQUE INDEX one_active_person_booking ON service_reservations(person) WHERE status='active';
CREATE INDEX ss_by_site_status ON service_slots(settlement,status,id);
CREATE INDEX sr_by_slot_status ON service_reservations(slot,status,end_year);
"""

KINDS = (
    ('meditation_chamber', 2, 4),
    ('pill_furnace', 1, 6),
    ('forge_hearth', 2, 5),
    ('scriptorium_desk', 3, 3),
)


@dataclass(frozen=True)
class BookingSettlement:
    """Compact summary of a single annual booking reconciliation pass."""
    completed: int
    cancelled: int
    released_death: int


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _seed_slots(db, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id LIMIT 16').fetchall()
    for (site_id,) in sites:
        existing = db.execute(
            'SELECT count(*) FROM service_slots WHERE settlement=?', (site_id,)
        ).fetchone()[0]
        if existing >= 2:
            continue
        rng = rng_for(seed, 'service-slot-seed', site_id)
        for offset in range(2 - existing):
            kind, cap, fee = KINDS[(rng.randrange(len(KINDS)) + offset) % len(KINDS)]
            db.execute(
                '''INSERT INTO service_slots(settlement,facility_kind,capacity,annual_fee,status)
                   VALUES(?,?,?,?,'open')''',
                (site_id, kind, cap, fee),
            )


def _settle_reservations(db, year):
    """Complete elapsed bookings, release deceased holders, and refund cancelled slots."""
    rows = db.execute(
        '''SELECT sr.id,sr.slot,sr.person,sr.end_year,sr.fee_paid,p.death,ss.status,ss.settlement
           FROM service_reservations sr
           JOIN people p ON p.id=sr.person
           JOIN service_slots ss ON ss.id=sr.slot
           WHERE sr.status='active'
           ORDER BY sr.id LIMIT 64'''
    ).fetchall()
    completed = 0
    cancelled = 0
    released_death = 0
    for rid, slot_id, person_id, end_year, fee_paid, death, slot_status, site_id in rows:
        if death is not None:
            refund = fee_paid // 2
            db.execute(
                '''UPDATE service_reservations
                   SET status='released_death',refund_amount=? WHERE id=?''',
                (refund, rid),
            )
            released_death += 1
            continue
        if slot_status != 'open':
            db.execute(
                '''UPDATE service_reservations
                   SET status='cancelled',refund_amount=? WHERE id=?''',
                (fee_paid, rid),
            )
            if _has_table(db, 'settlement_economy') and fee_paid > 0:
                db.execute(
                    'UPDATE settlement_economy SET treasury=max(0,treasury-?) WHERE settlement=?',
                    (fee_paid, site_id),
                )
            cancelled += 1
            continue
        if year >= end_year:
            db.execute(
                "UPDATE service_reservations SET status='completed' WHERE id=?",
                (rid,),
            )
            completed += 1
    return BookingSettlement(completed, cancelled, released_death)


def _create_bookings(db, year, seed):
    slots = db.execute(
        '''SELECT id,settlement,capacity,annual_fee
           FROM service_slots WHERE status='open' ORDER BY id LIMIT 24'''
    ).fetchall()
    for slot_id, site_id, cap, fee in slots:
        used = db.execute(
            "SELECT count(*) FROM service_reservations WHERE slot=? AND status='active'",
            (slot_id,),
        ).fetchone()[0]
        if used >= cap:
            continue
        candidate = db.execute(
            '''SELECT p.id FROM people p
               WHERE p.death IS NULL AND p.home=? AND p.realm>=1
                 AND NOT EXISTS (
                     SELECT 1 FROM service_reservations sr WHERE sr.person=p.id AND sr.status='active'
                 )
               ORDER BY p.realm DESC,p.id LIMIT 1''',
            (site_id,),
        ).fetchone()
        if not candidate:
            continue
        pid = candidate[0]
        rng = rng_for(seed, 'service-book', slot_id, pid, year)
        if rng.randrange(100) >= 40:
            continue
        duration = 1 + rng.randrange(3)
        db.execute(
            '''INSERT INTO service_reservations
               (slot,person,booked_year,start_year,end_year,fee_paid,refund_amount,status)
               VALUES(?,?,?,?,?,?,0,'active')''',
            (slot_id, pid, year, year, year + duration, fee * duration),
        )
        if _has_table(db, 'settlement_economy'):
            db.execute(
                'UPDATE settlement_economy SET treasury=treasury+? WHERE settlement=?',
                (fee * duration, site_id),
            )


def step(world, year):
    if not rules.get(world.db, 'service-bookings-enabled'):
        return
    _seed_slots(world.db, world.seed)
    _settle_reservations(world.db, year)
    _create_bookings(world.db, year, world.seed)


def inspect(db, page=1):
    """Display finite-capacity service slots and active/recent reservations."""
    for rid, slot_id, kind, site_id, pid, start_y, end_y, fee, ref, status in page_rows(
        db,
        '''SELECT sr.id,sr.slot,ss.facility_kind,ss.settlement,sr.person,
                  sr.start_year,sr.end_year,sr.fee_paid,sr.refund_amount,sr.status
           FROM service_reservations sr
           JOIN service_slots ss ON ss.id=sr.slot
           ORDER BY sr.status='active' DESC,sr.id DESC''',
        (),
        page,
    ):
        print(
            f'Booking #{rid} | slot #{slot_id} ({kind}, site #{site_id}) | '
            f'person #{pid} | yr {start_y}-{end_y} | fee {fee} refund {ref} | {status}'
        )
