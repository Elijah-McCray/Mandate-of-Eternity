"""Spiritual domain equilibrium tracker for inner-world and regional qi balance.

Implements Section 050 of the Mandate of Eternity specification:
- Monitors regional Dao equilibrium across settlements by balancing ambient qi,
  `formation_networks` anchoring, `spirit_springs` recharge, and high-realm drain.
- Logs pressure transitions (`harmonious`, `pressured`, `turbulent`, `thinning`)
  so long-horizon worlds exhibit meaningful spiritual-frontier dynamics.
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE domain_equilibrium_logs(
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    year INTEGER NOT NULL,
    qi_level INTEGER NOT NULL CHECK(qi_level>=0),
    anchor_support INTEGER NOT NULL CHECK(anchor_support>=0),
    drain_pressure INTEGER NOT NULL CHECK(drain_pressure>=0),
    equilibrium_index INTEGER NOT NULL CHECK(equilibrium_index BETWEEN 0 AND 100),
    state TEXT NOT NULL CHECK(state IN ('harmonious','pressured','turbulent','thinning')),
    PRIMARY KEY(settlement,year)
);
CREATE INDEX dom_eq_by_year ON domain_equilibrium_logs(year DESC,state);
"""


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _anchor_support(db, settlement):
    support = 0
    if _has_table(db, 'formation_networks'):
        row = db.execute(
            '''SELECT coalesce(avg(anchor_integrity),0) FROM formation_networks
               WHERE settlement=? AND status IN ('nominal','degraded')''',
            (settlement,),
        ).fetchone()
        support += int(row[0] // 5) if (row and row[0]) else 0
    if _has_table(db, 'spirit_springs'):
        row = db.execute(
            "SELECT coalesce(max(purity),0) FROM spirit_springs WHERE settlement=? AND status='flowing'",
            (settlement,),
        ).fetchone()
        support += int(row[0] // 6) if (row and row[0]) else 0
    return support


def step_equilibrium(db, year):
    """Evaluate regional Dao equilibrium across settlements every 2 years."""
    if year % 2 != 0:
        return
    sites = db.execute('SELECT id,qi FROM settlements ORDER BY id').fetchall()
    for site, qi in sites:
        anchor = _anchor_support(db, site)
        cult_row = db.execute(
            '''SELECT coalesce(sum(CASE WHEN realm>=4 THEN 6 WHEN realm>=2 THEN 3 ELSE 1 END),0)
               FROM people WHERE home=? AND death IS NULL AND realm>=1''',
            (site,),
        ).fetchone()
        drain = min(60, cult_row[0] if cult_row else 0)
        tide_mod = 0
        if _has_table(db, 'spiritual_tide_cycles'):
            trow = db.execute(
                'SELECT effective_tide FROM spiritual_tide_cycles WHERE year<=? ORDER BY year DESC LIMIT 1',
                (year,),
            ).fetchone()
            if trow:
                tide_mod = (trow[0] - 50) // 6
        residue_mod = 0
        if _has_table(db, 'site_spiritual_residues'):
            rrow = db.execute(
                "SELECT coalesce(sum(intensity),0) FROM site_spiritual_residues WHERE settlement=? AND status='potent'",
                (site,),
            ).fetchone()
            if rrow and rrow[0]:
                residue_mod = -min(16, rrow[0] // 12)
        if _has_table(db, 'site_restoration_projects'):
            srow = db.execute(
                "SELECT count(*) FROM site_restoration_projects WHERE settlement=? AND status='completed'",
                (site,),
            ).fetchone()
            if srow and srow[0]:
                residue_mod += min(8, srow[0] * 3)
        if _has_table(db, 'ecological_pollution_sites'):
            prow = db.execute(
                'SELECT pollution_load FROM ecological_pollution_sites WHERE settlement=?',
                (site,),
            ).fetchone()
            if prow and prow[0] >= 20:
                residue_mod -= min(14, prow[0] // 6)
        if _has_table(db, 'formation_instances'):
            active_arrays = db.execute(
                '''SELECT count(*) FROM formation_instances
                   WHERE settlement=? AND stage='active'
                     AND array_kind IN ('qi_gathering','preservation')''',
                (site,),
            ).fetchone()[0]
            if active_arrays:
                residue_mod += min(9, active_arrays * 3)
        if _has_table(db, 'talisman_charge_batches'):
            wards = db.execute(
                '''SELECT count(*) FROM talisman_charge_batches
                   WHERE settlement=? AND status='active' AND talisman_kind='ward' ''',
                (site,),
            ).fetchone()[0]
            if wards:
                residue_mod += min(4, wards * 2)
        eq_idx = max(0, min(100, (qi // 2) + anchor - (drain // 2) + 25 + tide_mod + residue_mod))
        if eq_idx >= 70 and drain <= 30:
            state = 'harmonious'
        elif drain >= 35 and eq_idx < 55:
            state = 'turbulent'
        elif eq_idx < 35:
            state = 'thinning'
        else:
            state = 'pressured'
        db.execute(
            '''INSERT INTO domain_equilibrium_logs
               (settlement,year,qi_level,anchor_support,drain_pressure,equilibrium_index,state)
               VALUES(?,?,?,?,?,?,?)
               ON CONFLICT(settlement,year) DO UPDATE SET
                 qi_level=excluded.qi_level,
                 anchor_support=excluded.anchor_support,
                 drain_pressure=excluded.drain_pressure,
                 equilibrium_index=excluded.equilibrium_index,
                 state=excluded.state''',
            (site, year, qi, anchor, drain, eq_idx, state),
        )


def step(world, year):
    if not rules.get(world.db, 'domain-equilibrium-enabled'):
        return
    step_equilibrium(world.db, year)


def inspect(db, page=1):
    for site, yr, qi, anc, drain, eq_idx, state in page_rows(
        db,
        '''SELECT settlement,year,qi_level,anchor_support,drain_pressure,
                  equilibrium_index,state
           FROM domain_equilibrium_logs ORDER BY year DESC,equilibrium_index ASC,settlement''',
        (),
        page,
    ):
        print(
            f'Site #{site} yr {yr} [{state}] | eq {eq_idx}% '
            f'| qi {qi} +anc {anc} -drain {drain}'
        )
