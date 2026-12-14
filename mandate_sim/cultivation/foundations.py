"""Structural costs and consolidation layered on the existing realm ladder."""

from dataclasses import dataclass

from mandate_sim.runtime import scheduler, tasks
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
"""


@dataclass(frozen=True)
class Design:
    name: str
    capacity: int
    complexity: int
    upkeep: int
    recovery: int
    ceiling: int
    revision: int = 1


DESIGNS = {d.name: d for d in (
    Design('empty', 65, 80, 0, 1, 3),
    Design('balanced', 100, 100, 1, 2, 4),
    Design('layered', 135, 110, 2, 3, 4),
    Design('intent aligned', 108, 115, 1, 2, 4),
    Design('hereditary resonance', 122, 108, 2, 2, 4),
    Design('mixed lattice', 145, 120, 3, 4, 4),
)}


@dataclass(frozen=True)
class Gate:
    progress: int
    load: int
    preparation: int
    instability: int
    reason: str = ''


def history(db, person, year, reason):
    db.execute("""
        INSERT INTO foundation_history(person,year,design,realm,phase,integrity,
            control,capacity,defects,remaining,reason)
        SELECT person,?,design,realm,phase,integrity,control,capacity,defects,remaining,?
        FROM foundation_structures WHERE person=?
    """, (year, reason, person))


def choose(realm, left, ambition, control, qi, gifted, insight, diversity):
    choices = []
    for design in DESIGNS.values():
        if realm > design.ceiling:
            continue
        if design.name == 'hereditary resonance' and not gifted:
            continue
        if design.name == 'intent aligned' and insight < 25:
            continue
        if design.name == 'mixed lattice' and diversity < 2:
            continue
        benefit = design.capacity * (ambition+control) // 200
        burden = design.upkeep * (6 + max(0, 60-qi)//3)
        burden += max(0, design.complexity-control-40)
        burden += design.recovery * max(0, 25-left)
        if design.name == 'intent aligned':
            benefit += insight//3
        if design.name == 'hereditary resonance':
            benefit += 12
        if design.name == 'mixed lattice':
            benefit += min(20, diversity*5)
        if design.name == 'balanced':
            benefit += 10
        choices.append((benefit-burden, design.name))
    score, name = max(choices)
    reason = (f'{left} years remaining, local qi {qi}, control {control}, '
              f'ambition {ambition}, net preference {score}')
    return DESIGNS[name], reason


def establish(db, year, seed):
    rows = db.execute("""
        SELECT p.id,p.realm,p.birth+p.lifespan-?,p.ambition,p.aptitude,
            p.comprehension,p.bone,p.physique,s.qi,
            coalesce((SELECT max(understanding) FROM dao_insights WHERE person=p.id),0),
            (SELECT count(DISTINCT t.affinity) FROM knowledge k
                JOIN techniques t ON t.id=k.technique WHERE k.person=p.id),
            EXISTS(SELECT 1 FROM events WHERE person=p.id AND year=? AND kind='breakthrough')
        FROM people p JOIN settlements s ON s.id=p.home
        LEFT JOIN foundation_structures f ON f.person=p.id
        WHERE p.death IS NULL AND p.realm BETWEEN 1 AND 4 AND f.person IS NULL
        ORDER BY p.id
    """, (year, year)).fetchall()
    for person, realm, left, ambition, talent, mind, bone, physique, qi, insight, diversity, new in rows:
        baseline = min(93, 20 + talent//4 + mind//5 + 5*bone + 3*physique)
        db.execute("""
            INSERT OR IGNORE INTO cultivation_foundations(person,quality) VALUES(?,?)
        """, (person, baseline))
        quality, strain = db.execute("""
            SELECT quality,strain FROM cultivation_foundations WHERE person=?
        """, (person,)).fetchone()
        control = min(100, 15 + mind//2 + talent//5 + insight//8)
        design, reason = choose(realm, left, ambition, control, qi, bone or physique, insight, diversity)
        defects = rng_for(seed, 'structure', person, realm).randrange(1+max(0, 24-quality//5))
        integrity = max(25, min(100, 55+quality//2-strain//3))
        db.execute("""
            INSERT INTO foundation_structures(person,design,revision,built,realm,
                integrity,control,capacity,defects,phase,remaining,peak,reviewed,decision)
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)
        """, (person, design.name, design.revision, year, realm, integrity, control,
              design.capacity, defects, 'transformed' if new else 'established',
              design.recovery if new else 0, realm, year, reason))
        history(db, person, year, 'initial formation' if new else 'first observed structure')


def gate(db, person, realm):
    row = db.execute("""
        SELECT design,capacity,integrity,control,defects,phase,arrears
        FROM foundation_structures WHERE person=?
    """, (person,)).fetchone()
    base = 100*(realm+1)
    if not row:
        return Gate(base, 0, 1, 0)
    name, capacity, integrity, control, defects, phase, arrears = row
    design = DESIGNS[name]
    excess = min(100, max(0, capacity*design.complexity//100-100))
    required = base + base*excess*(100+excess)//30000
    load = min(25, excess//4)
    instability = defects//3 + (100-integrity)//6 + max(0, 50-control)//5
    reason = ''
    if design.ceiling < realm+1:
        reason = 'requires reconstruction'
    elif phase != 'established':
        reason = 'unfinished consolidation'
    elif arrears >= 3:
        reason = 'upkeep overdue'
    elif db.execute("""
        SELECT 1 FROM work_orders WHERE actor=? AND slot='inner practice' AND status='active'
    """, (person,)).fetchone():
        reason = 'inner practice in progress'
    return Gate(required, load, 1+excess//35, instability, reason)


def transformed(db, year):
    rows = db.execute("""
        SELECT f.person,f.design,p.realm,f.realm FROM foundation_structures f
        JOIN people p ON p.id=f.person WHERE p.death IS NULL AND p.realm<>f.realm
        ORDER BY f.person
    """).fetchall()
    for person, name, realm, previous in rows:
        duration = DESIGNS[name].recovery + max(0, realm-2)
        db.execute("""
            UPDATE foundation_structures SET realm=?,peak=max(peak,?),phase='transformed',
                remaining=?,reviewed=?,integrity=max(0,integrity-?)
            WHERE person=?
        """, (realm, realm, duration, year, abs(realm-previous)*3, person))
        history(db, person, year, f'realm {previous} to {realm}')


def pay_upkeep(db, person, amount):
    if not amount:
        return True
    rows = db.execute("""
        SELECT channel,reserve FROM qi_channels
        WHERE person=? AND injury<15 AND reserve>0 ORDER BY reserve DESC,channel
    """, (person,)).fetchall()
    if sum(stock for _, stock in rows) < amount:
        return False
    for channel, stock in rows:
        debit = min(stock, amount)
        db.execute("""
            UPDATE qi_channels SET reserve=reserve-? WHERE person=? AND channel=?
        """, (debit, person, channel))
        amount -= debit
        if not amount:
            break
    return True


def maintain(db, year):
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
        design = DESIGNS[name]
        before = phase
        cost = max(0, design.upkeep - qi//40)
        paid = pay_upkeep(db, person, cost)
        if not paid and not (shortage or away or ill):
            paid = bool(db.execute("""
                UPDATE people SET progress=progress-? WHERE id=? AND progress>=?
            """, (cost, person, cost)).rowcount)
        if paid:
            debt = max(0, debt-1)
            if not shortage and not ill and integrity < 75:
                integrity += 1
        else:
            debt += 1
            integrity = max(0, integrity-min(5, debt))
        if integrity < 35:
            phase = 'damaged'
            remaining = max(remaining, 2)
        elif phase == 'transformed':
            phase = 'unstable'
        elif remaining and paid and not (away or ill or shortage):
            # Slow unaided breathing remains possible without a matching manual.
            if skill >= 15 or (year+person)%3 == 0:
                remaining -= 1
                phase = 'stabilizing' if remaining else 'established'
        if phase == 'established' and integrity < 55:
            phase = 'unstable'
            remaining = 1
        db.execute("""
            UPDATE foundation_structures SET phase=?,integrity=?,remaining=?,arrears=?,reviewed=?
            WHERE person=?
        """, (phase, integrity, remaining, debt, year, person))
        if before != phase or debt == 1 and not paid:
            reason = f'{before} to {phase}' if before != phase else 'insufficient maintenance reserves'
            history(db, person, year, reason)
            if phase in ('established', 'damaged') and before != phase:
                record(db, year, 'foundation_'+phase, person, f'{name} structure: {reason}')


def apply_output(db):
    # Modify only this year's positive gain. Previously earned progress is retained.
    db.execute("""
        WITH adjustment AS MATERIALIZED (
            SELECT p.id,max(0,p.progress-b.progress) AS gain,
                CASE f.phase WHEN 'damaged' THEN 30 WHEN 'transformed' THEN 45
                    WHEN 'unstable' THEN 60 WHEN 'stabilizing' THEN 80
                    ELSE min(125,100+(f.capacity-100)/2) END AS output
            FROM foundation_structures f JOIN people p ON p.id=f.person
            JOIN practice_baseline b ON b.person=p.id
            WHERE p.death IS NULL AND p.realm<4
        )
        UPDATE people SET progress=progress+a.gain*a.output/100-a.gain
        FROM adjustment a WHERE people.id=a.id AND a.gain>0
    """)


def begin(world, year):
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
        WHERE p.death IS NULL AND p.realm<4
    """)


def after_trials(world, year):
    db = world.db
    transformed(db, year)
    establish(db, year, int(world.meta('seed')))
    for person, in db.execute("""
        SELECT person FROM breakthrough_attempts WHERE year=? AND outcome='setback' ORDER BY person
    """, (year,)).fetchall():
        db.execute("""
            UPDATE foundation_structures SET integrity=max(0,integrity-8),defects=min(100,defects+3)
            WHERE person=?
        """, (person,))
        history(db, person, year, 'tribulation damage')

PRACTICES = {
    # duration in years, reserve cost, progress cost
    'reconstruct': (3, 12, 35),
    'mend': (1, 5, 8),
    'attune': (1, 4, 6),
    'purify': (2, 9, 18),
    'expand': (3, 14, 28),
}


def select_practice(db, person, year):
    row = db.execute("""
        SELECT f.design,f.phase,f.integrity,f.defects,f.arrears,f.capacity,
            p.realm,p.progress,p.birth+p.lifespan-?,p.ambition,p.comprehension,
            coalesce((SELECT sum(reserve) FROM qi_channels WHERE person=p.id AND injury<15),0),
            coalesce((SELECT max(mastery) FROM knowledge WHERE person=p.id),0)
        FROM foundation_structures f JOIN people p ON p.id=f.person WHERE f.person=?
    """, (year, person)).fetchone()
    name, phase, integrity, defects, arrears, capacity, realm, progress, left, ambition, mind, reserve, mastery = row
    design = DESIGNS[name]
    if integrity < 55 or arrears >= 3:
        return 'mend', f'integrity {integrity}, unpaid upkeep {arrears}'
    if phase != 'established':
        if phase == 'stabilizing' and left > 10:
            return None
        return 'attune', f'{phase} realm, {left} years remaining'
    if design.ceiling <= realm < 4:
        return 'reconstruct', f'{name} cannot support realm {realm+1}'
    if realm >= 4 or left < 12 or progress >= (realm+1)*95:
        return None
    if defects >= 10 and mind+mastery >= 80:
        return 'purify', f'detected structural defects through practice (mastery {mastery})'
    if (name in ('layered', 'mixed lattice') and capacity < design.capacity+20
            and ambition >= 75 and left > 40 and reserve >= 20 and mastery >= 55):
        return 'expand', f'{left} years to exploit a larger reserve'
    return None


def plan(world, year):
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
            cost += 2*(reserve-stock)
            reserve = stock
        if progress < cost and realm < 4:
            continue
        if realm >= 4 and progress < cost:
            # Terminal-realm practitioners no longer accumulate progress.
            years += 2
            cost = 0
        work = tasks.start(
            db, actor=person, site=site, activity=activity, slot='inner practice',
            now=now, duration=years*scheduler.DAYS_PER_YEAR, qi=reserve,
            capacity=max(2, qi//8), motive=reason,
            context={'realm': realm, 'design': name, 'progress': cost},
        )
        if work:
            db.execute('UPDATE people SET progress=progress-? WHERE id=?', (cost, person))
            db.execute('UPDATE cultivation_foundations SET prepared=NULL WHERE person=?', (person,))
            record(db, year, 'foundation_practice', person,
                   f'Started {activity} #{work}, invested {cost} progress and reserved {reserve} qi')


def resolve(db, order):
    person = order.actor
    year = order.due // scheduler.DAYS_PER_YEAR
    row = db.execute("""
        SELECT f.design,f.integrity,f.control,f.defects,f.remaining,p.realm,
            p.comprehension,s.qi,c.strain
        FROM foundation_structures f JOIN people p ON p.id=f.person
        JOIN settlements s ON s.id=p.home JOIN cultivation_foundations c ON c.person=p.id
        WHERE f.person=?
    """, (person,)).fetchone()
    if not row or row[0] != order.context['design'] or row[5] != order.context['realm']:
        return tasks.Outcome('structure superseded', 'interrupted', 25)
    name, integrity, control, defects, remaining, realm, comprehension, qi, strain = row
    activity = order.activity
    if activity == 'reconstruct':
        design = DESIGNS['balanced']
        db.execute("""
            UPDATE foundation_structures SET design=?,revision=?,capacity=?,built=?,
                phase='unstable',remaining=?,integrity=max(55,integrity-10),
                defects=min(100,defects+4),arrears=0,decision=?
            WHERE person=?
        """, (design.name, design.revision, design.capacity, year, design.recovery,
              'rebuilt to support a higher realm', person))
        result = f'{name} rebuilt as {design.name}'
    elif activity == 'mend':
        gain = min(100-integrity, 20+control//5)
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
        remaining = max(0, remaining-1-comprehension//70)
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
        chance = max(10, min(95, 25+control//2+qi//4+comprehension//5-strain//3-defects//3))
        if roll >= chance:
            db.execute("""
                UPDATE foundation_structures SET integrity=max(0,integrity-6),
                    defects=min(100,defects+2) WHERE person=?
            """, (person,))
            history(db, person, year, f'{activity} setback')
            return tasks.Outcome(f'{activity} failed, roll {roll} against {chance}', 'failed')
        if activity == 'purify':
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


def inspect(db, person):
    row = db.execute("""
        SELECT design,revision,realm,phase,integrity,control,capacity,defects,
            arrears,remaining,peak,decision FROM foundation_structures WHERE person=?
    """, (person,)).fetchone()
    if not row:
        print('No structure recorded for this person.')
        return
    name, version, realm, phase, integrity, control, capacity, defects, debt, steps, peak, reason = row
    print(f'{name} v{version} | realm {realm}, peak {peak} | {phase} ({steps} stages left)')
    print(f'Integrity {integrity} | control {control} | capacity {capacity} | defects {defects} | arrears {debt}')
    print(f'Design choice: {reason}')
    if realm < 4:
        cost = gate(db, person, realm)
        print(f'Next realm requires {cost.progress} progress | load {cost.load} | instability {cost.instability}')
        if cost.reason:
            print('Blocked by '+cost.reason)
    for year, design, stage, state, note in db.execute("""
        SELECT year,design,realm,phase,reason FROM foundation_history
        WHERE person=? ORDER BY year DESC,id DESC LIMIT 15
    """, (person,)):
        print(f'  Year {year} | {design}, realm {stage}, {state} | {note}')
    for year, progress, load, prep, instability, pressure in db.execute("""
        SELECT a.year,t.required_progress,t.trial_load,t.preparation_years,t.instability,t.inner_pressure
        FROM trial_costs t JOIN breakthrough_attempts a ON a.id=t.attempt
        WHERE a.person=? ORDER BY a.year DESC LIMIT 10
    """, (person,)):
        print(f'  Trial {year} | work {progress} | load {load} | preparation {prep} | '
              f'instability {instability} | inner pressure {pressure}')
