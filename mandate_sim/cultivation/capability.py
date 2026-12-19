"""Current structural ability, voluntary restrictions and attributed public ranks."""

from dataclasses import dataclass

from mandate_sim.cultivation import conditions, foundations
from mandate_sim.runtime import scheduler, tasks
from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world.civilization import record


SCHEMA = """
CREATE TABLE path_seals(
    work INTEGER PRIMARY KEY REFERENCES work_orders(id), person INTEGER NOT NULL REFERENCES people(id),
    began INTEGER NOT NULL, prior_realm INTEGER NOT NULL, reason TEXT NOT NULL,
    ended INTEGER, released_by INTEGER UNIQUE REFERENCES work_orders(id), outcome TEXT,
    CHECK((ended IS NULL)=(outcome IS NULL))
);
CREATE UNIQUE INDEX current_path_seal ON path_seals(person) WHERE ended IS NULL;
CREATE TABLE public_assessments(
    tournament INTEGER NOT NULL, person INTEGER NOT NULL, year INTEGER NOT NULL,
    examiner INTEGER NOT NULL REFERENCES people(id), actual INTEGER NOT NULL, active INTEGER NOT NULL,
    claimed INTEGER NOT NULL, perceived INTEGER NOT NULL, published INTEGER NOT NULL,
    confidence INTEGER NOT NULL CHECK(confidence BETWEEN 1 AND 100), appraisal TEXT NOT NULL,
    event INTEGER NOT NULL REFERENCES events(id), PRIMARY KEY(tournament,person),
    FOREIGN KEY(tournament,person) REFERENCES tournament_entries(tournament,person)
);
CREATE INDEX public_assessments_by_person ON public_assessments(person,year DESC,tournament DESC);
"""


@dataclass(frozen=True)
class Snapshot:
    """Snapshot data and behavior."""
    tick: int
    actual: int
    peak: int
    active: int
    method: int
    reserve: int
    potential: int
    design: str
    version: int
    grade: str
    dimensions: dict
    restrictions: tuple


def bounded(value):
    """Bounded.

    Parameters: value.
    """
    return max(0, min(100, value))


def snapshot(db, person, tick=None):
    """Snapshot.

    Parameters: db, person, tick.
    """
    row = db.execute("""SELECT p.realm,p.aptitude,p.comprehension,p.death,f.design,f.revision,
        f.integrity,f.control,f.capacity,f.defects,f.phase,f.peak,f.arrears,coalesce(c.strain,0),
        coalesce((SELECT sum(q.reserve) FROM qi_channels q WHERE q.person=p.id AND q.injury<15),0),
        coalesce((SELECT max(k.mastery) FROM knowledge k JOIN techniques t ON t.id=k.technique
            WHERE k.person=p.id AND (p.physique>0 OR t.affinity IN (0,p.root))),0),
        coalesce((SELECT max(a.quality) FROM artifacts a WHERE a.owner=p.id AND a.lost IS NULL
            AND a.durability>0 AND (p.physique>0 OR a.affinity IN (0,p.root))),0),
        coalesce(s.condition,100),coalesce(s.pollution,0),
        EXISTS(SELECT 1 FROM path_seals z WHERE z.person=p.id AND z.ended IS NULL),
        EXISTS(SELECT 1 FROM illness_episodes h WHERE h.person=p.id AND h.resolved IS NULL)
        FROM people p LEFT JOIN foundation_structures f ON f.person=p.id
        LEFT JOIN cultivation_foundations c ON c.person=p.id LEFT JOIN field_sources s ON s.site=p.home
        WHERE p.id=?""", (person,)).fetchone()
    if not row:
        return None
    (realm, talent, mind, death, name, version, integrity, control, capacity, defects, phase, peak, debt,
     strain, reserve, mastery, equipment, field, taint, sealed, ill) = row
    active = realm
    reasons = []
    dimensions = {}
    grade = 'unassessed'
    if name:
        design = foundations.design_for(db, name)
        dimensions = dict(purity=bounded(100 - defects - conditions.penalty(db, person, 'tonic haze') * 4),
                          capacity=bounded(capacity // 2), stability=bounded(integrity - strain // 3), control=control,
                          flexibility=bounded(150 - design.complexity + mind // 4), efficiency=bounded(90 - design.upkeep * 7 + control // 6),
                          resilience=bounded((integrity + control) // 2 - debt), compatibility=bounded((mastery + control) // 2),
                          upkeep=bounded(design.upkeep * 20 + debt * 5), growth=bounded((200 - capacity) // 2))
        if integrity >= 90 and control >= 80 and dimensions['purity'] >= 95 and phase == 'established' and not debt:
            grade = 'perfect'
        elif integrity >= 75 and dimensions['purity'] >= 80 and control >= 55:
            grade = 'sound'
        else:
            grade = 'uneven'
        if phase != 'established':
            active -= 2 if phase == 'damaged' else 1
            reasons.append(phase)
        support = foundations.support_status(db, person)
        if support and not (support[3] or support[4]):
            active -= 1
            reasons.append('dependent support missing')
        if debt >= 3:
            active -= 1
            reasons.append('maintenance arrears')
    if field < 30 or taint >= 55:
        active -= 1
        reasons.append('suppressed by site')
    if ill:
        active -= 1
        reasons.append('illness')
    if sealed or death is not None:
        active = 0
        reasons.append('sealed' if sealed else 'life ended')
    active = max(0, active)
    potential = bounded((talent + mind) // 3 + mastery // 6 +
                        min(10, reserve // 5) + equipment // 12)
    return Snapshot(scheduler.frontier(db) if tick is None else tick, realm, peak or realm, active,
                    mastery, reserve, potential, name or 'unformed', version or 0, grade, dimensions, tuple(reasons))


def sealed(db, person):
    """Sealed.

    Parameters: db, person.
    """
    return bool(db.execute('SELECT 1 FROM path_seals WHERE person=? AND ended IS NULL',
                           (person,)).fetchone())


def plan(db, year):
    """Plan.

    Parameters: db, year.
    """
    tick = scheduler.year_tick(year)
    db.execute("""UPDATE path_seals SET ended=?,outcome='life ended' WHERE ended IS NULL
        AND EXISTS(SELECT 1 FROM people p WHERE p.id=person AND p.death IS NOT NULL)""", (tick,))
    rows = db.execute("""SELECT
        p.id,
        p.home,
        p.realm,
        f.integrity,
        c.strain,
        z.work,
        z.began
    FROM foundation_structures f JOIN cultivation_foundations c ON c.person=f.person
        JOIN people p ON p.id=f.person LEFT JOIN path_seals z ON z.person=p.id AND z.ended IS NULL
        WHERE p.death IS NULL AND (z.work IS NOT NULL OR c.strain>=70 OR f.integrity<30)
        AND NOT EXISTS(SELECT 1 FROM practice_reservations r WHERE r.person=p.id AND r.released IS NULL)
        ORDER BY p.id""").fetchall()
    for person, home, realm, integrity, strain, seal, began in rows:
        if seal and (tick - began < scheduler.DAYS_PER_YEAR or integrity < 45 or strain > 45):
            continue
        reason = 'stability recovered' if seal else 'protect a strained or fractured foundation'
        tasks.start(db, actor=person, site=home, activity='unseal path' if seal else 'seal path',
                    slot='inner practice', now=tick, duration=30 if seal else 15,
                    context={'realm': realm, 'seal': seal or 0}, motive=reason)


def resolve(db, order):
    """Resolve.

    Parameters: db, order.
    """
    year = order.due // scheduler.DAYS_PER_YEAR
    row = db.execute("""SELECT
        p.realm,
        f.integrity,
        c.strain
    FROM people p
        JOIN foundation_structures f ON f.person=p.id JOIN cultivation_foundations c ON c.person=p.id
        WHERE p.id=?""", (order.actor,)).fetchone()
    if not row or row[0] != order.context['realm']:
        return tasks.Outcome('structure changed', 'interrupted', 0)
    realm, integrity, strain = row
    if order.activity == 'seal path':
        if sealed(db, order.actor) or (strain < 70 and integrity >= 30):
            return tasks.Outcome('protective sealing no longer required', 'interrupted', 0)
        db.execute("""INSERT INTO path_seals(work,person,began,prior_realm,reason)
            VALUES(?,?,?,?,?)""", (order.id, order.actor, order.due, realm,
                                   f'integrity {integrity}, strain {strain}'))
        outcome = 'sealed'
    else:
        if integrity < 45 or strain > 45 or not db.execute("""UPDATE path_seals SET ended=?,released_by=?,
                outcome='recovered' WHERE work=? AND person=? AND ended IS NULL""",
                                                           (order.due, order.id, order.context['seal'], order.actor)).rowcount:
            return tasks.Outcome('release conditions changed', 'interrupted', 0)
        outcome = 'unsealed'
    record(db, year, 'path_' + outcome, order.actor,
           f'Work #{order.id} {outcome} access to realm {realm}')
    return tasks.Outcome(outcome)


def public_assessment(db, year, seed, contest, person, profile):
    """Public assessment.

    Parameters: db, year, seed, contest, person, profile.
    """
    from mandate_sim.society import beliefs

    examiner, clarity, ambition, loyalty = db.execute("""SELECT t.organizer,
        min(96,25+h.comprehension/3+coalesce(s.clarity,0)/3),p.ambition,p.loyalty FROM tournaments t
        JOIN people h ON h.id=t.organizer JOIN people p ON p.id=?
        LEFT JOIN spirit_senses s ON s.person=t.organizer WHERE t.id=?""", (person, contest)).fetchone()
    rng = rng_for(seed, 'showcase assessment', contest, person)
    claim = profile.actual
    if ambition > 80 and loyalty < 35 and rng.randrange(100) < 35:
        claim = min(4, claim + 1)
    estimate = profile.active if rng.randrange(
        100) < clarity else max(0, min(4, claim + rng.randint(-1, 1)))
    published = estimate if clarity >= 50 else claim
    appraisal = 'uncertain'
    if clarity >= 60:
        appraisal = profile.grade if rng.randrange(100) < clarity else 'apparently sound'
    event = record(db, year, 'rank_appraisal', person,
                   f'Showcase #{contest} recorded public rank {published} at confidence {clarity}')
    db.execute('INSERT INTO public_assessments VALUES(?,?,?,?,?,?,?,?,?,?,?,?)',
               (contest, person, year, examiner, profile.actual, profile.active, claim, estimate,
                published, clarity, appraisal, event))
    beliefs.observe(db, year, examiner, person, 'realm signal',
                    event, estimate * 25, clarity, 'direct')


def inspect(db, person, page=1):
    """Inspect.

    Parameters: db, person, page.
    """
    profile = snapshot(db, person)
    if not profile:
        print('No such person.')
        return
    print(
        f'Observer at tick {profile.tick} | structural rank {profile.actual} | peak {profile.peak} | usable {profile.active}')
    print(f'  {profile.design} v{profile.version} | {profile.grade} | mastery {profile.method} | healthy reserve {profile.reserve}')
    print(
        f'  Potential {profile.potential} | limitations {", ".join(profile.restrictions) or "none"}')
    if profile.dimensions:
        print('  ' + ' | '.join(f'{k} {v}' for k, v in profile.dimensions.items()))
    for work, began, reason, ended, outcome in db.execute("""SELECT
        work,
        began,
        reason,
        ended,
        outcome
    FROM path_seals WHERE person=? ORDER BY began DESC LIMIT 5""", (person,)):
        print(f'  Seal #{work} | ticks {began}-{ended or "present"} | {reason} | {outcome or "active"}')
    for year, contest, examiner, claim, estimate, published, confidence, label in page_rows(db, """
        SELECT year,tournament,examiner,claimed,perceived,published,confidence,appraisal
        FROM public_assessments WHERE person=? ORDER BY year DESC,tournament DESC""", (person,), page):
        print(f'  {year} | showcase #{contest} | assessor #{examiner} | claimed {claim} | perceived {estimate}')
        print(f'    Published {published} | confidence {confidence} | {label}')
