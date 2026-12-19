"""Calibrated astronomical, geomantic, and weather observation instruments.

Implements Section 103 of the Mandate of Eternity specification:
- Tracks physical observation instruments (`armillary`, `compass_plate`,
  `sundial`, `rain_gauge`) with precision, wear, and calibration upkeep.
- High-precision instruments improve local `calibration_summaries` context.
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE observatory_instruments(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    built_year INTEGER NOT NULL,
    instrument_kind TEXT NOT NULL CHECK(instrument_kind IN ('armillary','compass_plate','sundial','rain_gauge')),
    precision INTEGER NOT NULL DEFAULT 72 CHECK(precision BETWEEN 0 AND 100),
    condition INTEGER NOT NULL DEFAULT 90 CHECK(condition BETWEEN 0 AND 100),
    calibrations_total INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL CHECK(status IN ('calibrated','drifting','broken'))
);
CREATE INDEX obs_inst_by_site ON observatory_instruments(settlement,status,id DESC);
"""

KINDS = ('armillary', 'compass_plate', 'sundial', 'rain_gauge')


def step_instruments(db, year, seed):
    """Build settlement observation instruments and track wear and recalibration."""
    sites = db.execute(
        '''SELECT s.id,e.treasury FROM settlements s
           JOIN settlement_economy e ON e.settlement=s.id
           WHERE s.population>=75 AND e.treasury>=24
             AND (SELECT count(*) FROM observatory_instruments o
                  WHERE o.settlement=s.id AND o.status<>'broken')<2
           ORDER BY s.population DESC,s.id LIMIT 6'''
    ).fetchall()
    for site, _treas in sites:
        rng = rng_for(seed, 'obs-inst-new', site, year)
        if rng.randrange(100) >= 20:
            continue
        kind = KINDS[rng.randrange(len(KINDS))]
        db.execute(
            '''INSERT INTO observatory_instruments
               (settlement,built_year,instrument_kind,precision,condition,status)
               VALUES(?,?,?,72,90,'calibrated')''',
            (site, year, kind),
        )

    rows = db.execute(
        '''SELECT id,settlement,precision,condition,calibrations_total
           FROM observatory_instruments WHERE status<>'broken' ORDER BY id'''
    ).fetchall()
    for iid, site, prec, cond, cals in rows:
        rng = rng_for(seed, 'obs-inst-step', iid, year)
        paid = bool(
            db.execute(
                'UPDATE settlement_economy SET treasury=treasury-1 WHERE settlement=? AND treasury>=14',
                (site,),
            ).rowcount
        )
        new_cond = max(0, min(100, cond + (2 if paid else -4)))
        if paid and (prec < 65 or rng.randrange(100) < 28):
            new_prec = min(100, prec + 6)
            cals += 1
        else:
            new_prec = max(0, prec - (1 if paid else 4))
        status = 'broken' if new_cond == 0 else ('drifting' if new_prec < 45 else 'calibrated')
        db.execute(
            '''UPDATE observatory_instruments
               SET precision=?,condition=?,calibrations_total=?,status=?
               WHERE id=?''',
            (new_prec, new_cond, cals, status, iid),
        )


def step(world, year):
    if not rules.get(world.db, 'instrument-registry-enabled'):
        return
    step_instruments(world.db, year, int(world.meta('seed')))


def inspect(db, page=1):
    for iid, site, yr, kind, prec, cond, cals, status in page_rows(
        db,
        '''SELECT id,settlement,built_year,instrument_kind,precision,condition,
                  calibrations_total,status
           FROM observatory_instruments ORDER BY precision DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Inst #{iid} site #{site} {kind} [{status}] | prec {prec}% cond {cond}% '
            f'| {cals} cals | built {yr}'
        )
