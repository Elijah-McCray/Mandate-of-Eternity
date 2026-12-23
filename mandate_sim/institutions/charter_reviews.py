"""Institutional charter compliance reviews, quorum audits, and amendments.

Implements Sections 025, 059, and 075 of the Mandate of Eternity specification:
- Logs `charter_review_logs` tracking governance quorum attendance, fee
  compliance, and review verdict (`compliant`, `amended`, `violated`).
- Flags violations when local `guild_election_logs` recorded contested races.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE charter_review_logs(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    reviewer INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    quorum_count INTEGER NOT NULL CHECK(quorum_count>=1),
    verdict TEXT NOT NULL CHECK(verdict IN ('compliant','amended','violated'))
);
CREATE INDEX crl_by_site_yr ON charter_review_logs(settlement,year DESC,id DESC);
"""


@dataclass(frozen=True)
class CharterReviewEntry:
    """Compact summary of an institutional charter compliance review."""
    quorum_count: int
    verdict: str


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _step_reviews(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id').fetchall()
    has_elec = _has_table(db, 'guild_election_logs')
    for (site_id,) in sites:
        rng = rng_for(seed, 'charter-review', site_id, year)
        if rng.randrange(100) >= 22:
            continue
        rev = db.execute(
            """SELECT id,comprehension FROM people WHERE home=? AND death IS NULL AND birth<=? ORDER BY comprehension DESC,id ASC LIMIT 1""",
            (site_id, year - 16),
        ).fetchone()
        if not rev:
            continue
        pid, comp = rev
        contested = bool(
            has_elec
            and db.execute(
                "SELECT 1 FROM guild_election_logs WHERE settlement=? AND outcome='contested' AND year BETWEEN ? AND ? LIMIT 1",
                (site_id, year - 1, year),
            ).fetchone()
        )
        quorum = 5 + rng.randrange(18)
        roll = rng.randrange(100) + min(10, comp // 10)
        if contested and roll < 48:
            verdict = 'violated'
        elif roll >= 36:
            verdict = 'compliant'
        else:
            verdict = 'amended'
        db.execute(
            '''INSERT INTO charter_review_logs(settlement,reviewer,year,quorum_count,verdict)
               VALUES(?,?,?,?,?)''',
            (site_id, pid, year, quorum, verdict),
        )


def step(world, year):
    if not rules.get(world.db, 'charter-reviews-enabled'):
        return
    _step_reviews(world.db, year, world.seed)


def inspect(db, page=1):
    """Display institutional charter compliance reviews."""
    for rid, site_id, pid, yr, quorum, verdict in page_rows(
        db,
        '''SELECT id,settlement,reviewer,year,quorum_count,verdict
           FROM charter_review_logs ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'CharterReview #{rid} | site #{site_id} reviewer #{pid} yr {yr} | '
            f'quorum={quorum} ({verdict})'
        )
