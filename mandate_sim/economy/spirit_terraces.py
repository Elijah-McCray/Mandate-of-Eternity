"""Qi-irrigated spirit agriculture terraces and specialty harvest tracking.

Implements Section 99 of the Mandate of Eternity specification:
- Models tiered agricultural terraces cultivating spirit crops (`jade_rice`,
  `mist_wheat`, `lotus_seed`, `cloud_tea`) linked to `irrigation_networks`,
  `climate_regime_states`, and `granary_ledgers`.
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE qi_crop_terraces(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL UNIQUE REFERENCES settlements(id),
    opened_year INTEGER NOT NULL,
    crop_kind TEXT NOT NULL CHECK(crop_kind IN ('jade_rice','mist_wheat','lotus_seed','cloud_tea')),
    soil_qi INTEGER NOT NULL DEFAULT 60 CHECK(soil_qi BETWEEN 0 AND 100),
    tiers INTEGER NOT NULL DEFAULT 3 CHECK(tiers BETWEEN 1 AND 8),
    harvests_total INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL CHECK(status IN ('lush','active','fallow','depleted'))
);
"""

CROPS = ('jade_rice', 'mist_wheat', 'lotus_seed', 'cloud_tea')


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def step_terraces(db, year, seed):
    """Build qi-irrigated terraces and compute annual specialty crop harvests."""
    sites = db.execute(
        '''SELECT s.id,s.qi,e.treasury FROM settlements s
           JOIN settlement_economy e ON e.settlement=s.id
           WHERE s.population>=70 AND s.qi>=35 AND e.treasury>=24
             AND NOT EXISTS (SELECT 1 FROM qi_crop_terraces t WHERE t.settlement=s.id)
           ORDER BY s.qi DESC,s.id LIMIT 6'''
    ).fetchall()
    for site, qi, _treas in sites:
        rng = rng_for(seed, 'spirit-terrace-new', site, year)
        if rng.randrange(100) >= 20:
            continue
        crop = CROPS[rng.randrange(len(CROPS))]
        db.execute(
            '''INSERT OR IGNORE INTO qi_crop_terraces
               (settlement,opened_year,crop_kind,soil_qi,tiers,status)
               VALUES(?,?,?,?,3,'active')''',
            (site, year, crop, min(95, 50 + qi // 3)),
        )

    rows = db.execute(
        '''SELECT id,settlement,soil_qi,tiers,harvests_total,status
           FROM qi_crop_terraces WHERE status<>'depleted' ORDER BY id'''
    ).fetchall()
    for tid, site, soil_qi, tiers, harvests, status in rows:
        rng = rng_for(seed, 'spirit-terrace-step', tid, year)
        irr_bonus = 0
        if _has_table(db, 'irrigation_networks') and db.execute(
            "SELECT 1 FROM irrigation_networks WHERE settlement=? AND status='active' LIMIT 1",
            (site,),
        ).fetchone():
            irr_bonus = 4
        clim_pen = 0
        if _has_table(db, 'climate_regime_states'):
            cr = db.execute(
                '''SELECT regime FROM climate_regime_states
                   WHERE settlement=? ORDER BY year DESC LIMIT 1''',
                (site,),
            ).fetchone()
            if cr and cr[0] in ('arid', 'harsh'):
                clim_pen = 6

        if status == 'fallow':
            new_qi = min(100, soil_qi + 10 + irr_bonus)
            new_status = 'active' if new_qi >= 55 else 'fallow'
            db.execute(
                'UPDATE qi_crop_terraces SET soil_qi=?,status=? WHERE id=?',
                (new_qi, new_status, tid),
            )
            continue

        new_qi = max(0, min(100, soil_qi + irr_bonus - clim_pen - (2 + rng.randrange(3))))
        if new_qi >= 30:
            harvests += 1
            gain = 1 + int(tiers >= 4 and new_qi >= 65)
            db.execute(
                'UPDATE settlement_economy SET treasury=treasury+? WHERE settlement=?',
                (gain, site),
            )
            if _has_table(db, 'granary_ledgers'):
                db.execute(
                    '''UPDATE granary_ledgers
                       SET grain_stock=min(capacity,grain_stock+?)
                       WHERE settlement=? AND status<>'condemned' ''',
                    (gain * 2, site),
                )
        if new_qi == 0:
            new_status = 'depleted'
        elif new_qi < 28:
            new_status = 'fallow'
        elif new_qi >= 75:
            new_status = 'lush'
        else:
            new_status = 'active'
        db.execute(
            '''UPDATE qi_crop_terraces SET soil_qi=?,harvests_total=?,status=? WHERE id=?''',
            (new_qi, harvests, new_status, tid),
        )


def step(world, year):
    if not rules.get(world.db, 'spirit-terraces-enabled'):
        return
    step_terraces(world.db, year, int(world.meta('seed')))


def inspect(db, page=1):
    for tid, site, yr, crop, soil_qi, tiers, harv, status in page_rows(
        db,
        '''SELECT id,settlement,opened_year,crop_kind,soil_qi,tiers,harvests_total,status
           FROM qi_crop_terraces ORDER BY harvests_total DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Terrace #{tid} site #{site} {crop} [{status}] | T{tiers} '
            f'| soil_qi {soil_qi}% | {harv} harvests | yr {yr}'
        )
