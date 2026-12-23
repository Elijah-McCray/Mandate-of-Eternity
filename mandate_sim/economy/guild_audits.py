"""Guild treasury solvency audits, reserve tracking, and default risk flags.

Implements Sections 025, 027, and 058 of the Mandate of Eternity specification:
- Logs `guild_audit_logs` recording integer reserve balance and solvency
  verdict (`solvent`, `strained`, `insolvent`).
- Responds directly to `guild_fine_logs` unpaid arrears and
  `guild_election_logs` contested races.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE guild_audit_logs(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    auditor INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    reserve_coin INTEGER NOT NULL CHECK(reserve_coin>=0),
    status TEXT NOT NULL CHECK(status IN ('solvent','strained','insolvent'))
);
CREATE INDEX ga_logs_by_site_yr ON guild_audit_logs(settlement,year DESC,id DESC);
"""


@dataclass(frozen=True)
class GuildAuditEntry:
    """Compact summary of a guild treasury solvency audit."""
    reserve_coin: int
    status: str


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _step_guild_audits(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id').fetchall()
    has_fines = _has_table(db, 'guild_fine_logs')
    has_elec = _has_table(db, 'guild_election_logs')
    for (site_id,) in sites:
        rng = rng_for(seed, 'guild-audit', site_id, year)
        if rng.randrange(100) >= 22:
            continue
        aud = db.execute(
            """SELECT id FROM people WHERE home=? AND death IS NULL AND birth<=? AND EXISTS(SELECT 1 FROM guild_members m JOIN guilds g ON g.id=m.guild WHERE m.person=people.id AND m.left IS NULL AND g.closed IS NULL AND g.settlement=people.home) ORDER BY id DESC LIMIT 1""",
            (site_id, year - 16),
        ).fetchone()
        if not aud:
            continue
        pid = aud[0]
        unpaid = bool(
            has_fines
            and db.execute(
                "SELECT 1 FROM guild_fine_logs WHERE settlement=? AND status='unpaid' AND year BETWEEN ? AND ? LIMIT 1",
                (site_id, year - 1, year),
            ).fetchone()
        )
        contested = bool(
            has_elec
            and db.execute(
                "SELECT 1 FROM guild_election_logs WHERE settlement=? AND outcome='contested' AND year BETWEEN ? AND ? LIMIT 1",
                (site_id, year - 1, year),
            ).fetchone()
        )
        if unpaid and contested:
            reserve = 0
            status = 'insolvent'
        elif unpaid or contested:
            reserve = 12 + rng.randrange(24)
            status = 'strained'
        else:
            reserve = 45 + rng.randrange(80)
            status = 'solvent'
        db.execute(
            '''INSERT INTO guild_audit_logs(settlement,auditor,year,reserve_coin,status)
               VALUES(?,?,?,?,?)''',
            (site_id, pid, year, reserve, status),
        )


def step(world, year):
    if not rules.get(world.db, 'guild-audits-enabled'):
        return
    _step_guild_audits(world.db, year, world.seed)


def inspect(db, page=1):
    """Display guild treasury solvency audits."""
    for aid, site_id, pid, yr, coin, status in page_rows(
        db,
        '''SELECT id,settlement,auditor,year,reserve_coin,status
           FROM guild_audit_logs ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'GuildAudit #{aid} | site #{site_id} auditor #{pid} yr {yr} | '
            f'reserve={coin} ({status})'
        )
