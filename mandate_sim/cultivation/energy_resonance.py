"""Spiritual energy resonance, harmonic alignment, and dissipation tracking.

Implements Section 43 of the Mandate of Eternity specification:
- Computes per-cultivator energy resonance against local `settlements.qi`,
  flowing `spirit_springs`, `anatomy_plans`, and `domain_equilibrium_logs`.
- Tracks dissipation waste and overload risk without generating free energy.
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE energy_resonance_states(
    person INTEGER PRIMARY KEY REFERENCES people(id),
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    updated_year INTEGER NOT NULL,
    harmony INTEGER NOT NULL CHECK(harmony BETWEEN 0 AND 100),
    dissipation_pct INTEGER NOT NULL CHECK(dissipation_pct BETWEEN 0 AND 100),
    overload_risk INTEGER NOT NULL CHECK(overload_risk BETWEEN 0 AND 100),
    regime TEXT NOT NULL CHECK(regime IN ('resonant','balanced','dissonant','overloaded'))
);
CREATE INDEX energy_res_by_regime ON energy_resonance_states(regime,updated_year DESC);
"""


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def step_resonance(db, year):
    """Recompute energy resonance states for up to 32 active cultivators."""
    people = db.execute(
        '''SELECT p.id,p.home,p.realm,s.qi FROM people p
           JOIN settlements s ON s.id=p.home
           WHERE p.death IS NULL AND p.realm>=1
           ORDER BY p.realm DESC,p.id LIMIT 32'''
    ).fetchall()
    for pid, site, realm, qi in people:
        harmony = max(10, min(100, 38 + qi // 2))
        overload = max(0, realm * 7 - 5)

        if _has_table(db, 'spirit_springs'):
            sp = db.execute(
                "SELECT max(purity) FROM spirit_springs WHERE settlement=? AND status='flowing'",
                (site,),
            ).fetchone()
            if sp and sp[0] is not None:
                harmony = min(100, harmony + sp[0] // 10)

        if _has_table(db, 'anatomy_plans'):
            ap = db.execute(
                'SELECT flow_capacity,status FROM anatomy_plans WHERE person=?', (pid,)
            ).fetchone()
            if ap:
                if ap[1] == 'fractured':
                    harmony = max(0, harmony - 22)
                    overload = min(100, overload + 28)
                elif ap[1] == 'congested':
                    harmony = max(0, harmony - 10)
                    overload = min(100, overload + 14)
                else:
                    harmony = min(100, harmony + max(0, (ap[0] - 50) // 6))

        if _has_table(db, 'domain_equilibrium_logs'):
            de = db.execute(
                '''SELECT state FROM domain_equilibrium_logs
                   WHERE settlement=? ORDER BY year DESC LIMIT 1''',
                (site,),
            ).fetchone()
            if de:
                if de[0] == 'turbulent':
                    harmony = max(0, harmony - 14)
                    overload = min(100, overload + 18)
                elif de[0] == 'harmonious':
                    harmony = min(100, harmony + 8)

        dissipation = max(0, min(100, 100 - harmony))
        if overload >= 65:
            regime = 'overloaded'
        elif harmony < 38:
            regime = 'dissonant'
        elif harmony >= 72:
            regime = 'resonant'
        else:
            regime = 'balanced'

        db.execute(
            '''INSERT INTO energy_resonance_states
               (person,settlement,updated_year,harmony,dissipation_pct,overload_risk,regime)
               VALUES(?,?,?,?,?,?,?)
               ON CONFLICT(person) DO UPDATE SET
                 settlement=excluded.settlement,
                 updated_year=excluded.updated_year,
                 harmony=excluded.harmony,
                 dissipation_pct=excluded.dissipation_pct,
                 overload_risk=excluded.overload_risk,
                 regime=excluded.regime''',
            (pid, site, year, harmony, dissipation, overload, regime),
        )


def step(world, year):
    if not rules.get(world.db, 'energy-resonance-enabled'):
        return
    step_resonance(world.db, year)


def inspect(db, page=1):
    for pid, site, yr, harm, diss, ovl, reg in page_rows(
        db,
        '''SELECT person,settlement,updated_year,harmony,dissipation_pct,
                  overload_risk,regime
           FROM energy_resonance_states ORDER BY overload_risk DESC,harmony ASC,person''',
        (),
        page,
    ):
        print(
            f'Res #{pid} site #{site} [{reg}] yr {yr} '
            f'| harm {harm}% diss {diss}% ovl {ovl}%'
        )
