"""Ruin stratigraphy weathering, hazard erosion, and site-preservation logs.

Implements Sections 024, 057, 079, and 089 of the Mandate of Eternity specification:
- Degrades recorded `excavation_sites` gradually from natural time, floods, and
  earthquakes without spawning random treasures or erasing prior strata.
- Tracks finite preservation integrity and distinguishes intact, weathered,
  collapsed, and conserved sites.
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE ruin_weathering_logs(
    id INTEGER PRIMARY KEY,
    site INTEGER NOT NULL REFERENCES excavation_sites(id),
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    year INTEGER NOT NULL,
    integrity_before INTEGER NOT NULL CHECK(integrity_before BETWEEN 0 AND 100),
    integrity_after INTEGER NOT NULL CHECK(integrity_after BETWEEN 0 AND 100),
    cause_code TEXT NOT NULL CHECK(cause_code IN ('TIME_WEAR','FLOOD_EROSION','SEISMIC_SHIFT','CONSERVATION')),
    status_after TEXT NOT NULL CHECK(status_after IN ('intact','weathered','collapsed','conserved')),
    UNIQUE(site,year)
);
CREATE INDEX rwl_by_settlement ON ruin_weathering_logs(settlement,year DESC,id DESC);
CREATE INDEX rwl_by_status ON ruin_weathering_logs(status_after,year DESC);
"""


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _hazard_erosion(db, settlement, year):
    if _has_table(db, 'earthquake_records'):
        row = db.execute(
            'SELECT max(magnitude) FROM earthquake_records WHERE settlement=? AND year=? AND magnitude>=3',
            (settlement, year),
        ).fetchone()
        if row and row[0] is not None:
            return min(18, row[0] * 4), 'SEISMIC_SHIFT'
    if _has_table(db, 'river_flood_events'):
        row = db.execute(
            "SELECT max(crest_level) FROM river_flood_events WHERE settlement=? AND year=? AND outcome IN ('overtopped','breached')",
            (settlement, year),
        ).fetchone()
        if row and row[0] is not None:
            return min(14, row[0] * 3), 'FLOOD_EROSION'
    return 1, 'TIME_WEAR'


def step_weathering(db, year):
    """Apply annual weathering or conservation checks to tracked excavation sites."""
    if not _has_table(db, 'excavation_sites'):
        return
    sites = db.execute(
        'SELECT id,settlement FROM excavation_sites ORDER BY id LIMIT 24'
    ).fetchall()
    for site_id, settlement in sites:
        prev = db.execute(
            '''SELECT integrity_after FROM ruin_weathering_logs
               WHERE site=? ORDER BY year DESC,id DESC LIMIT 1''',
            (site_id,),
        ).fetchone()
        before = prev[0] if prev else 88
        conserved = False
        if _has_table(db, 'site_restoration_projects'):
            conserved = bool(
                db.execute(
                    "SELECT 1 FROM site_restoration_projects WHERE settlement=? AND status='active' LIMIT 1",
                    (settlement,),
                ).fetchone()
            )
        if conserved:
            after = min(100, before + 3)
            cause = 'CONSERVATION'
            status = 'conserved'
        else:
            drop, cause = _hazard_erosion(db, settlement, year)
            after = max(0, before - drop)
            if after >= 70:
                status = 'intact'
            elif after >= 30:
                status = 'weathered'
            else:
                status = 'collapsed'
        db.execute(
            '''INSERT OR IGNORE INTO ruin_weathering_logs
               (site,settlement,year,integrity_before,integrity_after,cause_code,status_after)
               VALUES(?,?,?,?,?,?,?)''',
            (site_id, settlement, year, before, after, cause, status),
        )


def step(world, year):
    if not rules.get(world.db, 'ruin-decay-enabled'):
        return
    step_weathering(world.db, year)


def inspect(db, page=1):
    """Display recent ruin stratigraphy weathering records."""
    for lid, site_id, sett, yr, bef, aft, cause, status in page_rows(
        db,
        '''SELECT id,site,settlement,year,integrity_before,integrity_after,cause_code,status_after
           FROM ruin_weathering_logs ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Weathering #{lid} | ruin #{site_id} (site #{sett}) yr {yr} | '
            f'{bef}%->{aft}% | {cause} | {status}'
        )
