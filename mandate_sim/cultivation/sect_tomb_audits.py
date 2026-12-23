"""Ancestral tomb seal integrity and spirit-residue containment audits.

Implements Sections 019, 048, and 092 of the Mandate of Eternity specification:
- Logs `tomb_audit_logs` recording integer seal integrity percentage (`0..100`)
  and tomb standing (`sealed`, `restless`, `breached`).
- Responds directly to `tomb_watch_logs` restless/breached entries and
  `relic_audit_logs` cracked seals.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE tomb_audit_logs(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    warden INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    seal_pct INTEGER NOT NULL CHECK(seal_pct BETWEEN 0 AND 100),
    status TEXT NOT NULL CHECK(status IN ('sealed','restless','breached'))
);
CREATE INDEX tb_al_by_site_yr ON tomb_audit_logs(settlement,year DESC,id DESC);
"""


@dataclass(frozen=True)
class TombAuditEntry:
    """Compact summary of an ancestral tomb seal audit."""
    seal_pct: int
    status: str


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _step_tomb_audits(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id').fetchall()
    has_tw = _has_table(db, 'tomb_watch_logs')
    has_rl = _has_table(db, 'relic_audit_logs')
    for (site_id,) in sites:
        rng = rng_for(seed, 'tb-audit', site_id, year)
        if rng.randrange(100) >= 22:
            continue
        wd = db.execute(
            """SELECT id FROM people WHERE home=? AND death IS NULL AND birth<=? AND EXISTS(SELECT 1 FROM memberships m JOIN organizations o ON o.id=m.organization WHERE m.person=people.id AND m.kind='sect' AND o.kind='sect' AND o.dissolved IS NULL) ORDER BY realm DESC,id ASC LIMIT 1""",
            (site_id, year - 16),
        ).fetchone()
        if not wd:
            continue
        pid = wd[0]
        tw_bad = bool(
            has_tw
            and db.execute(
                "SELECT 1 FROM tomb_watch_logs WHERE settlement=? AND status IN ('restless','breached') AND year BETWEEN ? AND ? LIMIT 1",
                (site_id, year - 1, year),
            ).fetchone()
        )
        rl_bad = bool(
            has_rl
            and db.execute(
                "SELECT 1 FROM relic_audit_logs WHERE settlement=? AND status='cracked' AND year BETWEEN ? AND ? LIMIT 1",
                (site_id, year - 1, year),
            ).fetchone()
        )
        penalty = (22 if tw_bad else 0) + (20 if rl_bad else 0)
        seal = max(5, min(100, 90 - rng.randrange(24) - penalty))
        if seal >= 68:
            status = 'sealed'
        elif seal >= 42:
            status = 'restless'
        else:
            status = 'breached'
        db.execute(
            '''INSERT INTO tomb_audit_logs
               (settlement,warden,year,seal_pct,status)
               VALUES(?,?,?,?,?)''',
            (site_id, pid, year, seal, status),
        )


def step(world, year):
    if not rules.get(world.db, 'tomb-audits-enabled'):
        return
    _step_tomb_audits(world.db, year, world.seed)


def inspect(db, page=1):
    for aid, site, pid, yr, seal, status in page_rows(
        db,
        '''SELECT id,settlement,warden,year,seal_pct,status
           FROM tomb_audit_logs
           ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'TombAudit #{aid} site #{site} warden #{pid} yr {yr} '
            f'[{status}] | seal {seal}%'
        )
