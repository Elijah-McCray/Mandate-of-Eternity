"""Study journeys between settlements and consent-based cross-town teaching."""

from mandate_sim.world.civilization import record
from mandate_sim.cultivation.cultivation import compatible, learn, local_sources
from mandate_sim.economy.ferries import pass_through
from mandate_sim.economy import waystation_services
from mandate_sim.economy.roads import between
from mandate_sim.society.society import rng_for
from mandate_sim.runtime import reservations, scheduler


SCHEMA = """
CREATE TABLE study_journeys(
    id INTEGER PRIMARY KEY, person INTEGER NOT NULL REFERENCES people(id),
    origin INTEGER NOT NULL REFERENCES settlements(id), destination INTEGER NOT NULL REFERENCES settlements(id),
    host INTEGER NOT NULL REFERENCES organizations(id), began INTEGER NOT NULL, due INTEGER NOT NULL,
    stage TEXT NOT NULL CHECK(stage IN ('travel','study','return','completed','abandoned')), ended INTEGER,
    stipend INTEGER NOT NULL CHECK(stipend>=0), delay INTEGER NOT NULL DEFAULT 0,
    knowledge INTEGER REFERENCES techniques(id), CHECK(origin<>destination)
);
CREATE UNIQUE INDEX active_study_journey ON study_journeys(person) WHERE ended IS NULL;
CREATE INDEX study_journeys_due ON study_journeys(due,id) WHERE ended IS NULL;
CREATE TABLE journey_milestones(
    journey INTEGER NOT NULL REFERENCES study_journeys(id), year INTEGER NOT NULL,
    stage TEXT NOT NULL, location INTEGER NOT NULL REFERENCES settlements(id), note TEXT NOT NULL,
    PRIMARY KEY(journey,year,stage)
);
CREATE VIEW away_residents AS
    SELECT person FROM expedition_members WHERE released IS NULL
    UNION ALL
    SELECT person FROM study_journeys WHERE ended IS NULL
    UNION ALL
    SELECT person FROM secluded_studies WHERE ended IS NULL
    UNION ALL
    SELECT envoy FROM diplomatic_missions WHERE completed IS NULL;
"""


def milestone(db, year, trip, stage, location, note):
    """Milestone.

    Parameters: db, year, trip, stage, location, note.
    """
    db.execute('INSERT INTO journey_milestones VALUES(?,?,?,?,?)',
               (trip, year, stage, location, note))


def destinations(db, year):
    """Destinations.

    Parameters: db, year.
    """
    result = {}
    for first, second, condition in db.execute('''SELECT
        r.first,
        r.second,
        d.condition
    FROM regional_relations r JOIN roads d ON d.first=r.first AND d.second=r.second
        WHERE d.condition>=32 AND d.blocked_until<? AND ((r.pact_since IS NOT NULL AND r.trust>=58)
            OR EXISTS (
                SELECT 1 FROM sect_compacts x JOIN organizations a ON a.id=x.first
                JOIN organizations b ON b.id=x.second
                WHERE x.ended IS NULL AND x.purpose='visiting disciples'
                    AND min(a.home,b.home)=r.first AND max(a.home,b.home)=r.second))
        ORDER BY r.first,r.second''', (year,)):
        result.setdefault(first, []).append((second, condition))
        result.setdefault(second, []).append((first, condition))
    return result


def launch(world, year):
    """Launch.

    Parameters: world, year.
    """
    db = world.db
    seed = int(world.meta('seed'))
    accessible = destinations(db, year)
    for origin, neighbors in sorted(accessible.items()):
        if (origin + year) % 4:
            continue
        rng = rng_for(seed, 'study-journey', origin, year)
        peers = sorted(neighbors, key=lambda option: (-option[1], option[0]))
        for destination, condition in peers:
            host = db.execute('''SELECT o.id FROM organizations o JOIN people p ON p.id=o.leader
                JOIN settlements s ON s.id=o.home
                WHERE o.home=? AND o.kind='sect' AND o.dissolved IS NULL AND p.death IS NULL
                  AND s.shortage=0 AND s.qi>=48 AND EXISTS (
                      SELECT 1 FROM people teacher JOIN knowledge k ON k.person=teacher.id
                      WHERE teacher.home=o.home AND teacher.death IS NULL AND k.mastery>=38)
                ORDER BY o.id LIMIT 1''', (destination,)).fetchone()
            if host is None:
                continue
            students = db.execute('''SELECT p.id FROM people p JOIN settlements s ON s.id=p.home
                WHERE p.home=? AND p.death IS NULL AND ?-p.birth BETWEEN 18 AND 64
                  AND (p.root>0 OR p.physique>0) AND p.realm<10 AND p.comprehension>=62 AND s.shortage=0
                  AND NOT EXISTS (SELECT 1 FROM away_residents a WHERE a.person=p.id)
                  AND NOT EXISTS (SELECT 1 FROM councils c WHERE c.leader=p.id)
                  AND NOT EXISTS (SELECT 1 FROM study_journeys j WHERE j.person=p.id AND j.began>=?-8)
                  AND NOT EXISTS (SELECT 1 FROM illness_episodes i WHERE i.person=p.id AND i.resolved IS NULL)
                ORDER BY EXISTS (SELECT 1 FROM aspirations a WHERE a.person=p.id AND a.resolved IS NULL
                    AND a.goal='learn in another town') DESC,(p.id*39157+?)%100003,p.id''',
                                  (origin, year, year, rng.randrange(100003))).fetchall()
            student = next((candidate for candidate in students
                            if reservations.available(db, candidate[0], 'journey travel', 'journey', None)), None)
            if not student:
                break
            stipend = 4 + max(0, (50 - condition) // 8)
            db.execute('SAVEPOINT launch_journey')
            paid = db.execute('''UPDATE settlement_economy SET treasury=treasury-?
                WHERE settlement=? AND treasury>=?''', (stipend, origin, stipend)).rowcount
            if not paid:
                db.execute('ROLLBACK TO launch_journey')
                db.execute('RELEASE launch_journey')
                break
            pid = student[0]
            trip = db.execute('''INSERT INTO study_journeys(person,origin,destination,host,began,due,stage,stipend)
                VALUES(?,?,?,?,?,?,'travel',?)''', (pid, origin, destination, host[0], year, year + 1, stipend)).lastrowid
            if not reservations.acquire(db, pid, 'journey travel', 'journey', trip,
                                        f'study journey #{trip}', scheduler.year_tick(year), scheduler.year_tick(year + 1)):
                db.execute('ROLLBACK TO launch_journey')
                db.execute('RELEASE launch_journey')
                break
            db.execute('RELEASE launch_journey')
            milestone(db, year, trip, 'travel', origin, 'Departed by road')
            record(db, year, 'study_journey_started', pid,
                   f'Journey #{trip} to study in settlement #{destination}')
            break


def host_lesson(db, year, pid, destination, root, physique, comprehension, trip):
    """Host lesson.

    Parameters: db, year, pid, destination, root, physique, comprehension, trip.
    """
    for technique, teacher, mastery, affinity, difficulty, manuscript in local_sources(db, destination, year):
        if teacher == pid or manuscript is not None or mastery < 38:
            continue
        if not compatible(root, physique, affinity) or comprehension + mastery < difficulty + 20:
            continue
        if learn(db, year, pid, technique, teacher, mastery=20):
            return technique
    return None


def settle(db, year, trip, pid, origin, destination, stipend, outcome):
    """Settle.

    Parameters: db, year, trip, pid, origin, destination, stipend, outcome.
    """
    received = outcome == 'completed'
    town = destination if received else origin
    db.execute('UPDATE settlement_economy SET treasury=treasury+? WHERE settlement=?', (stipend, town))
    db.execute('UPDATE study_journeys SET stage=?,ended=?,stipend=0 WHERE id=?', (outcome, year, trip))
    reservations.release(db, pid, 'journey travel', 'journey',
                         trip, scheduler.year_tick(year), outcome)
    milestone(db, year, trip, outcome, origin,
              'Returned home' if received else 'Journey interrupted')
    record(db, year, 'study_journey_' + outcome, pid, f'Study journey #{trip} {outcome}')


def progress(db, year):
    """Progress.

    Parameters: db, year.
    """
    journeys = db.execute('''SELECT
        j.id,
        j.person,
        j.origin,
        j.destination,
        j.stage,
        j.stipend,
        j.delay,
        p.root,
        p.physique,
        p.comprehension,
        p.death,
        p.home,
        o.dissolved
    FROM study_journeys j JOIN people p ON p.id=j.person JOIN organizations o ON o.id=j.host
        WHERE j.ended IS NULL AND j.due<=? ORDER BY j.id''', (year,)).fetchall()
    for trip, pid, origin, destination, stage, stipend, delay, root, physique, skill, death, home, dissolved in journeys:
        if death is not None or origin != home or dissolved is not None:
            settle(db, year, trip, pid, origin, destination, stipend, 'abandoned')
            continue
        road = between(db, origin, destination)
        waiting = stage in ('travel', 'return') and (road is None or road.blocked_until >= year)
        if waiting:
            waiting = not pass_through(db, year, origin, destination, 'study journey', trip, 1)
        if waiting:
            if delay >= 2:
                settle(db, year, trip, pid, origin, destination, stipend, 'abandoned')
            else:
                db.execute('UPDATE study_journeys SET delay=delay+1,due=? WHERE id=?', (year + 1, trip))
                reservations.revise(db, pid, 'journey travel', 'journey', trip,
                                    scheduler.year_tick(year), scheduler.year_tick(year + 1), 'road delay')
                milestone(db, year, trip, 'delay', origin if stage ==
                          'travel' else destination, 'Road was closed')
            continue
        if stage == 'travel':
            fee = waystation_services.stay(db, trip, 'outbound', destination, year, stipend)
            db.execute("UPDATE study_journeys SET stage='study',due=? WHERE id=?", (year + 1, trip))
            reservations.revise(db, pid, 'journey travel', 'journey', trip,
                                scheduler.year_tick(year), scheduler.year_tick(year + 1), 'arrived to study')
            milestone(db, year, trip, 'study', destination,
                      f'Reached host sect; lodging fee {fee}' if fee else 'Reached host sect')
        elif stage == 'study':
            technique = host_lesson(db, year, pid, destination, root, physique,
                                    skill + waystation_services.rest_bonus(db, trip), trip)
            db.execute("UPDATE study_journeys SET stage='return',due=?,knowledge=? WHERE id=?",
                       (year + 1, technique, trip))
            reservations.revise(db, pid, 'journey travel', 'journey', trip,
                                scheduler.year_tick(year), scheduler.year_tick(year + 1), 'study completed')
            milestone(db, year, trip, 'return', destination,
                      f'Learned technique #{technique}' if technique else 'Finished without learning a new method')
        else:
            fee = waystation_services.stay(db, trip, 'return', origin, year, stipend)
            settle(db, year, trip, pid, origin, destination, stipend - fee, 'completed')


def step(world, year):
    """Step.

    Parameters: world, year.
    """
    progress(world.db, year)
    launch(world, year)


def inspect(db, person=None):
    """Inspect.

    Parameters: db, person.
    """
    for trip, pid, origin, target, year, stage, knowledge in db.execute('''SELECT
        id,
        person,
        origin,
        destination,
        began,
        stage,
        knowledge
    FROM study_journeys WHERE (? IS NULL OR person=?)
        ORDER BY began DESC,id DESC LIMIT 35''', (person, person)):
        print(f'Journey #{trip} | person #{pid} | #{origin} to #{target} | began {year} | {stage}' +
              (f' | learned #{knowledge}' if knowledge else ''))
        if person is not None:
            for when, location, phase, note in db.execute('''SELECT
                year,
                location,
                stage,
                note
            FROM journey_milestones
                WHERE journey=? ORDER BY year,stage''', (trip,)):
                print(f'  Year {when} | #{location} | {phase} | {note}')
