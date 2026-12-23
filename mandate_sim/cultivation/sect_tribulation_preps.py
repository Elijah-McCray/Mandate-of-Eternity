"""Tribulation preparation checklists combining array, talisman, and pill readiness.

Implements Sections 013, 045, and 048 of the Mandate of Eternity specification:
- Logs `tribulation_prep_logs` scoring cultivator readiness (`0..100`) from
  live `formation_calibrations`, `talisman_qa_tests`, and `pill_audit_logs`.
- Classifies preparation outcome as `ready`, `partial`, or `exposed`.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE tribulation_prep_logs(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    cultivator INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    readiness_pct INTEGER NOT NULL CHECK(readiness_pct BETWEEN 0 AND 100),
    status TEXT NOT NULL CHECK(status IN ('ready','partial','exposed'))
);
CREATE INDEX tpl_by_site_yr ON tribulation_prep_logs(settlement,year DESC,id DESC);
"""


@dataclass(frozen=True)
class TribulationPrepEntry:
    """Compact summary of a cultivator tribulation preparation check."""
    readiness_pct: int
    status: str


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _step_tribulation_preps(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id').fetchall()
    has_form = _has_table(db, 'formation_calibrations')
    has_tal = _has_table(db, 'talisman_qa_tests')
    has_pill = _has_table(db, 'pill_audit_logs')
    for (site_id,) in sites:
        rng = rng_for(seed, 'trib-prep', site_id, year)
        if rng.randrange(100) >= 22:
            continue
        cult = db.execute(
            """SELECT id,comprehension FROM people WHERE home=? AND death IS NULL AND birth<=? AND EXISTS(SELECT 1 FROM memberships m JOIN organizations o ON o.id=m.organization WHERE m.person=people.id AND m.kind='sect' AND o.kind='sect' AND o.dissolved IS NULL) AND (people.realm>0 OR EXISTS(SELECT 1 FROM path_practitioners p WHERE p.person=people.id)) ORDER BY id DESC LIMIT 1""",
            (site_id, year - 16),
        ).fetchone()
        if not cult:
            continue
        pid, comp = cult
        score = 24 + min(22, comp // 4) + rng.randrange(18)
        if has_form and db.execute(
            "SELECT 1 FROM formation_calibrations WHERE settlement=? AND outcome='tuned' AND year BETWEEN ? AND ? LIMIT 1",
                (site_id, year - 1, year),
        ).fetchone():
            score += 14
        if has_tal and db.execute(
            "SELECT 1 FROM talisman_qa_tests WHERE settlement=? AND outcome='stable' AND year BETWEEN ? AND ? LIMIT 1",
                (site_id, year - 1, year),
        ).fetchone():
            score += 12
        if has_pill and db.execute(
            "SELECT 1 FROM pill_audit_logs WHERE settlement=? AND verdict='pure' AND year BETWEEN ? AND ? LIMIT 1",
                (site_id, year - 1, year),
        ).fetchone():
            score += 12
        score = max(0, min(100, score))
        if score >= 70:
            status = 'ready'
        elif score >= 44:
            status = 'partial'
        else:
            status = 'exposed'
        db.execute(
            '''INSERT INTO tribulation_prep_logs(settlement,cultivator,year,readiness_pct,status)
               VALUES(?,?,?,?,?)''',
            (site_id, pid, year, score, status),
        )


def step(world, year):
    if not rules.get(world.db, 'tribulation-preps-enabled'):
        return
    _step_tribulation_preps(world.db, year, world.seed)


def inspect(db, page=1):
    """Display cultivator tribulation preparation checklists."""
    for tid, site_id, pid, yr, ready, status in page_rows(
        db,
        '''SELECT id,settlement,cultivator,year,readiness_pct,status
           FROM tribulation_prep_logs ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'TribPrep #{tid} | site #{site_id} cult #{pid} yr {yr} | '
            f'readiness={ready}% ({status})'
        )
