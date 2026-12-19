"""Tracked scripture and technique transmission events gated by trust and permissions.

Implements Sections 016, 047, and 093 of the Mandate of Eternity specification:
- Records explicit `transmission_events` linking source teacher, recipient,
  referenced version/node, chapter mask transmitted, elapsed years, tuition
  cost, and trust-permission check.
- Reads directed trust from `social_ties` when available so guarded lineages
  withhold full chapters from untrusted recipients.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE transmission_events(
    id INTEGER PRIMARY KEY,
    teacher INTEGER NOT NULL REFERENCES people(id),
    recipient INTEGER NOT NULL REFERENCES people(id),
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    year INTEGER NOT NULL,
    subject_kind TEXT NOT NULL CHECK(subject_kind IN ('technique','scripture','formula','formation')),
    subject_version INTEGER NOT NULL DEFAULT 1 CHECK(subject_version>=1),
    chapters_bitmask INTEGER NOT NULL CHECK(chapters_bitmask BETWEEN 0 AND 15),
    cost_paid INTEGER NOT NULL DEFAULT 0 CHECK(cost_paid>=0),
    trust_snapshot INTEGER NOT NULL CHECK(trust_snapshot BETWEEN 0 AND 100),
    outcome TEXT NOT NULL CHECK(outcome IN ('completed','partial','denied_trust')),
    CHECK(teacher<>recipient)
);
CREATE INDEX te_by_recipient ON transmission_events(recipient,year DESC,id DESC);
CREATE INDEX te_by_teacher ON transmission_events(teacher,year DESC,id DESC);
"""

SUBJECTS = ('technique', 'scripture', 'formula', 'formation')


@dataclass(frozen=True)
class TransmissionOutcome:
    """Compact result of evaluating a single transmission attempt."""
    chapters: int
    outcome: str


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _step_transmissions(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id LIMIT 12').fetchall()
    has_ties = _has_table(db, 'social_ties')
    has_hb = _has_table(db, 'household_budgets')
    for (site_id,) in sites:
        pair = db.execute(
            '''SELECT id,realm FROM people
               WHERE home=? AND death IS NULL
               ORDER BY realm DESC,id LIMIT 2''',
            (site_id,),
        ).fetchall()
        if len(pair) < 2:
            continue
        teacher_id, t_realm = pair[0]
        rec_id, r_realm = pair[1]
        if teacher_id == rec_id:
            continue
        rng = rng_for(seed, 'transmission', teacher_id, rec_id, year)
        if rng.randrange(100) >= 28:
            continue
        trust = 55
        if has_ties:
            trow = db.execute(
                'SELECT trust FROM social_ties WHERE actor=? AND target=?',
                (teacher_id, rec_id),
            ).fetchone()
            if trow:
                trust = trow[0]
        subject = SUBJECTS[rng.randrange(len(SUBJECTS))]
        version = 1 + rng.randrange(3)
        cost = 2 + rng.randrange(4)
        if trust < 35:
            chapters = 0
            outcome = 'denied_trust'
            paid = 0
        else:
            paid = 0
            if has_hb:
                moved = db.execute(
                    'UPDATE household_budgets SET savings=savings-? WHERE person=? AND savings>=?',
                    (cost, rec_id, cost),
                ).rowcount
                if moved:
                    db.execute(
                        'UPDATE household_budgets SET savings=savings+? WHERE person=?',
                        (cost, teacher_id),
                    )
                    paid = cost
            if trust >= 60 and paid >= cost:
                chapters = 15
                outcome = 'completed'
            else:
                chapters = 3 + rng.randrange(5)
                outcome = 'partial'
        db.execute(
            '''INSERT INTO transmission_events
               (teacher,recipient,settlement,year,subject_kind,subject_version,
                chapters_bitmask,cost_paid,trust_snapshot,outcome)
               VALUES(?,?,?,?,?,?,?,?,?,?)''',
            (teacher_id, rec_id, site_id, year, subject, version, chapters, paid, trust, outcome),
        )


def step(world, year):
    if not rules.get(world.db, 'scripture-transmission-enabled'):
        return
    _step_transmissions(world.db, year, world.seed)


def inspect(db, page=1):
    """Display recent scripture and technique transmission events."""
    for eid, t_id, r_id, site_id, yr, subj, ver, mask, cost, trust, outcome in page_rows(
        db,
        '''SELECT id,teacher,recipient,settlement,year,subject_kind,subject_version,
                  chapters_bitmask,cost_paid,trust_snapshot,outcome
           FROM transmission_events ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Transmit #{eid} | #{t_id}->#{r_id} (site #{site_id}) yr {yr} | '
            f'{subj} v{ver} mask {mask:04b} | cost {cost} trust {trust} | {outcome}'
        )
