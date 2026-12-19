"""Sect curricula, paid instruction, local attendance and demonstrated learning."""

from mandate_sim.cultivation.cultivation import compatible, learn
from mandate_sim.cultivation import group_practice
from mandate_sim.institutions import written_languages
from mandate_sim.economy.production import consume
from mandate_sim.institutions.sect_finance import post
from mandate_sim.runtime import scheduler, tasks
from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world.civilization import record


SCHEMA = """
CREATE TABLE curricula(
    id INTEGER PRIMARY KEY,
    sect INTEGER NOT NULL REFERENCES organizations(id),
    editor INTEGER NOT NULL REFERENCES people(id),
    authored INTEGER NOT NULL,
    previous INTEGER REFERENCES curricula(id),
    version INTEGER NOT NULL,
    core INTEGER NOT NULL REFERENCES techniques(id),
    ceiling INTEGER NOT NULL,
    retired INTEGER,
    UNIQUE(sect,version)
);
CREATE UNIQUE INDEX sect_syllabus ON curricula(sect) WHERE retired IS NULL;
CREATE TABLE curriculum_modules(
    curriculum INTEGER NOT NULL REFERENCES curricula(id),
    ordinal INTEGER NOT NULL,
    technique INTEGER NOT NULL REFERENCES techniques(id),
    requires INTEGER,
    threshold INTEGER NOT NULL CHECK(threshold BETWEEN 0 AND 100),
    mastery_target INTEGER NOT NULL CHECK(mastery_target BETWEEN 1 AND 100),
    PRIMARY KEY(curriculum,ordinal),
    FOREIGN KEY(curriculum,requires) REFERENCES curriculum_modules(curriculum,ordinal),
    CHECK(requires IS NULL OR requires<ordinal)
);
CREATE TABLE teaching_sessions(
    work INTEGER PRIMARY KEY REFERENCES work_orders(id),
    curriculum INTEGER NOT NULL,
    ordinal INTEGER NOT NULL,
    public INTEGER NOT NULL,
    capacity INTEGER NOT NULL,
    funds INTEGER NOT NULL CHECK(funds>0),
    glossary INTEGER REFERENCES service_lots(id),
    settled INTEGER,
    result TEXT,
    FOREIGN KEY(curriculum,ordinal) REFERENCES curriculum_modules(curriculum,ordinal)
);
CREATE UNIQUE INDEX scheduled_class ON teaching_sessions(curriculum) WHERE settled IS NULL;
CREATE TABLE lecture_attendance(
    session INTEGER NOT NULL REFERENCES teaching_sessions(work),
    person INTEGER NOT NULL REFERENCES people(id),
    prior INTEGER NOT NULL,
    final INTEGER NOT NULL,
    confidence INTEGER NOT NULL,
    outcome TEXT NOT NULL,
    PRIMARY KEY(session,person)
);
CREATE INDEX student_attendance ON lecture_attendance(person,session);
CREATE TABLE curriculum_awards(
    curriculum INTEGER NOT NULL REFERENCES curricula(id),
    person INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    session INTEGER NOT NULL REFERENCES teaching_sessions(work),
    PRIMARY KEY(curriculum,person)
);
"""

ACCESS_SCHEMA = """
CREATE TABLE lecture_access_evidence(
    session INTEGER NOT NULL REFERENCES teaching_sessions(work),
    person INTEGER NOT NULL REFERENCES people(id),
    curriculum INTEGER NOT NULL REFERENCES curricula(id),
    version INTEGER NOT NULL,
    access TEXT NOT NULL CHECK(access IN ('member','public')),
    prerequisite_technique INTEGER REFERENCES techniques(id),
    prerequisite_mastery INTEGER NOT NULL CHECK(prerequisite_mastery BETWEEN 0 AND 100),
    required_mastery INTEGER NOT NULL CHECK(required_mastery BETWEEN 0 AND 100),
    mastery_before INTEGER NOT NULL CHECK(mastery_before BETWEEN 0 AND 100),
    recorded INTEGER NOT NULL,
    PRIMARY KEY(session,person)
);
CREATE INDEX lecture_access_person ON lecture_access_evidence(person,recorded DESC,session);
"""


def teachers(db, sect, site, year):
    """Teachers.

    Parameters: db, sect, site, year.
    """
    return db.execute("""SELECT
        m.person,
        k.technique,
        k.mastery,
        t.parent,
        p.realm,
        p.comprehension
    FROM memberships m JOIN people p ON p.id=m.person
        JOIN knowledge k ON k.person=p.id JOIN techniques t ON t.id=k.technique
        WHERE m.organization=? AND m.kind='sect' AND p.home=? AND p.death IS NULL
            AND p.birth<=?-21 AND k.mastery>=52 AND t.lost_year IS NULL
            AND NOT EXISTS(SELECT 1 FROM away_residents WHERE person=p.id)
            AND NOT EXISTS(SELECT 1 FROM illness_episodes WHERE person=p.id AND resolved IS NULL)
            AND NOT EXISTS(SELECT 1 FROM secluded_studies WHERE person=p.id AND ended IS NULL)
        ORDER BY k.mastery+p.comprehension DESC,p.id,k.technique
    """, (sect, site, year)).fetchall()


def syllabus(db, sect, site, year, faculty):
    """Syllabus.

    Parameters: db, sect, site, year, faculty.
    """
    old = db.execute("""SELECT
        id,
        version,
        core,
        authored
    FROM curricula WHERE sect=? AND retired IS NULL
    """, (sect,)).fetchone()
    known = {row[1] for row in faculty}
    if old:
        available = all(t in known for t, in db.execute(
            'SELECT technique FROM curriculum_modules WHERE curriculum=?', (old[0],)))
        if available and (year - old[3] < 20 or faculty[0][1] == old[2]):
            return old[0]
    if not db.execute("""
        UPDATE craft_stock SET units=units-1 WHERE settlement=? AND product='paper' AND units>=1
    """, (site,)).rowcount:
        return old[0] if old else None
    editor, core, mastery, parent, realm, _ = faculty[0]
    if old:
        db.execute('UPDATE curricula SET retired=? WHERE id=?', (year, old[0]))
        from mandate_sim.runtime import dependencies
        dependencies.publish(db, 'curriculum', old[0], scheduler.year_tick(
            year), 'curriculum version retired')
    identity = db.execute("""
        INSERT INTO curricula(sect,editor,authored,previous,version,core,ceiling)
        VALUES(?,?,?,?,?,?,?)
    """, (sect, editor, year, old[0] if old else None, old[1] + 1 if old else 1, core, realm)).lastrowid
    sequence = []
    if parent in known:
        sequence.append(parent)
    for component, in db.execute("""
        SELECT precursor FROM composite_lineage WHERE technique=? ORDER BY ordinal
    """, (core,)):
        if component in known and component not in sequence and len(sequence) < 3:
            sequence.append(component)
    sequence.append(core)
    for index, technique in enumerate(sequence, 1):
        db.execute('INSERT INTO curriculum_modules VALUES(?,?,?,?,?,?)',
                   (identity, index, technique, index - 1 if index > 1 else None,
                    25 if index > 1 else 0, 45 if technique == core else 25))
    record(db, year, 'curriculum_authored', editor,
           f'Compiled curriculum #{identity} for sect #{sect} with {len(sequence)} modules')
    return identity


def students(db, sect, site, teacher, curriculum, ordinal, public, year, limit, session=None):
    """Students.

    Parameters: db, sect, site, teacher, curriculum, ordinal, public, year, limit, session.
    """
    rows = db.execute("""
        SELECT p.id,p.root,p.physique,p.comprehension,p.bone,coalesce(k.mastery,0),
            t.affinity,t.difficulty,m.person IS NOT NULL,prerequisite.technique,
            coalesce(previous.mastery,0),c.threshold
        FROM curriculum_modules c JOIN techniques t ON t.id=c.technique
        JOIN people p ON p.home=? AND p.death IS NULL
        LEFT JOIN memberships m ON m.person=p.id AND m.organization=? AND m.kind='sect'
        LEFT JOIN knowledge k ON k.person=p.id AND k.technique=t.id
        LEFT JOIN curriculum_modules prerequisite ON prerequisite.curriculum=c.curriculum
            AND prerequisite.ordinal=c.requires
        LEFT JOIN knowledge previous ON previous.person=p.id AND previous.technique=prerequisite.technique
        WHERE c.curriculum=? AND c.ordinal=? AND p.id<>? AND p.birth<=?-14
            AND (m.person IS NOT NULL OR ?=1) AND coalesce(k.mastery,0)<c.mastery_target
            AND coalesce(previous.mastery,0)>=c.threshold
            AND (p.physique>0 OR (p.root>0 AND t.affinity IN (0,p.root)))
            AND NOT EXISTS(SELECT 1 FROM away_residents WHERE person=p.id)
            AND NOT EXISTS(SELECT 1 FROM illness_episodes WHERE person=p.id AND resolved IS NULL)
            AND NOT EXISTS(SELECT 1 FROM secluded_studies WHERE person=p.id AND ended IS NULL)
            AND NOT EXISTS(SELECT 1 FROM work_orders WHERE actor=p.id AND status='active')
            AND NOT EXISTS(SELECT 1 FROM lecture_attendance a JOIN teaching_sessions s ON s.work=a.session
                WHERE a.person=p.id AND s.settled=?)
            AND (? IS NULL OR EXISTS(SELECT 1 FROM group_places g
                JOIN practice_reservations r ON r.id=g.reserved WHERE g.work=? AND g.person=p.id
                AND g.accepted=1 AND g.ended IS NULL AND r.released IS NULL AND r.due>=?))
        ORDER BY m.person IS NOT NULL DESC,k.mastery DESC,(p.id*127+?*991)%65537,p.id LIMIT ?
    """, (site, sect, curriculum, ordinal, teacher, year, int(public), year,
          session, session, scheduler.year_tick(year), year, limit))
    return rows.fetchall()


def plan(db, year):
    """Plan.

    Parameters: db, year.
    """
    sponsors = db.execute("""SELECT
        o.id,
        o.home,
        c.doctrine,
        e.balance
    FROM organizations o
        JOIN sect_endowments e ON e.sect=o.id JOIN sect_charters c ON c.organization=o.id
        JOIN settlements s ON s.id=o.home
        WHERE o.kind='sect' AND o.dissolved IS NULL AND e.balance>=12 AND s.shortage=0
            AND (o.id+?)%3=0 ORDER BY o.id
    """, (year,)).fetchall()
    for sect, site, doctrine, balance in sponsors:
        faculty = teachers(db, sect, site, year)
        if not faculty:
            continue
        course = syllabus(db, sect, site, year, faculty)
        if not course:
            continue
        public = doctrine == 'outreach'
        modules = db.execute("""SELECT
            ordinal,
            technique
        FROM curriculum_modules WHERE curriculum=? ORDER BY ordinal DESC
        """, (course,)).fetchall()
        for ordinal, technique in modules:
            teacher = next((row[0] for row in faculty if row[1] == technique and not db.execute(
                "SELECT 1 FROM work_orders WHERE actor=? AND status='active'", (row[0],)).fetchone()), None)
            if not teacher:
                continue
            size = min(16, 3 + balance // 8)
            candidates = students(db, sect, site, teacher, course, ordinal, public, year, size * 3)
            if not candidates:
                continue
            funds = 2 + size // 4
            work = tasks.start(db, actor=teacher, site=site, activity='give lecture', slot='instruction',
                               now=scheduler.year_tick(year), duration=scheduler.DAYS_PER_YEAR,
                               context={'course': course, 'method': technique},
                               motive=f'sect #{sect} requested curriculum #{course} module {ordinal}', capacity=3)
            if not work:
                continue
            if not post(db, sect, year, 'lecture escrow', -funds, teacher):
                tasks.interrupt(db, tasks.lookup(db, work),
                                scheduler.year_tick(year), 'funding unavailable')
                break
            db.execute("""
                INSERT INTO teaching_sessions(work,curriculum,ordinal,public,capacity,funds)
                VALUES(?,?,?,?,?,?)
            """, (work, course, ordinal, int(public), size, funds))
            enrolled = group_practice.enroll(db, work, sect, technique, 'lecture', size, 1,
                                             (row[0] for row in candidates))
            if not enrolled:
                tasks.interrupt(db, tasks.lookup(db, work),
                                scheduler.year_tick(year), 'no accepted places')
            break


def award(db, course, person, year, work):
    """Award.

    Parameters: db, course, person, year, work.
    """
    missing = db.execute("""
        SELECT 1 FROM curriculum_modules c LEFT JOIN knowledge k
            ON k.person=? AND k.technique=c.technique
        WHERE c.curriculum=? AND coalesce(k.mastery,0)<c.mastery_target LIMIT 1
    """, (person, course)).fetchone()
    if not missing and db.execute('INSERT OR IGNORE INTO curriculum_awards VALUES(?,?,?,?)',
                                  (course, person, year, work)).rowcount:
        record(db, year, 'curriculum_completed', person,
               f'Completed curriculum #{course} at lecture #{work}')


def resolve(db, order):
    """Resolve.

    Parameters: db, order.
    """
    year = order.due // scheduler.DAYS_PER_YEAR
    row = db.execute("""SELECT
        s.curriculum,
        s.ordinal,
        s.public,
        s.capacity,
        s.funds,
        c.sect,
        m.technique,
        k.mastery
    FROM teaching_sessions s JOIN curricula c ON c.id=s.curriculum
        JOIN curriculum_modules m ON m.curriculum=c.id AND m.ordinal=s.ordinal
        JOIN organizations o ON o.id=c.sect JOIN memberships a ON a.organization=o.id
        JOIN knowledge k ON k.person=a.person AND k.technique=m.technique
        WHERE s.work=? AND s.settled IS NULL AND c.retired IS NULL AND o.dissolved IS NULL
            AND o.home=? AND a.person=? AND k.mastery>=52
    """, (order.id, order.site, order.actor)).fetchone()
    if not row:
        return tasks.Outcome('teacher lost authorization', 'interrupted', 0)
    course, ordinal, public, size, funds, sect, technique, mastery = row
    if course != order.context['course'] or technique != order.context['method']:
        return tasks.Outcome('curriculum content changed', 'interrupted', 0)
    context = group_practice.learning_context(db, order)
    audience = students(db, sect, order.site, order.actor, course, ordinal, public, year, size,
                        session=order.id if context else None)
    if not audience:
        return tasks.Outcome('no eligible attendees', 'interrupted', 0)
    glossary = db.execute("""SELECT
        id,
        quality
    FROM service_lots WHERE product='glossary' AND site=?
            AND available>reserved AND expires>? ORDER BY expires,id LIMIT 1
    """, (order.site, year)).fetchone()
    clarity = 0
    if glossary and consume(db, glossary[0], year, 'lecture', order.id, 'shared glossary'):
        clarity = glossary[1] // 6
        db.execute('UPDATE teaching_sessions SET glossary=? WHERE work=?', (glossary[0], order.id))
    seed = int(db.execute("SELECT value FROM meta WHERE key='seed'").fetchone()[0])
    gained = 0
    version = db.execute('SELECT version FROM curricula WHERE id=?', (course,)).fetchone()[0]
    for (person, root, physique, mind, bone, prior, affinity, difficulty,
         is_member, prerequisite, prerequisite_mastery, required_mastery) in audience:
        if not compatible(root, physique, affinity):
            continue
        teaching = 0
        if context:
            script, notes, skill = context
            literacy = written_languages.skill(db, person, script, year)
            teaching = (skill - 50) // 4 + (min(6, literacy // 14) if notes else 0)
        chance = min(97, max(5, 30 + mind // 3 + mastery // 3 + clarity +
                     teaching + bone * 4 - difficulty // 2 - len(audience) // 2))
        roll = rng_for(seed, 'lecture', course, ordinal, year, person).randrange(100)
        final = prior
        outcome = 'unresolved'
        if roll < chance and mastery > prior:
            final = min(mastery, prior + 5 + (chance - roll) // 8)
            if not prior:
                learn(db, year, person, technique, source=order.actor, mastery=final)
            else:
                db.execute('UPDATE knowledge SET mastery=? WHERE person=? AND technique=?',
                           (final, person, technique))
            outcome = 'learned' if not prior else 'improved'
            gained += 1
            award(db, course, person, year, order.id)
        db.execute('INSERT INTO lecture_attendance VALUES(?,?,?,?,?,?)',
                   (order.id, person, prior, final, chance, outcome))
        if context:
            group_practice.assess(db, order, person, year, context, mind, roll, final - prior)
        db.execute('''INSERT INTO lecture_access_evidence
            (session,person,curriculum,version,access,prerequisite_technique,
             prerequisite_mastery,required_mastery,mastery_before,recorded)
            VALUES(?,?,?,?,?,?,?,?,?,?)''',
                   (order.id, person, course, version, 'member' if is_member else 'public',
                    prerequisite, prerequisite_mastery, required_mastery, prior, year))
    db.execute("""
        INSERT INTO personal_savings VALUES(?,?)
        ON CONFLICT(person) DO UPDATE SET amount=amount+excluded.amount
    """, (order.actor, funds))
    db.execute("UPDATE teaching_sessions SET settled=?,result='held' WHERE work=?", (year, order.id))
    record(db, year, 'lecture_held', order.actor,
           f'Lecture #{order.id} on technique #{technique}, {gained}/{len(audience)} made progress')
    return tasks.Outcome(f'{gained} of {len(audience)} students advanced')


def refund(db, work, year, status):
    """Refund.

    Parameters: db, work, year, status.
    """
    row = db.execute("""SELECT
        c.sect,
        s.funds
    FROM teaching_sessions s JOIN curricula c ON c.id=s.curriculum
        WHERE s.work=? AND s.settled IS NULL""", (work,)).fetchone()
    if not row:
        return
    sect, funds = row
    if not post(db, sect, year, 'lecture refund', funds):
        raise ValueError('Missing sect endowment for lecture refund')
    db.execute('UPDATE teaching_sessions SET settled=?,result=? WHERE work=?', (year, status, work))


def reconcile(db, year):
    """Reconcile.

    Parameters: db, year.
    """
    for work, sect, funds, status in db.execute("""SELECT
        s.work,
        c.sect,
        s.funds,
        w.status
    FROM teaching_sessions s
        JOIN curricula c ON c.id=s.curriculum JOIN work_orders w ON w.id=s.work
        WHERE s.settled IS NULL AND w.status<>'active' ORDER BY s.work
    """).fetchall():
        refund(db, work, year, status)


def inspect(db, work, page):
    """Inspect.

    Parameters: db, work, page.
    """
    session = db.execute("""SELECT
        s.curriculum,
        s.ordinal,
        s.public,
        s.capacity,
        s.funds,
        s.glossary,
        w.actor,
        w.site,
        w.status,
        m.technique
    FROM teaching_sessions s JOIN work_orders w ON w.id=s.work
        JOIN curriculum_modules m ON m.curriculum=s.curriculum AND m.ordinal=s.ordinal WHERE s.work=?
    """, (work,)).fetchone()
    if not session:
        print('Unknown lecture.')
        return
    course, module, public, size, funds, glossary, teacher, site, status, technique = session
    print(f'Course #{course} module {module} | technique #{technique} | teacher #{teacher} at #{site}')
    print(f'{status} | {"public" if public else "members"} | seats {size} | budget {funds}' +
          (f' | glossary lot #{glossary}' if glossary else ''))
    access_counts = db.execute("""SELECT access,count(*),min(version),max(version)
        FROM lecture_access_evidence WHERE session=? GROUP BY access ORDER BY access""", (work,)).fetchall()
    attendance_count = db.execute(
        'SELECT count(*) FROM lecture_attendance WHERE session=?', (work,)).fetchone()[0]
    recorded_access = sum(count for _, count, _, _ in access_counts)
    if access_counts:
        print('Access evidence: ' + '; '.join(f'{access} {count} (curriculum v{low}' +
              (f'-{high}' if high != low else '') + ')' for access, count, low, high in access_counts))
    if attendance_count > recorded_access:
        print(
            f'Admission basis not retained for {attendance_count-recorded_access} older attendees.')
    for person, prior, final, confidence, outcome in page_rows(db, """
        SELECT person,prior,final,confidence,outcome FROM lecture_attendance
        WHERE session=? ORDER BY person
    """, (work,), page):
        print(f'  #{person} {outcome} | mastery {prior} to {final} | chance {confidence}')


def curriculum(db, sect, page):
    """Curriculum.

    Parameters: db, sect, page.
    """
    for course, editor, year, version, core, ceiling, retired in page_rows(db, """
        SELECT id,editor,authored,version,core,ceiling,retired FROM curricula
        WHERE sect=? ORDER BY version DESC
    """, (sect,), page):
        print(f'#{course} v{version} by #{editor} in {year} | core #{core} | demonstrated realm {ceiling}' +
              (f' | retired {retired}' if retired else ''))
        sessions, attendees, public_readers, members = db.execute('''SELECT count(DISTINCT x.session),count(*),
                coalesce(sum(x.access='public'),0),coalesce(sum(x.access='member'),0)
            FROM lecture_access_evidence x WHERE x.curriculum=?''', (course,)).fetchone()
        print(f'  Admission history: {sessions} versioned sessions, {attendees} learners '
              f'({members} member, {public_readers} public)')
        for ordinal, technique, prerequisite, threshold, target in db.execute("""SELECT
            ordinal,
            technique,
            requires,
            threshold,
            mastery_target
        FROM curriculum_modules
            WHERE curriculum=? ORDER BY ordinal
        """, (course,)):
            print(f'  {ordinal}. #{technique} to mastery {target}' +
                  (f' | requires module {prerequisite} at {threshold}' if prerequisite else ''))
        for work, state in db.execute("""SELECT
            s.work,
            w.status
        FROM teaching_sessions s JOIN work_orders w ON w.id=s.work
            WHERE s.curriculum=? ORDER BY s.work DESC LIMIT 8
        """, (course,)):
            print(f'  Lecture #{work} {state}')
