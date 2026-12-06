# Mandate of Eternity v0.0.3

An offline cultivation world simulator for Windows with an interactive command line and individual SQLite records for living and deceased inhabitants. Requires Python 3.10 or newer with SQLite 3.35 or newer. No additional packages or API keys are needed.

## Start a world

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

Use the actual path to your save and a fresh destination filename. Subsequent sessions use `python mandate.py continued.db`. v0.0.1 and v0.0.2 saves retain people, IDs, family trees and recorded history. Living people are assigned a settlement at the saved year. Recorded geography starts at that point. Opening a legacy save directly upgrades it in place.

## Explore

| Command | Result |
|---|---|
| `advance 10` | Simulate ten years |
| `stats`, `social` | Population, cultivation, settlements and social statistics |
| `map`, `settlement 1` | Settlement grid, terrain, qi, food, and a settlement's last 15 annual records |
| `person 42`, `knowledge 42`, `plan 42` | Gifts, home, memberships, techniques, and the current plan |
| `techniques`, `techniques 2`, `technique 1` | Technique catalog, variants, manuscripts, living holders and loss year |
| `organizations`, `organization 1` | Browse clans and sects or inspect a group's leader and members |
| `chronicle --kind technique_invented --from 5` | Search inventions since year 5 |
| `chronicle "shortage" --to 50 --page 2` | Text search and paginate matching events |
| `history 42`, `chronicle --person 42`, `event 123` | Search person-linked history and inspect an event |
| `search Lin Tian --page 2` | Find people by name |
| `descendants 42 5`, `ancestors 42 5` | Browse recorded family generations |
| `personality 42`, `relationships 42`, `decisions 42` | Inspect social behavior and reasoning |
| `logging on`, `logging off` | Switch between full social logging and significant decisions only |
| `help`, `quit` | Show commands or close the world |

## Simulation

- Settlements have finite agricultural capacity and store food between years. Weather and crop failures affect harvests. Nearby settlements send food relief when they have reserves. Shortfalls constrain births, can cause deaths, and can prompt young adults without dependent children to move. Births are paired locally with maternal recovery time and limits tied to settlement capacity and the child cohort.
- People retain individual ancestry and inherit roots, aptitude and rare gifts with chances of mutation. Dao bones speed cultivation and study. Spirit physiques enable compatible cultivation without a root. Local qi and mastered techniques affect advancement.
- Techniques have discoverers, affinities, power, difficulty and parent techniques. Local teachers and organization manuscripts transmit actual knowledge to individuals. Living holders retain it and archives preserve it for a limited period. The loss of the last living practitioner and accessible manuscript ends a technique's circulation. Past holders remain visible to the observer.
- Clans recruit around surnames and pass membership from mothers to newborns. Sects recruit cultivators and knowledgeable practitioners. Groups can replace a deceased leader, dissolve, and preserve manuscripts accessible to members at their settlement.
- A bounded group of NPCs makes persistent plans per settlement. They can pursue affiliation, seek local instruction, practice, copy a manuscript, or research in stages. Food shortages can interrupt research. The existing periodic social decisions use local encounter pools and can retain relationships across settlements.

Population stability over centuries and performance at multi-million scale need benchmarking in this version. The economy models food and relief, with fixed settlement sites and simple annual movement. NPC planning, institutions and cultivation are early implementations. Founders still have unknown pre-start ancestry. See ROADMAP.md for the remaining design.

For unattended command-line advancement while the program is open, use `python mandate.py trial.db --advance 10 --batch`. For the repository checks, run `python -m unittest discover -s tests -v`.
