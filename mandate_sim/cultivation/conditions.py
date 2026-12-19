"""Fictional spiritual burdens and a shared observer registry for retained cases."""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows


SCHEMA = """
CREATE TABLE spiritual_conditions(
    id INTEGER PRIMARY KEY, person INTEGER NOT NULL REFERENCES people(id),
    family TEXT NOT NULL, structure TEXT NOT NULL, onset INTEGER NOT NULL, reviewed INTEGER NOT NULL,
    burden INTEGER NOT NULL CHECK(burden BETWEEN 0 AND 100),
    threshold INTEGER NOT NULL CHECK(threshold BETWEEN 1 AND 100),
    annual_decay INTEGER NOT NULL CHECK(annual_decay BETWEEN 0 AND 100),
    ended INTEGER, outcome TEXT, CHECK((ended IS NULL)=(outcome IS NULL))
);
CREATE UNIQUE INDEX active_spiritual_condition ON spiritual_conditions(person,family,structure)
    WHERE ended IS NULL;
CREATE INDEX spiritual_history ON spiritual_conditions(person,onset DESC,id DESC);
CREATE TABLE spiritual_condition_changes(
    id INTEGER PRIMARY KEY, condition_id INTEGER NOT NULL REFERENCES spiritual_conditions(id),
    year INTEGER NOT NULL, prior INTEGER NOT NULL, current INTEGER NOT NULL,
    source_type TEXT NOT NULL, source_id INTEGER NOT NULL, reason TEXT NOT NULL,
    CHECK(prior BETWEEN 0 AND 100 AND current BETWEEN 0 AND 100)
);
CREATE INDEX condition_sources ON spiritual_condition_changes(condition_id,year DESC,id DESC);
CREATE TABLE tonic_responses(
    person INTEGER NOT NULL, year INTEGER NOT NULL, formula TEXT NOT NULL,
    tolerance INTEGER NOT NULL CHECK(tolerance BETWEEN 0 AND 100),
    resistance INTEGER NOT NULL CHECK(resistance BETWEEN 0 AND 100),
    nominal INTEGER NOT NULL, delivered INTEGER NOT NULL CHECK(delivered BETWEEN 1 AND nominal),
    residue INTEGER NOT NULL CHECK(residue>=0), condition_id INTEGER REFERENCES spiritual_conditions(id),
    PRIMARY KEY(person,year), FOREIGN KEY(person,year) REFERENCES tonic_consumption(person,year)
);
CREATE INDEX prior_tonic_responses ON tonic_responses(person,formula,year DESC);
CREATE VIEW condition_registry AS
    SELECT 'ordinary' category,id,person,illness name,'ordinary health' structure,began onset,
        NULL burden,NULL threshold,resolved ended,outcome FROM illness_episodes
    UNION ALL SELECT 'spiritual',id,person,family,structure,onset,burden,threshold,ended,outcome
        FROM spiritual_conditions;
"""


@dataclass(frozen=True)
class Definition:
    """Definition data and behavior."""
    structure: str
    threshold: int
    decay: int
    signal: str
    method: str
    effect: str


FAMILIES = {
    'tonic haze': Definition('refined pool', 24, 2, 'clouded resonance', 'clear circulation', 'purity'),
    'discordant echo': Definition('channel lattice', 20, 3, 'irregular flow', 'align channels', 'throughput'),
    'overload scar': Definition('foundation', 30, 0, 'irregular flow', 'mend structure', 'stability'),
    'method interference': Definition('method imprint', 18, 4, 'clouded resonance', 'quiet rehearsal', 'mastery'),
}


def change(db, person, year, family, delta, source, identity, reason):
    """Change.

    Parameters: db, person, year, family, delta, source, identity, reason.
    """
    definition = FAMILIES[family]
    row = db.execute("""SELECT
        id,
        burden,
        reviewed
    FROM spiritual_conditions
        WHERE person=? AND family=? AND structure=? AND ended IS NULL""",
                     (person, family, definition.structure)).fetchone()
    if not row:
        if delta <= 0:
            return None
        condition = db.execute("""INSERT INTO spiritual_conditions
            (person,family,structure,onset,reviewed,burden,threshold,annual_decay)
            VALUES(?,?,?,?,?,0,?,?)""", (person, family, definition.structure, year, year,
                                         definition.threshold, definition.decay)).lastrowid
        prior = 0
    else:
        condition, prior, reviewed = row
        if year < reviewed:
            raise ValueError('Condition change predates the last observation')
    current = max(0, min(100, prior + delta))
    if current != prior:
        db.execute("""UPDATE spiritual_conditions SET burden=?,reviewed=?,ended=?,outcome=?
            WHERE id=?""", (current, year, year if current == 0 else None,
                            'cleared' if current == 0 else None, condition))
        db.execute("""INSERT INTO spiritual_condition_changes
            (condition_id,year,prior,current,source_type,source_id,reason)
            VALUES(?,?,?,?,?,?,?)""", (condition, year, prior, current, source, identity, reason))
    return condition


def decay(db, year):
    """Decay.

    Parameters: db, year.
    """
    db.execute("""UPDATE spiritual_conditions SET ended=?,outcome='life ended'
        WHERE ended IS NULL AND EXISTS(SELECT 1 FROM people p WHERE p.id=person AND p.death IS NOT NULL)""",
               (year,))
    rows = db.execute("""SELECT
        id,
        person,
        family,
        reviewed,
        annual_decay
    FROM spiritual_conditions
        WHERE ended IS NULL AND annual_decay>0 AND reviewed<? ORDER BY id""", (year,)).fetchall()
    for condition, person, family, previous, rate in rows:
        change(db, person, year, family, -rate * (year - previous), 'elapsed years', year,
               f'{year-previous} years of natural dissipation')


def penalty(db, person, family):
    """Penalty.

    Parameters: db, person, family.
    """
    row = db.execute("""SELECT
        burden,
        threshold
    FROM spiritual_conditions
        WHERE person=? AND family=? AND ended IS NULL""", (person, family)).fetchone()
    if not row or row[0] < row[1]:
        return 0
    return 1 + (row[0] - row[1]) // 8


def consume(db, person, year, batch, formula, quality, nominal):
    # Response is computed from this person's own earlier, actually consumed lots.
    """Consume.

    Parameters: db, person, year, batch, formula, quality, nominal.
    """
    prior = db.execute("""SELECT
        r.year,
        r.tolerance
    FROM tonic_responses r
        WHERE r.person=? AND r.formula=? ORDER BY r.year DESC LIMIT 1""",
                       (person, formula)).fetchone()
    tolerance = max(0, prior[1] - 3 * (year - prior[0])) if prior else 0
    bone, physique, control = db.execute("""SELECT p.bone,p.physique,coalesce(f.control,20)
        FROM people p LEFT JOIN foundation_structures f ON f.person=p.id WHERE p.id=?""",
                                         (person,)).fetchone()
    resistance = min(65, 10 * bone + 8 * physique + control // 4)
    burden = penalty(db, person, 'tonic haze')
    delivered = max(1, nominal * (100 - tolerance) // 100 - burden // 2)
    residue = max(1, (6 + (100 - quality) // 6 + nominal // 3) * (100 - resistance) // 100)
    db.execute('INSERT INTO tonic_consumption VALUES(?,?,?,?)', (person, year, batch, delivered))
    condition = change(db, person, year, 'tonic haze', residue, 'tonic batch', batch, formula)
    db.execute('INSERT INTO tonic_responses VALUES(?,?,?,?,?,?,?,?,?)',
               (person, year, formula, min(90, tolerance + 22), resistance, nominal, delivered, residue, condition))
    db.execute('UPDATE people SET progress=progress+? WHERE id=?', (delivered, person))
    return delivered


def practice(db, year, person, method, stress):
    """Practice.

    Parameters: db, year, person, method, stress.
    """
    row = db.execute("""SELECT
        id,
        loss,
        law
    FROM ambient_exchanges WHERE person=? AND year=?
        AND use_kind='ordinary practice'""", (person, year)).fetchone()
    if row and row[2] == 'elemental dissonance' and row[1]:
        change(db, person, year, 'discordant echo', min(
            12, 3 + row[1]), 'ambient exchange', row[0], row[2])
    if method is None:
        return
    previous = db.execute("""SELECT
        a.technique,
        t.affinity,
        n.affinity
    FROM ordinary_practice a
        JOIN techniques t ON t.id=a.technique JOIN techniques n ON n.id=?
        WHERE a.person=? AND a.year<? AND a.outcome='practiced' AND a.technique IS NOT NULL
        ORDER BY a.year DESC LIMIT 1""", (method, person, year)).fetchone()
    if previous and previous[0] != method and previous[1] and previous[2] and previous[1] != previous[2]:
        change(db, person, year, 'method interference', 12 + stress // 10, 'technique', method,
               f'adapting from technique #{previous[0]}')


def inspect(db, person, page=1):
    """Inspect.

    Parameters: db, person, page.
    """
    for row in page_rows(db, """SELECT category,id,name,structure,onset,burden,threshold,ended,outcome
        FROM condition_registry WHERE person=? ORDER BY onset DESC,category,id DESC""", (person,), page):
        category, identity, name, structure, began, burden, threshold, ended, outcome = row
        state = f'{outcome} in {ended}' if ended is not None else 'active'
        print(f'{category} #{identity} | {name} | {structure} | began {began} | {state}')
        if category == 'spiritual':
            print(f'  Burden {burden} | threshold {threshold} | affected {FAMILIES[name].effect}')


def history(db, identity, page=1):
    """History.

    Parameters: db, identity, page.
    """
    for year, prior, current, source, ref, reason in page_rows(db, """SELECT year,prior,current,
        source_type,source_id,reason FROM spiritual_condition_changes WHERE condition_id=?
        ORDER BY year DESC,id DESC""", (identity,), page):
        print(f'{year} | {prior} -> {current} | {source} #{ref} | {reason}')


def doses(db, person, page=1):
    """Doses.

    Parameters: db, person, page.
    """
    for row in page_rows(db, """SELECT c.year,c.batch,b.formula,c.progress,r.nominal,r.tolerance,
        r.resistance,r.residue,r.condition_id FROM tonic_consumption c
        JOIN alchemy_batches b ON b.id=c.batch LEFT JOIN tonic_responses r
        ON r.person=c.person AND r.year=c.year WHERE c.person=? ORDER BY c.year DESC""", (person,), page):
        year, batch, formula, gain, nominal, tolerance, resistance, residue, condition = row
        print(f'{year} | batch #{batch} | {formula} | progress +{gain}')
        if nominal is not None:
            print(f'  Nominal {nominal} | tolerance after use {tolerance} | resistance {resistance}')
            print(f'  Residue {residue} | spiritual condition #{condition}')
