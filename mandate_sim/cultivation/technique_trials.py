"""Execute an NPC's personal technique design as scheduled research."""

from mandate_sim.economy import material_holds
from mandate_sim.population.schools import literacy
from mandate_sim.runtime import scheduler, tasks
from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world.civilization import record


SCHEMA = """
CREATE TABLE technique_trials(
    work INTEGER PRIMARY KEY REFERENCES work_orders(id),
    parent INTEGER REFERENCES techniques(id), notes INTEGER NOT NULL CHECK(notes IN (0,1)),
    result INTEGER REFERENCES techniques(id), chance INTEGER, roll INTEGER,
    closed_tick INTEGER, outcome TEXT,
    CHECK((closed_tick IS NULL)=(outcome IS NULL)),
    CHECK((chance IS NULL)=(roll IS NULL))
);
"""


def parent_ready(db, person, parent):
    """Parent ready.

    Parameters: db, person, parent.
    """
    return parent is None or db.execute("""SELECT 1 FROM knowledge k JOIN techniques t ON t.id=k.technique
        WHERE k.person=? AND k.technique=? AND k.mastery>=62 AND t.lost_year IS NULL""",
                                        (person, parent)).fetchone() is not None


def schedule(db, year, person, site, parent, *, prepared):
    """Schedule.

    Parameters: db, year, person, site, parent, prepared.
    """
    if not parent_ready(db, person, parent):
        return False
    duration = scheduler.DAYS_PER_YEAR // 4 if prepared else scheduler.DAYS_PER_YEAR
    work = tasks.start(db, actor=person, site=site, activity='design technique', slot='inner practice',
                       now=scheduler.year_tick(year), duration=duration, context={'parent': parent or 0},
                       motive='revise a mastered technique' if parent else 'develop an original technique')
    if not work:
        return False
    notes = material_holds.reserve(db, work, 'paper', 1)
    db.execute('INSERT INTO technique_trials(work,parent,notes) VALUES(?,?,?)',
               (work, parent, int(notes)))
    return True


def resolve(db, order):
    """Resolve.

    Parameters: db, order.
    """
    from mandate_sim.cultivation.cultivation import PERSON_FIELDS, invent
    from mandate_sim.cultivation import technique_forms
    from mandate_sim import research

    row = db.execute('SELECT parent,notes FROM technique_trials WHERE work=? AND closed_tick IS NULL',
                     (order.id,)).fetchone()
    if row is None:
        return tasks.Outcome('Research record unavailable', 'interrupted', 0)
    parent, notes = row
    if not parent_ready(db, order.actor, parent):
        return tasks.Outcome('Parent technique is no longer available at the required mastery', 'interrupted', 0)
    person = db.execute(
        f'SELECT {PERSON_FIELDS} FROM people p WHERE p.id=?', (order.actor,)).fetchone()
    if not (person[3] or person[9]):
        return tasks.Outcome('Researcher no longer has a compatible cultivation path', 'interrupted', 0)
    year = order.due // scheduler.DAYS_PER_YEAR
    seed = int(db.execute("SELECT value FROM meta WHERE key='seed'").fetchone()[0])
    rng = rng_for(seed, 'personal technique trial', order.actor, order.started, parent or 0)
    chance = min(92, 30 + person[7] // 2 + 8 * person[8] +
                 literacy(db, order.actor) // 12 + 3 * notes)
    if db.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='discovered_principles'"
    ).fetchone():
        principles = db.execute(
            'SELECT count(*) FROM discovered_principles WHERE site=? AND confidence>=50',
            (order.site,),
        ).fetchone()[0]
        if principles:
            chance = min(95, chance + min(10, principles * 2))
    if parent is not None:
        from mandate_sim.cultivation import personal_styles
        style_eff, _ = personal_styles.style_bonus(db, order.actor, parent)
        if style_eff:
            chance = min(95, chance + max(0, style_eff))
    roll = rng.randrange(100)
    result = invent(db, year, person, parent, rng) if roll < chance else None
    db.execute('UPDATE technique_trials SET result=?,chance=?,roll=? WHERE work=?',
               (result, chance, roll, order.id))
    if result is None:
        record(db, year, 'research_failed', order.actor,
               f'Technique design work #{order.id} ended without a viable method at {roll}/{chance}')
        return tasks.Outcome(f'Technique trial failed at {roll}/{chance}', 'failed')
    affinity, power, difficulty = db.execute('SELECT affinity,power,difficulty FROM techniques WHERE id=?',
                                             (result,)).fetchone()
    coherence = technique_forms.build(db, year, seed, result, parent, affinity, power, difficulty)
    research.record_technique_trial(db, order.id, order.actor, order.site, result, year, coherence)
    return tasks.Outcome(f'Codified technique #{result} at {roll}/{chance}')


def close(db, work, tick, status):
    """Close.

    Parameters: db, work, tick, status.
    """
    material_holds.settle(db, work, tick, consume=status in ('completed', 'failed'))
    db.execute('UPDATE technique_trials SET closed_tick=?,outcome=? WHERE work=? AND closed_tick IS NULL',
               (tick, status, work))


def inspect(db, person, page=1):
    """Inspect.

    Parameters: db, person, page.
    """
    for work, parent, notes, result, chance, roll, due, outcome, reason in page_rows(db, """
        SELECT t.work,t.parent,t.notes,t.result,t.chance,t.roll,w.due,t.outcome,w.result
        FROM technique_trials t JOIN work_orders w ON w.id=t.work
        WHERE w.actor=? ORDER BY t.work DESC
    """, (person,), page):
        label = f'parent #{parent}' if parent is not None else 'original research'
        print(f'Work #{work} | {label} | due {due} | {outcome or "scheduled"} | notes {bool(notes)}')
        if chance is not None:
            print(f'  Roll {roll}/{chance}' + (f' | technique #{result}' if result else ''))
        if reason:
            print(f'  {reason}')
