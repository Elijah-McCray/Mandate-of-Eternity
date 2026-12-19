"""Recorded reconstruction investments and replacement of external supports."""

from mandate_sim.runtime.registry import page_rows


SCHEMA = """
CREATE TABLE structure_investments(
    work INTEGER PRIMARY KEY REFERENCES work_orders(id), person INTEGER NOT NULL REFERENCES people(id),
    prior_design TEXT NOT NULL, revision INTEGER NOT NULL, built INTEGER NOT NULL,
    prior_realm INTEGER NOT NULL, invested INTEGER NOT NULL CHECK(invested>=0),
    refunded INTEGER NOT NULL DEFAULT 0 CHECK(refunded BETWEEN 0 AND invested),
    previous_artifact INTEGER REFERENCES artifacts(id), previous_formation INTEGER REFERENCES formations(id),
    new_artifact INTEGER REFERENCES artifacts(id), new_formation INTEGER REFERENCES formations(id),
    closed INTEGER, outcome TEXT, CHECK((outcome IS NULL)=(closed IS NULL)),
    CHECK(new_artifact IS NULL OR new_formation IS NULL)
);
CREATE INDEX structure_investment_history ON structure_investments(person,work DESC);
"""


def replacement(db, person):
    """Replacement.

    Parameters: db, person.
    """
    from mandate_sim.cultivation import foundations

    old = foundations.support_status(db, person)
    if not old or old[3] or old[4]:
        return None
    kind = 'artifact' if old[0] is not None else 'formation'
    eligible = foundations.available_support(db, person)[kind]
    return (kind, eligible[0]) if eligible else None


def invest(db, work, person, cost, *, rebind=False):
    """Invest.

    Parameters: db, work, person, cost, rebind.
    """
    target = replacement(db, person) if rebind else None
    if rebind and not target:
        raise ValueError('Missing replacement at acceptance')
    item = target[1] if target and target[0] == 'artifact' else None
    formation = target[1] if target and target[0] == 'formation' else None
    if not db.execute("""UPDATE people SET progress=progress-? WHERE id=? AND progress>=?""",
                      (cost, person, cost)).rowcount:
        raise ValueError('Insufficient progress for structural work')
    if not db.execute("""INSERT INTO structure_investments(work,person,prior_design,revision,built,
            prior_realm,invested,previous_artifact,previous_formation,new_artifact,new_formation)
        SELECT ?,f.person,f.design,f.revision,f.built,f.realm,?,s.artifact,s.formation,?,?
        FROM foundation_structures f LEFT JOIN foundation_supports s ON s.person=f.person
        WHERE f.person=?""", (work, cost, item, formation, person)).rowcount:
        raise ValueError('No foundation to invest in')


def current(db, order):
    """Current.

    Parameters: db, order.
    """
    row = db.execute("""SELECT f.design=i.prior_design AND f.revision=i.revision AND f.built=i.built
        AND f.realm=i.prior_realm AND p.realm=i.prior_realm
        AND s.artifact IS i.previous_artifact AND s.formation IS i.previous_formation
        FROM structure_investments i JOIN foundation_structures f ON f.person=i.person
        JOIN people p ON p.id=f.person LEFT JOIN foundation_supports s ON s.person=f.person
        WHERE i.work=? AND i.person=?""", (order.id, order.actor)).fetchone()
    return not row or bool(row[0])


def release_support(db, person, year, reason):
    """Release support.

    Parameters: db, person, year, reason.
    """
    row = db.execute(
        'SELECT artifact,formation FROM foundation_supports WHERE person=?', (person,)).fetchone()
    if not row:
        return
    reference = f'artifact #{row[0]}' if row[0] is not None else f'formation #{row[1]}'
    db.execute("""INSERT INTO foundation_support_changes(person,year,state,reason)
        VALUES(?,?,'released',?)""", (person, year, f'{reference} | {reason}'))
    db.execute('DELETE FROM foundation_supports WHERE person=?', (person,))


def rebind(db, order, year):
    """Rebind.

    Parameters: db, order, year.
    """
    from mandate_sim.cultivation import foundations

    identity = db.execute("""SELECT
        new_artifact,
        new_formation
    FROM structure_investments
        WHERE work=? AND closed IS NULL""", (order.id,)).fetchone()
    prior = foundations.support_status(db, order.actor)
    if not identity or not prior or prior[3] or prior[4]:
        return False
    artifact, formation = identity
    if artifact is not None:
        valid = db.execute("""SELECT 1 FROM artifacts WHERE id=? AND owner=?
            AND lost IS NULL AND durability>=40""", (artifact, order.actor)).fetchone()
    else:
        valid = db.execute("""SELECT 1 FROM formations WHERE id=? AND settlement=?
            AND retired IS NULL AND integrity>=50""", (formation, order.site)).fetchone()
    if not valid:
        return False
    release_support(db, order.actor, year, 'replacement attuned')
    if artifact is not None:
        foundations.bind_support(db, order.actor, year, 'external vessel',
                                 {'artifact': (artifact,)})
    else:
        foundations.bind_support(db, order.actor, year, 'formation lattice', {
                                 'formation': (formation,)})
    db.execute("""UPDATE foundation_structures SET remaining=max(1,remaining),phase='unstable',
        arrears=max(0,arrears-1) WHERE person=?""", (order.actor,))
    return True


def close(db, order, tick, status):
    """Close.

    Parameters: db, order, tick, status.
    """
    row = db.execute("""SELECT
        i.invested,
        i.prior_realm,
        p.realm,
        p.death
    FROM structure_investments i
        JOIN people p ON p.id=i.person WHERE i.work=? AND i.closed IS NULL""", (order.id,)).fetchone()
    if not row:
        return
    investment, prior, realm, death = row
    refund = 0
    if status == 'interrupted' and prior == realm and death is None:
        remaining = max(0, min(order.due - tick, order.due - order.started))
        refund = investment * remaining // (order.due - order.started)
        db.execute('UPDATE people SET progress=progress+? WHERE id=?', (refund, order.actor))
    db.execute('UPDATE structure_investments SET refunded=?,closed=?,outcome=? WHERE work=?',
               (refund, tick, status, order.id))


def inspect(db, person, page=1):
    """Inspect.

    Parameters: db, person, page.
    """
    for row in page_rows(db, """SELECT i.work,w.activity,w.started,w.due,i.prior_design,i.revision,
        i.prior_realm,i.invested,i.refunded,i.previous_artifact,i.previous_formation,i.new_artifact,
        i.new_formation,w.status,w.result FROM structure_investments i JOIN work_orders w ON w.id=i.work
        WHERE i.person=? ORDER BY i.work DESC""", (person,), page):
        work, activity, start, due, design, version, realm, spent, returned, artifact, formation, item, site, state, reason = row
        print(f'#{work} | {activity} | {design} v{version} realm {realm} | ticks {start}-{due} | {state}')
        print(f'  Invested {spent} | refunded {returned} | {reason or "active"}')
        if artifact is not None or formation is not None:
            print(f'  Prior artifact {artifact or "-"} | formation {formation or "-"}')
        if item is not None or site is not None:
            print(f'  Proposed artifact {item or "-"} | formation {site or "-"}')
