"""Long-horizon identity continuity, alias separation, and elder awakening log.

Implements Sections 71 and 88 of the Mandate of Eternity specification:
- Tracks identity anchors and continuity scores for long-lived practitioners
  without overwriting biological `people` records or fabricating ancestry.
- Distinguishes true identity from public aliases/titles and monitors dormancy
  and awakening transitions across multi-decade intervals.
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE continuity_anchors(
    person INTEGER PRIMARY KEY REFERENCES people(id),
    established_year INTEGER NOT NULL,
    continuity_score INTEGER NOT NULL DEFAULT 92 CHECK(continuity_score BETWEEN 0 AND 100),
    public_alias TEXT,
    dormant_since INTEGER,
    awakenings_total INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL CHECK(status IN ('continuous','dormant','drifting','fragmented','ended'))
);
CREATE TABLE continuity_anchor_events(
    id INTEGER PRIMARY KEY,
    person INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    kind TEXT NOT NULL CHECK(kind IN ('anchored','alias_used','slumbered','awakened','drift_warning','ended')),
    note TEXT NOT NULL
);
CREATE INDEX cont_anchor_by_status ON continuity_anchors(status,continuity_score);
CREATE INDEX cont_events_by_person ON continuity_anchor_events(person,year DESC,id DESC);
"""


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def step_continuity(db, year, seed):
    """Establish continuity anchors for high-realm cultivators and track state."""
    candidates = db.execute(
        '''SELECT id,realm,name FROM people
           WHERE death IS NULL AND realm>=2
             AND NOT EXISTS (SELECT 1 FROM continuity_anchors a WHERE a.person=people.id)
           ORDER BY realm DESC,id LIMIT 10'''
    ).fetchall()
    for pid, realm, name in candidates:
        alias = f'Elder-{pid}' if realm >= 3 else None
        db.execute(
            '''INSERT OR IGNORE INTO continuity_anchors
               (person,established_year,continuity_score,public_alias,dormant_since,awakenings_total,status)
               VALUES(?,?,92,?,NULL,0,'continuous')''',
            (pid, year, alias),
        )
        db.execute(
            '''INSERT INTO continuity_anchor_events(person,year,kind,note)
               VALUES(?,?,'anchored',?)''',
            (pid, year, f'Identity anchor created for realm {realm} practitioner.'),
        )

    rows = db.execute(
        '''SELECT a.person,a.continuity_score,a.dormant_since,a.awakenings_total,a.status,p.death
           FROM continuity_anchors a JOIN people p ON p.id=a.person
           WHERE a.status<>'ended' ORDER BY a.person LIMIT 40'''
    ).fetchall()
    for pid, score, dormant_since, awake, status, death in rows:
        if death is not None:
            db.execute("UPDATE continuity_anchors SET status='ended' WHERE person=?", (pid,))
            db.execute(
                '''INSERT INTO continuity_anchor_events(person,year,kind,note)
                   VALUES(?,?,'ended','Practitioner died; anchor preserved historically.')''',
                (pid, year),
            )
            continue

        rng = rng_for(seed, 'id-cont', pid, year)
        in_seclusion = False
        if _has_table(db, 'scheduled_seclusion_plans'):
            in_seclusion = bool(
                db.execute(
                    "SELECT 1 FROM scheduled_seclusion_plans WHERE person=? AND status='active' LIMIT 1",
                    (pid,),
                ).fetchone()
            )
        if in_seclusion and status != 'dormant':
            status = 'dormant'
            dormant_since = year
            db.execute(
                '''INSERT INTO continuity_anchor_events(person,year,kind,note)
                   VALUES(?,?,'slumbered','Entered extended seclusion dormancy.')''',
                (pid, year),
            )
        elif not in_seclusion and status == 'dormant':
            status = 'continuous'
            dormant_since = None
            awake += 1
            db.execute(
                '''INSERT INTO continuity_anchor_events(person,year,kind,note)
                   VALUES(?,?,'awakened',?)''',
                (pid, year, f'Awakened from dormancy (awakening #{awake}).'),
            )

        drift = 0
        if _has_table(db, 'cognitive_profiles'):
            cp = db.execute(
                'SELECT clarity,grief FROM cognitive_profiles WHERE person=?', (pid,)
            ).fetchone()
            if cp and (cp[0] < 40 or cp[1] >= 60):
                drift = 3
        new_score = max(0, min(100, score - drift + (1 if (drift == 0 and rng.randrange(100) < 30) else 0)))
        if status != 'dormant':
            if new_score < 35:
                status = 'fragmented'
            elif new_score < 62:
                status = 'drifting'
                db.execute(
                    '''INSERT INTO continuity_anchor_events(person,year,kind,note)
                       VALUES(?,?,'drift_warning',?)''',
                    (pid, year, f'Continuity score slipped to {new_score}%.'),
                )
            else:
                status = 'continuous'

        db.execute(
            '''UPDATE continuity_anchors
               SET continuity_score=?,dormant_since=?,awakenings_total=?,status=?
               WHERE person=?''',
            (new_score, dormant_since, awake, status, pid),
        )


def step(world, year):
    if not rules.get(world.db, 'identity-continuity-enabled'):
        return
    step_continuity(world.db, year, int(world.meta('seed')))


def inspect(db, page=1):
    for pid, yr, score, alias, ds, awake, status in page_rows(
        db,
        '''SELECT person,established_year,continuity_score,public_alias,dormant_since,
                  awakenings_total,status
           FROM continuity_anchors ORDER BY continuity_score ASC,person''',
        (),
        page,
    ):
        print(
            f'Anchor #{pid} ({alias or "no-alias"}) [{status}] | cont {score}% '
            f'| awake {awake}x | dorm {ds or "-"} | est {yr}'
        )
