"""Source citations for each newly acquired technique."""

from mandate_sim.runtime.registry import page_rows


SCHEMA = """
CREATE TABLE knowledge_provenance(
    person INTEGER NOT NULL,
    technique INTEGER NOT NULL,
    learned INTEGER NOT NULL,
    source_type TEXT NOT NULL CHECK(source_type IN (
        'teacher','manuscript','public folio','sect vault','legacy cache','field discovery',
        'expedition','composite trial','soul echo','visitor teaching','oath teaching','self invention','unrecorded')),
    source_id INTEGER,
    source_person INTEGER REFERENCES people(id),
    source_manuscript INTEGER REFERENCES manuscripts(id),
    source_folio INTEGER REFERENCES folios(id),
    confidence INTEGER NOT NULL CHECK(confidence BETWEEN 0 AND 100),
    note TEXT NOT NULL,
    PRIMARY KEY(person,technique),
    FOREIGN KEY(person,technique) REFERENCES knowledge(person,technique),
    CHECK((source_type='teacher')=(source_person IS NOT NULL)),
    CHECK((source_type='manuscript')=(source_manuscript IS NOT NULL)),
    CHECK((source_type='public folio')=(source_folio IS NOT NULL))
);
CREATE INDEX technique_acquisition_sources ON knowledge_provenance(technique,learned,source_type);
CREATE INDEX acquisition_by_source ON knowledge_provenance(source_type,source_id,learned);
"""


def upgrade_source_types(db):
    """Upgrade source types.

    Parameters: db.
    """
    row = db.execute(
        "SELECT sql FROM sqlite_master WHERE type='table' AND name='knowledge_provenance'").fetchone()
    if not row or "'self invention'" in row[0]:
        return
    table = SCHEMA.split(';', 1)[0].replace('CREATE TABLE knowledge_provenance(',
                                            'CREATE TABLE knowledge_provenance_rebuild(', 1)
    db.execute(table)
    columns = 'person,technique,learned,source_type,source_id,source_person,source_manuscript,source_folio,confidence,note'
    db.execute(
        f'INSERT INTO knowledge_provenance_rebuild ({columns}) SELECT {columns} FROM knowledge_provenance')
    db.execute('DROP TABLE knowledge_provenance')
    db.execute('ALTER TABLE knowledge_provenance_rebuild RENAME TO knowledge_provenance')
    for statement in SCHEMA.split(';')[1:]:
        if statement.strip():
            db.execute(statement)


def record(db, year, person, technique, *, source=None, manuscript=None,
           source_type=None, source_id=None, folio=None):
    """Record.

    Parameters: db, year, person, technique, source, manuscript, source_type, source_id, folio.
    """
    if source_type is None:
        if folio is not None:
            source_type, source_id = 'public folio', folio
        elif manuscript is not None:
            source_type, source_id = 'manuscript', manuscript
        elif source is not None:
            source_type, source_id = 'teacher', source
        else:
            source_type = 'unrecorded'
    if source_type not in ('teacher', 'manuscript', 'public folio', 'sect vault', 'legacy cache',
                           'field discovery', 'expedition', 'composite trial', 'soul echo',
                           'visitor teaching', 'oath teaching', 'self invention', 'unrecorded'):
        raise ValueError('Unknown technique source type')
    if source_type == 'teacher' and source is None:
        raise ValueError('Teacher citations require a source person')
    if source_type == 'manuscript' and manuscript is None:
        raise ValueError('Manuscript citations require a manuscript')
    if source_type == 'public folio' and folio is None:
        raise ValueError('Public folio citations require a folio')
    if source_type not in ('teacher', 'manuscript', 'public folio', 'unrecorded') and source_id is None:
        raise ValueError('Recorded discovery sources require a source record')
    if source_type == 'unrecorded' and source_id is not None:
        raise ValueError('Unknown technique sources cannot claim a source record')
    source_person = source if source_type == 'teacher' else None
    source_manuscript = manuscript if source_type == 'manuscript' else None
    source_folio = folio if source_type == 'public folio' else None
    notes = {
        'teacher': f'Person #{source_person} taught the technique',
        'manuscript': f'Manuscript #{source_manuscript} was the recorded source',
        'public folio': f'Public folio #{source_folio} was the recorded source',
        'sect vault': f'Sect vault copy #{source_id} was the recorded source',
        'legacy cache': f'Legacy cache #{source_id} was the recorded source',
        'field discovery': f'Field discovery #{source_id} was the recorded source',
        'expedition': f'Expedition record #{source_id} was the recorded source',
        'composite trial': f'Composite trial #{source_id} was the recorded source',
        'soul echo': f'Soul echo #{source_id} was the recorded source',
        'visitor teaching': f'Visitor record #{source_id} was the recorded source',
        'oath teaching': f'Oath record #{source_id} was the recorded source',
        'self invention': f'Technique #{source_id} was original work by person #{person}',
        'unrecorded': 'The acquisition mechanism did not identify a source',
    }
    confidence = 0 if source_type == 'unrecorded' else (100 if source_type in (
        'teacher', 'manuscript', 'public folio', 'sect vault', 'self invention') else 70)
    db.execute('''INSERT OR IGNORE INTO knowledge_provenance
        (person,technique,learned,source_type,source_id,source_person,source_manuscript,
         source_folio,confidence,note) VALUES(?,?,?,?,?,?,?,?,?,?)''',
               (person, technique, year, source_type, source_id, source_person, source_manuscript,
                source_folio, confidence, notes[source_type]))


def install(db):
    'Backfill known sources and conservatively label older unknown origins.'
    db.execute("UPDATE knowledge_provenance SET confidence=0 WHERE source_type='unrecorded'")
    for person, technique, learned, source, manuscript in db.execute('''SELECT
        person,
        technique,
        learned,
        source,
        manuscript
    FROM knowledge WHERE source IS NOT NULL OR manuscript IS NOT NULL
        ORDER BY person,technique'''):
        record(db, learned, person, technique, source=source, manuscript=manuscript)
    for person, technique, learned, founder in db.execute('''SELECT
        k.person,
        k.technique,
        k.learned,
        t.founder
    FROM knowledge k JOIN techniques t ON t.id=k.technique
        WHERE NOT EXISTS(SELECT 1 FROM knowledge_provenance p
            WHERE p.person=k.person AND p.technique=k.technique)
        ORDER BY k.person,k.technique'''):
        if founder == person:
            record(db, learned, person, technique, source_type='self invention', source_id=technique)
        else:
            record(db, learned, person, technique, source_type='unrecorded')


def inspect(db, person, page=1):
    """Inspect.

    Parameters: db, person, page.
    """
    exists = db.execute('SELECT 1 FROM people WHERE id=?', (person,)).fetchone()
    if not exists:
        print('No such person.')
        return
    rows = page_rows(db, '''SELECT k.technique,t.name,k.learned,k.mastery,p.source_type,p.source_id,
            p.source_person,p.source_manuscript,p.source_folio,p.confidence,p.note
        FROM knowledge k JOIN techniques t ON t.id=k.technique
        LEFT JOIN knowledge_provenance p ON p.person=k.person AND p.technique=k.technique
        WHERE k.person=? ORDER BY k.learned DESC,k.technique''', (person,), page)
    for technique, name, learned, mastery, kind, source_id, teacher, manuscript, folio, confidence, note in rows:
        kind = kind or 'legacy / unrecorded'
        print(f'#{technique} {name} | learned {learned} | mastery {mastery} | source {kind}')
        edition = db.execute("""SELECT
            e.id,
            e.manuscript,
            e.written,
            e.author,
            e.script
        FROM manuscript_acquisitions a
            JOIN manuscript_editions e ON e.id=a.edition WHERE a.person=? AND a.technique=?""",
                             (person, technique)).fetchone()
        if edition:
            identity, original, written, author, script = edition
            print(f'  Manuscript #{original} edition #{identity} | written {written}'
                  f' | author {author or "unrecorded"} | {script or "script unrecorded"}')
        if teacher is not None:
            print(f'  Teacher #{teacher} | confidence {confidence}%')
            lessons = db.execute('''SELECT
                x.curriculum,
                x.version,
                x.access,
                x.prerequisite_mastery,
                x.required_mastery,
                x.mastery_before,
                s.work
            FROM lecture_access_evidence x JOIN teaching_sessions s ON s.work=x.session
                JOIN curriculum_modules m ON m.curriculum=x.curriculum AND m.ordinal=s.ordinal
                JOIN work_orders w ON w.id=s.work
                WHERE x.person=? AND x.recorded=? AND m.technique=? AND w.actor=?
                ORDER BY s.work DESC LIMIT 1''', (person, learned, technique, teacher)).fetchone()
            if lessons:
                course, version, access, prior, required, starting, work = lessons
                print(f'  Lecture #{work} | curriculum #{course} v{version} | {access} admission '
                      f'| prerequisite {prior}/{required} | mastery before lesson {starting}')
            apprenticeship = db.execute('''SELECT
                access_type,
                student_age,
                loyalty,
                comprehension,
                technique_difficulty,
                mentor_mastery,
                prior_mastery,
                starting_mastery
            FROM discipleship_access_evidence WHERE student=? AND technique=? AND mentor=? AND year=?''',
                                        (person, technique, teacher, learned)).fetchone()
            if apprenticeship:
                path, age, loyalty, comprehension, difficulty, mentor_mastery, prior, starting = apprenticeship
                print(f'  Discipleship admission: {path} | age {age}, loyalty {loyalty}, '
                      f'comprehension {comprehension} | difficulty {difficulty}, teacher mastery {mentor_mastery} '
                      f'| learner mastery {prior} to {starting}')
        elif manuscript is not None:
            print(f'  Manuscript #{manuscript} | confidence {confidence}%')
        if kind == 'public folio':
            access = db.execute('''SELECT
                library,
                comprehension,
                literacy,
                difficulty,
                affinity,
                condition_before,
                source_manuscript,
                parent_folio
            FROM archive_access_evidence WHERE person=? AND technique=? AND year=? AND folio=?''',
                                (person, technique, learned, folio)).fetchone()
            if access:
                library, comprehension, literacy, difficulty, affinity, state, manuscript_source, parent = access
                print(f'  Archive #{library} admission: public | comprehension {comprehension}, literacy {literacy} '
                      f'| difficulty {difficulty}, affinity {affinity}, condition {state} '
                      f'| manuscript {manuscript_source or "none"}, parent folio {parent or "none"}')
        elif kind == 'sect vault':
            access = db.execute('''SELECT
                access,
                age,
                loyalty,
                membership_since,
                comprehension,
                literacy,
                required_difficulty,
                affinity,
                condition_before,
                source_manuscript
            FROM sect_vault_access_evidence WHERE person=? AND technique=? AND year=? AND copy=?''',
                                (person, technique, learned, source_id)).fetchone()
            if access:
                path, age, loyalty, joined, comprehension, literacy, difficulty, affinity, state, source = access
                print(f'  Vault admission: {path} | age {age}, loyalty {loyalty}, member since {joined} '
                      f'| comprehension {comprehension}, literacy {literacy} | difficulty {difficulty}, '
                      f'affinity {affinity}, copy condition {state} | manuscript #{source}')
        if folio is not None:
            chain = []
            current = folio
            while current is not None and len(chain) < 12:
                item = db.execute('''SELECT
                    id,
                    library,
                    source_manuscript,
                    parent_folio,
                    copied,
                    expires
                FROM folios WHERE id=?''', (current,)).fetchone()
                if item is None:
                    break
                chain.append(item)
                current = item[3]
            print(f'  Public folio #{folio} | confidence {confidence}%')
            for identity, library, origin, parent, copied, expires in chain:
                source = f'manuscript #{origin}' if origin is not None else f'folio #{parent}'
                print(
                    f'    Folio #{identity} at library #{library}, copied {copied}, expires {expires}; from {source}')
        elif source_id is not None and teacher is None and manuscript is None and kind != 'sect vault':
            print(f'  Record #{source_id} | confidence {confidence}% | {note}')
        else:
            print(f'  Confidence {confidence}% | {note}')
