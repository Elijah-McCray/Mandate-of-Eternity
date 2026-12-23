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
from mandate_sim.runtime import scheduler, tasks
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
-- A cascade is not merely a report: it may invalidate already accepted local
-- work.  The notice stores the exact work version so an old shock can never
-- close a subsequently revised order.
CREATE TABLE failure_work_notices(
    event INTEGER PRIMARY KEY REFERENCES scheduled_events(id),
    cascade INTEGER NOT NULL REFERENCES failure_cascades(id),
    work INTEGER NOT NULL REFERENCES work_orders(id),
    version INTEGER NOT NULL CHECK(version>0),
    severity INTEGER NOT NULL CHECK(severity BETWEEN 1 AND 5),
    reason TEXT NOT NULL,
    result TEXT,
    UNIQUE(cascade,work,version)
);
CREATE INDEX failure_work_notice_history ON failure_work_notices(cascade,event DESC);
CREATE TABLE failure_service_impacts(
    id INTEGER PRIMARY KEY,
    cascade INTEGER NOT NULL REFERENCES failure_cascades(id),
    year INTEGER NOT NULL,
    service TEXT NOT NULL,
    impact TEXT NOT NULL CHECK(impact IN ('derated','suspended','interrupted')),
    magnitude INTEGER NOT NULL CHECK(magnitude BETWEEN 1 AND 5),
    detail TEXT NOT NULL,
    UNIQUE(cascade,service,impact)
);
CREATE INDEX failure_service_by_cascade ON failure_service_impacts(cascade,id);
"""

# Existing worlds may already have the original cascade feature marker.  Keep
# the consequence tables in an independent, idempotent migration so saves gain
# the new causal behavior without rebuilding their historical cascade ledger.
WORK_MIGRATION_SCHEMA = """
CREATE TABLE IF NOT EXISTS failure_work_notices(
    event INTEGER PRIMARY KEY REFERENCES scheduled_events(id),
    cascade INTEGER NOT NULL REFERENCES failure_cascades(id),
    work INTEGER NOT NULL REFERENCES work_orders(id),
    version INTEGER NOT NULL CHECK(version>0), severity INTEGER NOT NULL CHECK(severity BETWEEN 1 AND 5),
    reason TEXT NOT NULL, result TEXT, UNIQUE(cascade,work,version)
);
CREATE INDEX IF NOT EXISTS failure_work_notice_history ON failure_work_notices(cascade,event DESC);
CREATE TABLE IF NOT EXISTS failure_service_impacts(
    id INTEGER PRIMARY KEY, cascade INTEGER NOT NULL REFERENCES failure_cascades(id), year INTEGER NOT NULL,
    service TEXT NOT NULL, impact TEXT NOT NULL CHECK(impact IN ('derated','suspended','interrupted')),
    magnitude INTEGER NOT NULL CHECK(magnitude BETWEEN 1 AND 5), detail TEXT NOT NULL,
    UNIQUE(cascade,service,impact)
);
CREATE INDEX IF NOT EXISTS failure_service_by_cascade ON failure_service_impacts(cascade,id);
"""


# Work that relies on fixed local facilities, vulnerable supplies, or safe
# civic conditions.  Personal reflection and ordinary study are deliberately
# excluded: a local shock should not fabricate a world-wide interruption.
SENSITIVE_ACTIVITIES = frozenset((
    'construct formation', 'maintain formation', 'inscribe talismans',
    'refine artifact', 'brew alchemy batch', 'restore habitat',
    'produce service', 'repair civic building', 'repair household object',
    'copy archive folio', 'write manuscript', 'give lecture',
    'guided practice', 'reconstruct craft', 'demonstrate craft',
))


def _record_service_impacts(db, cascade, year, severity, hops):
    """Materialize bounded downstream service consequences for inspection."""
    codes = {code for _, code, _ in hops}
    impacts = []
    if 'SUPPLY_SCARCITY' in codes:
        impacts.append(('material-dependent production', 'derated',
                        'Scarce local markets constrained material-dependent services.'))
    if 'HOUSEHOLD_DISTRESS' in codes:
        impacts.append(('household care', 'derated',
                        'Distressed household budgets reduced discretionary care capacity.'))
    if 'INSTITUTIONAL_STRAIN' in codes:
        impacts.append(('institutional administration', 'suspended',
                        'Fragile local governance suspended nonessential administration.'))
    if 'ECOLOGICAL_STRESS' in codes:
        impacts.append(('resource stewardship', 'derated',
                        'Stressed habitats reduced stewardship and harvest support.'))
    if 'RETREAT_DISRUPTION' in codes:
        impacts.append(('seclusion support', 'interrupted',
                        'Existing retreat disruption removed local seclusion support.'))
    for service, impact, detail in impacts:
        db.execute('''INSERT OR IGNORE INTO failure_service_impacts
                      (cascade,year,service,impact,magnitude,detail)
                      VALUES(?,?,?,?,?,?)''',
                   (cascade, year, service, impact, severity, detail))


def _publish_work_notices(db, cascade, site, year, severity, origin_code):
    """Schedule same-boundary invalidation for critical local work only."""
    if severity < 3:
        return
    # A medium shock stops fragile construction/production; a severe one also
    # stops archival and teaching services.  The cap keeps one disaster from
    # expanding into an unbounded scheduler fan-out.
    rows = db.execute('''SELECT id,activity,version FROM work_orders
                         WHERE site=? AND status='active'
                         ORDER BY id LIMIT 48''', (site,)).fetchall()
    tick = scheduler.frontier(db)
    for work, activity, version in rows:
        if activity not in SENSITIVE_ACTIVITIES:
            continue
        if severity < 4 and activity in ('copy archive folio', 'write manuscript',
                                          'give lecture', 'guided practice'):
            continue
        reason = f'{origin_code} cascade #{cascade} invalidated local service conditions'
        event = scheduler.schedule(
            db, due_tick=tick, created_tick=tick, phase=55,
            kind='failure_work_recheck', subject_type='work', subject_id=work,
            dedupe_key=f'failure-work:{cascade}:{work}:{version}')
        db.execute('''INSERT OR IGNORE INTO failure_work_notices
                      (event,cascade,work,version,severity,reason,result)
                      VALUES(?,?,?,?,?,?,NULL)''',
                   (event, cascade, work, version, severity, reason))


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
    if _has_table(db, 'insolvency_events'):
        row = db.execute(
            'SELECT count(*), max(amount_adjusted) FROM insolvency_events WHERE settlement=? AND year=?',
            (site, year),
        ).fetchone()
        if row and row[0] > 0:
            sev = min(5, 2 + row[0] + (1 if (row[1] or 0) >= 12 else 0))
            shocks.append(('insolvency_events', 'LIQUIDITY_CRISIS', sev))
    if _has_table(db, 'freight_manifests'):
        row = db.execute(
            '''SELECT count(*) FROM freight_manifests
               WHERE (origin_site=? OR dest_site=?) AND dispatched_year=? AND status IN ('delayed','lost')''',
            (site, site, year),
        ).fetchone()
        if row and row[0] > 0:
            shocks.append(('freight_manifests', 'FREIGHT_DISRUPTION', min(5, 1 + row[0])))
    if _has_table(db, 'estate_probate_cases'):
        row = db.execute(
            "SELECT count(*) FROM estate_probate_cases WHERE settlement=? AND opened_year=? AND status='insolvent'",
            (site, year),
        ).fetchone()
        if row and row[0] > 0:
            shocks.append(('estate_probate_cases', 'PROBATE_INSOLVENCY', min(5, 1 + row[0])))
    if _has_table(db, 'labor_contracts'):
        row = db.execute(
            "SELECT count(*) FROM labor_contracts WHERE settlement=? AND status='suspended'",
            (site,),
        ).fetchone()
        if row and row[0] > 0:
            shocks.append(('labor_contracts', 'PAYROLL_SUSPENSION', min(5, 1 + row[0])))
    if _has_table(db, 'asset_leases') and _has_table(db, 'asset_titles'):
        row = db.execute(
            '''SELECT count(*) FROM asset_leases al
               JOIN asset_titles at ON at.id=al.title
               WHERE at.settlement=? AND al.status='defaulted' ''',
            (site,),
        ).fetchone()
        if row and row[0] > 0:
            shocks.append(('asset_leases', 'LEASE_DEFAULT', min(5, 1 + row[0])))
    if _has_table(db, 'loan_contracts'):
        row = db.execute(
            "SELECT count(*) FROM loan_contracts WHERE settlement=? AND status='defaulted'",
            (site,),
        ).fetchone()
        if row and row[0] > 0:
            shocks.append(('loan_contracts', 'LOAN_DEFAULT', min(5, 1 + row[0])))
    if _has_table(db, 'spatial_corridors'):
        row = db.execute(
            "SELECT count(*) FROM spatial_corridors WHERE origin_site=? AND status='offline'",
            (site,),
        ).fetchone()
        if row and row[0] > 0:
            shocks.append(('spatial_corridors', 'SPATIAL_OUTAGE', min(5, 1 + row[0])))
    if _has_table(db, 'supply_chain_contracts'):
        row = db.execute(
            "SELECT count(*) FROM supply_chain_contracts WHERE buyer_site=? AND status='bottlenecked'",
            (site,),
        ).fetchone()
        if row and row[0] > 0:
            shocks.append(('supply_chain_contracts', 'SUPPLY_CHAIN_BOTTLENECK', min(5, 1 + row[0])))
    if _has_table(db, 'climate_year_states'):
        row = db.execute(
            '''SELECT harvest_mod_bps FROM climate_year_states
               WHERE settlement=? AND year=? AND harvest_mod_bps<=7600''',
            (site, year),
        ).fetchone()
        if row:
            shocks.append(('climate_year_states', 'CLIMATE_HARVEST_SHOCK', 3 if row[0] <= 6800 else 2))
    if _has_table(db, 'public_budget_allocations'):
        row = db.execute(
            '''SELECT count(*) FROM public_budget_allocations
               WHERE settlement=? AND year=? AND status='unfunded' ''',
            (site, year),
        ).fetchone()
        if row and row[0] >= 2:
            shocks.append(('public_budget_allocations', 'PUBLIC_SERVICE_DEFUND', min(5, row[0])))
    if _has_table(db, 'insurance_pools'):
        row = db.execute(
            "SELECT count(*) FROM insurance_pools WHERE settlement=? AND status='insolvent'",
            (site,),
        ).fetchone()
        if row and row[0] > 0:
            shocks.append(('insurance_pools', 'INSURANCE_INSOLVENCY', 3))
    if _has_table(db, 'harvest_records'):
        row = db.execute(
            '''SELECT count(*) FROM harvest_records
               WHERE settlement=? AND year=? AND actual_yield*100<base_yield*70''',
            (site, year),
        ).fetchone()
        if row and row[0] >= 2:
            shocks.append(('harvest_records', 'CROP_SHORTFALL', min(5, row[0])))
    if _has_table(db, 'granary_reserves'):
        row = db.execute(
            "SELECT count(*) FROM granary_reserves WHERE settlement=? AND status='empty'",
            (site,),
        ).fetchone()
        if row and row[0] > 0:
            shocks.append(('granary_reserves', 'GRANARY_EXHAUSTION', 4))
    if _has_table(db, 'wild_herb_patches'):
        row = db.execute(
            "SELECT count(*) FROM wild_herb_patches WHERE settlement=? AND status='depleted'",
            (site,),
        ).fetchone()
        if row and row[0] > 0:
            shocks.append(('wild_herb_patches', 'HERB_DEPLETION', min(4, 1 + row[0])))
    if _has_table(db, 'water_wells'):
        row = db.execute(
            "SELECT status FROM water_wells WHERE settlement=? AND status IN ('dry','contaminated')",
            (site,),
        ).fetchone()
        if row:
            shocks.append(('water_wells', 'WATER_SHORTAGE', 4 if row[0] == 'dry' else 3))
    if _has_table(db, 'watch_alarms'):
        row = db.execute(
            "SELECT count(*) FROM watch_alarms WHERE settlement=? AND year=? AND outcome='escalated'",
            (site, year),
        ).fetchone()
        if row and row[0] > 0:
            shocks.append(('watch_alarms', 'PERIMETER_ESCALATION', min(5, 2 + row[0])))
    if _has_table(db, 'crossing_bridges'):
        row = db.execute(
            "SELECT count(*) FROM crossing_bridges WHERE settlement=? AND status='closed'",
            (site,),
        ).fetchone()
        if row and row[0] > 0:
            shocks.append(('crossing_bridges', 'BRIDGE_CLOSURE', min(4, 1 + row[0])))
    if _has_table(db, 'boundary_inspections'):
        row = db.execute(
            "SELECT count(*) FROM boundary_inspections WHERE settlement=? AND year=? AND status='disputed'",
            (site, year),
        ).fetchone()
        if row and row[0] > 0:
            shocks.append(('boundary_inspections', 'BOUNDARY_DISPUTE', min(4, 2 + row[0])))
    if _has_table(db, 'formation_calibrations'):
        row = db.execute(
            "SELECT count(*) FROM formation_calibrations WHERE settlement=? AND year=? AND outcome='degraded'",
            (site, year),
        ).fetchone()
        if row and row[0] > 0:
            shocks.append(('formation_calibrations', 'FORMATION_DRIFT', min(4, 1 + row[0])))
    if _has_table(db, 'ferry_crossings'):
        row = db.execute(
            "SELECT count(*) FROM ferry_crossings WHERE settlement=? AND year=? AND status='suspended'",
            (site, year),
        ).fetchone()
        if row and row[0] > 0:
            shocks.append(('ferry_crossings', 'FERRY_SUSPENSION', min(4, 1 + row[0])))
    if _has_table(db, 'beacon_transmissions'):
        row = db.execute(
            "SELECT count(*) FROM beacon_transmissions WHERE settlement=? AND year=? AND visibility='failed'",
            (site, year),
        ).fetchone()
        if row and row[0] > 0:
            shocks.append(('beacon_transmissions', 'BEACON_OUTAGE', min(4, 1 + row[0])))
    if _has_table(db, 'canal_dredging_logs'):
        row = db.execute(
            "SELECT count(*) FROM canal_dredging_logs WHERE settlement=? AND year=? AND status='silted'",
            (site, year),
        ).fetchone()
        if row and row[0] > 0:
            shocks.append(('canal_dredging_logs', 'CANAL_SILTATION', min(4, 1 + row[0])))
    if _has_table(db, 'timber_grove_logs'):
        row = db.execute(
            "SELECT count(*) FROM timber_grove_logs WHERE settlement=? AND year=? AND canopy_status='overcut'",
            (site, year),
        ).fetchone()
        if row and row[0] > 0:
            shocks.append(('timber_grove_logs', 'TIMBER_OVERCUT', min(4, 1 + row[0])))
    if _has_table(db, 'relic_audit_logs'):
        row = db.execute(
            "SELECT count(*) FROM relic_audit_logs WHERE settlement=? AND year=? AND status='cracked'",
            (site, year),
        ).fetchone()
        if row and row[0] > 0:
            shocks.append(('relic_audit_logs', 'RELIC_FRACTURE', min(4, 2 + row[0])))
    if _has_table(db, 'river_gauge_readings'):
        row = db.execute(
            "SELECT count(*) FROM river_gauge_readings WHERE settlement=? AND year=? AND alert_status='flood_watch'",
            (site, year),
        ).fetchone()
        if row and row[0] > 0:
            shocks.append(('river_gauge_readings', 'RIVER_FLOOD_WATCH', min(4, 1 + row[0])))
    if _has_table(db, 'granary_audit_logs'):
        row = db.execute(
            "SELECT count(*) FROM granary_audit_logs WHERE settlement=? AND year=? AND status='shortfall'",
            (site, year),
        ).fetchone()
        if row and row[0] > 0:
            shocks.append(('granary_audit_logs', 'GRANARY_AUDIT_SHORTFALL', min(4, 2 + row[0])))
    if _has_table(db, 'spring_audit_logs'):
        row = db.execute(
            "SELECT count(*) FROM spring_audit_logs WHERE settlement=? AND year=? AND status='diminished'",
            (site, year),
        ).fetchone()
        if row and row[0] > 0:
            shocks.append(('spring_audit_logs', 'SPRING_DIMINISHED', min(4, 1 + row[0])))
    if _has_table(db, 'courier_station_logs'):
        row = db.execute(
            "SELECT count(*) FROM courier_station_logs WHERE settlement=? AND year=? AND readiness='halted'",
            (site, year),
        ).fetchone()
        if row and row[0] > 0:
            shocks.append(('courier_station_logs', 'COURIER_STATION_HALTED', min(4, 1 + row[0])))
    if _has_table(db, 'dye_harvest_logs'):
        row = db.execute(
            "SELECT count(*) FROM dye_harvest_logs WHERE settlement=? AND year=? AND supply_state='exhausted'",
            (site, year),
        ).fetchone()
        if row and row[0] > 0:
            shocks.append(('dye_harvest_logs', 'DYE_EXHAUSTION', min(3, row[0])))
    if _has_table(db, 'herb_curing_logs'):
        row = db.execute(
            "SELECT count(*) FROM herb_curing_logs WHERE settlement=? AND year=? AND status='damp_loss'",
            (site, year),
        ).fetchone()
        if row and row[0] > 0:
            shocks.append(('herb_curing_logs', 'HERB_CURING_LOSS', min(3, row[0])))
    if _has_table(db, 'levee_repair_logs'):
        row = db.execute(
            "SELECT count(*) FROM levee_repair_logs WHERE settlement=? AND year=? AND status='breached'",
            (site, year),
        ).fetchone()
        if row and row[0] > 0:
            shocks.append(('levee_repair_logs', 'LEVEE_BREACH', min(5, 3 + row[0])))
    if _has_table(db, 'tomb_watch_logs'):
        row = db.execute(
            "SELECT count(*) FROM tomb_watch_logs WHERE settlement=? AND year=? AND status='breached'",
            (site, year),
        ).fetchone()
        if row and row[0] > 0:
            shocks.append(('tomb_watch_logs', 'TOMB_BREACH', min(5, 2 + row[0])))
    if _has_table(db, 'granary_transfer_logs'):
        row = db.execute(
            "SELECT count(*) FROM granary_transfer_logs WHERE settlement=? AND year=? AND outcome='blocked'",
            (site, year),
        ).fetchone()
        if row and row[0] > 0:
            shocks.append(('granary_transfer_logs', 'RELIEF_TRANSFER_BLOCKED', min(4, 2 + row[0])))
    if _has_table(db, 'pill_audit_logs'):
        row = db.execute(
            "SELECT count(*) FROM pill_audit_logs WHERE settlement=? AND year=? AND verdict='tainted'",
            (site, year),
        ).fetchone()
        if row and row[0] > 0:
            shocks.append(('pill_audit_logs', 'TAINTED_PILL_STOCK', min(4, 1 + row[0])))
    if _has_table(db, 'warehouse_audit_logs'):
        row = db.execute(
            "SELECT count(*) FROM warehouse_audit_logs WHERE settlement=? AND year=? AND status='breached'",
            (site, year),
        ).fetchone()
        if row and row[0] > 0:
            shocks.append(('warehouse_audit_logs', 'WAREHOUSE_BREACH', min(4, 2 + row[0])))
    if _has_table(db, 'drought_ration_logs'):
        row = db.execute(
            "SELECT count(*) FROM drought_ration_logs WHERE settlement=? AND year=? AND status='exhausted'",
            (site, year),
        ).fetchone()
        if row and row[0] > 0:
            shocks.append(('drought_ration_logs', 'RATION_EXHAUSTION', min(5, 2 + row[0])))
    if _has_table(db, 'clinic_supply_logs'):
        row = db.execute(
            "SELECT count(*) FROM clinic_supply_logs WHERE settlement=? AND year=? AND status='depleted'",
            (site, year),
        ).fetchone()
        if row and row[0] > 0:
            shocks.append(('clinic_supply_logs', 'CLINIC_SUPPLY_DEPLETION', min(4, 2 + row[0])))
    if _has_table(db, 'quarry_audit_logs'):
        row = db.execute(
            "SELECT count(*) FROM quarry_audit_logs WHERE settlement=? AND year=? AND status='collapsed'",
            (site, year),
        ).fetchone()
        if row and row[0] > 0:
            shocks.append(('quarry_audit_logs', 'QUARRY_COLLAPSE', min(5, 2 + row[0])))
    if _has_table(db, 'alchemy_order_logs'):
        row = db.execute(
            "SELECT count(*) FROM alchemy_order_logs WHERE settlement=? AND year=? AND status='cancelled'",
            (site, year),
        ).fetchone()
        if row and row[0] > 0:
            shocks.append(('alchemy_order_logs', 'ALCHEMY_ORDER_CANCELLED', min(4, 1 + row[0])))
    if _has_table(db, 'well_repair_logs'):
        row = db.execute(
            "SELECT count(*) FROM well_repair_logs WHERE settlement=? AND year=? AND outcome='unfunded'",
            (site, year),
        ).fetchone()
        if row and row[0] > 0:
            shocks.append(('well_repair_logs', 'WELL_REPAIR_UNFUNDED', min(4, 1 + row[0])))
    if _has_table(db, 'fire_watch_logs'):
        row = db.execute(
            "SELECT count(*) FROM fire_watch_logs WHERE settlement=? AND year=? AND status='blaze'",
            (site, year),
        ).fetchone()
        if row and row[0] > 0:
            shocks.append(('fire_watch_logs', 'SETTLEMENT_BLAZE', min(5, 2 + row[0])))
    if _has_table(db, 'guild_audit_logs'):
        row = db.execute(
            "SELECT count(*) FROM guild_audit_logs WHERE settlement=? AND year=? AND status='insolvent'",
            (site, year),
        ).fetchone()
        if row and row[0] > 0:
            shocks.append(('guild_audit_logs', 'GUILD_INSOLVENCY', min(4, 2 + row[0])))
    if _has_table(db, 'ward_patrol_logs'):
        row = db.execute(
            "SELECT count(*) FROM ward_patrol_logs WHERE settlement=? AND year=? AND status='breached'",
            (site, year),
        ).fetchone()
        if row and row[0] > 0:
            shocks.append(('ward_patrol_logs', 'WARD_BREACH', min(5, 2 + row[0])))
    if _has_table(db, 'climate_audit_logs'):
        row = db.execute(
            "SELECT count(*) FROM climate_audit_logs WHERE settlement=? AND year=? AND volatility='extreme'",
            (site, year),
        ).fetchone()
        if row and row[0] > 0:
            shocks.append(('climate_audit_logs', 'EXTREME_CLIMATE_VOLATILITY', min(4, 1 + row[0])))
    if _has_table(db, 'caravan_audit_logs'):
        row = db.execute(
            "SELECT count(*) FROM caravan_audit_logs WHERE settlement=? AND year=? AND status='raided'",
            (site, year),
        ).fetchone()
        if row and row[0] > 0:
            shocks.append(('caravan_audit_logs', 'CARAVAN_RAID_LOSS', min(4, 2 + row[0])))
    if _has_table(db, 'site_audit_logs'):
        row = db.execute(
            "SELECT count(*) FROM site_audit_logs WHERE settlement=? AND year=? AND status='sealed'",
            (site, year),
        ).fetchone()
        if row and row[0] > 0:
            shocks.append(('site_audit_logs', 'SITE_SEALED_CLOSURE', min(4, 1 + row[0])))
    if _has_table(db, 'charity_audit_logs'):
        row = db.execute(
            "SELECT count(*) FROM charity_audit_logs WHERE settlement=? AND year=? AND status='exhausted'",
            (site, year),
        ).fetchone()
        if row and row[0] > 0:
            shocks.append(('charity_audit_logs', 'CHARITY_EXHAUSTION', min(4, 1 + row[0])))
    if _has_table(db, 'mint_audit_logs'):
        row = db.execute(
            "SELECT count(*) FROM mint_audit_logs WHERE settlement=? AND year=? AND status='suspended'",
            (site, year),
        ).fetchone()
        if row and row[0] > 0:
            shocks.append(('mint_audit_logs', 'MINT_SUSPENSION', min(5, 2 + row[0])))
    if _has_table(db, 'bridge_audit_logs'):
        row = db.execute(
            "SELECT count(*) FROM bridge_audit_logs WHERE settlement=? AND year=? AND status='closed'",
            (site, year),
        ).fetchone()
        if row and row[0] > 0:
            shocks.append(('bridge_audit_logs', 'BRIDGE_AUDIT_CLOSURE', min(4, 1 + row[0])))
    if _has_table(db, 'market_audit_logs'):
        row = db.execute(
            "SELECT count(*) FROM market_audit_logs WHERE settlement=? AND year=? AND status='distressed'",
            (site, year),
        ).fetchone()
        if row and row[0] > 0:
            shocks.append(('market_audit_logs', 'MARKET_DISTRESS', min(5, 2 + row[0])))
    if _has_table(db, 'soil_audit_logs'):
        row = db.execute(
            "SELECT count(*) FROM soil_audit_logs WHERE settlement=? AND year=? AND status='blighted'",
            (site, year),
        ).fetchone()
        if row and row[0] > 0:
            shocks.append(('soil_audit_logs', 'SOIL_BLIGHT', min(4, 2 + row[0])))
    if _has_table(db, 'prison_audit_logs'):
        row = db.execute(
            "SELECT count(*) FROM prison_audit_logs WHERE settlement=? AND year=? AND status='breached'",
            (site, year),
        ).fetchone()
        if row and row[0] > 0:
            shocks.append(('prison_audit_logs', 'PRISON_BREACH', min(5, 2 + row[0])))
    if _has_table(db, 'workshop_audit_logs'):
        row = db.execute(
            "SELECT count(*) FROM workshop_audit_logs WHERE settlement=? AND year=? AND status='halted'",
            (site, year),
        ).fetchone()
        if row and row[0] > 0:
            shocks.append(('workshop_audit_logs', 'WORKSHOP_HALT', min(4, 1 + row[0])))
    if _has_table(db, 'beast_health_logs'):
        row = db.execute(
            "SELECT count(*) FROM beast_health_logs WHERE settlement=? AND year=? AND status='outbreak'",
            (site, year),
        ).fetchone()
        if row and row[0] > 0:
            shocks.append(('beast_health_logs', 'BEAST_OUTBREAK', min(5, 2 + row[0])))
    if _has_table(db, 'dock_audit_logs'):
        row = db.execute(
            "SELECT count(*) FROM dock_audit_logs WHERE settlement=? AND year=? AND status='closed'",
            (site, year),
        ).fetchone()
        if row and row[0] > 0:
            shocks.append(('dock_audit_logs', 'DOCK_CLOSURE', min(4, 1 + row[0])))
    if _has_table(db, 'storage_audit_logs'):
        row = db.execute(
            "SELECT count(*) FROM storage_audit_logs WHERE settlement=? AND year=? AND status='leaking'",
            (site, year),
        ).fetchone()
        if row and row[0] > 0:
            shocks.append(('storage_audit_logs', 'STORAGE_LEAK', min(4, 1 + row[0])))
    if _has_table(db, 'pollution_audit_logs'):
        row = db.execute(
            "SELECT count(*) FROM pollution_audit_logs WHERE settlement=? AND year=? AND status='critical'",
            (site, year),
        ).fetchone()
        if row and row[0] > 0:
            shocks.append(('pollution_audit_logs', 'POLLUTION_CRITICAL', min(5, 2 + row[0])))
    if _has_table(db, 'insurance_audit_logs'):
        row = db.execute(
            "SELECT count(*) FROM insurance_audit_logs WHERE settlement=? AND year=? AND status='insolvent'",
            (site, year),
        ).fetchone()
        if row and row[0] > 0:
            shocks.append(('insurance_audit_logs', 'INSURANCE_POOL_INSOLVENT', min(4, 2 + row[0])))
    if _has_table(db, 'credit_audit_logs'):
        row = db.execute(
            "SELECT count(*) FROM credit_audit_logs WHERE settlement=? AND year=? AND status='defaulted'",
            (site, year),
        ).fetchone()
        if row and row[0] > 0:
            shocks.append(('credit_audit_logs', 'CREDIT_DEFAULT_WAVE', min(5, 2 + row[0])))
    if _has_table(db, 'mine_audit_logs'):
        row = db.execute(
            "SELECT count(*) FROM mine_audit_logs WHERE settlement=? AND year=? AND status='collapsed'",
            (site, year),
        ).fetchone()
        if row and row[0] > 0:
            shocks.append(('mine_audit_logs', 'MINE_COLLAPSE', min(5, 2 + row[0])))
    if _has_table(db, 'formation_audit_logs'):
        row = db.execute(
            "SELECT count(*) FROM formation_audit_logs WHERE settlement=? AND year=? AND status='fractured'",
            (site, year),
        ).fetchone()
        if row and row[0] > 0:
            shocks.append(('formation_audit_logs', 'FORMATION_FRACTURE', min(5, 2 + row[0])))
    if _has_table(db, 'freight_audit_logs'):
        row = db.execute(
            "SELECT count(*) FROM freight_audit_logs WHERE settlement=? AND year=? AND status='stalled'",
            (site, year),
        ).fetchone()
        if row and row[0] > 0:
            shocks.append(('freight_audit_logs', 'FREIGHT_STALL', min(4, 2 + row[0])))
    if _has_table(db, 'tariff_audit_logs'):
        row = db.execute(
            "SELECT count(*) FROM tariff_audit_logs WHERE settlement=? AND year=? AND status='evaded'",
            (site, year),
        ).fetchone()
        if row and row[0] > 0:
            shocks.append(('tariff_audit_logs', 'TARIFF_EVASION', min(4, 1 + row[0])))
    if _has_table(db, 'ruin_audit_logs'):
        row = db.execute(
            "SELECT count(*) FROM ruin_audit_logs WHERE settlement=? AND year=? AND status='unstable'",
            (site, year),
        ).fetchone()
        if row and row[0] > 0:
            shocks.append(('ruin_audit_logs', 'RUIN_INSTABILITY', min(5, 2 + row[0])))
    if _has_table(db, 'talisman_audit_logs'):
        row = db.execute(
            "SELECT count(*) FROM talisman_audit_logs WHERE settlement=? AND year=? AND status='condemned'",
            (site, year),
        ).fetchone()
        if row and row[0] > 0:
            shocks.append(('talisman_audit_logs', 'TALISMAN_CONDEMNED', min(4, 1 + row[0])))
    if _has_table(db, 'artifact_audit_logs'):
        row = db.execute(
            "SELECT count(*) FROM artifact_audit_logs WHERE settlement=? AND year=? AND status='cracked'",
            (site, year),
        ).fetchone()
        if row and row[0] > 0:
            shocks.append(('artifact_audit_logs', 'ARTIFACT_CRACKED', min(4, 1 + row[0])))
    if _has_table(db, 'timber_audit_logs'):
        row = db.execute(
            "SELECT count(*) FROM timber_audit_logs WHERE settlement=? AND year=? AND status='depleted'",
            (site, year),
        ).fetchone()
        if row and row[0] > 0:
            shocks.append(('timber_audit_logs', 'TIMBER_DEPLETED', min(4, 1 + row[0])))
    if _has_table(db, 'granary_supply_logs'):
        row = db.execute(
            "SELECT count(*) FROM granary_supply_logs WHERE settlement=? AND year=? AND status='critical'",
            (site, year),
        ).fetchone()
        if row and row[0] > 0:
            shocks.append(('granary_supply_logs', 'GRANARY_CRITICAL', min(5, 2 + row[0])))
    if _has_table(db, 'household_audit_logs'):
        row = db.execute(
            "SELECT count(*) FROM household_audit_logs WHERE settlement=? AND year=? AND status='distressed'",
            (site, year),
        ).fetchone()
        if row and row[0] > 0:
            shocks.append(('household_audit_logs', 'HOUSEHOLD_AUDIT_DISTRESS', min(4, 2 + row[0])))
    if _has_table(db, 'waterway_audit_logs'):
        row = db.execute(
            "SELECT count(*) FROM waterway_audit_logs WHERE settlement=? AND year=? AND status='blocked'",
            (site, year),
        ).fetchone()
        if row and row[0] > 0:
            shocks.append(('waterway_audit_logs', 'WATERWAY_BLOCKED', min(4, 2 + row[0])))
    if _has_table(db, 'spring_vein_audits'):
        row = db.execute(
            "SELECT count(*) FROM spring_vein_audits WHERE settlement=? AND year=? AND status='exhausted'",
            (site, year),
        ).fetchone()
        if row and row[0] > 0:
            shocks.append(('spring_vein_audits', 'SPRING_VEIN_EXHAUSTED', min(5, 2 + row[0])))
    if _has_table(db, 'workshop_safety_audits'):
        row = db.execute(
            "SELECT count(*) FROM workshop_safety_audits WHERE settlement=? AND year=? AND status='hazardous'",
            (site, year),
        ).fetchone()
        if row and row[0] > 0:
            shocks.append(('workshop_safety_audits', 'WORKSHOP_HAZARD', min(4, 2 + row[0])))
    if _has_table(db, 'river_bank_audits'):
        row = db.execute(
            "SELECT count(*) FROM river_bank_audits WHERE settlement=? AND year=? AND status='breached'",
            (site, year),
        ).fetchone()
        if row and row[0] > 0:
            shocks.append(('river_bank_audits', 'RIVER_BANK_BREACH', min(5, 2 + row[0])))
    if _has_table(db, 'courier_audit_logs'):
        row = db.execute(
            "SELECT count(*) FROM courier_audit_logs WHERE settlement=? AND year=? AND status='severed'",
            (site, year),
        ).fetchone()
        if row and row[0] > 0:
            shocks.append(('courier_audit_logs', 'COURIER_SEVERED', min(4, 1 + row[0])))
    if _has_table(db, 'mint_reserve_audits'):
        row = db.execute(
            "SELECT count(*) FROM mint_reserve_audits WHERE settlement=? AND year=? AND status='debased'",
            (site, year),
        ).fetchone()
        if row and row[0] > 0:
            shocks.append(('mint_reserve_audits', 'MINT_RESERVE_DEBASED', min(5, 2 + row[0])))
    if _has_table(db, 'herb_garden_audits'):
        row = db.execute(
            "SELECT count(*) FROM herb_garden_audits WHERE settlement=? AND year=? AND status='blighted'",
            (site, year),
        ).fetchone()
        if row and row[0] > 0:
            shocks.append(('herb_garden_audits', 'HERB_GARDEN_BLIGHT', min(4, 2 + row[0])))
    if _has_table(db, 'auction_audit_logs'):
        row = db.execute(
            "SELECT count(*) FROM auction_audit_logs WHERE settlement=? AND year=? AND status='rigged'",
            (site, year),
        ).fetchone()
        if row and row[0] > 0:
            shocks.append(('auction_audit_logs', 'AUCTION_RIGGED', min(4, 1 + row[0])))
    if _has_table(db, 'climate_station_audits'):
        row = db.execute(
            "SELECT count(*) FROM climate_station_audits WHERE settlement=? AND year=? AND status='offline'",
            (site, year),
        ).fetchone()
        if row and row[0] > 0:
            shocks.append(('climate_station_audits', 'CLIMATE_STATION_OFFLINE', min(4, 1 + row[0])))
    if _has_table(db, 'salt_reserve_audits'):
        row = db.execute(
            "SELECT count(*) FROM salt_reserve_audits WHERE settlement=? AND year=? AND status='compromised'",
            (site, year),
        ).fetchone()
        if row and row[0] > 0:
            shocks.append(('salt_reserve_audits', 'SALT_RESERVE_COMPROMISED', min(4, 1 + row[0])))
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
                _record_service_impacts(db, cid, year, sev, hops)
                _publish_work_notices(db, cid, site, year, sev, origin_code)


def step(world, year):
    if not rules.get(world.db, 'failure-propagation-enabled'):
        return
    step_cascades(world.db, year)


def notify_work(db, event):
    """Recheck a versioned work order after its recorded upstream cascade."""
    row = db.execute('''SELECT work,version,reason FROM failure_work_notices
                        WHERE event=? AND result IS NULL''', (event.id,)).fetchone()
    if row is None:
        return
    work, version, reason = row
    order = tasks.lookup(db, work)
    result = 'work already changed'
    if order is not None and order.version == version:
        if tasks.interrupt(db, order, event.due_tick, reason, dispatched=True):
            result = 'work interrupted and escrow settled'
    db.execute('UPDATE failure_work_notices SET result=? WHERE event=?', (result, event.id))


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
            f'| {orig}:{code} sev {sev}/5 | {hops} hops'
        )


def inspect_work(db, page=1):
    """Show actual task invalidations and their settlement outcome."""
    for event, cascade, work, severity, reason, result in page_rows(
        db,
        '''SELECT event,cascade,work,severity,reason,result FROM failure_work_notices
           ORDER BY event DESC''', (), page,
    ):
        print(f'Notice #{event} | cascade #{cascade} | work #{work} | severity {severity}/5 '
              f'| {result or "pending"} | {reason}')


def inspect_impacts(db, page=1):
    """Show named downstream services that a cascade actually derated."""
    for cascade, year, service, impact, magnitude, detail in page_rows(
        db,
        '''SELECT cascade,year,service,impact,magnitude,detail FROM failure_service_impacts
           ORDER BY year DESC,id DESC''', (), page,
    ):
        print(f'Cascade #{cascade} yr {year} | {service}: {impact} ({magnitude}/5) | {detail}')
