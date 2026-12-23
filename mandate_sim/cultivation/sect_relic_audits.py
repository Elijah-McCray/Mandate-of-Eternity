"""Sect ancestral relic custody audits, seal integrity, and upkeep ledgers.

Implements Sections 022, 056, and 075 of the Mandate of Eternity specification:
- Logs `relic_audit_logs` recording integer seal integrity (`0..100`), upkeep
  spend, and custody status (`sealed`, `worn`, `cracked`).
- Raises wear risk when local `watch_alarms` escalated or `climate_year_states`
  recorded harsh regimes.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE relic_audit_logs(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    custodian INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    relic_kind TEXT NOT NULL CHECK(relic_kind IN ('ancestral_seal','dao_bell','founder_tablet','jade_banner')),
    integrity_pct INTEGER NOT NULL CHECK(integrity_pct BETWEEN 0 AND 100),
    upkeep_spent INTEGER NOT NULL CHECK(upkeep_spent>=0),
    status TEXT NOT NULL CHECK(status IN ('sealed','worn','cracked'))
);
CREATE INDEX ral_by_site_yr ON relic_audit_logs(settlement,year DESC,id DESC);
"""

RELICS = ('ancestral_seal', 'dao_bell', 'founder_tablet', 'jade_banner')


@dataclass(frozen=True)
class RelicAuditEntry:
    """Compact summary of a sect relic custody inspection."""
    relic_kind: str
    integrity_pct: int
    status: str


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _step_relics(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id').fetchall()
    has_alarms = _has_table(db, 'watch_alarms')
    has_clim = _has_table(db, 'climate_year_states')
    for (site_id,) in sites:
        rng = rng_for(seed, 'relic-audit', site_id, year)
        if rng.randrange(100) >= 22:
            continue
        cust = db.execute(
            """SELECT id FROM people WHERE home=? AND death IS NULL AND birth<=? AND EXISTS(SELECT 1 FROM memberships m JOIN organizations o ON o.id=m.organization WHERE m.person=people.id AND m.kind='sect' AND o.kind='sect' AND o.dissolved IS NULL) ORDER BY id ASC LIMIT 1""",
            (site_id, year - 16),
        ).fetchone()
        if not cust:
            continue
        pid = cust[0]
        stress = 0
        if has_alarms and db.execute(
            "SELECT 1 FROM watch_alarms WHERE settlement=? AND year=? AND outcome='escalated' LIMIT 1",
            (site_id, year),
        ).fetchone():
            stress += 16
        if has_clim and db.execute(
            "SELECT 1 FROM climate_year_states WHERE settlement=? AND year=? AND regime IN ('monsoon','frost')",
            (site_id, year),
        ).fetchone():
            stress += 10
        integrity = max(5, min(100, 92 - rng.randrange(32) - stress))
        if integrity >= 75:
            status = 'sealed'
            upkeep = 3 + rng.randrange(5)
        elif integrity >= 45:
            status = 'worn'
            upkeep = 8 + rng.randrange(10)
        else:
            status = 'cracked'
            upkeep = 14 + rng.randrange(12)
        db.execute(
            '''INSERT INTO relic_audit_logs(settlement,custodian,year,relic_kind,integrity_pct,upkeep_spent,status)
               VALUES(?,?,?,?,?,?,?)''',
            (site_id, pid, year, RELICS[rng.randrange(len(RELICS))], integrity, upkeep, status),
        )


def step(world, year):
    if not rules.get(world.db, 'relic-audits-enabled'):
        return
    _step_relics(world.db, year, world.seed)


def inspect(db, page=1):
    """Display sect ancestral relic audits and seal integrity."""
    for rid, site_id, pid, yr, kind, integ, upkeep, status in page_rows(
        db,
        '''SELECT id,settlement,custodian,year,relic_kind,integrity_pct,upkeep_spent,status
           FROM relic_audit_logs ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'RelicAudit #{rid} | site #{site_id} cust #{pid} yr {yr} | '
            f'{kind} integrity={integ}% upkeep={upkeep} ({status})'
        )
