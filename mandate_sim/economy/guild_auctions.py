"""Settlement guild auction lot clearing and reserve-price settlement ledgers.

Implements Sections 027, 058, and 077 of the Mandate of Eternity specification:
- Records `guild_auction_lots` for rare artisan and cultivation lots
  (`alchemy_pill`, `textile_robe`, `formation_anchor`, `scripture_copy`).
- Tracks integer reserve prices, winning hammer prices, and settlement outcomes
  (`settled`, `unsold`, `defaulted`) with provenance links when available.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE guild_auction_lots(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    auctioneer INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    lot_kind TEXT NOT NULL CHECK(lot_kind IN ('alchemy_pill','textile_robe','formation_anchor','scripture_copy')),
    reserve_price INTEGER NOT NULL CHECK(reserve_price>=1),
    hammer_price INTEGER NOT NULL CHECK(hammer_price>=0),
    outcome TEXT NOT NULL CHECK(outcome IN ('settled','unsold','defaulted'))
);
CREATE INDEX gal_by_site_yr ON guild_auction_lots(settlement,year DESC,id DESC);
"""

LOTS = ('alchemy_pill', 'textile_robe', 'formation_anchor', 'scripture_copy')


@dataclass(frozen=True)
class AuctionLotSummary:
    """Compact summary of a cleared guild auction lot."""
    lot_kind: str
    hammer_price: int
    outcome: str


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _step_auctions(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id').fetchall()
    has_textiles = _has_table(db, 'textile_batches')
    for (site_id,) in sites:
        rng = rng_for(seed, 'guild-auction', site_id, year)
        if rng.randrange(100) >= 24:
            continue
        clerk = db.execute(
            """SELECT id,comprehension FROM people WHERE home=? AND death IS NULL AND birth<=? AND EXISTS(SELECT 1 FROM guild_members m JOIN guilds g ON g.id=m.guild WHERE m.person=people.id AND m.left IS NULL AND g.closed IS NULL AND g.settlement=people.home) ORDER BY id ASC LIMIT 1""",
            (site_id, year - 16),
        ).fetchone()
        if not clerk:
            continue
        pid, comp = clerk
        lot_kind = LOTS[rng.randrange(len(LOTS))]
        if lot_kind == 'textile_robe' and has_textiles and db.execute(
            "SELECT 1 FROM textile_batches WHERE settlement=? AND quality_grade='court' AND year BETWEEN ? AND ? LIMIT 1",
                (site_id, year - 1, year),
        ).fetchone():
            reserve = 40 + rng.randrange(40)
        else:
            reserve = 15 + rng.randrange(35)
        roll = rng.randrange(100) + min(12, comp // 8)
        if roll >= 36:
            outcome = 'settled'
            hammer = reserve + rng.randrange(max(10, reserve // 2))
        elif roll >= 14:
            outcome = 'unsold'
            hammer = 0
        else:
            outcome = 'defaulted'
            hammer = reserve
        db.execute(
            '''INSERT INTO guild_auction_lots(settlement,auctioneer,year,lot_kind,reserve_price,hammer_price,outcome)
               VALUES(?,?,?,?,?,?,?)''',
            (site_id, pid, year, lot_kind, reserve, hammer, outcome),
        )


def step(world, year):
    if not rules.get(world.db, 'guild-auctions-enabled'):
        return
    _step_auctions(world.db, year, world.seed)


def inspect(db, page=1):
    """Display guild auction lots, reserve prices, and clearing outcomes."""
    for lid, site_id, pid, yr, kind, res, ham, out in page_rows(
        db,
        '''SELECT id,settlement,auctioneer,year,lot_kind,reserve_price,hammer_price,outcome
           FROM guild_auction_lots ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'AuctionLot #{lid} | site #{site_id} clerk #{pid} yr {yr} | '
            f'{kind} reserve={res} hammer={ham} ({out})'
        )
