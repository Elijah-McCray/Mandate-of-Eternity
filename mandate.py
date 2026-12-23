"""Mandate of Eternity v0.0.4: headless SQLite simulation prototype."""
import argparse
import random
import sqlite3
import shlex
import sys
import time
from contextlib import closing
from pathlib import Path
from mandate_sim.society import society
from mandate_sim.world import civilization
from mandate_sim.cultivation import cultivation
from mandate_sim.economy import economy
from mandate_sim.economy import construct_components
from mandate_sim.economy import spatial_storage
from mandate_sim.economy import heirlooms
from mandate_sim.institutions import written_languages
from mandate_sim.institutions import calligraphy
from mandate_sim.institutions import scripture
from mandate_sim.population import households
from mandate_sim.population import health
from mandate_sim.population import mortal_anchors
from mandate_sim.population import life_chapters
from mandate_sim.population import local_chronicles
from mandate_sim.population import clinical_followups
from mandate_sim.cultivation import artifacts, artifact_work
from mandate_sim.population import education
from mandate_sim.world import frontier
from mandate_sim.institutions import governance
from mandate_sim.cultivation import herbalism
from mandate_sim.cultivation import alchemy, alchemy_work
from mandate_sim.cultivation import expeditions
from mandate_sim.institutions import community
from mandate_sim.economy import caravans
from mandate_sim.world import observer
from mandate_sim.world import climate
from mandate_sim.emergencies import civil_protection
from mandate_sim.emergencies import reconstruction
from mandate_sim.emergencies import incident_history
from mandate_sim.emergencies import recovery_aid
from mandate_sim.emergencies import hazard_planning
from mandate_sim.economy import dryland_farming
from mandate_sim.emergencies import evacuation
from mandate_sim.emergencies import resettlement
from mandate_sim.institutions import sects
from mandate_sim.institutions import clans
from mandate_sim.cultivation import bloodlines
from mandate_sim.cultivation import anatomy
from mandate_sim.cultivation import inner_worlds
from mandate_sim.cultivation import energy as spiritual_energy
from mandate_sim.cultivation import stratigraphy
from mandate_sim.cultivation import archaeology
from mandate_sim.cultivation import gift_expression
from mandate_sim.cultivation import paths
from mandate_sim.cultivation import tribulations, advancement, trial_stages, conditions
from mandate_sim.population import spiritual_care
from mandate_sim.institutions import field_studies
from mandate_sim.cultivation import formations
from mandate_sim.cultivation import formation_work
from mandate_sim.cultivation import talismans
from mandate_sim.cultivation import talisman_work
from mandate_sim.runtime import institution_work, causality_log, integrity_ledger, quality_metrics, llm_replay
from mandate_sim.world import rules
from mandate_sim.world import setting_profiles
from mandate_sim.world import spiritual_laws
from mandate_sim.cultivation import encounters, personal_styles, frontier_realms, puppets, karma, beast_bonds, tribulation_byproducts, secret_domains, unorthodox_arts, scripture_translation, long_seclusion, ancestral_legacies, residual_wills, alchemy_lineages, talisman_schools, formation_blueprints, artifact_lineages, medicine_research, special_gifts, dao_debates, sect_scriptoria, meridian_diagrams, vessel_refining, dao_texts, sect_relics, meditation_halls, sect_infirmaries, body_tempering, dao_pavilions, pill_furnaces, sword_graves, beast_pens, incense_shrines, jade_slips, technique_compiler, breakthrough_pipeline, cognitive_state, recipe_science, formation_engineering, seclusion_scheduler, archaeology_layers, genetics_expression, anatomy_blueprints, technique_invention, domain_equilibrium, encounter_resolution, construct_engineering, identity_continuity, pocket_domain_ops, collective_insight, karma_recognition, realm_discoveries, composite_arts, spiritual_residues, talisman_engineering, energy_resonance, gift_curses, husbandry_contracts, clinical_triage, recipe_lineages, soul_lineage, sect_contributions, dao_synthesis, vessel_custody, technique_lineage_dag, anatomy_strain, bloodline_awakening, inner_world_states, legacy_wills, scripture_transmission, realm_catalog, formation_arrays, talisman_stocks, alchemy_batches, tribulation_logs, ascension_gates, sect_examinations, pill_consumption, beast_lineages, sect_tributes, meditation_retreats, karma_oaths, construct_worklogs, dao_debates_log, sect_scriptorium_copies, sect_alarms, translation_drift, formation_calibration, talisman_tests, alchemy_trials, artifact_appraisals, sect_relic_audits, sect_archive_audits, herb_drying, sect_tomb_watches, pill_audits, sect_scripture_exams, sect_alchemy_orders, sect_ward_patrols, sect_tribulation_preps, karma_audits, sect_disciple_audits, foundation_audits, meridian_audits, sparring_audits, technique_audits, inner_world_audits, bloodline_audits, formation_audits, alchemy_audits, sect_talisman_audits, artifact_audits, sect_doctrine_audits, sect_seclusion_audits, sect_scripture_vault_audits, sect_herbal_garden_audits, sect_pill_vault_audits, sect_tomb_audits
from mandate_sim.world import divination_records, rare_phenomena, depletion_recovery, climate_anomalies, mineral_veins, river_floods, land_surveys, spirit_springs, drought_logs, earthquake_records, star_showers, forest_fires, civic_summary, opportunity_convergence, forecast_calibration, ecology_dynamics, schema_contract, era_dynamics, failure_propagation, climate_regimes, site_restoration, geomantic_planning, instrument_registry, expedition_parties, ruin_decay, pollution_recovery, pollution_transport, containment_custody, site_knowledge, climate_seasons, ruin_strata, market_tariffs, trade_routes, herb_foraging, mineral_quarries, water_wells, bridge_tolls, divination_accuracy, ruin_expeditions, beacon_signals, timber_felling, river_gauges, spring_audits, levee_repairs, drought_rationing, quarry_audits, well_repairs, climate_audits, site_audits, bridge_audits, soil_audits, beast_health_audits, storage_audits, pollution_audits, mine_audits, ruin_audits, timber_audits, waterway_audits, spring_vein_audits, river_bank_audits, climate_station_audits
from mandate_sim.economy import auctions, spiritual_arts, trade_standards, spatial_logistics, spirit_agriculture, guild_charters, merchant_caravans, public_works, courier_guilds, guild_markets, irrigation_networks, salt_and_iron, river_barges, tea_houses, paper_mills, herb_gardens, timber_yards, kiln_works, granary_ledgers, toll_bridges, artisan_apprentices, dye_works, silk_looms, quarry_sites, fish_ponds, ice_houses, material_provenance, household_ledgers, crafting_engine, artifact_lifecycle, market_clearing, specialization_index, cultural_crafts, relay_logistics, standards_compliance, profession_contracts, custody_vaults, economic_edge_cases, spirit_terraces, artifact_refinement, freight_network, auction_clearing, labor_contracts, service_bookings, asset_leases, loan_ledger, guild_escrow, currency_reform, guild_licensing, spatial_freight, production_networks, artifact_maintenance, standard_certifications, insurance_pools, harvest_ledgers, workshop_queues, guild_monopolies, guild_charters_tax, courier_dispatches, granary_reserves, caravan_escorts, dye_textiles, cuisine_batches, guild_auctions, ferry_crossings, canal_dredging, salt_works, paper_batches, granary_inspections, dye_harvests, iron_smelting, warehouse_audits, guild_fines, toll_audits, guild_audits, caravan_audits, mint_audits, market_audits, workshop_audits, dock_audits, insurance_audits, credit_audits, freight_audits, tariff_audits, granary_supply_audits, guild_charter_audits, workshop_safety_audits, mint_reserve_audits, auction_audits, salt_reserve_audits
from mandate_sim.institutions import sect_alliances, academies, law_codices, charity_halls, boundary_markers, watch_garrisons, tribunal_records, civic_censuses, archive_catalogs, signal_beacons, post_houses, night_watches, water_courts, org_governance, diplomacy_ledger, research_quality, institutional_traditions, territorial_charters, scripture_editions, succession_engine, treaty_enforcement, institution_charters, law_enforcement, institutional_dissolution, research_teams, tribunal_rulings, boundary_surveys, census_audits, charter_reviews, tax_remittances, granary_transfers, school_audits, relief_audits, treaty_audits, prison_audits, archive_audits, law_audits, succession_audits, relief_fund_audits, cadastral_audits, boundary_post_audits
from mandate_sim.society import everyday_rituals, oral_history, martial_curricula, festivals_calendar, dialect_shifts, seasonal_fairs, local_legends, lineage_rites, craft_songs, chess_circles, lantern_guilds, book_clubs, shrine_fairs, decision_engine, ordinary_objects, combat_schools, tech_adoption, rumor_provenance, personal_commitments, relationship_ties, religion_doctrines, episodic_memory, household_care, diplomatic_envoys, public_budgets, migration_waves, archive_redactions, llm_budget_ledger, lineage_memorials, festival_attendance, apprentice_mentors, academy_enrollments, clinic_patients, music_troupes, orphan_placements, night_patrols, guild_elections, courier_stations, scholar_debates, almanac_editions, apprentice_exams, clinic_supplies, fire_watches, rumor_audits, charity_audits, lineage_audits, academy_audits, clinic_audits, patrol_audits, diplomacy_audits, household_audits, school_funding_audits, courier_audits, festival_audits, orphanage_audits
from mandate_sim.population import family_chronicles, midwife_records, elder_councils, orphan_wards, graveyard_registers, kin_migrations, genealogy_graph, education_outcomes, estate_settlement
from mandate_sim.tools import content_packs as pack_registry, god_mode, observer_contract, archive_bundles, world_digest, counter_definitions
from mandate_sim.world import cosmic_cycles
from mandate_sim.world import restoration
from mandate_sim.cultivation import visitors
from mandate_sim.cultivation import fauna
from mandate_sim.economy import projects
from mandate_sim.society import bonds
from mandate_sim.society import news
from mandate_sim.world import watersheds
from mandate_sim.economy import agriculture
from mandate_sim.economy import finance
from mandate_sim.economy import workshops
from mandate_sim.society import festivals
from mandate_sim.society import festival_arts
from mandate_sim.society import hospitality
from mandate_sim.society import creative_works
from mandate_sim.population import schools
from mandate_sim.population import school_access
from mandate_sim.population import school_curricula
from mandate_sim.economy import facility_operations
from mandate_sim.economy import clinic_operations
from mandate_sim.economy import waystation_services
from mandate_sim.runtime import dependencies
from mandate_sim.institutions import appropriations
from mandate_sim.institutions import colloquia
from mandate_sim.institutions import civic_queue
from mandate_sim.population import personal_names
from mandate_sim.economy import warranties
from mandate_sim.economy import household_civic_orders
from mandate_sim.economy import craft_lessons
from mandate_sim.economy import craft_rediscovery
from mandate_sim.economy import civic_maintenance_work
from mandate_sim.economy import household_repairs
from mandate_sim.population import household_wills
from mandate_sim.economy import facility_history
from mandate_sim.economy import depot_capacity
from mandate_sim.runtime import metrics
from mandate_sim.runtime import world_identity
from mandate_sim.society import family_gatherings
from mandate_sim.society import festival_packs, hospitality_packs
from mandate_sim.society import theory_mind
from mandate_sim.society import advisor_budget
from mandate_sim.society import advisor_queue, decision_broker
from mandate_sim.economy import commission_demand, facility_access, lot_holds, material_holds
from mandate_sim.economy import object_dependencies
from mandate_sim.population import school_tutoring
from mandate_sim.cultivation import local_lessons, manuscript_studies, replications, technique_trials
from mandate_sim.cultivation import manuscript_writing
from mandate_sim.world import records_view
from mandate_sim.population import school_transfers
from mandate_sim.population import teacher_recruitment
from mandate_sim.population import school_meals
from mandate_sim.institutions import training_grants
from mandate_sim.population import apprentice_transfers
from mandate_sim.institutions import credential_recognition
from mandate_sim.institutions import workshop_sponsorship
from mandate_sim.economy import workshop_procurement
from mandate_sim.economy import workshop_succession
from mandate_sim.economy import workshop_upgrades
from mandate_sim.economy import guild_tools
from mandate_sim.economy import civic_fittings, civic_repair_aid, civic_repair_priority, civic_repair_reserves
from mandate_sim.population import guardianship
from mandate_sim.institutions import appeals
from mandate_sim.institutions import petitions
from mandate_sim.institutions import case_law
from mandate_sim.institutions import archive_loans
from mandate_sim.institutions import archive_work
from mandate_sim.institutions import archive_storage
from mandate_sim.institutions import archive_bookings
from mandate_sim.institutions import civic_rooms
from mandate_sim.institutions import design_licenses
from mandate_sim.population import tenancies
from mandate_sim.economy import crop_mutuals
from mandate_sim.economy import goods_shipments
from mandate_sim.economy import project_labor
from mandate_sim.economy import ordinary_goods
from mandate_sim.economy import standards
from mandate_sim.economy import construction_phases
from mandate_sim.economy import object_custody
from mandate_sim.economy import craft_comparisons
from mandate_sim.economy import household_credit
from mandate_sim.world import provenance
from mandate_sim.world import causal_effects
from mandate_sim.institutions import federations
from mandate_sim.institutions import elections
from mandate_sim.economy import roads
from mandate_sim.economy import freight_road_priority
from mandate_sim.institutions import guilds
from mandate_sim.economy import markets
from mandate_sim.tools import audit
from mandate_sim.tools import reports
from mandate_sim.tools import checkpoints
from mandate_sim.tools import history_archive
from mandate_sim.cultivation import pilgrimages
from mandate_sim.tools import annals
from mandate_sim.tools import benchmark
from mandate_sim.population import pensions
from mandate_sim.society import rituals
from mandate_sim.society import aspirations
from mandate_sim.society import intentions
from mandate_sim.society import local_advisor
from mandate_sim.society import philosophies
from mandate_sim.cultivation import dao, retreats
from mandate_sim.cultivation import group_practice
from mandate_sim.cultivation import structure_work
from mandate_sim.cultivation import capability
from mandate_sim.world import eras
from mandate_sim.population import genealogy
from mandate_sim.cultivation import ruins
from mandate_sim.society import oaths
from mandate_sim.tools import directory
from mandate_sim.emergencies import relief
from mandate_sim.institutions import libraries, replication_reports
from mandate_sim.institutions import envoys
from mandate_sim.institutions import tournaments
from mandate_sim.population import household_transitions
from mandate_sim.cultivation import mentorship
from mandate_sim.population import biographies
from mandate_sim.population import mobility
from mandate_sim.population import demography
from mandate_sim.population import expertise
from mandate_sim.world import atlas
from mandate_sim.institutions import blocs
from mandate_sim.institutions import rivalries
from mandate_sim.institutions import sect_councils
from mandate_sim.institutions import league_accords
from mandate_sim.institutions import sect_finance
from mandate_sim.institutions import sect_vaults
from mandate_sim.institutions import sect_instruction
from mandate_sim.institutions import sect_research
from mandate_sim.cultivation import technique_history
from mandate_sim.economy import household_trades
from mandate_sim.economy import household_markets
from mandate_sim.economy import working_capital
from mandate_sim.economy import trade_fairs
from mandate_sim.cultivation import meridians
from mandate_sim.cultivation import spirit_senses
from mandate_sim.cultivation import gift_guidance
from mandate_sim.population import housing
from mandate_sim.population import relocation
from mandate_sim.population import journey_supplies
from mandate_sim.cultivation import cultivation_disciplines
from mandate_sim.cultivation import spirit_wells, ambient, daily_practice
from mandate_sim.cultivation import technique_forms
from mandate_sim.cultivation import beast_bonds
from mandate_sim.cultivation import husbandry
from mandate_sim.cultivation import symbiosis
from mandate_sim.cultivation import beast_disciplines
from mandate_sim.population import legacies
from mandate_sim.institutions import dynasties
from mandate_sim.cultivation import soul_echoes
from mandate_sim.cultivation import secret_legacies
from mandate_sim.institutions import clan_education
from mandate_sim.economy import river_trade
from mandate_sim.economy import grain_banks
from mandate_sim.economy import grain_contracts
from mandate_sim.economy import warehouses
from mandate_sim.economy import ferries
from mandate_sim.runtime import scheduler, tasks
from mandate_sim.runtime import reservations
from mandate_sim.runtime import work_contracts
from mandate_sim.runtime.registry import Registry, Query
from mandate_sim.world import fields
from mandate_sim.world import astronomy
from mandate_sim.world import geomancy
from mandate_sim.economy import production, services
from mandate_sim import research
from mandate_sim.institutions import lectures
from mandate_sim.society import beliefs
from mandate_sim.cultivation import foundations, inner_life, composites, obligations, imprints, continuity
from mandate_sim.cultivation import knowledge_provenance
from mandate_sim.cultivation import architecture_research
from mandate_sim.institutions import archive_couriers
from mandate_sim.institutions import research_partnerships

DOMAINS = Registry()
DOMAINS.register(
    actions={name: foundations.resolve for name in foundations.PRACTICES},
    events={'reserve_payment': obligations.payment},
    queries=(
        Query('imprints', 'SITE', imprints.inspect),
        Query('residue-custody', 'ORGANIZATION', imprints.inspect_custody),
        Query('support', 'PERSON', obligations.inspect),
        Query('composites', 'PERSON', composites.inspect),
        Query('foundation', 'PERSON', foundations.inspect, False),
        Query('foundation-life', 'PERSON', foundations.inspect_life_constraints),
        Query('breakthrough-plans', 'PERSON', advancement.inspect),
        Query('trial-stages', 'PERSON', trial_stages.inspect),
        Query('conditions', 'PERSON', conditions.inspect),
        Query('care-cases', 'PERSON', spiritual_care.inspect),
        Query('applied-studies', 'SITE', field_studies.inspect),
        Query('spiritual-condition', 'CONDITION', conditions.history),
        Query('tonic-history', 'PERSON', conditions.doses),
        Query('bottlenecks', 'PERSON', advancement.inspect_barriers),
        Query('heart', 'PERSON', inner_life.inspect),
        Query('work', 'PERSON', tasks.inspect),
        Query('knowledge', 'PERSON', knowledge_provenance.inspect),
        Query('technique-knowledge', 'PERSON', cultivation.inspect_knowledge, paginated=False),
        Query('reservations', 'PERSON', reservations.inspect),
        Query('reservation-board', '', reservations.inspect_all, global_query=True),
        Query('public-care', 'SETTLEMENT', guardianship.inspect_settlement),
        Query('laws', '', spiritual_laws.inspect, global_query=True),
        Query('discovered-laws', 'SITE', spiritual_laws.inspect_site),
        Query('encounters', 'PERSON', encounters.inspect),
        Query('site-encounters', 'SITE', encounters.inspect_site),
        Query('styles', 'PERSON', personal_styles.inspect),
        Query('style-lineage', 'STYLE', personal_styles.inspect_lineage),
        Query('frontier-realms', '', frontier_realms.inspect, global_query=True),
        Query('ascensions', '', frontier_realms.inspect_ascended, global_query=True),
        Query('auctions', '', auctions.inspect, global_query=True),
        Query('site-auctions', 'SITE', auctions.inspect_site),
        Query('puppets', 'SITE', puppets.inspect),
        Query('puppet-logs', 'PUPPET', puppets.inspect_logs),
        Query('puppet-assignments', 'SITE', puppets.inspect_assignments),
        Query('puppet-controllers', 'SITE', puppets.inspect_controllers),
        Query('spiritual-arts', 'SITE', spiritual_arts.inspect),
        Query('spiritual-art-professions', 'PERSON', spiritual_arts.inspect_professions),
        Query('rituals', 'SITE', everyday_rituals.inspect),
        Query('opportunities', 'SITE', everyday_rituals.inspect_opportunities),
        Query('karma', 'PERSON', karma.inspect),
        Query('omens', 'SITE', karma.inspect_omens),
        Query('beast-bonds', 'PERSON', beast_bonds.inspect),
        Query('standards', '', trade_standards.inspect, global_query=True),
        Query('site-standards', 'SITE', trade_standards.inspect_site),
        Query('byproducts', 'SITE', tribulation_byproducts.inspect),
        Query('secret-domains', '', lambda db,
              page=1: secret_domains.inspect(db, None, page), global_query=True),
        Query('site-domains', 'SITE', secret_domains.inspect),
        Query('domain-expeditions', 'DOMAIN', secret_domains.inspect_expeditions),
        Query('oral-history', 'SITE', oral_history.inspect),
        Query('unorthodox', '', unorthodox_arts.inspect, global_query=True),
        Query('spatial-nodes', '', spatial_logistics.inspect, global_query=True),
        Query('spatial-transfers', '', spatial_logistics.inspect_transfers, global_query=True),
        Query('spatial-routes', '', spatial_logistics.inspect_routes, global_query=True),
        Query('scripture-fragments', 'SITE', scripture_translation.inspect),
        Query('fragment-translations', 'FRAGMENT', scripture_translation.inspect_translations),
        Query('deep-seclusions', 'PERSON', long_seclusion.inspect),
        Query('ancestral-legacies', '', lambda db,
              page=1: ancestral_legacies.inspect(db, None, page), global_query=True),
        Query('site-legacies', 'SITE', ancestral_legacies.inspect),
        Query('spirit-terraces', 'SITE', spirit_agriculture.inspect),
        Query('residual-wills', 'SITE', residual_wills.inspect),
        Query('sect-alliances', '', sect_alliances.inspect, global_query=True),
        Query('guild-charters', '', lambda db,
              page=1: guild_charters.inspect(db, None, page), global_query=True),
        Query('site-charters', 'SITE', guild_charters.inspect),
        Query('alchemy-lineages', '', lambda db,
              page=1: alchemy_lineages.inspect(db, None, page), global_query=True),
        Query('site-alchemy-lineages', 'SITE', alchemy_lineages.inspect),
        Query('talisman-schools', '', lambda db,
              page=1: talisman_schools.inspect(db, None, page), global_query=True),
        Query('formation-blueprints', '', lambda db,
              page=1: formation_blueprints.inspect(db, None, page), global_query=True),
        Query('site-blueprints', 'SITE', formation_blueprints.inspect),
        Query('forging-lineages', '', lambda db,
              page=1: artifact_lineages.inspect(db, None, page), global_query=True),
        Query('clinical-protocols', '', lambda db,
              page=1: medicine_research.inspect(db, None, page), global_query=True),
        Query('divination', '', lambda db, page=1: divination_records.inspect(
            db, None, page), global_query=True),
        Query('martial-curricula', '', lambda db,
              page=1: martial_curricula.inspect(db, None, page), global_query=True),
        Query('rare-phenomena', '', rare_phenomena.inspect, global_query=True),
        Query('caravans', '', lambda db, page=1: merchant_caravans.inspect(
            db, None, page), global_query=True),
        Query('site-caravans', 'SITE', merchant_caravans.inspect),
        Query('caravan-journeys', '', caravans.inspect, paginated=False, global_query=True),
        Query('innate-gifts', '', lambda db,
              page=1: special_gifts.inspect(db, None, page), global_query=True),
        Query('public-works', '', lambda db,
              page=1: public_works.inspect(db, None, page), global_query=True),
        Query('site-public-works', 'SITE', public_works.inspect),
        Query('academies', '', academies.inspect, global_query=True),
        Query('dao-debates', '', lambda db,
              page=1: dao_debates.inspect(db, None, page), global_query=True),
        Query('ecology', '', lambda db, page=1: depletion_recovery.inspect(
            db, None, page), global_query=True),
        Query('festival-calendar', '', lambda db,
              page=1: festivals_calendar.inspect(db, None, page), global_query=True),
        Query('family-chronicles', '', lambda db,
              page=1: family_chronicles.inspect(db, None, page), global_query=True),
        Query('law-codices', '', lambda db,
              page=1: law_codices.inspect(db, None, page), global_query=True),
        Query('courier-relays', '', courier_guilds.inspect, global_query=True),
        Query('scriptoria', '', sect_scriptoria.inspect, global_query=True),
        Query('climate-anomalies', '', lambda db,
              page=1: climate_anomalies.inspect(db, None, page), global_query=True),
        Query('price-indexes', '', lambda db,
              page=1: guild_markets.inspect(db, None, page), global_query=True),
        Query('meridian-diagrams', '', lambda db,
              page=1: meridian_diagrams.inspect(db, None, page), global_query=True),
        Query('irrigation', '', irrigation_networks.inspect, global_query=True),
        Query('dialects', '', dialect_shifts.inspect, global_query=True),
        Query('tempered-vessels', '', lambda db,
              page=1: vessel_refining.inspect(db, None, page), global_query=True),
        Query('commodity-works', '', lambda db,
              page=1: salt_and_iron.inspect(db, None, page), global_query=True),
        Query('charity-halls', '', charity_halls.inspect, global_query=True),
        Query('dao-texts', '', lambda db, page=1: dao_texts.inspect(db, None, page), global_query=True),
        Query('river-barges', '', river_barges.inspect, global_query=True),
        Query('troupe-visits', '', lambda db,
              page=1: seasonal_fairs.inspect(db, None, page), global_query=True),
        Query('sect-relics', '', sect_relics.inspect, global_query=True),
        Query('teahouses', '', tea_houses.inspect, global_query=True),
        Query('mineral-veins', '', lambda db,
              page=1: mineral_veins.inspect(db, None, page), global_query=True),
        Query('meditation-halls', '', meditation_halls.inspect, global_query=True),
        Query('paper-mills', '', paper_mills.inspect, global_query=True),
        Query('boundary-markers', '', boundary_markers.inspect, global_query=True),
        Query('sect-infirmaries', '', sect_infirmaries.inspect, global_query=True),
        Query('herb-gardens', '', herb_gardens.inspect, global_query=True),
        Query('watch-garrisons', '', watch_garrisons.inspect, global_query=True),
        Query('body-tempering', '', body_tempering.inspect, global_query=True),
        Query('timber-yards', '', timber_yards.inspect, global_query=True),
        Query('river-floods', '', river_floods.inspect, global_query=True),
        Query('dao-pavilions', '', dao_pavilions.inspect, global_query=True),
        Query('kiln-works', '', kiln_works.inspect, global_query=True),
        Query('tribunal-records', '', tribunal_records.inspect, global_query=True),
        Query('granary-ledgers', '', granary_ledgers.inspect, global_query=True),
        Query('toll-bridges', '', toll_bridges.inspect, global_query=True),
        Query('apprenticeships', '', artisan_apprentices.inspect, global_query=True),
        Query('site-apprenticeships', 'SETTLEMENT', education.inspect),
        Query('civic-censuses', '', civic_censuses.inspect, global_query=True),
        Query('archive-catalogs', '', archive_catalogs.inspect, global_query=True),
        Query('local-legends', '', local_legends.inspect, global_query=True),
        Query('lineage-rites', '', lineage_rites.inspect, global_query=True),
        Query('craft-songs', '', craft_songs.inspect, global_query=True),
        Query('land-surveys', '', land_surveys.inspect, global_query=True),
        Query('spirit-springs', '', spirit_springs.inspect, global_query=True),
        Query('midwife-posts', '', midwife_records.inspect, global_query=True),
        Query('elder-councils', '', elder_councils.inspect, global_query=True),
        Query('orphan-wards', '', orphan_wards.inspect, global_query=True),
        Query('pill-furnaces', '', pill_furnaces.inspect, global_query=True),
        Query('sword-graves', '', sword_graves.inspect, global_query=True),
        Query('beast-pens', '', beast_pens.inspect, global_query=True),
        Query('incense-shrines', '', incense_shrines.inspect, global_query=True),
        Query('jade-slips', '', jade_slips.inspect, global_query=True),
        Query('dye-works', '', dye_works.inspect, global_query=True),
        Query('silk-looms', '', silk_looms.inspect, global_query=True),
        Query('quarry-sites', '', quarry_sites.inspect, global_query=True),
        Query('fish-ponds', '', fish_ponds.inspect, global_query=True),
        Query('ice-houses', '', ice_houses.inspect, global_query=True),
        Query('signal-beacons', '', signal_beacons.inspect, global_query=True),
        Query('post-houses', '', post_houses.inspect, global_query=True),
        Query('night-watches', '', night_watches.inspect, global_query=True),
        Query('water-courts', '', water_courts.inspect, global_query=True),
        Query('drought-logs', '', drought_logs.inspect, global_query=True),
        Query('chess-circles', '', chess_circles.inspect, global_query=True),
        Query('lantern-guilds', '', lantern_guilds.inspect, global_query=True),
        Query('book-clubs', '', book_clubs.inspect, global_query=True),
        Query('earthquakes', '', earthquake_records.inspect, global_query=True),
        Query('star-showers', '', star_showers.inspect, global_query=True),
        Query('graveyards', '', graveyard_registers.inspect, global_query=True),
        Query('forest-fires', '', forest_fires.inspect, global_query=True),
        Query('shrine-fairs', '', shrine_fairs.inspect, global_query=True),
        Query('kin-migrations', '', kin_migrations.inspect, global_query=True),
        Query('civic-summary', '', civic_summary.inspect, global_query=True),
        Query('technique-manifests', '', lambda db,
              page=1: technique_compiler.inspect(db, None, page), global_query=True),
        Query('replay-digests', '', causality_log.inspect, global_query=True),
        Query('integrity-snapshots', '', integrity_ledger.inspect, global_query=True),
        Query('breakthrough-assessments', '', lambda db, page=1: breakthrough_pipeline.inspect(db, None, page), global_query=True),
        Query('cognitive-profiles', '', lambda db, page=1: cognitive_state.inspect(db, None, page), global_query=True),
        Query('formula-experiments', '', recipe_science.inspect, global_query=True),
        Query('formation-networks', '', formation_engineering.inspect, global_query=True),
        Query('scheduled-seclusions', '', lambda db, page=1: seclusion_scheduler.inspect(db, None, page), global_query=True),
        Query('convergence-leads', '', opportunity_convergence.inspect, global_query=True),
        Query('forecast-calibration', '', forecast_calibration.inspect, global_query=True),
        Query('material-lots', '', material_provenance.inspect, global_query=True),
        Query('household-budgets', '', household_ledgers.inspect, global_query=True),
        Query('quality-scorecards', '', quality_metrics.inspect, global_query=True),
        Query('observer-contract', '', observer_contract.inspect, global_query=True),
        Query('table-inventory', '', observer_contract.table_inventory, global_query=True),
        Query('archive-bundles', '', archive_bundles.inspect, global_query=True),
        Query('craft-orders', '', crafting_engine.inspect, global_query=True),
        Query('demographic-snapshots', '', genealogy_graph.inspect, global_query=True),
        Query('tracked-artifacts', '', artifact_lifecycle.inspect, global_query=True),
        Query('habitat-zones', '', ecology_dynamics.inspect, global_query=True),
        Query('excavation-sites', '', archaeology_layers.inspect, global_query=True),
        Query('schema-contract', '', schema_contract.inspect, global_query=True),
        Query('aptitude-profiles', '', genetics_expression.inspect, global_query=True),
        Query('anatomy-plans', '', anatomy_blueprints.inspect, global_query=True),
        Query('org-governance', '', org_governance.inspect, global_query=True),
        Query('diplomacy-relations', '', diplomacy_ledger.inspect, global_query=True),
        Query('market-clearings', '', market_clearing.inspect, global_query=True),
        Query('market-orders', '', market_clearing.inspect_orders, global_query=True),
        Query('spiritual-roots', 'PERSON', genetics_expression.inspect_roots),
        Query('technique-drafts', '', technique_invention.inspect, global_query=True),
        Query('domain-equilibrium', '', domain_equilibrium.inspect, global_query=True),
        Query('spiritual-tides', '', era_dynamics.inspect, global_query=True),
        Query('education-records', '', education_outcomes.inspect, global_query=True),
        Query('specialization-profiles', '', specialization_index.inspect, global_query=True),
        Query('research-quality', '', research_quality.inspect, global_query=True),
        Query('world-digest', '', world_digest.inspect, global_query=True),
        Query('failure-cascades', '', failure_propagation.inspect, global_query=True),
        Query('failure-work-notices', '', failure_propagation.inspect_work, global_query=True),
        Query('failure-service-impacts', '', failure_propagation.inspect_impacts, global_query=True),
        Query('discipleship-outcomes', '', mentorship.inspect_outcomes, global_query=True),
        Query('resolved-encounters', '', encounter_resolution.inspect, global_query=True),
        Query('npc-decisions', '', decision_engine.inspect, global_query=True),
        Query('reasoning-budgets', '', llm_replay.inspect, global_query=True),
        Query('engineered-constructs', '', construct_engineering.inspect, global_query=True),
        Query('identity-anchors', '', identity_continuity.inspect, global_query=True),
        Query('pocket-domains', '', pocket_domain_ops.inspect, global_query=True),
        Query('teaching-sessions', '', collective_insight.inspect, global_query=True),
        Query('cultural-crafts', '', cultural_crafts.inspect, global_query=True),
        Query('logistics-dispatches', '', relay_logistics.inspect, global_query=True),
        Query('charter-audits', '', standards_compliance.inspect, global_query=True),
        Query('karma-accounts', '', karma_recognition.inspect, global_query=True),
        Query('discovered-realms', '', realm_discoveries.inspect, global_query=True),
        Query('composite-arts', '', composite_arts.inspect, global_query=True),
        Query('site-residues', '', spiritual_residues.inspect, global_query=True),
        Query('ordinary-objects', '', ordinary_objects.inspect, global_query=True),
        Query('counter-definitions', '', counter_definitions.inspect, global_query=True),
        Query('profession-contracts', '', profession_contracts.inspect, global_query=True),
        Query('engineered-talismans', '', talisman_engineering.inspect, global_query=True),
        Query('custody-vaults', '', custody_vaults.inspect, global_query=True),
        Query('energy-resonance', '', energy_resonance.inspect, global_query=True),
        Query('gifts-curses', '', gift_curses.inspect, global_query=True),
        Query('org-traditions', '', institutional_traditions.inspect, global_query=True),
        Query('insolvency-events', '', economic_edge_cases.inspect, global_query=True),
        Query('territorial-charters', '', territorial_charters.inspect, global_query=True),
        Query('climate-regimes', '', climate_regimes.inspect, global_query=True),
        Query('martial-schools', '', combat_schools.inspect, global_query=True),
        Query('tech-adoptions', '', tech_adoption.inspect, global_query=True),
        Query('restoration-projects', '', site_restoration.inspect, global_query=True),
        Query('qi-terraces', '', spirit_terraces.inspect, global_query=True),
        Query('husbandry-assignments', '', husbandry_contracts.inspect, global_query=True),
        Query('clinical-triage', '', clinical_triage.inspect, global_query=True),
        Query('scripture-editions', '', scripture_editions.inspect, global_query=True),
        Query('observatory-instruments', '', instrument_registry.inspect, global_query=True),
        Query('artifact-refinements', '', artifact_refinement.inspect, global_query=True),
        Query('recipe-versions', '', recipe_lineages.inspect, global_query=True),
        Query('soul-lamps', '', soul_lineage.inspect, global_query=True),
        Query('freight-manifests', '', freight_network.inspect, global_query=True),
        Query('succession-log', '', succession_engine.inspect, global_query=True),
        Query('rumor-claims', '', rumor_provenance.inspect, global_query=True),
        Query('escrow-auctions', '', auction_clearing.inspect, global_query=True),
        Query('estate-probate', '', estate_settlement.inspect, global_query=True),
        Query('contrib-ledger', '', sect_contributions.inspect, global_query=True),
        Query('survey-parties', '', expedition_parties.inspect, global_query=True),
        Query('dao-syntheses', '', dao_synthesis.inspect, global_query=True),
        Query('labor-contracts', '', labor_contracts.inspect, global_query=True),
        Query('ruin-weathering', '', ruin_decay.inspect, global_query=True),
        Query('treaty-ledger', '', treaty_enforcement.inspect, global_query=True),
        Query('energy-vessels', '', vessel_custody.inspect, global_query=True),
        Query('charter-ledger', '', institution_charters.inspect, global_query=True),
        Query('service-bookings', '', service_bookings.inspect, global_query=True),
        Query('technique-lineage', '', technique_lineage_dag.inspect, global_query=True),
        Query('asset-leases', '', asset_leases.inspect, global_query=True),
        Query('personal-commitments', '', personal_commitments.inspect, global_query=True),
        Query('offense-warrants', '', law_enforcement.inspect, global_query=True),
        Query('pollution-sites', '', pollution_recovery.inspect, global_query=True),
        Query('pollution-transfers', '', pollution_transport.inspect, global_query=True),
        Query('loan-ledger', '', loan_ledger.inspect, global_query=True),
        Query('meridian-strain', '', anatomy_strain.inspect, global_query=True),
        Query('bloodline-awakening', '', bloodline_awakening.inspect, global_query=True),
        Query('trade-escrow', '', guild_escrow.inspect, global_query=True),
        Query('social-ties', '', relationship_ties.inspect, global_query=True),
        Query('inner-worlds', '', inner_world_states.inspect, global_query=True),
        Query('storage-containers', '', containment_custody.inspect, global_query=True),
        Query('dissolution-ledger', '', institutional_dissolution.inspect, global_query=True),
        Query('currency-reforms', '', currency_reform.inspect, global_query=True),
        Query('legacy-wills', '', legacy_wills.inspect, global_query=True),
        Query('site-discoveries', '', site_knowledge.inspect, global_query=True),
        Query('research-projects', '', research_teams.inspect, global_query=True),
        Query('transmission-events', '', scripture_transmission.inspect, global_query=True),
        Query('profession-licenses', '', guild_licensing.inspect, global_query=True),
        Query('religion-movements', '', religion_doctrines.inspect, global_query=True),
        Query('spatial-corridors', '', spatial_freight.inspect, global_query=True),
        Query('episodic-memories', '', episodic_memory.inspect, global_query=True),
        Query('supply-networks', '', production_networks.inspect, global_query=True),
        Query('realm-catalog', '', realm_catalog.inspect, global_query=True),
        Query('formation-arrays', '', formation_arrays.inspect, global_query=True),
        Query('artifact-maintenance', '', artifact_maintenance.inspect, global_query=True),
        Query('std-certifications', '', standard_certifications.inspect, global_query=True),
        Query('household-care', '', household_care.inspect, global_query=True),
        Query('climate-seasons', '', climate_seasons.inspect, global_query=True),
        Query('talisman-stocks', '', talisman_stocks.inspect, global_query=True),
        Query('diplomatic-offers', '', diplomatic_envoys.inspect, global_query=True),
        Query('alchemy-batches', '', alchemy_batches.inspect, global_query=True),
        Query('ruin-strata', '', ruin_strata.inspect, global_query=True),
        Query('public-budgets', '', public_budgets.inspect, global_query=True),
        Query('tribulation-logs', '', tribulation_logs.inspect, global_query=True),
        Query('ascension-gates', '', ascension_gates.inspect, global_query=True),
        Query('insurance-pools', '', insurance_pools.inspect, global_query=True),
        Query('trade-tariffs', '', market_tariffs.inspect, global_query=True),
        Query('sect-exams', '', sect_examinations.inspect, global_query=True),
        Query('migration-waves', '', migration_waves.inspect, global_query=True),
        Query('pill-consumption', '', pill_consumption.inspect, global_query=True),
        Query('harvest-ledgers', '', harvest_ledgers.inspect, global_query=True),
        Query('beast-pedigrees', '', beast_lineages.inspect, global_query=True),
        Query('archive-records', '', archive_redactions.inspect, global_query=True),
        Query('workshop-queues', '', workshop_queues.inspect, global_query=True),
        Query('llm-budgets', '', llm_budget_ledger.inspect, global_query=True),
        Query('sect-tributes', '', sect_tributes.inspect, global_query=True),
        Query('guild-shares', '', guild_monopolies.inspect, global_query=True),
        Query('retreat-sessions', '', meditation_retreats.inspect, global_query=True),
        Query('trade-routes', '', trade_routes.inspect, global_query=True),
        Query('lineage-memorials', '', lineage_memorials.inspect, global_query=True),
        Query('tax-exemptions', '', guild_charters_tax.inspect, global_query=True),
        Query('spiritual-oaths', '', karma_oaths.inspect, global_query=True),
        Query('construct-units', '', construct_worklogs.inspect, global_query=True),
        Query('cultural-festivals', '', festival_attendance.inspect, global_query=True),
        Query('herb-patches', '', herb_foraging.inspect, global_query=True),
        Query('courier-dispatches', '', courier_dispatches.inspect, global_query=True),
        Query('dao-forums', '', dao_debates_log.inspect, global_query=True),
        Query('granary-reserves', '', granary_reserves.inspect, global_query=True),
        Query('mentor-contracts', '', apprentice_mentors.inspect, global_query=True),
        Query('ore-deposits', '', mineral_quarries.inspect, global_query=True),
        Query('academy-enrollments', '', academy_enrollments.inspect, global_query=True),
        Query('water-wells', '', water_wells.inspect, global_query=True),
        Query('scriptorium-copies', '', sect_scriptorium_copies.inspect, global_query=True),
        Query('caravan-escorts', '', caravan_escorts.inspect, global_query=True),
        Query('clinic-admissions', '', clinic_patients.inspect, global_query=True),
        Query('crossing-bridges', '', bridge_tolls.inspect, global_query=True),
        Query('watch-alarms', '', sect_alarms.inspect, global_query=True),
        Query('textile-batches', '', dye_textiles.inspect, global_query=True),
        Query('cuisine-batches', '', cuisine_batches.inspect, global_query=True),
        Query('divination-logs', '', divination_accuracy.inspect, global_query=True),
        Query('translation-editions', '', translation_drift.inspect, global_query=True),
        Query('tribunal-rulings', '', tribunal_rulings.inspect, global_query=True),
        Query('music-performances', '', music_troupes.inspect, global_query=True),
        Query('formation-calibrations', '', formation_calibration.inspect, global_query=True),
        Query('guild-auction-lots', '', guild_auctions.inspect, global_query=True),
        Query('ruin-expeditions', '', ruin_expeditions.inspect, global_query=True),
        Query('boundary-inspections', '', boundary_surveys.inspect, global_query=True),
        Query('talisman-qa-tests', '', talisman_tests.inspect, global_query=True),
        Query('pill-trials', '', alchemy_trials.inspect, global_query=True),
        Query('ferry-crossings', '', ferry_crossings.inspect, global_query=True),
        Query('orphan-placements', '', orphan_placements.inspect, global_query=True),
        Query('beacon-transmissions', '', beacon_signals.inspect, global_query=True),
        Query('canal-dredging-logs', '', canal_dredging.inspect, global_query=True),
        Query('artifact-appraisals', '', artifact_appraisals.inspect, global_query=True),
        Query('night-patrol-logs', '', night_patrols.inspect, global_query=True),
        Query('timber-grove-logs', '', timber_felling.inspect, global_query=True),
        Query('census-audit-logs', '', census_audits.inspect, global_query=True),
        Query('salt-batches', '', salt_works.inspect, global_query=True),
        Query('relic-audit-logs', '', sect_relic_audits.inspect, global_query=True),
        Query('paper-batches', '', paper_batches.inspect, global_query=True),
        Query('guild-elections', '', guild_elections.inspect, global_query=True),
        Query('river-gauges', '', river_gauges.inspect, global_query=True),
        Query('archive-vault-audits', '', sect_archive_audits.inspect, global_query=True),
        Query('granary-audit-logs', '', granary_inspections.inspect, global_query=True),
        Query('charter-review-logs', '', charter_reviews.inspect, global_query=True),
        Query('spring-audit-logs', '', spring_audits.inspect, global_query=True),
        Query('dye-harvest-logs', '', dye_harvests.inspect, global_query=True),
        Query('courier-station-logs', '', courier_stations.inspect, global_query=True),
        Query('herb-curing-logs', '', herb_drying.inspect, global_query=True),
        Query('tax-remittance-logs', '', tax_remittances.inspect, global_query=True),
        Query('levee-repair-logs', '', levee_repairs.inspect, global_query=True),
        Query('scholar-debate-logs', '', scholar_debates.inspect, global_query=True),
        Query('tomb-watch-logs', '', sect_tomb_watches.inspect, global_query=True),
        Query('smelting-batches', '', iron_smelting.inspect, global_query=True),
        Query('almanac-editions', '', almanac_editions.inspect, global_query=True),
        Query('granary-transfer-logs', '', granary_transfers.inspect, global_query=True),
        Query('pill-audit-logs', '', pill_audits.inspect, global_query=True),
        Query('warehouse-audit-logs', '', warehouse_audits.inspect, global_query=True),
        Query('drought-ration-logs', '', drought_rationing.inspect, global_query=True),
        Query('apprentice-exam-logs', '', apprentice_exams.inspect, global_query=True),
        Query('scripture-exam-logs', '', sect_scripture_exams.inspect, global_query=True),
        Query('guild-fine-logs', '', guild_fines.inspect, global_query=True),
        Query('clinic-supply-logs', '', clinic_supplies.inspect, global_query=True),
        Query('quarry-audit-logs', '', quarry_audits.inspect, global_query=True),
        Query('alchemy-order-logs', '', sect_alchemy_orders.inspect, global_query=True),
        Query('toll-audit-logs', '', toll_audits.inspect, global_query=True),
        Query('school-audit-logs', '', school_audits.inspect, global_query=True),
        Query('well-repair-logs', '', well_repairs.inspect, global_query=True),
        Query('fire-watch-logs', '', fire_watches.inspect, global_query=True),
        Query('guild-audit-logs', '', guild_audits.inspect, global_query=True),
        Query('ward-patrol-logs', '', sect_ward_patrols.inspect, global_query=True),
        Query('relief-audit-logs', '', relief_audits.inspect, global_query=True),
        Query('rumor-audit-logs', '', rumor_audits.inspect, global_query=True),
        Query('tribulation-prep-logs', '', sect_tribulation_preps.inspect, global_query=True),
        Query('climate-audit-logs', '', climate_audits.inspect, global_query=True),
        Query('caravan-audit-logs', '', caravan_audits.inspect, global_query=True),
        Query('karma-audit-logs', '', karma_audits.inspect, global_query=True),
        Query('site-audit-logs', '', site_audits.inspect, global_query=True),
        Query('charity-audit-logs', '', charity_audits.inspect, global_query=True),
        Query('mint-audit-logs', '', mint_audits.inspect, global_query=True),
        Query('treaty-audit-logs', '', treaty_audits.inspect, global_query=True),
        Query('disciple-audit-logs', '', sect_disciple_audits.inspect, global_query=True),
        Query('bridge-audit-logs', '', bridge_audits.inspect, global_query=True),
        Query('lineage-audit-logs', '', lineage_audits.inspect, global_query=True),
        Query('foundation-audit-logs', '', foundation_audits.inspect, global_query=True),
        Query('market-audit-logs', '', market_audits.inspect, global_query=True),
        Query('meridian-audit-logs', '', meridian_audits.inspect, global_query=True),
        Query('soil-audit-logs', '', soil_audits.inspect, global_query=True),
        Query('prison-audit-logs', '', prison_audits.inspect, global_query=True),
        Query('workshop-audit-logs', '', workshop_audits.inspect, global_query=True),
        Query('sparring-audit-logs', '', sparring_audits.inspect, global_query=True),
        Query('beast-health-logs', '', beast_health_audits.inspect, global_query=True),
        Query('academy-audit-logs', '', academy_audits.inspect, global_query=True),
        Query('dock-audit-logs', '', dock_audits.inspect, global_query=True),
        Query('technique-audit-logs', '', technique_audits.inspect, global_query=True),
        Query('storage-audit-logs', '', storage_audits.inspect, global_query=True),
        Query('pollution-audit-logs', '', pollution_audits.inspect, global_query=True),
        Query('insurance-audit-logs', '', insurance_audits.inspect, global_query=True),
        Query('inner-world-audits', '', inner_world_audits.inspect, global_query=True),
        Query('archive-integrity-logs', '', archive_audits.inspect, global_query=True),
        Query('bloodline-audit-logs', '', bloodline_audits.inspect, global_query=True),
        Query('credit-audit-logs', '', credit_audits.inspect, global_query=True),
        Query('mine-audit-logs', '', mine_audits.inspect, global_query=True),
        Query('clinic-audit-logs', '', clinic_audits.inspect, global_query=True),
        Query('formation-audit-logs', '', formation_audits.inspect, global_query=True),
        Query('freight-audit-logs', '', freight_audits.inspect, global_query=True),
        Query('law-audit-logs', '', law_audits.inspect, global_query=True),
        Query('tariff-audit-logs', '', tariff_audits.inspect, global_query=True),
        Query('alchemy-audit-logs', '', alchemy_audits.inspect, global_query=True),
        Query('ruin-audit-logs', '', ruin_audits.inspect, global_query=True),
        Query('patrol-audit-logs', '', patrol_audits.inspect, global_query=True),
        Query('talisman-audit-logs', '', sect_talisman_audits.inspect, global_query=True),
        Query('diplomacy-audit-logs', '', diplomacy_audits.inspect, global_query=True),
        Query('artifact-audit-logs', '', artifact_audits.inspect, global_query=True),
        Query('timber-audit-logs', '', timber_audits.inspect, global_query=True),
        Query('granary-supply-logs', '', granary_supply_audits.inspect, global_query=True),
        Query('succession-audit-logs', '', succession_audits.inspect, global_query=True),
        Query('doctrine-audit-logs', '', sect_doctrine_audits.inspect, global_query=True),
        Query('household-audit-logs', '', household_audits.inspect, global_query=True),
        Query('waterway-audit-logs', '', waterway_audits.inspect, global_query=True),
        Query('seclusion-audit-logs', '', sect_seclusion_audits.inspect, global_query=True),
        Query('guild-charter-audit-logs', '', guild_charter_audits.inspect, global_query=True),
        Query('spring-vein-audits', '', spring_vein_audits.inspect, global_query=True),
        Query('relief-fund-audits', '', relief_fund_audits.inspect, global_query=True),
        Query('school-funding-audits', '', school_funding_audits.inspect, global_query=True),
        Query('workshop-safety-audits', '', workshop_safety_audits.inspect, global_query=True),
        Query('scripture-vault-audits', '', sect_scripture_vault_audits.inspect, global_query=True),
        Query('river-bank-audits', '', river_bank_audits.inspect, global_query=True),
        Query('courier-audit-logs', '', courier_audits.inspect, global_query=True),
        Query('mint-reserve-audits', '', mint_reserve_audits.inspect, global_query=True),
        Query('cadastral-audit-logs', '', cadastral_audits.inspect, global_query=True),
        Query('herb-garden-audits', '', sect_herbal_garden_audits.inspect, global_query=True),
        Query('festival-audit-logs', '', festival_audits.inspect, global_query=True),
        Query('auction-audit-logs', '', auction_audits.inspect, global_query=True),
        Query('climate-station-audits', '', climate_station_audits.inspect, global_query=True),
        Query('pill-vault-audits', '', sect_pill_vault_audits.inspect, global_query=True),
        Query('orphanage-audit-logs', '', orphanage_audits.inspect, global_query=True),
        Query('salt-reserve-audits', '', salt_reserve_audits.inspect, global_query=True),
        Query('tomb-audit-logs', '', sect_tomb_audits.inspect, global_query=True),
        Query('boundary-post-audits', '', boundary_post_audits.inspect, global_query=True),
        Query('packs', '', pack_registry.inspect, global_query=True),
        Query('interventions', '', god_mode.inspect, global_query=True),
    ),
)
DOMAINS.register(
    actions={'produce service': production.resolve, 'give lecture': lectures.resolve,
             'renew anchor': continuity.renew},
    events={'field_change': fields.notify, 'dependency_changed': dependencies.notify,
            'work_object_unavailable': object_dependencies.notify,
            'facility_closed': facility_history.notify,
            'facility_policy_changed': facility_access.notify,
            'school_instructor_changed': school_tutoring.notify_school,
            'folio_loan_return': archive_loans.resolve,
            'goods_shipment_arrival': goods_shipments.resolve,
            'work_sponsor_unavailable': institution_work.notify,
            'failure_work_recheck': failure_propagation.notify_work},
    queries=(
        Query('anchors', 'PERSON', continuity.inspect),
        Query('gift-expression', 'PERSON', gift_expression.inspect),
        Query('spiritual-anatomy', 'PERSON', anatomy.inspect),
        Query('ruin-layers', 'RUIN', stratigraphy.inspect, paginated=False),
        Query('archaeology', 'RUIN', archaeology.inspect, paginated=False),
        Query('inner-world', 'PERSON', inner_worlds.inspect),
        Query('energy-ledger', 'PERSON', spiritual_energy.inspect),
        Query('ambient-field', 'SITE', ambient.inspect),
        Query('practice-history', 'PERSON', daily_practice.inspect),
        Query('seclusion-plans', 'PERSON', retreats.inspect),
        Query('seclusion-periods', 'STUDY', retreats.periods),
        Query('practice-group', 'WORK', group_practice.inspect),
        Query('structure-work', 'PERSON', structure_work.inspect),
        Query('capability', 'PERSON', capability.inspect),
        Query('energy-exchanges', 'PERSON', ambient.inspect_person),
        Query('cosmic-tides', 'SITE', cosmic_cycles.inspect),
        Query('restoration', 'SITE', restoration.inspect),
        Query('restoration-work', 'SITE', restoration.inspect_work),
        Query('mortal-anchors', 'PERSON', mortal_anchors.inspect),
        Query('life-chapters', 'PERSON', life_chapters.inspect),
        Query('local-chronicle', 'SITE', local_chronicles.inspect),
        Query('heirlooms', 'HOUSEHOLD', heirlooms.inspect),
        Query('intentions', 'PERSON', intentions.inspect),
        Query('petitions', 'SETTLEMENT', petitions.inspect),
        Query('case-law', 'SETTLEMENT', case_law.inspect),
        Query('tenancies', 'SETTLEMENT', tenancies.inspect),
        Query('crop-mutual', 'SETTLEMENT', crop_mutuals.inspect),
        Query('goods-shipments', 'SETTLEMENT', goods_shipments.inspect),
        Query('project-payroll', 'PROJECT', project_labor.inspect),
        Query('folio-loans', 'PERSON', archive_loans.inspect),
        Query('archive-bookings', 'LIBRARY', archive_bookings.inspect),
        Query('script-study', 'PERSON', written_languages.lessons),
        Query('folio-translations', 'FOLIO', written_languages.translations),
        Query('archive-exchange', 'AGREEMENT', archive_couriers.history),
        Query('schedule-changes', '', scheduler.inspect_interventions, global_query=True),
        Query('school-applications', 'SCHOOL', school_access.inspect),
        Query('ordinary-goods', 'SETTLEMENT', ordinary_goods.inspect),
        Query('civic-rooms', 'SETTLEMENT', civic_rooms.inspect),
        Query('craft-standards', 'SETTLEMENT', standards.inspect),
        Query('construction-phases', 'PROJECT', construction_phases.inspect),
        Query('hospitality', 'PERSON', hospitality.inspect),
        Query('design-licenses', 'DESIGN', design_licenses.inspect),
        Query('production-authorization', 'WORK', design_licenses.inspect_work, False),
        Query('object-custody', 'OBJECT', object_custody.inspect),
        Query('craft-comparisons', 'DESIGN', craft_comparisons.inspect),
        Query('household-credit', 'HOUSEHOLD', household_credit.inspect),
        Query('facility-operations', 'SETTLEMENT', facility_operations.inspect),
        Query('clinic-operations', 'SETTLEMENT', clinic_operations.inspect),
        Query('waystation-stays', 'SETTLEMENT', waystation_services.inspect),
        Query('appropriations', 'SETTLEMENT', appropriations.inspect),
        Query('warranties', 'OBJECT', warranties.inspect),
        Query('foundation-designs', 'PERSON', architecture_research.inspect),
        Query('colloquia', 'PROJECT', colloquia.inspect),
        Query('craft-lessons', 'PERSON', craft_lessons.inspect),
        Query('craft-reconstruction', 'DESIGN', craft_rediscovery.inspect),
        Query('school-tutoring', 'SCHOOL', school_tutoring.inspect),
        Query('local-lessons', 'PERSON', local_lessons.inspect),
        Query('manuscript-studies', 'MANUSCRIPT', manuscript_studies.inspect),
        Query('manuscript-bookings', 'MANUSCRIPT', manuscript_studies.bookings),
        Query('manuscript-editions', 'MANUSCRIPT', manuscript_writing.inspect),
        Query('technique-trials', 'PERSON', technique_trials.inspect),
        Query('technique-replications', 'PROJECT', replications.inspect),
        Query('replication-reports', 'TECHNIQUE', replication_reports.inspect),
        Query('hospitality-customs', '', hospitality_packs.inspect, global_query=True),
        Query('civic-repair-work', 'SETTLEMENT', civic_maintenance_work.inspect),
        Query('household-repairs', 'HOUSEHOLD', household_repairs.inspect),
        Query('household-wills', 'HOUSEHOLD', household_wills.inspect),
        Query('formation-work', 'SETTLEMENT', formation_work.inspect),
        Query('formation-construction', 'SETTLEMENT', formation_work.inspect_builds),
        Query('talisman-work', 'SECT', talisman_work.inspect),
        Query('artifact-work', 'SECT', artifact_work.inspect),
        Query('alchemy-work', 'SECT', alchemy_work.inspect),
        Query('archive-copy-work', 'LIBRARY', archive_work.inspect),
        Query('archive-storage', 'LIBRARY', archive_storage.inspect),
        Query('institution-work-notices', 'ORGANIZATION', institution_work.inspect),
        Query('facility-history', 'SETTLEMENT', facility_history.inspect),
        Query('depot-capacity', 'SETTLEMENT', depot_capacity.inspect),
        Query('person-metrics', 'PERSON', lambda db,
              identity: metrics.inspect(db, 'person', identity), False),
        Query('organization-metrics', 'ORGANIZATION', lambda db,
              identity: metrics.inspect(db, 'organization', identity), False),
        Query('technique-metrics', 'TECHNIQUE', lambda db,
              identity: metrics.inspect(db, 'technique', identity), False),
        Query('settlement-metrics', 'SETTLEMENT', lambda db,
              identity: metrics.inspect(db, 'settlement', identity), False),
        Query('world-identity', '', world_identity.inspect, False, True),
        Query('advisor-budget', '', advisor_budget.inspect, False, True),
        Query('advisor-queue', '', advisor_queue.inspect, False, True),
        Query('facility-access', 'FACILITY', facility_access.inspect),
        Query('facility-policy-history', 'FACILITY', facility_access.history),
        Query('object-work-notices', 'OBJECT', object_dependencies.inspect),
        Query('work-materials', 'SETTLEMENT', material_holds.inspect),
        Query('lot-holds', 'LOT', lot_holds.inspect),
        Query('commission-shortages', 'SETTLEMENT', commission_demand.inspect),
        Query('commission-market', 'SETTLEMENT', commission_demand.market_history),
        Query('family-gatherings', 'PERSON', family_gatherings.inspect),
        Query('personal-records', 'PERSON', records_view.person),
        Query('perspective', 'PERSON', theory_mind.inspect),
        Query('institution-records', 'ORGANIZATION', records_view.organization),
        Query('public-records', 'SETTLEMENT', records_view.settlement),
        Query('loss-awareness', 'SETTLEMENT', news.inspect_losses, False),
        Query('local-leads', 'SETTLEMENT', news.inspect_leads, False),
        Query('event-archives', 'EVENT', history_archive.inspect),
        Query('personal-names', 'PERSON', personal_names.inspect),
        Query('civic-queue', 'SETTLEMENT', civic_queue.inspect),
        Query('household-civic-order', 'PROJECT', household_civic_orders.inspect, False),
        Query('dependency-notices', 'ENTITY', dependencies.inspect),
        Query('dependency-outcomes', '', dependencies.inspect_outcomes, global_query=True),
        Query('event-links', 'EVENT', provenance.inspect),
        Query('cultural-works', 'SETTLEMENT', creative_works.inspect),
        Query('decision-advice', 'PERSON', decision_broker.inspect),
        Query('karma-relations', 'PERSON', continuity.relations),
        Query('beliefs', 'PERSON', beliefs.inspect),
        Query('lecture', 'WORK', lectures.inspect),
        Query('curriculum', 'SECT', lectures.curriculum),
        Query('services', 'SITE', services.inspect),
        Query('construct-components', 'MACHINE', construct_components.inspect),
        Query('written-language', 'PERSON', written_languages.inspect),
        Query('calligraphy', 'PERSON', calligraphy.inspect),
        Query('scripture', 'PERSON', scripture.inspect),
        Query('spatial-storage', 'SITE', spatial_storage.inspect),
        Query('incident', 'DISASTER', incident_history.inspect, paginated=False),
        Query('clinical-followups', 'PERSON', clinical_followups.inspect),
        Query('strains', 'SITE', services.strains),
        Query('construct', 'ID', services.machine),
        Query('field', 'SITE', fields.inspect),
        Query('profession', 'PERSON', production.inspect),
        Query('lot', 'LOT', production.lot_info),
        Query('design', 'DESIGN', production.design_info),
        Query('research', 'PROJECT', research.inspect),
        Query('research-site', 'SETTLEMENT', research.inspect_site),
        Query('research-team', 'PROJECT', research_partnerships.inspect),
        Query('sky', 'SITE', astronomy.inspect),
        Query('geomancy', 'SITE', geomancy.inspect),
        Query('geomantic-recommendations', '', geomantic_planning.inspect, global_query=True),
    ),
)
WORK_ACTIONS = DOMAINS.actions
WORK_ACTIONS['study imprint'] = imprints.resolve
WORK_ACTIONS.update({'combine arts': composites.resolve, 'codify art': composites.codify})
WORK_ACTIONS.update({'reflection': inner_life.resolve, 'desperate cultivation': inner_life.resolve})
WORK_ACTIONS.update({'research foundation': architecture_research.resolve,
                     'adopt architecture': architecture_research.adopt,
                     'teach architecture': architecture_research.teach,
                     'discuss curriculum': colloquia.resolve,
                     'demonstrate craft': craft_lessons.resolve,
                     'reconstruct craft': craft_rediscovery.resolve,
                     'tutor pupil': school_tutoring.resolve,
                     'teach local technique': local_lessons.resolve,
                     'study manuscript': manuscript_studies.resolve,
                     'write manuscript': manuscript_writing.resolve,
                     'design technique': technique_trials.resolve,
                     'replicate technique': replications.resolve,
                     'repair civic building': civic_maintenance_work.resolve,
                     'repair household object': household_repairs.resolve,
                     'record household will': household_wills.resolve,
                     'maintain formation': formation_work.resolve,
                     'construct formation': formation_work.resolve_build,
                     'inscribe talismans': talisman_work.resolve,
                     'refine artifact': artifact_work.resolve,
                     'brew alchemy batch': alchemy_work.resolve,
                     'copy archive folio': archive_work.resolve,
                     'restore habitat': restoration.resolve,
                     'attempt breakthrough': advancement.resolve,
                     'guided practice': group_practice.resolve,
                     'seal path': capability.resolve,
                     'unseal path': capability.resolve,
                     'provide spiritual care': spiritual_care.resolve})
work_contracts.register('guided practice', 'inner practice', sect=int, method=int)
for activity in ('seal path', 'unseal path'):
    work_contracts.register(activity, 'inner practice', realm=int, seal=int)
work_contracts.register('provide spiritual care', 'instruction', **
                        {'case': int, 'patient': int, 'facility': int})
work_contracts.register('attempt breakthrough', 'inner practice',
                        target=int, design=str, revision=int)
for activity in foundations.PRACTICES:
    work_contracts.register(activity, 'inner practice', realm=int, design=str, progress=int)
work_contracts.register('combine arts', 'inner practice', signature=str, benefit=int)
work_contracts.register('codify art', 'inner practice', signature=str)
work_contracts.register('renew anchor', 'inner practice', anchor=int)
work_contracts.register('study imprint', 'inner practice', attempt=int)
for activity in ('reflection', 'desperate cultivation'):
    work_contracts.register(activity, 'inner practice', episode=int, realm=int)
work_contracts.register('produce service', 'public workshop', design=int, revision=int)
work_contracts.register('give lecture', 'instruction', course=int, method=int)
work_contracts.register('research foundation', 'inner practice', parent=str)
work_contracts.register('adopt architecture', 'inner practice', previous=str, target=str)
work_contracts.register('teach architecture', 'instruction', name=str, student=int)
work_contracts.register('discuss curriculum', 'instruction', project=int, peer=int)
work_contracts.register('demonstrate craft', 'instruction', student=int, source=int, target=str)
work_contracts.register('reconstruct craft', 'instruction', parent=int, first=int, second=int)
work_contracts.register('tutor pupil', 'instruction', school=int, pupil=int, enrollment=int)
work_contracts.register('teach local technique', 'instruction', pupil=int, technique=int)
work_contracts.register('study manuscript', 'instruction', manuscript=int, technique=int)
work_contracts.register('write manuscript', 'instruction', organization=int, technique=int)
work_contracts.register('design technique', 'inner practice', parent=int)
work_contracts.register('replicate technique', 'inner practice', project=int, technique=int)
work_contracts.register('repair civic building', 'public workshop', facility=int)
work_contracts.register('repair household object', 'public workshop', object=int, household=int)
work_contracts.register('record household will', 'household', household=int, beneficiary=int)
work_contracts.register('maintain formation', 'public workshop', formation=int)
work_contracts.register('construct formation', 'public workshop', sect=int, pattern=str)
work_contracts.register('inscribe talismans', 'public workshop', sect=int, inscription=str)
work_contracts.register('refine artifact', 'public workshop', sect=int, artifact=int)
work_contracts.register('brew alchemy batch', 'public workshop', sect=int, formula=str)
work_contracts.register('copy archive folio', 'instruction', library=int, manuscript=int)
work_contracts.register('restore habitat', 'public workshop', site=int)

REALMS = realm_catalog.REALM_NAMES
SURNAMES = ('Lin', 'Shen', 'Zhao', 'Li', 'Chen', 'Wang', 'Luo', 'Xiao', 'Gu', 'Ye', 'Su', 'Bai')
GIVEN = ('Tian', 'Feng', 'Yuan', 'Mei', 'Xue', 'Ming', 'Yue', 'Hao', 'Qing', 'Lan', 'Jing', 'An')
ROOTS = ('None', 'Metal', 'Wood', 'Water', 'Fire', 'Earth', 'Lightning', 'Ice', 'Wind', 'Space')
SCHEMA = '''
CREATE TABLE meta(key TEXT PRIMARY KEY,value TEXT NOT NULL);
CREATE TABLE people(id INTEGER PRIMARY KEY, name TEXT NOT NULL, sex INTEGER NOT NULL,
 birth INTEGER NOT NULL, death INTEGER, lifespan INTEGER NOT NULL,
 mother INTEGER REFERENCES people(id), father INTEGER REFERENCES people(id),
 root INTEGER NOT NULL, aptitude INTEGER NOT NULL, strength INTEGER NOT NULL,
 comprehension INTEGER NOT NULL, ambition INTEGER NOT NULL, loyalty INTEGER NOT NULL,
 bone INTEGER NOT NULL, physique INTEGER NOT NULL, realm INTEGER NOT NULL, progress INTEGER NOT NULL);
CREATE INDEX mother_idx ON people(mother);
CREATE INDEX father_idx ON people(father);
CREATE TABLE events(id INTEGER PRIMARY KEY, year INTEGER NOT NULL, kind TEXT NOT NULL,
 person INTEGER REFERENCES people(id), detail TEXT NOT NULL);
CREATE INDEX event_person ON events(person,year);
CREATE TABLE yearly(year INTEGER PRIMARY KEY, population INTEGER NOT NULL, births INTEGER NOT NULL,
 deaths INTEGER NOT NULL, breakthroughs INTEGER NOT NULL, cultivators INTEGER NOT NULL);
'''

FEATURE_SCHEMAS = {
    'resident_petitions': (petitions.SCHEMA,),
    'local_case_law': (case_law.SCHEMA,),
    'public_housing_leases': (tenancies.SCHEMA,),
    'crop_loss_mutuals': (crop_mutuals.SCHEMA,),
    'manufactured_goods_freight': (goods_shipments.SCHEMA,),
    'manufactured_goods_arrivals': (goods_shipments.WAKE_SCHEMA,),
    'civic_project_payroll': (project_labor.SCHEMA,),
    'archive_folio_loans': (archive_loans.SCHEMA,),
    'folio_loan_schedule': (archive_loans.WAKE_SCHEMA,),
    'archive_service_bookings': (archive_bookings.SCHEMA,),
    'school_access_records': (school_access.SCHEMA,),
    'school_curriculum_versions': (school_curricula.SCHEMA,),
    'civic_facility_operations': (facility_operations.SCHEMA,),
    'dispensary_operations': (clinic_operations.SCHEMA,),
    'waystation_lodging': (waystation_services.SCHEMA,),
    'dependency_notifications': (dependencies.SCHEMA,),
    'dependency_outcome_audit': (dependencies.AUDIT_SCHEMA,),
    'dependency_scope_expansion': (),
    'foundation_support_links': (foundations.SUPPORT_SCHEMA,),
    'foundation_design_research': (architecture_research.SCHEMA,),
    'documentary_colloquia': (colloquia.SCHEMA,),
    'ordinary_craft_lessons': (craft_lessons.SCHEMA,),
    'ordinary_craft_rediscovery': (craft_rediscovery.SCHEMA,),
    'scheduled_school_tutoring': (school_tutoring.SCHEMA,),
    'tutoring_venue_bindings': (school_tutoring.FACILITY_SCHEMA,),
    'local_technique_instruction': (local_lessons.SCHEMA,),
    'scheduled_manuscript_studies': (manuscript_studies.SCHEMA,),
    'scheduled_technique_design': (technique_trials.SCHEMA,),
    'independent_technique_replications': (replications.SCHEMA,),
    'archived_replication_reports': (replication_reports.SCHEMA,),
    'scheduled_civic_repairs': (civic_maintenance_work.SCHEMA,),
    'scheduled_household_repairs': (household_repairs.SCHEMA,),
    'documented_household_wills': (household_wills.SCHEMA,),
    'foundation_choice_evidence': (foundations.CHOICE_SCHEMA,),
    'civic_facility_history': (facility_history.SCHEMA,),
    'world_namespace': (world_identity.SCHEMA,),
    'world_fork_history': (world_identity.FORK_SCHEMA,),
    'family_gatherings': (family_gatherings.SCHEMA,),
    'depot_capacity_settlements': (depot_capacity.SCHEMA,),
    'history_archive_exports': (history_archive.SCHEMA,),
    'independent_archive_members': (history_archive.MEMBER_MIGRATION,),
    'festival_content_packs': (festival_packs.SCHEMA,),
    'hospitality_content_packs': (hospitality_packs.SCHEMA,),
    'subjective_social_predictions': (theory_mind.SCHEMA,),
    'advisor_request_budget': (advisor_budget.SCHEMA,),
    'advisor_request_queue': (advisor_queue.SCHEMA,),
    'facility_access_policies': (facility_access.SCHEMA,),
    'facility_policy_notifications': (facility_access.CHANGE_SCHEMA,),
    'ordinary_object_work_notices': (object_dependencies.SCHEMA,),
    'scheduled_work_materials': (material_holds.SCHEMA,),
    'work_material_sources': (material_holds.SOURCE_SCHEMA,),
    'municipal_work_materials': (material_holds.MUNICIPAL_SCHEMA,),
    'scheduled_formation_repairs': (formation_work.SCHEMA,),
    'scheduled_formation_construction': (formation_work.BUILD_SCHEMA,),
    'scheduled_talisman_inscription': (talisman_work.SCHEMA,),
    'scheduled_artifact_refinement': (artifact_work.SCHEMA,),
    'scheduled_alchemy_brewing': (alchemy_work.SCHEMA,),
    'scheduled_archive_folio_copying': (archive_work.SCHEMA,),
    'shared_manuscript_access': (manuscript_studies.ACCESS_SCHEMA,),
    'dated_manuscript_writing': (manuscript_writing.SCHEMA,),
    'vault_edition_sources': (sect_vaults.EDITION_SCHEMA,),
    'edition_learning_provenance': (manuscript_writing.CITATION_SCHEMA,),
    'archive_storage_policy': (archive_storage.SCHEMA,),
    'folio_shelf_custody': (archive_bookings.SHELF_SCHEMA,),
    'shared_archive_desk_years': (archive_bookings.DESK_SCHEMA,),
    'documented_script_study': (written_languages.LESSON_SCHEMA,),
    'farm_environment_dependencies': (agriculture.ENVIRONMENT_SCHEMA,),
    'medicine_service_accounting': (herbalism.SERVICE_SCHEMA,),
    'herb_environment_dependencies': (herbalism.ENVIRONMENT_SCHEMA,),
    'farm_tenant_labor_accounting': (agriculture.LABOR_SCHEMA,),
    'apprenticeship_service_accounting': (education.SERVICE_SCHEMA,),
    'institution_commission_notices': (institution_work.SCHEMA,),
    'commissioned_lot_holds': (lot_holds.SCHEMA,),
    'commission_supply_shortages': (commission_demand.SCHEMA,),
    'commission_market_pressure': (commission_demand.MARKET_SCHEMA,),
    'registered_personal_names': (personal_names.SCHEMA,),
    'civic_hall_queue': (civic_queue.SCHEMA,),
    'household_civic_supply': (household_civic_orders.SCHEMA,),
    'civic_appropriations': (appropriations.SCHEMA,),
    'ordinary_goods_warranties': (warranties.SCHEMA,),
    'ordinary_craft_objects': (ordinary_goods.SCHEMA,),
    'civic_room_services': (civic_rooms.SCHEMA,),
    'craft_standard_certification': (standards.SCHEMA,),
    'civic_construction_phases': (construction_phases.SCHEMA,),
    'entity_causal_heads': (causal_effects.SCHEMA,),
    'household_hospitality': (hospitality.SCHEMA,),
    'guild_design_licenses': (design_licenses.SCHEMA,),
    'production_license_snapshots': (design_licenses.AUTHORIZATION_SCHEMA,),
    'ordinary_object_custody': (object_custody.SCHEMA,),
    'independent_craft_comparisons': (craft_comparisons.SCHEMA,),
    'municipal_household_credit': (household_credit.SCHEMA,),
    'world_event_provenance': (provenance.SCHEMA,),
    'authored_cultural_works': (creative_works.SCHEMA,),
    'regional_systems': (governance.SCHEMA, frontier.SCHEMA, herbalism.SCHEMA, alchemy.SCHEMA,
                         expeditions.SCHEMA, community.SCHEMA, caravans.SCHEMA, observer.SCHEMA, climate.SCHEMA),
    'institutional_systems': (sects.SCHEMA, clans.SCHEMA, bloodlines.SCHEMA, paths.SCHEMA,
                              tribulations.SCHEMA, formations.SCHEMA, talismans.SCHEMA, rules.SCHEMA, visitors.SCHEMA,
                              fauna.SCHEMA, projects.SCHEMA, bonds.SCHEMA, news.SCHEMA),
    'land_systems': (watersheds.SCHEMA, agriculture.SCHEMA, finance.SCHEMA, workshops.SCHEMA, festivals.SCHEMA,
                     schools.SCHEMA, guardianship.SCHEMA, appeals.SCHEMA, federations.SCHEMA, elections.SCHEMA),
    'transport_systems': (roads.SCHEMA, guilds.SCHEMA, markets.SCHEMA, pilgrimages.SCHEMA, annals.SCHEMA,
                          pensions.SCHEMA, rituals.SCHEMA, aspirations.SCHEMA, philosophies.SCHEMA, dao.SCHEMA),
    'population_indexes': ('''
        CREATE INDEX scheduled_natural_deaths ON people(birth + lifespan,id) WHERE death IS NULL;
        CREATE INDEX archived_by_death ON people(death,id) WHERE death IS NOT NULL;
        CREATE INDEX rooted_residents ON people(id) WHERE death IS NULL AND (root>0 OR physique>0);
        CREATE INDEX living_by_realm ON people(realm,id) WHERE death IS NULL;
    ''',),
    'chronicle_eras': (eras.SCHEMA, ruins.SCHEMA, oaths.SCHEMA, relief.SCHEMA, libraries.SCHEMA,
                       envoys.SCHEMA, tournaments.SCHEMA, household_transitions.SCHEMA, mentorship.SCHEMA,
                       biographies.SCHEMA, mobility.SCHEMA, demography.SCHEMA, expertise.SCHEMA),
    'political_systems': (blocs.SCHEMA, rivalries.SCHEMA, sect_councils.SCHEMA, league_accords.SCHEMA,
                          sect_finance.SCHEMA),
    'household_enterprise': (household_trades.SCHEMA, household_markets.SCHEMA, working_capital.SCHEMA, trade_fairs.SCHEMA),
    'cultivation_depth': (meridians.SCHEMA, spirit_senses.SCHEMA, cultivation_disciplines.SCHEMA, spirit_wells.SCHEMA,
                          technique_forms.SCHEMA),
    'technique_practice_history': (technique_forms.PRACTICE_SCHEMA,),
    'lineage_systems': (legacies.SCHEMA, dynasties.SCHEMA, soul_echoes.SCHEMA, secret_legacies.SCHEMA,
                        clan_education.SCHEMA),
    'regional_logistics': (river_trade.SCHEMA, grain_banks.SCHEMA, warehouses.SCHEMA, ferries.SCHEMA),
    'civil_resilience': (civil_protection.SCHEMA, reconstruction.SCHEMA),
    'household_evacuation': (evacuation.SCHEMA,),
    'reconstruction_aid': (recovery_aid.SCHEMA,),
    'hazard_planning': (hazard_planning.SCHEMA,),
    'dryland_farming': (dryland_farming.SCHEMA,),
    'sect_vaults': (sect_vaults.SCHEMA,),
    'sect_instruction': (sect_instruction.SCHEMA,),
    'sect_research': (sect_research.SCHEMA,),
    'technique_history': (technique_history.SCHEMA,),
    'gift_guidance': (gift_guidance.SCHEMA,),
    'settlement_housing': (housing.SCHEMA,),
    'grain_contracts': (grain_contracts.SCHEMA,),
    'relocation_plans': (relocation.SCHEMA,),
    'relocation_provisions': (journey_supplies.SCHEMA,),
    'resettlement_awards': (resettlement.SCHEMA,),
    'school_transfers': (school_transfers.SCHEMA,),
    'teacher_recruitment': (teacher_recruitment.SCHEMA,),
    'school_meals': (school_meals.SCHEMA,),
    'guild_training_grants': (training_grants.SCHEMA,),
    'apprentice_transfers': (apprentice_transfers.SCHEMA,),
    'guild_credential_reviews': (credential_recognition.SCHEMA,),
    'guild_workshop_projects': (workshop_sponsorship.SCHEMA,),
    'workshop_requisitions': (workshop_procurement.SCHEMA,),
    'workshop_custody': (workshop_succession.SCHEMA,),
    'workshop_upgrades': (workshop_upgrades.SCHEMA,),
    'guild_tool_reserves': (guild_tools.SCHEMA,),
    'civic_fitting_orders': (civic_fittings.SCHEMA,),
    'civic_repair_reserves': (civic_repair_reserves.SCHEMA,),
    'civic_repair_decisions': (civic_repair_priority.SCHEMA,),
    'civic_repair_aid': (civic_repair_aid.SCHEMA,),
    'freight_road_priorities': (freight_road_priority.SCHEMA,),
    'event_scheduler': (scheduler.SCHEMA,),
    'recurring_event_scheduler': (scheduler.RECURRING_SCHEMA,),
    'causal_scheduling': (scheduler.CAUSAL_SCHEMA,),
    'schedule_interventions': (scheduler.INTERVENTION_SCHEMA,),
    'versioned_work': (tasks.SCHEMA,),
    'foundation_structures': (foundations.SCHEMA,),
    'foundation_life_constraints': (foundations.LIFE_CONSTRAINT_SCHEMA,),
    'inner_life': (inner_life.SCHEMA,),
    'spiritual_support': (obligations.SCHEMA,),
    'trial_imprints': (imprints.SCHEMA,),
    'trial_residue_custody': (imprints.RESIDUE_CUSTODY_SCHEMA,),
    'ruin_discovery_evidence': (ruins.DISCOVERY_EVIDENCE_SCHEMA,),
    'field_accounting': (fields.SCHEMA,),
    'production_networks': (production.SCHEMA,),
    'production_recipe_compiler': (production.COMPILER_SCHEMA,),
    'production_equipment_custody': (production.EQUIPMENT_SCHEMA,),
    'production_equipment_properties': (),
    'expanded_craft_catalog': (),
    'festival_art_programs': (festival_arts.SCHEMA,),
    'spatial_storage_history': (spatial_storage.SCHEMA,),
    'clinical_followup_history': (clinical_followups.SCHEMA,),
    'artifact_refinement_lineage': (artifacts.REFINEMENT_SCHEMA,),
    'habitat_condition_history': (fauna.ECOLOGY_HISTORY_SCHEMA,),
    'habitat_interaction_history': (fauna.INTERACTION_HISTORY_SCHEMA,),
    'habitat_pollution_history': (),
    'habitat_condition_model_version': (),
    'fauna_material_history': (fauna.MATERIAL_LEDGER_SCHEMA,),
    'habitat_migration_history': (fauna.HABITAT_MIGRATION_SCHEMA,),
    'beast_cultivation_history': (fauna.BEAST_CULTIVATION_SCHEMA,),
    'professional_beast_husbandry': (husbandry.SCHEMA,),
    'beast_herb_symbiosis': (symbiosis.SCHEMA,),
    'nonhuman_cultivation_disciplines': (beast_disciplines.SCHEMA,),
    'expedition_beast_guidance': (beast_bonds.GUIDANCE_SCHEMA,),
    'interdisciplinary_research': (research.SCHEMA,),
    'fauna_ecology_research': (research.FAUNA_RESEARCH_SCHEMA,),
    'fauna_research_pollution_history': (),
    'fauna_research_interaction_history': (),
    'craft_research_experiments': (research.EXPERIMENT_SCHEMA,),
    'clinical_outcome_research': (research.CLINICAL_SCHEMA,),
    'herb_ecology_research': (research.HERB_ECOLOGY_SCHEMA,),
    'formation_siting_research': (research.FORMATION_RESEARCH_SCHEMA,),
    'observatory_records': (astronomy.SCHEMA,),
    'forecast_calibration_research': (research.FORECAST_RESEARCH_SCHEMA,),
    'knowledge_source_history': (knowledge_provenance.SCHEMA,),
    'technique_invention_provenance': (),
    'rumor_lineage': (news.RUMOR_SCHEMA,),
    'archive_courier_routes': (archive_couriers.SCHEMA,),
    'archive_exchange_outcomes': (archive_couriers.OUTCOME_SCHEMA,),
    'archive_access_history': (libraries.ACCESS_SCHEMA,),
    'sect_vault_access_history': (sect_vaults.ACCESS_SCHEMA,),
    'discipleship_access_history': (mentorship.ACCESS_SCHEMA,),
    'discipleship_causal_outcomes': (mentorship.OUTCOME_MIGRATION_SCHEMA,),
    'geomantic_surveys': (geomancy.SCHEMA,),
    'geomantic_planning': (geomantic_planning.SCHEMA,),
    'research_partnerships': (research_partnerships.SCHEMA,),
    'research_partnership_history': (research_partnerships.HISTORY_SCHEMA,),
    'research_partnership_finance': (research_partnerships.FINANCE_SCHEMA,),
    'shared_practice_reservations': (reservations.SCHEMA,),
    'observer_query_indexes': ('''CREATE INDEX IF NOT EXISTS person_mastery_filter ON knowledge(person,mastery);
        CREATE INDEX IF NOT EXISTS people_home_directory ON people(home,id);
        CREATE INDEX IF NOT EXISTS person_organization_filter ON memberships(person,organization);
        CREATE INDEX IF NOT EXISTS vocational_history_person_year ON vocational_experience(person,year DESC,trade,activity);
        CREATE INDEX IF NOT EXISTS active_reservation_person ON practice_reservations(person) WHERE released IS NULL;
        CREATE INDEX IF NOT EXISTS active_illness_person ON illness_episodes(person) WHERE resolved IS NULL;
        CREATE INDEX IF NOT EXISTS active_disaster_site ON disasters(settlement) WHERE resolved IS NULL;''',),
    'reservation_owner_expansion': (),
    'reservation_research_owner_expansion': (),
    'reservation_revision_history': (reservations.REVISION_SCHEMA,),
    'alchemy_input_history': (alchemy.INPUT_SCHEMA,),
    'alchemy_expiry_history': (alchemy.EXPIRY_SCHEMA,),
    'talisman_input_history': (talismans.INPUT_SCHEMA,),
    'talisman_expiry_history': (talismans.EXPIRY_SCHEMA,),
    'workshop_input_history': (workshops.INPUT_SCHEMA,),
    'workshop_operator_history': (),
    'spiritual_continuity': (continuity.SCHEMA,),
    'world_setting_profiles': (setting_profiles.SCHEMA,),
    'long_cosmic_turnings': (cosmic_cycles.SCHEMA,),
    'funded_ecological_restoration': (restoration.SCHEMA,),
    'scheduled_ecological_restoration': (restoration.WORK_SCHEMA,),
    'developmental_gifts': (gift_expression.SCHEMA,),
    'configurable_anatomy': (anatomy.SCHEMA,),
    'archaeological_strata': (stratigraphy.SCHEMA,),
    'archaeological_studies': (archaeology.SCHEMA,),
    'personal_inner_worlds': (inner_worlds.SCHEMA,),
    'shared_energy_accounting': (spiritual_energy.SCHEMA,),
    'mortal_life_anchors': (mortal_anchors.SCHEMA,),
    'long_life_chapters': (life_chapters.SCHEMA,),
    'local_written_chronicles': (local_chronicles.SCHEMA,),
    'chronicle_readership': (local_chronicles.READING_SCHEMA,),
    'household_heirlooms': (heirlooms.SCHEMA,),
    'staged_personal_intentions': (intentions.SCHEMA,),
    'bounded_decision_advice': (decision_broker.SCHEMA,),
    'scoped_beliefs': (beliefs.SCHEMA,),
    'sect_curricula': (lectures.SCHEMA,),
    'curriculum_access_evidence': (lectures.ACCESS_SCHEMA,),
    'local_services': (services.SCHEMA,),
    'construct_component_history': (construct_components.SCHEMA,),
    'written_language_history': (written_languages.SCHEMA,),
    'calligraphic_editions': (calligraphy.SCHEMA,),
    'scripture_annotations': (scripture.SCHEMA,),
    'composite_arts': (composites.SCHEMA,),
    'scheduled_breakthroughs': (advancement.SCHEMA,),
    'graded_tribulations': (trial_stages.SCHEMA,),
    'finite_ambient_supply': (ambient.SCHEMA,),
    'elapsed_personal_practice': (daily_practice.SCHEMA,),
    'channel_expenditure_ledger': (spiritual_energy.USE_SCHEMA,),
    'spiritual_condition_registry': (conditions.SCHEMA,),
    'spiritual_care_appointments': (spiritual_care.SCHEMA,),
    'applied_research_outcomes': (field_studies.SCHEMA,),
    'seclusion_supplies': (retreats.SCHEMA,),
    'booked_practice_groups': (group_practice.SCHEMA,),
    'structure_investments': (structure_work.SCHEMA,),
    'capability_and_assessments': (capability.SCHEMA,),
    'hidden_spiritual_laws': (spiritual_laws.SCHEMA,),
    'spiritual_encounters': (encounters.SCHEMA,),
    'personal_styles': (personal_styles.SCHEMA,),
    'cultivation_frontier_realms': (frontier_realms.SCHEMA,),
    'settlement_auctions': (auctions.SCHEMA,),
    'spiritual_puppets': (puppets.SCHEMA,),
    'spiritual_art_crafts': (spiritual_arts.SCHEMA,),
    'everyday_social_rituals': (everyday_rituals.SCHEMA,),
    'karma_and_omens': (karma.SCHEMA,),
    'beast_symbiosis': (beast_bonds.SCHEMA,),
    'technical_standards': (trade_standards.SCHEMA,),
    'tribulation_byproduct_records': (tribulation_byproducts.SCHEMA,),
    'hidden_secret_domains': (secret_domains.SCHEMA,),
    'oral_history_traditions': (oral_history.SCHEMA,),
    'unorthodox_cultivation': (unorthodox_arts.SCHEMA,),
    'spatial_logistics_network': (spatial_logistics.SCHEMA,),
    'scripture_translations_log': (scripture_translation.SCHEMA,),
    'deep_seclusion_retreats': (long_seclusion.SCHEMA,),
    'ancestral_legacy_records': (ancestral_legacies.SCHEMA,),
    'spirit_agriculture_terraces': (spirit_agriculture.SCHEMA,),
    'residual_will_records': (residual_wills.SCHEMA,),
    'sect_alliance_charters': (sect_alliances.SCHEMA,),
    'guild_quality_charters': (guild_charters.SCHEMA,),
    'alchemy_recipe_lineages': (alchemy_lineages.SCHEMA,),
    'talisman_inscription_schools': (talisman_schools.SCHEMA,),
    'civic_formation_blueprints': (formation_blueprints.SCHEMA,),
    'artifact_forging_lineages': (artifact_lineages.SCHEMA,),
    'clinical_medicine_protocols': (medicine_research.SCHEMA,),
    'divination_instruments_log': (divination_records.SCHEMA,),
    'martial_curricula_records': (martial_curricula.SCHEMA,),
    'rare_world_phenomena': (rare_phenomena.SCHEMA,),
    'merchant_caravan_routes': (merchant_caravans.SCHEMA,),
    'innate_supernatural_gifts': (special_gifts.SCHEMA,),
    'municipal_public_works': (public_works.SCHEMA,),
    'scholarly_academies_log': (academies.SCHEMA,),
    'dao_debate_records': (dao_debates.SCHEMA,),
    'ecological_depletion_ledgers': (depletion_recovery.SCHEMA,),
    'civic_festival_calendar': (festivals_calendar.SCHEMA,),
    'family_chronicle_records': (family_chronicles.SCHEMA,),
    'municipal_law_codices': (law_codices.SCHEMA,),
    'courier_relay_stations': (courier_guilds.SCHEMA,),
    'sect_scriptoria_workshops': (sect_scriptoria.SCHEMA,),
    'regional_climate_anomalies': (climate_anomalies.SCHEMA,),
    'market_price_index_log': (guild_markets.SCHEMA,),
    'meridian_diagram_records': (meridian_diagrams.SCHEMA,),
    'irrigation_network_records': (irrigation_networks.SCHEMA,),
    'settlement_dialect_profiles': (dialect_shifts.SCHEMA,),
    'tempered_vessel_records': (vessel_refining.SCHEMA,),
    'strategic_commodity_works': (salt_and_iron.SCHEMA,),
    'civic_charity_halls': (charity_halls.SCHEMA,),
    'dao_treatise_commentaries': (dao_texts.SCHEMA,),
    'river_barge_fleets': (river_barges.SCHEMA,),
    'traveling_troupe_visits': (seasonal_fairs.SCHEMA,),
    'sect_founder_relics': (sect_relics.SCHEMA,),
    'local_teahouse_hubs': (tea_houses.SCHEMA,),
    'surveyed_mineral_veins': (mineral_veins.SCHEMA,),
    'shared_meditation_halls': (meditation_halls.SCHEMA,),
    'paper_ink_mills': (paper_mills.SCHEMA,),
    'territorial_boundary_markers': (boundary_markers.SCHEMA,),
    'sect_infirmary_wards': (sect_infirmaries.SCHEMA,),
    'medicinal_herb_gardens': (herb_gardens.SCHEMA,),
    'local_watch_garrisons': (watch_garrisons.SCHEMA,),
    'body_tempering_cycles': (body_tempering.SCHEMA,),
    'managed_timber_yards': (timber_yards.SCHEMA,),
    'seasonal_river_floods': (river_floods.SCHEMA,),
    'dao_comprehension_pavilions': (dao_pavilions.SCHEMA,),
    'ceramic_kiln_works': (kiln_works.SCHEMA,),
    'local_tribunal_records': (tribunal_records.SCHEMA,),
    'public_granary_ledgers': (granary_ledgers.SCHEMA,),
    'inter_site_toll_bridges': (toll_bridges.SCHEMA,),
    'artisan_apprenticeship_rolls': (artisan_apprentices.SCHEMA,),
    'civic_census_surveys': (civic_censuses.SCHEMA,),
    'indexed_archive_catalogs': (archive_catalogs.SCHEMA,),
    'local_legends_folklore': (local_legends.SCHEMA,),
    'recurring_lineage_rites': (lineage_rites.SCHEMA,),
    'artisan_craft_songs': (craft_songs.SCHEMA,),
    'cadastral_land_surveys': (land_surveys.SCHEMA,),
    'natural_spirit_springs': (spirit_springs.SCHEMA,),
    'local_midwife_posts': (midwife_records.SCHEMA,),
    'neighborhood_elder_councils': (elder_councils.SCHEMA,),
    'civic_orphan_wards': (orphan_wards.SCHEMA,),
    'alchemy_pill_furnaces': (pill_furnaces.SCHEMA,),
    'memorial_sword_graves': (sword_graves.SCHEMA,),
    'spirit_beast_pens': (beast_pens.SCHEMA,),
    'local_incense_shrines': (incense_shrines.SCHEMA,),
    'inscribed_jade_slips': (jade_slips.SCHEMA,),
    'pigment_dye_works': (dye_works.SCHEMA,),
    'silk_weaving_looms': (silk_looms.SCHEMA,),
    'stone_quarry_sites': (quarry_sites.SCHEMA,),
    'managed_fish_ponds': (fish_ponds.SCHEMA,),
    'winter_ice_houses': (ice_houses.SCHEMA,),
    'ridge_signal_beacons': (signal_beacons.SCHEMA,),
    'official_post_houses': (post_houses.SCHEMA,),
    'night_watch_patrols': (night_watches.SCHEMA,),
    'water_rights_courts': (water_courts.SCHEMA,),
    'seasonal_drought_logs': (drought_logs.SCHEMA,),
    'strategy_chess_circles': (chess_circles.SCHEMA,),
    'festival_lantern_guilds': (lantern_guilds.SCHEMA,),
    'scholar_reading_circles': (book_clubs.SCHEMA,),
    'seismic_earthquake_records': (earthquake_records.SCHEMA,),
    'celestial_star_showers': (star_showers.SCHEMA,),
    'ancestral_graveyard_registers': (graveyard_registers.SCHEMA,),
    'seasonal_forest_fires': (forest_fires.SCHEMA,),
    'seasonal_shrine_fairs': (shrine_fairs.SCHEMA,),
    'kin_migration_ledgers': (kin_migrations.SCHEMA,),
    'technique_blueprint_compiler': (technique_compiler.SCHEMA,),
    'deterministic_causality_log': (causality_log.SCHEMA,),
    'transactional_integrity_ledger': (integrity_ledger.SCHEMA,),
    'breakthrough_readiness_pipeline': (breakthrough_pipeline.SCHEMA,),
    'persistent_cognitive_state': (cognitive_state.SCHEMA,),
    'formula_material_science': (recipe_science.SCHEMA,),
    'formation_array_engineering': (formation_engineering.SCHEMA,),
    'exclusive_seclusion_plans': (seclusion_scheduler.SCHEMA,),
    'multi_signal_convergence': (opportunity_convergence.SCHEMA,),
    'hazard_forecast_calibration': (forecast_calibration.SCHEMA,),
    'material_lot_provenance': (material_provenance.SCHEMA,),
    'household_budget_ledgers': (household_ledgers.SCHEMA,),
    'world_quality_scorecards': (quality_metrics.SCHEMA,),
    'checksummed_archive_bundles': (archive_bundles.SCHEMA,),
    'shared_crafting_orders': (crafting_engine.SCHEMA,),
    'demographic_continuity_snapshots': (genealogy_graph.SCHEMA,),
    'tracked_artifact_lifecycle': (artifact_lifecycle.SCHEMA,),
    'habitat_ecology_dynamics': (ecology_dynamics.SCHEMA,),
    'stratified_excavation_sites': (archaeology_layers.SCHEMA,),
    'schema_contract_receipts': (schema_contract.SCHEMA,),
    'innate_aptitude_profiles': (genetics_expression.SCHEMA,),
    'configurable_anatomy_plans': (anatomy_blueprints.SCHEMA,),
    'org_governance_scorecards': (org_governance.SCHEMA,),
    'diplomatic_envoy_ledger': (diplomacy_ledger.SCHEMA,),
    'inter_site_market_clearing': (market_clearing.SCHEMA,),
    'technique_invention_drafts': (technique_invention.SCHEMA,),
    'regional_domain_equilibrium': (domain_equilibrium.SCHEMA,),
    'spiritual_tide_cycles': (era_dynamics.SCHEMA,),
    'education_outcome_records': (education_outcomes.SCHEMA,),
    'economic_specialization_profiles': (specialization_index.SCHEMA,),
    'research_quality_reports': (research_quality.SCHEMA,),
    'failure_cascade_propagation': (failure_propagation.SCHEMA,),
    'failure_cascade_work_consequences': (failure_propagation.WORK_MIGRATION_SCHEMA,),
    'resolved_encounter_logs': (encounter_resolution.SCHEMA,),
    'npc_decision_engine': (decision_engine.SCHEMA,),
    'bounded_llm_replay': (llm_replay.SCHEMA,),
    'engineered_construct_fleet': (construct_engineering.SCHEMA,),
    'identity_continuity_anchors': (identity_continuity.SCHEMA,),
    'bounded_pocket_domains': (pocket_domain_ops.SCHEMA,),
    'collective_insight_sessions': (collective_insight.SCHEMA,),
    'cultural_craft_guilds': (cultural_crafts.SCHEMA,),
    'spatial_relay_logistics': (relay_logistics.SCHEMA,),
    'charter_compliance_audits': (standards_compliance.SCHEMA,),
    'karma_ascension_ledger': (karma_recognition.SCHEMA,),
    'discovered_realm_paths': (realm_discoveries.SCHEMA,),
    'composite_arts_registry': (composite_arts.SCHEMA,),
    'site_spiritual_residues': (spiritual_residues.SCHEMA,),
    'household_heirloom_objects': (ordinary_objects.SCHEMA,),
    'everyday_object_event_history': (ordinary_objects.OBJECT_EVENTS_MIGRATION_SCHEMA,),
    'shared_profession_contracts': (profession_contracts.SCHEMA,),
    'engineered_talisman_plates': (talisman_engineering.SCHEMA,),
    'spatial_custody_vaults': (custody_vaults.SCHEMA,),
    'energy_resonance_states': (energy_resonance.SCHEMA,),
    'personal_gifts_curses': (gift_curses.SCHEMA,),
    'institutional_traditions_log': (institutional_traditions.SCHEMA,),
    'economic_insolvency_events': (economic_edge_cases.SCHEMA,),
    'territorial_charter_status': (territorial_charters.SCHEMA,),
    'rolling_climate_regimes': (climate_regimes.SCHEMA,),
    'martial_curricula_schools': (combat_schools.SCHEMA,),
    'practical_tech_adoption': (tech_adoption.SCHEMA,),
    'site_restoration_projects': (site_restoration.SCHEMA,),
    'qi_spirit_terraces': (spirit_terraces.SCHEMA,),
    'beast_husbandry_assignments': (husbandry_contracts.SCHEMA,),
    'clinical_triage_scoring': (clinical_triage.SCHEMA,),
    'scripture_edition_lineage': (scripture_editions.SCHEMA,),
    'observatory_instrument_registry': (instrument_registry.SCHEMA,),
    'controlled_artifact_refinements': (artifact_refinement.SCHEMA,),
    'alchemy_recipe_versions_log': (recipe_lineages.SCHEMA,),
    'soul_lineage_continuity': (soul_lineage.SCHEMA,),
    'multi_hop_freight_network': (freight_network.SCHEMA,),
    'institutional_succession_engine': (succession_engine.SCHEMA,),
    'rumor_provenance_tracking': (rumor_provenance.SCHEMA,),
    'auction_escrow_clearing': (auction_clearing.SCHEMA,),
    'estate_probate_settlement': (estate_settlement.SCHEMA,),
    'sect_contribution_ledger': (sect_contributions.SCHEMA,),
    'survey_expedition_parties': (expedition_parties.SCHEMA,),
    'dao_synthesis_works': (dao_synthesis.SCHEMA,),
    'wage_labor_contracts': (labor_contracts.SCHEMA,),
    'ruin_stratigraphy_decay': (ruin_decay.SCHEMA,),
    'bilateral_treaty_enforcement': (treaty_enforcement.SCHEMA,),
    'energy_vessel_custody': (vessel_custody.SCHEMA,),
    'institution_charter_governance': (institution_charters.SCHEMA,),
    'facility_service_bookings': (service_bookings.SCHEMA,),
    'technique_lineage_dag': (technique_lineage_dag.SCHEMA,),
    'asset_title_leases': (asset_leases.SCHEMA,),
    'personal_goal_commitments': (personal_commitments.SCHEMA,),
    'recorded_law_enforcement': (law_enforcement.SCHEMA,),
    'ecological_pollution_recovery': (pollution_recovery.SCHEMA,),
    'ecological_pollution_transport': (pollution_transport.SCHEMA,),
    'bounded_loan_ledger': (loan_ledger.SCHEMA,),
    'meridian_strain_recovery': (anatomy_strain.SCHEMA,),
    'bloodline_expression_awakening': (bloodline_awakening.SCHEMA,),
    'trade_escrow_settlement': (guild_escrow.SCHEMA,),
    'directed_social_ties': (relationship_ties.SCHEMA,),
    'inner_world_apertures': (inner_world_states.SCHEMA,),
    'containment_custody_graph': (containment_custody.SCHEMA,),
    'institutional_dissolution_ledger': (institutional_dissolution.SCHEMA,),
    'currency_redenomination': (currency_reform.SCHEMA,),
    'legacy_will_stewardship': (legacy_wills.SCHEMA,),
    'site_knowledge_access': (site_knowledge.SCHEMA,),
    'research_team_projects': (research_teams.SCHEMA,),
    'scripture_transmission_events': (scripture_transmission.SCHEMA,),
    'profession_guild_licensing': (guild_licensing.SCHEMA,),
    'religion_doctrines_ledger': (religion_doctrines.SCHEMA,),
    'spatial_freight_corridors': (spatial_freight.SCHEMA,),
    'episodic_memory_tiers': (episodic_memory.SCHEMA,),
    'supply_chain_networks': (production_networks.SCHEMA,),
    'supply_component_buffers': (production_networks.BUFFER_MIGRATION_SCHEMA,),
    'canonical_realm_catalog': (realm_catalog.SCHEMA,),
    'staged_formation_arrays': (formation_arrays.SCHEMA,),
    'artifact_maintenance_ledger': (artifact_maintenance.SCHEMA,),
    'standard_certifications_ledger': (standard_certifications.SCHEMA,),
    'household_care_obligations': (household_care.SCHEMA,),
    'climate_year_states_ledger': (climate_seasons.SCHEMA,),
    'talisman_charge_batches': (talisman_stocks.SCHEMA,),
    'diplomatic_offer_negotiations': (diplomatic_envoys.SCHEMA,),
    'alchemy_pill_batches': (alchemy_batches.SCHEMA,),
    'ruin_strata_layers': (ruin_strata.SCHEMA,),
    'civic_public_budgets': (public_budgets.SCHEMA,),
    'tribulation_trial_records': (tribulation_logs.SCHEMA,),
    'ascension_gate_receipts': (ascension_gates.SCHEMA,),
    'mutual_insurance_pools': (insurance_pools.SCHEMA,),
    'market_tariff_schedules': (market_tariffs.SCHEMA,),
    'sect_rank_examinations': (sect_examinations.SCHEMA,),
    'migration_wave_records': (migration_waves.SCHEMA,),
    'pill_consumption_ledger': (pill_consumption.SCHEMA,),
    'annual_harvest_ledgers': (harvest_ledgers.SCHEMA,),
    'beast_breeding_pedigrees': (beast_lineages.SCHEMA,),
    'archive_classification_logs': (archive_redactions.SCHEMA,),
    'workshop_bay_queues': (workshop_queues.SCHEMA,),
    'llm_budget_replay': (llm_budget_ledger.SCHEMA,),
    'sect_tribute_obligations': (sect_tributes.SCHEMA,),
    'guild_market_concentration': (guild_monopolies.SCHEMA,),
    'meditation_retreat_sessions': (meditation_retreats.SCHEMA,),
    'maintained_trade_routes': (trade_routes.SCHEMA,),
    'physical_lineage_memorials': (lineage_memorials.SCHEMA,),
    'civic_tax_exemptions': (guild_charters_tax.SCHEMA,),
    'binding_spiritual_oaths': (karma_oaths.SCHEMA,),
    'autonomous_construct_worklogs': (construct_worklogs.SCHEMA,),
    'cultural_festival_attendance': (festival_attendance.SCHEMA,),
    'wild_herb_foraging': (herb_foraging.SCHEMA,),
    'physical_courier_dispatches': (courier_dispatches.SCHEMA,),
    'dao_forum_debates': (dao_debates_log.SCHEMA,),
    'municipal_granary_reserves': (granary_reserves.SCHEMA,),
    'apprentice_mentor_contracts': (apprentice_mentors.SCHEMA,),
    'finite_ore_deposits': (mineral_quarries.SCHEMA,),
    'academy_tuition_enrollments': (academy_enrollments.SCHEMA,),
    'municipal_water_wells': (water_wells.SCHEMA,),
    'scriptorium_manuscript_copies': (sect_scriptorium_copies.SCHEMA,),
    'armed_caravan_escorts': (caravan_escorts.SCHEMA,),
    'clinic_patient_admissions': (clinic_patients.SCHEMA,),
    'crossing_bridge_tolls': (bridge_tolls.SCHEMA,),
    'perimeter_watch_alarms': (sect_alarms.SCHEMA,),
    'artisan_textile_batches': (dye_textiles.SCHEMA,),
    'culinary_cuisine_batches': (cuisine_batches.SCHEMA,),
    'divination_calibration_logs': (divination_accuracy.SCHEMA,),
    'scripture_translation_drift': (translation_drift.SCHEMA,),
    'institutional_tribunal_rulings': (tribunal_rulings.SCHEMA,),
    'annual_labor_schema_v1': (),
    'local_activity_eligibility_indexes_v1': (
        'CREATE INDEX IF NOT EXISTS resident_comprehension ON people(home,comprehension DESC,id) WHERE death IS NULL;',
        'CREATE INDEX IF NOT EXISTS guild_member_activity ON guild_members(person,left,guild);',
        'CREATE INDEX IF NOT EXISTS active_mentor_apprentice ON mentor_contracts(apprentice,settlement,status);',
    ),
    'musical_troupe_performances': (music_troupes.SCHEMA,),
    'formation_anchor_calibrations': (formation_calibration.SCHEMA,),
    'settlement_guild_auction_lots': (guild_auctions.SCHEMA,),
    'ruin_expedition_dispatches': (ruin_expeditions.SCHEMA,),
    'territorial_boundary_inspections': (boundary_surveys.SCHEMA,),
    'talisman_discharge_qa_tests': (talisman_tests.SCHEMA,),
    'alchemy_furnace_trials': (alchemy_trials.SCHEMA,),
    'river_ferry_crossings': (ferry_crossings.SCHEMA,),
    'orphan_ward_placements': (orphan_placements.SCHEMA,),
    'signal_beacon_transmissions': (beacon_signals.SCHEMA,),
    'waterway_canal_dredging': (canal_dredging.SCHEMA,),
    'artifact_provenance_appraisals': (artifact_appraisals.SCHEMA,),
    'municipal_night_patrols': (night_patrols.SCHEMA,),
    'timber_grove_harvest_logs': (timber_felling.SCHEMA,),
    'civic_census_audit_logs': (census_audits.SCHEMA,),
    'salt_evaporation_batches': (salt_works.SCHEMA,),
    'sect_relic_custody_audits': (sect_relic_audits.SCHEMA,),
    'scriptorium_paper_batches': (paper_batches.SCHEMA,),
    'guild_master_elections': (guild_elections.SCHEMA,),
    'hydrological_river_gauges': (river_gauges.SCHEMA,),
    'sect_archive_vault_audits': (sect_archive_audits.SCHEMA,),
    'municipal_granary_audits': (granary_inspections.SCHEMA,),
    'institutional_charter_reviews': (charter_reviews.SCHEMA,),
    'spirit_spring_audits': (spring_audits.SCHEMA,),
    'pigment_dye_harvests': (dye_harvests.SCHEMA,),
    'post_house_courier_stations': (courier_stations.SCHEMA,),
    'medicinal_herb_curing': (herb_drying.SCHEMA,),
    'fiscal_tax_remittances': (tax_remittances.SCHEMA,),
    'flood_levee_repairs': (levee_repairs.SCHEMA,),
    'scholarly_debate_logs': (scholar_debates.SCHEMA,),
    'ancestral_tomb_watches': (sect_tomb_watches.SCHEMA,),
    'iron_smelting_batches': (iron_smelting.SCHEMA,),
    'annual_almanac_editions': (almanac_editions.SCHEMA,),
    'emergency_granary_transfers': (granary_transfers.SCHEMA,),
    'apothecary_pill_audits': (pill_audits.SCHEMA,),
    'merchant_warehouse_audits': (warehouse_audits.SCHEMA,),
    'drought_ration_decrees': (drought_rationing.SCHEMA,),
    'apprentice_mastery_exams': (apprentice_exams.SCHEMA,),
    'sect_scripture_exams': (sect_scripture_exams.SCHEMA,),
    'guild_regulatory_fines': (guild_fines.SCHEMA,),
    'clinic_medicinal_supplies': (clinic_supplies.SCHEMA,),
    'quarry_stability_audits': (quarry_audits.SCHEMA,),
    'sect_alchemy_orders': (sect_alchemy_orders.SCHEMA,),
    'crossing_toll_audits': (toll_audits.SCHEMA,),
    'academy_school_audits': (school_audits.SCHEMA,),
    'municipal_well_repairs': (well_repairs.SCHEMA,),
    'settlement_fire_watches': (fire_watches.SCHEMA,),
    'guild_solvency_audits': (guild_audits.SCHEMA,),
    'sect_ward_patrols': (sect_ward_patrols.SCHEMA,),
    'public_relief_audits': (relief_audits.SCHEMA,),
    'rumor_verification_audits': (rumor_audits.SCHEMA,),
    'tribulation_prep_checklists': (sect_tribulation_preps.SCHEMA,),
    'seasonal_climate_audits': (climate_audits.SCHEMA,),
    'caravan_cargo_audits': (caravan_audits.SCHEMA,),
    'karma_oath_audits': (karma_audits.SCHEMA,),
    'ruin_site_audits': (site_audits.SCHEMA,),
    'charity_hall_audits': (charity_audits.SCHEMA,),
    'currency_mint_audits': (mint_audits.SCHEMA,),
    'diplomatic_treaty_audits': (treaty_audits.SCHEMA,),
    'sect_disciple_audits': (sect_disciple_audits.SCHEMA,),
    'crossing_bridge_audits': (bridge_audits.SCHEMA,),
    'clan_lineage_audits': (lineage_audits.SCHEMA,),
    'foundation_integrity_audits': (foundation_audits.SCHEMA,),
    'market_stability_audits': (market_audits.SCHEMA,),
    'meridian_channel_audits': (meridian_audits.SCHEMA,),
    'farmland_soil_audits': (soil_audits.SCHEMA,),
    'detention_prison_audits': (prison_audits.SCHEMA,),
    'artisan_workshop_audits': (workshop_audits.SCHEMA,),
    'sect_sparring_audits': (sparring_audits.SCHEMA,),
    'spirit_beast_health_audits': (beast_health_audits.SCHEMA,),
    'academy_accreditation_audits': (academy_audits.SCHEMA,),
    'river_dock_audits': (dock_audits.SCHEMA,),
    'technique_reliability_audits': (technique_audits.SCHEMA,),
    'storage_seal_audits': (storage_audits.SCHEMA,),
    'pollution_remediation_audits': (pollution_audits.SCHEMA,),
    'insurance_pool_audits': (insurance_audits.SCHEMA,),
    'inner_world_stability_audits': (inner_world_audits.SCHEMA,),
    'archive_integrity_audits': (archive_audits.SCHEMA,),
    'bloodline_vitality_audits': (bloodline_audits.SCHEMA,),
    'credit_exposure_audits': (credit_audits.SCHEMA,),
    'mine_safety_audits': (mine_audits.SCHEMA,),
    'clinic_hygiene_audits': (clinic_audits.SCHEMA,),
    'formation_alignment_audits': (formation_audits.SCHEMA,),
    'freight_corridor_audits': (freight_audits.SCHEMA,),
    'law_enforcement_audits': (law_audits.SCHEMA,),
    'tariff_compliance_audits': (tariff_audits.SCHEMA,),
    'alchemy_furnace_audits': (alchemy_audits.SCHEMA,),
    'ruin_containment_audits': (ruin_audits.SCHEMA,),
    'patrol_coverage_audits': (patrol_audits.SCHEMA,),
    'sect_talisman_stock_audits': (sect_talisman_audits.SCHEMA,),
    'diplomacy_standing_audits': (diplomacy_audits.SCHEMA,),
    'artifact_armory_audits': (artifact_audits.SCHEMA,),
    'timber_canopy_audits': (timber_audits.SCHEMA,),
    'granary_reserve_supply_audits': (granary_supply_audits.SCHEMA,),
    'succession_continuity_audits': (succession_audits.SCHEMA,),
    'sect_doctrine_orthodoxy_audits': (sect_doctrine_audits.SCHEMA,),
    'household_resilience_audits': (household_audits.SCHEMA,),
    'waterway_navigability_audits': (waterway_audits.SCHEMA,),
    'sect_seclusion_safety_audits': (sect_seclusion_audits.SCHEMA,),
    'guild_charter_compliance_audits': (guild_charter_audits.SCHEMA,),
    'spring_vein_pressure_audits': (spring_vein_audits.SCHEMA,),
    'relief_fund_solvency_audits': (relief_fund_audits.SCHEMA,),
    'school_endowment_funding_audits': (school_funding_audits.SCHEMA,),
    'workshop_floor_safety_audits': (workshop_safety_audits.SCHEMA,),
    'sect_scripture_vault_preservation': (sect_scripture_vault_audits.SCHEMA,),
    'river_bank_stability_audits': (river_bank_audits.SCHEMA,),
    'courier_relay_timeliness_audits': (courier_audits.SCHEMA,),
    'mint_bullion_reserve_audits': (mint_reserve_audits.SCHEMA,),
    'cadastral_registry_audits': (cadastral_audits.SCHEMA,),
    'sect_herb_garden_vitality_audits': (sect_herbal_garden_audits.SCHEMA,),
    'festival_observance_audits': (festival_audits.SCHEMA,),
    'guild_auction_fairness_audits': (auction_audits.SCHEMA,),
    'climate_station_calibration_audits': (climate_station_audits.SCHEMA,),
    'sect_pill_vault_retention_audits': (sect_pill_vault_audits.SCHEMA,),
    'orphanage_care_sufficiency_audits': (orphanage_audits.SCHEMA,),
    'salt_monopoly_reserve_audits': (salt_reserve_audits.SCHEMA,),
    'sect_tomb_seal_audits': (sect_tomb_audits.SCHEMA,),
    'boundary_post_readiness_audits': (boundary_post_audits.SCHEMA,),
    'unified_content_packs': (pack_registry.SCHEMA,),
    'audited_god_mode': (god_mode.SCHEMA,),
    'worker_additive_schema_reconciliation_v1': (),
    'worker_root_observation_access_v1': (genetics_expression.OBSERVATION_ACCESS_SCHEMA,),
    'worker_market_order_recovery_v1': (),
    'canonical_realm_progression_v2': (),
    'source_linked_production_relief_v1': ("""
        CREATE TABLE paper_batch_sources(batch INTEGER PRIMARY KEY REFERENCES paper_batches(id),
            shop INTEGER NOT NULL, year INTEGER NOT NULL, UNIQUE(shop,year),
            FOREIGN KEY(shop,year) REFERENCES workshop_orders(shop,year));
        CREATE TABLE smelting_batch_sources(batch INTEGER PRIMARY KEY REFERENCES smelting_batches(id),
            manufacturing_batch INTEGER NOT NULL UNIQUE REFERENCES manufacturing_batches(id));
        CREATE TABLE granary_transfer_sources(transfer INTEGER PRIMARY KEY REFERENCES granary_transfer_logs(id),
            donor INTEGER NOT NULL REFERENCES settlements(id));
        CREATE TABLE cuisine_batch_inputs(batch INTEGER NOT NULL REFERENCES cuisine_batches(id),
            material TEXT NOT NULL, quantity INTEGER NOT NULL CHECK(quantity>0),
            PRIMARY KEY(batch,material));
    """,),
    'material_custody_reconciliation_v1': (),
    'technique_practice_calculation_evidence_v1': (daily_practice.CALCULATION_SCHEMA,),
    'funded_loan_disbursements_v1': (loan_ledger.DISBURSEMENT_SCHEMA,),
    'market_sell_custody_v1': (market_clearing.SELL_CUSTODY_SCHEMA,),
    'unpartnered_wage_accounting_v1': (economy.INDIVIDUAL_WAGE_SCHEMA,),
    'estate_supplemental_receipts_v1': (estate_settlement.SUPPLEMENTAL_SCHEMA,),
    'private_material_title_history_v1': (),
    'material_storage_decay_v1': (material_provenance.STORAGE_DECAY_SCHEMA,),
    'material_source_outputs_v1': (material_provenance.SOURCE_OUTPUT_SCHEMA,),
    'market_freight_delivery_v1': (market_clearing.DELIVERY_SCHEMA,),
    'relay_manifest_projection_v1': (relay_logistics.MANIFEST_PROJECTION_SCHEMA,),
    'habitat_disturbance_inputs_v1': (fauna.HABITAT_INPUT_SCHEMA,),
    'material_flow_period_indexes_v1': (material_provenance.FLOW_INDEX_SCHEMA,),
    'spatial_manifest_capacity_v1': (spatial_freight.MANIFEST_SCHEMA,),
    'personal_audit_subject_indexes_v1': (
        'CREATE INDEX IF NOT EXISTS foundation_audit_subject ON foundation_audit_logs(cultivator,year DESC);',
        'CREATE INDEX IF NOT EXISTS inner_world_audit_subject ON inner_world_audits(cultivator,year DESC);',
        'CREATE INDEX IF NOT EXISTS meridian_audit_subject ON meridian_audit_logs(cultivator,year DESC);',
        'CREATE INDEX IF NOT EXISTS karma_audit_subject ON karma_audit_logs(cultivator,year DESC);',
        'CREATE INDEX IF NOT EXISTS bloodline_audit_subject ON bloodline_audit_logs(carrier,year DESC);',
    ),
    'craft_audit_source_links_v1': (
        'ALTER TABLE pill_audit_logs ADD COLUMN batch INTEGER REFERENCES alchemy_batches(id);',
        'ALTER TABLE alchemy_audit_logs ADD COLUMN furnace INTEGER REFERENCES pill_furnaces(id);',
        'CREATE INDEX IF NOT EXISTS pill_audit_batch_year ON pill_audit_logs(batch,year);',
        'CREATE INDEX IF NOT EXISTS alchemy_audit_furnace_year ON alchemy_audit_logs(furnace,year);',
        'CREATE INDEX IF NOT EXISTS pill_trial_batch ON pill_trials(batch_id,year);',
        'CREATE INDEX IF NOT EXISTS talisman_test_batch ON talisman_qa_tests(batch_id,year);',
    ),
    'law_collection_source_links_v1': (
        'ALTER TABLE institutional_tribunal_rulings ADD COLUMN offense_link_verified INTEGER NOT NULL DEFAULT 0 CHECK(offense_link_verified IN (0,1));',
        'ALTER TABLE institutional_tribunal_rulings ADD COLUMN boundary_marker INTEGER REFERENCES boundary_markers(id);',
        'ALTER TABLE guild_fine_logs ADD COLUMN offense INTEGER REFERENCES offense_records(id);',
        'CREATE INDEX IF NOT EXISTS institutional_ruling_offense ON institutional_tribunal_rulings(offense_id,offense_link_verified);',
        'CREATE INDEX IF NOT EXISTS guild_fine_offense_year ON guild_fine_logs(offense,year);',
        '''CREATE TABLE tribunal_fine_receipts(
            enforcement_action INTEGER PRIMARY KEY REFERENCES enforcement_actions(id),
            ruling INTEGER NOT NULL UNIQUE REFERENCES tribunal_rulings(id)
        );''',
    ),
}

# Install incremental schemas after the domain tables they reference.
for feature in (
    'world_event_provenance', 'entity_causal_heads', 'resident_petitions', 'local_case_law',
    'public_housing_leases', 'crop_loss_mutuals', 'manufactured_goods_freight', 'civic_project_payroll',
    'archive_folio_loans', 'archive_service_bookings', 'school_access_records', 'school_curriculum_versions',
    'ordinary_craft_objects', 'civic_room_services', 'craft_standard_certification', 'civic_construction_phases',
    'household_hospitality', 'guild_design_licenses', 'ordinary_object_custody', 'independent_craft_comparisons',
    'municipal_household_credit', 'civic_facility_operations', 'waystation_lodging', 'dependency_notifications',
    'foundation_support_links', 'foundation_design_research', 'documentary_colloquia', 'civic_appropriations',
    'ordinary_goods_warranties', 'authored_cultural_works', 'registered_personal_names', 'civic_hall_queue',
    'production_license_snapshots', 'household_civic_supply', 'ordinary_craft_lessons', 'civic_facility_history',
    'ordinary_craft_rediscovery', 'scheduled_school_tutoring', 'scheduled_civic_repairs',
    'ordinary_object_work_notices', 'commissioned_lot_holds', 'tutoring_venue_bindings', 'commission_supply_shortages',
):
    FEATURE_SCHEMAS[feature] = FEATURE_SCHEMAS.pop(feature)


class World:
    """World data and behavior."""

    def __init__(self, filename):
        self.db = sqlite3.connect(filename)
        try:
            self.db.execute('PRAGMA foreign_keys=ON')
            self.db.execute('PRAGMA journal_mode=WAL')
            self.db.execute('PRAGMA synchronous=NORMAL')
            if self.db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='meta'").fetchone():
                self.migrate()
        except BaseException:
            self.db.close()
            raise

    def migrate(self):
        """Migrate."""
        from mandate_sim.runtime import schema_migrations
        version = int(self.meta('version'))
        if version not in (1, 2, 3, 4):
            raise ValueError('Unsupported save version.')
        research.upgrade_experiment_disciplines(self.db)
        if version == 4 and not self.pending_features():
            return
        with self.db:
            self.db.execute('BEGIN IMMEDIATE')
            version = int(self.meta('version'))
            features = self.pending_features()
            if version == 4 and not features:
                return
            if version not in (1, 2, 3, 4):
                raise ValueError('Unsupported save version.')
            schemas = [civilization.SCHEMA, cultivation.SCHEMA] if version < 3 else []
            if version == 1:
                schemas.insert(0, society.SCHEMA)
                self.db.execute("INSERT OR IGNORE INTO meta VALUES('full_logging','0')")
            if version < 4:
                schemas.extend((households.SCHEMA, education.SCHEMA,
                               economy.SCHEMA, health.SCHEMA, artifacts.SCHEMA))
            for feature in features:
                schemas.extend(FEATURE_SCHEMAS[feature])
            for schema in schemas:
                schema_migrations.execute_script(self.db, schema)
            if 'annual_labor_schema_v1' in features:
                from mandate_sim.economy import labor_capacity
                labor_capacity.ensure_schema(self.db)
            if 'worker_additive_schema_reconciliation_v1' in features:
                # Earlier workers added tables to already-registered schema
                # constants. Install those additions on existing saves too.
                for schema in (
                    artifacts.REFINEMENT_SCHEMA, fauna.SCHEMA,
                    formation_arrays.SCHEMA, genetics_expression.SCHEMA,
                    secret_legacies.SCHEMA, technique_invention.SCHEMA,
                    auction_clearing.SCHEMA, crafting_engine.SCHEMA,
                    currency_reform.SCHEMA, economic_edge_cases.SCHEMA,
                    freight_network.SCHEMA, market_clearing.SCHEMA,
                    production_networks.SCHEMA, quarry_sites.SCHEMA,
                    demography.SCHEMA, education_outcomes.SCHEMA,
                    genealogy_graph.SCHEMA, guardianship.SCHEMA,
                    households.SCHEMA, relationship_ties.SCHEMA,
                    religion_doctrines.SCHEMA, society.SCHEMA,
                    inner_world_states.SCHEMA, research_teams.SCHEMA,
                    talisman_stocks.SCHEMA, sect_scriptorium_copies.SCHEMA,
                    clinic_patients.SCHEMA, alchemy_batches.SCHEMA,
                ):
                    schema_migrations.install_additions(self.db, schema)
            if 'worker_market_order_recovery_v1' in features:
                schema_migrations.install_additions(self.db, market_clearing.ORDER_SCHEMA)
            if 'material_custody_reconciliation_v1' in features:
                freight_network.upgrade_holds(self.db)
                schema_migrations.install_additions(self.db, auction_clearing.MATERIAL_CUSTODY_SCHEMA)
                schema_migrations.install_additions(self.db, material_provenance.AVAILABILITY_SCHEMA)
            if 'market_sell_custody_v1' in features:
                self.db.execute('DROP VIEW IF EXISTS available_material_lots')
                self.db.execute(material_provenance.AVAILABILITY_SCHEMA.rstrip().rstrip(';') +
                    ' AND NOT EXISTS(SELECT 1 FROM market_sell_lots h WHERE h.lot=l.id AND h.released_year IS NULL)')
            if 'private_material_title_history_v1' in features:
                schema_migrations.install_additions(self.db, auction_clearing.PRIVATE_TITLE_SCHEMA)
            if 'production_equipment_properties' in features:
                self.db.execute('''ALTER TABLE process_designs ADD COLUMN equipment INTEGER NOT NULL
                    DEFAULT 1 CHECK(equipment>=0)''')
                for recipe in production.CATALOG.values():
                    self.db.execute('UPDATE process_designs SET equipment=? WHERE process=?',
                                    (recipe.equipment, recipe.product))
            if 'expanded_craft_catalog' in features:
                production.install(self.db, self.year)
            if 'ordinary_craft_objects' in features:
                production.install(self.db, self.year)
            if 'habitat_pollution_history' in features:
                self.db.execute('''ALTER TABLE habitat_conditions ADD COLUMN pollution INTEGER NOT NULL
                    DEFAULT 0 CHECK(pollution BETWEEN 0 AND 100)''')
                self.db.execute('''ALTER TABLE habitat_conditions ADD COLUMN pollution_known INTEGER NOT NULL
                    DEFAULT 0 CHECK(pollution_known IN (0,1))''')
            if 'habitat_condition_model_version' in features:
                self.db.execute('''ALTER TABLE habitat_conditions ADD COLUMN condition_model INTEGER NOT NULL
                    DEFAULT 0 CHECK(condition_model IN (0,1))''')
            if 'fauna_research_pollution_history' in features:
                self.db.execute('''ALTER TABLE fauna_ecology_observations ADD COLUMN pollution INTEGER NOT NULL
                    DEFAULT 0 CHECK(pollution BETWEEN 0 AND 100)''')
                self.db.execute('''ALTER TABLE fauna_ecology_observations ADD COLUMN pollution_known INTEGER NOT NULL
                    DEFAULT 0 CHECK(pollution_known IN (0,1))''')
            if 'fauna_research_interaction_history' in features:
                self.db.execute('''ALTER TABLE fauna_ecology_observations ADD COLUMN interaction_count INTEGER NOT NULL
                    DEFAULT 0 CHECK(interaction_count>=0)''')
                self.db.execute('''ALTER TABLE fauna_ecology_observations ADD COLUMN competition_pressure INTEGER NOT NULL
                    DEFAULT 0 CHECK(competition_pressure>=0)''')
                self.db.execute('''ALTER TABLE fauna_ecology_observations ADD COLUMN predation_pressure INTEGER NOT NULL
                    DEFAULT 0 CHECK(predation_pressure>=0)''')
                self.db.execute('''ALTER TABLE fauna_ecology_observations ADD COLUMN recruitment_effect INTEGER NOT NULL
                    DEFAULT 0''')
                self.db.execute('''ALTER TABLE fauna_ecology_observations ADD COLUMN loss_effect INTEGER NOT NULL
                    DEFAULT 0''')
                self.db.execute('''ALTER TABLE fauna_ecology_observations ADD COLUMN interactions_known INTEGER NOT NULL
                    DEFAULT 0 CHECK(interactions_known IN (0,1))''')
                self.db.execute('''ALTER TABLE fauna_ecology_observations ADD COLUMN beast_advances INTEGER NOT NULL
                    DEFAULT 0 CHECK(beast_advances>=0)''')
                self.db.execute('''ALTER TABLE fauna_ecology_observations ADD COLUMN beast_growth_known INTEGER NOT NULL
                    DEFAULT 0 CHECK(beast_growth_known IN (0,1))''')
            if 'fauna_material_history' in features:
                self.db.execute('''INSERT OR IGNORE INTO beast_material_openings
                    (settlement,material,baseline_year,stock,certainty)
                    SELECT settlement,material,?,stock,
                        CASE WHEN stock>0 THEN 'reconstructed' ELSE 'observed' END
                    FROM beast_materials''', (self.year,))
                self.db.execute('''INSERT INTO beast_material_movements
                    (settlement,material,year,action,units,artifact)
                    SELECT settlement,material,year,'legacy_infusion',1,artifact FROM artifact_materials''')
            if 'artifact_refinement_lineage' in features:
                self.db.execute('''INSERT OR IGNORE INTO artifact_growth
                    (artifact,stage,resonance,last_year,certainty)
                    SELECT id,0,0,created,'reconstructed' FROM artifacts''')
            if 'beast_cultivation_history' in features:
                self.db.execute('''INSERT OR IGNORE INTO spirit_beast_training
                    (beast,stage,qi_progress,last_year,certainty)
                    SELECT id,0,0,awakened,'reconstructed' FROM spirit_beasts''')
            if version < 3:
                civilization.install(self)
            if version < 4:
                self.db.execute('''CREATE INDEX remembered_encounters ON decisions(actor,target,year DESC,id DESC)
                    WHERE event IS NOT NULL''')
                economy.install(self.db)
            if 'regional_systems' in features:
                governance.install(self.db, self.year)
                herbalism.install(self.db)
                climate.install(self.db, self.year)
            if 'institutional_systems' in features:
                sects.register(self.db, self.year)
                clans.register(self.db, self.year)
                bloodlines.install(self)
                fauna.install(self)
            if 'land_systems' in features:
                watersheds.install(self)
                agriculture.register(self, self.year)
                finance.register(self.db, self.year)
                workshops.register(self.db)
                festivals.register(self.db, self.year)
            if 'transport_systems' in features:
                roads.register(self.db, self.year)
                annals.install(self.db)
                annals.index(self.db)
            if 'chronicle_eras' in features:
                eras.baseline(self.db, self.year)
                demography.census(self.db, self.year)
            if 'cultivation_depth' in features:
                technique_forms.register(self, self.year)
            if 'field_accounting' in features:
                fields.register(self.db, self.year)
            if 'observatory_records' in features:
                astronomy.install(self.db, self.year)
            if 'knowledge_source_history' in features:
                knowledge_provenance.install(self.db)
            if 'technique_invention_provenance' in features:
                knowledge_provenance.upgrade_source_types(self.db)
                knowledge_provenance.install(self.db)
            if 'rumor_lineage' in features:
                news.install_rumor_lineage(self.db)
            if 'reservation_owner_expansion' in features or 'reservation_research_owner_expansion' in features:
                reservations.upgrade_owner_types(self.db)
            if 'dependency_scope_expansion' in features:
                dependencies.upgrade_scopes(self.db)
            if ('shared_practice_reservations' in features or 'reservation_owner_expansion' in features or
                    'reservation_research_owner_expansion' in features):
                reservations.install(self.db)
            if 'observer_query_indexes' in features:
                self.db.execute('''CREATE INDEX IF NOT EXISTS active_reservation_person
                    ON practice_reservations(person) WHERE released IS NULL''')
            if 'alchemy_input_history' in features:
                alchemy.install_input_history(self.db)
            if 'trial_residue_custody' in features:
                imprints.install_residue_custody(self.db, self.year)
            if 'ruin_discovery_evidence' in features:
                ruins.install_discovery_evidence(self.db)
            if 'alchemy_expiry_history' in features:
                alchemy.install_expiry_history(self.db, self.year)
            if 'talisman_input_history' in features:
                talismans.install_input_history(self.db)
            if 'talisman_expiry_history' in features:
                talismans.install_expiry_history(self.db, self.year)
            if 'workshop_input_history' in features:
                workshops.install_input_history(self.db)
            if 'workshop_operator_history' in features:
                workshops.install_operator_history(self.db)
            if 'production_networks' in features:
                production.install(self.db, self.year)
            if 'event_scheduler' in features:
                if self.db.execute("SELECT 1 FROM meta WHERE key='day_tick'").fetchone() is None:
                    self.db.execute("INSERT INTO meta(key,value) VALUES('day_tick',?)",
                                    (str(self.year * scheduler.DAYS_PER_YEAR),))
                scheduler.backfill_natural_deaths(self.db, int(self.meta('day_tick')))
            if 'recurring_event_scheduler' in features:
                scheduler.install_recurring(self.db)
            if 'world_namespace' in features:
                world_identity.install(self.db)
            if 'world_fork_history' in features:
                world_identity.install_forks(self.db)
            if 'hidden_spiritual_laws' in features:
                spiritual_laws.install(self.db, self.year, int(self.meta('seed')))
            if 'cultivation_frontier_realms' in features:
                frontier_realms.install(self.db, self.year, self.meta('preset'))
            if 'canonical_realm_progression_v2' in features:
                schema_migrations.widen_checks(self.db, {
                    'realm_definitions': ('rank_index BETWEEN 0 AND 9', 'rank_index BETWEEN 0 AND 11'),
                    'breakthrough_plans': ('target BETWEEN 3 AND 4', 'target BETWEEN 3 AND 10'),
                    'trial_signals': ('perceived BETWEEN 0 AND 4', 'perceived BETWEEN 0 AND 10'),
                    'architecture_versions': ('ceiling BETWEEN 1 AND 4', 'ceiling BETWEEN 1 AND 10'),
                    'tribulation_records': ('target_realm BETWEEN 3 AND 9', 'target_realm BETWEEN 3 AND 10'),
                })
                realm_catalog.reconcile_catalog(self.db)
                tribulation_logs.install_source_link(self.db)
                self.db.execute('DROP INDEX IF EXISTS high_realm_candidates')
                self.db.execute('CREATE INDEX high_realm_candidates ON people(realm,progress,id) WHERE death IS NULL AND realm BETWEEN 2 AND 9')
            if 'source_linked_production_relief_v1' in features:
                schema_migrations.widen_checks(self.db, {
                    'granary_movements': ("kind IN ('deposit','spoilage','relief_disbursed')",
                        "kind IN ('deposit','spoilage','relief_disbursed','transfer_out','transfer_in')"),
                })
            self.db.executemany('INSERT INTO meta VALUES(?,\'1\')', ((key,) for key in features))
            self.db.execute("UPDATE meta SET value='4' WHERE key='version'")

    def pending_features(self):
        """Pending features."""
        installed = {key for key, value in self.db.execute(
            'SELECT key,value FROM meta') if value == '1'}
        return [key for key in FEATURE_SCHEMAS if key not in installed]

    def close(self):
        """Close."""
        self.db.close()

    def meta(self, key):
        """Meta.

        Parameters: key.
        """
        return self.db.execute('SELECT value FROM meta WHERE key=?', (key,)).fetchone()[0]

    @property
    def year(self): return int(self.meta('year'))

    @property
    def seed(self):
        """Persisted deterministic seed, shared by all simulation modules."""
        return int(self.meta('seed'))

    @property
    def day_tick(self):
        """Day tick."""
        row = self.db.execute("SELECT value FROM meta WHERE key='day_tick'").fetchone()
        return int(row[0]) if row else self.year * scheduler.DAYS_PER_YEAR

    def initialize(self, population=10_000, seed=42, preset='mortals', root_frequency=3):
        """Initialize.

        Parameters: population, seed, preset, root_frequency.
        """
        if population < 1:
            raise ValueError('Population must be positive.')
        if preset not in ('dawn', 'mortals', 'cultivation'):
            raise ValueError('Unknown preset.')
        if not 0 <= root_frequency <= 100:
            raise ValueError('Root frequency must be from 0 through 100 percent.')
        rng = random.Random(seed)

        def rows():
            """Rows."""
            for i in range(1, population + 1):
                age = rng.randrange(1, 71)
                sex = rng.randrange(2)
                root = rng.randrange(1, 6) if rng.random() < root_frequency / 100 else 0
                if root and rng.random() < .015:
                    root = rng.randrange(6, len(ROOTS))
                realm = 1 if preset == 'cultivation' and root and age >= 16 and rng.random() < .35 else 0
                yield (i, rng.choice(SURNAMES) + ' ' + rng.choice(GIVEN), sex, -age, None, rng.randrange(72, 101) + realm * 35, None, None, root, rng.randrange(101), rng.randrange(101), rng.randrange(101), rng.randrange(101), rng.randrange(101), int(rng.random() < .0001), int(rng.random() < .001), realm, 0)
        self.db.executescript(SCHEMA)
        with self.db:
            self.db.executemany('INSERT INTO meta VALUES(?,?)', [('year', '0'), ('day_tick', '0'), ('seed', str(
                seed)), ('preset', preset), ('root_frequency', str(root_frequency)), ('version', '1')])
            self.db.executemany('INSERT INTO people VALUES(' + ','.join('?' * 18) + ')', rows())
            self.db.execute("INSERT INTO events(year,kind,detail) VALUES(0,'world_created',?)",
                            (f'{population} founders; earlier ancestry unknown',))
            self.snapshot(0, 0, 0, 0)
        self.migrate()

    @staticmethod
    def _natural_death(db, event):
        """Natural death.

        Parameters: db, event.
        """
        person_id = int(event.payload.get('person_id') or event.subject_id or 0)
        if person_id < 1:
            raise ValueError('Natural-death event has no valid person id.')
        person = db.execute('SELECT birth,lifespan,death FROM people WHERE id=?',
                            (person_id,)).fetchone()
        if person is None or person[2] is not None:
            return
        deadline_year = int(person[0]) + int(person[1])
        deadline_tick = deadline_year * scheduler.DAYS_PER_YEAR
        if deadline_tick > event.due_tick:
            scheduler.schedule(
                db, due_tick=deadline_tick, kind='natural_death', subject_type='person', subject_id=person_id,
                payload={'person_id': person_id, 'lifespan_deadline': deadline_tick},
                dedupe_key=f'natural-death:{person_id}:{deadline_tick}', created_tick=event.due_tick,
            )
            return
        if db.execute('UPDATE people SET death=? WHERE id=? AND death IS NULL', (deadline_year, person_id)).rowcount:
            db.execute("INSERT INTO events(year,kind,person,detail) VALUES(?,'death',?,'natural lifespan')",
                       (deadline_year, person_id))
            dependencies.publish(db, 'person', person_id, event.due_tick, 'worker died')

    def scheduler_stats(self):
        """Scheduler stats."""
        counts = scheduler.summary(self.db)
        print(f'World clock: year {self.year:,} | absolute day tick {self.day_tick:,}')
        print('Scheduled events: ' + ', '.join(f'{key} {value:,}' for key, value in counts.items()))
        for event in scheduler.pending(self.db, limit=10):
            print(f'  #{event.id} tick {event.due_tick:,} phase {event.phase} {event.kind} {event.subject_type or "-"}#{event.subject_id or "-"}')

    def snapshot(self, year, births, deaths, breakthroughs):
        """Snapshot.

        Parameters: year, births, deaths, breakthroughs.
        """
        population, cultivators = self.db.execute(
            'SELECT count(*),coalesce(sum(realm>0),0) FROM people WHERE death IS NULL').fetchone()
        self.db.execute('INSERT INTO yearly VALUES(?,?,?,?,?,?)',
                        (year, population, births, deaths, breakthroughs, cultivators))

    def advance_days(self, days):
        """Advance days.

        Parameters: days.
        """
        if type(days) is not int or days < 1:
            raise ValueError('Advance at least one world day.')
        current = self.day_tick
        boundary = scheduler.year_tick(self.year + 1)
        remaining = boundary - current - 1
        if days > remaining:
            raise ValueError(
                f'Use 1-{remaining} days; advance to the annual boundary with advance 1.')
        target = current + days
        with self.db:
            self.db.execute('BEGIN IMMEDIATE')
            if self.day_tick != current:
                raise ValueError('Another process advanced this world. Retry from the current day.')
            handlers = {'natural_death': self._natural_death, **DOMAINS.events}
            processed, failed = scheduler.drain(self.db, through_tick=target, handlers=handlers)
            tasks.reconcile(self.db, target)
            extra, errors = scheduler.drain(self.db, through_tick=target, handlers=handlers)
            processed += extra
            failed += errors
            scheduler.record_run(self.db, current, target, processed, failed)
            self.db.execute("UPDATE meta SET value=? WHERE key='day_tick'", (str(target),))
        print(f'Advanced {days:,} days to tick {target:,} in year {self.year:,} | '
              f'{processed:,} events processed | {failed:,} failed')

    def step(self, meter=None):
        """Step.

        Parameters: meter.
        """
        if not self.db.in_transaction and rules.get(self.db, 'decision-broker') == 2:
            advisor_queue.process(self.db, decision_broker.provider(), limit=1)
        y = self.year + 1
        # Integer pseudo-random hashes are stable by entity, seed, and year.
        salt = (int(self.meta('seed')) % 1000003 + y * 7919) % 1000003
        with self.db:
            self.db.execute('BEGIN IMMEDIATE')
            if self.year != y - 1:
                raise ValueError(
                    'Another process advanced this world. Retry from the current year.')
            # Close elapsed scheduled work before any immutable annual capacity
            # snapshot. Annual planners must create work at this boundary,
            # never inside the interval whose labor is about to be settled.
            current_tick = self.day_tick
            through_tick = scheduler.year_tick(y)
            handlers = {'natural_death': self._natural_death, **DOMAINS.events}
            processed, failed = scheduler.drain(
                self.db, through_tick=through_tick, handlers=handlers)
            self.db.execute("UPDATE meta SET value=? WHERE key='day_tick'", (str(through_tick),))
            tasks.reconcile(self.db, through_tick)
            extra_processed, extra_failed = scheduler.drain(
                self.db, through_tick=through_tick, handlers=handlers)
            scheduler.record_run(self.db, current_tick, through_tick,
                                 processed + extra_processed, failed + extra_failed)
            from mandate_sim.economy import labor_capacity
            labor_capacity.capture(self.db, y)
            dead = self.db.execute(
                "SELECT count(*) FROM events WHERE year=? AND kind='death' AND detail='natural lifespan'", (y,)).fetchone()[0]
            news.receive(self.db, y)
            retreats.file_notices(self.db, y)
            beliefs.delivered(self.db, y)
            beliefs.share(self, y)
            governance.elect(self.db, y, int(self.meta('seed')))
            benchmark.mark(meter, 'civic seats and news')
            civil_protection.service(self.db, y)
            dryland_farming.prepare(self.db, y)
            climate.step(self, y)
            astronomy.step(self, y)
            geomancy.step(self, y)
            geomantic_planning.step(self, y)
            imprints.erode(self.db, y)
            housing.sustain(self.db, y)
            housing.complete(self.db, y)
            roads.step(self, y)
            watersheds.step(self.db, y)
            ferries.step(self.db, y)
            river_trade.maintain(self.db, y)
            river_trade.arrive(self, y)
            caravans.advance(self, y)
            envoys.step(self, y)
            agriculture.step(self, y)
            restoration.step(self.db, y)
            fauna.grow(self, y)
            fauna.migrate_habitats(self, y)
            fauna.wander(self, y)
            husbandry.step(self, y)
            benchmark.mark(meter, 'weather, transport and land')
            conditions.decay(self.db, y)
            ambient.open_cycle(self.db, y)
            retreats.supply(self.db, y)
            daily_practice.allocate(self.db, y, self.meta('preset'))
            economy.prepare_harvest(self.db, y)
            workshop_procurement.settle(self.db, y)
            workshops.step(self.db, y)
            markets.step(self.db, y)
            workshop_procurement.request(self.db, y)
            formations.wear_and_maintain(self.db, y)
            grain_contracts.advance(self.db, y)
            appropriations.allocate(self.db, y)
            facility_operations.operate(self.db, y)
            clinic_operations.operate(self.db, y)
            civilization.food_cycle(self.db, y, salt)
            grain_banks.step(self.db, y)
            grain_contracts.commission(self.db, y)
            relief.step(self.db, y)
            river_trade.build(self.db, y)
            river_trade.dispatch(self.db, y)
            warehouses.step(self.db, y)
            benchmark.mark(meter, 'industry and supplies')
            dead += civilization.famine(self.db, y, salt)
            herbalism.gather(self.db, y, salt)
            herbalism.prepare(self.db, y)
            herbalism.treat(self.db, y)
            dead += health.step(self.db, y, salt)
            clinical_followups.step(self.db, y)
            spiritual_care.step(self, y)
            households.update_membership(self.db, y)
            legacies.step(self.db, y)
            guardianship.step(self.db, y)
            benchmark.mark(meter, 'health and mortality')
            foundations.begin(self, y)
            bloodlines.awaken(self.db, y)
            cultivation.train(self.db, y, self.meta('preset'))
            gift_expression.step(self.db, y, self.meta('preset'))
            artifacts.train(self.db, y, self.meta('preset'))
            alchemy.distribute(self.db, y, self.meta('preset'))
            bloodlines.train(self.db, y, self.meta('preset'))
            formations.train(self.db, y, self.meta('preset'))
            visitors.apply_gifts(self.db, y, self.meta('preset'))
            rituals.cultivate(self.db, y, self.meta('preset'))
            meridians.step(self, y)
            spirit_senses.step(self, y)
            cultivation_disciplines.step(self, y)
            spirit_wells.step(self, y)
            foundations.apply_output(self.db)
            breaks = tribulations.step(self, y)
            foundations.after_trials(self, y)
            bloodlines.deepen(self.db, y)
            paths.step(self, y)
            benchmark.mark(meter, 'cultivation advancement')
            household_transitions.step(self.db, y)
            households.form_partnerships(self.db, y, salt)
            households.pair_parents(self.db, y, salt)
            last = self.db.execute('SELECT coalesce(max(id),0) FROM people').fetchone()[0]
            # Inherited aptitude and root, with bounded variation and a rare mutation.
            births = self.db.execute('''INSERT INTO people(name,sex,birth,death,lifespan,mother,father,root,aptitude,strength,comprehension,ambition,loyalty,bone,physique,realm,progress,home)
            SELECT substr(m.name,1,instr(m.name,' ')-1)||' Child-'||p.mother||'-'||?, ((p.mother*31+p.father*17+?)%2),?,NULL,
            72+((p.mother*37+p.father*19+?)%29),m.id,f.id,
            CASE WHEN ((p.mother*101+p.father*59+?)%1000)<8 THEN 1+((p.mother+?)%9) WHEN ((p.mother*73+?)%2)=0 THEN m.root ELSE f.root END,
            max(0,min(100,(m.aptitude+f.aptitude)/2+((p.mother*53+p.father*29+?)%31)-15)),
            (m.strength+f.strength)/2,(m.comprehension+f.comprehension)/2,
            ((p.mother*61+p.father*17+?)%101),((p.mother*41+p.father*23+?)%101),
            CASE WHEN ((p.mother*137+p.father*97+?)%10000)<1 OR ((m.bone+f.bone)>0 AND (p.mother+?)%4=0) THEN 1 ELSE 0 END,
            CASE WHEN ((p.mother*113+p.father*43+?)%1000)<1 OR ((m.physique+f.physique)>0 AND (p.father+?)%4=0) THEN 1 ELSE 0 END,0,0,m.home
            FROM parents p JOIN people m ON m.id=p.mother JOIN people f ON f.id=p.father ORDER BY p.mother''', (y, salt, y, salt, salt, salt, salt, salt, salt, salt, salt, salt, salt, salt)).rowcount
            self.db.execute(
                "INSERT INTO events(year,kind,person,detail) SELECT ?,'birth',id,'recorded parents' FROM people WHERE id>?", (y, last))
            scheduler.schedule_natural_deaths(
                self.db,
                ((person_id, due_year) for person_id, due_year in self.db.execute(
                    'SELECT id,birth+lifespan FROM people WHERE id>? ORDER BY id', (last,)
                )),
                through_tick,
            )
            households.register_births(self.db, last, y)
            bloodlines.inherit(self, y, last)
            households.migrate(self.db, y, salt)
            civilization.migrate_residents(self.db, y, salt)
            frontier.step(self, y)
            fields.register(self.db, y)
            mobility.settle(self.db, y)
            evacuation.step(self.db, y)
            resettlement.step(self.db, y)
            relocation.step(self.db, y)
            watersheds.install(self)
            benchmark.mark(meter, 'births and migration')
            governance.relations(self.db, y)
            household_markets.use(self.db, y)
            education.progress(self.db, y)
            schools.step(self, y)
            school_tutoring.plan(self.db, y)
            benchmark.mark(meter, 'schools')
            education.recruit(self.db, y, salt)
            training_grants.step(self.db, y)
            benchmark.mark(meter, 'apprenticeship matching')
            # Household proprietors must claim elapsed-year production time
            # before ordinary payroll closes, so their separately compensated
            # business labor cannot also receive a full household wage.
            household_trades.maintain(self.db, y)
            household_trades.produce(self.db, y)
            project_labor.pay(self.db, y)
            economy.wages_and_tax(self.db, y)
            aspirations.step(self, y)
            intentions.step(self.db, y)
            libraries.step(self.db, y)
            mentorship.step(self, y)
            gift_guidance.step(self.db, y)
            sect_instruction.step(self.db, y)
            benchmark.mark(meter, 'household wages and taxes')
            sect_vaults.step(self.db, y)
            cultivation.step(self, y, last)
            spiritual_laws.step(self, y)
            personal_styles.step(self, y)
            frontier_realms.step(self, y)
            sect_research.step(self, y)
            technique_forms.register(self, y)
            technique_forms.reviews(self, y)
            artifacts.settle_ownership(self.db, y)
            artifacts.commission(self, y)
            alchemy.brew(self, y)
            ruins.locate(self, y)
            expeditions.step(self, y)
            pilgrimages.step(self, y)
            sects.step(self, y)
            rivalries.step(self, y)
            sect_finance.step(self.db, y)
            sect_councils.step(self, y)
            clans.step(self.db, y)
            dynasties.step(self.db, y)
            clan_education.step(self, y)
            formations.commission(self.db, y)
            formation_work.plan(self.db, y)
            talismans.write(self, y)
            visitors.step(self, y)
            reconstruction.step(self.db, y)
            housing.commission(self.db, y)
            tenancies.step(self.db, y)
            crop_mutuals.step(self.db, y)
            projects.step(self.db, y)
            civic_maintenance_work.plan(self.db, y)
            ordinary_goods.step(self.db, y)
            household_repairs.plan(self.db, y)
            household_wills.plan(self.db, y)
            hazard_planning.step(self.db, y)
            civil_protection.build(self.db, y)
            finance.step(self.db, y)
            festivals.step(self, y)
            creative_works.compose(self.db, y)
            federations.step(self.db, y)
            league_accords.step(self, y)
            blocs.step(self, y)
            guilds.step(self.db, y)
            workshop_sponsorship.step(self.db, y)
            guild_tools.stock(self.db, y)
            workshop_upgrades.step(self.db, y)
            household_trades.step(self.db, y)
            household_civic_orders.step(self.db, y)
            household_markets.step(self.db, y)
            heirlooms.step(self.db, y)
            trade_fairs.step(self.db, y)
            auctions.step(self, y)
            puppets.step(self, y)
            spiritual_arts.step(self, y)
            everyday_rituals.step(self, y)
            karma.step(self, y)
            beast_bonds.step(self, y)
            trade_standards.step(self, y)
            tribulation_byproducts.step(self, y)
            secret_domains.step(self, y)
            oral_history.step(self, y)
            unorthodox_arts.step(self, y)
            spatial_logistics.step(self, y)
            scripture_translation.step(self, y)
            long_seclusion.step(self, y)
            ancestral_legacies.step(self, y)
            spirit_agriculture.step(self, y)
            residual_wills.step(self, y)
            sect_alliances.step(self, y)
            guild_charters.step(self, y)
            alchemy_lineages.step(self, y)
            talisman_schools.step(self, y)
            formation_blueprints.step(self, y)
            artifact_lineages.step(self, y)
            medicine_research.step(self, y)
            divination_records.step(self, y)
            martial_curricula.step(self, y)
            rare_phenomena.step(self, y)
            merchant_caravans.step(self, y)
            special_gifts.step(self, y)
            public_works.step(self, y)
            academies.step(self, y)
            dao_debates.step(self, y)
            depletion_recovery.step(self, y)
            festivals_calendar.step(self, y)
            family_chronicles.step(self, y)
            law_codices.step(self, y)
            courier_guilds.step(self, y)
            sect_scriptoria.step(self, y)
            climate_anomalies.step(self, y)
            guild_markets.step(self, y)
            meridian_diagrams.step(self, y)
            irrigation_networks.step(self, y)
            dialect_shifts.step(self, y)
            vessel_refining.step(self, y)
            salt_and_iron.step(self, y)
            charity_halls.step(self, y)
            dao_texts.step(self, y)
            river_barges.step(self, y)
            seasonal_fairs.step(self, y)
            sect_relics.step(self, y)
            tea_houses.step(self, y)
            mineral_veins.step(self, y)
            meditation_halls.step(self, y)
            paper_mills.step(self, y)
            boundary_markers.step(self, y)
            sect_infirmaries.step(self, y)
            herb_gardens.step(self, y)
            watch_garrisons.step(self, y)
            body_tempering.step(self, y)
            timber_yards.step(self, y)
            river_floods.step(self, y)
            dao_pavilions.step(self, y)
            kiln_works.step(self, y)
            tribunal_records.step(self, y)
            granary_ledgers.step(self, y)
            toll_bridges.step(self, y)
            artisan_apprentices.step(self, y)
            civic_censuses.step(self, y)
            archive_catalogs.step(self, y)
            local_legends.step(self, y)
            lineage_rites.step(self, y)
            craft_songs.step(self, y)
            land_surveys.step(self, y)
            spirit_springs.step(self, y)
            midwife_records.step(self, y)
            elder_councils.step(self, y)
            orphan_wards.step(self, y)
            pill_furnaces.step(self, y)
            sword_graves.step(self, y)
            beast_pens.step(self, y)
            incense_shrines.step(self, y)
            jade_slips.step(self, y)
            dye_works.step(self, y)
            silk_looms.step(self, y)
            quarry_sites.step(self, y)
            fish_ponds.step(self, y)
            ice_houses.step(self, y)
            signal_beacons.step(self, y)
            post_houses.step(self, y)
            night_watches.step(self, y)
            water_courts.step(self, y)
            drought_logs.step(self, y)
            chess_circles.step(self, y)
            lantern_guilds.step(self, y)
            book_clubs.step(self, y)
            earthquake_records.step(self, y)
            star_showers.step(self, y)
            graveyard_registers.step(self, y)
            forest_fires.step(self, y)
            shrine_fairs.step(self, y)
            kin_migrations.step(self, y)
            technique_compiler.step(self, y)
            causality_log.step(self, y)
            integrity_ledger.step(self, y)
            breakthrough_pipeline.step(self, y)
            cognitive_state.step(self, y)
            recipe_science.step(self, y)
            formation_engineering.step(self, y)
            seclusion_scheduler.step(self, y)
            opportunity_convergence.step(self, y)
            forecast_calibration.step(self, y)
            material_provenance.step(self, y)
            household_ledgers.step(self, y)
            quality_metrics.step(self, y)
            archive_bundles.step(self, y)
            crafting_engine.step(self, y)
            genealogy_graph.step(self, y)
            artifact_lifecycle.step(self, y)
            ecology_dynamics.step(self, y)
            archaeology_layers.step(self, y)
            schema_contract.step(self, y)
            genetics_expression.step(self, y)
            anatomy_blueprints.step(self, y)
            org_governance.step(self, y)
            diplomacy_ledger.step(self, y)
            spatial_freight.step(self,y)
            freight_network.step_arrivals(self, y)
            market_clearing.step(self, y)
            technique_invention.step(self, y)
            domain_equilibrium.step(self, y)
            era_dynamics.step(self, y)
            education_outcomes.step(self, y)
            specialization_index.step(self, y)
            research_quality.step(self, y)
            failure_propagation.step(self, y)
            encounter_resolution.step(self, y)
            decision_engine.step(self, y)
            llm_replay.step(self, y)
            construct_engineering.step(self, y)
            identity_continuity.step(self, y)
            pocket_domain_ops.step(self, y)
            collective_insight.step(self, y)
            cultural_crafts.step(self, y)
            standards_compliance.step(self, y)
            karma_recognition.step(self, y)
            realm_discoveries.step(self, y)
            composite_arts.step(self, y)
            spiritual_residues.step(self, y)
            ordinary_objects.step(self, y)
            profession_contracts.step(self, y)
            talisman_engineering.step(self, y)
            custody_vaults.step(self, y)
            energy_resonance.step(self, y)
            gift_curses.step(self, y)
            institutional_traditions.step(self, y)
            economic_edge_cases.step(self, y)
            territorial_charters.step(self, y)
            climate_regimes.step(self, y)
            combat_schools.step(self, y)
            tech_adoption.step(self, y)
            site_restoration.step(self, y)
            spirit_terraces.step(self, y)
            husbandry_contracts.step(self, y)
            clinical_triage.step(self, y)
            scripture_editions.step(self, y)
            instrument_registry.step(self, y)
            artifact_refinement.step(self, y)
            recipe_lineages.step(self, y)
            soul_lineage.step(self, y)
            freight_network.step_dispatch(self, y)
            relay_logistics.step(self, y)
            succession_engine.step(self, y)
            rumor_provenance.step(self, y)
            auction_clearing.step(self, y)
            sect_contributions.step(self, y)
            expedition_parties.step(self, y)
            dao_synthesis.step(self, y)
            labor_contracts.step(self, y)
            ruin_decay.step(self, y)
            treaty_enforcement.step(self, y)
            vessel_custody.step(self, y)
            institution_charters.step(self, y)
            service_bookings.step(self, y)
            technique_lineage_dag.step(self, y)
            asset_leases.step(self, y)
            personal_commitments.step(self, y)
            law_enforcement.step(self, y)
            pollution_transport.step(self, y)
            pollution_recovery.step(self, y)
            loan_ledger.step(self, y)
            anatomy_strain.step(self, y)
            bloodline_awakening.step(self, y)
            guild_escrow.step(self, y)
            relationship_ties.step(self, y)
            inner_world_states.step(self, y)
            containment_custody.step(self, y)
            institutional_dissolution.step(self, y)
            currency_reform.step(self, y)
            loan_ledger.settle_deceased_loans(self.db, y)
            legacy_wills.step(self, y)
            # Refund escrow and settle outstanding municipal loans before
            # distributing discretionary estate balances. Wills may only
            # allocate cash remaining after recorded creditor obligations.
            estate_settlement.step(self, y)
            site_knowledge.step(self, y)
            research_teams.step(self, y)
            scripture_transmission.step(self, y)
            guild_licensing.step(self, y)
            religion_doctrines.step(self, y)
            episodic_memory.step(self, y)
            production_networks.step(self, y)
            realm_catalog.step(self, y)
            formation_arrays.step(self, y)
            artifact_maintenance.step(self, y)
            standard_certifications.step(self, y)
            household_care.step(self, y)
            climate_seasons.step(self, y)
            talisman_stocks.step(self, y)
            diplomatic_envoys.step(self, y)
            alchemy_batches.step(self, y)
            ruin_strata.step(self, y)
            public_budgets.step(self, y)
            tribulation_logs.step(self, y)
            ascension_gates.step(self, y)
            insurance_pools.step(self, y)
            market_tariffs.step(self, y)
            sect_examinations.step(self, y)
            migration_waves.step(self, y)
            pill_consumption.step(self, y)
            harvest_ledgers.step(self, y)
            beast_lineages.step(self, y)
            archive_redactions.step(self, y)
            workshop_queues.step(self, y)
            llm_budget_ledger.step(self, y)
            sect_tributes.step(self, y)
            guild_monopolies.step(self, y)
            meditation_retreats.step(self, y)
            trade_routes.step(self, y)
            lineage_memorials.step(self, y)
            guild_charters_tax.step(self, y)
            karma_oaths.step(self, y)
            construct_worklogs.step(self, y)
            festival_attendance.step(self, y)
            herb_foraging.step(self, y)
            courier_dispatches.step(self, y)
            dao_debates_log.step(self, y)
            granary_reserves.step(self, y)
            apprentice_mentors.step(self, y)
            mineral_quarries.step(self, y)
            academy_enrollments.step(self, y)
            water_wells.step(self, y)
            sect_scriptorium_copies.step(self, y)
            caravan_escorts.step(self, y)
            clinic_patients.step(self, y)
            bridge_tolls.step(self, y)
            sect_alarms.step(self, y)
            dye_textiles.step(self, y)
            cuisine_batches.step(self, y)
            divination_accuracy.step(self, y)
            translation_drift.step(self, y)
            tribunal_rulings.step(self, y)
            music_troupes.step(self, y)
            formation_calibration.step(self, y)
            guild_auctions.step(self, y)
            ruin_expeditions.step(self, y)
            boundary_surveys.step(self, y)
            talisman_tests.step(self, y)
            alchemy_trials.step(self, y)
            ferry_crossings.step(self, y)
            orphan_placements.step(self, y)
            beacon_signals.step(self, y)
            canal_dredging.step(self, y)
            artifact_appraisals.step(self, y)
            night_patrols.step(self, y)
            timber_felling.step(self, y)
            census_audits.step(self, y)
            salt_works.step(self, y)
            sect_relic_audits.step(self, y)
            paper_batches.step(self, y)
            guild_elections.step(self, y)
            river_gauges.step(self, y)
            sect_archive_audits.step(self, y)
            granary_inspections.step(self, y)
            charter_reviews.step(self, y)
            spring_audits.step(self, y)
            dye_harvests.step(self, y)
            courier_stations.step(self, y)
            herb_drying.step(self, y)
            tax_remittances.step(self, y)
            levee_repairs.step(self, y)
            scholar_debates.step(self, y)
            sect_tomb_watches.step(self, y)
            iron_smelting.step(self, y)
            almanac_editions.step(self, y)
            granary_transfers.step(self, y)
            pill_audits.step(self, y)
            warehouse_audits.step(self, y)
            drought_rationing.step(self, y)
            apprentice_exams.step(self, y)
            sect_scripture_exams.step(self, y)
            guild_fines.step(self, y)
            clinic_supplies.step(self, y)
            quarry_audits.step(self, y)
            sect_alchemy_orders.step(self, y)
            toll_audits.step(self, y)
            school_audits.step(self, y)
            well_repairs.step(self, y)
            fire_watches.step(self, y)
            guild_audits.step(self, y)
            sect_ward_patrols.step(self, y)
            relief_audits.step(self, y)
            rumor_audits.step(self, y)
            sect_tribulation_preps.step(self, y)
            climate_audits.step(self, y)
            caravan_audits.step(self, y)
            karma_audits.step(self, y)
            site_audits.step(self, y)
            charity_audits.step(self, y)
            mint_audits.step(self, y)
            treaty_audits.step(self, y)
            sect_disciple_audits.step(self, y)
            bridge_audits.step(self, y)
            lineage_audits.step(self, y)
            foundation_audits.step(self, y)
            market_audits.step(self, y)
            meridian_audits.step(self, y)
            soil_audits.step(self, y)
            prison_audits.step(self, y)
            workshop_audits.step(self, y)
            sparring_audits.step(self, y)
            beast_health_audits.step(self, y)
            academy_audits.step(self, y)
            dock_audits.step(self, y)
            technique_audits.step(self, y)
            storage_audits.step(self, y)
            pollution_audits.step(self, y)
            insurance_audits.step(self, y)
            inner_world_audits.step(self, y)
            archive_audits.step(self, y)
            bloodline_audits.step(self, y)
            credit_audits.step(self, y)
            mine_audits.step(self, y)
            clinic_audits.step(self, y)
            formation_audits.step(self, y)
            freight_audits.step(self, y)
            law_audits.step(self, y)
            tariff_audits.step(self, y)
            alchemy_audits.step(self, y)
            ruin_audits.step(self, y)
            patrol_audits.step(self, y)
            sect_talisman_audits.step(self, y)
            diplomacy_audits.step(self, y)
            artifact_audits.step(self, y)
            timber_audits.step(self, y)
            granary_supply_audits.step(self, y)
            succession_audits.step(self, y)
            sect_doctrine_audits.step(self, y)
            household_audits.step(self, y)
            waterway_audits.step(self, y)
            sect_seclusion_audits.step(self, y)
            guild_charter_audits.step(self, y)
            spring_vein_audits.step(self, y)
            relief_fund_audits.step(self, y)
            school_funding_audits.step(self, y)
            workshop_safety_audits.step(self, y)
            sect_scripture_vault_audits.step(self, y)
            river_bank_audits.step(self, y)
            courier_audits.step(self, y)
            mint_reserve_audits.step(self, y)
            cadastral_audits.step(self, y)
            sect_herbal_garden_audits.step(self, y)
            festival_audits.step(self, y)
            auction_audits.step(self, y)
            climate_station_audits.step(self, y)
            sect_pill_vault_audits.step(self, y)
            orphanage_audits.step(self, y)
            salt_reserve_audits.step(self, y)
            sect_tomb_audits.step(self, y)
            boundary_post_audits.step(self, y)
            working_capital.step(self.db, y)
            pensions.step(self.db, y)
            mobility.post(self.db, y)
            rituals.step(self, y)
            philosophies.step(self, y)
            dao.step(self, y)
            inner_worlds.step(self.db, y, self.meta('preset'))
            tournaments.step(self, y)
            encounters.step(self, y)
            roads.commission(self.db, y)
            ferries.commission(self.db, y)
            benchmark.mark(meter, 'institutions and plans')
            society.step(self, y)
            hospitality.step(self.db, y)
            family_gatherings.step(self.db, y)
            oaths.step(self.db, y)
            community.step(self.db, y)
            petitions.step(self.db, y)
            caravans.launch(self.db, y)
            beliefs.publish_deaths(self.db, y)
            news.step(self, y)
            biographies.step(self.db, y)
            personal_names.step(self.db, y, int(self.meta('seed')))
            local_chronicles.step(self.db, y)
            archaeology.step(self.db, y)
            soul_echoes.step(self, y)
            mortal_anchors.step(self.db, y)
            continuity.step(self.db, y)
            life_chapters.step(self.db, y)
            secret_legacies.step(self, y)
            expertise.step(self.db, y)
            benchmark.mark(meter, 'social behavior and trade')
            tasks.reconcile(self.db, through_tick)
            obligations.reconcile(self.db, y)
            obligations.plan(self.db, y)
            lectures.reconcile(self.db, y)
            research.review(self.db, y)
            field_studies.conclude(self.db, y)
            replication_reports.publish(self.db, y)
            research.found_projects(self.db, y)
            craft_comparisons.step(self.db, y)
            research.found_learning_projects(self.db, y)
            research.found_craft_experiments(self.db, y)
            research.found_clinical_studies(self.db, y)
            spiritual_care.study(self.db, y)
            group_practice.questions(self.db, y)
            research.found_herb_ecology_studies(self.db, y)
            research.found_formation_siting_studies(self.db, y)
            research.found_forecast_research(self.db, y)
            research.found_fauna_ecology_studies(self.db, y)
            replications.plan(self.db, y)
            research_partnerships.step(self.db, y)
            colloquia.plan(self.db, y)
            production.reconcile(self.db, y)
            standards.step(self.db, y, int(self.meta('seed')))
            services.allocate(self, y)
            production.research(self.db, y)
            production.teach(self.db, y)
            craft_lessons.plan(self.db, y)
            craft_rediscovery.plan(self.db, y)
            design_licenses.step(self.db, y)
            cosmic_cycles.step(self.db, y, int(self.meta('seed')))
            ambient.settle(self.db, y)
            fields.settle(self.db, y)
            inner_life.plan(self, y)
            continuity.plan(self.db, y)
            capability.plan(self.db, y)
            architecture_research.plan(self.db, y)
            architecture_research.plan_adoptions(self.db, y)
            foundations.plan(self, y)
            imprints.plan(self, y)
            composites.plan(self, y)
            lectures.plan(self.db, y)
            group_practice.plan(self.db, y)
            production.plan(self.db, y)
            # Annual phases can publish notifications at the current boundary.
            # Settle those before taking balance snapshots and evaluating watches.
            late_processed, late_failed = scheduler.drain(
                self.db, through_tick=through_tick, handlers=handlers)
            if late_processed or late_failed:
                scheduler.record_run(self.db, through_tick, through_tick,
                                     late_processed, late_failed)
            market_clearing.finalize_period_statistics(self.db,y)
            economy.snapshot_balances(self.db, y)
            workshops.snapshot_balances(self.db, y)
            civilization.snapshot(self.db, y)
            self.db.execute("UPDATE meta SET value=? WHERE key='year'", (str(y),))
            self.db.execute("UPDATE meta SET value=? WHERE key='day_tick'", (str(through_tick),))
            self.snapshot(y, births, dead, breaks)
            eras.step(self.db, y)
            demography.step(self.db, y)
            observer.evaluate(self.db, y)
            benchmark.mark(meter, 'records and watches')
            annals.index(self.db)
            benchmark.mark(meter, 'public history index')
        benchmark.mark(meter, 'commit')
        return births, dead, breaks

    def stats(self):
        """Stats."""
        row = self.db.execute('SELECT * FROM yearly ORDER BY year DESC LIMIT 1').fetchone()
        living,cultivators,total = self.db.execute('SELECT coalesce(sum(death IS NULL),0),coalesce(sum(death IS NULL AND realm>0),0),count(*) FROM people').fetchone()
        ascended = self.db.execute('SELECT count(*) FROM ascension_departures').fetchone()[0]
        day = self.day_tick % scheduler.DAYS_PER_YEAR + 1
        print(f'Year {row[0]:,} day {day}/{scheduler.DAYS_PER_YEAR} | Living: {living:,} | Cultivators: {cultivators:,} | Archived deceased: {total-living-ascended:,} | Ascended: {ascended:,}')
        print(f'Last year: {row[2]:,} births | {row[3]:,} deaths | {row[4]:,} breakthroughs')
        lifetime = self.db.execute(
            'SELECT sum(births),sum(deaths),sum(breakthroughs) FROM yearly').fetchone()
        print(
            f'Lifetime: {lifetime[0]:,} births | {lifetime[1]:,} deaths | {lifetime[2]:,} breakthroughs')
        social = self.db.execute(
            'SELECT coalesce(sum(decisions),0),coalesce(sum(agreements),0),coalesce(sum(cooperation),0),coalesce(sum(betrayals),0),coalesce(sum(reconciliations),0) FROM social_yearly').fetchone()
        print(
            f'Social lifetime: {social[0]:,} decisions | {social[1]:,} agreements | {social[2]:,} cooperative actions | {social[3]:,} betrayals | {social[4]:,} reconciliations')
        for realm, n in self.db.execute('SELECT realm,count(*) FROM people WHERE death IS NULL GROUP BY realm'):
            print(f'  {realm_catalog.realm_name(realm)}: {n:,}')
        towns, capacity, shortage = self.db.execute('''SELECT count(*),sum(capacity),
            sum(shortage>0) FROM settlements''').fetchone()
        print(
            f'Settlements: {towns:,} | carrying capacity: {capacity:,} | with food shortages: {shortage:,}')
        print(
            f'Active households: {self.db.execute("SELECT count(*) FROM households WHERE dissolved IS NULL").fetchone()[0]:,}')
        care = self.db.execute('''SELECT count(*) FROM care_placements
            WHERE guardian IS NULL AND ended IS NULL''').fetchone()[0]
        print(f'Children in public care: {care:,}')
        projects, teams, reserved, expeditions, journeys = self.db.execute('''SELECT
            (SELECT count(*) FROM research_projects WHERE state='open'),
            (SELECT count(*) FROM research_partnerships WHERE ended IS NULL),
            (SELECT count(*) FROM practice_reservations WHERE released IS NULL),
            (SELECT count(*) FROM expeditions WHERE ended IS NULL),
            (SELECT count(*) FROM study_journeys WHERE ended IS NULL)''').fetchone()
        print(f'Active systems: {projects:,} research projects | {teams:,} research teams | '
              f'{reserved:,} time commitments | {expeditions:,} expeditions | {journeys:,} study journeys')
        research_coins, unfunded_seasons = self.db.execute('''SELECT
            coalesce(sum(amount),0),sum(outcome='unfunded') FROM research_season_costs''').fetchone()
        print(f'Institution-backed research funding: {research_coins:,} coins spent | '
              f'{unfunded_seasons or 0:,} unfunded seasons')
        practiced, practice_strain = self.db.execute('''SELECT count(*),coalesce(sum(foundation_strain),0)
            FROM technique_practice_years WHERE year=?''', (self.year,)).fetchone()
        print(f'Technique practice this year: {practiced:,} cultivators recorded | '
              f'{practice_strain:,} foundation strain added')
        experiments, evidence = self.db.execute('''SELECT
            (SELECT count(*) FROM research_experiments),
            (SELECT count(*) FROM research_experiment_sources)''').fetchone()
        print(f'Craft research: {experiments:,} alchemy/talisman experiments | '
              f'{evidence:,} linked batch/use observations')
        clinical_studies, clinical_cases = self.db.execute('''SELECT
            (SELECT count(*) FROM clinical_studies),
            (SELECT count(*) FROM clinical_study_cases)''').fetchone()
        print(f'Clinical research: {clinical_studies:,} descriptive studies | '
              f'{clinical_cases:,} treated case outcomes')
        ecology_studies, ecology_observations = self.db.execute('''SELECT
            (SELECT count(*) FROM herb_ecology_studies),
            (SELECT count(*) FROM herb_ecology_observations)''').fetchone()
        print(f'Herb ecology research: {ecology_studies:,} observational studies | '
              f'{ecology_observations:,} annual field records')
        siting_studies, siting_observations = self.db.execute('''SELECT
            (SELECT count(*) FROM formation_research_studies),
            (SELECT count(*) FROM formation_study_observations)''').fetchone()
        print(f'Geomancy research: {siting_studies:,} site-fit studies | '
              f'{siting_observations:,} formation operation records')
        forecast_studies, forecast_observations = self.db.execute('''SELECT
            (SELECT count(*) FROM forecast_research_studies),
            (SELECT count(*) FROM forecast_study_observations)''').fetchone()
        print(f'Forecast calibration research: {forecast_studies:,} studies | '
              f'{forecast_observations:,} resolved forecast comparisons')
        fauna_studies, fauna_observations = self.db.execute('''SELECT
            (SELECT count(*) FROM fauna_ecology_studies),
            (SELECT count(*) FROM fauna_ecology_observations)''').fetchone()
        print(f'Spirit-beast ecology research: {fauna_studies:,} studies | '
              f'{fauna_observations:,} annual observations')
        wild_beasts, beast_material_stock = self.db.execute('''SELECT
            (SELECT coalesce(sum(population),0) FROM spirit_habitats),
            (SELECT coalesce(sum(stock),0) FROM beast_materials)''').fetchone()
        print(f'Wild spirit-beast habitats: {wild_beasts:,} recorded population | '
              f'{beast_material_stock:,} shed-material units in stock')
        habitat_migrations, relocated_beasts = self.db.execute('''SELECT count(*),coalesce(sum(units),0)
            FROM habitat_migrations WHERE year=?''', (self.year,)).fetchone()
        print(f'Wildlife transfers this year: {habitat_migrations:,} routes | '
              f'{relocated_beasts:,} animals moved between adjacent habitats')
        species_interactions = self.db.execute('''SELECT count(*),coalesce(sum(pressure),0)
            FROM habitat_interactions WHERE year=?''', (self.year,)).fetchone()
        living_treasures, artifact_records = self.db.execute('''SELECT
            (SELECT count(*) FROM artifact_growth WHERE stage=3),
            (SELECT count(*) FROM artifact_growth_history)''').fetchone()
        print(f'Wildlife interactions this year: {species_interactions[0]:,} records | '
              f'{species_interactions[1]:,} combined pressure | '
              f'{living_treasures:,} living treasures across {artifact_records:,} artifact cultivation records')
        beast_stages, beast_advances = self.db.execute('''SELECT
            (SELECT count(*) FROM spirit_beast_training g JOIN spirit_beasts b ON b.id=g.beast
                WHERE g.stage>0 AND b.passed IS NULL),
            (SELECT count(*) FROM beast_training_years WHERE stage_after>stage_before)''').fetchone()
        print(f'Awakened beast cultivation: {beast_stages:,} beasts past awakening | '
              f'{beast_advances:,} lifetime stage advances')
        compile_ready, compile_rejected = self.db.execute('''SELECT
            (SELECT count(*) FROM process_compile_checks c WHERE c.year=? AND c.status='ready'),
            (SELECT count(*) FROM process_compile_checks c WHERE c.year=? AND c.status='rejected')''',
                                                          (self.year, self.year)).fetchone()
        print(f'Craft designs compiled this year: {compile_ready:,} ready | '
              f'{compile_rejected:,} rejected')
        held_tools = self.db.execute('''SELECT coalesce(sum(units),0) FROM process_equipment_holds
            WHERE released_year IS NULL''').fetchone()[0]
        print(
            f'Public production equipment: {held_tools:,} reusable tool units held by active orders')
        access_history = self.db.execute('''SELECT (SELECT count(*) FROM lecture_access_evidence)+
            (SELECT count(*) FROM archive_access_evidence)+
            (SELECT count(*) FROM sect_vault_access_evidence)+
            (SELECT count(*) FROM discipleship_access_evidence)''').fetchone()[0]
        print(f'Learning access history: {access_history:,} dated admissions and reads')
        tonic_left, tonic_lost = self.db.execute('''SELECT
            (SELECT coalesce(sum(remaining),0) FROM alchemy_batches),
            (SELECT coalesce(sum(quantity),0) FROM alchemy_batch_losses)''').fetchone()
        talismans_left, talismans_lost = self.db.execute('''SELECT
            (SELECT coalesce(sum(remaining),0) FROM talisman_batches),
            (SELECT coalesce(sum(quantity),0) FROM talisman_batch_losses)''').fetchone()
        print(f'Crafted stock: {tonic_left:,} tonics ({tonic_lost:,} expired) | '
              f'{talismans_left:,} talismans ({talismans_lost:,} expired)')
        held_residue, held_records = self.db.execute('''SELECT coalesce(sum(CASE WHEN released IS NULL
            THEN remaining ELSE 0 END),0),
            sum(released IS NULL) FROM trial_residue_custody''').fetchone()
        print(
            f'Institution-held trial residue: {held_residue:,} units across {held_records or 0} active holdings')
        ruins, sites, notices, couriers, all_couriers = self.db.execute('''SELECT
            (SELECT count(*) FROM ruins WHERE exhausted IS NULL),
            (SELECT count(*) FROM spirit_sites s WHERE s.cooldown_until<=?
                AND NOT EXISTS(SELECT 1 FROM expeditions e WHERE e.site=s.id AND e.ended IS NULL)),
            (SELECT count(*) FROM news_notices WHERE subject='discovery' AND expires>=?),
            (SELECT count(*) FROM news_couriers c JOIN news_notices n ON n.id=c.notice
                WHERE n.subject='discovery' AND c.arrived IS NULL),
            (SELECT count(*) FROM news_couriers WHERE arrived IS NULL)''',
                                                                        (self.year, self.year)).fetchone()
        print(f'Exploration leads: {ruins:,} unexhausted ruins | {sites:,} available spirit sites | '
              f'{notices:,} active notices | '
              f'{couriers:,} discovery couriers in transit | {all_couriers:,} total public-news couriers in transit')
        lost_notices = self.db.execute('''SELECT count(*) FROM news_notices
            WHERE subject='lost knowledge' AND expires>=?''', (self.year,)).fetchone()[0]
        print(f'Lost-knowledge leads: {lost_notices:,} local recovery notices')
        infrastructure_notices = self.db.execute('''SELECT count(*) FROM news_notices n JOIN events e ON e.id=n.event
            WHERE e.kind IN ('formation_failed','civil_defense_failed') AND n.expires>=?''',
                                                 (self.year,)).fetchone()[0]
        print(f'Local infrastructure-loss notices: {infrastructure_notices:,} active reports')

    def person(self, pid):
        """Person.

        Parameters: pid.
        """
        cur = self.db.execute('SELECT * FROM people WHERE id=?', (pid,))
        r = cur.fetchone()
        if not r:
            print('No such person.')
            return
        departure = self.db.execute('SELECT departed_year FROM ascension_departures WHERE person=?', (pid,)).fetchone()
        for col, v in zip(cur.description, r):
            if col[0] == 'death' and departure:
                print(f'{"status":15} ascended in year {departure[0]}')
                continue
            if col[0] == 'realm':
                v = realm_catalog.realm_name(v)
            elif col[0] == 'root':
                v = ROOTS[v]
            elif col[0] == 'sex':
                v = ('female', 'male')[v]
            elif col[0] == 'home' and v is not None:
                v = f'#{v} ' + \
                    self.db.execute('SELECT name FROM settlements WHERE id=?', (v,)).fetchone()[0]
            print(f'{col[0]:15} {v if v is not None else "unknown / none"}')
        age = (r[4] if r[4] is not None else self.year) - r[3]
        print('Age:', age)
        personal_names.inspect(self.db, pid)
        economy.inspect_person(self.db, pid, age)
        households.inspect_person(self.db, pid)
        health.inspect_person(self.db, pid)
        artifacts.inspect_person(self.db, pid)
        education.inspect_person(self.db, pid)
        bloodlines.inspect_person(self.db, pid)
        paths.inspect_person(self.db, pid)
        schools.inspect_person(self.db, pid)
        guardianship.inspect(self.db, pid)
        pensions.person(self.db, pid)
        philosophies.person(self.db, pid)
        cultivation.inspect_person(self.db, pid)
        expertise.inspect(self.db, pid)
        alchemy.inspect_person(self.db, pid)
        talismans.inspect_person(self.db, pid)
        workshops.inspect_operator(self.db, pid)
        reservations.inspect(self.db, pid)

    def descendants(self, pid, depth=3):
        """Descendants.

        Parameters: pid, depth.
        """
        genealogy.render(self.db, pid, 'descendants', depth)

    def ancestors(self, pid, depth=3):
        """Ancestors.

        Parameters: pid, depth.
        """
        genealogy.render(self.db, pid, 'ancestors', depth)

    def history(self, pid, limit=100, page=1):
        """History.

        Parameters: pid, limit, page.
        """
        if not 1 <= limit <= 500 or not 1 <= page <= 1000000:
            raise ValueError('History limit must be 1-500 and page 1-1000000')
        rows = self.db.execute('''SELECT
            e.id,
            e.year,
            e.kind,
            e.detail
        FROM events e WHERE e.person=? OR e.id IN
            (SELECT event FROM decisions WHERE (actor=? OR target=?) AND event IS NOT NULL)
            ORDER BY e.year DESC,e.id DESC LIMIT ? OFFSET ?''',
                               (pid, pid, pid, limit + 1, (page - 1) * limit)).fetchall()
        if not rows:
            print('No events on this history page.')
        for r in rows[:limit]:
            print(*r)
        if len(rows) > limit:
            print(f'More history on page {page+1}.')

    def event(self, eid):
        """Event.

        Parameters: eid.
        """
        item, archive = history_archive.resolve(self.db, eid)
        if item is None:
            print('No such event.')
            return
        row = tuple(item[key] for key in ('id', 'year', 'kind', 'person', 'detail'))
        print(f'Event #{row[0]} | Year {row[1]} | {row[2]} | Person #{row[3]} | {row[4]}')
        if archive is not None:
            print(f'Verified archive #{archive}')
            for cause, relation in item.get('causes', ()):
                print(f'Cause #{cause} | {relation}')
            return
        decision = self.db.execute(
            'SELECT id,actor,target,goal,action,scores,factors FROM decisions WHERE event=?', (eid,)).fetchone()
        if decision:
            print(
                f'Decision #{decision[0]}: #{decision[1]} -> #{decision[2]} | {decision[3]} | {decision[4]}')
            print('Scores:', decision[5])
            print('Factors:', decision[6])

    def search(self, term, limit=30, offset=0):
        """Search.

        Parameters: term, limit, offset.
        """
        for row in self.db.execute('SELECT id,name,birth,death,realm FROM people WHERE name LIKE ? ORDER BY id LIMIT ? OFFSET ?', (f'%{term}%', limit, offset)):
            print(
                f'#{row[0]} {row[1]} | born {row[2]} | {"alive" if row[3] is None else "died "+str(row[3])} | {realm_catalog.realm_name(row[4])}')

    def social_stats(self):
        """Social stats."""
        for r in self.db.execute('SELECT * FROM social_yearly ORDER BY year DESC LIMIT 20'):
            print(
                f'Year {r[0]}: {r[1]:,} decisions, {r[2]:,} agreements, {r[3]:,} cooperative actions, {r[4]:,} betrayals, {r[5]:,} reconciliations')

    def social_events(self, kind, limit=30):
        """Social events.

        Parameters: kind, limit.
        """
        for r in self.db.execute('SELECT id,year,person,detail FROM events WHERE kind=? ORDER BY year DESC,id DESC LIMIT ?', (kind, limit)):
            print(*r)

    def chronicle(self, args):
        """Chronicle.

        Parameters: args.
        """
        parser = argparse.ArgumentParser(prog='chronicle', add_help=False, exit_on_error=False)
        parser.add_argument('text', nargs='?', default='')
        parser.add_argument('--kind')
        parser.add_argument('--from', dest='start', type=int, default=0)
        parser.add_argument('--to', dest='end', type=int, default=self.year)
        parser.add_argument('--person', type=int)
        parser.add_argument('--page', type=int, default=1)
        filters, extra = parser.parse_known_args(args)
        if extra or filters.page < 1 or filters.start > filters.end:
            raise ValueError(
                'Use chronicle [TEXT] [--kind KIND] [--from YEAR] [--to YEAR] [--person ID] [--page N]')
        clauses = ['e.year BETWEEN ? AND ?']
        values = [filters.start, filters.end]
        if filters.kind:
            clauses.append('e.kind=?')
            values.append(filters.kind)
        if filters.text:
            clauses.append('instr(lower(e.detail),lower(?))>0')
            values.append(filters.text)
        if filters.person is not None:
            clauses.append('''(e.person=? OR e.id IN
                (SELECT event FROM decisions WHERE target=? AND event IS NOT NULL))''')
            values.extend((filters.person, filters.person))
        values.append((filters.page - 1) * 30)
        query = 'SELECT e.id,e.year,e.kind,e.person,e.detail FROM events e WHERE '
        for row in self.db.execute(query + ' AND '.join(clauses) + ' ORDER BY e.year DESC,e.id DESC LIMIT 30 OFFSET ?', values):
            print(f'#{row[0]} | year {row[1]} | {row[2]} | person {row[3] or "-"} | {row[4]}')


EXPLORATION_COMMANDS = (
    'map | settlement ID | economy SETTLEMENT_ID | health SETTLEMENT_ID | household ID\n'
    'apprenticeships [PAGE] | site-apprenticeships SETTLEMENT_ID [PAGE]\n'
    'council SETTLEMENT_ID | frontier [SETTLEMENT_ID]\n'
    'herbs SETTLEMENT_ID | alchemy [SECT_ID|all] [PAGE]\n'
    'sites [SETTLEMENT_ID] | expeditions | expedition ID\n'
    'cases [SETTLEMENT_ID] | caravans [PAGE] | caravan-journeys | caravan ID\n'
    'watch | watch metrics | watch signals [PAGE] [YEAR] | advance-until WATCH_ID MAX_YEARS\n'
    'climate SETTLEMENT_ID\n'
    'defenses SETTLEMENT_ID\n'
    'hazards SETTLEMENT_ID\n'
    'dryland SETTLEMENT_ID\n'
    'reconstruction SETTLEMENT_ID\n'
    'recoveryaid SETTLEMENT_ID\n'
    'evacuations SETTLEMENT_ID\n'
    'sect ORGANIZATION_ID | clan ORGANIZATION_ID\n'
    'bloodlines | lineage PERSON_ID MARK | paths [NAME]\n'
    'tribulation PERSON_ID\n'
    'formations SETTLEMENT_ID | talismans [SECT_ID|all] [PAGE]\n'
    'visitors | visitor ID | settings | setting KEY [VALUE]\n'
    'fauna SETTLEMENT_ID [PAGE]\n'
    'husbandry SETTLEMENT_ID [PAGE]\n'
    'symbiosis SETTLEMENT_ID [PAGE]\n'
    'beast-discipline BEAST_ID [PAGE]\n'
    'buildings SETTLEMENT_ID\n'
    'bonds PERSON_ID | news SETTLEMENT_ID [PAGE]\n'
    'water SETTLEMENT_ID | farms SETTLEMENT_ID | finance SETTLEMENT_ID | workshops SETTLEMENT_ID [PAGE]\n'
    'festivals SETTLEMENT_ID | schools SETTLEMENT_ID | care PERSON_ID\n'
    'public-care SETTLEMENT_ID [PAGE]\n'
    'appeals [SETTLEMENT_ID]\n'
    'leagues | league ID\n'
    'elections SETTLEMENT_ID\n'
    'roads SETTLEMENT_ID | guilds SETTLEMENT_ID | market SETTLEMENT_ID\n'
    'audit [full] | export [DATASET PATH [FROM_YEAR] [TO_YEAR]] | backup PATH | compare PATH\n'
    'archive-export PATH FIRST_YEAR LAST_YEAR | archive-read PATH [EVENT] | event-archives EVENT\n'
    'archive-search FIRST_YEAR LAST_YEAR [TEXT] [PAGE] | timeline FIRST_YEAR LAST_YEAR [TEXT] [PAGE]\n'
    'facility-access FACILITY [PAGE] | facility-policy FACILITY SERVICE public|residents|closed\n'
    'advisor-work [LIMIT]\n'
    'festival-packs | festival-pack PATH | festival-enable KEY 0|1\n'
    'hospitality-customs [PAGE] | hospitality-pack PATH | hospitality-enable KEY 0|1\n'
    'journeys [PERSON_ID]\n'
    'annals [TEXT] [--town ID] [--topic DOMAIN/ID] [--kind KIND] | annals-index [BATCHES]\n'
    'profile [YEARS] | welfare SETTLEMENT_ID\n'
    'rites [SETTLEMENT_ID]\n'
    'aspirations PERSON_ID\n'
    'philosophies [SETTLEMENT_ID]\n'
    'dao PERSON_ID\n'
    'eras | era ID | kinship FIRST_ID SECOND_ID [DEPTH] | household-history PERSON_ID\n'
    'ruins | ruin ID\n'
    'oaths PERSON_ID | people [NAME] [--town ID --from-age N --to-age N --realm N --root N --status alive|deceased|all --profession NAME --organization ID --technique ID --min-mastery N --busy --ill --sort id|age|realm|aptitude|mastery|name --page N]\n'
    'towns [NAME] [--terrain NAME --population N --shortage --policy NAME --league ID --page N]\n'
    'history PERSON_ID [LIMIT] [PAGE]\n'
    'emergencies [SETTLEMENT_ID]\n'
    'library SETTLEMENT_ID\n'
    'envoys [SETTLEMENT_ID] | showcases | showcase ID | partnerships PERSON_ID\n'
    'disciples PERSON_ID | life PERSON_ID | memorials [SETTLEMENT_ID] [PAGE]\n'
    'moves PERSON_ID | migration SETTLEMENT_ID\n'
    'demographics [world|town|pyramid|deaths]\n'
    'expertise PERSON_ID [PAGE] | skilled SETTLEMENT_ID [PROFESSION|all] [PAGE]\n'
    'atlas [terrain|league|pressure|water|ids] [X Y RADIUS]\n'
    'blocs SETTLEMENT_ID | rivalries [SECT_ID] | sect-council SECT_ID | accords [LEAGUE_ID]\n'
    'sect-treasury SECT_ID\n'
    'sect-vault SECT_ID\n'
    'sect-instruction SECT_ID\n'
    'sect-research SECT_ID\n'
    'home-trades SETTLEMENT_ID [HOUSEHOLD_ID] | household-goods HOUSEHOLD_ID | working-loans SETTLEMENT_ID\n'
    'trade-fairs SETTLEMENT_ID\n'
    'meridians PERSON_ID | senses PERSON_ID | regimen PERSON_ID | spirit-well SETTLEMENT_ID\n'
    'technique-form TECHNIQUE_ID\n'
    'spirit-companion PERSON_ID\n'
    'estate PERSON_ID | dynasty CLAN_ID | past-life PERSON_ID | caches [SETTLEMENT_ID]\n'
    'hall-study CLAN_ID\n'
    'river-trade SETTLEMENT_ID | grain-bank SETTLEMENT_ID | warehouse SETTLEMENT_ID | ferries SETTLEMENT_ID\n'
    'knowledge PERSON_ID [PAGE] | technique-knowledge PERSON_ID | plan ID | memories PERSON_ID OTHER_ID | techniques [PAGE] | technique ID\n'
    'technique-search [NAME] [founder=ID] [affinity=N] [state=STATE] [page=N]\n'
    'technique-history ID [PAGE]\n'
    'gift-guidance PERSON_ID\n'
    'housing SETTLEMENT_ID\n'
    'relocation HOUSEHOLD_ID\n'
    'resettlement SETTLEMENT_ID\n'
    'school-transfers PERSON_ID\n'
    'teaching-offers SETTLEMENT_ID\n'
    'training-grants GUILD_ID\n'
    'credential-reviews GUILD_ID\n'
    'guild-workshops GUILD_ID\n'
    'workshop-orders WORKSHOP_ID [PAGE]\n'
    'workshop-custody WORKSHOP_ID\n'
    'workshop-upgrades WORKSHOP_ID\n'
    'guild-tools GUILD_ID\n'
    'grain-contracts SETTLEMENT_ID\n'
    'artifacts [PAGE] | artifact ID [HISTORY_PAGE]\n'

    'queries | reservations PERSON_ID [PAGE] | research PROJECT_ID [PAGE] | research-site SETTLEMENT_ID [PAGE] | research-team PROJECT_ID [PAGE] | imprints SITE [PAGE] | residue-custody ORGANIZATION [PAGE] | support ID [PAGE] | composites ID [PAGE] | foundation ID | heart ID [PAGE] | work ID [PAGE] | scheduler | causes EVENT_ID [DEPTH] | failures [PAGE] | schedule [PAGE] | series [PAGE] | reconcile-schedule | retry-event ID | retry-failed | cancel-event ID | organizations [PAGE] | organization ID | chronicle [TEXT] [--kind KIND] '
    '[--from YEAR] [--to YEAR] [--person ID] [--page N]'
    '  pack-load PATH | pack-enable ID 0|1 — register or toggle JSON content packs\n'
    '  god ACTION TARGET DELTA REASON      — audited god-mode intervention (off by default)\n'
)


def interactive(w):
    """Interactive.

    Parameters: w.
    """
    print('MANDATE OF ETERNITY — v0.0.4 | world automatically saved')
    menu = '1 Stats | 2 Advance years | 3 Person | 4 Descendants | 5 Ancestors | 6 History | 7 Personality | 8 Relationships | 9 Decisions | 10 Social stats | 11 Search | 0 Quit'
    print(menu)
    print('Direct commands: stats | advance-days DAYS | advance YEARS | person ID | descendants ID [DEPTH] | ancestors ID [DEPTH] | history ID [LIMIT] [PAGE] | personality ID | relationships ID | decisions ID | social | events betrayal | event ID | search NAME [--page N] | queries | imprints SITE [PAGE] | residue-custody ORGANIZATION [PAGE] | support ID [PAGE] | composites ID [PAGE] | foundation ID | heart ID [PAGE] | work ID [PAGE] | scheduler | causes EVENT_ID [DEPTH] | failures [PAGE] | schedule [PAGE] | series [PAGE] | reconcile-schedule | retry-event ID | retry-failed | cancel-event ID | logging on/off | quit')
    print(EXPLORATION_COMMANDS)
    w.stats()
    while True:
        try:
            parts = shlex.split(input('> '))
            if not parts:
                continue
            cmd = parts[0].lower()
            if cmd == 'help':
                print(menu)
                print(EXPLORATION_COMMANDS)
                DOMAINS.help()
                continue
            if cmd in ('0', '1', '2', '3', '4', '5', '6', '7', '8', '9', '10', '11'):
                cmd = {'0': 'quit', '1': 'stats', '2': 'advance', '3': 'person', '4': 'descendants', '5': 'ancestors',
                       '6': 'history', '7': 'personality', '8': 'relationships', '9': 'decisions', '10': 'social', '11': 'search'}[cmd]
                parts = [cmd] + ([input('Name: ')] if cmd == 'search' else input('Years: ' if cmd ==
                                 'advance' else 'Person ID: ').split() if cmd not in ('quit', 'stats', 'social') else [])
            if cmd in ('quit', 'exit'):
                break
            if cmd == 'stats':
                w.stats()
            elif cmd == 'advance-days':
                w.advance_days(int(parts[1]))
            elif cmd == 'advance':
                years = int(parts[1])
                if not 0 < years <= 100000:
                    raise ValueError('Use 1–100000 years.')
                print(f'Advancing from year {w.year:,} to {w.year + years:,}...', flush=True)
                for i in range(years):
                    w.step()
                    if i % 10 == 0 or i == years - 1:
                        print(f'Year {w.year:,}', flush=True)
                w.stats()
            elif cmd == 'person':
                w.person(int(parts[1]))
            elif cmd in ('descendants', 'ancestors'):
                genealogy.render(w.db, int(parts[1]), cmd, int(parts[2]) if len(parts) > 2 else 3,
                                 int(parts[3]) if len(parts) > 3 else None, int(parts[4]) if len(parts) > 4 else 1)
            elif cmd == 'history':
                if len(parts) > 4:
                    raise ValueError('Use history PERSON_ID [LIMIT] [PAGE]')
                w.history(int(parts[1]), int(parts[2]) if len(parts) > 2 else 100,
                          int(parts[3]) if len(parts) > 3 else 1)
            elif cmd == 'personality':
                society.profile(w, int(parts[1]))
            elif cmd == 'relationships':
                society.relationships(w, int(parts[1]), int(parts[2]) if len(parts) > 2 else 30)
            elif cmd == 'decisions':
                society.decisions(w, int(parts[1]), int(parts[2]) if len(parts) > 2 else 20)
            elif cmd == 'memories':
                society.memories(w, int(parts[1]), int(parts[2]))
            elif cmd == 'social':
                w.social_stats()
            elif DOMAINS.dispatch(w.db, cmd, parts[1:]):
                continue
            elif cmd == 'causes':
                scheduler.trace(w.db, int(parts[1]), int(parts[2]) if len(parts) > 2 else 20)
            elif cmd == 'failures':
                scheduler.failures(w.db, int(parts[1]) if len(parts) > 1 else 1)
            elif cmd == 'scheduler':
                w.scheduler_stats()
            elif cmd == 'reconcile-schedule':
                with w.db:
                    w.db.execute('BEGIN IMMEDIATE')
                    repaired = scheduler.reconcile_natural_deaths(w.db, w.day_tick)
                print('Lifespan queue: ' +
                      ', '.join(f'{key} {value:,}' for key, value in repaired.items()))
            elif cmd == 'schedule':
                page = int(parts[1]) if len(parts) > 1 else 1
                if page < 1:
                    raise ValueError('Page must be positive.')
                offset = (page - 1) * 30
                for row in w.db.execute("SELECT id,due_tick,phase,kind,subject_type,subject_id,attempts,last_error FROM scheduled_events WHERE state IN ('pending','failed') ORDER BY due_tick,phase,id LIMIT 30 OFFSET ?", (offset,)):
                    print(
                        f'#{row[0]} tick {row[1]:,} phase {row[2]} {row[3]} {row[4] or "-"}#{row[5] or "-"} attempts={row[6]} {row[7] or ""}')
            elif cmd == 'series':
                page = int(parts[1]) if len(parts) > 1 else 1
                if page < 1:
                    raise ValueError('Page must be positive.')
                offset = (page - 1) * 30
                for row in w.db.execute("SELECT id,kind,interval_ticks,next_due_tick,remaining_count,phase,subject_type,subject_id,state,completed_occurrences FROM event_series ORDER BY state,next_due_tick,id LIMIT 30 OFFSET ?", (offset,)):
                    remaining = 'forever' if row[4] is None else f'{row[4]:,}'
                    print(f'#{row[0]} {row[1]} every {row[2]:,} ticks; next {row[3]:,}; remaining {remaining}; phase {row[5]}; {row[6] or "-"}#{row[7] or "-"}; {row[8]}; completed {row[9]:,}')
            elif cmd == 'retry-event':
                with w.db:
                    w.db.execute('BEGIN IMMEDIATE')
                    retried = scheduler.retry_failed(w.db, int(parts[1]))
                if retried:
                    print('Failed event returned to the pending queue.')
                else:
                    print('No retryable failed event found.')
            elif cmd == 'retry-failed':
                with w.db:
                    w.db.execute('BEGIN IMMEDIATE')
                    retried = scheduler.retry_failed(w.db)
                print(f'Returned {retried:,} failed events to the pending queue.')
            elif cmd == 'cancel-event':
                with w.db:
                    w.db.execute('BEGIN IMMEDIATE')
                    event_id = int(parts[1])
                    prior = w.db.execute(
                        'SELECT state FROM scheduled_events WHERE id=?', (event_id,)).fetchone()
                    row = w.db.execute(
                        "SELECT id FROM work_orders WHERE wake=? AND status='active'", (event_id,)).fetchone()
                    if row:
                        cancelled = tasks.interrupt(w.db, tasks.lookup(
                            w.db, row[0]), w.day_tick, 'cancelled by operator')
                    else:
                        cancelled = scheduler.cancel(w.db, event_id)
                    if cancelled:
                        scheduler.intervention(w.db, event_id, 'operator cancellation', prior[0])
                if cancelled:
                    print('Scheduled event cancelled.')
                else:
                    print('No pending event found with that id.')
            elif cmd == 'events':
                w.social_events(parts[1], int(parts[2]) if len(parts) > 2 else 30)
            elif cmd == 'event':
                w.event(int(parts[1]))
            elif cmd == 'map':
                civilization.show_map(w.db)
            elif cmd == 'settlement':
                civilization.overview(w.db, int(parts[1]))
            elif cmd == 'economy':
                economy.inspect(w.db, int(parts[1]))
            elif cmd == 'health':
                health.inspect(w.db, int(parts[1]))
            elif cmd == 'household':
                households.inspect(w.db, int(parts[1]))
            elif cmd == 'council':
                governance.inspect(w.db, int(parts[1]))
            elif cmd == 'frontier':
                frontier.inspect(w.db, int(parts[1]) if len(parts) > 1 else None)
            elif cmd == 'herbs':
                herbalism.inspect(w.db, int(parts[1]))
            elif cmd == 'alchemy':
                alchemy.inspect(w.db, None if len(parts) < 2 or parts[1] == 'all' else int(parts[1]),
                                int(parts[2]) if len(parts) > 2 else 1)
            elif cmd == 'sites':
                expeditions.show_sites(w.db, int(parts[1]) if len(parts) > 1 else None)
            elif cmd == 'expeditions':
                expeditions.inspect(w.db)
            elif cmd == 'expedition':
                expeditions.inspect(w.db, int(parts[1]))
            elif cmd == 'cases':
                community.inspect(w.db, int(parts[1]) if len(parts) > 1 else None)
            elif cmd == 'caravan':
                caravans.inspect(w.db, int(parts[1]))
            elif cmd == 'watch':
                observer.command(w, parts[1:])
            elif cmd == 'advance-until':
                observer.advance_until(w, int(parts[1]), int(parts[2]))
            elif cmd == 'climate':
                climate.inspect(w.db, int(parts[1]))
            elif cmd == 'defenses':
                civil_protection.inspect(w.db, int(parts[1]))
            elif cmd == 'hazards':
                hazard_planning.inspect(w.db, int(parts[1]))
            elif cmd == 'dryland':
                dryland_farming.inspect(w.db, int(parts[1]))
            elif cmd == 'reconstruction':
                reconstruction.inspect(w.db, int(parts[1]))
            elif cmd == 'recoveryaid':
                recovery_aid.inspect(w.db, int(parts[1]))
            elif cmd == 'evacuations':
                evacuation.inspect(w.db, int(parts[1]))
            elif cmd == 'sect':
                sects.inspect(w.db, int(parts[1]))
            elif cmd == 'clan':
                clans.inspect(w.db, int(parts[1]))
            elif cmd == 'bloodlines':
                bloodlines.catalog(w.db)
            elif cmd == 'lineage':
                bloodlines.trace(w.db, int(parts[1]), ' '.join(parts[2:]))
            elif cmd == 'paths':
                paths.inspect(w.db, ' '.join(parts[1:]) or None)
            elif cmd == 'tribulation':
                tribulations.inspect(w.db, int(parts[1]))
            elif cmd == 'formations':
                formations.inspect(w.db, int(parts[1]))
            elif cmd == 'talismans':
                talismans.inspect(w.db, None if len(parts) < 2 or parts[1] == 'all' else int(parts[1]),
                                  int(parts[2]) if len(parts) > 2 else 1)
            elif cmd == 'visitors':
                visitors.inspect(w.db)
            elif cmd == 'fauna':
                fauna.inspect(w.db, int(parts[1]), int(parts[2]) if len(parts) > 2 else 1)
            elif cmd == 'husbandry':
                husbandry.inspect(w.db, int(parts[1]), int(parts[2]) if len(parts) > 2 else 1)
            elif cmd == 'symbiosis':
                symbiosis.inspect(w.db, int(parts[1]), int(parts[2]) if len(parts) > 2 else 1)
            elif cmd == 'beast-discipline':
                beast_disciplines.inspect(w.db, int(parts[1]), int(
                    parts[2]) if len(parts) > 2 else 1)
            elif cmd == 'buildings':
                projects.inspect(w.db, int(parts[1]))
            elif cmd == 'bonds':
                bonds.inspect(w.db, int(parts[1]))
            elif cmd == 'water':
                watersheds.inspect(w.db, int(parts[1]))
            elif cmd == 'farms':
                agriculture.inspect(w.db, int(parts[1]))
            elif cmd == 'finance':
                finance.inspect(w.db, int(parts[1]))
            elif cmd == 'workshops':
                workshops.inspect(w.db, int(parts[1]), int(parts[2]) if len(parts) > 2 else 1)
            elif cmd == 'festivals':
                festivals.inspect(w.db, int(parts[1]))
            elif cmd == 'schools':
                schools.inspect(w.db, int(parts[1]))
            elif cmd == 'care':
                guardianship.inspect(w.db, int(parts[1]))
            elif cmd == 'appeals':
                appeals.inspect(w.db, int(parts[1]) if len(parts) > 1 else None)
            elif cmd == 'leagues':
                federations.inspect(w.db)
            elif cmd == 'league':
                federations.inspect(w.db, int(parts[1]))
            elif cmd == 'elections':
                elections.inspect(w.db, int(parts[1]))
            elif cmd == 'roads':
                roads.inspect(w.db, int(parts[1]))
            elif cmd == 'guilds':
                guilds.inspect(w.db, int(parts[1]))
            elif cmd == 'market':
                markets.inspect(w.db, int(parts[1]), w.year)
            elif cmd == 'audit':
                audit.inspect(w, parts[1:])
            elif cmd == 'export':
                reports.command(w, parts[1:])
            elif cmd == 'backup':
                checkpoints.backup(w, parts[1])
            elif cmd == 'festival-packs':
                festival_packs.inspect(w.db)
            elif cmd == 'hospitality-pack':
                if len(parts) != 2:
                    raise ValueError('Use hospitality-pack PATH.')
                hospitality_packs.load(w, parts[1])
            elif cmd == 'hospitality-enable':
                if len(parts) != 3:
                    raise ValueError('Use hospitality-enable KEY 0|1.')
                hospitality_packs.set_enabled(w, parts[1], int(parts[2]))
            elif cmd == 'festival-pack':
                if len(parts) != 2:
                    raise ValueError('Use festival-pack PATH.')
                festival_packs.load(w, parts[1])
            elif cmd == 'festival-enable':
                if len(parts) != 3:
                    raise ValueError('Use festival-enable KEY 0|1.')
                festival_packs.toggle(w, parts[1], int(parts[2]))
            elif cmd == 'archive-export':
                if len(parts) != 4:
                    raise ValueError('Use archive-export PATH FIRST_YEAR LAST_YEAR.')
                history_archive.export(w, parts[1], int(parts[2]), int(parts[3]))
            elif cmd == 'archive-read':
                if len(parts) not in (2, 3):
                    raise ValueError('Use archive-read PATH [EVENT].')
                history_archive.inspect_file(parts[1], int(parts[2]) if len(parts) == 3 else None)
            elif cmd in ('archive-search', 'timeline'):
                if not 3 <= len(parts) <= 5:
                    raise ValueError(f'Use {cmd} FIRST_YEAR LAST_YEAR [TEXT] [PAGE].')
                history_archive.search(w.db, int(parts[1]), int(parts[2]),
                                       parts[3] if len(parts) > 3 else '', int(
                                           parts[4]) if len(parts) > 4 else 1,
                                       include_live=cmd == 'timeline')
            elif cmd == 'facility-policy':
                if len(parts) != 4:
                    raise ValueError('Use facility-policy FACILITY SERVICE MODE.')
                with w.db:
                    w.db.execute('BEGIN IMMEDIATE')
                    facility_access.set_policy(
                        w.db, int(parts[1]), parts[2], parts[3], w.year, tick=w.day_tick)
                print('Facility policy recorded.')
            elif cmd == 'advisor-work':
                if len(parts) > 2:
                    raise ValueError('Use advisor-work [LIMIT].')
                if rules.get(w.db, 'decision-broker') != 2 or decision_broker.provider() is None:
                    raise ValueError('Enable advisor mode 2 and configure a local provider first.')
                count = advisor_queue.process(
                    w.db, decision_broker.provider(), int(parts[1]) if len(parts) > 1 else 10)
                print(f'Processed {count} advisor requests.')
            elif cmd == 'compare':
                checkpoints.compare(w, parts[1])
            elif cmd == 'journeys':
                pilgrimages.inspect(w.db, int(parts[1]) if len(parts) > 1 else None)
            elif cmd == 'annals':
                annals.command(w, parts[1:])
            elif cmd == 'annals-index':
                annals.backfill(w, int(parts[1]) if len(parts) > 1 else 1)
            elif cmd == 'benchmark':
                benchmark.command(w, parts[1:])
            elif cmd == 'profile':
                if len(parts) > 1 and parts[1].lower() in ('save', 'apply', 'show', 'import', 'export', 'list', 'delete'):
                    setting_profiles.command(w, parts[1:])
                else:
                    benchmark.command(w, parts[1:])
            elif cmd == 'welfare':
                pensions.inspect(w.db, int(parts[1]))
            elif cmd == 'rites':
                rituals.inspect(w.db, int(parts[1]) if len(parts) > 1 else None)
            elif cmd == 'aspirations':
                aspirations.inspect(w.db, int(parts[1]))
            elif cmd == 'philosophies':
                philosophies.inspect(w.db, int(parts[1]) if len(parts) > 1 else None)
            elif cmd == 'dao':
                dao.inspect(w.db, int(parts[1]))
            elif cmd == 'eras':
                eras.inspect(w.db)
            elif cmd == 'era':
                eras.inspect(w.db, int(parts[1]))
            elif cmd == 'kinship':
                genealogy.kinship(w.db, int(parts[1]), int(
                    parts[2]), int(parts[3]) if len(parts) > 3 else 5)
            elif cmd == 'household-history':
                genealogy.household_history(w.db, int(parts[1]))
            elif cmd == 'ruins':
                ruins.inspect(w.db)
            elif cmd == 'ruin':
                ruins.inspect(w.db, int(parts[1]))
            elif cmd == 'oaths':
                oaths.inspect(w.db, int(parts[1]))
            elif cmd == 'people':
                directory.people(w.db, w.year, parts[1:])
            elif cmd == 'towns':
                directory.towns(w.db, parts[1:])
            elif cmd == 'emergencies':
                relief.inspect(w.db, int(parts[1]) if len(parts) > 1 else None)
            elif cmd == 'library':
                libraries.inspect(w.db, int(parts[1]))
            elif cmd == 'envoys':
                envoys.inspect(w.db, int(parts[1]) if len(parts) > 1 else None)
            elif cmd == 'showcases':
                tournaments.inspect(w.db)
            elif cmd == 'showcase':
                tournaments.inspect(w.db, int(parts[1]))
            elif cmd == 'partnerships':
                household_transitions.inspect(w.db, int(parts[1]))
            elif cmd == 'disciples':
                mentorship.inspect(w.db, int(parts[1]))
            elif cmd == 'life':
                biographies.inspect(w.db, int(parts[1]))
            elif cmd == 'memorials':
                biographies.list_command(w.db, parts[1:])
            elif cmd == 'moves':
                mobility.history(w.db, int(parts[1]))
            elif cmd == 'migration':
                mobility.town(w.db, int(parts[1]), w.year)
            elif cmd == 'demographics':
                demography.command(w, parts[1:])
            elif cmd == 'expertise':
                expertise.inspect(w.db, int(parts[1]), int(parts[2]) if len(parts) > 2 else 1)
            elif cmd == 'skilled':
                expertise.leaders(w.db, int(parts[1]),
                                  parts[2] if len(parts) > 2 and parts[2] != 'all' else None,
                                  int(parts[3]) if len(parts) > 3 else 1)
            elif cmd == 'atlas':
                atlas.show(w.db, parts[1:])
            elif cmd == 'blocs':
                blocs.inspect(w.db, int(parts[1]))
            elif cmd == 'rivalries':
                rivalries.inspect(w.db, int(parts[1]) if len(parts) > 1 else None)
            elif cmd == 'sect-council':
                sect_councils.inspect(w.db, int(parts[1]))
            elif cmd == 'accords':
                league_accords.inspect(w.db, int(parts[1]) if len(parts) > 1 else None)
            elif cmd == 'sect-treasury':
                sect_finance.inspect(w.db, int(parts[1]))
            elif cmd == 'sect-vault':
                sect_vaults.inspect(w.db, int(parts[1]))
            elif cmd == 'sect-instruction':
                sect_instruction.inspect(w.db, int(parts[1]))
            elif cmd == 'sect-research':
                sect_research.inspect(w.db, int(parts[1]))
            elif cmd == 'home-trades':
                household_trades.inspect(w.db, int(parts[1]), int(
                    parts[2]) if len(parts) > 2 else None)
            elif cmd == 'household-goods':
                household_markets.inspect(w.db, int(parts[1]))
            elif cmd == 'working-loans':
                working_capital.inspect(w.db, int(parts[1]))
            elif cmd == 'trade-fairs':
                trade_fairs.inspect(w.db, int(parts[1]))
            elif cmd == 'meridians':
                meridians.inspect(w.db, int(parts[1]))
            elif cmd == 'senses':
                spirit_senses.inspect(w.db, int(parts[1]))
            elif cmd == 'gift-guidance':
                gift_guidance.inspect(w.db, int(parts[1]))
            elif cmd == 'housing':
                housing.inspect(w.db, int(parts[1]))
            elif cmd == 'relocation':
                relocation.inspect(w.db, int(parts[1]))
            elif cmd == 'resettlement':
                resettlement.inspect(w.db, int(parts[1]))
            elif cmd == 'school-transfers':
                school_transfers.inspect(w.db, int(parts[1]))
            elif cmd == 'teaching-offers':
                teacher_recruitment.inspect(w.db, int(parts[1]))
            elif cmd == 'training-grants':
                training_grants.inspect(w.db, int(parts[1]))
            elif cmd == 'credential-reviews':
                credential_recognition.inspect(w.db, int(parts[1]))
            elif cmd == 'guild-workshops':
                workshop_sponsorship.inspect(w.db, int(parts[1]))
            elif cmd == 'workshop-orders':
                workshop_procurement.inspect(
                    w.db, int(parts[1]), int(parts[2]) if len(parts) > 2 else 1)
            elif cmd == 'workshop-custody':
                workshop_succession.inspect(w.db, int(parts[1]))
            elif cmd == 'workshop-upgrades':
                workshop_upgrades.inspect(w.db, int(parts[1]))
            elif cmd == 'guild-tools':
                guild_tools.inspect(w.db, int(parts[1]))
            elif cmd == 'regimen':
                cultivation_disciplines.inspect(w.db, int(parts[1]))
            elif cmd == 'spirit-well':
                spirit_wells.inspect(w.db, int(parts[1]))
            elif cmd == 'technique-form':
                technique_forms.inspect(w.db, int(parts[1]))
            elif cmd == 'spirit-companion':
                beast_bonds.inspect(w.db, int(parts[1]))
            elif cmd == 'estate':
                legacies.inspect(w.db, int(parts[1]))
            elif cmd == 'dynasty':
                dynasties.inspect(w.db, int(parts[1]))
            elif cmd == 'past-life':
                soul_echoes.inspect(w.db, int(parts[1]))
            elif cmd == 'caches':
                secret_legacies.inspect(w.db, int(parts[1]) if len(parts) > 1 else None)
            elif cmd == 'hall-study':
                clan_education.inspect(w.db, int(parts[1]))
            elif cmd == 'river-trade':
                river_trade.inspect(w.db, int(parts[1]))
            elif cmd == 'grain-bank':
                grain_banks.inspect(w.db, int(parts[1]))
            elif cmd == 'grain-contracts':
                grain_contracts.inspect(w.db, int(parts[1]))
            elif cmd == 'warehouse':
                warehouses.inspect(w.db, int(parts[1]))
            elif cmd == 'ferries':
                ferries.inspect(w.db, int(parts[1]))
            elif cmd == 'news':
                page = int(parts[2]) if len(parts) > 2 else 1
                if page < 1:
                    raise ValueError('Page must be positive.')
                news.inspect(w.db, int(parts[1]), w.year, page)
            elif cmd == 'visitor':
                visitors.inspect(w.db, int(parts[1]))
            elif cmd == 'settings':
                rules.inspect(w.db)
            elif cmd == 'setting':
                if len(parts) > 2:
                    rules.set_value(w, parts[1], int(parts[2]))
                else:
                    rules.inspect(w.db, parts[1])
            elif cmd == 'pack-load':
                if len(parts) < 2:
                    raise ValueError('Use pack-load PATH')
                pack_registry.load(w.db, parts[1], w.year)
            elif cmd == 'pack-enable':
                if len(parts) < 3:
                    raise ValueError('Use pack-enable PACK_ID 0|1')
                pack_registry.set_enabled(w.db, parts[1], int(parts[2]), w.year)
            elif cmd == 'god':
                god_mode.command(w, parts[1:])
            elif cmd == 'plan':
                cultivation.inspect_person(w.db, int(parts[1]))
            elif cmd == 'technique':
                cultivation.print_techniques(w.db, int(parts[1]))
            elif cmd == 'technique-search':
                technique_history.print_search(w.db, parts[1:])
            elif cmd == 'technique-history':
                technique_history.inspect(w.db, int(parts[1]), w.year, int(
                    parts[2]) if len(parts) > 2 else 1)
            elif cmd == 'organization':
                cultivation.print_organizations(w.db, int(parts[1]))
            elif cmd == 'artifact':
                artifacts.inspect(w.db, int(parts[1]), int(parts[2]) if len(parts) > 2 else 1)
            elif cmd in ('techniques', 'organizations', 'artifacts'):
                page = int(parts[1]) if len(parts) > 1 else 1
                if page < 1:
                    raise ValueError('Page must be positive.')
                if cmd == 'techniques':
                    cultivation.print_techniques(w.db, page=page)
                elif cmd == 'organizations':
                    cultivation.print_organizations(w.db, page=page)
                else:
                    artifacts.inspect(w.db, page=page)
            elif cmd == 'chronicle':
                w.chronicle(parts[1:])
            elif cmd == 'search':
                page = 1
                if '--page' in parts:
                    j = parts.index('--page')
                    page = int(parts[j + 1])
                    parts = parts[:j]
                if page < 1 or len(parts) < 2:
                    raise ValueError('Use search NAME [--page N]')
                w.search(' '.join(parts[1:]), offset=(page - 1) * 30)
            elif cmd == 'logging':
                if parts[1] not in ('on', 'off'):
                    raise ValueError('Use logging on or logging off')
                with w.db:
                    w.db.execute("UPDATE meta SET value=? WHERE key='full_logging'",
                                 ('1' if parts[1] == 'on' else '0',))
                print('Full decision logging:', parts[1])
            else:
                print('Unknown command. Use help.')
        except KeyboardInterrupt:
            print('\nInterrupted. Last committed year:', w.year)
        except EOFError:
            break
        except (ValueError, IndexError, OverflowError, AssertionError, argparse.ArgumentError) as e:
            print('Invalid command:', e)
        except OSError as e:
            print('File operation failed:', e)
        except sqlite3.DatabaseError as e:
            print('Database operation failed:', e)


def interactive_explorer(w):
    """Navigable observer; retain the original command loop as advanced mode."""
    from mandate_sim.tools.explorer import Explorer

    readers = {
        'people': (
            ('Complete person inspection', w.person),
            ('Biography and major life events', lambda pid: biographies.inspect(w.db, pid)),
            ('Personal history', w.history),
            ('Personality', lambda pid: society.profile(w, pid)),
            ('Relationships', lambda pid: society.relationships(w, pid)),
            ('Recorded decisions', lambda pid: society.decisions(w, pid)),
            ('Ancestors', w.ancestors), ('Descendants', w.descendants),
        ),
        'organizations': (('Organization overview', lambda oid: cultivation.print_organizations(w.db, oid)),),
        'organization:sect': (
            ('Council, leadership and appointments', lambda oid: sect_councils.inspect(w.db, oid)),
            ('Treasury, revenue and expenditure', lambda oid: sect_finance.inspect(w.db, oid)),
            ('Vault, artifacts and institutional custody', lambda oid: sect_vaults.inspect(w.db, oid)),
            ('Instruction, curriculum and disciples', lambda oid: sect_instruction.inspect(w.db, oid)),
            ('Research and discoveries', lambda oid: sect_research.inspect(w.db, oid)),
            ('Sect rivalries', lambda oid: rivalries.inspect(w.db, oid)),
        ),
        'organization:clan': (
            ('Dynasty and family branches', lambda oid: dynasties.inspect(w.db, oid)),
            ('Ancestral hall and education', lambda oid: clan_education.inspect(w.db, oid)),
        ),
        'households': (('Household overview', lambda hid: households.inspect(w.db, hid)),
                       ('Household goods and trade', lambda hid: household_markets.inspect(w.db, hid))),
        'settlements': (('Settlement overview', lambda sid: civilization.overview(w.db, sid)),
                        ('Economic overview', lambda sid: economy.inspect(w.db, sid)),
                        ('Health overview', lambda sid: health.inspect(w.db, sid)),
                        ('Local government', lambda sid: governance.inspect(w.db, sid)),
                        ('Library and knowledge', lambda sid: libraries.inspect(w.db, sid)),
                        ('Housing', lambda sid: housing.inspect(w.db, sid))),
        'techniques': (('Technique overview', lambda tid: cultivation.print_techniques(w.db, tid)),),
        'artifacts': (('Artifact history', lambda aid: artifacts.inspect(w.db, aid)),),
        'events': (('Event details and provenance', w.event),),
    }
    actions = {
        'sect-details': lambda oid: sects.inspect(w.db, oid),
        'clan-details': lambda oid: clans.inspect(w.db, oid),
        'audit': lambda: audit.inspect(w, ['full']),
        'watches': lambda: observer.command(w, []),
        'watch-metrics': lambda: observer.command(w, ['metrics']),
        'watch-signals': lambda: observer.command(w, ['signals']),
    }
    explorer = Explorer(w, DOMAINS, REALMS, interactive, roots=ROOTS, readers=readers, actions=actions)

    def select_setting(change=False):
        def selected(key):
            if not change:
                explorer.show(key, lambda: rules.inspect(w.db, key))
                return
            rules.inspect(w.db, key)
            value = int(explorer.ask('New value: '))
            if explorer.ask(f'Apply {key}={value}? (y/N): ').lower() == 'y':
                rules.set_value(w, key, value)
        explorer.menu('World settings', [(f'{key} = {rules.get(w.db,key)} | {rule.description}',
                      lambda key=key: selected(key)) for key, rule in sorted(rules.SETTINGS.items())])

    def export_dataset():
        def selected(key):
            destination = explorer.ask('New .csv or .jsonl file path: ')
            if destination:
                reports.output(w, key, destination)
        explorer.menu('Export dataset', [(f'{key} | {dataset.description}', lambda key=key: selected(key))
                                         for key, dataset in sorted(reports.DATASETS.items())])

    def add_watch():
        def selected(key, metric):
            subject = [explorer.ask('Subject ID: ')] if metric.subject else []
            comparator = explorer.ask('Comparison (>, >=, =, !=, <=, <): ')
            threshold = explorer.ask('Threshold: ')
            observer.create(w, [key, *subject, comparator, threshold])
        explorer.menu('Watchable conditions', [(f'{key} | {metric.description}', lambda key=key, metric=metric: selected(key, metric))
                                               for key, metric in sorted(observer.METRICS.items())])

    actions.update({
        'watch-add': add_watch,
        'watch-advance': lambda: observer.advance_until(w, int(explorer.ask('Watch ID: ')), int(explorer.ask('Maximum years: '))),
        'watch-person-realm': lambda pid, realm: observer.create(w, ['realm', str(pid), '>=', str(realm + 1)]),
        'watch-person-life': lambda pid: observer.create(w, ['alive', str(pid), '=', '0']),
        'settings': select_setting,
        'setting': lambda: select_setting(True),
        'backup': lambda: checkpoints.backup(w, explorer.ask('New save path: ')),
        'compare-save': lambda: checkpoints.compare(w, explorer.ask('Other save path: ')),
        'export': export_dataset,
        'god': lambda: god_mode.command(w, shlex.split(explorer.ask('God action and arguments (Enter for help): '))),
    })
    explorer.run()


def main():
    """Main."""
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('file')
    start = p.add_mutually_exclusive_group()
    start.add_argument('--new', action='store_true')
    start.add_argument('--from-save', type=Path,
                       help='Copy an existing save into FILE before opening it')
    p.add_argument('--population', type=int, default=10_000)
    p.add_argument('--seed', type=int, default=42)
    p.add_argument('--root-frequency', type=int, default=3,
                   help='percentage of founders born with a common spiritual root')
    p.add_argument('--preset', choices=['dawn', 'mortals', 'cultivation'], default='mortals')
    p.add_argument('--advance', type=int, default=0)
    p.add_argument('--batch', action='store_true')
    interface = p.add_mutually_exclusive_group()
    interface.add_argument('--classic', action='store_true', help='Use the original command prompt')
    interface.add_argument('--explorer', action='store_true', help='Use navigable observer menus (default in an interactive terminal)')
    p.add_argument('--profile', action='store_true',
                   help='Report per-phase timing for batch advancement')
    a = p.parse_args()
    try:
        local_advisor.configure()
    except ValueError as error:
        p.error(str(error))
    creating = a.new or a.from_save is not None
    if not creating and not Path(a.file).is_file():
        p.error('World not found. Use --new or --from-save.')
    if a.advance < 0:
        p.error('Advance must be nonnegative.')
    if a.new and a.population < 1:
        p.error('Population must be positive.')
    if a.new and not 0 <= a.root_frequency <= 100:
        p.error('Root frequency must be from 0 through 100 percent.')
    if a.from_save is not None and not a.from_save.is_file():
        p.error('Source save not found.')
    try:
        if a.new:
            checkpoints.reserve(a.file)
        elif a.from_save is not None:
            print('Copying source save to a new world; the source will not be modified.', flush=True)
            checkpoints.branch(a.from_save, a.file)
        else:
            with closing(checkpoints.open_readonly(a.file)) as source:
                checkpoints.verify_world(source, a.file)
    except (ValueError, sqlite3.DatabaseError) as error:
        p.error(str(error))
    if not a.new:
        print('Opening world and checking for save upgrades. Large older worlds may take time.', flush=True)
    try:
        w = World(a.file)
    except (ValueError, sqlite3.DatabaseError) as error:
        p.error(f'Unable to open world: {error}')
    try:
        if a.new:
            t = time.perf_counter()
            w.initialize(a.population, a.seed, a.preset, a.root_frequency)
            print(f'Created world in {time.perf_counter()-t:.2f}s')
        if a.advance:
            print(f'Advancing from year {w.year:,} to {w.year + a.advance:,}...', flush=True)
        for _ in range(a.advance):
            t = time.perf_counter()
            meter = benchmark.StageMeter.start() if a.profile else None
            b, d, r = w.step(meter)
            print(
                f'Year {w.year}: {b:,} births, {d:,} deaths, {r:,} breakthroughs ({time.perf_counter()-t:.2f}s)', flush=True)
            if meter:
                benchmark.print_year(w.year, meter)
        if a.batch:
            w.stats()
        elif a.explorer or (not a.classic and sys.stdin.isatty()):
            interactive_explorer(w)
        else:
            interactive(w)
    finally:
        w.close()


if __name__ == '__main__':
    main()
