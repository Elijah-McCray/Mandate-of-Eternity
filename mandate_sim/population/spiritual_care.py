"""Voluntary fictional care, competing for actual dispensary appointments."""

from mandate_sim.cultivation import conditions
from mandate_sim.economy import clinic_operations, facility_access
from mandate_sim.institutions import field_studies
from mandate_sim.population import expertise
from mandate_sim.runtime import reservations, scheduler, tasks
from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import provenance
from mandate_sim.world.civilization import record


SCHEMA = """
CREATE TABLE spiritual_cases(
    id INTEGER PRIMARY KEY, condition_id INTEGER NOT NULL REFERENCES spiritual_conditions(id),
    patient INTEGER NOT NULL REFERENCES people(id), site INTEGER NOT NULL REFERENCES settlements(id),
    opened INTEGER NOT NULL, signal TEXT NOT NULL, urgency INTEGER NOT NULL,
    consent INTEGER NOT NULL CHECK(consent IN (0,1)), research_consent INTEGER NOT NULL CHECK(research_consent IN (0,1)),
    next_review INTEGER NOT NULL, ended INTEGER, outcome TEXT,
    CHECK((ended IS NULL)=(outcome IS NULL))
);
CREATE UNIQUE INDEX active_spiritual_case ON spiritual_cases(condition_id) WHERE ended IS NULL;
CREATE INDEX spiritual_case_queue ON spiritual_cases(site,urgency DESC,opened,id) WHERE ended IS NULL;
CREATE TABLE spiritual_appointments(
    work INTEGER PRIMARY KEY REFERENCES work_orders(id), case_id INTEGER NOT NULL REFERENCES spiritual_cases(id),
    facility INTEGER NOT NULL REFERENCES civic_facilities(id), year INTEGER NOT NULL,
    patient INTEGER NOT NULL REFERENCES people(id), healer INTEGER NOT NULL REFERENCES people(id),
    hypothesis TEXT NOT NULL, confidence INTEGER NOT NULL CHECK(confidence BETWEEN 0 AND 100),
    method TEXT NOT NULL, supplies INTEGER NOT NULL CHECK(supplies>0),
    used INTEGER NOT NULL DEFAULT 0, returned INTEGER NOT NULL DEFAULT 0, opening INTEGER NOT NULL REFERENCES events(id),
    closed INTEGER, result TEXT, event INTEGER REFERENCES events(id), before INTEGER, after INTEGER,
    UNIQUE(case_id,year), CHECK(patient<>healer), CHECK((closed IS NULL)=(result IS NULL)),
    CHECK(used>=0 AND returned>=0 AND used+returned<=supplies AND (closed IS NULL OR used+returned=supplies))
);
CREATE INDEX spiritual_clinic_use ON spiritual_appointments(facility,year);
CREATE UNIQUE INDEX one_pending_spiritual_appointment ON spiritual_appointments(patient) WHERE closed IS NULL;
CREATE TABLE spiritual_case_reviews(
    case_id INTEGER NOT NULL REFERENCES spiritual_cases(id), year INTEGER NOT NULL,
    result TEXT NOT NULL, PRIMARY KEY(case_id,year)
);
CREATE VIEW clinic_admissions AS
    SELECT facility,year,service,subject,person,provider FROM clinic_service_uses
    UNION ALL SELECT facility,year,'spiritual care',case_id,patient,healer FROM spiritual_appointments;
"""


def requests(db, year, seed):
    """Requests.

    Parameters: db, year, seed.
    """
    rows = db.execute("""SELECT
        c.id,
        c.person,
        p.home,
        c.family,
        c.burden,
        c.threshold,
        p.loyalty
    FROM spiritual_conditions c JOIN people p ON p.id=c.person
        WHERE c.ended IS NULL AND p.death IS NULL AND c.burden>=c.threshold
          AND NOT EXISTS(SELECT 1 FROM spiritual_cases a WHERE a.condition_id=c.id
                         AND (a.ended IS NULL OR a.next_review>?))
          AND NOT EXISTS(SELECT 1 FROM away_residents r WHERE r.person=p.id)
          AND NOT EXISTS(SELECT 1 FROM secluded_studies s WHERE s.person=p.id AND s.ended IS NULL)
        ORDER BY c.id""", (year,)).fetchall()
    for condition, patient, home, family, burden, threshold, loyalty in rows:
        signal = conditions.FAMILIES[family].signal
        urgency = min(4, 1 + (burden - threshold) // 15)
        rng = rng_for(seed, 'spiritual care preference', condition, year)
        consent = int(rng.randrange(100) < min(97, 56 + 8 * urgency + loyalty // 8))
        research = int(consent and rng.randrange(100) < loyalty)
        db.execute("""INSERT INTO spiritual_cases(condition_id,patient,site,opened,signal,urgency,
            consent,research_consent,next_review,ended,outcome) VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
                   (condition, patient, home, year, signal, urgency, consent, research, year if consent else year + 3,
                    None if consent else year, None if consent else 'declined'))


def assess(db, seed, year, case, site, signal, actual, healer, skill, qualified):
    """Assess.

    Parameters: db, seed, year, case, site, signal, actual, healer, skill, qualified.
    """
    experience = expertise.proficiency(db, healer, 'healer')
    clarity = db.execute('SELECT clarity FROM spirit_senses WHERE person=?', (healer,)).fetchone()
    confidence = min(94, 30 + skill // 4 + qualified * 10 + experience //
                     5 + (clarity[0] // 6 if clarity else 0))
    known = field_studies.known(db, healer, site, 'spiritual care', signal, year)
    if known and known[2] == 'promising':
        confidence = min(97, confidence + min(10, known[3]))
    if db.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='discovered_principles'"
    ).fetchone():
        principles = db.execute(
            'SELECT count(*) FROM discovered_principles WHERE site=? AND confidence>=50',
            (site,),
        ).fetchone()[0]
        if principles:
            confidence = min(97, confidence + min(6, principles * 2))
    alternatives = [name for name, definition in conditions.FAMILIES.items()
                    if definition.signal == signal and name != actual]
    rng = rng_for(seed, 'spiritual assessment', case, healer, year)
    guess = actual if not alternatives or rng.randrange(
        100) < confidence else rng.choice(alternatives)
    return guess, confidence


def book(db, year, seed, case, patient, site, signal, actual):
    """Book.

    Parameters: db, year, seed, case, patient, site, signal, actual.
    """
    if tasks.obstacle(db, patient, site) or not reservations.available(db, patient, 'inner practice'):
        return 'patient unavailable'
    facility = clinic_operations.facility(db, site)
    if not facility:
        return 'no local dispensary'
    if not facility_access.decide(db, facility, 'spiritual care', year, case, patient):
        return 'access unavailable'
    if not clinic_operations.slots(db, site, year, 'spiritual care'):
        return 'waiting for a place'
    candidates = db.execute("""SELECT
        p.id,
        p.comprehension,
        f.qualified
    FROM professions f
        JOIN people p ON p.id=f.person WHERE p.home=? AND p.death IS NULL AND p.id<>?
          AND f.profession='healer' AND (f.qualified=1 OR p.realm>=1)
          AND NOT EXISTS(SELECT 1 FROM away_residents a WHERE a.person=p.id)
          AND NOT EXISTS(SELECT 1 FROM illness_episodes i WHERE i.person=p.id AND i.resolved IS NULL)
          AND NOT EXISTS(SELECT 1 FROM spiritual_appointments a WHERE a.healer=p.id
              AND a.case_id=? AND a.result='failed' AND a.year>=?-2)
        ORDER BY f.qualified DESC,p.realm DESC,p.comprehension DESC,p.id""",
                            (site, patient, case, year)).fetchall()
    for healer, skill, qualified in candidates:
        if tasks.obstacle(db, healer, site) or not reservations.available(db, healer, 'instruction'):
            continue
        guess, confidence = assess(db, seed, year, case, site, signal,
                                   actual, healer, skill, qualified)
        method = conditions.FAMILIES[guess].method
        now = scheduler.year_tick(year)
        duration = 90 if guess == 'overload scar' else 45
        db.execute('SAVEPOINT care_appointment')
        try:
            work = tasks.start(db, actor=healer, site=site, activity='provide spiritual care',
                               slot='instruction', now=now, duration=duration,
                               context={'case': case, 'patient': patient, 'facility': facility},
                               motive=f'Consented assessment of {signal} and {method}')
            if not work or not reservations.acquire(db, patient, 'inner practice', 'work', work,
                                                    method, now, now + duration):
                raise tasks.Unavailable('appointment conflict')
            if not db.execute('UPDATE medicine_stock SET doses=doses-1 WHERE settlement=? AND doses>0',
                              (site,)).rowcount:
                raise tasks.Unavailable('waiting for clinic supplies')
            event = record(db, year, 'spiritual_care_started', healer,
                           f'Booked care work #{work} at dispensary #{facility}')
            db.execute("""INSERT INTO spiritual_appointments(work,case_id,facility,year,patient,healer,
                hypothesis,confidence,method,supplies,opening) VALUES(?,?,?,?,?,?,?,?,?,1,?)""",
                       (work, case, facility, year, patient, healer, guess, confidence, method, event))
        except tasks.Unavailable as exc:
            db.execute('ROLLBACK TO care_appointment')
            return str(exc)
        finally:
            db.execute('RELEASE care_appointment')
        return 'booked'
    return 'waiting for a specialist'


def step(world, year):
    """Step.

    Parameters: world, year.
    """
    db = world.db
    seed = int(world.meta('seed'))
    db.execute("""UPDATE spiritual_cases AS a SET ended=?,outcome='no longer seeking care',next_review=?
        WHERE a.ended IS NULL AND NOT EXISTS(SELECT 1 FROM spiritual_conditions c
            JOIN people p ON p.id=c.person WHERE c.id=a.condition_id AND c.ended IS NULL
            AND c.burden>=c.threshold AND p.death IS NULL AND p.home=a.site)
        AND NOT EXISTS(SELECT 1 FROM spiritual_appointments w WHERE w.case_id=a.id AND w.closed IS NULL)""",
               (year, year))
    requests(db, year, seed)
    rows = db.execute("""SELECT
        a.id,
        a.patient,
        a.site,
        a.signal,
        c.family
    FROM spiritual_cases a
        JOIN spiritual_conditions c ON c.id=a.condition_id
        WHERE a.ended IS NULL AND a.consent AND a.next_review<=?
          AND NOT EXISTS(SELECT 1 FROM spiritual_case_reviews r WHERE r.case_id=a.id AND r.year=?)
          AND NOT EXISTS(SELECT 1 FROM spiritual_appointments w WHERE w.case_id=a.id AND w.closed IS NULL)
        ORDER BY a.site,a.urgency DESC,a.opened,a.id""", (year, year)).fetchall()
    for case, patient, site, signal, family in rows:
        result = book(db, year, seed, case, patient, site, signal, family)
        db.execute('INSERT INTO spiritual_case_reviews VALUES(?,?,?)', (case, year, result))


def resolve(db, order):
    """Resolve.

    Parameters: db, order.
    """
    year = order.due // scheduler.DAYS_PER_YEAR
    row = db.execute("""SELECT
        a.case_id,
        a.patient,
        a.facility,
        a.hypothesis,
        a.confidence,
        c.id,
        c.family,
        c.burden,
        c.ended,
        b.consent,
        b.ended,
        f.closed,
        f.condition
    FROM spiritual_appointments a JOIN spiritual_cases b ON b.id=a.case_id
        JOIN spiritual_conditions c ON c.id=b.condition_id JOIN civic_facilities f ON f.id=a.facility
        WHERE a.work=? AND a.healer=? AND a.closed IS NULL""", (order.id, order.actor)).fetchone()
    if not row:
        return tasks.Outcome('appointment unavailable', 'interrupted', 0)
    case, patient, facility, guess, confidence, condition, family, before, ended, consent, closed, retired, state = row
    if (order.context != {'case': case, 'patient': patient, 'facility': facility} or
            ended is not None or closed is not None or retired is not None or state < 20 or
            not consent or tasks.obstacle(db, patient, order.site) or
            not facility_access.decide(db, facility, 'spiritual care', year, case, patient) or
            not db.execute("""SELECT 1 FROM practice_reservations WHERE person=?
                AND owner_type='work' AND owner_id=? AND released IS NULL AND due>=?""",
                           (patient, order.id, order.due)).fetchone()):
        return tasks.Outcome('consent, place, condition or participant changed', 'interrupted', 0)
    seed = int(db.execute("SELECT value FROM meta WHERE key='seed'").fetchone()[0])
    roll = rng_for(seed, 'care outcome', case, order.id).randrange(100)
    if guess == family:
        relief = 8 + confidence // 5 if roll < confidence else 4
        result = 'stabilized' if relief <= 4 else 'improved'
    else:
        relief = -3 if roll >= 80 else 0
        result = 'adverse resonance' if relief < 0 else 'refer for reassessment'
    if relief:
        conditions.change(db, patient, year, family, -relief, 'care work', order.id, result)
    after = db.execute('SELECT burden FROM spiritual_conditions WHERE id=?',
                       (condition,)).fetchone()[0]
    db.execute('UPDATE spiritual_appointments SET before=?,after=? WHERE work=?',
               (before, after, order.id))
    expertise.credit(db, order.actor, 'healer', year, 'spiritual care', 2 if relief > 0 else 1)
    return tasks.Outcome(result, 'completed' if relief > 0 else 'failed')


def close(db, order, tick, status):
    """Close.

    Parameters: db, order, tick, status.
    """
    row = db.execute("""SELECT
        case_id,
        supplies,
        opening,
        before,
        after
    FROM spiritual_appointments
        WHERE work=? AND closed IS NULL""", (order.id,)).fetchone()
    if not row:
        return
    case, supplies, opening, before, after = row
    year = tick // scheduler.DAYS_PER_YEAR
    refund = supplies if status == 'interrupted' else 0
    if refund:
        db.execute('UPDATE medicine_stock SET doses=doses+? WHERE settlement=?', (refund, order.site))
    reason = db.execute('SELECT result FROM work_orders WHERE id=?', (order.id,)).fetchone()[0]
    event = provenance.record_after(db, year, 'spiritual_care_' + status, order.actor,
                                    f'Care work #{order.id} ended with {reason}', ((opening, 'appointment'),))
    db.execute("""UPDATE spiritual_appointments SET closed=?,result=?,event=?,used=?,returned=?
        WHERE work=?""", (tick, status, event, supplies - refund, refund, order.id))
    if after == 0:
        db.execute("""UPDATE spiritual_cases SET ended=?,outcome='cleared',next_review=? WHERE id=?""",
                   (year, year + 1, case))
    else:
        db.execute('UPDATE spiritual_cases SET next_review=? WHERE id=?', (year + 1, case))


def study(db, year):
    """Study.

    Parameters: db, year.
    """
    rows = db.execute("""SELECT a.work,a.patient,a.healer,c.site,c.signal,a.method,a.before-a.after
        FROM spiritual_appointments a JOIN spiritual_cases c ON c.id=a.case_id
        WHERE c.research_consent=1 AND a.result IN ('completed','failed')
          AND a.closed BETWEEN ? AND ? AND a.before IS NOT NULL AND a.after IS NOT NULL
          AND NOT EXISTS(SELECT 1 FROM applied_observations o
              WHERE o.source_type='care outcome' AND o.source_id=a.work)
        ORDER BY a.closed,a.work""", (scheduler.year_tick(max(0, year - 4)), scheduler.year_tick(year))).fetchall()
    for work, patient, healer, site, signal, method, change in rows:
        field_studies.observe(db, year, site, 'spiritual care', signal, method, 'care outcome', work, change,
                              ('healer', 'scribe'), exclude=(patient, healer))


def inspect(db, person, page=1):
    """Inspect.

    Parameters: db, person, page.
    """
    for row in page_rows(db, """SELECT a.id,a.site,a.opened,a.signal,a.consent,a.research_consent,
        a.outcome,c.id,c.family,a.next_review FROM spiritual_cases a
        JOIN spiritual_conditions c ON c.id=a.condition_id WHERE a.patient=?
        ORDER BY a.opened DESC,a.id DESC""", (person,), page):
        case, site, opened, signal, consent, research, outcome, condition, actual, due = row
        print(f'Case #{case} | site #{site} | {opened} | {outcome or "open"} | next review {due}')
        print(
            f'  Patient signal {signal} | consent {bool(consent)} | research consent {bool(research)}')
        print(f'  Observer only | condition #{condition} {actual}')
        for year, state in db.execute("""SELECT
            year,
            result
        FROM spiritual_case_reviews
                WHERE case_id=? ORDER BY year DESC LIMIT 3""", (case,)):
            print(f'  Review {year} | {state}')
        for work, provider, guess, confidence, method, used, returned, before, after, status in db.execute("""SELECT
            a.work,
            a.healer,
            a.hypothesis,
            a.confidence,
            a.method,
            a.used,
            a.returned,
            a.before,
            a.after,
            w.result
        FROM spiritual_appointments a JOIN work_orders w ON w.id=a.work
            WHERE a.case_id=? ORDER BY a.work DESC LIMIT 5""", (case,)):
            print(
                f'  Work #{work} | healer #{provider} | hypothesis {guess} ({confidence}%) | {method}')
            print(
                f'    {status or "active"} | used {used}, refunded {returned} | burden {before} -> {after}')
