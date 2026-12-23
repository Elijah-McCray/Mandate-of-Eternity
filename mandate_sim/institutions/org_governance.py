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


def _institution_score(db, oid, site, year=None):
    if year is None:
        year=int(db.execute("SELECT value FROM meta WHERE key='year'").fetchone()[0])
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
            "SELECT count(*) FROM sect_rank_exams WHERE organization=? AND outcome='promoted' AND year BETWEEN ? AND ?",
            (oid, year-1, year),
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
            "SELECT count(*) FROM cultural_festivals WHERE settlement=? AND status='held' AND year BETWEEN ? AND ?",
            (site, year-1, year),
        ).fetchone()[0]
        if held:
            score = min(100, score + min(5, held))
    if _has_table(db, 'institutional_tribunal_rulings'):
        upheld = db.execute(
            "SELECT count(*) FROM institutional_tribunal_rulings WHERE settlement=? AND verdict='upheld' AND year BETWEEN ? AND ?",
            (site, year-1, year),
        ).fetchone()[0]
        if upheld:
            score = min(100, score + min(5, upheld))
    if _has_table(db, 'divination_logs'):
        misses = db.execute(
            "SELECT count(*) FROM divination_logs WHERE settlement=? AND outcome='miss' AND year BETWEEN ? AND ?",
            (site, year-1, year),
        ).fetchone()[0]
        if misses:
            score = max(0, score - min(4, misses))
    if _has_table(db, 'cuisine_batches'):
        imperial = db.execute(
            "SELECT count(*) FROM cuisine_batches WHERE settlement=? AND quality_grade='imperial' AND year BETWEEN ? AND ?",
            (site, year-1, year),
        ).fetchone()[0]
        if imperial:
            score = min(100, score + min(3, imperial))
    if _has_table(db, 'music_performances'):
        master = db.execute(
            "SELECT count(*) FROM music_performances WHERE settlement=? AND quality_grade='masterwork' AND year BETWEEN ? AND ?",
            (site, year-1, year),
        ).fetchone()[0]
        if master:
            score = min(100, score + min(4, master))
    if _has_table(db, 'guild_auction_lots'):
        defaults = db.execute(
            "SELECT count(*) FROM guild_auction_lots WHERE settlement=? AND outcome='defaulted' AND year BETWEEN ? AND ?",
            (site, year-1, year),
        ).fetchone()[0]
        if defaults:
            score = max(0, score - min(6, defaults * 2))
    if _has_table(db, 'orphan_placements'):
        unfunded = db.execute(
            "SELECT count(*) FROM orphan_placements WHERE settlement=? AND outcome='unfunded' AND year BETWEEN ? AND ?",
            (site, year-1, year),
        ).fetchone()[0]
        if unfunded:
            score = max(0, score - min(4, unfunded))
    if _has_table(db, 'night_patrol_logs'):
        short = db.execute(
            "SELECT count(*) FROM night_patrol_logs WHERE settlement=? AND status='short_staffed' AND year BETWEEN ? AND ?",
            (site, year-1, year),
        ).fetchone()[0]
        if short:
            score = max(0, score - min(4, short))
    if _has_table(db, 'artifact_provenance_appraisals'):
        fake = db.execute(
            "SELECT count(*) FROM artifact_provenance_appraisals WHERE settlement=? AND verdict='counterfeit' AND year BETWEEN ? AND ?",
            (site, year-1, year),
        ).fetchone()[0]
        if fake:
            score = max(0, score - min(4, fake))
    if _has_table(db, 'census_audit_logs'):
        disputed = db.execute(
            "SELECT count(*) FROM census_audit_logs WHERE settlement=? AND status='disputed' AND year BETWEEN ? AND ?",
            (site, year-1, year),
        ).fetchone()[0]
        if disputed:
            score = max(0, score - min(4, disputed))
    if _has_table(db, 'salt_batches'):
        refined = db.execute(
            "SELECT count(*) FROM salt_batches WHERE settlement=? AND quality_grade='refined' AND year BETWEEN ? AND ?",
            (site, year-1, year),
        ).fetchone()[0]
        if refined:
            score = min(100, score + min(3, refined))
    if _has_table(db, 'guild_election_logs'):
        contested = db.execute(
            "SELECT count(*) FROM guild_election_logs WHERE settlement=? AND outcome='contested' AND year BETWEEN ? AND ?",
            (site, year-1, year),
        ).fetchone()[0]
        if contested:
            score = max(0, score - min(5, contested * 2))
    if _has_table(db, 'archive_vault_audits'):
        damaged = db.execute(
            "SELECT count(*) FROM archive_vault_audits WHERE settlement=? AND status='damaged' AND year BETWEEN ? AND ?",
            (site, year-1, year),
        ).fetchone()[0]
        if damaged:
            score = max(0, score - min(4, damaged))
    if _has_table(db, 'charter_review_logs'):
        violated = db.execute(
            "SELECT count(*) FROM charter_review_logs WHERE settlement=? AND verdict='violated' AND year BETWEEN ? AND ?",
            (site, year-1, year),
        ).fetchone()[0]
        if violated:
            score = max(0, score - min(6, violated * 2))
    if _has_table(db, 'tax_remittance_logs'):
        delinq = db.execute(
            "SELECT count(*) FROM tax_remittance_logs WHERE settlement=? AND status='delinquent' AND year BETWEEN ? AND ?",
            (site, year-1, year),
        ).fetchone()[0]
        if delinq:
            score = max(0, score - min(6, delinq * 2))
    if _has_table(db, 'scholar_debate_logs'):
        cons = db.execute(
            "SELECT count(*) FROM scholar_debate_logs WHERE settlement=? AND outcome='consensus' AND year BETWEEN ? AND ?",
            (site, year-1, year),
        ).fetchone()[0]
        if cons:
            score = min(100, score + min(4, cons))
    if _has_table(db, 'smelting_batches'):
        steel = db.execute(
            "SELECT count(*) FROM smelting_batches WHERE settlement=? AND grade='refined_steel' AND year BETWEEN ? AND ?",
            (site, year-1, year),
        ).fetchone()[0]
        if steel:
            score = min(100, score + min(3, steel))
    if _has_table(db, 'almanac_editions'):
        acc = db.execute(
            "SELECT count(*) FROM almanac_editions WHERE settlement=? AND status='accurate' AND year BETWEEN ? AND ?",
            (site, year-1, year),
        ).fetchone()[0]
        if acc:
            score = min(100, score + min(3, acc))
    if _has_table(db, 'apprentice_exam_logs'):
        passed = db.execute(
            "SELECT count(*) FROM apprentice_exam_logs WHERE settlement=? AND outcome='passed' AND year BETWEEN ? AND ?",
            (site, year-1, year),
        ).fetchone()[0]
        if passed:
            score = min(100, score + min(4, passed))
    if _has_table(db, 'guild_fine_logs'):
        unpaid = db.execute(
            "SELECT count(*) FROM guild_fine_logs WHERE settlement=? AND status='unpaid' AND year BETWEEN ? AND ?",
            (site, year-1, year),
        ).fetchone()[0]
        if unpaid:
            score = max(0, score - min(4, unpaid))
    if _has_table(db, 'toll_audit_logs'):
        short = db.execute(
            "SELECT count(*) FROM toll_audit_logs WHERE settlement=? AND status='shortage' AND year BETWEEN ? AND ?",
            (site, year-1, year),
        ).fetchone()[0]
        if short:
            score = max(0, score - min(4, short))
    if _has_table(db, 'school_audit_logs'):
        under = db.execute(
            "SELECT count(*) FROM school_audit_logs WHERE settlement=? AND status='underfunded' AND year BETWEEN ? AND ?",
            (site, year-1, year),
        ).fetchone()[0]
        if under:
            score = max(0, score - min(4, under))
    if _has_table(db, 'relief_audit_logs'):
        diverted = db.execute(
            "SELECT count(*) FROM relief_audit_logs WHERE settlement=? AND status='diverted' AND year BETWEEN ? AND ?",
            (site, year-1, year),
        ).fetchone()[0]
        if diverted:
            score = max(0, score - min(6, diverted * 2))
    if _has_table(db, 'rumor_audit_logs'):
        debunked = db.execute(
            "SELECT count(*) FROM rumor_audit_logs WHERE settlement=? AND outcome='debunked' AND year BETWEEN ? AND ?",
            (site, year-1, year),
        ).fetchone()[0]
        if debunked:
            score = min(100, score + min(3, debunked))
    if _has_table(db, 'treaty_audit_logs'):
        violated = db.execute(
            "SELECT count(*) FROM treaty_audit_logs WHERE settlement=? AND verdict='violated' AND year BETWEEN ? AND ?",
            (site, year-1, year),
        ).fetchone()[0]
        if violated:
            score = max(0, score - min(6, violated * 2))
    if _has_table(db, 'disciple_audit_logs'):
        attr = db.execute(
            "SELECT count(*) FROM disciple_audit_logs WHERE settlement=? AND status='attrition' AND year BETWEEN ? AND ?",
            (site, year-1, year),
        ).fetchone()[0]
        if attr:
            score = max(0, score - min(5, attr))
    if _has_table(db, 'lineage_audit_logs'):
        disp = db.execute(
            "SELECT count(*) FROM lineage_audit_logs WHERE settlement=? AND status='dispersed' AND year BETWEEN ? AND ?",
            (site, year-1, year),
        ).fetchone()[0]
        if disp:
            score = max(0, score - min(6, disp * 2))
    if _has_table(db, 'sparring_audit_logs'):
        susp = db.execute(
            "SELECT count(*) FROM sparring_audit_logs WHERE settlement=? AND status='suspended' AND year BETWEEN ? AND ?",
            (site, year-1, year),
        ).fetchone()[0]
        if susp:
            score = max(0, score - min(4, susp))
    if _has_table(db, 'academy_audit_logs'):
        ac_susp = db.execute(
            "SELECT count(*) FROM academy_audit_logs WHERE settlement=? AND status='suspended' AND year BETWEEN ? AND ?",
            (site, year-1, year),
        ).fetchone()[0]
        if ac_susp:
            score = max(0, score - min(6, ac_susp * 2))
    if _has_table(db, 'archive_integrity_logs'):
        corrupt = db.execute(
            "SELECT count(*) FROM archive_integrity_logs WHERE settlement=? AND status='corrupted' AND year BETWEEN ? AND ?",
            (site, year-1, year),
        ).fetchone()[0]
        if corrupt:
            score = max(0, score - min(6, corrupt * 2))
    if _has_table(db, 'clinic_audit_logs'):
        overw = db.execute(
            "SELECT count(*) FROM clinic_audit_logs WHERE settlement=? AND status='overwhelmed' AND year BETWEEN ? AND ?",
            (site, year-1, year),
        ).fetchone()[0]
        if overw:
            score = max(0, score - min(6, overw * 2))
    if _has_table(db, 'law_audit_logs'):
        lfail = db.execute(
            "SELECT count(*) FROM law_audit_logs WHERE settlement=? AND status='failing' AND year BETWEEN ? AND ?",
            (site, year-1, year),
        ).fetchone()[0]
        if lfail:
            score = max(0, score - min(6, lfail * 2))
    if _has_table(db, 'patrol_audit_logs'):
        lapsed = db.execute(
            "SELECT count(*) FROM patrol_audit_logs WHERE settlement=? AND status='lapsed' AND year BETWEEN ? AND ?",
            (site, year-1, year),
        ).fetchone()[0]
        if lapsed:
            score = max(0, score - min(6, lapsed * 2))
    if _has_table(db, 'diplomacy_audit_logs'):
        hostile = db.execute(
            "SELECT count(*) FROM diplomacy_audit_logs WHERE settlement=? AND status='hostile' AND year BETWEEN ? AND ?",
            (site, year-1, year),
        ).fetchone()[0]
        if hostile:
            score = max(0, score - min(6, hostile * 2))
    if _has_table(db, 'succession_audit_logs'):
        cont = db.execute(
            "SELECT count(*) FROM succession_audit_logs WHERE settlement=? AND status='contested' AND year BETWEEN ? AND ?",
            (site, year-1, year),
        ).fetchone()[0]
        if cont:
            score = max(0, score - min(6, cont * 2))
    if _has_table(db, 'doctrine_audit_logs'):
        schis = db.execute(
            "SELECT count(*) FROM doctrine_audit_logs WHERE settlement=? AND status='schismatic' AND year BETWEEN ? AND ?",
            (site, year-1, year),
        ).fetchone()[0]
        if schis:
            score = max(0, score - min(6, schis * 2))
    if _has_table(db, 'guild_charter_audit_logs'):
        rev = db.execute(
            "SELECT count(*) FROM guild_charter_audit_logs WHERE settlement=? AND status='revoked' AND year BETWEEN ? AND ?",
            (site, year-1, year),
        ).fetchone()[0]
        if rev:
            score = max(0, score - min(6, rev * 2))
    if _has_table(db, 'relief_fund_audits'):
        rins = db.execute(
            "SELECT count(*) FROM relief_fund_audits WHERE settlement=? AND status='insolvent' AND year BETWEEN ? AND ?",
            (site, year-1, year),
        ).fetchone()[0]
        if rins:
            score = max(0, score - min(6, rins * 2))
    if _has_table(db, 'school_funding_audits'):
        sfund = db.execute(
            "SELECT count(*) FROM school_funding_audits WHERE settlement=? AND status='underfunded' AND year BETWEEN ? AND ?",
            (site, year-1, year),
        ).fetchone()[0]
        if sfund:
            score = max(0, score - min(6, sfund * 2))
    if _has_table(db, 'scripture_vault_audits'):
        scomp = db.execute(
            "SELECT count(*) FROM scripture_vault_audits WHERE settlement=? AND status='compromised' AND year BETWEEN ? AND ?",
            (site, year-1, year),
        ).fetchone()[0]
        if scomp:
            score = max(0, score - min(6, scomp * 2))
    if _has_table(db, 'cadastral_audit_logs'):
        cdisp = db.execute(
            "SELECT count(*) FROM cadastral_audit_logs WHERE settlement=? AND status='disputed' AND year BETWEEN ? AND ?",
            (site, year-1, year),
        ).fetchone()[0]
        if cdisp:
            score = max(0, score - min(6, cdisp * 2))
    if _has_table(db, 'festival_audit_logs'):
        fcanc = db.execute(
            "SELECT count(*) FROM festival_audit_logs WHERE settlement=? AND status='cancelled' AND year BETWEEN ? AND ?",
            (site, year-1, year),
        ).fetchone()[0]
        if fcanc:
            score = max(0, score - min(4, fcanc))
    if _has_table(db, 'orphanage_audit_logs'):
        oneg = db.execute(
            "SELECT count(*) FROM orphanage_audit_logs WHERE settlement=? AND status='neglected' AND year BETWEEN ? AND ?",
            (site, year-1, year),
        ).fetchone()[0]
        if oneg:
            score = max(0, score - min(6, oneg * 2))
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
        inst = _institution_score(db, oid, site, year)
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
