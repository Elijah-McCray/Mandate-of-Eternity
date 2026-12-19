"""Observer data contract verifier and structured query-catalog inspector.

Implements Section 081 of the Mandate of Eternity specification:
- Verifies that every incremental schema table expected by registered observer
  metrics and reports is either cleanly installed or explicitly reported pending.
- Exposes read-only contract health checks, schema coverage ratios, and
  paginated table-row summaries without altering simulation state.
"""

from mandate_sim.runtime.registry import page_rows


EXPECTED_TABLES = (
    ('cultivation', 'technique_manifests'),
    ('cultivation', 'breakthrough_assessments'),
    ('cultivation', 'cognitive_profiles'),
    ('cultivation', 'formula_experiments'),
    ('cultivation', 'formation_networks'),
    ('cultivation', 'scheduled_seclusion_plans'),
    ('cultivation', 'meditation_halls'),
    ('cultivation', 'sect_infirmaries'),
    ('cultivation', 'body_tempering_regimens'),
    ('cultivation', 'dao_pavilions'),
    ('cultivation', 'pill_furnaces'),
    ('cultivation', 'sword_graves'),
    ('cultivation', 'beast_pens'),
    ('cultivation', 'incense_shrines'),
    ('cultivation', 'jade_slips'),
    ('runtime', 'causal_edges'),
    ('runtime', 'annual_replay_digests'),
    ('runtime', 'integrity_contracts'),
    ('runtime', 'integrity_snapshots'),
    ('runtime', 'quality_scorecards'),
    ('economy', 'material_lots'),
    ('economy', 'household_budgets'),
    ('economy', 'paper_mills'),
    ('economy', 'herb_gardens'),
    ('economy', 'timber_yards'),
    ('economy', 'kiln_works'),
    ('economy', 'granary_ledgers'),
    ('economy', 'toll_bridges'),
    ('economy', 'artisan_apprenticeships'),
    ('economy', 'dye_works'),
    ('economy', 'silk_looms'),
    ('economy', 'quarry_sites'),
    ('economy', 'fish_ponds'),
    ('economy', 'ice_houses'),
    ('institutions', 'boundary_markers'),
    ('institutions', 'watch_garrisons'),
    ('institutions', 'tribunal_benches'),
    ('institutions', 'civic_census_rolls'),
    ('institutions', 'archive_catalogs'),
    ('institutions', 'signal_beacons'),
    ('institutions', 'post_houses'),
    ('institutions', 'night_watches'),
    ('institutions', 'water_courts'),
    ('society', 'local_legends'),
    ('society', 'lineage_rites'),
    ('society', 'craft_songs'),
    ('society', 'chess_circles'),
    ('society', 'lantern_guilds'),
    ('society', 'reading_circles'),
    ('society', 'shrine_fairs'),
    ('population', 'midwife_posts'),
    ('population', 'elder_councils'),
    ('population', 'orphan_wards'),
    ('population', 'graveyard_registers'),
    ('population', 'kin_migrations'),
    ('world', 'convergence_leads'),
    ('world', 'calibrated_forecasts'),
    ('world', 'river_flood_events'),
    ('world', 'land_surveys'),
    ('world', 'spirit_springs'),
    ('world', 'drought_logs'),
    ('world', 'earthquake_records'),
    ('world', 'star_shower_records'),
    ('world', 'forest_fire_logs'),
    ('world', 'failure_cascades'),
    ('cultivation', 'resolved_encounters'),
    ('society', 'npc_decision_logs'),
    ('runtime', 'reasoning_budgets'),
    ('cultivation', 'engineered_constructs'),
    ('cultivation', 'continuity_anchors'),
    ('cultivation', 'pocket_domains'),
    ('cultivation', 'insight_seminars'),
    ('economy', 'cultural_craft_houses'),
    ('economy', 'logistics_dispatches'),
    ('economy', 'charter_compliance_audits'),
    ('cultivation', 'karma_accounts'),
    ('cultivation', 'discovered_realm_paths'),
    ('cultivation', 'composite_arts'),
    ('cultivation', 'site_spiritual_residues'),
    ('society', 'everyday_ritual_objects'),
    ('economy', 'profession_contracts'),
    ('cultivation', 'engineered_talismans'),
    ('economy', 'custody_vaults'),
    ('cultivation', 'energy_resonance_states'),
    ('cultivation', 'personal_gifts_curses'),
    ('institutions', 'institutional_traditions'),
    ('economy', 'insolvency_events'),
    ('institutions', 'territorial_charters'),
    ('world', 'climate_regime_states'),
    ('society', 'martial_schools'),
    ('society', 'tech_adoptions'),
    ('world', 'site_restoration_projects'),
    ('economy', 'qi_crop_terraces'),
    ('cultivation', 'husbandry_assignments'),
    ('cultivation', 'clinical_triage_records'),
    ('institutions', 'scripture_editions'),
    ('world', 'observatory_instruments'),
    ('economy', 'artifact_refinements'),
    ('cultivation', 'alchemy_recipe_versions'),
)


def installed_tables(db):
    return {
        row[0]
        for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
    }


def contract_report(db):
    """Return dict summarizing installed vs missing expected observer tables."""
    present = installed_tables(db)
    by_domain = {}
    missing = []
    rows_total = 0
    for domain, table in EXPECTED_TABLES:
        bucket = by_domain.setdefault(domain, {'installed': 0, 'total': 0, 'rows': 0})
        bucket['total'] += 1
        if table in present:
            count = db.execute(f'SELECT count(*) FROM {table}').fetchone()[0]
            bucket['installed'] += 1
            bucket['rows'] += count
            rows_total += count
        else:
            missing.append((domain, table))
    return {
        'installed': len(EXPECTED_TABLES) - len(missing),
        'total': len(EXPECTED_TABLES),
        'rows_total': rows_total,
        'missing': tuple(missing),
        'by_domain': by_domain,
    }


def inspect(db, page=1):
    report = contract_report(db)
    print(
        f"Observer contract | {report['installed']}/{report['total']} tables installed "
        f"| {report['rows_total']:,} total rows | {len(report['missing'])} pending"
    )
    for domain, stats in sorted(report['by_domain'].items()):
        print(
            f"  {domain:12s} | {stats['installed']:2d}/{stats['total']:2d} tables "
            f"| {stats['rows']:,} rows"
        )
    if report['missing']:
        print('  Missing tables:')
        for domain, table in report['missing'][:15]:
            print(f'    - {domain}.{table}')


def table_inventory(db, page=1):
    """Paginated read-only table row-count inventory across SQLite master."""
    for name, in page_rows(
        db,
        "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name",
        (),
        page,
        size=20,
    ):
        count = db.execute(f'SELECT count(*) FROM "{name}"').fetchone()[0]
        print(f'{name}: {count:,} rows')
