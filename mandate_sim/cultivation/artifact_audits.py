"""Sect armory artifact condition and refinement upkeep audits.

Implements Sections 022, 056, and 098 of the Mandate of Eternity specification:
- Logs `artifact_audit_logs` recording integer integrity percentage (`0..100`)
  and armory standing (`tempered`, `worn`, `cracked`).
- Responds directly to `artifact_provenance_appraisals` flaw counts and
  `relic_audit_logs` integrity readings.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE artifact_audit_logs(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    refiner INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    integrity_pct INTEGER NOT NULL CHECK(integrity_pct BETWEEN 0 AND 100),
    status TEXT NOT NULL CHECK(status IN ('tempered','worn','cracked'))
);
CREATE INDEX af_al_by_site_yr ON artifact_audit_logs(settlement,year DESC,id DESC);
"""


@dataclass(frozen=True)
class ArtifactAuditEntry:
    """Compact summary of a sect armory artifact condition audit."""
    integrity_pct: int
    status: str


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _step_artifact_audits(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id').fetchall()
    has_app = _has_table(db, 'artifact_provenance_appraisals')
    has_rel = _has_table(db, 'relic_audit_logs')
    for (site_id,) in sites:
        rng = rng_for(seed, 'art-audit', site_id, year)
        if rng.randrange(100) >= 22:
            continue
        ref = db.execute(
            """SELECT id FROM people WHERE home=? AND death IS NULL AND birth<=? AND EXISTS(SELECT 1 FROM professions f WHERE f.person=people.id AND f.profession IN ('artisan')) ORDER BY comprehension DESC,id ASC LIMIT 1""",
            (site_id, year - 16),
        ).fetchone()
        if not ref:
            continue
        pid = ref[0]
        flawed = bool(
            has_app
            and db.execute(
                'SELECT 1 FROM artifact_provenance_appraisals WHERE settlement=? AND flaw_count>=3 AND year BETWEEN ? AND ? LIMIT 1',
                (site_id, year - 1, year),
            ).fetchone()
        )
        rel_low = bool(
            has_rel
            and db.execute(
                'SELECT 1 FROM relic_audit_logs WHERE settlement=? AND integrity_pct<50 AND year BETWEEN ? AND ? LIMIT 1',
                (site_id, year - 1, year),
            ).fetchone()
        )
        penalty = (20 if flawed else 0) + (22 if rel_low else 0)
        integ = max(5, min(100, 90 - rng.randrange(24) - penalty))
        if integ >= 68:
            status = 'tempered'
        elif integ >= 42:
            status = 'worn'
        else:
            status = 'cracked'
        db.execute(
            '''INSERT INTO artifact_audit_logs
               (settlement,refiner,year,integrity_pct,status)
               VALUES(?,?,?,?,?)''',
            (site_id, pid, year, integ, status),
        )


def step(world, year):
    if not rules.get(world.db, 'artifact-audits-enabled'):
        return
    _step_artifact_audits(world.db, year, world.seed)


def inspect(db, page=1):
    for aid, site, pid, yr, integ, status in page_rows(
        db,
        '''SELECT id,settlement,refiner,year,integrity_pct,status
           FROM artifact_audit_logs
           ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'ArtifactAudit #{aid} site #{site} refiner #{pid} yr {yr} '
            f'[{status}] | integrity {integ}%'
        )
