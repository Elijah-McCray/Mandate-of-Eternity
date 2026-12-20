"""Rare innate gifts and incurred curses/afflictions separate from root aptitude.

Implements Section 49 of the Mandate of Eternity specification:
- Tracks distinct gift and curse traits per person with origin year, severity/
  potency, mitigation progress via `sect_infirmaries`, and active/dormant status.
- Avoids plot armor: rare gifts carry stability strain and curses can be
  mitigated or resolved through real clinical care.
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE personal_gifts_curses(
    id INTEGER PRIMARY KEY,
    person INTEGER NOT NULL REFERENCES people(id),
    polarity TEXT NOT NULL CHECK(polarity IN ('gift','curse')),
    trait_kind TEXT NOT NULL CHECK(trait_kind IN (
        'clear_sight','iron_marrow','quiet_heart','star_affinity',
        'qi_leak','meridian_chill','restless_dream','ash_mark'
    )),
    origin_year INTEGER NOT NULL,
    intensity INTEGER NOT NULL CHECK(intensity BETWEEN 1 AND 100),
    stability INTEGER NOT NULL DEFAULT 65 CHECK(stability BETWEEN 0 AND 100),
    status TEXT NOT NULL CHECK(status IN ('latent','active','mitigated','resolved')),
    UNIQUE(person,trait_kind)
);
CREATE INDEX pgc_by_status ON personal_gifts_curses(polarity,status,intensity DESC);
"""

GIFTS = ('clear_sight', 'iron_marrow', 'quiet_heart', 'star_affinity')
CURSES = ('qi_leak', 'meridian_chill', 'restless_dream', 'ash_mark')


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def step_traits(db, year, seed):
    """Rarely manifest gifts/curses and update intensity or clinical mitigation."""
    people = db.execute(
        '''SELECT id,home,realm FROM people
           WHERE death IS NULL ORDER BY realm DESC,id LIMIT 20'''
    ).fetchall()
    for pid, site, realm in people:
        rng = rng_for(seed, 'gift-curse-new', pid, year)
        roll = rng.randrange(1000)
        if roll < 8:
            polarity, kind = 'gift', GIFTS[rng.randrange(len(GIFTS))]
            inten = 35 + rng.randrange(45)
        elif roll < 18 and realm >= 1:
            polarity, kind = 'curse', CURSES[rng.randrange(len(CURSES))]
            inten = 30 + rng.randrange(45)
        else:
            continue
        db.execute(
            '''INSERT OR IGNORE INTO personal_gifts_curses
               (person,polarity,trait_kind,origin_year,intensity,stability,status)
               VALUES(?,?,?,?,?,65,'latent')''',
            (pid, polarity, kind, year, inten),
        )

    rows = db.execute(
        '''SELECT g.id,g.person,p.home,g.polarity,g.intensity,g.stability,g.status,p.death
           FROM personal_gifts_curses g JOIN people p ON p.id=g.person
           WHERE g.status IN ('latent','active','mitigated') ORDER BY g.id LIMIT 48'''
    ).fetchall()
    for gid, pid, site, pol, inten, stab, status, death in rows:
        if death is not None:
            continue
        rng = rng_for(seed, 'gift-curse-step', gid, year)
        has_care = False
        if _has_table(db, 'sect_infirmaries'):
            has_care = bool(
                db.execute(
                    "SELECT 1 FROM sect_infirmaries WHERE settlement=? AND status='active' LIMIT 1",
                    (site,),
                ).fetchone()
            )
        if pol == 'curse':
            if has_care and rng.randrange(100) < 42:
                inten = max(0, inten - 8)
                stab = min(100, stab + 5)
            else:
                inten = min(100, inten + (2 if rng.randrange(100) < 35 else 0))
            if inten == 0:
                new_status = 'resolved'
            elif inten < 28:
                new_status = 'mitigated'
            else:
                new_status = 'active'
        else:
            if rng.randrange(100) < 30:
                stab = min(100, stab + 3)
            new_status = 'active' if (stab >= 60 or inten >= 55) else 'latent'
        db.execute(
            '''UPDATE personal_gifts_curses
               SET intensity=?,stability=?,status=? WHERE id=?''',
            # Resolved is the zero-effect state; preserve the historical
            # minimum intensity required by existing save schemas.
            (max(1, inten), stab, new_status, gid),
        )


def step(world, year):
    if not rules.get(world.db, 'gift-curses-enabled'):
        return
    step_traits(world.db, year, int(world.meta('seed')))


def inspect(db, page=1):
    for gid, pid, pol, kind, yr, inten, stab, status in page_rows(
        db,
        '''SELECT id,person,polarity,trait_kind,origin_year,intensity,stability,status
           FROM personal_gifts_curses ORDER BY polarity,intensity DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Trait #{gid} person #{pid} {pol}:{kind} [{status}] '
            f'| int {inten}% stab {stab}% | yr {yr}'
        )
