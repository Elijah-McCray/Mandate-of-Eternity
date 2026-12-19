"""Inspectable technique composition, inherited forms, and controlled refinements."""

from dataclasses import dataclass

from mandate_sim.world.civilization import record
from mandate_sim.society.society import rng_for


SCHEMA = """
CREATE TABLE technique_forms(
    technique INTEGER PRIMARY KEY REFERENCES techniques(id),
    breathing TEXT NOT NULL, circulation TEXT NOT NULL, concentration TEXT NOT NULL,
    coherence INTEGER NOT NULL CHECK(coherence BETWEEN 0 AND 100),
    efficiency INTEGER NOT NULL CHECK(efficiency BETWEEN 0 AND 100),
    strain INTEGER NOT NULL CHECK(strain BETWEEN 0 AND 100),
    recorded INTEGER NOT NULL
);
CREATE TABLE form_reviews(
    id INTEGER PRIMARY KEY, technique INTEGER NOT NULL REFERENCES technique_forms(technique),
    scholar INTEGER NOT NULL REFERENCES people(id), year INTEGER NOT NULL,
    coherence_before INTEGER NOT NULL, coherence_after INTEGER NOT NULL, note TEXT NOT NULL,
    UNIQUE(technique,year)
);
"""

PRACTICE_SCHEMA = """
CREATE TABLE technique_practice_years(
    person INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    technique INTEGER NOT NULL REFERENCES techniques(id),
    root INTEGER NOT NULL,
    progress_gain INTEGER NOT NULL CHECK(progress_gain>0),
    mastery INTEGER NOT NULL CHECK(mastery BETWEEN 0 AND 100),
    power INTEGER NOT NULL CHECK(power>=0),
    coherence INTEGER NOT NULL CHECK(coherence BETWEEN 0 AND 100),
    efficiency INTEGER NOT NULL CHECK(efficiency BETWEEN 0 AND 100),
    form_strain INTEGER NOT NULL CHECK(form_strain BETWEEN 0 AND 100),
    foundation_strain INTEGER NOT NULL CHECK(foundation_strain>=0),
    applied INTEGER NOT NULL DEFAULT 0 CHECK(applied IN (0,1)),
    PRIMARY KEY(person,year)
);
CREATE INDEX technique_practice_history ON technique_practice_years(technique,year DESC,person);
"""


@dataclass(frozen=True)
class Part:
    """Part data and behavior."""
    title: str
    tension: int
    flow: int
    affinity: tuple


BREATHING = (
    Part('even intervals', 6, 12, (0, 2, 3)),
    Part('held pauses', 14, 15, (1, 5, 7)),
    Part('rising count', 19, 20, (4, 6, 8)),
    Part('returning count', 10, 14, (0, 3, 7)),
)
CHANNELS = (
    Part('single ring', 7, 10, (0, 1, 5)),
    Part('paired loops', 12, 15, (2, 3, 8)),
    Part('rising spiral', 18, 23, (4, 6, 9)),
    Part('descending spiral', 13, 17, (1, 5, 7)),
)
FOCUS = (
    Part('fixed point', 6, 11, (0, 1, 7)),
    Part('flowing image', 13, 19, (2, 3, 8)),
    Part('alternating marks', 18, 17, (4, 6, 9)),
    Part('rooted posture', 8, 12, (0, 2, 5)),
)
FORMULA = (BREATHING, CHANNELS, FOCUS)
PARTS = {entry.title: entry for group in FORMULA for entry in group}


def prefer(group, affinity, rng):
    """Prefer.

    Parameters: group, affinity, rng.
    """
    matching = [part for part in group if affinity in part.affinity]
    return rng.choice(matching if matching and rng.randrange(4) else group)


def scores(pieces, affinity, power, difficulty):
    """Scores.

    Parameters: pieces, affinity, power, difficulty.
    """
    compatible = sum(affinity in part.affinity for part in pieces)
    tension = sum(part.tension for part in pieces)
    flow = sum(part.flow for part in pieces)
    coherence = max(12, min(98, 54 + compatible * 13 - abs(tension - difficulty) // 2))
    efficiency = max(10, min(98, flow + compatible * 6 + power // 2))
    strain = max(4, min(95, tension + power // 3 - compatible * 6))
    return coherence, efficiency, strain


def build(db, year, seed, identity, parent, affinity, power, difficulty):
    """Build.

    Parameters: db, year, seed, identity, parent, affinity, power, difficulty.
    """
    rng = rng_for(seed, 'method-form', identity)
    origin = db.execute('SELECT breathing,circulation,concentration FROM technique_forms WHERE technique=?',
                        (parent,)).fetchone() if parent else None
    if origin:
        parts = [PARTS[name] for name in origin]
        changed = rng.randrange(len(parts))
        alternatives = [part for part in FORMULA[changed] if part != parts[changed]]
        parts[changed] = prefer(alternatives, affinity, rng)
    else:
        parts = [prefer(group, affinity, rng) for group in FORMULA]
    coherence, efficiency, strain = scores(parts, affinity, power, difficulty)
    db.execute('INSERT INTO technique_forms VALUES(?,?,?,?,?,?,?,?)',
               (identity, *(part.title for part in parts), coherence, efficiency, strain, year))
    return coherence


def register(world, year):
    """Register.

    Parameters: world, year.
    """
    db = world.db
    seed = int(world.meta('seed'))
    methods = db.execute('''SELECT
        t.id,
        t.parent,
        t.affinity,
        t.power,
        t.difficulty
    FROM techniques t
        WHERE NOT EXISTS(SELECT 1 FROM technique_forms q WHERE q.technique=t.id) ORDER BY t.id''').fetchall()
    for method in methods:
        build(db, year, seed, *method)


def reviews(world, year):
    """Reviews.

    Parameters: world, year.
    """
    db = world.db
    seed = int(world.meta('seed'))
    rows = db.execute('''SELECT
        f.technique,
        f.coherence,
        f.strain,
        k.person,
        k.mastery,
        p.comprehension
    FROM technique_forms f
        JOIN techniques t ON t.id=f.technique JOIN knowledge k ON k.technique=f.technique JOIN people p ON p.id=k.person
        WHERE f.coherence<96 AND k.mastery>=72 AND p.comprehension>=67 AND p.death IS NULL
            AND t.lost_year IS NULL AND (f.technique+?)%3=0
            AND NOT EXISTS (SELECT 1 FROM form_reviews r WHERE r.technique=f.technique AND r.year>=?-4)
        ORDER BY f.technique,k.mastery+p.comprehension DESC,k.person''', (year, year)).fetchall()
    used = set()
    for technique, coherence, strain, pid, mastery, skill in rows:
        if technique in used:
            continue
        used.add(technique)
        rng = rng_for(seed, 'form-review', technique, pid, year)
        if rng.randrange(100) >= min(86, (mastery + skill) // 2):
            continue
        amount = min(7, (mastery + skill) // 29)
        revised = min(100, coherence + amount)
        db.execute('UPDATE technique_forms SET coherence=?,strain=max(0,strain-?) WHERE technique=?',
                   (revised, min(strain, amount // 2), technique))
        db.execute('''INSERT INTO form_reviews(technique,scholar,year,coherence_before,coherence_after,note)
            VALUES(?,?,?,?,?,?)''', (technique, pid, year, coherence, revised, 'reconciled the breathing count and circulation'))
        record(db, year, 'technique_form_reviewed', pid,
               f'Revised form of technique #{technique}: coherence {coherence} to {revised}')


def inspect(db, technique):
    """Inspect.

    Parameters: db, technique.
    """
    form = db.execute('''SELECT
        breathing,
        circulation,
        concentration,
        coherence,
        efficiency,
        strain
    FROM technique_forms WHERE technique=?''', (technique,)).fetchone()
    if not form:
        print('No recorded composition for that technique.')
        return
    breath, channel, focus, coherence, efficiency, strain = form
    print(
        f'Technique #{technique} | breathing: {breath} | circulation: {channel} | concentration: {focus}')
    print(f'Coherence {coherence} | efficiency {efficiency} | strain {strain}')
    for year, pid, old, new, note in db.execute('''SELECT
        year,
        scholar,
        coherence_before,
        coherence_after,
        note
    FROM form_reviews WHERE technique=? ORDER BY year DESC LIMIT 10''', (technique,)):
        print(f'  Year {year} | person #{pid} | {old} to {new} | {note}')
    for year, person, mastery, power, root, coherence, efficiency, strain, gain, stress in db.execute('''SELECT
        year,
        person,
        mastery,
        power,
        root,
        coherence,
        efficiency,
        form_strain,
        progress_gain,
        foundation_strain
    FROM technique_practice_years WHERE technique=? ORDER BY year DESC,person LIMIT 15''', (technique,)):
        print(f'  Practice year {year} | person #{person} | mastery {mastery} | root {root} | power {power} | '
              f'form {coherence}/{efficiency}/{strain} | progress +{gain} | foundation strain +{stress}')
