"""Streaming CSV and JSON Lines exports for observable simulation records."""

import csv
import json
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Dataset:
    """Dataset data and behavior."""
    description: str
    select: str
    reviewed_year: str
    order: str


DATASETS = {
    'census': Dataset('annual world population and cultivation',
                      'SELECT year,population,births,deaths,breakthroughs,cultivators FROM yearly', 'year', 'year'),
    'people': Dataset('individual residents and archived people',
                      '''SELECT p.id,p.name,p.birth,p.death,p.sex,p.mother,p.father,p.root,p.aptitude,p.realm,p.progress,
            p.home,s.name AS settlement FROM people p LEFT JOIN settlements s ON s.id=p.home''',
                      'p.birth', 'p.id'),
    'events': Dataset('world chronicle',
                      'SELECT id,year,kind,person,detail FROM events', 'year', 'year,id'),
    'settlements': Dataset('settlement population and food',
                           '''SELECT y.settlement,s.name,s.terrain,y.year,y.population,y.food,y.harvest,y.shortage
            FROM settlement_years y JOIN settlements s ON s.id=y.settlement''',
                           'y.year', 'y.year,y.settlement'),
    'economy': Dataset('labor, materials, and public accounts',
                       '''SELECT y.settlement,s.name,y.year,y.farmers,y.miners,y.artisans,y.merchants,y.healers,y.scribes,
            y.ore,y.tools,y.infrastructure,y.treasury,y.taxes FROM economy_years y
            JOIN settlements s ON s.id=y.settlement''',
                       'y.year', 'y.year,y.settlement'),
    'births': Dataset('recorded births and biological parent IDs',
                      '''SELECT p.id,p.name,p.birth,p.mother,p.father,p.root,p.aptitude,p.home
            FROM people p WHERE p.mother IS NOT NULL OR p.father IS NOT NULL''',
                      'p.birth', 'p.birth,p.id'),
    'cultivators': Dataset('individual residents with attained realms',
                           'SELECT id,name,birth,death,realm,progress,root,home FROM people WHERE realm>0',
                           'birth', 'realm DESC,id'),
    'arts': Dataset('technique lineage, invention, and loss',
                    '''SELECT id,name,founder,parent,year,affinity,power,difficulty,lost_year FROM techniques''',
                    'year', 'year,id'),
    'knowledge': Dataset('personal technique holdings including teachers or manuscripts',
                         '''SELECT k.person,p.name AS holder,k.technique,t.name,k.learned,k.mastery,k.source,k.manuscript
            FROM knowledge k JOIN people p ON p.id=k.person JOIN techniques t ON t.id=k.technique''',
                         'k.learned', 'k.learned,k.person,k.technique'),
    'schools': Dataset('school examinations and outcomes',
                       '''SELECT e.person,p.name,e.school,e.year,e.score,e.distinction FROM school_exams e
            JOIN people p ON p.id=e.person''',
                       'e.year', 'e.year,e.school,e.person'),
    'households': Dataset('household partnerships, homes, and savings',
                          'SELECT id,home,founder,partner,steward,founded,dissolved,savings FROM households',
                          'founded', 'founded,id'),
    'roads': Dataset('annual road condition and closures',
                     'SELECT first,second,year,condition,blocked,wear FROM road_conditions',
                     'year', 'year,first,second'),
    'water': Dataset('yearly downstream water, usage, and shortage',
                     '''SELECT settlement,year,local_runoff,inflow,used,outflow,requirement,irrigation,shortage
            FROM water_years''',
                     'year', 'year,settlement'),
    'goods': Dataset('quoted craft-market prices and quantities',
                     'SELECT settlement,product,year,price,available,desired FROM goods_prices',
                     'year', 'year,settlement,product'),
    'encounters': Dataset('abstract spiritual encounters and costs',
                          '''SELECT id,site,year,kind,initiator,respondent,initiator_technique,respondent_technique,
            outcome,initiator_cost,respondent_cost,initiator_strain,respondent_strain
            FROM spiritual_encounters''',
                          'year', 'year,id'),
    'styles': Dataset('personal cultivation styles and lineage status',
                      '''SELECT id,founder,base_technique,style_name,specialization,formed_year,formalized_year,
            coherence,efficiency_shift,strain_shift,parent_style,status FROM personal_styles''',
                      'formed_year', 'formed_year,id'),
    'principles': Dataset('locally discovered spiritual principles',
                          '''SELECT id,site,discoverer,law_id,local_name,observed_effect,confidence,discovered_year,
            independent_of FROM discovered_principles''',
                          'discovered_year', 'discovered_year,id'),
    'auctions': Dataset('periodic settlement and sect auctions',
                        '''SELECT id,year,settlement,host_org,lot_kind,lot_title,reserve_price,winning_bid,
            winner_settlement,house_fee,status FROM auctions''',
                        'year', 'year,id'),
    'ascensions': Dataset('lawful ascension boundary departures',
                          '''SELECT person,departed_year,origin_site,final_realm,dao_depth,estate_settled,note
            FROM ascension_departures''',
                          'departed_year', 'departed_year,person'),
    'restorations': Dataset('funded habitat restoration projects',
                            '''SELECT id,site,year,steward,coins,wood,tools,field_relief FROM restoration_projects''',
                            'year', 'year,id'),
    'puppets': Dataset('spiritual puppets and constructs with status and charge',
                       '''SELECT id,blueprint,settlement,owner_person,owner_org,maker,role,tier,quality,
            integrity,core_charge,core_capacity,status,created_year,retired_year
            FROM spiritual_puppets''',
                       'created_year', 'created_year,id'),
    'spiritual_arts': Dataset('spiritual cuisine, beverages, textiles, and music works',
                              '''SELECT id,recipe,settlement,maker,discipline,year,expires,quality,quantity,
            remaining,effect_kind,magnitude FROM spiritual_art_works''',
                              'year', 'year,id'),
    'rituals': Dataset('everyday social rituals and household observances',
                       '''SELECT id,settlement,year,kind,host,guest,household,cost,warmth_gain,note
            FROM everyday_rituals''',
                       'year', 'year,id'),
    'karma': Dataset('authoritative karma ledger entries',
                     '''SELECT id,person,counterpart,settlement,year,kind,delta,event,detail
            FROM karma_ledger''',
                     'year', 'year,id'),
    'beast_bonds': Dataset('spirit-beast symbiotic bonds and status',
                           '''SELECT id,beast,handler,settlement,formed_year,ended_year,trust,resonance,status,end_reason
            FROM beast_bonds''',
                           'formed_year', 'formed_year,id'),
    'standards': Dataset('published cross-profession technical standards',
                         '''SELECT id,name,domain,revision,origin_site,author,published_year,quality_bonus
            FROM technical_standards''',
                         'published_year', 'published_year,id'),
    'byproducts': Dataset('tribulation byproducts and elemental remnants',
                          '''SELECT id,settlement,source_person,realm_target,created_year,expires_year,
            kind,purity,units,remaining,collector,collected_year,status
            FROM tribulation_byproducts''',
                          'created_year', 'created_year,id'),
    'secret_domains': Dataset('hidden secret domains and opening cycles',
                              '''SELECT id,name,anchor_site,tier,discovered_year,cycle_years,next_opening,
            stability,layers_cleared,status,collapsed_year FROM secret_domains''',
                              'discovered_year', 'discovered_year,id'),
    'oral_history': Dataset('oral history traditions and preservation status',
                            '''SELECT id,settlement,origin_year,keeper,theme,title,fidelity,retellings,
            written_down,status,last_told FROM oral_traditions''',
                            'origin_year', 'origin_year,id'),
    'unorthodox': Dataset('unorthodox cultivation traditions and secrecy',
                          '''SELECT id,name,school,origin_site,founder,founded_year,speed_bonus,
            taint_rate,secrecy,status FROM unorthodox_traditions''',
                          'founded_year', 'founded_year,id'),
    'spatial_nodes': Dataset('spatial relay nodes and stability',
                             '''SELECT id,settlement,builder,tier,capacity,stability,upkeep_cost,built_year,status
            FROM spatial_nodes''',
                             'built_year', 'built_year,id'),
    'translations': Dataset('scripture translation records and accuracy',
                            '''SELECT id,fragment,translator,settlement,year,accuracy,outcome,insight_gain,strain_risk
            FROM scripture_translations''',
                            'year', 'year,id'),
    'deep_seclusions': Dataset('multi-decade deep seclusion retreats and digests',
                               '''SELECT id,person,settlement,entered_year,planned_exit,exited_year,identity_score,
            progress_gained,entry_population,exit_population,outcome,status
            FROM deep_seclusions''',
                               'entered_year', 'entered_year,id'),
    'ancestral_legacies': Dataset('ancestral legacies and shrine status',
                                  '''SELECT id,name,founder,settlement,founded_year,polarity,aspect,strength,
            shrine_condition,status FROM ancestral_legacies''',
                                  'founded_year', 'founded_year,id'),
    'spirit_terraces': Dataset('spiritual agriculture terraces and soil qi',
                               '''SELECT id,settlement,crop,tier,soil_qi,moisture,fallow,seed_bank,steward,created_year
            FROM spirit_terraces''',
                               'created_year', 'created_year,id'),
    'residual_wills': Dataset('lingering residual wills and communions',
                              '''SELECT id,origin_person,settlement,formed_year,realm_at_death,focus,cohesion,
            potency,communions,dispersed_year,status FROM residual_wills''',
                              'formed_year', 'formed_year,id'),
    'sect_alliances': Dataset('inter-sect alliance charters and trust',
                              '''SELECT id,name,first_sect,second_sect,charter,signed_year,expires_year,ended_year,
            trust,tribute,status FROM sect_alliances''',
                              'signed_year', 'signed_year,id'),
    'guild_charters': Dataset('guild quality charters and guarantee reserves',
                              '''SELECT id,guild,settlement,profession,issued_year,expires_year,dues_rate,
            guarantee_reserve,trust_rating,status FROM guild_charters''',
                              'issued_year', 'issued_year,id'),
    'alchemy_lineages': Dataset('versioned alchemy recipe lineages',
                                '''SELECT id,name,category,revision,parent,settlement,author,created_year,
            potency,stability,side_effect,status FROM alchemy_lineages''',
                                'created_year', 'created_year,id'),
    'talisman_schools': Dataset('talisman inscription schools and substrate ratings',
                                '''SELECT id,name,family,substrate,origin_site,founder,founded_year,
            efficiency,durability,members_count,status FROM talisman_schools''',
                                'founded_year', 'founded_year,id'),
    'blueprint_installations': Dataset('civic formation blueprint installations',
                                       '''SELECT id,blueprint,settlement,engineer,installed_year,condition,status
            FROM blueprint_installations''',
                                       'installed_year', 'installed_year,id'),
    'forging_lineages': Dataset('artifact forging lineages and masterwork counts',
                                '''SELECT id,name,form,treatment,settlement,founder,founded_year,craft_bonus,
            awakening_rate,works_forged,status FROM forging_lineages''',
                                'founded_year', 'founded_year,id'),
    'clinical_protocols': Dataset('clinical medicine protocols and trial counts',
                                  '''SELECT id,condition_name,revision,settlement,author,published_year,
            efficacy_rating,adverse_rate,trials_count,status FROM clinical_protocols''',
                                  'published_year', 'published_year,id'),
    'divination_instruments': Dataset('divination instruments and verification rates',
                                      '''SELECT id,settlement,kind,maker,crafted_year,calibration,readings_count,
            accurate_count,status FROM divination_instruments''',
                                      'crafted_year', 'crafted_year,id'),
    'martial_curricula': Dataset('martial curricula and graduation counts',
                                 '''SELECT id,title,organization,settlement,author,tier,founded_year,
            enrolled_total,graduated_total,status FROM martial_curricula''',
                                 'founded_year', 'founded_year,id'),
    'rare_phenomena': Dataset('rare multi-settlement spiritual phenomena',
                              '''SELECT id,kind,start_year,end_year,intensity,qi_delta,affected_sites,note
            FROM rare_phenomena''',
                              'start_year', 'start_year,id'),
    'merchant_caravans': Dataset('long-distance merchant caravans and profits',
                                 '''SELECT id,origin,destination,merchant,cargo,units,capital,departed_year,
            arrived_year,toll_paid,profit,status FROM merchant_caravans''',
                                 'departed_year', 'departed_year,id'),
    'innate_gifts': Dataset('discovered innate supernatural gifts and stages',
                            '''SELECT id,person,gift,stage,expression,discovered_year,matured_year
            FROM innate_gifts''',
                            'discovered_year', 'discovered_year,id'),
    'public_works': Dataset('municipal public works construction and condition',
                            '''SELECT id,settlement,kind,sponsor,started_year,completed_year,cost,
            progress,condition,status FROM public_works''',
                            'started_year', 'started_year,id'),
    'academies': Dataset('scholarly academies and publication totals',
                         '''SELECT id,name,settlement,founder,founded_year,endowment,prestige,
            publications,status FROM scholarly_academies''',
                         'founded_year', 'founded_year,id'),
    'dao_debates': Dataset('formal Dao debates and outcomes',
                           '''SELECT id,settlement,year,topic,first_speaker,second_speaker,winner,
            insight_gain,outcome FROM dao_debates''',
                           'year', 'year,id'),
    'ecological_ledgers': Dataset('ecological resource reserve and pollution ledgers',
                                  '''SELECT settlement,resource,reserve,pollution,last_year,status
            FROM ecological_ledgers''',
                                  'last_year', 'settlement,resource'),
    'festival_calendar': Dataset('seasonal civic festival attendance and quality',
                                 '''SELECT id,settlement,year,season,attendance,food_spent,coin_spent,quality
            FROM festival_calendar''',
                                 'year', 'year,id'),
    'family_chronicles': Dataset('family chronicles and prestige totals',
                                 '''SELECT id,household,settlement,founded_year,prestige,entries_count,last_year
            FROM family_chronicles''',
                                 'founded_year', 'founded_year,id'),
    'law_codices': Dataset('municipal law codex statutes and compliance',
                           '''SELECT id,settlement,domain,revision,sponsor,promulgated_year,compliance,status
            FROM law_codices''',
                           'promulgated_year', 'promulgated_year,id'),
    'courier_relays': Dataset('regional courier relay stations and reliability',
                              '''SELECT id,settlement,opened_year,condition,dispatches_total,delivered_total,
            revenue_total,status FROM courier_relays''',
                              'opened_year', 'opened_year,id'),
    'scriptoria': Dataset('sect scriptoria workshops and copy counts',
                          '''SELECT id,organization,settlement,founded_year,copies_made,condition,status
            FROM sect_scriptoria''',
                          'founded_year', 'founded_year,id'),
    'climate_anomalies': Dataset('regional climate anomalies and severities',
                                 '''SELECT id,settlement,kind,start_year,end_year,severity,status
            FROM climate_anomalies''',
                                 'start_year', 'start_year,id'),
    'price_indexes': Dataset('annual market price indexes by settlement',
                             '''SELECT settlement,year,grain_index,ore_index,tool_index,condition
            FROM market_price_indexes''',
                             'year', 'year,settlement'),
    'meridian_diagrams': Dataset('anatomical meridian diagrams and revisions',
                                 '''SELECT id,title,model_type,revision,parent,settlement,author,created_year,
            accuracy,strain_offset,status FROM meridian_diagrams''',
                                 'created_year', 'created_year,id'),
    'irrigation_networks': Dataset('settlement irrigation networks and silt levels',
                                   '''SELECT id,settlement,built_year,capacity,silt,condition,status
            FROM irrigation_networks''',
                                   'built_year', 'built_year,id'),
    'dialects': Dataset('regional settlement dialects and divergence',
                        '''SELECT settlement,dialect_name,origin_family,divergence,loanwords,last_year
            FROM settlement_dialects''',
                        'last_year', 'settlement'),
    'tempered_vessels': Dataset('cultivation vessel tempering records',
                                '''SELECT person,layer,capacity,wear,sessions,last_year FROM tempered_vessels''',
                                'last_year', 'person,layer'),
    'commodity_works': Dataset('strategic commodity works and reserves',
                               '''SELECT id,settlement,kind,opened_year,reserve,output_total,revenue_total,status
            FROM commodity_works''',
                               'opened_year', 'opened_year,id'),
    'charity_halls': Dataset('civic charity halls and relief totals',
                             '''SELECT id,settlement,opened_year,fund,assisted_total,last_year,status
            FROM charity_halls''',
                             'opened_year', 'opened_year,id'),
    'dao_treatises': Dataset('authored Dao treatises and commentary counts',
                             '''SELECT id,title,theme,author,settlement,parent_text,written_year,clarity,
            commentaries,readers FROM dao_treatises''',
                             'written_year', 'written_year,id'),
    'river_barges': Dataset('river barge fleets and freight revenue',
                            '''SELECT id,settlement,name,capacity,hull,voyages,revenue_total,built_year,status
            FROM river_barges''',
                            'built_year', 'built_year,id'),
    'troupe_visits': Dataset('traveling troupe visits and reception',
                             '''SELECT id,settlement,year,troupe_kind,audience,coin_turnover,reception
            FROM traveling_troupe_visits''',
                             'year', 'year,id'),
    'sect_relics': Dataset('sect founder relics and prestige',
                           '''SELECT id,name,kind,organization,settlement,created_year,condition,prestige,status
            FROM sect_relics''',
                           'created_year', 'created_year,id'),
    'teahouses': Dataset('local teahouses and rumor activity',
                         '''SELECT id,settlement,name,opened_year,patrons_avg,rumors_shared,revenue_total,status
            FROM local_teahouses''',
                         'opened_year', 'opened_year,id'),
    'mineral_veins': Dataset('surveyed mineral and spirit-stone veins',
                             '''SELECT id,settlement,mineral,richness,reserve,discovered_year,extracted_total,status
            FROM mineral_veins''',
                             'discovered_year', 'discovered_year,id'),
    'meditation_halls': Dataset('shared meditation halls and group sessions',
                                '''SELECT id,settlement,organization,opened_year,seats,resonance,condition,sessions_total,status
            FROM meditation_halls''',
                                'opened_year', 'opened_year,id'),
    'paper_mills': Dataset('paper mills and ink workshops',
                           '''SELECT id,settlement,kind,opened_year,quality,condition,batches_total,status
            FROM paper_mills''',
                           'opened_year', 'opened_year,id'),
    'boundary_markers': Dataset('surveyed territorial boundary markers',
                                '''SELECT id,first_site,second_site,placed_year,condition,disputed,last_checked
            FROM boundary_markers''',
                                'placed_year', 'placed_year,id'),
    'sect_infirmaries': Dataset('sect infirmaries and recovery totals',
                                '''SELECT id,organization,settlement,founded_year,beds,herb_stock,readiness,patients_treated,recoveries,status
            FROM sect_infirmaries''',
                                'founded_year', 'founded_year,id'),
    'herb_gardens': Dataset('medicinal herb gardens and harvests',
                            '''SELECT id,settlement,variety,planted_year,plots,fertility,harvests_total,blight_events,status
            FROM herb_gardens''',
                            'planted_year', 'planted_year,id'),
    'watch_garrisons': Dataset('local watch garrisons and patrol totals',
                               '''SELECT id,settlement,founded_year,guards,readiness,morale,patrols_total,incidents_resolved,status
            FROM watch_garrisons''',
                               'founded_year', 'founded_year,id'),
    'body_tempering': Dataset('physical body-tempering regimens',
                              '''SELECT id,person,settlement,started_year,method,stage,conditioning,strain,cycles_total,status
            FROM body_tempering_regimens''',
                              'started_year', 'started_year,id'),
    'timber_yards': Dataset('managed timber yards and forestry reserves',
                            '''SELECT id,settlement,opened_year,timber_kind,grove_reserve,seasoning_quality,loads_total,replanted_total,status
            FROM timber_yards''',
                            'opened_year', 'opened_year,id'),
    'river_floods': Dataset('seasonal river flood and levee events',
                            '''SELECT id,settlement,year,crest_level,levee_integrity,silt_bonus,outcome
            FROM river_flood_events''',
                            'year', 'year,id'),
    'dao_pavilions': Dataset('Dao comprehension pavilions and gatherings',
                             '''SELECT id,settlement,organization,built_year,theme,stele_clarity,condition,gatherings_total,visitors_total,status
            FROM dao_pavilions''',
                             'built_year', 'built_year,id'),
    'kiln_works': Dataset('brick, tile, lime, and ceramic kiln works',
                          '''SELECT id,settlement,opened_year,product,quality,integrity,firings_total,spoiled_total,status
            FROM kiln_works''',
                          'opened_year', 'opened_year,id'),
    'tribunal_benches': Dataset('local tribunal benches and caseloads',
                                '''SELECT id,settlement,opened_year,magistrate,trust,cases_heard,fines_collected,status
            FROM tribunal_benches''',
                                'opened_year', 'opened_year,id'),
    'granary_ledgers': Dataset('public granary ledgers and reserves',
                               '''SELECT id,settlement,built_year,capacity,grain_stock,spoilage_rate,releases_total,audits_total,status
            FROM granary_ledgers''',
                               'built_year', 'built_year,id'),
    'toll_bridges': Dataset('inter-settlement toll bridges and revenues',
                            '''SELECT id,first_site,second_site,built_year,material,condition,toll_rate,revenue_total,status
            FROM toll_bridges''',
                            'built_year', 'built_year,id'),
    'artisan_apprenticeships': Dataset('craft apprenticeship indentures',
                                       '''SELECT id,apprentice,master,settlement,trade,started_year,skill,years_served,status
            FROM artisan_apprenticeships''',
                                       'started_year', 'started_year,id'),
    'civic_census_rolls': Dataset('periodic civic census rolls',
                                  '''SELECT id,settlement,year,recorded_population,recorded_cultivators,households_est,accuracy
            FROM civic_census_rolls''',
                                  'year', 'year,id'),
    'archive_catalogs': Dataset('indexed archive catalogs and preservation',
                                '''SELECT id,settlement,organization,founded_year,volumes_indexed,preservation,accuracy,audits_total,status
            FROM archive_catalogs''',
                                'founded_year', 'founded_year,id'),
    'local_legends': Dataset('local legends and folklore drift',
                             '''SELECT id,settlement,subject_person,emerged_year,motif,renown,fidelity,retellings,status
            FROM local_legends''',
                             'emerged_year', 'emerged_year,id'),
    'lineage_rites': Dataset('recurring household and lineage rites',
                             '''SELECT id,settlement,steward,established_year,rite_kind,observance,streak_years,total_held,status
            FROM lineage_rites''',
                             'established_year', 'established_year,id'),
    'craft_songs': Dataset('artisan work songs and mnemonic verses',
                           '''SELECT id,settlement,trade,composed_year,popularity,mnemonic_value,singings_total,status
            FROM craft_songs''',
                           'composed_year', 'composed_year,id'),
    'land_surveys': Dataset('cadastral land surveys and arable grading',
                            '''SELECT id,settlement,year,parcels_mapped,arable_grade,disputed_parcels,accuracy,status
            FROM land_surveys''',
                            'year', 'year,id'),
    'spirit_springs': Dataset('natural spirit springs and mineral wells',
                              '''SELECT id,settlement,discovered_year,kind,flow_rate,purity,uses_total,status
            FROM spirit_springs''',
                              'discovered_year', 'discovered_year,id'),
    'midwife_posts': Dataset('local midwife posts and assisted births',
                             '''SELECT id,settlement,opened_year,skill,supplies,births_assisted,safe_outcomes,status
            FROM midwife_posts''',
                             'opened_year', 'opened_year,id'),
    'elder_councils': Dataset('neighborhood elder councils and mediations',
                              '''SELECT id,settlement,formed_year,chair_person,seats,harmony,mediations_total,status
            FROM elder_councils''',
                              'formed_year', 'formed_year,id'),
    'orphan_wards': Dataset('civic orphan wards and foster placements',
                            '''SELECT id,settlement,opened_year,capacity,residents,care_quality,placements_total,status
            FROM orphan_wards''',
                            'opened_year', 'opened_year,id'),
    'pill_furnaces': Dataset('alchemy pill furnaces and firing results',
                             '''SELECT id,settlement,organization,cast_year,material,heat_control,integrity,batches_succeeded,batches_failed,status
            FROM pill_furnaces''',
                             'cast_year', 'cast_year,id'),
    'sword_graves': Dataset('memorial sword graves and pilgrimages',
                            '''SELECT id,settlement,organization,founded_year,blades_interred,resonance,pilgrims_total,status
            FROM sword_graves''',
                            'founded_year', 'founded_year,id'),
    'beast_pens': Dataset('spirit-beast pens and breeding logs',
                          '''SELECT id,settlement,organization,built_year,species,headcount,fodder,temperament,foals_total,status
            FROM beast_pens''',
                          'built_year', 'built_year,id'),
    'incense_shrines': Dataset('incense shrines and offering tallies',
                               '''SELECT id,settlement,built_year,dedication,devotion,condition,offerings_total,status
            FROM incense_shrines''',
                               'built_year', 'built_year,id'),
    'jade_slips': Dataset('inscribed jade slips and copies',
                          '''SELECT id,settlement,author,inscribed_year,category,clarity,uses_remaining,copies_made,status
            FROM jade_slips''',
                          'inscribed_year', 'inscribed_year,id'),
    'dye_works': Dataset('pigment dye works and batches',
                         '''SELECT id,settlement,opened_year,pigment,fastness,condition,vats_completed,status
            FROM dye_works''',
                         'opened_year', 'opened_year,id'),
    'silk_looms': Dataset('silk looms and woven bolts',
                          '''SELECT id,settlement,opened_year,weave,fineness,condition,bolts_woven,status
            FROM silk_looms''',
                          'opened_year', 'opened_year,id'),
    'quarry_sites': Dataset('stone quarry sites and cut blocks',
                            '''SELECT id,settlement,opened_year,stone_kind,reserve,safety,blocks_cut,status
            FROM quarry_sites''',
                            'opened_year', 'opened_year,id'),
    'fish_ponds': Dataset('managed fish ponds and catches',
                          '''SELECT id,settlement,dug_year,stock_kind,stock_level,water_clarity,catches_total,status
            FROM fish_ponds''',
                          'dug_year', 'dug_year,id'),
    'ice_houses': Dataset('winter ice houses and seasonal service',
                          '''SELECT id,settlement,built_year,capacity,ice_stock,insulation,seasons_served,status
            FROM ice_houses''',
                          'built_year', 'built_year,id'),
    'signal_beacons': Dataset('signal beacon towers and alert relays',
                              '''SELECT id,settlement,built_year,fuel_stock,condition,alerts_relayed,status
            FROM signal_beacons''',
                              'built_year', 'built_year,id'),
    'post_houses': Dataset('official post houses and dispatches',
                           '''SELECT id,settlement,opened_year,mounts,readiness,dispatches_total,delayed_total,status
            FROM post_houses''',
                           'opened_year', 'opened_year,id'),
    'night_watches': Dataset('night-watch squads and fire checks',
                             '''SELECT id,settlement,formed_year,watchmen,reliability,rounds_total,fires_averted,status
            FROM night_watches''',
                             'formed_year', 'formed_year,id'),
    'water_courts': Dataset('water-rights courts and dispute tallies',
                            '''SELECT id,settlement,opened_year,fairness,disputes_settled,disputes_deferred,status
            FROM water_courts''',
                            'opened_year', 'opened_year,id'),
    'drought_logs': Dataset('seasonal drought logs and mitigation',
                            '''SELECT id,settlement,year,severity,days_dry,mitigated,outcome
            FROM drought_logs''',
                            'year', 'year,id'),
    'chess_circles': Dataset('weiqi and xiangqi strategy circles',
                             '''SELECT id,settlement,founded_year,members,renown,matches_total,classic_games,status
            FROM chess_circles''',
                             'founded_year', 'founded_year,id'),
    'lantern_guilds': Dataset('lantern-making guilds and festivals supplied',
                              '''SELECT id,settlement,founded_year,style,craft,festivals_supplied,status
            FROM lantern_guilds''',
                              'founded_year', 'founded_year,id'),
    'reading_circles': Dataset('reading circles and folio copying',
                               '''SELECT id,settlement,founded_year,members,folios_copied,activity,status
            FROM reading_circles''',
                               'founded_year', 'founded_year,id'),
    'earthquake_records': Dataset('recorded seismic tremors and damage',
                                  '''SELECT id,settlement,year,magnitude,aftershocks,damage_level
            FROM earthquake_records''',
                                  'year', 'year,id'),
    'star_shower_records': Dataset('meteor showers and celestial omens',
                                   '''SELECT id,settlement,year,brilliance,constellation,fragments_found,interpreted_as
            FROM star_shower_records''',
                                   'year', 'year,id'),
    'graveyard_registers': Dataset('ancestral graveyard registers',
                                   '''SELECT id,settlement,consecrated_year,plots_total,interred_count,upkeep,status
            FROM graveyard_registers''',
                                   'consecrated_year', 'consecrated_year,id'),
    'forest_fire_logs': Dataset('seasonal forest-fire logs and containment',
                                '''SELECT id,settlement,year,intensity,acres_burned,contained,outcome
            FROM forest_fire_logs''',
                                'year', 'year,id'),
    'shrine_fairs': Dataset('seasonal shrine fairs and attendance',
                            '''SELECT id,settlement,year,season,stalls,attendance,revenue,lantern_lit
            FROM shrine_fairs''',
                            'year', 'year,id'),
    'kin_migrations': Dataset('household and kin-group migration ledgers',
                              '''SELECT id,from_site,to_site,year,households,reason,status
            FROM kin_migrations''',
                              'year', 'year,id'),
    'technique_manifests': Dataset('compiled technique blueprint manifests',
                                   '''SELECT id,technique,compiler_version,compiled_year,digest,qi_budget,meridian_load,stability_score,risk_grade
            FROM technique_manifests''',
                                   'compiled_year', 'compiled_year,id'),
    'annual_replay_digests': Dataset('deterministic annual replay digests',
                                     '''SELECT year,living_people,settlements_count,organizations_count,events_count,max_depth_seen,state_digest,monotonic
            FROM annual_replay_digests''',
                                     'year', 'year'),
    'integrity_snapshots': Dataset('transactional integrity invariant snapshots',
                                   '''SELECT year,pending_count,expired_this_year,negative_treasuries,violations_total
            FROM integrity_snapshots''',
                                   'year', 'year'),
    'breakthrough_assessments': Dataset('multi-factor breakthrough readiness assessments',
                                        '''SELECT id,person,settlement,year,current_realm,target_realm,preparation,structural_debt,success_probability,backlash_risk,verdict,vector_digest
            FROM breakthrough_assessments''',
                                        'year', 'year,id'),
    'cognitive_shifts': Dataset('psychological drive shift events',
                                '''SELECT id,person,year,old_drive,new_drive,reason_code,detail
            FROM cognitive_shifts''',
                                'year', 'year,id'),
    'formula_experiments': Dataset('alchemy and talisman material science experiments',
                                   '''SELECT id,settlement,year,formula_kind,primary_reagent,secondary_reagent,binder,purity,volatility,shelf_life_years,grade,digest
            FROM formula_experiments''',
                                   'year', 'year,id'),
    'formation_networks': Dataset('multi-node formation array health and fault risk',
                                  '''SELECT id,settlement,topology,purpose,built_year,node_count,healthy_nodes,load_factor,anchor_integrity,fault_risk,blueprint_digest,status
            FROM formation_networks''',
                                  'built_year', 'built_year,id'),
    'scheduled_seclusion_plans': Dataset('scheduled exclusive seclusion retreats and outcomes',
                                         '''SELECT id,person,settlement,start_year,target_year,focus,ambient_qi_at_entry,progress_accumulated,status
            FROM scheduled_seclusion_plans''',
                                         'start_year', 'start_year,id'),
    'convergence_leads': Dataset('multi-signal opportunity convergence leads',
                                 '''SELECT id,settlement,discovered_year,expires_year,lead_kind,signal_count,confidence,evidence_digest,status
            FROM convergence_leads''',
                                 'discovered_year', 'discovered_year,id'),
    'calibrated_forecasts': Dataset('calibrated hazard forecasts and Brier errors',
                                    '''SELECT id,settlement,issued_year,target_year,hazard_kind,predicted_prob,realized,squared_error,status
            FROM calibrated_forecasts''',
                                    'issued_year', 'issued_year,id'),
    'material_lots': Dataset('material lot provenance and conservation accounting',
                             '''SELECT id,origin_site,current_site,material,renewable,grade,created_year,initial_qty,consumed_qty,spoiled_qty,remaining_qty,lineage_digest,status
            FROM material_lots''',
                             'created_year', 'created_year,id'),
    'household_budgets': Dataset('household cashflows, savings, debt, and solvency',
                                 '''SELECT id,settlement,head_person,updated_year,income,upkeep_spend,study_spend,ritual_spend,savings,debt,solvency
            FROM household_budgets''',
                                 'updated_year', 'updated_year,id'),
    'quality_scorecards': Dataset('annual world quality scorecards across four pillars',
                                  '''SELECT year,cultivation_score,civic_score,science_score,integrity_score,composite_score,registries_sampled
            FROM quality_scorecards''',
                                  'year', 'year'),
    'archive_bundle_manifests': Dataset('checksummed historical archive bundle manifests',
                                        '''SELECT id,from_year,to_year,event_count,first_event_id,last_event_id,previous_digest,bundle_digest,verified
            FROM archive_bundle_manifests''',
                                        'to_year', 'to_year,id'),
    'craft_orders': Dataset('shared crafting engine orders and quality grades',
                            '''SELECT id,settlement,trade,material_lot,opened_year,completed_year,revision,quality_score,grade,status
            FROM craft_orders''',
                            'opened_year', 'opened_year,id'),
    'demographic_snapshots': Dataset('multi-cohort settlement demographic snapshots',
                                     '''SELECT settlement,year,living_total,youth_count,adult_count,elder_count,cultivator_count,max_age,continuity
            FROM demographic_snapshots''',
                                     'year', 'year,settlement'),
    'tracked_artifacts': Dataset('tracked artifact lifecycle and provenance',
                                 '''SELECT id,origin_site,current_site,holder_person,kind,grade,integrity,attunement,forged_year,repairs_total,provenance_digest,status
            FROM tracked_artifacts''',
                                 'forged_year', 'forged_year,id'),
    'habitat_zones': Dataset('ecological habitat zones and carrying capacity',
                             '''SELECT id,settlement,biome,carrying_capacity,fauna_population,forage_index,disturbance,status
            FROM habitat_zones''',
                             None, 'id'),
    'excavation_sites': Dataset('stratified ruin excavation sites and finds',
                                '''SELECT id,settlement,opened_year,current_layer,progress,shoring_integrity,finds_recovered,status
            FROM excavation_sites''',
                                'opened_year', 'opened_year,id'),
    'schema_contract_receipts': Dataset('SQLite database state contract receipts',
                                        '''SELECT year,meta_ok,fk_violations,table_count,journal_mode,status
            FROM schema_contract_receipts''',
                                        'year', 'year'),
    'aptitude_profiles': Dataset('innate aptitude profiles and expression stages',
                                 '''SELECT person,recorded_year,affinity,elasticity,comprehension,constitution,expression,stage
            FROM aptitude_profiles''',
                                 'recorded_year', 'recorded_year,person'),
    'anatomy_plans': Dataset('configurable spiritual body-plan blueprints',
                             '''SELECT person,assigned_year,plan_kind,channels_open,channels_max,flow_capacity,integrity,status
            FROM anatomy_plans''',
                             'assigned_year', 'assigned_year,person'),
    'org_governance_snapshots': Dataset('institutional governance and succession scorecards',
                                        '''SELECT organization,year,home_site,member_count,succession_readiness,institution_score,stability
            FROM org_governance_snapshots''',
                                        'year', 'year,organization'),
    'diplomatic_relations': Dataset('bilateral settlement diplomatic relations',
                                    '''SELECT id,first_site,second_site,established_year,trust,accord_state,sessions_total,last_session_year
            FROM diplomatic_relations''',
                                    'established_year', 'established_year,id'),
    'market_clearings': Dataset('inter-settlement commodity market clearings',
                                '''SELECT id,year,material,seller_site,buyer_site,quantity,unit_price,tariff
            FROM market_clearings''',
                                'year', 'year,id'),
    'technique_drafts': Dataset('invented technique recombination drafts',
                                '''SELECT id,inventor,settlement,parent_manifest,created_year,intake_form,circulation_form,focus_form,novelty,coherence,strain_est,draft_digest,status
            FROM technique_drafts''',
                                'created_year', 'created_year,id'),
    'domain_equilibrium_logs': Dataset('regional Dao equilibrium snapshots',
                                       '''SELECT settlement,year,qi_level,anchor_support,drain_pressure,equilibrium_index,state
            FROM domain_equilibrium_logs''',
                                       'year', 'year,settlement'),
    'spiritual_tide_cycles': Dataset('multi-decade spiritual tide cycle index',
                                     '''SELECT year,base_wave,celestial_modifier,effective_tide,phase
            FROM spiritual_tide_cycles''',
                                     'year', 'year'),
    'education_records': Dataset('youth literacy, numeracy, and career pathway records',
                                 '''SELECT person,settlement,enrolled_year,literacy,numeracy,trade_readiness,pathway,updated_year
            FROM education_records''',
                                 'updated_year', 'updated_year,person'),
    'specialization_profiles': Dataset('settlement economic specialization profiles',
                                       '''SELECT settlement,year,agrarian_score,forestry_score,mining_score,artisan_score,mercantile_score,dominant_sector
            FROM specialization_profiles''',
                                       'year', 'year,settlement'),
    'research_quality_reports': Dataset('institutional research rigor and transmission reports',
                                        '''SELECT settlement,year,experiments_logged,drafts_adopted,rigor_score,transmission_score,tier
            FROM research_quality_reports''',
                                        'year', 'year,settlement'),
    'failure_cascades': Dataset('cross-system failure cascades and hop counts',
                                '''SELECT id,settlement,year,origin_table,origin_code,severity,hops_recorded,chain_digest,status
            FROM failure_cascades''',
                                'year', 'year,id'),
    'resolved_encounters': Dataset('structured non-privileged encounter resolutions',
                                   '''SELECT id,settlement,year,kind,actor_a,actor_b,score_a,score_b,outcome
            FROM resolved_encounters''',
                                   'year', 'year,id'),
    'npc_decision_logs': Dataset('scored NPC cross-system decisions',
                                 '''SELECT id,person,settlement,year,chosen_action,winning_score,runner_up_action,reason_summary
            FROM npc_decision_logs''',
                                 'year', 'year,id'),
    'reasoning_budgets': Dataset('bounded optional LLM reasoning budgets',
                                 '''SELECT year,calls_cap,calls_used,tokens_used
            FROM reasoning_budgets''',
                                 'year', 'year'),
    'engineered_constructs': Dataset('engineered spiritual constructs and maintenance',
                                     '''SELECT id,settlement,creator,built_year,chassis,role,charge,integrity,cycles_completed,status
            FROM engineered_constructs''',
                                     'built_year', 'built_year,id'),
    'continuity_anchors': Dataset('long-horizon identity continuity anchors',
                                  '''SELECT person,established_year,continuity_score,public_alias,dormant_since,awakenings_total,status
            FROM continuity_anchors''',
                                  'established_year', 'established_year,person'),
    'pocket_domains': Dataset('bounded pocket domains and stability',
                              '''SELECT id,anchor_site,owner_person,opened_year,capacity,occupants,time_ratio_x10,stability,status
            FROM pocket_domains''',
                              'opened_year', 'opened_year,id'),
    'insight_seminars': Dataset('master-disciple transmission and insight seminars',
                                '''SELECT id,settlement,mentor,learner,year,topic,clarity,progress_gain,outcome
            FROM insight_seminars''',
                                'year', 'year,id'),
    'cultural_craft_houses': Dataset('cuisine, textile, and music guild houses',
                                     '''SELECT id,settlement,discipline,opened_year,craft_quality,prestige,works_produced,status
            FROM cultural_craft_houses''',
                                     'opened_year', 'opened_year,id'),
    'logistics_dispatches': Dataset('spatial freight dispatches and transit delays',
                                    '''SELECT id,from_site,to_site,material,quantity,dispatched_year,eta_year,delivered_year,delay_penalty,status
            FROM logistics_dispatches''',
                                    'dispatched_year', 'dispatched_year,id'),
    'logistics_manifest_links': Dataset('projection of actual freight manifests into the established logistics ledger',
                                      '''SELECT l.*,f.dispatched_year,f.status,f.delivered_qty,f.spoiled_qty
                                         FROM logistics_manifest_links l JOIN freight_manifests f ON f.id=l.manifest''',
                                      'dispatched_year','dispatched_year,manifest'),
    'charter_compliance_audits': Dataset('production network charter compliance audits',
                                         '''SELECT settlement,year,workshops_checked,mean_quality,defects_flagged,tier
            FROM charter_compliance_audits''',
                                         'year', 'year,settlement'),
    'karma_accounts': Dataset('karma merit/debt accounts and ascension tiers',
                              '''SELECT person,updated_year,merit_points,debt_points,net_karma,ascension_tier
            FROM karma_accounts''',
                              'updated_year', 'updated_year,person'),
    'discovered_realm_paths': Dataset('discovered alternative cultivation realm paths',
                                      '''SELECT id,settlement,discoverer,discovered_year,path_family,base_realm,target_rank,supporting_manifest,stability_index,path_digest,status
            FROM discovered_realm_paths''',
                                      'discovered_year', 'discovered_year,id'),
    'composite_arts': Dataset('multi-discipline composite arts and codification',
                              '''SELECT id,settlement,primary_discipline,secondary_discipline,founded_year,synergy_score,complexity,practitioners,status
            FROM composite_arts''',
                              'founded_year', 'founded_year,id'),
    'site_spiritual_residues': Dataset('site-bound spiritual residues and study totals',
                                       '''SELECT id,settlement,origin_kind,formed_year,intensity,purity,studies_total,status
            FROM site_spiritual_residues''',
                                       'formed_year', 'formed_year,id'),
    'everyday_ritual_objects': Dataset('everyday household objects and heirloom transfers',
                                       '''SELECT id,settlement,owner_person,object_kind,made_year,condition,transfers_total,ritual_uses,status
            FROM everyday_ritual_objects''',
                                       'made_year', 'made_year,id'),
    'profession_contracts': Dataset('shared escrowed profession contracts',
                                    '''SELECT id,settlement,discipline,opened_year,due_year,escrow_amount,settled_amount,refunded_amount,status
            FROM profession_contracts''',
                                    'opened_year', 'opened_year,id'),
    'engineered_talismans': Dataset('engineered talisman plates and charge tracking',
                                    '''SELECT id,settlement,inscribed_year,expires_year,purpose,potency,charges_max,charges_left,status
            FROM engineered_talismans''',
                                    'inscribed_year', 'inscribed_year,id'),
    'custody_vaults': Dataset('spatial custody vaults and preservation seals',
                              '''SELECT id,settlement,built_year,vault_kind,capacity,stored_items,seal_integrity,preservation_grade,status
            FROM custody_vaults''',
                              'built_year', 'built_year,id'),
    'energy_resonance_states': Dataset('spiritual energy resonance and overload states',
                                       '''SELECT person,settlement,updated_year,harmony,dissipation_pct,overload_risk,regime
            FROM energy_resonance_states''',
                                       'updated_year', 'updated_year,person'),
    'personal_gifts_curses': Dataset('innate gifts and incurred curses',
                                     '''SELECT id,person,polarity,trait_kind,origin_year,intensity,stability,status
            FROM personal_gifts_curses''',
                                     'origin_year', 'origin_year,id'),
    'institutional_traditions': Dataset('enduring institutional traditions and adherence',
                                        '''SELECT id,organization,adopted_year,tradition_kind,adherence,streak_years,status
            FROM institutional_traditions''',
                                        'adopted_year', 'adopted_year,id'),
    'insolvency_events': Dataset('economic insolvency restructurings and freezes',
                                 '''SELECT id,settlement,year,scope,action,amount_adjusted,note
            FROM insolvency_events''',
                                 'year', 'year,id'),
    'territorial_charters': Dataset('settlement territorial charters and public budgets',
                                    '''SELECT settlement,granted_year,updated_year,tier,public_budget,authority_score,border_disputes
            FROM territorial_charters''',
                                    'updated_year', 'updated_year,settlement'),
    'climate_regime_states': Dataset('rolling regional climate regimes',
                                     '''SELECT settlement,year,regime,drought_hits,flood_hits,travel_risk,harvest_outlook
            FROM climate_regime_states''',
                                     'year', 'year,settlement'),
    'martial_schools': Dataset('martial curricula schools and reputations',
                               '''SELECT id,settlement,founded_year,style,tier,students,reputation,bouts_held,status
            FROM martial_schools''',
                               'founded_year', 'founded_year,id'),
    'tech_adoptions': Dataset('practical technology adoption and diffusion',
                              '''SELECT id,settlement,tech_key,introduced_year,adoption_pct,status
            FROM tech_adoptions''',
                              'introduced_year', 'introduced_year,id'),
    'site_restoration_projects': Dataset('ecological site restoration projects',
                                         '''SELECT id,settlement,target_kind,started_year,completed_year,progress,funding_spent,status
            FROM site_restoration_projects''',
                                         'started_year', 'started_year,id'),
    'qi_crop_terraces': Dataset('qi-irrigated spirit agriculture terraces',
                                '''SELECT id,settlement,opened_year,crop_kind,soil_qi,tiers,harvests_total,status
            FROM qi_crop_terraces''',
                                'opened_year', 'opened_year,id'),
    'husbandry_assignments': Dataset('spirit-beast husbandry service assignments',
                                     '''SELECT id,settlement,pen,started_year,duty,trust,missions_completed,status
            FROM husbandry_assignments''',
                                     'started_year', 'started_year,id'),
    'pollution_transport_logs': Dataset('documented fictional residue transfers',
                                        '''SELECT id,year,route,origin_settlement,destination_settlement,source_kind,
            load_moved,loss_in_transit,arrival_load,transport_kind FROM pollution_transport_logs''',
                                        'year', 'year,id'),
    'pollution_transport_losses': Dataset('documented fictional residue transfer losses',
                                        '''SELECT transfer,settlement,year,load_lost,disposition
            FROM pollution_transport_losses''',
                                        'year', 'year,transfer'),
    'geomantic_recommendations': Dataset('survey-derived geomantic recommendations',
                                        '''SELECT id,settlement,survey_year,recommendation_kind,score,confidence,status
            FROM geomantic_recommendations''',
                                        'survey_year', 'survey_year,id'),
    'clinical_triage_records': Dataset('spiritual medicine clinical triage records',
                                       '''SELECT id,settlement,infirmary_case,year,diagnostic_confidence,remedy_purity,efficacy_score,triage_tier
            FROM clinical_triage_records''',
                                       'year', 'year,id'),
    'scripture_editions': Dataset('versioned scripture editions and translation fidelity',
                                  '''SELECT id,settlement,parent_edition,published_year,edition_kind,fidelity,errata_count,copies_circulated,status
            FROM scripture_editions''',
                                  'published_year', 'published_year,id'),
    'observatory_instruments': Dataset('calibrated astronomical and geomantic instruments',
                                       '''SELECT id,settlement,built_year,instrument_kind,precision,condition,calibrations_total,status
            FROM observatory_instruments''',
                                       'built_year', 'built_year,id'),
    'instrument_observations': Dataset('bounded instrument observation records',
                                       '''SELECT id,instrument,year,signal_kind,subject_settlement,observed_value,uncertainty,reference_kind,outcome
            FROM instrument_observations''',
                                       'year', 'year,id'),
    'artifact_refinements': Dataset('controlled artifact refinement attempts',
                                    '''SELECT id,artifact,material_lot,year,grade_before,grade_after,outcome
            FROM artifact_refinements''',
                                    'year', 'year,id'),
    'alchemy_recipe_versions': Dataset('versioned alchemy recipe derivation lineages',
                                       '''SELECT id,settlement,parent_version,source_experiment,created_year,revision,formula_kind,purity,status
            FROM alchemy_recipe_versions''',
                                       'created_year', 'created_year,id'),
    'soul_lamp_bonds': Dataset('bounded soul-lamp continuity bonds',
                               '''SELECT id,subject,custodian_site,bound_year,last_signal_year,lamp_state,signal_strength,seal_digest
            FROM soul_lamp_bonds''',
                               'last_signal_year', 'last_signal_year,id'),
    'freight_manifests': Dataset('multi-hop freight manifests and transit outcomes',
                                 '''SELECT id,origin_site,dest_site,material_lot,cargo_kind,quantity,delivered_qty,spoiled_qty,dispatched_year,eta_year,resolved_year,toll_paid,delay_penalty,carrier_kind,status
            FROM freight_manifests''',
                                 'dispatched_year', 'dispatched_year,id'),
    'succession_proceedings': Dataset('institutional leadership succession proceedings',
                                      '''SELECT id,organization,year,prior_leader,successor,charter_mode,candidates_considered,legitimacy_score,status
            FROM succession_proceedings''',
                                      'year', 'year,id'),
    'rumor_claims': Dataset('origin-tracked rumor claims and truth status',
                            '''SELECT id,root_claim,settlement,origin_year,topic,polarity,truth_status,root_digest,summary
            FROM rumor_claims''',
                            'origin_year', 'origin_year,id'),
    'auction_escrow_lots': Dataset('escrow-backed lot auctions and clearing prices',
                                   '''SELECT id,settlement,item_kind,item_ref,opened_year,closes_year,true_value,appraised_value,reserve_price,winning_bid,winner_person,hammer_price,status
            FROM auction_escrow_lots''',
                                   'opened_year', 'opened_year,id'),
    'estate_probate_cases': Dataset('post-mortem estate probate and debt settlements',
                                    '''SELECT id,deceased,settlement,opened_year,gross_savings,gross_debt,debt_paid,debt_written_off,distributed_residue,heirs_count,status
            FROM estate_probate_cases''',
                                    'opened_year', 'opened_year,id'),
    'contribution_ledger': Dataset('stock-backed sect contribution point ledger',
                                   '''SELECT id,organization,person,year,entry_kind,points,reward_lot,detail
            FROM contribution_ledger''',
                                   'year', 'year,id'),
    'expedition_party_logs': Dataset('multi-member survey expeditions and outcomes',
                                     '''SELECT id,origin_site,target_site,leader,party_size,provisions_spent,departed_year,returned_year,outcome
            FROM expedition_party_logs''',
                                     'departed_year', 'departed_year,id'),
    'dao_synthesis_works': Dataset('personal Dao concept syntheses and alias digests',
                                   '''SELECT id,author,settlement,created_year,first_principle,second_principle,coherence,local_modifier_cap,canonical_digest,status
            FROM dao_synthesis_works''',
                                   'created_year', 'created_year,id'),
    'labor_contracts': Dataset('wage-backed employment contracts and payroll history',
                               '''SELECT id,worker,settlement,role_kind,started_year,daily_hours,annual_wage,paid_total,missed_payrolls,status
            FROM labor_contracts''',
                               'started_year', 'started_year,id'),
    'ruin_weathering_logs': Dataset('ruin stratigraphy weathering and conservation logs',
                                    '''SELECT id,site,settlement,year,integrity_before,integrity_after,cause_code,status_after
            FROM ruin_weathering_logs''',
                                    'year', 'year,id'),
    'treaty_instruments': Dataset('bilateral treaty instruments and compliance status',
                                  '''SELECT id,first_org,second_org,treaty_kind,ratified_year,expires_year,annual_tribute,breaches_count,status
            FROM treaty_instruments''',
                                  'ratified_year', 'ratified_year,id'),
    'energy_vessels': Dataset('energy vessel physical mass, Qi charge, and custody status',
                              '''SELECT id,settlement,vessel_kind,physical_weight_g,seal_quality,current_charge,max_charge,status,created_year
            FROM energy_vessels''',
                              'created_year', 'created_year,id'),
    'institution_charters': Dataset('versioned institutional charters and contestation status',
                                    '''SELECT id,organization,version,doctrine_code,dues_rate_pct,access_policy,ratified_year,status
            FROM institution_charters''',
                                    'ratified_year', 'ratified_year,id'),
    'service_reservations': Dataset('exclusive facility service slot reservations and refunds',
                                    '''SELECT id,slot,person,booked_year,start_year,end_year,fee_paid,refund_amount,status
            FROM service_reservations''',
                                    'booked_year', 'booked_year,id'),
    'technique_lineage_nodes': Dataset('multi-parent technique fusion DAG nodes and digests',
                                       '''SELECT id,author,settlement,created_year,element_tag,node_kind,tier,title,convergence_digest
            FROM technique_lineage_nodes''',
                                       'created_year', 'created_year,id'),
    'asset_leases': Dataset('asset title leases, rent paid, arrears, and defaults',
                            '''SELECT id,title,lessee,start_year,end_year,annual_rent,rent_paid_total,arrears_count,status
            FROM asset_leases''',
                            'start_year', 'start_year,id'),
    'personal_commitments': Dataset('persistent personal goals, priorities, and resolution status',
                                    '''SELECT id,person,settlement,goal_kind,priority,created_year,deadline_year,progress_pct,status
            FROM personal_commitments''',
                                    'created_year', 'created_year,id'),
    'offense_records': Dataset('recorded offenses, warrants, fines, and enforcement outcomes',
                               '''SELECT id,settlement,offender,offense_kind,occurred_year,severity,fine_due,fine_paid,status
            FROM offense_records''',
                               'occurred_year', 'occurred_year,id'),
    'ecological_pollution_sites': Dataset('settlement pollution loads, sources, and remediation status',
                                          '''SELECT id,settlement,pollution_load,source_kind,status,updated_year
            FROM ecological_pollution_sites''',
                                          'updated_year', 'updated_year,id'),
    'loan_contracts': Dataset('bounded loan contracts, integer interest rates, balances, and defaults',
                              '''SELECT id,settlement,borrower,issued_year,maturity_year,principal,interest_bps,balance_due,paid_total,status
            FROM loan_contracts''',
                              'issued_year', 'issued_year,id'),
    'loan_disbursements': Dataset('actually funded municipal principal disbursements',
                                  '''SELECT d.loan,d.year,d.amount,d.budget,l.borrower,l.settlement
                FROM loan_disbursements d JOIN loan_contracts l ON l.id=d.loan''',
                                  'year', 'year,loan'),
    'individual_wage_periods': Dataset('unpartnered labor income, subsistence, tax and savings',
                                     'SELECT * FROM individual_wage_periods', 'year', 'year,person'),
    'estate_supplemental_receipts': Dataset('actual late estate receipts after original probate',
                                            'SELECT * FROM estate_supplemental_receipts', 'received_year', 'received_year,id'),
    'meridian_strain_records': Dataset('per-person meridian strain loads, blockages, and recovery status',
                                       '''SELECT person,strain_load,blockage_count,status,updated_year
            FROM meridian_strain_records''',
                                       'updated_year', 'updated_year,person'),
    'bloodline_expressions': Dataset('dormant, awakened, and faded bloodline expressions',
                                     '''SELECT id,person,lineage_tag,generation,purity_pct,trigger_kind,status,awakened_year
            FROM bloodline_expressions''',
                                     'id', 'id'),
    'trade_escrow_orders': Dataset('escrowed trade orders, partial fills, payouts, and refunds',
                                   '''SELECT id,settlement,buyer,good_kind,qty_ordered,qty_filled,escrow_locked,payout_released,refund_released,status
            FROM trade_escrow_orders''',
                                   'created_year', 'created_year,id'),
    'social_ties': Dataset('directed pairwise trust, respect, rivalry, and obligation ties',
                           '''SELECT actor,target,familiarity,trust,respect,rivalry,obligation,updated_year
            FROM social_ties''',
                           'updated_year', 'updated_year,actor,target'),
    'inner_world_apertures': Dataset('persistent cultivator inner worlds, stability, and remnants',
                            '''SELECT id,owner,anchor_site,formed_year,aperture_tier,stability,law_focus,status
            FROM inner_world_apertures''',
                            'formed_year', 'formed_year,id'),
    'storage_containers': Dataset('nested storage containers, weight capacities, and parent links',
                                  '''SELECT id,settlement,container_kind,used_weight_g,max_weight_g,parent_container,status
            FROM storage_containers''',
                                  'id', 'id'),
    'dissolution_settlements': Dataset('settled governance cascades for dissolved organizations',
                                       '''SELECT id,organization,dissolved_year,settled_year,charters_archived,schisms_closed,treaties_expired,note
            FROM dissolution_settlements''',
                                       'settled_year', 'settled_year,id'),
    'redenomination_events': Dataset('currency reform redenomination events and rounding dust',
                                     '''SELECT id,settlement,old_denomination,new_denomination,year,old_amount,new_amount,rounding_dust
            FROM redenomination_events''',
                                     'year', 'year,id'),
    'legacy_wills': Dataset('registered legacy wills, trusts, and execution status',
                            '''SELECT id,testator,beneficiary,settlement,will_kind,registered_year,executed_year,amount_allocated,status
            FROM legacy_wills''',
                            'registered_year', 'registered_year,id'),
    'site_discoveries': Dataset('separate site discovery knowledge events and confidence',
                                '''SELECT id,site,discoverer,discovered_year,source_kind,confidence_pct
            FROM site_discoveries''',
                                'discovered_year', 'discovered_year,id'),
    'research_team_projects': Dataset('funded staged institutional research projects and outcomes',
                                 '''SELECT id,settlement,lead_researcher,domain,started_year,funding_allocated,progress_pct,stage
            FROM research_team_projects''',
                                 'started_year', 'started_year,id'),
    'transmission_events': Dataset('trust-gated scripture and technique transmission events',
                                   '''SELECT id,teacher,recipient,settlement,year,subject_kind,subject_version,chapters_bitmask,cost_paid,trust_snapshot,outcome
            FROM transmission_events''',
                                   'year', 'year,id'),
    'profession_licenses': Dataset('guild-issued profession licenses, rank tiers, and expiries',
                                   '''SELECT id,holder,settlement,domain,rank_tier,issued_year,expires_year,status
            FROM profession_licenses''',
                                   'issued_year', 'issued_year,id'),
    'religious_movements': Dataset('religious movements, doctrines, adherents, and faith power',
                                   '''SELECT id,name,founder,origin_site,founded_year,doctrine,adherents,faith_power,status
            FROM religious_movements''',
                                   'founded_year', 'founded_year,id'),
    'spatial_corridors': Dataset('spatial freight corridors, capacity, stability, and outages',
                                 '''SELECT id,origin_site,dest_site,opened_year,capacity_units,used_units,stability,upkeep_cost,status
            FROM spatial_corridors''',
                                 'opened_year', 'opened_year,id'),
    'episodic_memories': Dataset('retained NPC episodic memories, salience, and valence',
                                 '''SELECT id,person,occurred_year,event_kind,salience,valence,retained,detail
            FROM episodic_memories''',
                                 'occurred_year', 'occurred_year,id'),
    'supply_chain_contracts': Dataset('multi-tier supply-chain component contracts and bottlenecks',
                                      '''SELECT id,supplier_site,buyer_site,component_kind,annual_quota,missed_streak,status
            FROM supply_chain_contracts''',
                                      'id', 'id'),
    'supply_component_stock': Dataset('locally held converted production components',
                                      '''SELECT settlement,component_kind,quantity,quality,produced_qty,consumed_qty
            FROM supply_component_stock''',
                                      'settlement', 'settlement,component_kind'),
    'supply_component_events': Dataset('dated component conversion, movement, and downstream-use records',
                                       '''SELECT id,settlement,component_kind,year,kind,quantity,source_lot,contract,note
            FROM supply_component_events''',
                                       'year', 'year,id'),
    'everyday_object_events': Dataset('dated ordinary-object making, use, repair, and inheritance records',
                                      '''SELECT id,object_id,year,kind,prior_owner,new_owner,condition_before,condition_after,detail
            FROM everyday_object_events''',
                                      'year', 'year,id'),
    'realm_definitions': Dataset('canonical cultivation realm ladder and ceiling-age defaults',
                                 '''SELECT rank_index,canonical_name,ceiling_age,gate_summary
            FROM realm_definitions''',
                                 'rank_index', 'rank_index'),
    'formation_instances': Dataset('staged formation array instances, condition, and nesting',
                                   '''SELECT id,settlement,array_kind,stage,power_budget,condition_pct,parent_instance,created_year
            FROM formation_instances''',
                                   'created_year', 'created_year,id'),
    'artifact_maintenance_logs': Dataset('tracked artifact repair, reinforcement, rebind, and recycle logs',
                                         '''SELECT id,artifact,settlement,year,action_kind,cost_paid,condition_before,condition_after,detail
            FROM artifact_maintenance_logs''',
                                         'year', 'year,id'),
    'standard_certifications': Dataset('cross-profession technical standard certification audit verdicts',
                                       '''SELECT id,settlement,domain,standard_revision,year,measured_score,threshold_score,verdict
            FROM standard_certifications''',
                                       'year', 'year,id'),
    'household_obligations': Dataset('recurring household care obligations and shortfall streaks',
                                     '''SELECT id,sponsor,beneficiary,settlement,obligation_kind,annual_cost,started_year,shortfall_streak,status
            FROM household_obligations''',
                                     'started_year', 'started_year,id'),
    'climate_year_states': Dataset('annual per-settlement rainfall, temperature, and harvest modifiers',
                                   '''SELECT id,settlement,year,rainfall_idx,temp_delta_c,harvest_mod_bps,regime
            FROM climate_year_states''',
                                   'year', 'year,id'),
    'talisman_charge_batches': Dataset('finite-charge talisman batches, potency, and expiry',
                                '''SELECT id,settlement,maker,talisman_kind,ink_affinity,potency,charges_left,charges_total,crafted_year,expires_year,status
            FROM talisman_charge_batches''',
                                'crafted_year', 'crafted_year,id'),
    'diplomatic_offers': Dataset('multi-round diplomatic offers and counteroffers',
                                 '''SELECT id,sender_org,recipient_org,offer_kind,proposed_tribute,round_num,opened_year,expires_year,stage
            FROM diplomatic_offers''',
                                 'opened_year', 'opened_year,id'),
    'alchemy_batches': Dataset('refined alchemy pill batches, purity, toxicity, and yields',
                               '''SELECT * FROM (SELECT b.id,b.settlement,b.brewer AS alchemist,p.pill_kind,b.made AS brewed_year,b.expires AS expires_year,p.purity_pct,p.toxicity_pct,b.remaining AS remaining_count,b.produced AS yield_count,p.grade
            FROM alchemy_batches b LEFT JOIN alchemy_batch_profiles p ON p.batch=b.id)''',
                               'brewed_year', 'brewed_year,id'),
    'ruin_strata': Dataset('multi-layer archaeological ruin strata and excavation status',
                           '''SELECT id,site,layer_depth,prior_use,destruction_cause,logged_year,excavation_status
            FROM ruin_strata''',
                           'logged_year', 'logged_year,id'),
    'public_budget_allocations': Dataset('annual settlement public budget allocations and shortfalls',
                                         '''SELECT id,settlement,year,service_line,amount_requested,amount_funded,status
            FROM public_budget_allocations''',
                                         'year', 'year,id'),
    'tribulation_records': Dataset('high-realm breakthrough tribulation trials and outcomes',
                                   '''SELECT id,person,settlement,year,target_realm,waves,intensity,readiness_snapshot,outcome
            FROM tribulation_records''',
                                   'year', 'year,id'),
    'ascension_attempts': Dataset('staged ascension gate reservations, transitions, and outcomes',
                                  '''SELECT id,person,settlement,started_year,updated_year,stage,readiness_score,estate_settled
            FROM ascension_attempts''',
                                  'started_year', 'started_year,id'),
    'insurance_pools': Dataset('mutual guild and caravan insurance pools and solvency',
                               '''SELECT id,settlement,pool_kind,reserve_balance,premium_rate,member_count,status,updated_year
            FROM insurance_pools''',
                               'updated_year', 'updated_year,id'),
    'trade_tariffs': Dataset('inter-settlement trade tariff schedules and duty rates',
                             '''SELECT id,origin_site,dest_site,good_kind,rate_bps,status,updated_year
            FROM trade_tariffs''',
                             'updated_year', 'updated_year,id'),
    'sect_rank_exams': Dataset('charter-based sect rank promotion exam outcomes',
                               '''SELECT id,organization,candidate,year,target_rank,realm_snapshot,contrib_snapshot,score,outcome
            FROM sect_rank_exams''',
                               'year', 'year,id'),
    'migration_records': Dataset('inter-settlement migration events and causal reasons',
                                 '''SELECT id,person,origin_site,dest_site,year,reason_code
            FROM migration_records''',
                                 'year', 'year,id'),
    'pill_consumption_logs': Dataset('finite alchemy pill consumption and meridian strain deltas',
                                     '''SELECT id,batch,consumer,settlement,year,strain_delta,toxicity_snapshot,effect_note
            FROM pill_consumption_logs''',
                                     'year', 'year,id'),
    'harvest_records': Dataset('climate- and pollution-responsive annual agricultural harvests',
                               '''SELECT id,settlement,year,crop_kind,base_yield,climate_mod_bps,pollution_penalty_pct,actual_yield
            FROM harvest_records''',
                               'year', 'year,id'),
    'beast_pedigrees': Dataset('spirit-beast breeding pedigrees, generations, and aptitudes',
                               '''SELECT beast,parent_a,parent_b,generation,aptitude_score,recorded_year
            FROM beast_pedigrees''',
                               'recorded_year', 'recorded_year,beast'),
    'archive_records': Dataset('classified institutional archive records and integrity',
                               '''SELECT id,organization,recorded_year,topic,classification,integrity_pct,summary
            FROM archive_records''',
                               'recorded_year', 'recorded_year,id'),
    'workshop_queue_jobs': Dataset('serialized finite-capacity workshop bay queue jobs',
                                   '''SELECT id,bay,worker,queued_year,started_year,finished_year,duration_years,status
            FROM workshop_queue_jobs''',
                                   'queued_year', 'queued_year,id'),
    'llm_budget_windows': Dataset('optional annual LLM advice call and token budgets',
                                  '''SELECT year,calls_used,call_limit,tokens_used,token_limit
            FROM llm_budget_windows''',
                                  'year', 'year'),
    'sect_tribute_obligations': Dataset('internal sect dues and branch tribute obligations',
                                        '''SELECT id,payer_org,receiver_org,annual_due,paid_total,arrears_streak,status,updated_year
            FROM sect_tribute_obligations''',
                                        'updated_year', 'updated_year,id'),
    'guild_market_shares': Dataset('guild market-share concentration and monopoly status',
                                   '''SELECT id,settlement,organization,domain,share_bps,status,updated_year
            FROM guild_market_shares''',
                                   'updated_year', 'updated_year,id'),
    'retreat_sessions': Dataset('exclusive meditation retreat sessions and interruptions',
                                '''SELECT id,person,settlement,started_year,planned_end_year,ended_year,progress_gained,status
            FROM retreat_sessions''',
                                'started_year', 'started_year,id'),
    'trade_routes': Dataset('maintained overland and river trade routes and condition',
                            '''SELECT id,origin_site,dest_site,terrain_kind,travel_days,condition_pct,safety_pct,status,updated_year
            FROM trade_routes''',
                            'updated_year', 'updated_year,id'),
    'lineage_memorials': Dataset('physical founder statues, ancestral halls, and memorials',
                                 '''SELECT id,honoree,settlement,memorial_kind,erected_year,condition_pct,status
            FROM lineage_memorials''',
                                 'erected_year', 'erected_year,id'),
    'tax_exemptions': Dataset('time-bounded settlement tax exemptions and relief waivers',
                              '''SELECT id,settlement,beneficiary_org,exemption_kind,granted_year,expires_year,annual_waiver,status
            FROM tax_exemptions''',
                              'granted_year', 'granted_year,id'),
    'spiritual_oaths': Dataset('binding spiritual oaths and breach backlash records',
                               '''SELECT id,swearer,settlement,oath_kind,sworn_year,expires_year,backlash_strain,status
            FROM spiritual_oaths''',
                               'sworn_year', 'sworn_year,id'),
    'construct_units': Dataset('autonomous construct units, charge, integrity, and status',
                               '''SELECT id,settlement,unit_kind,charge_pct,integrity_pct,status,built_year
            FROM construct_units''',
                               'built_year', 'built_year,id'),
    'cultural_festivals': Dataset('treasury-funded seasonal cultural festivals and attendance',
                                  '''SELECT id,settlement,year,festival_kind,cost_spent,attendance,cohesion_gain,status
            FROM cultural_festivals''',
                                  'year', 'year,id'),
    'wild_herb_patches': Dataset('wild spiritual herb patches, finite stock, and depletion',
                                 '''SELECT id,settlement,herb_kind,stock_units,max_units,status,updated_year
            FROM wild_herb_patches''',
                                 'updated_year', 'updated_year,id'),
    'courier_dispatches': Dataset('physical courier dispatches over maintained routes',
                                  '''SELECT id,origin_site,dest_site,dispatch_kind,sent_year,transit_days,outcome
            FROM courier_dispatches''',
                                  'sent_year', 'sent_year,id'),
    'dao_forum_sessions': Dataset('formal multi-participant Dao forum debates and outcomes',
                                  '''SELECT id,settlement,year,topic,participant_count,insight_score,outcome
            FROM dao_forum_sessions''',
                                  'year', 'year,id'),
    'granary_reserves': Dataset('municipal granary stock reserves and fill status',
                                '''SELECT settlement,capacity,stock_units,status,updated_year
            FROM granary_reserves''',
                                'updated_year', 'updated_year,settlement'),
    'mentor_contracts': Dataset('exclusive mentor-apprentice contracts and graduations',
                                '''SELECT id,mentor,apprentice,settlement,craft_domain,started_year,progress_pct,status
            FROM mentor_contracts''',
                                'started_year', 'started_year,id'),
    'ore_deposits': Dataset('finite non-renewable mineral deposits and depletion',
                            '''SELECT id,settlement,mineral_kind,initial_units,remaining_units,status,discovered_year
            FROM ore_deposits''',
                            'discovered_year', 'discovered_year,id'),
    'academy_enrollments': Dataset('tuition-backed academy enrollments and curriculum tracks',
                                   '''SELECT id,student,settlement,track,enrolled_year,tuition_paid,years_completed,status
            FROM academy_enrollments''',
                                   'enrolled_year', 'enrolled_year,id'),
    'water_wells': Dataset('municipal water well levels, contamination, and potable status',
                           '''SELECT settlement,water_level_pct,contamination_pct,status,updated_year
            FROM water_wells''',
                           'updated_year', 'updated_year,settlement'),
    'physical_scriptorium_copies': Dataset('physical manuscript copies, parent lineage, and fidelity',
                                  '''SELECT id,settlement,scribe,parent_copy,copied_year,text_kind,fidelity_pct,condition_pct,status
            FROM physical_scriptorium_copies''',
                                  'copied_year', 'copied_year,id'),
    'caravan_escorts': Dataset('armed caravan escort runs and transit safety outcomes',
                               '''SELECT id,origin_site,dest_site,captain,year,wage_paid,route_safety_snapshot,outcome
            FROM caravan_escorts''',
                               'year', 'year,id'),
    'strain_clinic_admissions': Dataset('settlement clinic admissions, fees, and strain recovery',
                                 '''SELECT id,patient,settlement,admitted_year,fee_paid,strain_before,strain_after,outcome
            FROM strain_clinic_admissions''',
                                 'admitted_year', 'admitted_year,id'),
    'crossing_bridges': Dataset('maintained crossing bridges, tolls, and structural condition',
                                '''SELECT id,settlement,bridge_kind,toll_fee,condition_pct,tolls_collected_total,status,updated_year
            FROM crossing_bridges''',
                                'updated_year', 'updated_year,id'),
    'watch_alarms': Dataset('perimeter watch alarms and guard response outcomes',
                            '''SELECT id,settlement,year,signal_kind,severity,outcome
            FROM watch_alarms''',
                            'year', 'year,id'),
    'textile_batches': Dataset('artisan dye, textile, and protective robe batches',
                               '''SELECT id,settlement,weaver,year,item_kind,dye_tint,units_made,quality_grade
            FROM textile_batches''',
                               'year', 'year,id'),
    'cuisine_batches': Dataset('spirit-grain cuisine, tea blend, and ration batches',
                               '''SELECT id,settlement,cook,year,dish_kind,ingredient_state,portions_made,quality_grade,shelf_years
            FROM cuisine_batches''',
                               'year', 'year,id'),
    'divination_logs': Dataset('verified divination readings and observed hazard signals',
                               '''SELECT id,settlement,diviner,year,omen_kind,observed_signal,confidence_pct,outcome
            FROM divination_logs''',
                               'year', 'year,id'),
    'translation_editions': Dataset('scripture translation editions and dialect drift',
                                    '''SELECT id,settlement,translator,source_copy_id,year,source_dialect,target_dialect,fidelity_pct,drift_status
            FROM translation_editions''',
                                    'year', 'year,id'),
    'tribunal_rulings': Dataset('magistrate tribunal rulings and restitution verdicts',
                                '''SELECT id,settlement,magistrate,offense_id,year,dispute_kind,restitution,verdict
            FROM institutional_tribunal_rulings''',
                                'year', 'year,id'),
    'music_performances': Dataset('musical troupe performances, repertoire styles, and patronage',
                                  '''SELECT id,settlement,performer,year,style,festival_linked,attendance,patronage,quality_grade
            FROM music_performances''',
                                  'year', 'year,id'),
    'formation_calibrations': Dataset('formation anchor calibration passes and harmonic drift',
                                      '''SELECT id,settlement,engineer,formation_id,year,drift_before,drift_after,outcome
            FROM formation_calibrations''',
                                      'year', 'year,id'),
    'guild_auction_lots': Dataset('settlement guild auction lots, reserve prices, and clearing outcomes',
                                  '''SELECT id,settlement,auctioneer,year,lot_kind,reserve_price,hammer_price,outcome
            FROM guild_auction_lots''',
                                  'year', 'year,id'),
    'ruin_expeditions': Dataset('ruin expedition dispatches and recovered relic counts',
                                '''SELECT id,settlement,leader,stratum_id,year,crew_size,relic_units,outcome
            FROM ruin_expeditions''',
                                'year', 'year,id'),
    'boundary_inspections': Dataset('territorial boundary marker inspections and encroachment audits',
                                    '''SELECT id,settlement,surveyor,year,marker_zone,upkeep_spent,status
            FROM boundary_inspections''',
                                    'year', 'year,id'),
    'talisman_qa_tests': Dataset('talisman QA discharge tests and stability outcomes',
                                 '''SELECT id,settlement,tester,batch_id,year,stability_pct,outcome
            FROM talisman_qa_tests''',
                                 'year', 'year,id'),
    'pill_trials': Dataset('alchemy furnace dosage trials and impurity audits',
                           '''SELECT id,settlement,alchemist,batch_id,year,yield_count,impurity_pct,outcome
            FROM pill_trials''',
                           'year', 'year,id'),
    'ferry_crossings': Dataset('river ferry crossings, passenger counts, and fare revenue',
                               '''SELECT id,settlement,ferryman,year,passengers,fare_revenue,status
            FROM ferry_crossings''',
                               'year', 'year,id'),
    'orphan_placements': Dataset('orphan ward placements, stipends, and transition outcomes',
                                 '''SELECT id,settlement,caretaker,year,ward_kind,stipend,outcome
            FROM orphan_placements''',
                                 'year', 'year,id'),
    'beacon_transmissions': Dataset('signal beacon relay transmissions and visibility',
                                    '''SELECT id,settlement,keeper,year,signal_kind,hops,visibility
            FROM beacon_transmissions''',
                                    'year', 'year,id'),
    'canal_dredging_logs': Dataset('canal dredging passes, silt clearance, and maintenance spend',
                                   '''SELECT id,settlement,overseer,year,silt_cleared,cost_spent,status
            FROM canal_dredging_logs''',
                                   'year', 'year,id'),
    'artifact_appraisals': Dataset('artifact provenance appraisals and valuation verdicts',
                                   '''SELECT id,settlement,appraiser,year,item_kind,flaw_count,appraised_value,verdict
            FROM artifact_provenance_appraisals''',
                                   'year', 'year,id'),
    'night_patrol_logs': Dataset('municipal night patrol logs, incidents, and detentions',
                                 '''SELECT id,settlement,captain,year,incidents,detentions,status
            FROM night_patrol_logs''',
                                 'year', 'year,id'),
    'timber_grove_logs': Dataset('timber grove felling logs, replanting, and canopy status',
                                 '''SELECT id,settlement,forester,year,timber_cut,saplings_planted,canopy_status
            FROM timber_grove_logs''',
                                 'year', 'year,id'),
    'census_audit_logs': Dataset('civic census audits and roll discrepancy statuses',
                                 '''SELECT id,settlement,auditor,year,actual_count,reported_count,status
            FROM census_audit_logs''',
                                 'year', 'year,id'),
    'salt_batches': Dataset('salt evaporation batches, monopoly duties, and grades',
                            '''SELECT id,settlement,producer,year,units_made,duty_paid,quality_grade
            FROM salt_batches''',
                            'year', 'year,id'),
    'relic_audit_logs': Dataset('sect ancestral relic audits and seal integrity',
                                '''SELECT id,settlement,custodian,year,relic_kind,integrity_pct,upkeep_spent,status
            FROM relic_audit_logs''',
                                'year', 'year,id'),
    'paper_batches': Dataset('paper mill batches and sheet grades',
                             '''SELECT id,settlement,miller,year,sheets_made,grade
            FROM paper_batches''',
                             'year', 'year,id'),
    'guild_election_logs': Dataset('guild master election proceedings and succession outcomes',
                                   '''SELECT id,settlement,winner,year,turnout,margin,outcome
            FROM guild_election_logs''',
                                   'year', 'year,id'),
    'river_gauge_readings': Dataset('hydrological river gauge readings and alert status',
                                    '''SELECT id,settlement,observer,year,crest_cm,silt_index,alert_status
            FROM river_gauge_readings''',
                                    'year', 'year,id'),
    'archive_vault_audits': Dataset('sect archive vault preservation audits',
                                    '''SELECT id,settlement,archivist,year,volumes_checked,restoration_spent,status
            FROM archive_vault_audits''',
                                    'year', 'year,id'),
    'granary_audit_logs': Dataset('municipal granary seal inspections and spoilage audits',
                                  '''SELECT id,settlement,inspector,year,spoilage_units,status
            FROM granary_audit_logs''',
                                  'year', 'year,id'),
    'charter_review_logs': Dataset('institutional charter compliance reviews and verdicts',
                                   '''SELECT id,settlement,reviewer,year,quorum_count,verdict
            FROM charter_review_logs''',
                                   'year', 'year,id'),
    'spring_audit_logs': Dataset('spirit-spring flow audits and purity tracking',
                                 '''SELECT id,settlement,surveyor,year,flow_index,purity_pct,status
            FROM spring_audit_logs''',
                                 'year', 'year,id'),
    'dye_harvest_logs': Dataset('dye pigment harvests and supply states',
                                '''SELECT id,settlement,gatherer,year,pigment_kind,units_gathered,supply_state
            FROM dye_harvest_logs''',
                                'year', 'year,id'),
    'courier_station_logs': Dataset('post-house courier relay station readiness logs',
                                    '''SELECT id,settlement,stationmaster,year,mounts_ready,upkeep_spent,readiness
            FROM courier_station_logs''',
                                    'year', 'year,id'),
    'herb_curing_logs': Dataset('medicinal herb drying and curing batch logs',
                                '''SELECT id,settlement,herbalist,year,bundles_in,bundles_cured,status
            FROM herb_curing_logs''',
                                'year', 'year,id'),
    'tax_remittance_logs': Dataset('fiscal tax remittance receipts and arrears status',
                                   '''SELECT id,settlement,collector,year,assessed_due,amount_paid,status
            FROM tax_remittance_logs''',
                                   'year', 'year,id'),
    'levee_repair_logs': Dataset('river embankment levee inspections and repair logs',
                                 '''SELECT id,settlement,engineer,year,work_spent,status
            FROM levee_repair_logs''',
                                 'year', 'year,id'),
    'scholar_debate_logs': Dataset('scholarly colloquia and debate resolution outcomes',
                                   '''SELECT id,settlement,moderator,year,topic,attendees,outcome
            FROM scholar_debate_logs''',
                                   'year', 'year,id'),
    'tomb_watch_logs': Dataset('ancestral tomb vigils and ward integrity',
                               '''SELECT id,settlement,keeper,year,ward_pct,incense_spent,status
            FROM tomb_watch_logs''',
                               'year', 'year,id'),
    'smelting_batches': Dataset('iron smelting furnace batches and ingot grades',
                                '''SELECT id,settlement,smith,year,ingots_made,grade
            FROM smelting_batches''',
                                'year', 'year,id'),
    'almanac_editions': Dataset('annual almanac editions and accuracy statuses',
                                '''SELECT id,settlement,editor,year,copies_printed,status
            FROM almanac_editions''',
                                'year', 'year,id'),
    'granary_transfer_logs': Dataset('emergency granary relief transfers and outcomes',
                                     '''SELECT id,settlement,quartermaster,year,grain_units,outcome
            FROM granary_transfer_logs''',
                                     'year', 'year,id'),
    'pill_audit_logs': Dataset('apothecary pill-stock purity audits',
                               '''SELECT id,settlement,inspector,year,potency_pct,verdict,batch
            FROM pill_audit_logs''',
                               'year', 'year,id'),
    'warehouse_audit_logs': Dataset('merchant warehouse custody inspections and shrinkage',
                                    '''SELECT id,settlement,auditor,year,shrinkage_units,status
            FROM warehouse_audit_logs''',
                                    'year', 'year,id'),
    'drought_ration_logs': Dataset('settlement drought rationing decrees and allocation levels',
                                   '''SELECT id,settlement,magistrate,year,allocation_pct,status
            FROM drought_ration_logs''',
                                   'year', 'year,id'),
    'apprentice_exam_logs': Dataset('apprentice guild practical mastery exams',
                                    '''SELECT id,settlement,candidate,year,score,outcome
            FROM apprentice_exam_logs''',
                                    'year', 'year,id'),
    'scripture_exam_logs': Dataset('sect scripture comprehension exams',
                                   '''SELECT id,settlement,disciple,year,score,outcome
            FROM scripture_exam_logs''',
                                   'year', 'year,id'),
    'guild_fine_logs': Dataset('guild regulatory fines and collection statuses',
                               '''SELECT id,settlement,offender,year,reason,fine_amount,status
            FROM guild_fine_logs''',
                               'year', 'year,id'),
    'clinic_supply_logs': Dataset('settlement clinic medicinal supply audits',
                                  '''SELECT id,settlement,physician,year,reserve_days,status
            FROM clinic_supply_logs''',
                                  'year', 'year,id'),
    'quarry_audit_logs': Dataset('quarry face stability inspections and safety status',
                                 '''SELECT id,settlement,inspector,year,stability_pct,status
            FROM quarry_audit_logs''',
                                 'year', 'year,id'),
    'alchemy_order_logs': Dataset('sect alchemy commission orders and fulfillment status',
                                  '''SELECT id,settlement,commissioner,year,qty_ordered,qty_delivered,status
            FROM alchemy_order_logs''',
                                  'year', 'year,id'),
    'toll_audit_logs': Dataset('bridge and ferry tollbox reconciliation audits',
                               '''SELECT id,settlement,auditor,year,expected_toll,collected_toll,status
            FROM toll_audit_logs''',
                               'year', 'year,id'),
    'school_audit_logs': Dataset('academy and school attendance and funding audits',
                                 '''SELECT id,settlement,inspector,year,cohort_size,status
            FROM school_audit_logs''',
                                 'year', 'year,id'),
    'well_repair_logs': Dataset('municipal water well clearing and repair logs',
                                '''SELECT id,settlement,mason,year,cost_spent,outcome
            FROM well_repair_logs''',
                                'year', 'year,id'),
    'fire_watch_logs': Dataset('settlement fire watch patrols and blaze incidents',
                               '''SELECT id,settlement,warden,year,brigade_size,status
            FROM fire_watch_logs''',
                               'year', 'year,id'),
    'guild_audit_logs': Dataset('guild treasury solvency audits',
                                '''SELECT id,settlement,auditor,year,reserve_coin,status
            FROM guild_audit_logs''',
                                'year', 'year,id'),
    'ward_patrol_logs': Dataset('sect perimeter ward patrol logs',
                                '''SELECT id,settlement,sentry,year,ward_strength,status
            FROM ward_patrol_logs''',
                                'year', 'year,id'),
    'relief_audit_logs': Dataset('post-crisis public relief distribution audits',
                                 '''SELECT id,settlement,auditor,year,parcels_checked,status
            FROM relief_audit_logs''',
                                 'year', 'year,id'),
    'rumor_audit_logs': Dataset('rumor verification audits vs authoritative state',
                                '''SELECT id,settlement,verifier,year,claim_kind,outcome
            FROM rumor_audit_logs''',
                                'year', 'year,id'),
    'tribulation_prep_logs': Dataset('cultivator tribulation preparation checklists',
                                     '''SELECT id,settlement,cultivator,year,readiness_pct,status
            FROM tribulation_prep_logs''',
                                     'year', 'year,id'),
    'climate_audit_logs': Dataset('seasonal climate station audits and volatility ratings',
                                  '''SELECT id,settlement,observer,year,anomaly_index,volatility
            FROM climate_audit_logs''',
                                  'year', 'year,id'),
    'caravan_audit_logs': Dataset('post-journey caravan cargo audits',
                                  '''SELECT id,settlement,factor,year,intact_pct,status
            FROM caravan_audit_logs''',
                                  'year', 'year,id'),
    'karma_audit_logs': Dataset('karma and spiritual-oath compliance audits',
                                '''SELECT id,settlement,cultivator,year,burden_score,standing
            FROM karma_audit_logs''',
                                'year', 'year,id'),
    'site_audit_logs': Dataset('ruin and heritage site preservation audits',
                               '''SELECT id,settlement,warden,year,preservation_pct,status
            FROM site_audit_logs''',
                               'year', 'year,id'),
    'charity_audit_logs': Dataset('charity hall funding audits and aid counts',
                                  '''SELECT id,settlement,almoner,year,households_aided,status
            FROM charity_audit_logs''',
                                  'year', 'year,id'),
    'mint_audit_logs': Dataset('currency mint assay audits and purity ratings',
                               '''SELECT id,settlement,assayer,year,purity_pct,status
            FROM mint_audit_logs''',
                               'year', 'year,id'),
    'treaty_audit_logs': Dataset('diplomatic treaty compliance audits',
                                 '''SELECT id,settlement,envoy,year,compliance_pct,verdict
            FROM treaty_audit_logs''',
                                 'year', 'year,id'),
    'disciple_audit_logs': Dataset('sect disciple morale and retention audits',
                                   '''SELECT id,settlement,elder,year,morale_pct,status
            FROM disciple_audit_logs''',
                                   'year', 'year,id'),
    'bridge_audit_logs': Dataset('structural crossing bridge inspections',
                                 '''SELECT id,settlement,engineer,year,integrity_pct,status
            FROM bridge_audit_logs''',
                                 'year', 'year,id'),
    'lineage_audit_logs': Dataset('clan lineage hall continuity audits',
                                  '''SELECT id,settlement,steward,year,continuity_pct,status
            FROM lineage_audit_logs''',
                                  'year', 'year,id'),
    'foundation_audit_logs': Dataset('cultivator foundation integrity audits',
                                     '''SELECT id,settlement,cultivator,year,stability_pct,status
            FROM foundation_audit_logs''',
                                     'year', 'year,id'),
    'market_audit_logs': Dataset('settlement market stability and supply audits',
                                 '''SELECT id,settlement,inspector,year,stability_pct,status
            FROM market_audit_logs''',
                                 'year', 'year,id'),
    'meridian_audit_logs': Dataset('periodic meridian stability audits',
                                   '''SELECT id,settlement,cultivator,year,flow_pct,status
            FROM meridian_audit_logs''',
                                   'year', 'year,id'),
    'soil_audit_logs': Dataset('farmland soil fertility audits and blight alerts',
                               '''SELECT id,settlement,steward,year,fertility_pct,status
            FROM soil_audit_logs''',
                               'year', 'year,id'),
    'prison_audit_logs': Dataset('local detention lockup audits',
                                 '''SELECT id,settlement,jailer,year,occupancy_pct,status
            FROM prison_audit_logs''',
                                 'year', 'year,id'),
    'workshop_audit_logs': Dataset('artisan workshop throughput and backlog audits',
                                   '''SELECT id,settlement,master,year,throughput_pct,status
            FROM workshop_audit_logs''',
                                   'year', 'year,id'),
    'sparring_audit_logs': Dataset('sect sparring match safety audits',
                                   '''SELECT id,settlement,referee,year,safety_pct,status
            FROM sparring_audit_logs''',
                                   'year', 'year,id'),
    'beast_health_logs': Dataset('spirit-beast pen health and feed audits',
                                 '''SELECT id,settlement,keeper,year,vitality_pct,status
            FROM beast_health_logs''',
                                 'year', 'year,id'),
    'academy_audit_logs': Dataset('academy accreditation and standing audits',
                                  '''SELECT id,settlement,dean,year,score_pct,status
            FROM academy_audit_logs''',
                                  'year', 'year,id'),
    'dock_audit_logs': Dataset('river dock piling and mooring readiness audits',
                               '''SELECT id,settlement,harbormaster,year,readiness_pct,status
            FROM dock_audit_logs''',
                               'year', 'year,id'),
    'technique_audit_logs': Dataset('technique field reliability audits',
                                    '''SELECT id,settlement,examiner,year,reliability_pct,status
            FROM technique_audit_logs''',
                                    'year', 'year,id'),
    'storage_audit_logs': Dataset('spatial storage and containment vault seal audits',
                                  '''SELECT id,settlement,custodian,year,seal_pct,status
            FROM storage_audit_logs''',
                                  'year', 'year,id'),
    'pollution_audit_logs': Dataset('ecological pollution remediation audits',
                                    '''SELECT id,settlement,inspector,year,cleanliness_pct,status
            FROM pollution_audit_logs''',
                                    'year', 'year,id'),
    'insurance_audit_logs': Dataset('mutual insurance pool reserve and solvency audits',
                                    '''SELECT id,settlement,actuary,year,coverage_pct,status
            FROM insurance_audit_logs''',
                                    'year', 'year,id'),
    'inner_world_audits': Dataset('inner-world aperture stability audits',
                                  '''SELECT id,settlement,cultivator,year,coherence_pct,status
            FROM inner_world_audits''',
                                  'year', 'year,id'),
    'archive_integrity_logs': Dataset('historical archive cataloging and integrity audits',
                                      '''SELECT id,settlement,archivist,year,integrity_pct,status
            FROM archive_integrity_logs''',
                                      'year', 'year,id'),
    'bloodline_audit_logs': Dataset('bloodline lineage vitality audits',
                                    '''SELECT id,settlement,carrier,year,vitality_pct,status
            FROM bloodline_audit_logs''',
                                    'year', 'year,id'),
    'credit_audit_logs': Dataset('settlement credit exposure and solvency audits',
                                 '''SELECT id,settlement,auditor,year,coverage_pct,status
            FROM credit_audit_logs''',
                                 'year', 'year,id'),
    'mine_audit_logs': Dataset('ore-mine structural safety and seam yield audits',
                               '''SELECT id,settlement,inspector,year,safety_pct,status
            FROM mine_audit_logs''',
                               'year', 'year,id'),
    'clinic_audit_logs': Dataset('local clinic hygiene and triage readiness audits',
                                 '''SELECT id,settlement,physician,year,hygiene_pct,status
            FROM clinic_audit_logs''',
                                 'year', 'year,id'),
    'formation_audit_logs': Dataset('formation array power integrity and ley-line alignment audits',
                                    '''SELECT id,settlement,engineer,year,alignment_pct,status
            FROM formation_audit_logs''',
                                    'year', 'year,id'),
    'freight_audit_logs': Dataset('freight corridor capacity and manifest completion audits',
                                  '''SELECT id,settlement,factor,year,throughput_pct,status
            FROM freight_audit_logs''',
                                  'year', 'year,id'),
    'law_audit_logs': Dataset('law-enforcement backlog and judicial fairness audits',
                              '''SELECT id,settlement,magistrate,year,compliance_pct,status
            FROM law_audit_logs''',
                              'year', 'year,id'),
    'tariff_audit_logs': Dataset('trade tariff compliance and smuggling leakage audits',
                                 '''SELECT id,settlement,collector,year,collection_pct,status
            FROM tariff_audit_logs''',
                                 'year', 'year,id'),
    'alchemy_audit_logs': Dataset('alchemy furnace yield, safety, and herb-stock compliance audits',
                                  '''SELECT id,settlement,alchemist,year,purity_pct,status,furnace
            FROM alchemy_audit_logs''',
                                  'year', 'year,id'),
    'ruin_audit_logs': Dataset('ancient ruin perimeter integrity and excavation safety audits',
                               '''SELECT id,settlement,warden,year,containment_pct,status
            FROM ruin_audit_logs''',
                               'year', 'year,id'),
    'patrol_audit_logs': Dataset('night patrol coverage and perimeter watch readiness audits',
                                 '''SELECT id,settlement,captain,year,coverage_pct,status
            FROM patrol_audit_logs''',
                                 'year', 'year,id'),
    'talisman_audit_logs': Dataset('sect talisman stockpile integrity and paper-grade audits',
                                   '''SELECT id,settlement,inscriber,year,reliability_pct,status
            FROM talisman_audit_logs''',
                                   'year', 'year,id'),
    'diplomacy_audit_logs': Dataset('diplomatic envoy standing and treaty-corridor tension audits',
                                    '''SELECT id,settlement,envoy,year,goodwill_pct,status
            FROM diplomacy_audit_logs''',
                                    'year', 'year,id'),
    'artifact_audit_logs': Dataset('sect armory artifact condition and refinement upkeep audits',
                                   '''SELECT id,settlement,refiner,year,integrity_pct,status
            FROM artifact_audit_logs''',
                                   'year', 'year,id'),
    'timber_audit_logs': Dataset('timber stewardship and canopy regeneration audits',
                                 '''SELECT id,settlement,forester,year,canopy_pct,status
            FROM timber_audit_logs''',
                                 'year', 'year,id'),
    'granary_supply_logs': Dataset('regional granary reserve adequacy and relief-pipeline audits',
                                   '''SELECT id,settlement,quartermaster,year,reserve_pct,status
            FROM granary_supply_logs''',
                                   'year', 'year,id'),
    'succession_audit_logs': Dataset('institutional succession readiness and continuity audits',
                                     '''SELECT id,settlement,chronicler,year,continuity_pct,status
            FROM succession_audit_logs''',
                                     'year', 'year,id'),
    'doctrine_audit_logs': Dataset('sect doctrine orthodoxy and canon alignment audits',
                                   '''SELECT id,settlement,preceptor,year,orthodoxy_pct,status
            FROM doctrine_audit_logs''',
                                   'year', 'year,id'),
    'household_audit_logs': Dataset('household solvency, food security, and care resilience audits',
                                    '''SELECT id,settlement,steward,year,resilience_pct,status
            FROM household_audit_logs''',
                                    'year', 'year,id'),
    'waterway_audit_logs': Dataset('navigable waterway, lock, and crossing infrastructure audits',
                                   '''SELECT id,settlement,overseer,year,navigability_pct,status
            FROM waterway_audit_logs''',
                                   'year', 'year,id'),
    'seclusion_audit_logs': Dataset('sect seclusion chamber safety and spirit-qi containment audits',
                                    '''SELECT id,settlement,steward,year,safety_pct,status
            FROM seclusion_audit_logs''',
                                    'year', 'year,id'),
    'guild_charter_audit_logs': Dataset('guild charter compliance and governance standing audits',
                                        '''SELECT id,settlement,auditor,year,compliance_pct,status
            FROM guild_charter_audit_logs''',
                                        'year', 'year,id'),
    'spring_vein_audits': Dataset('subterranean spirit-vein pressure and spring purity audits',
                                  '''SELECT id,settlement,geomancer,year,vitality_pct,status
            FROM spring_vein_audits''',
                                  'year', 'year,id'),
    'relief_fund_audits': Dataset('public relief fund solvency and disbursement integrity audits',
                                  '''SELECT id,settlement,bursar,year,solvency_pct,status
            FROM relief_fund_audits''',
                                  'year', 'year,id'),
    'school_funding_audits': Dataset('local school stipend and academy endowment sufficiency audits',
                                     '''SELECT id,settlement,bursar,year,funding_pct,status
            FROM school_funding_audits''',
                                     'year', 'year,id'),
    'workshop_safety_audits': Dataset('artisan workshop furnace safety and hazard compliance audits',
                                      '''SELECT id,settlement,inspector,year,safety_pct,status
            FROM workshop_safety_audits''',
                                      'year', 'year,id'),
    'scripture_vault_audits': Dataset('sect scripture vault preservation and copy-lineage audits',
                                      '''SELECT id,settlement,librarian,year,preservation_pct,status
            FROM scripture_vault_audits''',
                                      'year', 'year,id'),
    'river_bank_audits': Dataset('river embankment erosion and flood-control stability audits',
                                 '''SELECT id,settlement,engineer,year,stability_pct,status
            FROM river_bank_audits''',
                                 'year', 'year,id'),
    'courier_audit_logs': Dataset('courier relay timeliness and post-network continuity audits',
                                  '''SELECT id,settlement,postmaster,year,reliability_pct,status
            FROM courier_audit_logs''',
                                  'year', 'year,id'),
    'mint_reserve_audits': Dataset('mint bullion backing and local coinage reserve audits',
                                   '''SELECT id,settlement,assayer,year,backing_pct,status
            FROM mint_reserve_audits''',
                                   'year', 'year,id'),
    'cadastral_audit_logs': Dataset('cadastral land-registry accuracy and parcel-title audits',
                                    '''SELECT id,settlement,surveyor,year,accuracy_pct,status
            FROM cadastral_audit_logs''',
                                    'year', 'year,id'),
    'herb_garden_audits': Dataset('sect spirit-herb terrace vitality and blight containment audits',
                                  '''SELECT id,settlement,herbalist,year,vitality_pct,status
            FROM herb_garden_audits''',
                                  'year', 'year,id'),
    'festival_audit_logs': Dataset('seasonal festival vitality and civic-morale observance audits',
                                   '''SELECT id,settlement,curator,year,observance_pct,status
            FROM festival_audit_logs''',
                                   'year', 'year,id'),
    'auction_audit_logs': Dataset('guild auction fairness, reserve compliance, and settlement audits',
                                  '''SELECT id,settlement,auditor,year,integrity_pct,status
            FROM auction_audit_logs''',
                                  'year', 'year,id'),
    'climate_station_audits': Dataset('climate observation station calibration and forecast audits',
                                      '''SELECT id,settlement,observer,year,calibration_pct,status
            FROM climate_station_audits''',
                                      'year', 'year,id'),
    'pill_vault_audits': Dataset('sect medicinal pill vault sealing and potency-retention audits',
                                 '''SELECT id,settlement,apothecary,year,retention_pct,status
            FROM pill_vault_audits''',
                                 'year', 'year,id'),
    'orphanage_audit_logs': Dataset('orphanage ward placement quality and caretaker sufficiency audits',
                                    '''SELECT id,settlement,matron,year,care_pct,status
            FROM orphanage_audit_logs''',
                                    'year', 'year,id'),
    'salt_reserve_audits': Dataset('salt monopoly reserve integrity and warehouse storage audits',
                                   '''SELECT id,settlement,factor,year,integrity_pct,status
            FROM salt_reserve_audits''',
                                   'year', 'year,id'),
    'tomb_audit_logs': Dataset('ancestral tomb seal integrity and spirit-residue containment audits',
                               '''SELECT id,settlement,warden,year,seal_pct,status
            FROM tomb_audit_logs''',
                               'year', 'year,id'),
    'boundary_post_audits': Dataset('border post staffing, marker upkeep, and encroachment audits',
                                    '''SELECT id,settlement,captain,year,readiness_pct,status
            FROM boundary_post_audits''',
                                    'year', 'year,id'),
    'market_orders': Dataset('buy and sell orders, fills, expiry and residual currency escrow',
                              'SELECT * FROM market_orders', 'year', 'year,id'),
    'market_order_events': Dataset('dated order placement, settlement and refund receipts',
                                    'SELECT * FROM market_order_events', 'year', 'year,id'),
    'market_sell_lots': Dataset('exclusive sell-order physical custody and eventual release',
                                'SELECT * FROM market_sell_lots', 'held_year', 'held_year,order_id,lot'),
    'auction_material_custody': Dataset('actual ownership of purchased material lots',
                                        'SELECT * FROM auction_material_custody', 'acquired_year', 'acquired_year,auction'),
    'private_material_owners': Dataset('current private material title after actual inheritance',
                                        'SELECT * FROM current_private_material_owners', 'acquired_year', 'acquired_year,custody'),
    'auction_material_title_events': Dataset('material title succession, civic fallback and exhaustion',
                                              'SELECT * FROM auction_material_title_events', 'year', 'year,id'),
    'auction_material_listings': Dataset('physical quantities and private seller authorization at listing',
                                        '''SELECT l.*,a.opened_year FROM auction_material_listings l
                                           JOIN auction_escrow_lots a ON a.id=l.auction''','opened_year','opened_year,auction'),
    'material_storage_decay_periods': Dataset('actual annual storage decay by custody and lot',
                                               'SELECT * FROM material_storage_decay_periods','year','year,lot'),
    'material_source_outputs': Dataset('actual dated producer output and allocation to physical or aggregate inventory',
                                     'SELECT * FROM material_source_outputs','year','year,source_table,source_id'),
    'habitat_disturbance_inputs': Dataset('actual initial disturbance used by each annual species habitat computation',
                                        'SELECT * FROM habitat_disturbance_inputs','year','year,settlement,species'),
    'market_delivery_contracts': Dataset('actual shipment commitments, pending goods escrow, delivery payments and loss refunds',
                                      '''SELECT d.*,c.year,c.material,c.seller_site,c.buyer_site,c.quantity,c.unit_price,c.tariff,
                                       m.status,m.delivered_qty,m.spoiled_qty,m.eta_year FROM market_delivery_contracts d
                                       JOIN market_clearings c ON c.id=d.clearing JOIN freight_manifests m ON m.id=d.manifest''',
                                      'year','year,clearing'),
    'spatial_freight_manifest_links': Dataset('actual physical freight routed through finite spatial corridor capacity',
                                         '''SELECT l.*,f.status,f.delivered_qty,f.spoiled_qty FROM spatial_freight_manifest_links l
                                            JOIN freight_manifests f ON f.id=l.manifest''','year','year,manifest'),
    'spatial_corridor_periods': Dataset('annual spatial route capacity and actual upkeep payment',
                                        'SELECT * FROM spatial_corridor_periods','year','year,corridor'),
    'spiritual_roots': Dataset('recorded innate spiritual roots and parent sources',
                              'SELECT * FROM spiritual_roots', 'recorded_year', 'recorded_year,person'),
    'root_observations': Dataset('fallible dated spiritual-root tests and disclosure metadata',
                                '''SELECT * FROM (SELECT o.*,coalesce(a.disclosed,1) AS disclosed,a.instrument_quality
                                   FROM root_observations o LEFT JOIN root_observation_access a ON a.observation=o.id)''',
                                'year', 'year,id'),
}

# Preserve historical export names; the renamed datasets retain the same public
# columns and now target their unambiguous schema rather than a different table.
for _old, _new in {
    'inner_worlds': 'inner_world_apertures', 'research_projects': 'research_team_projects',
    'talisman_batches': 'talisman_charge_batches', 'scriptorium_copies': 'physical_scriptorium_copies',
    'clinic_admissions': 'strain_clinic_admissions',
}.items():
    DATASETS.setdefault(_old, DATASETS[_new])


def query_specification(dataset, start, end):
    """Query specification.

    Parameters: dataset, start, end.
    """
    fields = []
    args = []
    if dataset.reviewed_year is None and (start is not None or end is not None):
        raise ValueError('This snapshot dataset has no year field; omit year filters.')
    if start is not None:
        fields.append(f'{dataset.reviewed_year}>=?')
        args.append(start)
    if end is not None:
        fields.append(f'{dataset.reviewed_year}<=?')
        args.append(end)
    # Base filters are part of the fixed catalog. Parenthesize them before
    # adding year predicates so OR-based filters keep their scope.
    base, separator, constraint = dataset.select.partition(' WHERE ')
    if separator:
        fields.insert(0, f'({constraint})')
    filtered = base + (' WHERE ' + ' AND '.join(fields) if fields else '')
    return filtered + ' ORDER BY ' + dataset.order, args


def csv_cell(value):
    """Csv cell.

    Parameters: value.
    """
    if isinstance(value, str) and value[:1] in ('=', '+', '-', '@', '\t', '\r'):
        return "'" + value
    return value


def write_csv(destination, columns, rows):
    """Write csv.

    Parameters: destination, columns, rows.
    """
    writer = csv.writer(destination)
    writer.writerow(columns)
    count = 0
    for values in rows:
        writer.writerow(map(csv_cell, values))
        count += 1
    return count


def write_json(destination, columns, rows):
    """Write json.

    Parameters: destination, columns, rows.
    """
    count = 0
    for values in rows:
        destination.write(json.dumps(dict(zip(columns, values)), ensure_ascii=False) + '\n')
        count += 1
    return count


WRITERS = {'.csv': write_csv, '.jsonl': write_json}


def output(world, name, destination, start=None, end=None):
    """Output.

    Parameters: world, name, destination, start, end.
    """
    descriptor = DATASETS.get(name)
    target = Path(destination).expanduser()
    select = WRITERS.get(target.suffix.lower())
    if descriptor is None or select is None:
        raise ValueError('Choose a listed dataset and a .csv or .jsonl destination.')
    if start is not None and end is not None and start > end:
        raise ValueError('The start year must not follow the end year.')
    query, args = query_specification(descriptor, start, end)
    char_set = 'utf-8-sig' if target.suffix.lower() == '.csv' else 'utf-8'
    try:
        with target.open('x', encoding=char_set, newline='') as stream, world.db:
            world.db.execute('BEGIN')
            cursor = world.db.execute(query, args)
            columns = [column[0] for column in cursor.description]
            count = select(stream, columns, cursor)
    except FileExistsError as error:
        raise ValueError('Refusing to overwrite an existing report.') from error
    except OSError as error:
        raise ValueError(f'Unable to write report: {error}') from error
    print(f'Exported {count:,} rows to {target.resolve()}')


def command(world, args):
    """Command.

    Parameters: world, args.
    """
    if not args:
        for key, dataset in DATASETS.items():
            print(f'{key} | {dataset.description}')
        return
    if not 2 <= len(args) <= 4:
        raise ValueError('Use export DATASET PATH [FROM_YEAR] [TO_YEAR].')
    output(world, args[0], args[1], int(args[2]) if len(args) > 2 else None,
           int(args[3]) if len(args) > 3 else None)
