"""Host-funded support for displaced households that remain after an evacuation."""

from mandate_sim.world.civilization import record


SCHEMA = """
CREATE TABLE resettlement_awards(
    placement INTEGER PRIMARY KEY REFERENCES evacuation_placements(id),
    opened INTEGER NOT NULL, expires INTEGER NOT NULL, entitlement INTEGER NOT NULL CHECK(entitlement>0),
    paid INTEGER NOT NULL DEFAULT 0 CHECK(paid BETWEEN 0 AND entitlement),
    closed INTEGER, outcome TEXT CHECK(outcome IN ('paid','expired','moved','dissolved')),
    CHECK(expires>=opened), CHECK((closed IS NULL)=(outcome IS NULL)),
    CHECK(outcome IS NOT 'paid' OR paid=entitlement)
);
CREATE INDEX open_resettlement_awards ON resettlement_awards(opened,placement) WHERE closed IS NULL;
CREATE TABLE resettlement_payments(
    placement INTEGER NOT NULL REFERENCES resettlement_awards(placement),
    year INTEGER NOT NULL, funds INTEGER NOT NULL CHECK(funds>0),
    PRIMARY KEY(placement,year)
);
"""


def recipients(db, year):
    """Recipients.

    Parameters: db, year.
    """
    return db.execute('''SELECT e.id,e.household,e.host,h.steward,count(m.person) people,
        sum(?-p.birth<12 OR ?-p.birth>=65) dependents
        FROM evacuation_placements e JOIN households h ON h.id=e.household
        JOIN household_members m ON m.household=h.id AND m.departed IS NULL
        JOIN people p ON p.id=m.person AND p.death IS NULL AND p.home=e.host
        WHERE e.outcome='resettled' AND e.ended BETWEEN ?-2 AND ?
          AND h.home=e.host AND h.dissolved IS NULL
          AND NOT EXISTS (SELECT 1 FROM resettlement_awards a WHERE a.placement=e.id)
        GROUP BY e.id ORDER BY e.ended,dependents DESC,e.id''', (year, year, year, year)).fetchall()


def open_awards(db, year):
    """Open awards.

    Parameters: db, year.
    """
    for placement, hid, host, steward, people, dependents in recipients(db, year):
        amount = min(24, 4 + people * 2 + dependents * 2)
        db.execute('INSERT INTO resettlement_awards(placement,opened,expires,entitlement) VALUES(?,?,?,?)',
                   (placement, year, year + 3, amount))
        record(db, year, 'resettlement_award', steward,
               f'Settlement #{host} approved up to {amount} in resettlement support for household #{hid}')


def pending(db, year):
    """Pending.

    Parameters: db, year.
    """
    return db.execute('''SELECT a.placement,e.household,e.host,h.home,h.steward,h.dissolved,
        a.expires,a.entitlement-a.paid,s.shortage,
        (SELECT count(*) FROM household_members m JOIN people p ON p.id=m.person
            WHERE m.household=h.id AND m.departed IS NULL AND p.death IS NULL AND p.home=e.host
              AND (?-p.birth<12 OR ?-p.birth>=65)) dependents
        FROM resettlement_awards a JOIN evacuation_placements e ON e.id=a.placement
        JOIN households h ON h.id=e.household JOIN settlements s ON s.id=e.host
        WHERE a.closed IS NULL AND NOT EXISTS (
            SELECT 1 FROM resettlement_payments q WHERE q.placement=a.placement AND q.year=?)
        ORDER BY e.host,dependents DESC,a.opened,a.placement''', (year, year, year)).fetchall()


def closure_reason(year, expires, home, host, dissolved):
    """Closure reason.

    Parameters: year, expires, home, host, dissolved.
    """
    if dissolved is not None:
        return 'dissolved'
    if home != host:
        return 'moved'
    return 'expired' if year > expires else None


def close(db, placement, year, outcome):
    """Close.

    Parameters: db, placement, year, outcome.
    """
    db.execute('UPDATE resettlement_awards SET closed=?,outcome=? WHERE placement=?',
               (year, outcome, placement))


def allowance(db, host):
    """Allowance.

    Parameters: db, host.
    """
    row = db.execute('''SELECT
        e.treasury,
        s.population,
        s.shortage
    FROM settlement_economy e
        JOIN settlements s ON s.id=e.settlement WHERE e.settlement=?''', (host,)).fetchone()
    if row is None or row[2]:
        return 0
    treasury, population, _ = row
    return min(28, max(0, treasury - 15) // 3, max(6, population // 60))


def pay(db, year, placement, hid, host, steward, remaining, funds):
    """Pay.

    Parameters: db, year, placement, hid, host, steward, remaining, funds.
    """
    db.execute('UPDATE settlement_economy SET treasury=treasury-? WHERE settlement=?', (funds, host))
    db.execute('UPDATE households SET savings=savings+? WHERE id=?', (funds, hid))
    db.execute('INSERT INTO resettlement_payments VALUES(?,?,?)', (placement, year, funds))
    db.execute('UPDATE resettlement_awards SET paid=paid+? WHERE placement=?', (funds, placement))
    if funds == remaining:
        close(db, placement, year, 'paid')
    record(db, year, 'resettlement_installment', steward,
           f'Household #{hid} received {funds} in resettlement support from settlement #{host}')


def step(db, year):
    """Step.

    Parameters: db, year.
    """
    open_awards(db, year)
    budgets = {}
    for placement, hid, host, home, steward, dissolved, expires, remaining, shortage, dependents in pending(db, year):
        outcome = closure_reason(year, expires, home, host, dissolved)
        if outcome is not None:
            close(db, placement, year, outcome)
            continue
        if shortage:
            continue
        if host not in budgets:
            budgets[host] = allowance(db, host)
        funds = min(remaining, 6 + dependents * 2, budgets[host])
        if funds <= 0:
            continue
        pay(db, year, placement, hid, host, steward, remaining, funds)
        budgets[host] -= funds


def inspect(db, town):
    """Inspect.

    Parameters: db, town.
    """
    for placement, hid, host, opened, expires, entitlement, paid, outcome in db.execute('''SELECT
        a.placement,
        e.household,
        e.host,
        a.opened,
        a.expires,
        a.entitlement,
        a.paid,
        a.outcome
    FROM resettlement_awards a JOIN evacuation_placements e ON e.id=a.placement
        JOIN disasters d ON d.id=e.disaster WHERE e.host=? OR d.settlement=?
        ORDER BY a.opened DESC,a.placement DESC LIMIT 25''', (town, town)):
        status = outcome or f'open through {expires}'
        print(f'Placement #{placement} | household #{hid} in settlement #{host} | opened {opened}'
              f' | {paid}/{entitlement} paid | {status}')
