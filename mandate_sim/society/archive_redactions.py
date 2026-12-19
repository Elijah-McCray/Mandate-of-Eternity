"""Institutional archive records, classification levels, and scoped access audit logs.

Implements Sections 007, 081, and 089 of the Mandate of Eternity specification:
- Separates institutional archive records (`archive_records`) from omniscient
  world state, with explicit classification (`public`, `restricted`, `redacted`,
  `lost`).
- Logs every read attempt (`archive_access_logs`) enforcing rank/clearance checks
  so restricted histories are not freely visible to everyone.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE archive_records(
    id INTEGER PRIMARY KEY,
    organization INTEGER NOT NULL REFERENCES organizations(id),
    recorded_year INTEGER NOT NULL,
    topic TEXT NOT NULL CHECK(topic IN ('treaty','lineage','discovery','tribulation','disaster','doctrine')),
    classification TEXT NOT NULL CHECK(classification IN ('public','restricted','redacted','lost')),
    integrity_pct INTEGER NOT NULL CHECK(integrity_pct BETWEEN 0 AND 100),
    summary TEXT NOT NULL
);
CREATE TABLE archive_access_logs(
    id INTEGER PRIMARY KEY,
    record INTEGER NOT NULL REFERENCES archive_records(id),
    reader INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    outcome TEXT NOT NULL CHECK(outcome IN ('granted','denied_clearance','lost_unreadable'))
);
CREATE INDEX ar_by_org_class ON archive_records(organization,classification,recorded_year DESC);
CREATE INDEX aal_by_record ON archive_access_logs(record,year DESC);
"""

TOPICS = ('treaty', 'lineage', 'discovery', 'tribulation', 'disaster', 'doctrine')
CLASSES = ('public', 'restricted', 'redacted', 'lost')


@dataclass(frozen=True)
class AccessDecision:
    """Compact result of evaluating an archive lookup request."""
    outcome: str
    classification: str


def _step_archives(db, year, seed):
    orgs = db.execute(
        'SELECT id,home FROM organizations WHERE dissolved IS NULL ORDER BY id LIMIT 10'
    ).fetchall()
    for org_id, site_id in orgs:
        rng = rng_for(seed, 'archive-rec', org_id, year)
        if rng.randrange(100) < 28:
            topic = TOPICS[rng.randrange(len(TOPICS))]
            cls = CLASSES[rng.randrange(len(CLASSES))]
            integ = 0 if cls == 'lost' else (35 + rng.randrange(66))
            db.execute(
                '''INSERT INTO archive_records
                   (organization,recorded_year,topic,classification,integrity_pct,summary)
                   VALUES(?,?,?,?,?,?)''',
                (org_id, year, topic, cls, integ, f'{topic.title()} chronicle filed in year {year}.'),
            )
        rec = db.execute(
            '''SELECT id,classification FROM archive_records
               WHERE organization=? ORDER BY id DESC LIMIT 1''',
            (org_id,),
        ).fetchone()
        if not rec:
            continue
        reader = db.execute(
            'SELECT id,realm FROM people WHERE home=? AND death IS NULL ORDER BY id DESC LIMIT 1',
            (site_id,),
        ).fetchone()
        if not reader or rng.randrange(100) >= 24:
            continue
        rec_id, cls = rec
        pid, realm = reader
        if cls == 'lost':
            outcome = 'lost_unreadable'
        elif cls == 'public' or realm >= 3:
            outcome = 'granted'
        else:
            outcome = 'denied_clearance'
        db.execute(
            '''INSERT INTO archive_access_logs(record,reader,year,outcome)
               VALUES(?,?,?,?)''',
            (rec_id, pid, year, outcome),
        )


def step(world, year):
    if not rules.get(world.db, 'archive-redactions-enabled'):
        return
    _step_archives(world.db, year, world.seed)


def inspect(db, page=1):
    """Display institutional archive records and classification levels."""
    for rid, org_id, yr, topic, cls, integ, summary in page_rows(
        db,
        '''SELECT id,organization,recorded_year,topic,classification,integrity_pct,summary
           FROM archive_records ORDER BY recorded_year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Archive #{rid} | org #{org_id} yr {yr} | {topic} [{cls}] '
            f'({integ}%) | {summary}'
        )
