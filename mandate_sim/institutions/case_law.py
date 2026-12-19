"""Local legal precedent derived from resolved cases and appellate review."""

SCHEMA = """
CREATE TABLE precedents(
    case_id INTEGER PRIMARY KEY REFERENCES civil_cases(id), settlement INTEGER NOT NULL REFERENCES settlements(id),
    subject TEXT NOT NULL, published INTEGER NOT NULL, direction INTEGER NOT NULL CHECK(direction BETWEEN -8 AND 8),
    authority INTEGER NOT NULL CHECK(authority BETWEEN 1 AND 10), source TEXT NOT NULL
);
CREATE INDEX precedent_search ON precedents(settlement,subject,published DESC);
CREATE TABLE precedent_citations(
    case_id INTEGER NOT NULL REFERENCES civil_cases(id), precedent INTEGER NOT NULL REFERENCES precedents(case_id),
    influence INTEGER NOT NULL CHECK(influence BETWEEN -8 AND 8), PRIMARY KEY(case_id,precedent),
    CHECK(case_id<>precedent)
);
"""


def subject(db, event):
    """Subject.

    Parameters: db, event.
    """
    row = db.execute('SELECT kind FROM events WHERE id=?', (event,)).fetchone()
    return row[0] if row else 'unknown'


def publish(db, year):
    """Publish.

    Parameters: db, year.
    """
    rows = db.execute('''SELECT
        c.id,
        c.settlement,
        c.event,
        c.verdict,
        a.outcome
    FROM civil_cases c LEFT JOIN legal_appeals a ON a.case_id=c.id
        WHERE c.resolved IS NOT NULL AND c.resolved<=? AND c.verdict IN ('liable','dismissed','settled')
        AND (a.case_id IS NULL OR a.decided IS NOT NULL)
        AND NOT EXISTS(SELECT 1 FROM precedents p WHERE p.case_id=c.id)
        ORDER BY c.resolved,c.id''', (year,)).fetchall()
    for cid, sid, event, verdict, appeal in rows:
        direction = {'liable': 4, 'dismissed': -4, 'settled': 0}[verdict]
        if appeal == 'reduced':
            direction = max(-8, direction - 2)
        authority = 8 if appeal == 'upheld' else 6 if appeal == 'reduced' else 3
        db.execute('INSERT INTO precedents VALUES(?,?,?,?,?,?,?)',
                   (cid, sid, subject(db, event), year, direction, authority, 'appeal' if appeal else 'local judgment'))


def consult(db, case_id, settlement, event, year):
    """Return a bounded adjustment and the citations used for this hearing."""
    rows = db.execute('''SELECT
        case_id,
        direction,
        authority,
        published
    FROM precedents
        WHERE settlement=? AND subject=? AND published<? AND case_id<>?
        ORDER BY authority DESC,published DESC,case_id DESC LIMIT 4''',
                      (settlement, subject(db, event), year, case_id)).fetchall()
    citations = []
    for identity, direction, authority, published in rows:
        age = max(0, year - published - 20)
        weight = max(1, authority - age // 10)
        influence = max(-8, min(8, direction * weight // 8))
        citations.append((identity, influence))
    adjustment = max(-8, min(8, sum(n for _, n in citations) // max(1, len(citations))))
    return adjustment, citations


def cite(db, case_id, citations):
    """Cite.

    Parameters: db, case_id, citations.
    """
    db.executemany('INSERT OR IGNORE INTO precedent_citations VALUES(?,?,?)',
                   ((case_id, identity, influence) for identity, influence in citations))


def inspect(db, settlement, page=1):
    """Inspect.

    Parameters: db, settlement, page.
    """
    if not 1 <= page <= 1000000:
        raise ValueError('Invalid page')
    for cid, subject_name, year, direction, authority, source in db.execute('''SELECT
        case_id,
        subject,
        published,
        direction,
        authority,
        source
    FROM precedents WHERE settlement=? ORDER BY published DESC,case_id DESC
        LIMIT 15 OFFSET ?''', (settlement, (page - 1) * 15)):
        print(
            f'Case #{cid} | {subject_name} | {year} | {source} | direction {direction} | authority {authority}')
        for other, impact in db.execute('SELECT precedent,influence FROM precedent_citations WHERE case_id=?',
                                        (cid,)):
            print(f'  Cited #{other} ({impact:+})')
