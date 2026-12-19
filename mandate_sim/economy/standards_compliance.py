"""Production network quality audits and trade-charter compliance scoring.

Implements Section 107 of the Mandate of Eternity specification:
- Periodically audits settlement workshops (`paper_mills`, `kiln_works`,
  `dye_works`, `silk_looms`, `craft_orders`) against charter quality baselines.
- Records compliance score, defect flags, and certification tier per settlement.
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE charter_compliance_audits(
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    year INTEGER NOT NULL,
    workshops_checked INTEGER NOT NULL CHECK(workshops_checked>=0),
    mean_quality INTEGER NOT NULL CHECK(mean_quality BETWEEN 0 AND 100),
    defects_flagged INTEGER NOT NULL DEFAULT 0 CHECK(defects_flagged>=0),
    tier TEXT NOT NULL CHECK(tier IN ('certified','standard','probation','noncompliant')),
    PRIMARY KEY(settlement,year)
);
CREATE INDEX charter_audit_by_year ON charter_compliance_audits(year DESC,tier);
"""


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def step_compliance(db, year):
    """Run biennial quality-charter compliance audits across settlements."""
    if year % 2 != 0:
        return
    sites = db.execute('SELECT id FROM settlements ORDER BY id').fetchall()
    for (site,) in sites:
        qualities = []
        defects = 0
        checks = (
            ('paper_mills', 'quality', "settlement=? AND status<>'closed'"),
            ('kiln_works', 'quality', "settlement=? AND status<>'closed'"),
            ('dye_works', 'fastness', "settlement=? AND status<>'closed'"),
            ('silk_looms', 'fineness', "settlement=? AND status<>'closed'"),
        )
        for table, col, where in checks:
            if not _has_table(db, table):
                continue
            row = db.execute(f'SELECT {col} FROM {table} WHERE {where}', (site,)).fetchone()
            if row and row[0] is not None:
                qualities.append(row[0])
                if row[0] < 40:
                    defects += 1
        if _has_table(db, 'craft_orders'):
            row = db.execute(
                '''SELECT count(*),coalesce(avg(quality_score),0),
                          coalesce(sum(CASE WHEN grade IN ('flawed','rejected') THEN 1 ELSE 0 END),0)
                   FROM craft_orders WHERE settlement=? AND status='completed' ''',
                (site,),
            ).fetchone()
            if row and row[0]:
                qualities.append(row[1])
                defects += row[2] or 0
        if not qualities:
            continue
        mean_q = max(0, min(100, int(round(sum(qualities) / len(qualities)))))
        if defects >= 3 or mean_q < 35:
            tier = 'noncompliant'
        elif defects >= 1 or mean_q < 52:
            tier = 'probation'
        elif mean_q >= 74:
            tier = 'certified'
        else:
            tier = 'standard'
        db.execute(
            '''INSERT INTO charter_compliance_audits
               (settlement,year,workshops_checked,mean_quality,defects_flagged,tier)
               VALUES(?,?,?,?,?,?)
               ON CONFLICT(settlement,year) DO UPDATE SET
                 workshops_checked=excluded.workshops_checked,
                 mean_quality=excluded.mean_quality,
                 defects_flagged=excluded.defects_flagged,
                 tier=excluded.tier''',
            (site, year, len(qualities), mean_q, defects, tier),
        )


def step(world, year):
    if not rules.get(world.db, 'standards-compliance-enabled'):
        return
    step_compliance(world.db, year)


def inspect(db, page=1):
    for site, yr, cnt, mean_q, defs, tier in page_rows(
        db,
        '''SELECT settlement,year,workshops_checked,mean_quality,defects_flagged,tier
           FROM charter_compliance_audits ORDER BY year DESC,mean_quality DESC,settlement''',
        (),
        page,
    ):
        print(
            f'Site #{site} yr {yr} [{tier}] | {cnt} checked '
            f'| mean Q{mean_q} | {defs} defects'
        )
