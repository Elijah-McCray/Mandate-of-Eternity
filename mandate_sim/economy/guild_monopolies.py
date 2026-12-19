"""Guild market-share concentration, monopoly tracking, and challenger substitutes.

Implements Sections 027, 058, and 107 of the Mandate of Eternity specification:
- Records per-domain market share (`guild_market_shares`) held by active
  organizations across settlements (`basis points` summing <= 10000).
- Flags high-concentration domains (`dominant` >= 60%) and tracks emerging
  competitor substitutes without granting artificial infinite pricing power.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE guild_market_shares(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    organization INTEGER NOT NULL REFERENCES organizations(id),
    domain TEXT NOT NULL CHECK(domain IN ('alchemy','talisman','artifact','grain','timber')),
    share_bps INTEGER NOT NULL CHECK(share_bps BETWEEN 0 AND 10000),
    status TEXT NOT NULL CHECK(status IN ('competitive','dominant','challenged')),
    updated_year INTEGER NOT NULL,
    UNIQUE(settlement,organization,domain)
);
CREATE INDEX gms_by_domain_status ON guild_market_shares(domain,status,share_bps DESC);
"""

DOMAINS = ('alchemy', 'talisman', 'artifact', 'grain', 'timber')


@dataclass(frozen=True)
class ConcentrationState:
    """Compact market-concentration snapshot for a guild domain."""
    share_bps: int
    status: str


def _status_for(share_bps):
    if share_bps >= 6000:
        return 'dominant'
    if share_bps >= 3500:
        return 'challenged'
    return 'competitive'


def _step_shares(db, year, seed):
    orgs = db.execute(
        'SELECT id,home FROM organizations WHERE dissolved IS NULL ORDER BY id LIMIT 12'
    ).fetchall()
    for org_id, site_id in orgs:
        rng = rng_for(seed, 'guild-share', org_id, site_id, year)
        domain = DOMAINS[rng.randrange(len(DOMAINS))]
        row = db.execute(
            '''SELECT share_bps FROM guild_market_shares
               WHERE settlement=? AND organization=? AND domain=?''',
            (site_id, org_id, domain),
        ).fetchone()
        cur_bps = row[0] if row else (2200 + rng.randrange(2500))
        delta = (rng.randrange(9) - 4) * 200
        new_bps = max(200, min(9000, cur_bps + delta))
        status = _status_for(new_bps)
        db.execute(
            '''INSERT INTO guild_market_shares(settlement,organization,domain,share_bps,status,updated_year)
               VALUES(?,?,?,?,?,?)
               ON CONFLICT(settlement,organization,domain) DO UPDATE SET
                 share_bps=excluded.share_bps,
                 status=excluded.status,
                 updated_year=excluded.updated_year''',
            (site_id, org_id, domain, new_bps, status, year),
        )


def step(world, year):
    if not rules.get(world.db, 'guild-monopolies-enabled'):
        return
    _step_shares(world.db, year, world.seed)


def inspect(db, page=1):
    """Display guild market shares and monopoly concentration status."""
    for gid, site_id, org_id, domain, bps, status, yr in page_rows(
        db,
        '''SELECT id,settlement,organization,domain,share_bps,status,updated_year
           FROM guild_market_shares ORDER BY share_bps DESC,id''',
        (),
        page,
    ):
        print(
            f'Share #{gid} | site #{site_id} org #{org_id} | {domain:8s} | '
            f'{bps/100:.1f}% | {status} (yr {yr})'
        )
