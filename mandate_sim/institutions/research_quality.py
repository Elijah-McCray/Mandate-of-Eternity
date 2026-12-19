"""Research rigor, peer-replication tracking, and transmission efficiency ledger.

Implements Section 069 of the Mandate of Eternity specification:
- Evaluates institutional research quality annually per settlement across
  `formula_experiments`, `technique_drafts`, `archive_catalogs`, and
  `calibration_summaries`.
- Computes normalized rigor and transmission efficiency scores (0..100).
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE research_quality_reports(
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    year INTEGER NOT NULL,
    experiments_logged INTEGER NOT NULL CHECK(experiments_logged>=0),
    drafts_adopted INTEGER NOT NULL CHECK(drafts_adopted>=0),
    rigor_score INTEGER NOT NULL CHECK(rigor_score BETWEEN 0 AND 100),
    transmission_score INTEGER NOT NULL CHECK(transmission_score BETWEEN 0 AND 100),
    tier TEXT NOT NULL CHECK(tier IN ('leading','sound','emerging','stagnant')),
    PRIMARY KEY(settlement,year)
);
CREATE INDEX res_qual_by_year ON research_quality_reports(year DESC,tier);
"""


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def step_research_quality(db, year):
    """Score settlement research rigor and transmission every 2 years."""
    if year % 2 != 0:
        return
    sites = db.execute('SELECT id FROM settlements ORDER BY id LIMIT 20').fetchall()
    for (site,) in sites:
        exp_cnt = 0
        pur_avg = 50
        if _has_table(db, 'formula_experiments'):
            row = db.execute(
                'SELECT count(*),coalesce(avg(purity),50) FROM formula_experiments WHERE settlement=?',
                (site,),
            ).fetchone()
            exp_cnt = row[0] if row else 0
            pur_avg = int(round(row[1])) if row else 50

        adopted = 0
        if _has_table(db, 'technique_drafts'):
            adopted = db.execute(
                "SELECT count(*) FROM technique_drafts WHERE settlement=? AND status='adopted'",
                (site,),
            ).fetchone()[0]

        brier_bonus = 0
        if _has_table(db, 'calibration_summaries'):
            row = db.execute(
                'SELECT mean_brier FROM calibration_summaries WHERE settlement=?', (site,)
            ).fetchone()
            if row:
                brier_bonus = max(0, (3500 - row[0]) // 200)

        trans_parts = []
        if _has_table(db, 'archive_catalogs'):
            row = db.execute(
                "SELECT avg(accuracy) FROM archive_catalogs WHERE settlement=? AND status<>'lost'",
                (site,),
            ).fetchone()
            if row and row[0] is not None:
                trans_parts.append(row[0])
        if _has_table(db, 'scripture_editions'):
            row = db.execute(
                "SELECT avg(fidelity) FROM scripture_editions WHERE settlement=? AND status IN ('canonical','usable')",
                (site,),
            ).fetchone()
            if row and row[0] is not None:
                trans_parts.append(row[0])
        if _has_table(db, 'reading_circles'):
            if db.execute(
                "SELECT 1 FROM reading_circles WHERE settlement=? AND status='active' LIMIT 1",
                (site,),
            ).fetchone():
                trans_parts.append(72)
        if _has_table(db, 'paper_mills'):
            row = db.execute(
                "SELECT quality FROM paper_mills WHERE settlement=? AND status='active'",
                (site,),
            ).fetchone()
            if row:
                trans_parts.append(row[0])

        rigor = max(0, min(100, (pur_avg // 2) + min(24, exp_cnt * 4) + min(18, adopted * 6) + brier_bonus))
        trans = max(0, min(100, int(round(sum(trans_parts) / len(trans_parts))) if trans_parts else 40))

        avg = (rigor + trans) // 2
        if avg >= 74:
            tier = 'leading'
        elif avg >= 54:
            tier = 'sound'
        elif avg >= 34:
            tier = 'emerging'
        else:
            tier = 'stagnant'

        db.execute(
            '''INSERT INTO research_quality_reports
               (settlement,year,experiments_logged,drafts_adopted,rigor_score,transmission_score,tier)
               VALUES(?,?,?,?,?,?,?)
               ON CONFLICT(settlement,year) DO UPDATE SET
                 experiments_logged=excluded.experiments_logged,
                 drafts_adopted=excluded.drafts_adopted,
                 rigor_score=excluded.rigor_score,
                 transmission_score=excluded.transmission_score,
                 tier=excluded.tier''',
            (site, year, exp_cnt, adopted, rigor, trans, tier),
        )


def step(world, year):
    if not rules.get(world.db, 'research-quality-enabled'):
        return
    step_research_quality(world.db, year)


def inspect(db, page=1):
    for site, yr, exp, ado, rig, trans, tier in page_rows(
        db,
        '''SELECT settlement,year,experiments_logged,drafts_adopted,
                  rigor_score,transmission_score,tier
           FROM research_quality_reports ORDER BY year DESC,rigor_score DESC,settlement''',
        (),
        page,
    ):
        print(
            f'Site #{site} yr {yr} [{tier}] | rigor {rig}% trans {trans}% '
            f'| {exp} exp, {ado} adopted'
        )
