"""Bilateral diplomatic envoy ledger, accord compliance, and border arbitration.

Implements Section 060 of the Mandate of Eternity specification:
- Records bilateral settlement envoy missions and standing accord compliance.
- Directly inspects `boundary_markers` to prioritize arbitration when borders
  are marked disputed.
- Tracks mutual trust, compliance streaks, and diplomatic status transitions.
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE diplomatic_relations(
    id INTEGER PRIMARY KEY,
    first_site INTEGER NOT NULL REFERENCES settlements(id),
    second_site INTEGER NOT NULL REFERENCES settlements(id),
    established_year INTEGER NOT NULL,
    trust INTEGER NOT NULL DEFAULT 60 CHECK(trust BETWEEN 0 AND 100),
    accord_state TEXT NOT NULL CHECK(accord_state IN ('allied','cordial','tense','disputed')),
    sessions_total INTEGER NOT NULL DEFAULT 0,
    last_session_year INTEGER NOT NULL,
    UNIQUE(first_site,second_site),
    CHECK(first_site<second_site)
);
CREATE TABLE envoy_sessions(
    id INTEGER PRIMARY KEY,
    relation INTEGER NOT NULL REFERENCES diplomatic_relations(id),
    year INTEGER NOT NULL,
    agenda TEXT NOT NULL CHECK(agenda IN ('trade_accord','border_arbitration','mutual_aid','festival_invite')),
    outcome TEXT NOT NULL CHECK(outcome IN ('agreed','deferred','strained'))
);
CREATE INDEX envoy_sessions_by_rel ON envoy_sessions(relation,year DESC,id DESC);
"""

AGENDAS = ('trade_accord', 'border_arbitration', 'mutual_aid', 'festival_invite')


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _border_disputed(db, a, b):
    if not _has_table(db, 'boundary_markers'):
        return False
    row = db.execute(
        'SELECT disputed FROM boundary_markers WHERE first_site=? AND second_site=?',
        (a, b),
    ).fetchone()
    return bool(row and row[0] == 1)


def step_diplomacy(db, year, seed):
    """Maintain bilateral settlement relations and dispatch annual envoy sessions."""
    sites = [r[0] for r in db.execute('SELECT id FROM settlements ORDER BY id LIMIT 10').fetchall()]
    for i in range(len(sites) - 1):
        a, b = sites[i], sites[i + 1]
        if a >= b:
            continue
        db.execute(
            '''INSERT OR IGNORE INTO diplomatic_relations
               (first_site,second_site,established_year,trust,accord_state,sessions_total,last_session_year)
               VALUES(?,?,?,60,'cordial',0,?)''',
            (a, b, year, year),
        )

    rels = db.execute(
        '''SELECT id,first_site,second_site,trust,sessions_total
           FROM diplomatic_relations ORDER BY id'''
    ).fetchall()
    for rid, a, b, trust, sessions in rels:
        rng = rng_for(seed, 'diplo-session', rid, year)
        if rng.randrange(100) >= 38:
            continue
        disputed = _border_disputed(db, a, b)
        agenda = 'border_arbitration' if disputed else AGENDAS[rng.randrange(len(AGENDAS))]
        roll = rng.randrange(100)
        if roll < (48 if disputed else 62):
            outcome = 'agreed'
            trust = min(100, trust + 5)
            if disputed and _has_table(db, 'boundary_markers'):
                db.execute(
                    '''UPDATE boundary_markers SET disputed=0,condition=min(100,condition+15)
                       WHERE first_site=? AND second_site=?''',
                    (a, b),
                )
        elif roll < 84:
            outcome = 'deferred'
            trust = max(0, trust - 1)
        else:
            outcome = 'strained'
            trust = max(0, trust - 7)

        if trust >= 78:
            state = 'allied'
        elif trust >= 50:
            state = 'cordial'
        elif trust >= 28:
            state = 'tense'
        else:
            state = 'disputed'
        sessions += 1
        db.execute(
            '''INSERT INTO envoy_sessions(relation,year,agenda,outcome)
               VALUES(?,?,?,?)''',
            (rid, year, agenda, outcome),
        )
        db.execute(
            '''UPDATE diplomatic_relations
               SET trust=?,accord_state=?,sessions_total=?,last_session_year=?
               WHERE id=?''',
            (trust, state, sessions, year, rid),
        )


def step(world, year):
    if not rules.get(world.db, 'diplomacy-ledger-enabled'):
        return
    step_diplomacy(world.db, year, int(world.meta('seed')))


def inspect(db, page=1):
    for rid, a, b, trust, state, sess, lyr in page_rows(
        db,
        '''SELECT id,first_site,second_site,trust,accord_state,sessions_total,last_session_year
           FROM diplomatic_relations ORDER BY trust ASC,id DESC''',
        (),
        page,
    ):
        print(
            f'Relation #{rid} #{a}-#{b} [{state}] | trust {trust}% '
            f'| {sess} sessions | last yr {lyr}'
        )
