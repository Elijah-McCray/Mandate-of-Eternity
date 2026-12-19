"""Institutional governance scorecards, succession readiness, and stability log.

Implements Section 059 of the Mandate of Eternity specification:
- Evaluates living organizations annually across leadership stability,
  archive curation, infirmary readiness, watch security, and tribunal trust.
- Tracks succession readiness and flags governance risk before collapse.
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE org_governance_snapshots(
    organization INTEGER NOT NULL REFERENCES organizations(id),
    year INTEGER NOT NULL,
    home_site INTEGER NOT NULL REFERENCES settlements(id),
    member_count INTEGER NOT NULL CHECK(member_count>=0),
    succession_readiness INTEGER NOT NULL CHECK(succession_readiness BETWEEN 0 AND 100),
    institution_score INTEGER NOT NULL CHECK(institution_score BETWEEN 0 AND 100),
    stability TEXT NOT NULL CHECK(stability IN ('secure','steady','fragile','critical')),
    PRIMARY KEY(organization,year)
);
CREATE INDEX org_gov_by_year ON org_governance_snapshots(year DESC,stability);
"""


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _institution_score(db, oid, site):
    scores = []
    if _has_table(db, 'sect_infirmaries'):
        row = db.execute(
            'SELECT readiness FROM sect_infirmaries WHERE organization=?', (oid,)
        ).fetchone()
        if row:
            scores.append(row[0])
    if _has_table(db, 'archive_catalogs'):
        row = db.execute(
            "SELECT avg(accuracy) FROM archive_catalogs WHERE settlement=? AND status<>'lost'",
            (site,),
        ).fetchone()
        if row and row[0] is not None:
            scores.append(row[0])
    if _has_table(db, 'watch_garrisons'):
        row = db.execute(
            "SELECT readiness FROM watch_garrisons WHERE settlement=? AND status<>'disbanded'",
            (site,),
        ).fetchone()
        if row:
            scores.append(row[0])
    if _has_table(db, 'tribunal_benches'):
        row = db.execute(
            "SELECT trust FROM tribunal_benches WHERE settlement=? AND status<>'suspended'",
            (site,),
        ).fetchone()
        if row:
            scores.append(row[0])
    score = int(round(sum(scores) / len(scores))) if scores else 55
    if _has_table(db, 'household_budgets'):
        dist = db.execute(
            "SELECT count(*) FROM household_budgets WHERE settlement=? AND solvency='distressed'",
            (site,),
        ).fetchone()[0]
        if dist:
            score = max(0, score - min(18, dist * 4))
    if _has_table(db, 'market_price_indices'):
        scarce = db.execute(
            '''SELECT count(*) FROM market_price_indices
               WHERE settlement=? AND state='scarce'
                 AND year=(SELECT max(year) FROM market_price_indices WHERE settlement=?)''',
            (site, site),
        ).fetchone()[0]
        if scarce:
            score = max(0, score - min(12, scarce * 3))
    return score


def step_governance(db, year):
    """Snapshot institutional governance health across active organizations."""
    orgs = db.execute(
        'SELECT id,home FROM organizations WHERE dissolved IS NULL ORDER BY id LIMIT 40'
    ).fetchall()
    for oid, site in orgs:
        members = db.execute(
            '''SELECT count(*) FROM memberships m
               JOIN people p ON p.id=m.person
               WHERE m.organization=? AND p.death IS NULL''',
            (oid,),
        ).fetchone()[0]
        seniors = db.execute(
            '''SELECT count(*) FROM memberships m
               JOIN people p ON p.id=m.person
               WHERE m.organization=? AND p.death IS NULL
                 AND p.realm>=2''',
            (oid,),
        ).fetchone()[0]
        succ = max(10, min(100, 28 + seniors * 18 + min(24, members * 2)))
        inst = _institution_score(db, oid, site)
        avg = (succ + inst) // 2
        if avg >= 75:
            stability = 'secure'
        elif avg >= 55:
            stability = 'steady'
        elif avg >= 35:
            stability = 'fragile'
        else:
            stability = 'critical'
        db.execute(
            '''INSERT INTO org_governance_snapshots
               (organization,year,home_site,member_count,succession_readiness,
                institution_score,stability)
               VALUES(?,?,?,?,?,?,?)
               ON CONFLICT(organization,year) DO UPDATE SET
                 member_count=excluded.member_count,
                 succession_readiness=excluded.succession_readiness,
                 institution_score=excluded.institution_score,
                 stability=excluded.stability''',
            (oid, year, site, members, succ, inst, stability),
        )


def step(world, year):
    if not rules.get(world.db, 'org-governance-enabled'):
        return
    step_governance(world.db, year)


def inspect(db, page=1):
    for oid, yr, site, mem, succ, inst, stab in page_rows(
        db,
        '''SELECT organization,year,home_site,member_count,succession_readiness,
                  institution_score,stability
           FROM org_governance_snapshots ORDER BY year DESC,institution_score ASC,organization''',
        (),
        page,
    ):
        print(
            f'Org #{oid} site #{site} yr {yr} [{stab}] | {mem} members '
            f'| succ {succ}% inst {inst}%'
        )
