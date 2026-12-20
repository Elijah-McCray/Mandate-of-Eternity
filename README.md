# Mandate of Eternity

An offline cultivation world simulator. Advance the world year by year and explore its people, settlements, guilds, sects, and techniques.

## Run

Install Python 3.10+ with SQLite 3.35+, then double-click `Launch.cmd`. It opens the local `world.db` save or creates a world if none exists. In an interactive terminal, the navigable world explorer is the default. No additional package is required.

For a smaller new world, run this from the project folder with an unused filename:

```powershell
python mandate.py trial.db --new --population 10000 --preset cultivation
```

In the explorer, enter numbered choices to open categories, records, and their related entities. Use `b` to return one level, `h` to return home, `q` to quit, `n`/`p` to page, `/text` to search, and `s` to sort record lists. The cultivation menu has a realm census that drills down to living or deceased individuals. The organization menu lists sects/clans and their members, leadership, treasury-related inspectors and linked records. Every installed SQLite table and view is accessible from **All stored simulation records**, including systems with no bespoke display. Relationships declared by database foreign keys can be followed in both directions; historical records are displayed only where actually retained.

The directory additionally supports `g` (go to a page), `i` (open an exact ID within the current scope), `f` (search a chosen field), `e` (add an exact filter), and `c` (clear your additional filters). Named-record search covers installed record types that have a `name` column. Person screens offer categorized cultivation, cognitive, family, labor and institutional inspectors, plus explicit realm and lifespan watches. Sect screens include living members by cultivation realm, council, treasury, vault, instruction, and research. Rankings can be drilled into individual records; comparisons show two stored records side by side. Bookmarks currently last only for the open explorer session. Use **Find populated related records** to discover linked history and activities without listing empty relationships; this explicit scan can take time in large worlds.

Select **Classic command prompt** from the explorer to use the original commands (`quit` returns to the explorer). You can also launch directly into the original interface with `python mandate.py trial.db --classic`, or force the menu with `--explorer`. Batch mode and piped classic commands retain their original behavior. In classic mode, type `help` for commands, `stats` for a world summary, or `advance 1` to advance a year. `advance-days N` moves the event clock within the current year and resolves scheduled events; annual population, cultivation, and institution phases still run only when you use `advance`.

Opening an older save can automatically upgrade its schema, which may take considerable time for very large worlds. To try the current simulator without upgrading the original, branch the save into an unused filename with `python mandate.py trial.db --from-save world.db`. For a quick first run, prefer a fresh small world.

`site-apprenticeships SETTLEMENT_ID [PAGE]` lists local education apprenticeships, while `apprenticeships [PAGE]` lists artisan contracts. `caravan-journeys` lists live caravan journeys (inspect one with `caravan ID`), while `caravans [PAGE]` lists merchant caravan records. `technique-knowledge PERSON_ID` shows personal technique holdings; `knowledge PERSON_ID [PAGE]` shows their provenance.

The observer supports filtered directories such as `people --realm 2 --busy --page 1`, `people --technique 4 --min-mastery 30`, and `towns --shortage`. `expertise PERSON_ID PAGE` and `skilled SETTLEMENT_ID all PAGE` page vocational history and rankings. `alchemy all 2` and `talismans all 2` show later pages of batch history, including inputs, uses, and expired stock. `residue-custody ORGANIZATION_ID PAGE` lists stored spiritual residues. Use `watch metrics` to list watchable conditions, such as open supply requests, illness load, disasters, forecast error, and stock nearing expiry.

Research records now include dated access evidence for sect lectures, public archives, restricted vaults, and private/sect-sponsored discipleships; repeatable alchemy and talisman experiments tied to their batch inputs and later uses; descriptive clinical studies tied to treated illness outcomes; observational herb ecology reviews tied to annual harvest records; and geomantic formation studies linking surveyed site fit to recorded operations. These studies preserve the distinction between recorded association and causal proof. Local notices for spirit sites, ruins, lost techniques, and infrastructure failures enter the existing town-news courier network. `stats` reports current research and exploration leads; `watch metrics` can track notice counts and undelivered couriers globally or by settlement. Use `news SETTLEMENT_ID [PAGE]` to inspect notices, expiry years, event links, and retelling lineage.

Cultivation practice now records the strongest known technique selected each year, its mastery and form measurements, the progress it contributed, and strain passed into the cultivator's foundation. Active time reservations prevent overlapping annual practice. `technique-form TECHNIQUE_ID` includes the recorded practice history.

Public service recipes are compiled before commissioning. Revisions retain their parent chain, ingredient bills are checked against known stock sources, and invalid designs are recorded and withheld from production. Each design revision snapshots its reusable tool requirement; settlement tools are held for active orders and returned on delivery, failure or interruption. Use `design DESIGN_ID` to inspect a recipe and its compiler history; watches can track held equipment globally or per settlement.
Resolved observatory forecasts now seed local research comparing predicted moisture and temperature with recorded climate. Studies preserve forecast confidence, prior-year basis and the recorded conjunction snapshot, while treating results as calibration evidence rather than proof of celestial weather causes.
Annual spirit-habitat records now preserve local qi, pollution, hazard, shortage, resident and infrastructure conditions around population growth, losses and naturally shed materials; pollution and settlement pressure contribute to habitat disturbance. Stressed populations can migrate to adjacent suitable habitats while conserving headcount. Beast-derived material has an opening balance plus dated shedding, overflow and artifact-use movements; older artifact uses are labeled reconstructed. Habitat studies and the paginated `fauna SITE PAGE` view expose the records, and audits reconcile stock and migration provenance.

Co-located Glass Lynxes prey on Jade Stags, and Cloud Cranes prey on Amber Carp while also competing for shared forage. Their annual population inputs, pressure, and growth effects appear in fauna inspection, research, observer metrics, and audits. Awakened spirit beasts also cultivate through habitat qi, advancing through four stages that improve strength, vitality, and longevity; habitat studies count their stage advances and label unrecoverable older records unknown. Artifacts used in cultivation accumulate dated resonance and progress from unattuned to resonant, bonded, and living-treasure stages; inspect an artifact to see its stage and cultivation lineage.

Institution-backed research teams pay a configurable public coin cost for each active research season. `stats` and `watch metrics` report spending and unfunded seasons; `setting research-season-cost VALUE` adjusts the seasonal cost.

Professional beast keepers now gain experience through care. Use `husbandry SITE PAGE`, `symbiosis SITE PAGE`, and `beast-discipline BEAST PAGE` to inspect care, dispersal, recruitment and nonhuman specialties. Skilled sky pathfinders can assist bonded expeditions.

Archives now track regional scripts, translation, calligraphic editions and scripture annotations. Use `written-language PERSON PAGE`, `calligraphy PERSON PAGE`, and `scripture PERSON PAGE` for records. Commissioned food, textiles and instruments can be consumed at civic festivals when local stock is available.
Additional observer commands include `mortal-anchors PERSON [PAGE]`, `life-chapters PERSON [PAGE]`, `gift-expression PERSON [PAGE]`, `cosmic-tides SITE [PAGE]`, and `local-chronicle SITE [PAGE]`.

World settings can be saved and applied atomically with `profile save NAME` and `profile apply NAME`. Use `profile show NAME`, `profile import NAME FILE`, or `profile export NAME FILE` to inspect or exchange validated JSON profiles. Exports require a new file.
Further observer queries include `spiritual-anatomy PERSON`, `energy-ledger PERSON [PAGE]`, `inner-world PERSON [PAGE]`, `intentions PERSON [PAGE]`, `ruin-layers RUIN`, and `archaeology RUIN`. Use `queries` for the registered command list.

Decision advice defaults to local scoring. Setting `decision-broker` to 1 replays recorded advice and falls back to local scoring. Setting it to 2 also permits an explicitly registered Python adapter to supply bounded score adjustments. No external provider is configured by default.
