"""Persist the latest documented event for a domain entity and link transitions."""

from mandate_sim.world import provenance

SCHEMA = """
CREATE TABLE entity_event_heads(
    domain TEXT NOT NULL, entity INTEGER NOT NULL, event INTEGER NOT NULL REFERENCES events(id),
    PRIMARY KEY(domain,entity)
);
"""


def emit(db, domain, entity, year, kind, person, detail, relation):
    """Emit.

    Parameters: db, domain, entity, year, kind, person, detail, relation.
    """
    prior = db.execute('SELECT event FROM entity_event_heads WHERE domain=? AND entity=?',
                       (domain, entity)).fetchone()
    event = provenance.record_after(db, year, kind, person, detail,
                                    ((prior[0], relation),) if prior else ())
    db.execute('''INSERT INTO entity_event_heads VALUES(?,?,?) ON CONFLICT(domain,entity)
        DO UPDATE SET event=excluded.event''', (domain, entity, event))
    return event
