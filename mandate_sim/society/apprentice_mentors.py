"""Formal mentor-apprentice contracts with exclusive pairing and graduation logs.

Implements Sections 016, 053, and 093 of the Mandate of Eternity specification:
- Enforces exclusive active mentorship (`one_active_apprentice_mentor`) so a
  disciple cannot double-book overlapping full-time apprenticeships.
- Advances annual mastery deterministically toward graduation and closes
  contracts cleanly upon mentor or apprentice death.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE mentor_contracts(
    id INTEGER PRIMARY KEY,
    mentor INTEGER NOT NULL REFERENCES people(id),
    apprentice INTEGER NOT NULL REFERENCES people(id),
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    craft_domain TEXT NOT NULL CHECK(craft_domain IN ('alchemy','talisman','formation','artifact','medicine','scripture')),
    started_year INTEGER NOT NULL,
    progress_pct INTEGER NOT NULL DEFAULT 0 CHECK(progress_pct BETWEEN 0 AND 100),
    status TEXT NOT NULL CHECK(status IN ('active','graduated','ended_death')),
    CHECK(mentor<>apprentice)
);
CREATE UNIQUE INDEX one_active_apprentice_mentor
    ON mentor_contracts(apprentice) WHERE status='active';
CREATE INDEX mc_by_mentor_status ON mentor_contracts(mentor,status);
"""

DOMAINS = ('alchemy', 'talisman', 'formation', 'artifact', 'medicine', 'scripture')


@dataclass(frozen=True)
class MentorshipStep:
    """Compact summary of annual mentorship contract updates."""
    graduated: int
    ended: int


def _advance_contracts(db, year, seed):
    rows = db.execute(
        '''SELECT mc.id,mc.progress_pct,m.death,a.death
           FROM mentor_contracts mc
           JOIN people m ON m.id=mc.mentor
           JOIN people a ON a.id=mc.apprentice
           WHERE mc.status='active'
           ORDER BY mc.id LIMIT 32'''
    ).fetchall()
    graduated = 0
    ended = 0
    for cid, prog, m_death, a_death in rows:
        if m_death is not None or a_death is not None:
            db.execute("UPDATE mentor_contracts SET status='ended_death' WHERE id=?", (cid,))
            ended += 1
            continue
        rng = rng_for(seed, 'mentor-step', cid, year)
        new_prog = min(100, prog + 16 + rng.randrange(15))
        if new_prog >= 100:
            db.execute(
                "UPDATE mentor_contracts SET progress_pct=100,status='graduated' WHERE id=?",
                (cid,),
            )
            graduated += 1
        else:
            db.execute(
                'UPDATE mentor_contracts SET progress_pct=? WHERE id=?',
                (new_prog, cid),
            )
    return MentorshipStep(graduated, ended)


def _open_contracts(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id LIMIT 12').fetchall()
    for (site_id,) in sites:
        mentor = db.execute(
            '''SELECT id FROM people
               WHERE home=? AND death IS NULL AND realm>=2
               ORDER BY realm DESC,comprehension DESC,id LIMIT 1''',
            (site_id,),
        ).fetchone()
        if not mentor:
            continue
        apprentice = db.execute(
            '''SELECT p.id FROM people p
               WHERE p.home=? AND p.death IS NULL AND p.id<>?
                 AND NOT EXISTS (
                     SELECT 1 FROM mentor_contracts mc WHERE mc.apprentice=p.id AND mc.status='active'
                 )
               ORDER BY p.birth DESC,p.id LIMIT 1''',
            (site_id, mentor[0]),
        ).fetchone()
        if not apprentice:
            continue
        rng = rng_for(seed, 'mentor-open', mentor[0], apprentice[0], year)
        if rng.randrange(100) >= 24:
            continue
        domain = DOMAINS[rng.randrange(len(DOMAINS))]
        db.execute(
            '''INSERT OR IGNORE INTO mentor_contracts
               (mentor,apprentice,settlement,craft_domain,started_year,progress_pct,status)
               VALUES(?,?,?,?,?,0,'active')''',
            (mentor[0], apprentice[0], site_id, domain, year),
        )


def step(world, year):
    if not rules.get(world.db, 'apprentice-mentors-enabled'):
        return
    _advance_contracts(world.db, year, world.seed)
    _open_contracts(world.db, year, world.seed)


def inspect(db, page=1):
    """Display active, graduated, and ended mentor-apprentice contracts."""
    for cid, mentor, app, site_id, domain, sy, prog, status in page_rows(
        db,
        '''SELECT id,mentor,apprentice,settlement,craft_domain,started_year,progress_pct,status
           FROM mentor_contracts ORDER BY status='active' DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Mentor #{cid} | #{mentor}->#{app} (site #{site_id}) | '
            f'{domain} yr {sy} | {prog}% | {status}'
        )
