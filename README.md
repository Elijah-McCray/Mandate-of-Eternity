# Mandate of Eternity

An offline cultivation world simulator. Advance the world year by year and explore its people, settlements, guilds, sects, and techniques.

## Run

Install Python 3.10+ with SQLite 3.35+, then double-click `Launch.cmd`. It opens the local `world.db` save or creates a world if none exists.

For a smaller new world, run this from the project folder with an unused filename:

```powershell
python mandate.py trial.db --new --population 10000 --preset cultivation
```

In the simulator, type `help` for commands, `stats` for a world summary, or `advance 1` to advance a year.
