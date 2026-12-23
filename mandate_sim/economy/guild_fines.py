"""Guild regulatory fines, counterfeit penalties, and collection status ledgers.

Implements Sections 027, 028, and 058 of the Mandate of Eternity specification:
- Logs `guild_fine_logs` recording regulatory penalties (`counterfeit_goods`,
  `weight_shortfall`, `custody_breach`, `unlicensed_sale`).
- Links violation frequency directly to `artifact_provenance_appraisals` counterfeits
  and `warehouse_audit_logs` breaches.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE guild_fine_logs(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    offender INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    reason TEXT NOT NULL CHECK(reason IN ('counterfeit_goods','weight_shortfall','custody_breach','unlicensed_sale')),
    fine_amount INTEGER NOT NULL CHECK(fine_amount>=1),
    status TEXT NOT NULL CHECK(status IN ('collected','disputed','unpaid'))
);
CREATE INDEX gfl_by_site_yr ON guild_fine_logs(settlement,year DESC,id DESC);
"""

REASONS = ('counterfeit_goods', 'weight_shortfall', 'custody_breach', 'unlicensed_sale')


@dataclass(frozen=True)
class GuildFineEntry:
    """Compact summary of a guild regulatory fine."""
    reason: str
    fine_amount: int
    status: str


def _step_fines(db,year,seed):
    """Reflect existing trade offenses involving actual guild members.
    Collection is owned by law_enforcement; this is never a second payment.
    """
    rows=db.execute("""SELECT o.id,o.settlement,o.offender,o.offense_kind,o.fine_due,o.fine_paid,o.status
        FROM offense_records o WHERE o.offense_kind IN ('smuggling','contract_breach')
        AND o.status IN ('open','warrant','settled')
        AND EXISTS(SELECT 1 FROM guild_members m JOIN guilds g ON g.id=m.guild
            WHERE m.person=o.offender AND g.settlement=o.settlement AND m.joined<=o.occurred_year
            AND (m.left IS NULL OR m.left>o.occurred_year))
        AND (o.occurred_year>=? OR o.status IN ('open','warrant')
            OR EXISTS(SELECT 1 FROM enforcement_actions a WHERE a.offense=o.id AND a.year=?))
        AND NOT EXISTS(SELECT 1 FROM guild_fine_logs f WHERE f.offense=o.id AND f.year=?)
        ORDER BY o.id""",(year-1,year,year)).fetchall()
    for oid,site,pid,kind,due,paid,status in rows:
        reason='unlicensed_sale' if kind=='smuggling' else 'custody_breach'
        outcome='collected' if paid>=due else 'disputed' if status=='open' else 'unpaid'
        db.execute("""INSERT INTO guild_fine_logs(settlement,offender,year,reason,fine_amount,status,offense)
            VALUES(?,?,?,?,?,?,?)""",(site,pid,year,reason,due,outcome,oid))


def step(world, year):
    if not rules.get(world.db, 'guild-fines-enabled'):
        return
    _step_fines(world.db, year, world.seed)


def inspect(db, page=1):
    """Display guild regulatory fines and collection statuses."""
    for fid, site_id, pid, yr, reason, amt, status in page_rows(
        db,
        '''SELECT id,settlement,offender,year,reason,fine_amount,status
           FROM guild_fine_logs ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'GuildFine #{fid} | site #{site_id} person #{pid} yr {yr} | '
            f'{reason} coin={amt} ({status})'
        )
