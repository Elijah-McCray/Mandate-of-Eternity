"""Ancestral tomb vigils, sealing ward upkeep, and spiritual residue checks.

Implements Sections 007, 071, and 092 of the Mandate of Eternity specification:
- Logs `tomb_watch_logs` tracking ward integrity (`0..100`), incense/oil upkeep
  spend, and tomb status (`tranquil`, `restless`, `breached`).
- Raises restlessness risk when local `relic_audit_logs` show cracked seals.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE tomb_watch_logs(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    keeper INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    ward_pct INTEGER NOT NULL CHECK(ward_pct BETWEEN 0 AND 100),
    incense_spent INTEGER NOT NULL CHECK(incense_spent>=0),
    status TEXT NOT NULL CHECK(status IN ('tranquil','restless','breached'))
);
CREATE INDEX twl_by_site_yr ON tomb_watch_logs(settlement,year DESC,id DESC);
"""


@dataclass(frozen=True)
class TombWatchEntry:
    """Compact summary of an annual ancestral tomb watch entry."""
    ward_pct: int
    incense_spent: int
    status: str


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _step_tombs(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id').fetchall()
    has_relics = _has_table(db, 'relic_audit_logs')
    for (site_id,) in sites:
        rng = rng_for(seed, 'tomb-watch', site_id, year)
        if rng.randrange(100) >= 22:
            continue
        keeper = db.execute(
            """SELECT id FROM people WHERE home=? AND death IS NULL AND birth<=? AND EXISTS(SELECT 1 FROM memberships m JOIN organizations o ON o.id=m.organization WHERE m.person=people.id AND m.kind='sect' AND o.kind='sect' AND o.dissolved IS NULL) ORDER BY id ASC LIMIT 1""",
            (site_id, year - 16),
        ).fetchone()
        if not keeper:
            continue
        pid = keeper[0]
        cracked = bool(
            has_relics
            and db.execute(
                "SELECT 1 FROM relic_audit_logs WHERE settlement=? AND status='cracked' AND year BETWEEN ? AND ? LIMIT 1",
                (site_id, year - 1, year),
            ).fetchone()
        )
        ward = max(5, min(100, 90 - rng.randrange(36) - (22 if cracked else 0)))
        if ward >= 70:
            status = 'tranquil'
            incense = 3 + rng.randrange(5)
        elif ward >= 40:
            status = 'restless'
            incense = 6 + rng.randrange(8)
        else:
            status = 'breached'
            incense = 10 + rng.randrange(12)
        db.execute(
            '''INSERT INTO tomb_watch_logs(settlement,keeper,year,ward_pct,incense_spent,status)
               VALUES(?,?,?,?,?,?)''',
            (site_id, pid, year, ward, incense, status),
        )


def step(world, year):
    if not rules.get(world.db, 'tomb-watches-enabled'):
        return
    _step_tombs(world.db, year, world.seed)


def inspect(db, page=1):
    """Display ancestral tomb vigils and ward integrity."""
    for tid, site_id, pid, yr, ward, inc, status in page_rows(
        db,
        '''SELECT id,settlement,keeper,year,ward_pct,incense_spent,status
           FROM tomb_watch_logs ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'TombWatch #{tid} | site #{site_id} keeper #{pid} yr {yr} | '
            f'ward={ward}% incense={inc} ({status})'
        )
