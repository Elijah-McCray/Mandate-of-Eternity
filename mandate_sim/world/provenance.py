"""Explicit causal links between recorded world events."""

from mandate_sim.world.civilization import record

SCHEMA = """
CREATE TABLE world_event_links(
    effect INTEGER NOT NULL REFERENCES events(id), cause INTEGER NOT NULL REFERENCES events(id),
    relation TEXT NOT NULL, PRIMARY KEY(effect,cause,relation), CHECK(effect<>cause)
);
CREATE INDEX world_event_effects ON world_event_links(cause,effect);
"""


def link(db, effect, cause, relation):
    """Link.

    Parameters: db, effect, cause, relation.
    """
    if effect == cause or not relation:
        raise ValueError('Invalid causal link')
    rows = dict(db.execute('SELECT id,year FROM events WHERE id IN (?,?)', (effect, cause)))
    if len(rows) != 2 or (rows[cause], cause) >= (rows[effect], effect):
        raise ValueError('Cause must precede effect')
    db.execute('INSERT OR IGNORE INTO world_event_links VALUES(?,?,?)', (effect, cause, relation))


def record_after(db, year, kind, person, detail, causes=()):
    """Record after.

    Parameters: db, year, kind, person, detail, causes.
    """
    event = record(db, year, kind, person, detail)
    for cause, relation in causes:
        if cause is not None:
            link(db, event, cause, relation)
    return event


def inspect(db, event, page=1):
    """Inspect.

    Parameters: db, event, page.
    """
    if not 1 <= page <= 1000000:
        raise ValueError('Invalid page')
    root = db.execute('SELECT year,kind,detail FROM events WHERE id=?', (event,)).fetchone()
    if not root:
        from mandate_sim.tools import history_archive

        item, archive = history_archive.resolve(db, event)
        if item is None:
            print('No such event.')
            return
        print(
            f'Event #{event} | {item["year"]} | {item["kind"]} | {item["detail"]} | archive #{archive}')
        causes = item.get('causes', ())
        offset = (page - 1) * 15
        for cause, relation in causes[offset:offset + 15]:
            print(f'  cause #{cause} | {relation}')
        if len(causes) > offset + 15:
            print(f'More links on page {page+1}.')
        return
    print(f'Event #{event} | {root[0]} | {root[1]} | {root[2]}')
    rows = db.execute('''SELECT
        l.cause,
        l.effect,
        l.relation,
        e.year,
        e.kind,
        e.detail
    FROM world_event_links l JOIN events e ON e.id=CASE WHEN l.effect=? THEN l.cause ELSE l.effect END
        WHERE l.effect=? OR l.cause=? ORDER BY e.year DESC,e.id DESC,l.relation LIMIT 16 OFFSET ?''',
                      (event, event, event, (page - 1) * 15)).fetchall()
    for cause, effect, relation, year, kind, detail in rows[:15]:
        direction = 'cause' if effect == event else 'effect'
        other = cause if effect == event else effect
        print(f'  {direction} #{other} | {year} | {relation} | {kind} | {detail}')
    if len(rows) > 15:
        print(f'More links on page {page+1}.')
