"""Inter-settlement trade tariff schedules, exemptions, and treasury duty receipts.

Implements Sections 026, 027, and 058 of the Mandate of Eternity specification:
- Records explicit directional `trade_tariffs` between settlements using
  integer basis-point duty rates and active/exempt status.
- Logs collected duties in `tariff_receipts` and credits destination
  `settlement_economy.treasury` strictly when shipments occur.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE trade_tariffs(
    id INTEGER PRIMARY KEY,
    origin_site INTEGER NOT NULL REFERENCES settlements(id),
    dest_site INTEGER NOT NULL REFERENCES settlements(id),
    good_kind TEXT NOT NULL CHECK(good_kind IN ('grain','spirit_herb','ore','talisman_paper','pill')),
    rate_bps INTEGER NOT NULL CHECK(rate_bps BETWEEN 0 AND 2000),
    status TEXT NOT NULL CHECK(status IN ('active','exempt','suspended')),
    updated_year INTEGER NOT NULL,
    UNIQUE(origin_site,dest_site,good_kind),
    CHECK(origin_site<>dest_site)
);
CREATE TABLE tariff_receipts(
    id INTEGER PRIMARY KEY,
    tariff INTEGER NOT NULL REFERENCES trade_tariffs(id),
    year INTEGER NOT NULL,
    cargo_value INTEGER NOT NULL CHECK(cargo_value>0),
    duty_collected INTEGER NOT NULL CHECK(duty_collected>=0 AND duty_collected<=cargo_value)
);
CREATE INDEX tt_by_dest ON trade_tariffs(dest_site,status);
CREATE INDEX tr_by_tariff_yr ON tariff_receipts(tariff,year DESC,id DESC);
"""

GOODS = ('grain', 'spirit_herb', 'ore', 'talisman_paper', 'pill')


@dataclass(frozen=True)
class TariffDuty:
    """Exact integer duty calculated for a shipment."""
    cargo_value: int
    duty: int


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _seed_tariffs(db, year, seed):
    sites = [r[0] for r in db.execute('SELECT id FROM settlements ORDER BY id LIMIT 8').fetchall()]
    if len(sites) < 2:
        return
    for i in range(len(sites) - 1):
        a, b = sites[i], sites[i + 1]
        rng = rng_for(seed, 'tariff-seed', a, b, year)
        good = GOODS[rng.randrange(len(GOODS))]
        rate = 200 + rng.randrange(7) * 100
        db.execute(
            '''INSERT OR IGNORE INTO trade_tariffs
               (origin_site,dest_site,good_kind,rate_bps,status,updated_year)
               VALUES(?,?,?,?,'active',?)''',
            (a, b, good, rate, year),
        )


def _collect_duties(db, year, seed):
    rows = db.execute(
        '''SELECT id,dest_site,rate_bps FROM trade_tariffs
           WHERE status='active' ORDER BY id LIMIT 24'''
    ).fetchall()
    has_se = _has_table(db, 'settlement_economy')
    for tid, dest_site, rate_bps in rows:
        rng = rng_for(seed, 'tariff-collect', tid, year)
        if rng.randrange(100) >= 35:
            continue
        cargo_val = 10 + rng.randrange(25)
        duty = (cargo_val * rate_bps) // 10000
        if duty == 0 and rate_bps > 0:
            duty = 1
        db.execute(
            '''INSERT INTO tariff_receipts(tariff,year,cargo_value,duty_collected)
               VALUES(?,?,?,?)''',
            (tid, year, cargo_val, duty),
        )
        if has_se and duty > 0:
            db.execute(
                'UPDATE settlement_economy SET treasury=treasury+? WHERE settlement=?',
                (duty, dest_site),
            )


def step(world, year):
    if not rules.get(world.db, 'market-tariffs-enabled'):
        return
    _seed_tariffs(world.db, year, world.seed)
    _collect_duties(world.db, year, world.seed)


def inspect(db, page=1):
    """Display inter-settlement trade tariff rates and status."""
    for tid, orig, dest, good, bps, status, yr in page_rows(
        db,
        '''SELECT id,origin_site,dest_site,good_kind,rate_bps,status,updated_year
           FROM trade_tariffs ORDER BY status='active' DESC,id''',
        (),
        page,
    ):
        print(
            f'Tariff #{tid} | #{orig}->#{dest} | {good} | {bps/100:.1f}% | '
            f'{status} (yr {yr})'
        )
