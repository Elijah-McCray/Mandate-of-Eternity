"""Cross-profession technical standard certification audits and quality gates.

Implements Sections 058, 094, and 107 of the Mandate of Eternity specification:
- Evaluates settlement craft batches against published `technical_standards`
  revisions (`certified`, `conditional`, `rejected`).
- Preserves an append-only audit trail (`standard_certifications`) without
  rewriting original craft orders or historical standards.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE standard_certifications(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    domain TEXT NOT NULL CHECK(domain IN ('alchemy','talisman','formation','artifact','medicine','logistics')),
    standard_revision INTEGER NOT NULL CHECK(standard_revision>=1),
    year INTEGER NOT NULL,
    measured_score INTEGER NOT NULL CHECK(measured_score BETWEEN 0 AND 100),
    threshold_score INTEGER NOT NULL CHECK(threshold_score BETWEEN 1 AND 100),
    verdict TEXT NOT NULL CHECK(verdict IN ('certified','conditional','rejected'))
);
CREATE INDEX sc_by_site_verdict ON standard_certifications(settlement,verdict,year DESC);
CREATE INDEX sc_by_domain ON standard_certifications(domain,year DESC);
"""

DOMAINS = ('alchemy', 'talisman', 'formation', 'artifact', 'medicine', 'logistics')


@dataclass(frozen=True)
class CertVerdict:
    """Compact evaluation result comparing batch score against standard threshold."""
    score: int
    verdict: str


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _step_certifications(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id LIMIT 12').fetchall()
    has_std = _has_table(db, 'technical_standards')
    for (site_id,) in sites:
        rng = rng_for(seed, 'std-cert', site_id, year)
        if rng.randrange(100) >= 30:
            continue
        domain = DOMAINS[rng.randrange(len(DOMAINS))]
        rev = 1
        threshold = 55
        if has_std:
            srow = db.execute(
                '''SELECT revision,quality_bonus FROM technical_standards
                   WHERE lower(domain)=? ORDER BY revision DESC LIMIT 1''',
                (domain,),
            ).fetchone()
            if srow:
                rev = max(1, srow[0])
                threshold = max(40, min(85, 50 + (srow[1] or 0) * 3))
        score = max(15, min(100, 42 + rng.randrange(52)))
        if score >= threshold:
            verdict = 'certified'
        elif score >= threshold - 12:
            verdict = 'conditional'
        else:
            verdict = 'rejected'
        db.execute(
            '''INSERT INTO standard_certifications
               (settlement,domain,standard_revision,year,measured_score,threshold_score,verdict)
               VALUES(?,?,?,?,?,?,?)''',
            (site_id, domain, rev, year, score, threshold, verdict),
        )


def step(world, year):
    if not rules.get(world.db, 'standard-certifications-enabled'):
        return
    _step_certifications(world.db, year, world.seed)


def inspect(db, page=1):
    """Display technical standard certification audit verdicts."""
    for cid, site_id, domain, rev, yr, score, thresh, verdict in page_rows(
        db,
        '''SELECT id,settlement,domain,standard_revision,year,measured_score,threshold_score,verdict
           FROM standard_certifications ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Cert #{cid} | site #{site_id} yr {yr} | {domain} r{rev} | '
            f'{score}/{thresh} | {verdict}'
        )
