"""Profession guild licensing examinations, rank credentials, and renewals.

Implements Sections 058, 080, and 094 of the Mandate of Eternity specification:
- Records formal `licensing_exams` with explicit score thresholds and examiners.
- Issues time-bounded `profession_licenses` (`apprentice`, `journeyman`,
  `master`, `grandmaster`) separate from raw skill practice so credentials
  expire or revoke cleanly without erasing historical exam results.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE licensing_exams(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    candidate INTEGER NOT NULL REFERENCES people(id),
    domain TEXT NOT NULL CHECK(domain IN ('alchemy','talisman','formation','artifact','medicine','husbandry')),
    year INTEGER NOT NULL,
    score INTEGER NOT NULL CHECK(score BETWEEN 0 AND 100),
    outcome TEXT NOT NULL CHECK(outcome IN ('passed','failed'))
);
CREATE TABLE profession_licenses(
    id INTEGER PRIMARY KEY,
    holder INTEGER NOT NULL REFERENCES people(id),
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    domain TEXT NOT NULL CHECK(domain IN ('alchemy','talisman','formation','artifact','medicine','husbandry')),
    rank_tier TEXT NOT NULL CHECK(rank_tier IN ('apprentice','journeyman','master','grandmaster')),
    issued_year INTEGER NOT NULL,
    expires_year INTEGER NOT NULL,
    status TEXT NOT NULL CHECK(status IN ('active','expired','revoked')),
    CHECK(expires_year>issued_year)
);
CREATE INDEX le_by_candidate ON licensing_exams(candidate,year DESC);
CREATE INDEX pl_by_holder_status ON profession_licenses(holder,status,domain);
"""

DOMAINS = ('alchemy', 'talisman', 'formation', 'artifact', 'medicine', 'husbandry')


@dataclass(frozen=True)
class ExamResult:
    """Compact exam evaluation outcome."""
    score: int
    passed: bool
    rank_tier: str


def _rank_for(score):
    if score >= 90:
        return 'grandmaster'
    if score >= 76:
        return 'master'
    if score >= 60:
        return 'journeyman'
    return 'apprentice'


def _expire_licenses(db, year):
    db.execute(
        "UPDATE profession_licenses SET status='expired' WHERE status='active' AND expires_year<=?",
        (year,),
    )


def _run_exams(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id LIMIT 12').fetchall()
    for (site_id,) in sites:
        candidate = db.execute(
            '''SELECT id,realm,comprehension FROM people
               WHERE home=? AND death IS NULL AND (?-birth)>=18
               ORDER BY comprehension DESC,id LIMIT 1''',
            (site_id, year),
        ).fetchone()
        if not candidate:
            continue
        pid, realm, comp = candidate
        rng = rng_for(seed, 'license-exam', pid, year)
        if rng.randrange(100) >= 24:
            continue
        domain = DOMAINS[rng.randrange(len(DOMAINS))]
        score = max(10, min(100, (comp // 2) + min(25, realm * 5) + rng.randrange(30)))
        passed = score >= 52
        db.execute(
            '''INSERT INTO licensing_exams(settlement,candidate,domain,year,score,outcome)
               VALUES(?,?,?,?,?,?)''',
            (site_id, pid, domain, year, score, 'passed' if passed else 'failed'),
        )
        if passed:
            rank = _rank_for(score)
            db.execute(
                '''INSERT INTO profession_licenses
                   (holder,settlement,domain,rank_tier,issued_year,expires_year,status)
                   VALUES(?,?,?,?,?,?,'active')''',
                (pid, site_id, domain, rank, year, year + 10),
            )


def step(world, year):
    if not rules.get(world.db, 'guild-licensing-enabled'):
        return
    _expire_licenses(world.db, year)
    _run_exams(world.db, year, world.seed)


def inspect(db, page=1):
    """Display active and expired profession licenses and ranks."""
    for lid, pid, site_id, domain, rank, iy, ey, status in page_rows(
        db,
        '''SELECT id,holder,settlement,domain,rank_tier,issued_year,expires_year,status
           FROM profession_licenses ORDER BY status='active' DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'License #{lid} | person #{pid} (site #{site_id}) | {domain} {rank} | '
            f'yr {iy}-{ey} | {status}'
        )
