"""Cross-system failure propagation tracker and bounded cascade ledger.

Implements Section 109 of the Mandate of Eternity specification:
- Detects real upstream shocks across hazards and infrastructure tables
  (`drought_logs`, `river_flood_events`, `earthquake_records`,
  `forest_fire_logs`, collapsed `formation_networks`, depleted `habitat_zones`).
- Traces downstream stress hops into `market_price_indices`, `household_budgets`,
  `org_governance_snapshots`, and `scheduled_seclusion_plans`.
- Records bounded cascade trees with SHA-256 chain digests so every systemic
  failure is auditable back to its originating physical shock.
"""

import hashlib
import json

from mandate_sim.runtime.registry import page_rows
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE failure_cascades(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    year INTEGER NOT NULL,
    origin_table TEXT NOT NULL,
    origin_code TEXT NOT NULL,
    severity INTEGER NOT NULL CHECK(severity BETWEEN 1 AND 5),
    hops_recorded INTEGER NOT NULL DEFAULT 0 CHECK(hops_recorded>=0),
    chain_digest TEXT NOT NULL,
    status TEXT NOT NULL CHECK(status IN ('contained','propagated','systemic')),
    UNIQUE(settlement,year,chain_digest)
);
CREATE TABLE failure_propagation_hops(
    id INTEGER PRIMARY KEY,
    cascade INTEGER NOT NULL REFERENCES failure_cascades(id),
    hop_order INTEGER NOT NULL CHECK(hop_order>=1),
    target_table TEXT NOT NULL,
    effect_code TEXT NOT NULL,
    detail TEXT NOT NULL
);
CREATE INDEX fail_casc_by_site ON failure_cascades(settlement,year DESC,id DESC);
CREATE INDEX fail_hops_by_casc ON failure_propagation_hops(cascade,hop_order);
"""


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _detect_shocks(db, site, year):
    shocks = []
    if _has_table(db, 'drought_logs'):
        row = db.execute(
            'SELECT max(severity) FROM drought_logs WHERE settlement=? AND year=?',
            (site, year),
        ).fetchone()
        if row and row[0] is not None and row[0] >= 2:
            shocks.append(('drought_logs', 'DROUGHT_SHOCK', row[0]))
    if _has_table(db, 'river_flood_events'):
        row = db.execute(
            "SELECT max(crest_level) FROM river_flood_events WHERE settlement=? AND year=? AND outcome IN ('overtopped','breached')",
            (site, year),
        ).fetchone()
        if row and row[0] is not None:
            shocks.append(('river_flood_events', 'FLOOD_BREACH', min(5, row[0])))
    if _has_table(db, 'earthquake_records'):
        row = db.execute(
            'SELECT max(magnitude) FROM earthquake_records WHERE settlement=? AND year=? AND magnitude>=3',
            (site, year),
        ).fetchone()
        if row and row[0] is not None:
            shocks.append(('earthquake_records', 'SEISMIC_SHOCK', min(5, row[0])))
    if _has_table(db, 'forest_fire_logs'):
        row = db.execute(
            "SELECT max(intensity) FROM forest_fire_logs WHERE settlement=? AND year=? AND outcome='scorched'",
            (site, year),
        ).fetchone()
        if row and row[0] is not None:
            shocks.append(('forest_fire_logs', 'WILDFIRE_SCORCH', min(5, row[0])))
    if _has_table(db, 'formation_networks'):
        row = db.execute(
            "SELECT count(*) FROM formation_networks WHERE settlement=? AND status='collapsed'",
            (site,),
        ).fetchone()
        if row and row[0] > 0:
            shocks.append(('formation_networks', 'ARRAY_COLLAPSE', min(5, 2 + row[0])))
    return shocks


def _trace_hops(db, site, year):
    hops = []
    if _has_table(db, 'market_price_indices'):
        cnt = db.execute(
            '''SELECT count(*) FROM market_price_indices
               WHERE settlement=? AND year=? AND state='scarce' ''',
            (site, year),
        ).fetchone()[0]
        if cnt:
            hops.append(('market_price_indices', 'SUPPLY_SCARCITY',
                         f'{cnt} commodity markets entered scarce pricing.'))
    if _has_table(db, 'household_budgets'):
        cnt = db.execute(
            "SELECT count(*) FROM household_budgets WHERE settlement=? AND solvency='distressed'",
            (site,),
        ).fetchone()[0]
        if cnt:
            hops.append(('household_budgets', 'HOUSEHOLD_DISTRESS',
                         f'{cnt} households recorded distressed solvency.'))
    if _has_table(db, 'scheduled_seclusion_plans'):
        cnt = db.execute(
            '''SELECT count(*) FROM scheduled_seclusion_plans
               WHERE settlement=? AND status='interrupted' ''',
            (site,),
        ).fetchone()[0]
        if cnt:
            hops.append(('scheduled_seclusion_plans', 'RETREAT_DISRUPTION',
                         f'{cnt} scheduled seclusion plans interrupted.'))
    if _has_table(db, 'org_governance_snapshots'):
        cnt = db.execute(
            '''SELECT count(*) FROM org_governance_snapshots
               WHERE home_site=? AND year=? AND stability IN ('fragile','critical')''',
            (site, year),
        ).fetchone()[0]
        if cnt:
            hops.append(('org_governance_snapshots', 'INSTITUTIONAL_STRAIN',
                         f'{cnt} local institutions rated fragile/critical.'))
    if _has_table(db, 'habitat_zones'):
        cnt = db.execute(
            "SELECT count(*) FROM habitat_zones WHERE settlement=? AND status IN ('stressed','depleted')",
            (site,),
        ).fetchone()[0]
        if cnt:
            hops.append(('habitat_zones', 'ECOLOGICAL_STRESS',
                         f'{cnt} adjacent habitats stressed or depleted.'))
    return hops


def step_cascades(db, year):
    """Detect upstream shocks and record auditable cross-system cascade chains."""
    sites = db.execute('SELECT id FROM settlements ORDER BY id LIMIT 24').fetchall()
    for (site,) in sites:
        shocks = _detect_shocks(db, site, year)
        if not shocks:
            continue
        hops = _trace_hops(db, site, year)
        for origin_table, origin_code, sev in shocks:
            payload = {
                'site': site,
                'year': year,
                'origin': origin_table,
                'code': origin_code,
                'hops': [h[0] for h in hops],
            }
            digest = hashlib.sha256(
                json.dumps(payload, sort_keys=True, separators=(',', ':')).encode('utf-8')
            ).hexdigest()[:24]
            if len(hops) >= 3:
                status = 'systemic'
            elif len(hops) >= 1:
                status = 'propagated'
            else:
                status = 'contained'
            cur = db.execute(
                '''INSERT OR IGNORE INTO failure_cascades
                   (settlement,year,origin_table,origin_code,severity,hops_recorded,
                    chain_digest,status)
                   VALUES(?,?,?,?,?,?,?,?)''',
                (site, year, origin_table, origin_code, sev, len(hops), digest, status),
            )
            if cur.rowcount:
                cid = cur.lastrowid
                for idx, (target, code, detail) in enumerate(hops, 1):
                    db.execute(
                        '''INSERT INTO failure_propagation_hops
                           (cascade,hop_order,target_table,effect_code,detail)
                           VALUES(?,?,?,?,?)''',
                        (cid, idx, target, code, detail),
                    )


def step(world, year):
    if not rules.get(world.db, 'failure-propagation-enabled'):
        return
    step_cascades(world.db, year)


def inspect(db, page=1):
    for cid, site, yr, orig, code, sev, hops, status in page_rows(
        db,
        '''SELECT id,settlement,year,origin_table,origin_code,severity,hops_recorded,status
           FROM failure_cascades ORDER BY year DESC,hops_recorded DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Cascade #{cid} site #{site} yr {yr} [{status}] '
            f'| {origin_table}:{code} sev {sev}/5 | {hops} hops'
        )
