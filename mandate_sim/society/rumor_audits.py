"""Rumor verification audits separating circulating claims from live world state.

Implements Sections 029, 061, and 081 of the Mandate of Eternity specification:
- Logs `rumor_audit_logs` evaluating local claims (`alarm_rumor`,
  `famine_rumor`, `ration_rumor`) against authoritative `watch_alarms`,
  `granary_reserves`, and `drought_ration_logs` state.
- Distinguishes `confirmed`, `unverified`, and `debunked` outcomes explicitly.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE rumor_audit_logs(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    verifier INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    claim_kind TEXT NOT NULL CHECK(claim_kind IN ('alarm_rumor','famine_rumor','ration_rumor')),
    outcome TEXT NOT NULL CHECK(outcome IN ('confirmed','unverified','debunked'))
);
CREATE INDEX rum_al_by_site_yr ON rumor_audit_logs(settlement,year DESC,id DESC);
"""

CLAIMS = ('alarm_rumor', 'famine_rumor', 'ration_rumor')


@dataclass(frozen=True)
class RumorAuditEntry:
    """Compact summary of a rumor verification check."""
    claim_kind: str
    outcome: str


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _step_rumor_audits(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id').fetchall()
    has_alarm = _has_table(db, 'watch_alarms')
    has_granary = _has_table(db, 'granary_reserves')
    has_rat = _has_table(db, 'drought_ration_logs')
    for (site_id,) in sites:
        rng = rng_for(seed, 'rumor-audit', site_id, year)
        if rng.randrange(100) >= 24:
            continue
        ver = db.execute(
            """SELECT id,comprehension FROM people WHERE home=? AND death IS NULL AND birth<=? ORDER BY id ASC LIMIT 1""",
            (site_id, year - 16),
        ).fetchone()
        if not ver:
            continue
        pid, comp = ver
        claim = CLAIMS[rng.randrange(len(CLAIMS))]
        truth = False
        if claim == 'alarm_rumor' and has_alarm:
            truth = bool(
                db.execute(
                    "SELECT 1 FROM watch_alarms WHERE settlement=? AND year=? AND outcome='escalated' LIMIT 1",
                    (site_id, year),
                ).fetchone()
            )
        elif claim == 'famine_rumor' and has_granary:
            truth = bool(
                db.execute(
                    "SELECT 1 FROM granary_reserves WHERE settlement=? AND status='empty' LIMIT 1",
                    (site_id,),
                ).fetchone()
            )
        elif claim == 'ration_rumor' and has_rat:
            truth = bool(
                db.execute(
                    "SELECT 1 FROM drought_ration_logs WHERE settlement=? AND status IN ('active','exhausted') AND year BETWEEN ? AND ? LIMIT 1",
                (site_id, year - 1, year),
                ).fetchone()
            )
        if truth:
            outcome = 'confirmed' if comp >= 35 or rng.randrange(100) < 75 else 'unverified'
        else:
            outcome = 'debunked' if comp >= 45 or rng.randrange(100) < 62 else 'unverified'
        db.execute(
            '''INSERT INTO rumor_audit_logs(settlement,verifier,year,claim_kind,outcome)
               VALUES(?,?,?,?,?)''',
            (site_id, pid, year, claim, outcome),
        )


def step(world, year):
    if not rules.get(world.db, 'rumor-audits-enabled'):
        return
    _step_rumor_audits(world.db, year, world.seed)


def inspect(db, page=1):
    """Display rumor verification audits vs authoritative state."""
    for rid, site_id, pid, yr, claim, out in page_rows(
        db,
        '''SELECT id,settlement,verifier,year,claim_kind,outcome
           FROM rumor_audit_logs ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'RumorAudit #{rid} | site #{site_id} ver #{pid} yr {yr} | '
            f'{claim} ({out})'
        )
