"""Currency denominations, explicit redenomination rules, and exchange evidence.

Implements Sections 027 and 077 of the Mandate of Eternity specification:
- Records sovereign/regional currency epochs (`currency_denominations`) with
  explicit integer exchange ratios (basis points).
- Performs bounded redenomination events (`redenomination_events`) that convert
  treasury snapshots cleanly using integer arithmetic while preserving old
  denomination labels, exchange evidence, and rounding dust.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE currency_denominations(
    id INTEGER PRIMARY KEY,
    code TEXT NOT NULL UNIQUE,
    label TEXT NOT NULL,
    introduced_year INTEGER NOT NULL,
    retired_year INTEGER,
    ratio_to_base_bps INTEGER NOT NULL CHECK(ratio_to_base_bps>0),
    status TEXT NOT NULL CHECK(status IN ('active','retired'))
);
CREATE TABLE redenomination_events(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    old_denomination INTEGER NOT NULL REFERENCES currency_denominations(id),
    new_denomination INTEGER NOT NULL REFERENCES currency_denominations(id),
    year INTEGER NOT NULL,
    old_amount INTEGER NOT NULL CHECK(old_amount>=0),
    new_amount INTEGER NOT NULL CHECK(new_amount>=0),
    rounding_dust INTEGER NOT NULL CHECK(rounding_dust>=0),
    CHECK(old_denomination<>new_denomination)
);
CREATE INDEX cd_by_status ON currency_denominations(status,introduced_year DESC);
CREATE INDEX re_by_site_yr ON redenomination_events(settlement,year DESC,id DESC);
"""


@dataclass(frozen=True)
class ExchangeResult:
    """Exact integer conversion result with explicit rounding remainder."""
    new_amount: int
    dust: int


def convert_integer(amount, old_bps, new_bps):
    """Convert integer currency units without floats, preserving remainder dust."""
    scaled = amount * old_bps
    return ExchangeResult(new_amount=scaled // new_bps, dust=scaled % new_bps)


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _ensure_base_currency(db, year):
    existing = db.execute('SELECT count(*) FROM currency_denominations').fetchone()[0]
    if existing == 0:
        db.execute(
            '''INSERT INTO currency_denominations(code,label,introduced_year,ratio_to_base_bps,status)
               VALUES('SILVER_STD','Standard Silver Tael',?,10000,'active')''',
            (year,),
        )


def _maybe_redenominate(db, year, seed):
    rng = rng_for(seed, 'currency-reform', year)
    if rng.randrange(100) >= 3:
        return
    active = db.execute(
        '''SELECT id,ratio_to_base_bps FROM currency_denominations
           WHERE status='active' ORDER BY id DESC LIMIT 1'''
    ).fetchone()
    if not active:
        return
    old_id, old_bps = active
    new_bps = max(5000, min(20000, old_bps + (2500 if rng.randrange(2) else -1000)))
    if new_bps == old_bps:
        return
    code = f'COIN_Y{year}'
    cur = db.execute(
        '''INSERT OR IGNORE INTO currency_denominations
           (code,label,introduced_year,ratio_to_base_bps,status)
           VALUES(?,?,?,?,'active')''',
        (code, f'Reformed Coinage (Yr {year})', year, new_bps),
    )
    if not cur.rowcount:
        return
    new_id = cur.lastrowid
    db.execute(
        "UPDATE currency_denominations SET status='retired',retired_year=? WHERE id=?",
        (year, old_id),
    )
    has_se = _has_table(db, 'settlement_economy')
    sites = db.execute('SELECT id FROM settlements ORDER BY id LIMIT 16').fetchall()
    for (site_id,) in sites:
        old_amt = 0
        if has_se:
            row = db.execute(
                'SELECT treasury FROM settlement_economy WHERE settlement=?', (site_id,)
            ).fetchone()
            old_amt = row[0] if row else 0
        conv = convert_integer(old_amt, old_bps, new_bps)
        db.execute(
            '''INSERT INTO redenomination_events
               (settlement,old_denomination,new_denomination,year,old_amount,new_amount,rounding_dust)
               VALUES(?,?,?,?,?,?,?)''',
            (site_id, old_id, new_id, year, old_amt, conv.new_amount, conv.dust),
        )


def step(world, year):
    if not rules.get(world.db, 'currency-reform-enabled'):
        return
    _ensure_base_currency(world.db, year)
    _maybe_redenominate(world.db, year, world.seed)


def inspect(db, page=1):
    """Display currency denominations and historical redenomination events."""
    for eid, site_id, old_d, new_d, yr, old_a, new_a, dust in page_rows(
        db,
        '''SELECT id,settlement,old_denomination,new_denomination,year,old_amount,new_amount,rounding_dust
           FROM redenomination_events ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Redenom #{eid} | site #{site_id} yr {yr} | #{old_d}->#{new_d} | '
            f'{old_a}->{new_a} (dust {dust})'
        )
