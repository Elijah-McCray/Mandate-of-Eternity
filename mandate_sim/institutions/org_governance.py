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
    if _has_table(db, 'insolvency_events'):
        insolv = db.execute(
            '''SELECT count(*) FROM insolvency_events
               WHERE settlement=? AND scope='settlement'
                 AND year>=(SELECT coalesce(max(year),0)-2 FROM insolvency_events WHERE settlement=?)''',
            (site, site),
        ).fetchone()[0]
        if insolv:
            score = max(0, score - min(15, insolv * 5))
    if _has_table(db, 'failure_cascades'):
        syst = db.execute(
            '''SELECT count(*) FROM failure_cascades
               WHERE settlement=? AND status='systemic'
                 AND year>=(SELECT coalesce(max(year),0)-2 FROM failure_cascades WHERE settlement=?)''',
            (site, site),
        ).fetchone()[0]
        if syst:
            score = max(0, score - min(14, syst * 4))
    if _has_table(db, 'institutional_traditions'):
        living = db.execute(
            "SELECT count(*) FROM institutional_traditions WHERE organization=? AND status='living'",
            (oid,),
        ).fetchone()[0]
        if living:
            score = min(100, score + min(8, living * 2))
    if _has_table(db, 'territorial_charters'):
        trow = db.execute(
            'SELECT authority_score,border_disputes FROM territorial_charters WHERE settlement=?',
            (site,),
        ).fetchone()
        if trow:
            auth, disp = trow
            score = max(0, min(100, score + ((auth - 55) // 8) - min(8, disp * 2)))
    if _has_table(db, 'succession_proceedings'):
        srow = db.execute(
            '''SELECT status,legitimacy_score FROM succession_proceedings
               WHERE organization=? ORDER BY year DESC,id DESC LIMIT 1''',
            (oid,),
        ).fetchone()
        if srow:
            if srow[0] == 'vacant':
                score = max(0, score - 12)
            elif srow[0] == 'contested':
                score = max(0, score - 7)
            elif srow[0] == 'seated' and srow[1] >= 70:
                score = min(100, score + 4)
    if _has_table(db, 'treaty_instruments'):
        breached = db.execute(
            '''SELECT count(*) FROM treaty_instruments
               WHERE (first_org=? OR second_org=?) AND status='breached' ''',
            (oid, oid),
        ).fetchone()[0]
        if breached:
            score = max(0, score - min(12, breached * 4))
    if _has_table(db, 'branch_schisms'):
        open_schisms = db.execute(
            "SELECT count(*) FROM branch_schisms WHERE parent_org=? AND status='open'",
            (oid,),
        ).fetchone()[0]
        if open_schisms:
            score = max(0, score - min(10, open_schisms * 5))
    if _has_table(db, 'standard_certifications'):
        rejected = db.execute(
            '''SELECT count(*) FROM standard_certifications
               WHERE settlement=? AND verdict='rejected' ''',
            (site,),
        ).fetchone()[0]
        if rejected:
            score = max(0, score - min(8, rejected * 2))
    if _has_table(db, 'diplomatic_offers'):
        rej_offers = db.execute(
            "SELECT count(*) FROM diplomatic_offers WHERE sender_org=? AND stage='rejected'",
            (oid,),
        ).fetchone()[0]
        if rej_offers:
            score = max(0, score - min(6, rej_offers * 2))
    if _has_table(db, 'public_budget_allocations'):
        unfunded = db.execute(
            '''SELECT count(*) FROM public_budget_allocations
               WHERE settlement=? AND status='unfunded'
                 AND year=(SELECT max(year) FROM public_budget_allocations WHERE settlement=?)''',
            (site, site),
        ).fetchone()[0]
        if unfunded:
            score = max(0, score - min(10, unfunded * 2))
    if _has_table(db, 'sect_rank_exams'):
        promoted = db.execute(
            "SELECT count(*) FROM sect_rank_exams WHERE organization=? AND outcome='promoted'",
            (oid,),
        ).fetchone()[0]
        if promoted:
            score = min(100, score + min(6, promoted))
    if _has_table(db, 'courier_dispatches'):
        lost = db.execute(
            "SELECT count(*) FROM courier_dispatches WHERE origin_site=? AND outcome='lost'",
            (site,),
        ).fetchone()[0]
        if lost:
            score = max(0, score - min(6, lost * 2))
    if _has_table(db, 'cultural_festivals'):
        held = db.execute(
            "SELECT count(*) FROM cultural_festivals WHERE settlement=? AND status='held'",
            (site,),
        ).fetchone()[0]
        if held:
            score = min(100, score + min(5, held))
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
