"""Explicit tax exemptions, pioneer waivers, and institutional relief schedules.

Implements Sections 026, 058, and 076 of the Mandate of Eternity specification:
- Records formal time-bounded `tax_exemptions` (`academy`, `charity_hall`,
  `frontier_pioneer`, `elder_relief`) separate from base tax rolls.
- Automatically expires exemptions past `expires_year` while preserving full
  historical exemption records for observer audits.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE tax_exemptions(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    beneficiary_org INTEGER REFERENCES organizations(id),
    exemption_kind TEXT NOT NULL CHECK(exemption_kind IN ('academy','charity_hall','frontier_pioneer','elder_relief')),
    granted_year INTEGER NOT NULL,
    expires_year INTEGER NOT NULL,
    annual_waiver INTEGER NOT NULL CHECK(annual_waiver>0),
    status TEXT NOT NULL CHECK(status IN ('active','expired','revoked')),
    CHECK(expires_year>granted_year)
);
CREATE INDEX te_by_site_status ON tax_exemptions(settlement,status,expires_year);
"""

KINDS = ('academy', 'charity_hall', 'frontier_pioneer', 'elder_relief')


@dataclass(frozen=True)
class WaiverInfo:
    """Compact summary of an active tax exemption."""
    kind: str
    annual_waiver: int


def _step_exemptions(db, year, seed):
    db.execute(
        "UPDATE tax_exemptions SET status='expired' WHERE status='active' AND expires_year<=?",
        (year,),
    )
    sites = db.execute('SELECT id FROM settlements ORDER BY id LIMIT 12').fetchall()
    for (site_id,) in sites:
        active = db.execute(
            "SELECT count(*) FROM tax_exemptions WHERE settlement=? AND status='active'",
            (site_id,),
        ).fetchone()[0]
        if active >= 2:
            continue
        rng = rng_for(seed, 'tax-exempt', site_id, year)
        if rng.randrange(100) >= 22:
            continue
        org_row = db.execute(
            'SELECT id FROM organizations WHERE home=? AND dissolved IS NULL ORDER BY id LIMIT 1',
            (site_id,),
        ).fetchone()
        kind = KINDS[rng.randrange(len(KINDS))]
        waiver = 1 + rng.randrange(4)
        span = 4 + rng.randrange(6)
        db.execute(
            '''INSERT INTO tax_exemptions
               (settlement,beneficiary_org,exemption_kind,granted_year,expires_year,annual_waiver,status)
               VALUES(?,?,?,?,?,?,'active')''',
            (site_id, org_row[0] if org_row else None, kind, year, year + span, waiver),
        )


def step(world, year):
    if not rules.get(world.db, 'tax-exemptions-enabled'):
        return
    _step_exemptions(world.db, year, world.seed)


def inspect(db, page=1):
    """Display active, expired, and revoked settlement tax exemptions."""
    for eid, site_id, org_id, kind, gy, ey, waiver, status in page_rows(
        db,
        '''SELECT id,settlement,beneficiary_org,exemption_kind,granted_year,expires_year,annual_waiver,status
           FROM tax_exemptions ORDER BY status='active' DESC,id DESC''',
        (),
        page,
    ):
        org_lbl = f'org #{org_id}' if org_id is not None else 'civic'
        print(
            f'Exemption #{eid} | site #{site_id} ({org_lbl}) | {kind} | '
            f'waiver {waiver}/yr | yr {gy}-{ey} | {status}'
        )
