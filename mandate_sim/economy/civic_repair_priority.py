"""Prioritize civic maintenance when facilities compete for limited town supplies."""

from dataclasses import dataclass


SCHEMA = """
CREATE TABLE civic_repair_decisions(
    facility INTEGER NOT NULL REFERENCES civic_facilities(id), year INTEGER NOT NULL,
    priority INTEGER NOT NULL CHECK(priority>=0), reason TEXT NOT NULL,
    condition_before INTEGER NOT NULL CHECK(condition_before BETWEEN 0 AND 100),
    condition_after INTEGER NOT NULL CHECK(condition_after BETWEEN 0 AND 100),
    outcome TEXT NOT NULL CHECK(outcome IN ('standard','reserve','deferred','closed')),
    PRIMARY KEY(facility,year)
);
"""


POLICY_FACILITIES = {
    'granaries': 'Granary', 'roads': 'Waystation', 'clinics': 'Dispensary', 'workshops': 'Trade School',
}
HAZARD_FACILITIES = {
    'flood': ('Granary', 'Waystation'), 'wildfire': ('Dispensary', 'Waystation'),
    'cold snap': ('Dispensary',), 'drought': ('Granary',),
}


@dataclass(frozen=True)
class Assessment:
    """Assessment data and behavior."""
    facility: int
    town: int
    building: str
    condition: int
    priority: int
    reason: str


def assess(facility, town, building, condition, damage, shortage, policy, hazard):
    """Assess.

    Parameters: facility, town, building, condition, damage, shortage, policy, hazard.
    """
    state = max(0, condition - 3 - 2 * damage - int(shortage > 0))
    priority = 100 - state
    reasons = ['condition']
    if state < 25:
        priority += 45
        reasons.append('near failure')
    if POLICY_FACILITIES.get(policy) == building:
        priority += 15
        reasons.append('council policy')
    if shortage and building in ('Granary', 'Dispensary'):
        priority += 24
        reasons.append('food shortage')
    if building in HAZARD_FACILITIES.get(hazard, ()):
        priority += 22
        reasons.append(f'active {hazard}')
    return Assessment(facility, town, building, state, priority, ', '.join(reasons))


def ranked(db, year):
    """Ranked.

    Parameters: db, year.
    """
    rows = db.execute('''SELECT f.id,f.settlement,f.building,f.condition,coalesce(y.damage,0),
        s.shortage,c.policy,d.kind FROM civic_facilities f JOIN settlements s ON s.id=f.settlement
        LEFT JOIN councils c ON c.settlement=s.id
        LEFT JOIN climate_years y ON y.settlement=s.id AND y.year=?
        LEFT JOIN disasters d ON d.id=y.disaster
        WHERE f.opened<? AND f.closed IS NULL''', (year, year))
    return sorted((assess(*row) for row in rows), key=lambda item: (item.town, -item.priority, item.facility))


def note(db, year, item, outcome, state):
    """Note.

    Parameters: db, year, item, outcome, state.
    """
    db.execute('INSERT INTO civic_repair_decisions VALUES(?,?,?,?,?,?,?)',
               (item.facility, year, item.priority, item.reason, item.condition, state, outcome))


def inspect(db, town):
    """Inspect.

    Parameters: db, town.
    """
    for year, facility, priority, reason, before, after, outcome in db.execute('''SELECT
        d.year,
        d.facility,
        d.priority,
        d.reason,
        d.condition_before,
        d.condition_after,
        d.outcome
    FROM civic_repair_decisions d JOIN civic_facilities f ON f.id=d.facility
        WHERE f.settlement=? ORDER BY d.year DESC,d.priority DESC,d.facility LIMIT 12''', (town,)):
        print(f'  Year {year} | facility #{facility} | {outcome} | condition {before} to {after}'
              f' | priority {priority} from {reason}')
