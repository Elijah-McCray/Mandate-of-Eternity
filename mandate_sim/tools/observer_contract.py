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
    ('economy', 'logistics_manifest_links'),
    ('cultivation', 'habitat_disturbance_inputs'),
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
    ('world', 'pollution_transport_logs'),
    ('world', 'pollution_transport_losses'),
    ('world', 'geomantic_recommendations'),
    ('world', 'geomantic_recommendation_outcomes'),
    ('economy', 'qi_crop_terraces'),
    ('cultivation', 'husbandry_assignments'),
    ('cultivation', 'clinical_triage_records'),
    ('institutions', 'scripture_editions'),
    ('world', 'observatory_instruments'),
    ('world', 'instrument_observations'),
    ('economy', 'artifact_refinements'),
    ('cultivation', 'alchemy_recipe_versions'),
    ('cultivation', 'soul_lamp_bonds'),
    ('cultivation', 'soul_incarnation_links'),
    ('economy', 'freight_manifests'),
    ('institutions', 'succession_proceedings'),
    ('institutions', 'doctrine_drift_logs'),
    ('society', 'rumor_claims'),
    ('society', 'rumor_deliveries'),
    ('economy', 'auction_escrow_lots'),
    ('economy', 'auction_escrow_bids'),
    ('population', 'estate_probate_cases'),
    ('cultivation', 'contribution_accounts'),
    ('cultivation', 'contribution_ledger'),
    ('world', 'expedition_party_logs'),
    ('world', 'expedition_map_entries'),
    ('cultivation', 'dao_principle_mastery'),
    ('cultivation', 'dao_synthesis_works'),
    ('economy', 'labor_contracts'),
    ('economy', 'labor_payroll_entries'),
    ('world', 'ruin_weathering_logs'),
    ('institutions', 'treaty_instruments'),
    ('institutions', 'treaty_compliance_logs'),
    ('cultivation', 'energy_vessels'),
    ('cultivation', 'vessel_charge_logs'),
    ('institutions', 'institution_charters'),
    ('institutions', 'charter_amendments'),
    ('institutions', 'branch_schisms'),
    ('economy', 'service_slots'),
    ('economy', 'service_reservations'),
    ('cultivation', 'technique_lineage_nodes'),
    ('cultivation', 'technique_lineage_edges'),
    ('economy', 'asset_titles'),
    ('economy', 'asset_leases'),
    ('society', 'personal_commitments'),
    ('society', 'commitment_memory_impacts'),
    ('institutions', 'offense_records'),
    ('institutions', 'enforcement_actions'),
    ('world', 'ecological_pollution_sites'),
    ('world', 'pollution_recovery_logs'),
    ('economy', 'loan_contracts'),
    ('economy', 'loan_payments'),
    ('cultivation', 'meridian_strain_records'),
    ('cultivation', 'meridian_recovery_logs'),
    ('cultivation', 'bloodline_expressions'),
    ('cultivation', 'bloodline_events'),
    ('economy', 'trade_escrow_orders'),
    ('economy', 'trade_escrow_events'),
    ('society', 'social_ties'),
    ('cultivation', 'inner_world_apertures'),
    ('cultivation', 'inner_world_logs'),
    ('world', 'storage_containers'),
    ('world', 'containment_events'),
    ('institutions', 'dissolution_settlements'),
    ('economy', 'currency_denominations'),
    ('economy', 'redenomination_events'),
    ('cultivation', 'legacy_wills'),
    ('world', 'site_access_policies'),
    ('world', 'site_discoveries'),
    ('world', 'site_visit_logs'),
    ('institutions', 'research_team_projects'),
    ('institutions', 'research_project_members'),
    ('cultivation', 'transmission_events'),
    ('economy', 'licensing_exams'),
    ('economy', 'profession_licenses'),
    ('society', 'religious_movements'),
    ('society', 'religious_schisms'),
    ('economy', 'spatial_corridors'),
    ('economy', 'spatial_dispatches'),
    ('economy', 'spatial_freight_manifest_links'),
    ('economy', 'spatial_corridor_periods'),
    ('society', 'working_memory_slots'),
    ('society', 'episodic_memories'),
    ('economy', 'supply_chain_contracts'),
    ('economy', 'supply_chain_deliveries'),
    ('economy', 'supply_component_stock'),
    ('economy', 'supply_component_events'),
    ('society', 'everyday_object_events'),
    ('cultivation', 'realm_definitions'),
    ('cultivation', 'realm_aliases'),
    ('cultivation', 'formation_instances'),
    ('cultivation', 'formation_anchors'),
    ('economy', 'artifact_maintenance_logs'),
    ('economy', 'standard_certifications'),
    ('society', 'household_obligations'),
    ('society', 'household_obligation_logs'),
    ('world', 'climate_year_states'),
    ('cultivation', 'talisman_charge_batches'),
    ('society', 'diplomatic_offers'),
    ('cultivation', 'alchemy_batches'),
    ('world', 'ruin_strata'),
    ('society', 'public_budget_allocations'),
    ('cultivation', 'tribulation_records'),
    ('cultivation', 'ascension_attempts'),
    ('cultivation', 'ascension_receipts'),
    ('economy', 'insurance_pools'),
    ('economy', 'insurance_claims'),
    ('world', 'trade_tariffs'),
    ('world', 'tariff_receipts'),
    ('cultivation', 'sect_rank_exams'),
    ('society', 'migration_records'),
    ('cultivation', 'pill_consumption_logs'),
    ('economy', 'harvest_records'),
    ('cultivation', 'beast_pedigrees'),
    ('society', 'archive_records'),
    ('society', 'archive_access_logs'),
    ('economy', 'workshop_bays'),
    ('economy', 'workshop_queue_jobs'),
    ('society', 'llm_budget_windows'),
    ('society', 'llm_advice_cache'),
    ('cultivation', 'sect_tribute_obligations'),
    ('economy', 'guild_market_shares'),
    ('cultivation', 'retreat_sessions'),
    ('world', 'trade_routes'),
    ('society', 'lineage_memorials'),
    ('economy', 'tax_exemptions'),
    ('cultivation', 'spiritual_oaths'),
    ('cultivation', 'construct_units'),
    ('cultivation', 'construct_worklogs'),
    ('society', 'cultural_festivals'),
    ('world', 'wild_herb_patches'),
    ('world', 'herb_forage_logs'),
    ('economy', 'courier_dispatches'),
    ('cultivation', 'dao_forum_sessions'),
    ('cultivation', 'dao_forum_participants'),
    ('economy', 'granary_reserves'),
    ('economy', 'granary_movements'),
    ('society', 'mentor_contracts'),
    ('world', 'ore_deposits'),
    ('world', 'ore_extraction_logs'),
    ('society', 'academy_enrollments'),
    ('world', 'water_wells'),
    ('cultivation', 'physical_scriptorium_copies'),
    ('economy', 'caravan_escorts'),
    ('society', 'strain_clinic_admissions'),
    ('world', 'crossing_bridges'),
    ('cultivation', 'watch_alarms'),
    ('economy', 'textile_batches'),
    ('economy', 'market_orders'),
    ('economy', 'market_sell_lots'),
    ('economy', 'market_order_events'),
    ('economy', 'market_order_matches'),
    ('economy', 'auction_material_custody'),
    ('economy', 'auction_material_title_events'),
    ('economy', 'auction_material_listings'),
    ('economy', 'material_storage_decay_periods'),
    ('economy', 'material_source_outputs'),
    ('economy', 'market_delivery_contracts'),
    ('cultivation', 'spiritual_roots'),
    ('cultivation', 'root_observations'),
    ('cultivation', 'root_observation_access'),
    ('economy', 'loan_disbursements'),
    ('economy', 'individual_wage_periods'),
    ('population', 'estate_supplemental_receipts'),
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
