"""Guild charter compliance and governance standing audits.

Implements Sections 025, 058, and 075 of the Mandate of Eternity specification:
- Logs `guild_charter_audit_logs` recording integer compliance percentage
  (`0..100`) and guild standing (`good`, `probation`, `revoked`).
- Responds directly to `guild_audit_logs` insolvency and
  `guild_election_logs` contested/irregular outcomes.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE guild_charter_audit_logs(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    auditor INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    compliance_pct INTEGER NOT NULL CHECK(compliance_pct BETWEEN 0 AND 100),
    status TEXT NOT NULL CHECK(status IN ('good','probation','revoked'))
);
CREATE INDEX gc_al_by_site_yr ON guild_charter_audit_logs(settlement,year DESC,id DESC);
"""


@dataclass(frozen=True)
class GuildCharterAuditEntry:
    """Compact summary of a guild charter compliance audit."""
    compliance_pct: int
    status: str


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _step_guild_charter_audits(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id').fetchall()
    has_ga = _has_table(db, 'guild_audit_logs')
    has_ge = _has_table(db, 'guild_election_logs')
    for (site_id,) in sites:
        rng = rng_for(seed, 'gc-audit', site_id, year)
        if rng.randrange(100) >= 22:
            continue
        aud = db.execute(
            """SELECT id FROM people WHERE home=? AND death IS NULL AND birth<=? AND EXISTS(SELECT 1 FROM guild_members m JOIN guilds g ON g.id=m.guild WHERE m.person=people.id AND m.left IS NULL AND g.closed IS NULL AND g.settlement=people.home) ORDER BY id ASC LIMIT 1""",
            (site_id, year - 16),
        ).fetchone()
        if not aud:
            continue
        pid = aud[0]
        insolv = bool(
            has_ga
            and db.execute(
                "SELECT 1 FROM guild_audit_logs WHERE settlement=? AND status='insolvent' AND year BETWEEN ? AND ? LIMIT 1",
                (site_id, year - 1, year),
            ).fetchone()
        )
        disp = bool(
            has_ge
            and db.execute(
                "SELECT 1 FROM guild_election_logs WHERE settlement=? AND outcome<>'elected' AND year BETWEEN ? AND ? LIMIT 1",
                (site_id, year - 1, year),
            ).fetchone()
        )
        penalty = (24 if insolv else 0) + (20 if disp else 0)
        comp = max(5, min(100, 90 - rng.randrange(24) - penalty))
        if comp >= 68:
            status = 'good'
        elif comp >= 42:
            status = 'probation'
        else:
            status = 'revoked'
        db.execute(
            '''INSERT INTO guild_charter_audit_logs
               (settlement,auditor,year,compliance_pct,status)
               VALUES(?,?,?,?,?)''',
            (site_id, pid, year, comp, status),
        )


def step(world, year):
    if not rules.get(world.db, 'guild-charter-audits-enabled'):
        return
    _step_guild_charter_audits(world.db, year, world.seed)


def inspect(db, page=1):
    for aid, site, pid, yr, comp, status in page_rows(
        db,
        '''SELECT id,settlement,auditor,year,compliance_pct,status
           FROM guild_charter_audit_logs
           ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'GuildCharter #{aid} site #{site} auditor #{pid} yr {yr} '
            f'[{status}] | compliance {comp}%'
        )
