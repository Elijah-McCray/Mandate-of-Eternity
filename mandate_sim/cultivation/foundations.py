"""Structural costs and consolidation layered on the existing realm ladder."""

from dataclasses import dataclass

from mandate_sim.runtime import scheduler, tasks
from mandate_sim.cultivation import conditions, structure_work
from mandate_sim.society.society import rng_for
from mandate_sim.world.civilization import record

SCHEMA = """
CREATE TABLE foundation_structures(
    person INTEGER PRIMARY KEY REFERENCES cultivation_foundations(person),
    design TEXT NOT NULL,
    revision INTEGER NOT NULL,
    built INTEGER NOT NULL,
    realm INTEGER NOT NULL,
    integrity INTEGER NOT NULL CHECK(integrity BETWEEN 0 AND 100),
    control INTEGER NOT NULL CHECK(control BETWEEN 0 AND 100),
    capacity INTEGER NOT NULL CHECK(capacity BETWEEN 1 AND 200),
    defects INTEGER NOT NULL CHECK(defects BETWEEN 0 AND 100),
    phase TEXT NOT NULL CHECK(phase IN ('transformed','unstable','stabilizing','established','damaged')),
    remaining INTEGER NOT NULL CHECK(remaining>=0),
    peak INTEGER NOT NULL CHECK(peak>=realm),
    arrears INTEGER NOT NULL DEFAULT 0 CHECK(arrears>=0),
    reviewed INTEGER NOT NULL,
    decision TEXT NOT NULL
);
CREATE INDEX structures_by_phase ON foundation_structures(phase,person);
CREATE TABLE foundation_history(
    id INTEGER PRIMARY KEY,
    person INTEGER NOT NULL REFERENCES foundation_structures(person),
    year INTEGER NOT NULL,
    design TEXT NOT NULL,
    realm INTEGER NOT NULL,
    phase TEXT NOT NULL,
    integrity INTEGER NOT NULL,
    control INTEGER NOT NULL,
    capacity INTEGER NOT NULL,
    defects INTEGER NOT NULL,
    remaining INTEGER NOT NULL,
    reason TEXT NOT NULL
);
CREATE INDEX structure_history ON foundation_history(person,year DESC,id DESC);
CREATE TABLE trial_costs(
    attempt INTEGER PRIMARY KEY REFERENCES breakthrough_attempts(id),
    design TEXT NOT NULL,
    required_progress INTEGER NOT NULL,
    trial_load INTEGER NOT NULL,
    preparation_years INTEGER NOT NULL,
    instability INTEGER NOT NULL,
    inner_pressure INTEGER NOT NULL
);
CREATE TABLE foundation_life_constraints(
    id INTEGER PRIMARY KEY,
    person INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    foundation TEXT NOT NULL,
    upkeep_due INTEGER NOT NULL CHECK(upkeep_due>=0),
    household_budget INTEGER REFERENCES household_budgets(id),
    household_paid INTEGER NOT NULL CHECK(household_paid>=0),
    household_debt INTEGER NOT NULL CHECK(household_debt>=0),
    dependents INTEGER NOT NULL CHECK(dependents>=0),
    years_remaining INTEGER NOT NULL,
    consequence TEXT NOT NULL,
    UNIQUE(person,year)
);
CREATE INDEX foundation_life_constraint_history
    ON foundation_life_constraints(person,year DESC,id DESC);
"""

# Kept separately so old saves receive this additive table even though the
# original foundation feature was installed long ago.
LIFE_CONSTRAINT_SCHEMA = """
CREATE TABLE IF NOT EXISTS foundation_life_constraints(
    id INTEGER PRIMARY KEY,
    person INTEGER NOT NULL REFERENCES people(id), year INTEGER NOT NULL,
    foundation TEXT NOT NULL, upkeep_due INTEGER NOT NULL CHECK(upkeep_due>=0),
    household_budget INTEGER REFERENCES household_budgets(id),
    household_paid INTEGER NOT NULL CHECK(household_paid>=0),
    household_debt INTEGER NOT NULL CHECK(household_debt>=0),
    dependents INTEGER NOT NULL CHECK(dependents>=0), years_remaining INTEGER NOT NULL,
    consequence TEXT NOT NULL, UNIQUE(person,year)
);
CREATE INDEX IF NOT EXISTS foundation_life_constraint_history
    ON foundation_life_constraints(person,year DESC,id DESC);
"""

SUPPORT_SCHEMA = """
CREATE TABLE foundation_supports(
    person INTEGER PRIMARY KEY REFERENCES foundation_structures(person),
    artifact INTEGER REFERENCES artifacts(id), formation INTEGER REFERENCES formations(id),
    bound INTEGER NOT NULL, lost INTEGER,
    CHECK((artifact IS NULL)<>(formation IS NULL))
);
CREATE TABLE foundation_support_changes(
    id INTEGER PRIMARY KEY, person INTEGER NOT NULL REFERENCES foundation_structures(person),
    year INTEGER NOT NULL, state TEXT NOT NULL, reason TEXT NOT NULL
);
CREATE INDEX foundation_support_history ON foundation_support_changes(person,year DESC,id);
"""

CHOICE_SCHEMA = """
CREATE TABLE foundation_choice_options(
    person INTEGER NOT NULL REFERENCES foundation_structures(person), year INTEGER NOT NULL,
    design TEXT NOT NULL, eligible INTEGER NOT NULL CHECK(eligible IN (0,1)),
    benefit INTEGER, burden INTEGER, score INTEGER, reason TEXT NOT NULL,
    selected INTEGER NOT NULL CHECK(selected IN (0,1)), PRIMARY KEY(person,year,design),
    CHECK((eligible=1)=(score IS NOT NULL)), CHECK(selected<=eligible)
);
CREATE UNIQUE INDEX chosen_foundation_option ON foundation_choice_options(person,year) WHERE selected=1;
"""


@dataclass(frozen=True)
class Design:
    """Design data and behavior."""
    name: str
    capacity: int
    complexity: int
    upkeep: int
    recovery: int
    ceiling: int
    revision: int = 1
    family: str = ''


def design_for(db, name):
    """Design for.

    Parameters: db, name.
    """
    from mandate_sim.cultivation import architecture_research

    return architecture_research.design(db, name)


DESIGNS = {d.name: d for d in (
    Design('empty', 65, 80, 0, 1, 3),
    Design('balanced', 100, 100, 1, 2, 4),
    Design('layered', 135, 110, 2, 3, 4),
    Design('intent aligned', 108, 115, 1, 2, 4),
    Design('hereditary resonance', 122, 108, 2, 2, 4),
    Design('mixed lattice', 145, 120, 3, 4, 4),
    Design('dual reservoir', 118, 113, 2, 3, 4),
    Design('formation lattice', 130, 118, 3, 3, 4),
    Design('external vessel', 125, 110, 1, 3, 4),
    Design('living foundation', 110, 105, 2, 2, 4),
    Design('Dao vessel', 150, 125, 3, 4, 10),
)}


@dataclass(frozen=True)
class Gate:
    """Gate data and behavior."""
    progress: int
    load: int
    preparation: int
    instability: int
    reason: str = ''


def history(db, person, year, reason):
    """History.

    Parameters: db, person, year, reason.
    """
    db.execute("""
        INSERT INTO foundation_history(person,year,design,realm,phase,integrity,
            control,capacity,defects,remaining,reason)
        SELECT person,?,design,realm,phase,integrity,control,capacity,defects,remaining,?
        FROM foundation_structures WHERE person=?
    """, (year, reason, person))


def choose(realm, left, ambition, control, qi, gifted, insight, diversity, support=None, evaluations=None,
           household_pressure=0):
    """Choose.

    Parameters: realm, left, ambition, control, qi, gifted, insight, diversity, support, evaluations.
    """
    support = support or {}
    choices = []
    for design in DESIGNS.values():
        blocked = None
        if realm > design.ceiling:
            blocked = 'realm ceiling'
        elif design.name == 'Dao vessel' and realm < 4:
            blocked = 'requires Nascent Soul or higher'
        elif design.name == 'hereditary resonance' and not gifted:
            blocked = 'no inherited support'
        elif design.name == 'intent aligned' and insight < 25:
            blocked = 'insufficient insight'
        elif design.name == 'mixed lattice' and diversity < 2:
            blocked = 'insufficient diversity'
        elif design.name == 'dual reservoir' and support.get('channels', 0) < 2:
            blocked = 'requires two channels'
        elif design.name == 'formation lattice' and (not support.get('formation') or control < 55):
            blocked = 'requires formation and control'
        elif design.name == 'external vessel' and not support.get('artifact'):
            blocked = 'requires external support'
        elif design.name == 'living foundation' and qi < 60:
            blocked = 'insufficient local energy'
        if blocked:
            if evaluations is not None:
                evaluations.append((design.name, 0, None, None, None, blocked))
            continue
        benefit = design.capacity * (ambition + control) // 200
        burden = design.upkeep * (6 + max(0, 60 - qi) // 3)
        # A complicated foundation is a recurring claim on a finite household,
        # not merely an abstract cultivation preference.  Pressure is derived
        # from actual recorded savings/debt and dependents below.
        burden += design.upkeep * household_pressure
        burden += max(0, design.complexity - control - 40)
        burden += design.recovery * max(0, 25 - left)
        if design.name == 'intent aligned':
            benefit += insight // 3
        if design.name == 'hereditary resonance':
            benefit += 12
        if design.name == 'mixed lattice':
            benefit += min(20, diversity * 5)
        if design.name == 'balanced':
            benefit += 10
        if design.name == 'dual reservoir':
            benefit += diversity * 4
        if design.name == 'formation lattice':
            benefit += control // 4
        if design.name == 'external vessel':
            benefit += max(0, 60 - qi) // 2
        if design.name == 'living foundation':
            benefit += max(0, qi - 60) // 3
        choices.append((benefit - burden, design.name))
        if evaluations is not None:
            evaluations.append((design.name, 1, benefit, burden, benefit - burden, 'available'))
    score, name = max(choices)
    reason = (f'{left} years remaining, local qi {qi}, control {control}, '
              f'ambition {ambition}, household pressure {household_pressure}, net preference {score}')
    return DESIGNS[name], reason


def household_context(db, person):
    """Return actual household capacity and care commitments for a practitioner.

    The cultivation system is allowed to see only a budget which names the
    practitioner as its head.  It never manufactures a household account for
    an unattached wanderer just to make a design look costly.
    """
    budget = db.execute("""SELECT id,savings,debt,solvency FROM household_budgets
        WHERE head_person=?""", (person,)).fetchone()
    dependents = db.execute("""SELECT count(*) FROM household_members hm
        JOIN households h ON h.id=hm.household
        WHERE h.steward=? AND hm.departed IS NULL AND hm.person<>?""", (person, person)).fetchone()[0]
    if not budget:
        return None, 0, 0, 'unattached', 0, dependents
    bid, savings, debt, solvency = budget
    pressure = min(8, debt // 5 + dependents * 2 + (3 if solvency == 'distressed' else 1 if solvency == 'tight' else 0)
                   + (2 if savings < 6 else 0))
    return bid, savings, debt, solvency, pressure, dependents


def record_life_constraint(db, person, year, name, upkeep, left, *, paid=0, debt=0,
                           budget=None, dependents=0, consequence='recorded'):
    """Retain the real household side of a foundation decision or upkeep."""
    db.execute("""INSERT OR REPLACE INTO foundation_life_constraints(
        person,year,foundation,upkeep_due,household_budget,household_paid,
        household_debt,dependents,years_remaining,consequence)
        VALUES(?,?,?,?,?,?,?,?,?,?)""",
        (person, year, name, upkeep, budget, paid, debt, dependents, left, consequence))


def available_support(db, person):
    """Available support.

    Parameters: db, person.
    """
    return dict(
        channels=db.execute('SELECT count(*) FROM qi_channels WHERE person=? AND injury<15',
                            (person,)).fetchone()[0],
        artifact=db.execute("""SELECT id FROM artifacts WHERE owner=? AND lost IS NULL AND durability>=40
            ORDER BY quality DESC,id LIMIT 1""", (person,)).fetchone(),
        formation=db.execute("""SELECT f.id FROM formations f JOIN people p ON p.home=f.settlement
            WHERE p.id=? AND f.retired IS NULL AND f.integrity>=50 ORDER BY f.integrity DESC,f.id LIMIT 1""",
                             (person,)).fetchone(),
    )


def bind_support(db, person, year, design, support):
    """Bind support.

    Parameters: db, person, year, design, support.
    """
    key = {'external vessel': 'artifact', 'formation lattice': 'formation'}.get(design)
    if not key:
        return
    identity = support[key][0]
    db.execute('INSERT INTO foundation_supports(person,artifact,formation,bound) VALUES(?,?,?,?)',
               (person, identity if key == 'artifact' else None, identity if key == 'formation' else None, year))
    db.execute('INSERT INTO foundation_support_changes(person,year,state,reason) VALUES(?,?,?,?)',
               (person, year, 'bound', f'{key} #{identity}'))


def support_status(db, person):
    """Support status.

    Parameters: db, person.
    """
    return db.execute("""SELECT s.artifact,s.formation,s.lost,
        EXISTS(SELECT 1 FROM artifacts a WHERE a.id=s.artifact AND a.owner=s.person
            AND a.lost IS NULL AND a.durability>=40),
        EXISTS(SELECT 1 FROM formations f JOIN people p ON p.home=f.settlement
            WHERE f.id=s.formation AND p.id=s.person AND f.retired IS NULL AND f.integrity>=50)
        FROM foundation_supports s WHERE s.person=?""", (person,)).fetchone()


def support_available(db, person, year):
    """Support available.

    Parameters: db, person, year.
    """
    row = support_status(db, person)
    if not row:
        return True
    artifact, formation, lost, has_artifact, has_formation = row
    available = bool(has_artifact if artifact is not None else has_formation)
    if not available and lost is None:
        db.execute('UPDATE foundation_supports SET lost=? WHERE person=?', (year, person))
        db.execute('INSERT INTO foundation_support_changes(person,year,state,reason) VALUES(?,?,?,?)',
                   (person, year, 'lost', 'bound support unavailable'))
    elif available and lost is not None:
        db.execute('UPDATE foundation_supports SET lost=NULL WHERE person=?', (person,))
        db.execute('INSERT INTO foundation_support_changes(person,year,state,reason) VALUES(?,?,?,?)',
                   (person, year, 'restored', 'bound support available again'))
    return available


def establish(db, year, seed):
    """Establish.

    Parameters: db, year, seed.
    """
    rows = db.execute("""
        SELECT p.id,p.realm,p.birth+p.lifespan-?,p.ambition,p.aptitude,
            p.comprehension,p.bone,p.physique,s.qi,
            coalesce((SELECT max(understanding) FROM dao_insights WHERE person=p.id),0),
            (SELECT count(DISTINCT t.affinity) FROM knowledge k
                JOIN techniques t ON t.id=k.technique WHERE k.person=p.id),
            EXISTS(SELECT 1 FROM events WHERE person=p.id AND year=? AND kind='breakthrough')
        FROM people p JOIN settlements s ON s.id=p.home
        LEFT JOIN foundation_structures f ON f.person=p.id
        WHERE p.death IS NULL AND p.realm BETWEEN 1 AND 10 AND f.person IS NULL
        ORDER BY p.id
    """, (year, year)).fetchall()
    for person, realm, left, ambition, talent, mind, bone, physique, qi, insight, diversity, new in rows:
        baseline = min(93, 20 + talent // 4 + mind // 5 + 5 * bone + 3 * physique)
        db.execute("""
            INSERT OR IGNORE INTO cultivation_foundations(person,quality) VALUES(?,?)
        """, (person, baseline))
        quality, strain = db.execute("""SELECT
            quality,
            strain
        FROM cultivation_foundations WHERE person=?
        """, (person,)).fetchone()
        control = min(100, 15 + mind // 2 + talent // 5 + insight // 8)
        support = available_support(db, person)
        evaluations = []
        budget, savings, debt, solvency, pressure, dependents = household_context(db, person)
        design, reason = choose(realm, left, ambition, control, qi, bone or physique, insight, diversity,
                                support, evaluations, pressure)
        defects = rng_for(seed, 'structure', person, realm).randrange(1 + max(0, 24 - quality // 5))
        integrity = max(25, min(100, 55 + quality // 2 - strain // 3))
        db.execute("""
            INSERT INTO foundation_structures(person,design,revision,built,realm,
                integrity,control,capacity,defects,phase,remaining,peak,reviewed,decision)
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)
        """, (person, design.name, design.revision, year, realm, integrity, control,
              design.capacity, defects, 'transformed' if new else 'established',
              design.recovery if new else 0, realm, year, reason))
        db.executemany('INSERT INTO foundation_choice_options VALUES(?,?,?,?,?,?,?,?,?)',
                       ((person, year, name, eligible, benefit, burden, score, why, int(name == design.name))
                        for name, eligible, benefit, burden, score, why in evaluations))
        bind_support(db, person, year, design.name, support)
        history(db, person, year, 'initial formation' if new else 'first observed structure')
        # Choice evidence makes the trade-off historical: a short-lived or
        # indebted caretaker may lawfully favour a modest design.
        record_life_constraint(db, person, year, design.name, design.upkeep, left,
                               budget=budget, debt=debt, dependents=dependents,
                               consequence=f'choice under {solvency} household conditions')


def gate(db, person, realm, *, work=None):
    """Gate.

    Parameters: db, person, realm, work.
    """
    row = db.execute("""SELECT
        design,
        capacity,
        integrity,
        control,
        defects,
        phase,
        arrears
    FROM foundation_structures WHERE person=?
    """, (person,)).fetchone()
    base = 100 * (realm + 1)
    if not row:
        return Gate(base, 0, 1, 0)
    name, capacity, integrity, control, defects, phase, arrears = row
    design = design_for(db, name)
    excess = min(100, max(0, capacity * design.complexity // 100 - 100))
    required = base + base * excess * (100 + excess) // 30000
    load = min(25, excess // 4)
    instability = defects // 3 + (100 - integrity) // 6 + max(0, 50 - control) // 5
    instability += conditions.penalty(db, person, 'overload scar')
    reason = ''
    support = support_status(db, person)
    if db.execute('SELECT 1 FROM path_seals WHERE person=? AND ended IS NULL', (person,)).fetchone():
        reason = 'path sealed'
    elif design.ceiling < realm + 1:
        reason = 'requires reconstruction'
    elif realm >= 4 and db.execute('SELECT coalesce(max(understanding),0) FROM dao_insights WHERE person=?', (person,)).fetchone()[0] < min(90, 40 + 5 * realm):
        reason = 'insufficient Dao comprehension'
    elif support and not (support[3] or support[4]):
        reason = 'bound support unavailable'
    elif phase != 'established':
        reason = 'unfinished consolidation'
    elif arrears >= 3:
        reason = 'upkeep overdue'
    elif db.execute("""
        SELECT 1 FROM work_orders WHERE actor=? AND slot='inner practice' AND status='active'
          AND id IS NOT ?
    """, (person, work)).fetchone():
        reason = 'inner practice in progress'
    return Gate(required, load, 1 + excess // 35, instability, reason)


def transformed(db, year):
    """Transformed.

    Parameters: db, year.
    """
    rows = db.execute("""SELECT
        f.person,
        f.design,
        p.realm,
        f.realm
    FROM foundation_structures f
        JOIN people p ON p.id=f.person WHERE p.death IS NULL AND p.realm<>f.realm
        ORDER BY f.person
    """).fetchall()
    for person, name, realm, previous in rows:
        duration = design_for(db, name).recovery + max(0, realm - 2)
        db.execute("""
            UPDATE foundation_structures SET realm=?,peak=max(peak,?),phase='transformed',
                remaining=?,reviewed=?,integrity=max(0,integrity-?)
            WHERE person=?
        """, (realm, realm, duration, year, abs(realm - previous) * 3, person))
        history(db, person, year, f'realm {previous} to {realm}')


def pay_upkeep(db, person, amount, year):
    """Pay upkeep.

    Parameters: db, person, amount, year.
    """
    from mandate_sim.cultivation import energy

    return energy.spend(db, year, person, 'foundation upkeep', amount) == amount


def maintain(db, year):
    """Maintain.

    Parameters: db, year.
    """
    rows = db.execute("""
        SELECT f.person,f.design,f.phase,f.integrity,f.remaining,f.arrears,
            p.realm,s.qi,s.shortage,p.root,
            coalesce((SELECT max(k.mastery) FROM knowledge k JOIN techniques t ON t.id=k.technique
                WHERE k.person=p.id AND (t.affinity=p.root OR t.affinity=0)),0),
            EXISTS(SELECT 1 FROM away_residents WHERE person=p.id),
            EXISTS(SELECT 1 FROM illness_episodes WHERE person=p.id AND resolved IS NULL)
        FROM foundation_structures f JOIN people p ON p.id=f.person
        JOIN settlements s ON s.id=p.home WHERE p.death IS NULL AND f.reviewed<?
        ORDER BY f.person
    """, (year,)).fetchall()
    for person, name, phase, integrity, remaining, debt, realm, qi, shortage, root, skill, away, ill in rows:
        design = design_for(db, name)
        before = phase
        supported = support_available(db, person, year)
        cost = max(0, design.upkeep - qi // 40)
        budget, savings, household_debt, solvency, pressure, dependents = household_context(db, person)
        # Qi upkeep represents the spiritual work; complex structures also
        # consume recorded household purchasing capacity for lamps, reagents,
        # rent, or care cover.  No implicit credit is created here.
        money_due = design.upkeep + max(0, design.complexity - 100) // 18
        household_paid = 0
        financially_available = budget is None or money_due == 0
        if budget is not None and money_due and savings >= money_due:
            household_paid = db.execute("""UPDATE household_budgets SET savings=savings-?
                WHERE id=? AND savings>=?""", (money_due, budget, money_due)).rowcount * money_due
            financially_available = household_paid == money_due
        paid = supported and financially_available and pay_upkeep(db, person, cost, year)
        if supported and not paid and not (shortage or away or ill):
            paid = bool(db.execute("""
                UPDATE people SET progress=progress-? WHERE id=? AND progress>=?
            """, (cost, person, cost)).rowcount)
        if paid:
            debt = max(0, debt - 1)
            if not shortage and not ill and integrity < 75:
                integrity += 1
        else:
            debt += 1
            integrity = max(0, integrity - min(5, debt))
        if integrity < 35:
            phase = 'damaged'
            remaining = max(remaining, 2)
        elif phase == 'transformed':
            phase = 'unstable'
        elif remaining and paid and not (away or ill or shortage):
            # Slow unaided breathing remains possible without a matching manual.
            if skill >= 15 or (year + person) % 3 == 0:
                remaining -= 1
                phase = 'stabilizing' if remaining else 'established'
        if phase == 'established' and integrity < 55:
            phase = 'unstable'
            remaining = 1
        db.execute("""
            UPDATE foundation_structures SET phase=?,integrity=?,remaining=?,arrears=?,reviewed=?
            WHERE person=?
        """, (phase, integrity, remaining, debt, year, person))
        years_left = db.execute('SELECT birth+lifespan-? FROM people WHERE id=?',
                                (year, person)).fetchone()[0]
        consequence = ('maintenance funded' if paid else
                       ('household capacity unavailable' if not financially_available else
                        'spiritual maintenance unavailable'))
        record_life_constraint(db, person, year, name, money_due, years_left,
                               paid=household_paid, debt=household_debt, budget=budget,
                               dependents=dependents, consequence=consequence)
        if before != phase or debt == 1 and not paid:
            reason = f'{before} to {phase}' if before != phase else 'insufficient maintenance reserves'
            history(db, person, year, reason)
            if phase in ('established', 'damaged') and before != phase:
                record(db, year, 'foundation_' + phase, person, f'{name} structure: {reason}')


def apply_output(db):
    # Modify only this year's positive gain. Previously earned progress is retained.
    """Apply output.

    Parameters: db.
    """
    db.execute("""
        WITH adjustment AS MATERIALIZED (
            SELECT p.id,max(0,p.progress-b.progress) AS gain,
                CASE f.phase WHEN 'damaged' THEN 30 WHEN 'transformed' THEN 45
                    WHEN 'unstable' THEN 60 WHEN 'stabilizing' THEN 80
                    ELSE min(125,100+(f.capacity-100)/2) END AS output
            FROM foundation_structures f JOIN people p ON p.id=f.person
            JOIN practice_baseline b ON b.person=p.id
            WHERE p.death IS NULL AND p.realm<10
        )
        UPDATE people SET progress=progress+a.gain*a.output/100-a.gain
        FROM adjustment a WHERE people.id=a.id AND a.gain>0
    """)


def begin(world, year):
    """Begin.

    Parameters: world, year.
    """
    db = world.db
    establish(db, year, int(world.meta('seed')))
    maintain(db, year)
    db.execute("""
        CREATE TEMP TABLE IF NOT EXISTS practice_baseline(
            person INTEGER PRIMARY KEY,progress INTEGER NOT NULL)
    """)
    db.execute('DELETE FROM practice_baseline')
    db.execute("""
        INSERT INTO practice_baseline SELECT p.id,p.progress
        FROM people p JOIN foundation_structures f ON p.id=f.person
        WHERE p.death IS NULL AND p.realm<10
    """)


def after_trials(world, year):
    """After trials.

    Parameters: world, year.
    """
    db = world.db
    transformed(db, year)
    establish(db, year, int(world.meta('seed')))
    for person, grade in db.execute("""SELECT
        a.person,
        t.grade
    FROM breakthrough_attempts a
        JOIN trial_judgments t ON t.attempt=a.id WHERE a.year=? AND a.outcome='setback' ORDER BY a.person
    """, (year,)).fetchall():
        history(db, person, year, f'tribulation {grade}')


PRACTICES = {
    # duration in years, reserve cost, progress cost
    'reconstruct': (3, 12, 35),
    'mend': (1, 5, 8),
    'attune': (1, 4, 6),
    'purify': (2, 9, 18),
    'expand': (3, 14, 28),
    'rebind support': (1, 4, 8),
}


def select_practice(db, person, year):
    """Select practice.

    Parameters: db, person, year.
    """
    row = db.execute("""
        SELECT f.design,f.phase,f.integrity,f.defects,f.arrears,f.capacity,
            p.realm,p.progress,p.birth+p.lifespan-?,p.ambition,p.comprehension,
            coalesce((SELECT sum(reserve) FROM qi_channels WHERE person=p.id AND injury<15),0),
            coalesce((SELECT max(mastery) FROM knowledge WHERE person=p.id),0)
        FROM foundation_structures f JOIN people p ON p.id=f.person WHERE f.person=?
    """, (year, person)).fetchone()
    name, phase, integrity, defects, arrears, capacity, realm, progress, left, ambition, mind, reserve, mastery = row
    design = design_for(db, name)
    support = support_status(db, person)
    if support and not (support[3] or support[4]):
        if structure_work.replacement(db, person):
            return 'rebind support', 'a compatible local support is available'
        if arrears >= 2:
            return 'reconstruct', 'cannot maintain the external support'
        return None
    if integrity < 55 or arrears >= 3 or conditions.penalty(db, person, 'overload scar'):
        return 'mend', f'integrity {integrity}, unpaid upkeep {arrears}'
    if phase != 'established':
        if phase == 'stabilizing' and left > 10:
            return None
        return 'attune', f'{phase} realm, {left} years remaining'
    if design.ceiling <= realm < 10:
        return 'reconstruct', f'{name} cannot support realm {realm+1}'
    if realm >= 10 or left < 12 or progress >= (realm + 1) * 95:
        return None
    if defects >= 10 and mind + mastery >= 80:
        return 'purify', f'detected structural defects through practice (mastery {mastery})'
    if ((design.family or name) in ('layered', 'mixed lattice', 'dual reservoir', 'formation lattice') and capacity < design.capacity + 20 and
            ambition >= 75 and left > 40 and reserve >= 20 and mastery >= 55):
        return 'expand', f'{left} years to exploit a larger reserve'
    return None


def plan(world, year):
    """Plan.

    Parameters: world, year.
    """
    db = world.db
    now = scheduler.year_tick(year)
    rows = db.execute("""
        SELECT p.id,p.home,p.realm,p.progress,s.qi,f.design,
            coalesce((SELECT sum(reserve) FROM qi_channels
                WHERE person=p.id AND injury<15),0)
        FROM foundation_structures f JOIN people p ON p.id=f.person
        JOIN settlements s ON s.id=p.home
        JOIN cultivation_foundations c ON c.person=p.id
        WHERE p.death IS NULL AND p.birth<=?-16 AND s.shortage=0
            AND (c.prepared IS NULL OR f.phase='damaged' OR f.arrears>=3)
            AND NOT EXISTS(SELECT 1 FROM work_orders w WHERE w.actor=p.id
                AND w.slot='inner practice' AND w.status='active')
            AND NOT EXISTS(SELECT 1 FROM cultivation_regimens r
                WHERE r.person=p.id AND r.ended IS NULL)
        ORDER BY p.home, f.integrity, (p.id*7919+?*65537)%104729, p.id
    """, (year, year)).fetchall()
    for person, site, realm, progress, qi, name, stock in rows:
        decision = select_practice(db, person, year)
        if not decision:
            continue
        activity, reason = decision
        years, reserve, cost = PRACTICES[activity]
        if stock < reserve:
            if activity in ('expand', 'purify'):
                continue
            years += 1
            cost += 2 * (reserve - stock)
            reserve = stock
        if progress < cost and realm < 10 and activity in ('mend', 'reconstruct', 'rebind support'):
            years += 1 + (cost - progress) // 10
            cost = progress
        if progress < cost and realm < 10:
            continue
        if realm >= 10 and progress < cost:
            # Terminal-realm practitioners no longer accumulate progress.
            years += 2
            cost = 0
        work = tasks.start(
            db, actor=person, site=site, activity=activity, slot='inner practice',
            now=now, duration=years * scheduler.DAYS_PER_YEAR, qi=reserve,
            capacity=max(2, qi // 8), motive=reason,
            context={'realm': realm, 'design': name, 'progress': cost},
        )
        if work:
            structure_work.invest(db, work, person, cost, rebind=activity == 'rebind support')
            db.execute('UPDATE cultivation_foundations SET prepared=NULL WHERE person=?', (person,))
            record(db, year, 'foundation_practice', person,
                   f'Started {activity} #{work}, invested {cost} progress and reserved {reserve} qi')


def resolve(db, order):
    """Resolve.

    Parameters: db, order.
    """
    person = order.actor
    year = order.due // scheduler.DAYS_PER_YEAR
    row = db.execute("""SELECT
        f.design,
        f.integrity,
        f.control,
        f.defects,
        f.remaining,
        p.realm,
        p.comprehension,
        s.qi,
        c.strain
    FROM foundation_structures f JOIN people p ON p.id=f.person
        JOIN settlements s ON s.id=p.home JOIN cultivation_foundations c ON c.person=p.id
        WHERE f.person=?
    """, (person,)).fetchone()
    if (not row or row[0] != order.context['design'] or row[5] != order.context['realm'] or
            not structure_work.current(db, order)):
        return tasks.Outcome('structure superseded', 'interrupted', 25)
    name, integrity, control, defects, remaining, realm, comprehension, qi, strain = row
    activity = order.activity
    if activity == 'rebind support':
        if not structure_work.rebind(db, order, year):
            return tasks.Outcome('support changed before attunement', 'interrupted', 25)
        result = 'attuned replacement support, consolidation required'
    elif activity == 'reconstruct':
        design = DESIGNS['Dao vessel' if realm >= 4 else 'balanced']
        structure_work.release_support(db, person, year, 'foundation reconstructed')
        db.execute("""
            UPDATE foundation_structures SET design=?,revision=?,capacity=?,built=?,
                phase='unstable',remaining=?,integrity=max(55,integrity-10),
                defects=min(100,defects+4),arrears=0,decision=?
            WHERE person=?
        """, (design.name, design.revision, design.capacity, year, design.recovery,
              'rebuilt to support a higher realm', person))
        result = f'{name} rebuilt as {design.name}'
    elif activity == 'mend':
        conditions.change(db, person, year, 'overload scar', -15,
                          'work', order.id, 'structural repair')
        gain = min(100 - integrity, 20 + control // 5)
        db.execute("""
            UPDATE foundation_structures SET integrity=integrity+?,arrears=0,
                phase=CASE WHEN phase='damaged' THEN 'unstable' ELSE phase END
            WHERE person=?
        """, (gain, person))
        db.execute("""
            UPDATE cultivation_foundations SET strain=max(0,strain-12) WHERE person=?
        """, (person,))
        result = f'restored {gain} integrity and cleared maintenance backlog'
    elif activity == 'attune':
        remaining = max(0, remaining - 1 - comprehension // 70)
        if integrity < 35:
            return tasks.Outcome('structure too damaged for attunement', 'failed', 50)
        db.execute("""
            UPDATE foundation_structures SET remaining=?,control=min(100,control+3),
                phase=? WHERE person=?
        """, (remaining, 'stabilizing' if remaining else 'established', person))
        result = f'{remaining} consolidation stages remain'
    elif activity in ('purify', 'expand'):
        seed = int(db.execute("SELECT value FROM meta WHERE key='seed'").fetchone()[0])
        roll = rng_for(seed, 'architecture', person, order.started, activity).randrange(100)
        chance = max(10, min(95, 25 + control // 2 + qi // 4 +
                     comprehension // 5 - strain // 3 - defects // 3))
        if roll >= chance:
            db.execute("""
                UPDATE foundation_structures SET integrity=max(0,integrity-6),
                    defects=min(100,defects+2) WHERE person=?
            """, (person,))
            history(db, person, year, f'{activity} setback')
            return tasks.Outcome(f'{activity} failed, roll {roll} against {chance}', 'failed')
        if activity == 'purify':
            conditions.change(db, person, year, 'tonic haze', -20,
                              'work', order.id, 'foundation purification')
            db.execute("""
                UPDATE foundation_structures SET defects=max(0,defects-9),control=min(100,control+2)
                WHERE person=?
            """, (person,))
            result = f'removed {min(9, defects)} defects'
        else:
            db.execute("""
                UPDATE foundation_structures SET capacity=min(200,capacity+10),
                    phase='unstable',remaining=2 WHERE person=?
            """, (person,))
            result = 'added ten capacity, consolidation required'
    else:
        raise ValueError('Unknown practice')
    history(db, person, year, result)
    return tasks.Outcome(result)


def inspect_life_constraints(db, person, page=1):
    """Expose dated household and lifespan constraints on one foundation."""
    from mandate_sim.runtime.registry import page_rows

    for year, name, due, paid, debt, dependents, left, consequence in page_rows(
            db, """SELECT year,foundation,upkeep_due,household_paid,household_debt,
                dependents,years_remaining,consequence FROM foundation_life_constraints
                WHERE person=? ORDER BY year DESC,id DESC""", (person,), page):
        print(f'{year}: {name} upkeep {paid}/{due}, household debt {debt}, '
              f'{dependents} dependents, {left} years left — {consequence}')


def inspect(db, person):
    """Inspect.

    Parameters: db, person.
    """
    row = db.execute("""SELECT
        design,
        revision,
        realm,
        phase,
        integrity,
        control,
        capacity,
        defects,
        arrears,
        remaining,
        peak,
        decision
    FROM foundation_structures WHERE person=?
    """, (person,)).fetchone()
    if not row:
        print('No structure recorded for this person.')
        return
    name, version, realm, phase, integrity, control, capacity, defects, debt, steps, peak, reason = row
    print(f'{name} v{version} | realm {realm}, peak {peak} | {phase} ({steps} stages left)')
    print(
        f'Integrity {integrity} | control {control} | capacity {capacity} | defects {defects} | arrears {debt}')
    print(f'Design choice: {reason}')
    for year, design, score, burden, selected, why in db.execute("""SELECT
        year,
        design,
        score,
        burden,
        selected,
        reason
    FROM foundation_choice_options WHERE person=? ORDER BY year DESC,selected DESC,score DESC,design""", (person,)):
        print(f'  {year} | {design} | score {score if score is not None else "-"} | burden {burden if burden is not None else "-"}'
              f' | {"selected" if selected else why}')
    for artifact, formation, bound, lost in db.execute("""SELECT
        artifact,
        formation,
        bound,
        lost
    FROM foundation_supports WHERE person=?""", (person,)):
        print(f'Bound support {"artifact #"+str(artifact) if artifact is not None else "formation #"+str(formation)}'
              f' since {bound}' + (f' | unavailable since {lost}' if lost is not None else ''))
    if realm < 10:
        cost = gate(db, person, realm)
        print(
            f'Next realm requires {cost.progress} progress | load {cost.load} | instability {cost.instability}')
        if cost.reason:
            print('Blocked by ' + cost.reason)
    for year, design, stage, state, note in db.execute("""SELECT
        year,
        design,
        realm,
        phase,
        reason
    FROM foundation_history
        WHERE person=? ORDER BY year DESC,id DESC LIMIT 15
    """, (person,)):
        print(f'  Year {year} | {design}, realm {stage}, {state} | {note}')
    for year, progress, load, prep, instability, pressure in db.execute("""SELECT
        a.year,
        t.required_progress,
        t.trial_load,
        t.preparation_years,
        t.instability,
        t.inner_pressure
    FROM trial_costs t JOIN breakthrough_attempts a ON a.id=t.attempt
        WHERE a.person=? ORDER BY a.year DESC LIMIT 10
    """, (person,)):
        print(f'  Trial {year} | work {progress} | load {load} | preparation {prep} | '
              f'instability {instability} | inner pressure {pressure}')
