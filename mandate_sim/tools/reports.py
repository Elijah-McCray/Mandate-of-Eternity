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
}


def query_specification(dataset, start, end):
    """Query specification.

    Parameters: dataset, start, end.
    """
    fields = []
    args = []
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
