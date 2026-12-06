# Mandate of Eternity v0.0.4

An offline cultivation world simulator for Windows with an interactive command line and individual SQLite records for living and deceased inhabitants. Requires Python 3.10 or newer with SQLite 3.35 or newer. No additional packages or API keys are needed.

## Start a world

The launcher and `mandate.py` stay in this folder. Simulation source is grouped under `mandate_sim/`: `world` for geography, `population` for households and demographics, `cultivation` for techniques and spiritual systems, `institutions` for clans, sects and government, `economy` for production and trade, `society` for NPC behavior, `emergencies` for disaster response, and `tools` for archives, reports and diagnostics.

Double-click **Launch.cmd** to open `world.db` in the release folder. The first launch creates a cultivation world with 1,000,000 individuals. For a smaller world or a different start, open Command Prompt in the release folder:

```cmd
python mandate.py trial.db --new --population 10000 --seed 42 --preset dawn
python mandate.py trial.db
```

Use `py -3` in place of `python` if needed. The available presets are `dawn` (cultivation must be discovered), `mortals` (common training is available, with no starting cultivators), and `cultivation` (some founders have already reached Qi Refining). Use an unused filename for every new world. An annual step commits as a unit. Ctrl+C returns to the last completed year.

## Continue an older save

Close the older simulator first. Use `--from-save` to make a new SQLite copy and upgrade the copy:

```cmd
python mandate.py continued.db --from-save "H:\Mandate of Eternity\old-world.db"
```

Use the actual path to your save and a fresh destination filename. Subsequent sessions use `python mandate.py continued.db`. v0.0.1 through v0.0.3 saves retain people, IDs, family trees and recorded history. v0.0.1 and v0.0.2 inhabitants receive settlement assignments at the saved year. Households, economic records, apprenticeships and health records begin after upgrade. Opening a legacy save directly upgrades it in place.

## Explore

| Command | Result |
|---|---|
| `advance 10` | Simulate ten years |
| `stats`, `social` | Population, cultivation, settlements and social statistics |
| `map`, `settlement 1` | Settlement grid, terrain, qi, food, and a settlement's last 15 annual records |
| `household 1` | Partnership, children, steward, movements, savings and estate |
| `economy 1`, `health 1`, `apprenticeships 1` | Settlement workforce, markets, health reports and mentors |
| `artifacts`, `artifact 1` | Cultivation implements and their provenance |
| `council 1`, `frontier` | Town elections, regional pacts and surveyed settlement sites |
| `herbs 1`, `alchemy` | Wild herbs, medicine preparation, treatment and sect tonics |
| `sites`, `expeditions`, `expedition 1` | Explore spirit sites and follow expedition teams |
| `cases`, `caravans`, `caravan 1` | Council mediation, restitution and multi-town freight |
| `climate 1` | Local conditions, harvest forecasts and damage from severe weather |
| `sect 1`, `clan 1` | Sect trials and ranks, or clan branches and aid |
| `bloodlines`, `lineage 42 Verdant Pulse`, `paths` | Spiritual marks, inheritance and rootless cultivation |
| `tribulation 42` | Inspect breakthrough preparation, odds, rolls, and strain |
| `formations 1`, `talismans` | Sect formations, maintenance, and consumable expedition scripts |
| `visitors`, `visitor 1`, `settings` | Upper-realm visitors, audiences, and adjustable world rules |
| `fauna 1` | Spirit habitats, named beasts, and materials for crafting |
| `buildings 1` | Town construction, maintenance, and civic facilities |
| `housing 1`, `evacuations 1` | Lodging capacity, residential projects, and disaster placements |
| `news 1` | Public notices, where they originated, and how confidently they are reported |
| `water 1`, `farms 1`, `finance 1`, `workshops 1` | Irrigation, crop rotation, civic credit, and craft supply chains |
| `festivals 1` | Recurring traditions, civic cohesion, and festival history |
| `schools 1`, `care 42` | Education records and household care placements |
| `appeals`, `leagues`, `league 1` | Cross-town legal review, regional leagues and shared finances |
| `elections 1` | Town candidates, policy platforms, and representative election totals |
| `roads 1`, `guilds 1`, `market 1` | Route conditions, professional guilds, and local goods prices |
| `audit full`, `backup "branch.db"`, `compare "branch.db"` | Verify a world, save a branch, or compare snapshots |
| `export`, `export census census.csv 0 100` | List datasets or export CSV and JSON Lines reports |
| `journeys`, `journeys 42` | Pilgrimages, travel delays and methods learned from distant teachers |
| `annals --town 1`, `annals "guild" --topic person/42`, `annals-index` | Search indexed public history or advance a large archive's index |
| `profile`, `profile 2` | Inspect database size or measure the phases of annual steps |
| `welfare 1` | Elder stipends and actual payments |
| `rites 1` | Prepared communal rites, attendance, and results |
| `aspirations 42` | Long-term personal goals and progress toward them |
| `philosophies 1` | Local schools of thought and their communities |
| `dao 42` | Seclusion sessions, insights, and realized domains |
| `eras`, `kinship 42 57 5`, `household-history 42` | World eras, shared ancestors, and care history |
| `ruins`, `ruin 1` | Survey clues and recoverable relics |
| `oaths 42`, `people --town 1 --realm 2`, `towns --shortage` | Personal obligations and filtered directories |
| `emergencies` | Shortages, emergency grain purchases, and shelter grants |
| `library 1` | Public technique folios and their usable lifetimes |
| `envoys`, `showcases`, `partnerships 42` | Diplomatic missions, ranked cultivation demonstrations, and household transitions |
| `disciples 42`, `life 42`, `memorials` | Mentorship records, biographies, and noteworthy lives |
| `moves 42`, `migration 1` | Individual moves, employment offers, and settlement migration totals |
| `demographics pyramid`, `demographics town 1 50`, `demographics deaths` | Age structure, settlement trends and mortality causes |
| `expertise 42`, `skilled 1 artisan` | Individual craft experience and skilled local workers |
| `atlas water`, `atlas pressure 0 0 8` | Watersheds, population pressure, terrain and league maps |
| `blocs 1`, `rivalries`, `sect-council 1`, `accords` | Civic budgets, sect disputes and offices, league summits, and active treaties |
| `sect-treasury 1` | Sect donations, civic grants, scholarships, and compact loans |
| `home-trades 1`, `household-goods 42`, `working-loans 1` | Household shops, procurement contracts, domestic supplies, and working capital |
| `trade-fairs 1` | Festival stalls, sales, and rents from neighboring towns |
| `meridians 42`, `senses 42`, `regimen 42`, `spirit-well 1` | Qi channels, spiritual observations, training plans, and town reserves |
| `technique-form 1` | Technique composition, stability and scholar revisions |
| `spirit-companion 42` | Bonds with named beasts that can aid recovery and expeditions |
| `estate 42`, `dynasty 1`, `past-life 42`, `caches 1` | Wills, clan pedigrees, past-life memories, and sealed inheritances |
| `hall-study 1` | Clan-backed schooling under named tutors and records of the ancestors taught |
| `river-trade 1`, `grain-bank 1`, `warehouse 1`, `ferries 1` | Waterborne cargo, emergency grain, depot stock, and ferry capacity |
| `watch metrics`, `watch add population >= 10000`, `advance-until 1 40` | Watch a threshold and advance until it triggers or the year limit is reached |
| `person 42`, `knowledge 42`, `plan 42` | Gifts, home, memberships, techniques, and the current plan |
| `techniques`, `techniques 2`, `technique 1` | Technique catalog, variants, manuscripts, living holders and loss year |
| `organizations`, `organization 1` | Browse clans and sects or inspect a group's leader and members |
| `chronicle --kind technique_invented --from 5` | Search inventions since year 5 |
| `chronicle "shortage" --to 50 --page 2` | Text search and paginate matching events |
| `history 42`, `chronicle --person 42`, `event 123` | Search person-linked history and inspect an event |
| `search Lin Tian --page 2` | Find people by name |
| `descendants 42 5`, `ancestors 42 5` | Browse recorded family generations |
| `personality 42`, `relationships 42`, `decisions 42` | Inspect social behavior and reasoning |
| `memories 42 57` | View the recent events person 42 recalls about person 57 |
| `bonds 42` | Inspect persistent friends, rivals and sworn companions |
| `logging on`, `logging off` | Switch between full social logging and significant decisions only |
| `help`, `quit` | Show commands or close the world |

## Simulation

### Households, industry and public health

- New births use persistent partnerships. The engine avoids pairing recorded close relatives. Children belong to their household until adulthood. Households can move together, choose a surviving steward and leave savings to descendants. Some inherited savings can seed a later household.
- Settlements classify residents into six professions. Miners and artisans supply ore and tools. Merchants move materials between neighboring settlements. Households earn wages and contribute tax. Towns use their treasury and tools to maintain projects that raise agricultural capacity.
- Apprentices train under individual mentors. Moving apart or losing a mentor interrupts training. Qualification changes the apprentice's recorded profession and improves household earnings. Healers reduce food-shortage and illness mortality. Illness episodes affect work and cultivation while active.
- Sects can commission an artisan to forge or repair a cultivation implement, spending local materials. Compatible owners gain extra progress at the cost of durability. Birth records and sect succession help determine what happens to an artifact when its owner dies.
- Social decisions can recall up to six recent significant encounters with a participant. Positive memories improve cooperation. Memories of being betrayed increase caution, with forgiveness affecting how quickly that caution fades.

### Cultivation, geography and organizations

- Councils choose leaders and prioritize grain storage, roads, clinics or workshops. Trade and food relief can build regional pacts. Towns with sufficient supplies can send whole households to found new settlements.
- Wild herbs regrow and can be harvested for medicine. Sects brew tonics for eligible cultivators.
- Sect teams return from spirit sites with supplies or inscriptions of lost techniques. Expeditions progress through departure, survey and return.
- Freight travels across allied settlements. Buyers reserve funds, sellers reserve cargo, and disrupted contracts return both after repeated delays. Councils can hear claims about betrayed agreements and collect restitution.

- Settlements have finite agricultural capacity and store food between years. Weather and crop failures affect harvests. Nearby settlements send food relief when they have reserves. Shortfalls constrain births, can cause deaths, and can prompt young adults without dependent children to move. Births are paired locally with maternal recovery time and limits tied to settlement capacity and the child cohort.
- People retain individual ancestry and inherit roots, aptitude and rare gifts with chances of mutation. Dao bones speed cultivation and study. Spirit physiques enable compatible cultivation without a root. Local qi and mastered techniques affect advancement.
- Techniques have discoverers, affinities, power, difficulty and parent techniques. Local teachers and organization manuscripts transmit actual knowledge to individuals. Living holders retain it and archives preserve it for a limited period. The loss of the last living practitioner and accessible manuscript ends a technique's circulation. Past holders remain visible to the observer.
- Clans recruit around surnames and pass membership from mothers to newborns. Sects recruit cultivators and knowledgeable practitioners. Groups can replace a deceased leader, dissolve, and preserve manuscripts accessible to members at their settlement.
- A bounded group of NPCs makes persistent plans per settlement. They can pursue affiliation, seek local instruction, practice, copy a manuscript, or research in stages. Food shortages can interrupt research. The existing periodic social decisions use local encounter pools and can retain relationships across settlements.

Population stability over centuries and performance at multi-million scale need benchmarking. Illness, education, migration, institutions and cultivation are annual abstractions. Founders still have unknown pre-start ancestry. See ROADMAP.md for the remaining design.

For unattended command-line advancement while the program is open, use `python mandate.py trial.db --advance 10 --batch`. For the repository checks, run `python -m unittest discover -s tests -v`.
