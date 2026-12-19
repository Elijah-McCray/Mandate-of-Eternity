"""Industrial pollution accumulation, natural attenuation, and active ecological recovery.

Implements Sections 023, 070, and 090 of the Mandate of Eternity specification:
- Tracks settlement-level pollution loads (`ecological_pollution_sites`) caused by
  heavy alchemy, forge, and refining activity.
- Distinguishes natural slow attenuation from accelerated remediation backed by
  active `site_restoration_projects`.
- Feeds `domain_equilibrium.py` so unmitigated contamination degrades local Qi
  equilibrium until remediated.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE ecological_pollution_sites(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL UNIQUE REFERENCES settlements(id),
    pollution_load INTEGER NOT NULL DEFAULT 0 CHECK(pollution_load BETWEEN 0 AND 100),
    source_kind TEXT NOT NULL CHECK(source_kind IN ('alchemy_sludge','forge_ash','qi_exhaust','mixed')),
    status TEXT NOT NULL CHECK(status IN ('clean','elevated','polluted','critical')),
    updated_year INTEGER NOT NULL
);
CREATE TABLE pollution_recovery_logs(
    id INTEGER PRIMARY KEY,
    site INTEGER NOT NULL REFERENCES ecological_pollution_sites(id),
    year INTEGER NOT NULL,
    load_before INTEGER NOT NULL CHECK(load_before BETWEEN 0 AND 100),
    load_after INTEGER NOT NULL CHECK(load_after BETWEEN 0 AND 100),
    cause_code TEXT NOT NULL CHECK(cause_code IN ('EMISSION','NATURAL_DECAY','REMEDIATION','STEADY')),
    UNIQUE(site,year)
);
CREATE INDEX eps_by_status ON ecological_pollution_sites(status,pollution_load DESC);
CREATE INDEX prl_by_site_yr ON pollution_recovery_logs(site,year DESC);
"""

SOURCES = ('alchemy_sludge', 'forge_ash', 'qi_exhaust', 'mixed')


@dataclass(frozen=True)
class PollutionState:
    """Compact equilibrium penalty snapshot for downstream Qi modeling."""
    load: int
    status: str


def _status_for(load):
    if load >= 75:
        return 'critical'
    if load >= 45:
        return 'polluted'
    if load >= 20:
        return 'elevated'
    return 'clean'


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _step_pollution(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id LIMIT 16').fetchall()
    has_restoration = _has_table(db, 'site_restoration_projects')
    has_field_restoration = _has_table(db, 'restoration_projects')
    has_crafts = _has_table(db, 'craft_orders')
    for (site_id,) in sites:
        row = db.execute(
            'SELECT id,pollution_load,source_kind FROM ecological_pollution_sites WHERE settlement=?',
            (site_id,),
        ).fetchone()
        rng = rng_for(seed, 'pollution-step', site_id, year)
        if not row:
            src = SOURCES[rng.randrange(len(SOURCES))]
            init_load = rng.randrange(14)
            cur = db.execute(
                '''INSERT INTO ecological_pollution_sites
                   (settlement,pollution_load,source_kind,status,updated_year)
                   VALUES(?,?,?,?,?)''',
                (site_id, init_load, src, _status_for(init_load), year),
            )
            row = (cur.lastrowid, init_load, src)
        pid, before, src = row
        emission = rng.randrange(4)
        if has_crafts:
            c_cnt = db.execute(
                "SELECT count(*) FROM craft_orders WHERE settlement=? AND status='completed'",
                (site_id,),
            ).fetchone()[0]
            emission += min(8, c_cnt // 3)
        remediating = False
        if has_restoration:
            remediating = bool(
                db.execute(
                    "SELECT 1 FROM site_restoration_projects WHERE settlement=? AND status='active' LIMIT 1",
                    (site_id,),
                ).fetchone()
            )
        # The older, scheduled restoration contract is distinct from a
        # long-running site project, but it is still real remediation once it
        # has settled.  Do not make a completed work order invisible merely
        # because it is no longer an "active" project.
        field_relief = 0
        if has_field_restoration:
            field_row = db.execute(
                '''SELECT field_relief FROM restoration_projects
                   WHERE site=? AND year BETWEEN ?-2 AND ?
                   ORDER BY year DESC,id DESC LIMIT 1''',
                (site_id, year, year),
            ).fetchone()
            field_relief = field_row[0] if field_row else 0
        if remediating:
            delta = -min(before, 6 + field_relief // 3) + (emission // 2)
            cause = 'REMEDIATION'
        elif field_relief:
            delta = -min(before, 1 + field_relief // 3) + (emission // 2)
            cause = 'REMEDIATION'
        elif emission > 2:
            delta = emission - 2
            cause = 'EMISSION'
        elif before > 0:
            delta = -1
            cause = 'NATURAL_DECAY'
        else:
            delta = 0
            cause = 'STEADY'
        after = max(0, min(100, before + delta))
        status = _status_for(after)
        db.execute(
            '''UPDATE ecological_pollution_sites
               SET pollution_load=?,status=?,updated_year=? WHERE id=?''',
            (after, status, year, pid),
        )
        db.execute(
            '''INSERT OR IGNORE INTO pollution_recovery_logs
               (site,year,load_before,load_after,cause_code)
               VALUES(?,?,?,?,?)''',
            (pid, year, before, after, cause),
        )


def step(world, year):
    if not rules.get(world.db, 'pollution-recovery-enabled'):
        return
    _step_pollution(world.db, year, world.seed)


def inspect(db, page=1):
    """Display settlement pollution loads and remediation status."""
    for pid, site_id, load, src, status, yr in page_rows(
        db,
        '''SELECT id,settlement,pollution_load,source_kind,status,updated_year
           FROM ecological_pollution_sites ORDER BY pollution_load DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Pollution #{pid} | site #{site_id} | load {load}/100 | '
            f'source {src} | {status} (yr {yr})'
        )
