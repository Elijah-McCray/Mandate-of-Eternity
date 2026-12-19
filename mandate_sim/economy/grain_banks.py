"""Persistent staple reserves, rotation, spoilage, and emergency release."""

from mandate_sim.world.civilization import record


SCHEMA = """
CREATE TABLE grain_banks(
    settlement INTEGER PRIMARY KEY REFERENCES settlements(id), opened INTEGER NOT NULL,
    capacity INTEGER NOT NULL CHECK(capacity>0), last_year INTEGER NOT NULL
);
CREATE TABLE grain_lots(
    id INTEGER PRIMARY KEY, bank INTEGER NOT NULL REFERENCES grain_banks(settlement),
    deposited INTEGER NOT NULL, original INTEGER NOT NULL CHECK(original>0),
    remaining INTEGER NOT NULL CHECK(remaining BETWEEN 0 AND original)
);
CREATE INDEX edible_grain_by_age ON grain_lots(bank,deposited,id) WHERE remaining>0;
CREATE TABLE grain_movements(
    lot INTEGER NOT NULL REFERENCES grain_lots(id), year INTEGER NOT NULL,
    action TEXT NOT NULL CHECK(action IN ('released','spoiled','rotated')),
    quantity INTEGER NOT NULL CHECK(quantity>0), PRIMARY KEY(lot,year,action)
);
CREATE TABLE grain_bank_years(
    bank INTEGER NOT NULL REFERENCES grain_banks(settlement), year INTEGER NOT NULL,
    opening INTEGER NOT NULL, deposited INTEGER NOT NULL, spoiled INTEGER NOT NULL,
    released INTEGER NOT NULL, closing INTEGER NOT NULL,
    PRIMARY KEY(bank,year), CHECK(opening+deposited=spoiled+released+closing)
);
"""


def register(db, year):
    """Register.

    Parameters: db, year.
    """
    ready = db.execute('''SELECT
        s.id,
        s.capacity,
        e.treasury
    FROM settlements s
        JOIN settlement_economy e ON e.settlement=s.id JOIN councils c ON c.settlement=s.id
        WHERE s.population>=100 AND s.shortage=0 AND e.treasury>=30
          AND (c.policy='granaries' OR EXISTS (
            SELECT 1 FROM civic_facilities f WHERE f.settlement=s.id AND f.building='Granary' AND f.closed IS NULL))
          AND NOT EXISTS (SELECT 1 FROM grain_banks b WHERE b.settlement=s.id) ORDER BY s.id''').fetchall()
    for sid, capacity, funds in ready:
        cost = max(5, min(16, capacity // 38))
        db.execute('UPDATE settlement_economy SET treasury=treasury-? WHERE settlement=?', (cost, sid))
        db.execute('INSERT INTO grain_banks VALUES(?,?,?,?)',
                   (sid, year, max(16, capacity // 3), year))
        record(db, year, 'grain_bank_opened', None,
               f'Settlement #{sid} established a rotating grain bank')


def adjust_lot(db, year, identity, amount, action):
    """Adjust lot.

    Parameters: db, year, identity, amount, action.
    """
    db.execute('UPDATE grain_lots SET remaining=remaining-? WHERE id=?', (amount, identity))
    db.execute('INSERT INTO grain_movements VALUES(?,?,?,?)', (identity, year, action, amount))


def degrade(db, year, sid, wet, protection):
    """Degrade.

    Parameters: db, year, sid, wet, protection.
    """
    aged = db.execute('''SELECT
        id,
        deposited,
        remaining
    FROM grain_lots WHERE bank=? AND remaining>0
        AND deposited<=?-2 ORDER BY deposited,id''', (sid, year)).fetchall()
    spoiled = 0
    for identity, origin, volume in aged:
        age = year - origin
        rate = min(95, age * 6 + wet // 5 - protection // 6)
        loss = volume if age >= 15 else min(volume, max(0, volume * rate // 100))
        if loss:
            adjust_lot(db, year, identity, loss, 'spoiled')
            spoiled += loss
    return spoiled


def take(db, year, sid, expected, purpose, limit_age=None):
    """Take.

    Parameters: db, year, sid, expected, purpose, limit_age.
    """
    released = 0
    for identity, origin, volume in db.execute('''SELECT
        id,
        deposited,
        remaining
    FROM grain_lots
        WHERE bank=? AND remaining>0 AND (? IS NULL OR deposited<=?-?)
        ORDER BY deposited,id''', (sid, limit_age, year, limit_age)).fetchall():
        amount = min(expected - released, volume)
        if amount <= 0:
            break
        adjust_lot(db, year, identity, amount, purpose)
        released += amount
    return released


def step(db, year):
    """Step.

    Parameters: db, year.
    """
    register(db, year)
    banks = db.execute('''SELECT b.settlement,b.capacity,s.food,s.shortage,s.population,s.capacity,c.policy,
        coalesce(w.moisture,45),CASE WHEN o.slots>0 THEN g.condition ELSE 0 END,g.id
        FROM grain_banks b JOIN settlements s ON s.id=b.settlement JOIN councils c ON c.settlement=s.id
        LEFT JOIN town_climate w ON w.settlement=s.id
        LEFT JOIN civic_facilities g ON g.settlement=s.id AND g.building='Granary' AND g.closed IS NULL
        LEFT JOIN facility_operations o ON o.facility=g.id AND o.year=?
        ORDER BY b.settlement''', (year,)).fetchall()
    for sid, capacity, food, shortage, population, carrying, policy, moisture, granary, facility in banks:
        if facility is not None:
            from mandate_sim.economy import facility_access
            if not facility_access.decide(db, facility, 'storage protection', year, sid):
                granary = 0
        opening = db.execute(
            'SELECT coalesce(sum(remaining),0) FROM grain_lots WHERE bank=?', (sid,)).fetchone()[0]
        waste = degrade(db, year, sid, moisture, granary)
        issued = 0
        added = 0
        if shortage:
            issued = take(db, year, sid, shortage, 'released')
            if issued:
                db.execute('UPDATE settlements SET shortage=shortage-? WHERE id=?', (issued, sid))
                record(db, year, 'grain_bank_release', None,
                       f'Settlement #{sid} released {issued} grain units from storage')
            if shortage > issued and db.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='news_notices'"
            ).fetchone():
                from mandate_sim.society import news
                news.add_notice(db, year, sid, 'hazard',
                                f'Grain bank exhausted in settlement #{sid}; {shortage-issued} shortage unmet',
                                lifetime=3)
        elif food < population // 4 and opening > waste:
            issued = take(db, year, sid, max(0, population // 4 - food), 'rotated', limit_age=5)
            if issued:
                db.execute('UPDATE settlements SET food=food+? WHERE id=?', (issued, sid))
        else:
            available = max(0, capacity - opening + waste)
            surplus = max(0, food - population // 3)
            added = min(available, surplus // (2 if policy ==
                        'granaries' else 3), max(1, carrying // 12))
            if added:
                db.execute('UPDATE settlements SET food=food-? WHERE id=?', (added, sid))
                db.execute('INSERT INTO grain_lots(bank,deposited,original,remaining) VALUES(?,?,?,?)',
                           (sid, year, added, added))
        closing = opening + added - waste - issued
        db.execute('INSERT INTO grain_bank_years VALUES(?,?,?,?,?,?,?)',
                   (sid, year, opening, added, waste, issued, closing))
        db.execute('UPDATE grain_banks SET last_year=? WHERE settlement=?', (year, sid))


def inspect(db, sid):
    """Inspect.

    Parameters: db, sid.
    """
    row = db.execute(
        'SELECT opened,capacity,last_year FROM grain_banks WHERE settlement=?', (sid,)).fetchone()
    if not row:
        print('No grain bank for that settlement.')
        return
    print(f'Grain bank | opened {row[0]} | capacity {row[1]} | last accounted {row[2]}')
    for year, opening, stored, waste, released, remaining in db.execute('''SELECT
        year,
        opening,
        deposited,
        spoiled,
        released,
        closing
    FROM grain_bank_years WHERE bank=? ORDER BY year DESC LIMIT 15''', (sid,)):
        print(
            f'  Year {year} | opening {opening} | stored {stored} | spoiled {waste} | released {released} | remaining {remaining}')
