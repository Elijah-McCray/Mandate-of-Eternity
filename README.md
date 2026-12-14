# Mandate of Eternity

An offline cultivation world simulator. Advance the world year by year and explore its people, settlements, guilds, sects, and techniques.

## Run

Install Python 3.10+ with SQLite 3.35+, then double-click `Launch.cmd`. It opens the local `world.db` save or creates a world if none exists.

For a smaller new world, run this from the project folder with an unused filename:

```powershell
python mandate.py trial.db --new --population 10000 --preset cultivation
```

In the simulator, type `help` for commands, `stats` for a world summary, or `advance 1` to advance a year. `advance-days N` moves the event clock within the current year and resolves scheduled events; annual population, cultivation, and institution phases still run only when you use `advance`.

The observer supports filtered directories such as `people --realm 2 --busy --page 1`, `people --technique 4 --min-mastery 30`, and `towns --shortage`. `expertise PERSON_ID PAGE` and `skilled SETTLEMENT_ID all PAGE` page vocational history and rankings. `alchemy all 2` and `talismans all 2` show later pages of batch history, including inputs, uses, and expired stock. `residue-custody ORGANIZATION_ID PAGE` lists stored spiritual residues. Use `watch metrics` to list watchable conditions, such as open supply requests, illness load, disasters, forecast error, and stock nearing expiry.

Research records now include dated access evidence for sect lectures, public archives, restricted vaults, and private/sect-sponsored discipleships; repeatable alchemy and talisman experiments tied to their batch inputs and later uses; descriptive clinical studies tied to treated illness outcomes; observational herb ecology reviews tied to annual harvest records; and geomantic formation studies linking surveyed site fit to recorded operations. These studies preserve the distinction between recorded association and causal proof. Local notices for spirit sites, ruins, lost techniques, and infrastructure failures enter the existing town-news courier network. `stats` reports current research and exploration leads; `watch metrics` can track notice counts and undelivered couriers globally or by settlement. Use `news SETTLEMENT_ID [PAGE]` to inspect notices, expiry years, event links, and retelling lineage.

Cultivation practice now records the strongest known technique selected each year, its mastery and form measurements, the progress it contributed, and strain passed into the cultivator's foundation. Active time reservations prevent overlapping annual practice. `technique-form TECHNIQUE_ID` includes the recorded practice history.

Public service recipes are compiled before commissioning. Revisions retain their parent chain, ingredient bills are checked against known stock sources, and invalid designs are recorded and withheld from production. Each design revision snapshots its reusable tool requirement; settlement tools are held for active orders and returned on delivery, failure or interruption. Use `design DESIGN_ID` to inspect a recipe and its compiler history; watches can track held equipment globally or per settlement.
Resolved observatory forecasts now seed local research comparing predicted moisture and temperature with recorded climate. Studies preserve forecast confidence, prior-year basis and the recorded conjunction snapshot, while treating results as calibration evidence rather than proof of celestial weather causes.

Institution-backed research teams pay a configurable public coin cost for each active research season. `stats` and `watch metrics` report spending and unfunded seasons; `setting research-season-cost VALUE` adjusts the seasonal cost.
