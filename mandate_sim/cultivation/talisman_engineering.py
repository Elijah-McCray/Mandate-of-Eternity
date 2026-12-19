"""Talisman engineering plates with finite stored charge, expiry, and usage logs.

Implements Section 96 of the Mandate of Eternity specification:
- Produces symbolic inscription plates (`ward`, `hearth`, `lantern`, `weather`,
  `signal`) linked to local `paper_mills` quality and `formula_experiments` ink.
- Tracks finite charge consumption, shelf-life expiry, and retirement.
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE engineered_talismans(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    inscribed_year INTEGER NOT NULL,
    expires_year INTEGER NOT NULL,
    purpose TEXT NOT NULL CHECK(purpose IN ('ward','hearth','lantern','weather','signal')),
    potency INTEGER NOT NULL CHECK(potency BETWEEN 10 AND 100),
    charges_max INTEGER NOT NULL CHECK(charges_max>0),
    charges_left INTEGER NOT NULL CHECK(charges_left>=0),
    status TEXT NOT NULL CHECK(status IN ('charged','spent','expired')),
    CHECK(charges_left<=charges_max),
    CHECK(expires_year>inscribed_year)
);
CREATE INDEX eng_talisman_by_site ON engineered_talismans(settlement,status,expires_year);
"""

PURPOSES = ('ward', 'hearth', 'lantern', 'weather', 'signal')


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def step_talismans(db, year, seed):
    """Inscribe new talisman plates and consume or expire active stock."""
    sites = db.execute(
        'SELECT id FROM settlements WHERE population>=65 ORDER BY qi DESC,id LIMIT 10'
    ).fetchall()
    for (site,) in sites:
        rng = rng_for(seed, 'eng-tal-new', site, year)
        if rng.randrange(100) >= 24:
            continue
        base_pot = 48 + rng.randrange(28)
        if _has_table(db, 'paper_mills'):
            prow = db.execute(
                "SELECT quality FROM paper_mills WHERE settlement=? AND status='active'",
                (site,),
            ).fetchone()
            if prow:
                base_pot = min(100, base_pot + max(0, (prow[0] - 50) // 3))
        if _has_table(db, 'formula_experiments'):
            frow = db.execute(
                "SELECT max(purity) FROM formula_experiments WHERE settlement=? AND formula_kind='talisman_ink'",
                (site,),
            ).fetchone()
            if frow and frow[0] is not None:
                base_pot = min(100, base_pot + max(0, (frow[0] - 50) // 4))
        charges = 2 + (base_pot // 35)
        life = 4 + (base_pot // 20)
        purpose = PURPOSES[rng.randrange(len(PURPOSES))]
        db.execute(
            '''INSERT INTO engineered_talismans
               (settlement,inscribed_year,expires_year,purpose,potency,charges_max,charges_left,status)
               VALUES(?,?,?,?,?,?,?,'charged')''',
            (site, year, year + life, purpose, base_pot, charges, charges),
        )

    rows = db.execute(
        '''SELECT id,expires_year,charges_left FROM engineered_talismans
           WHERE status='charged' ORDER BY id LIMIT 60'''
    ).fetchall()
    for tid, exp_yr, left in rows:
        rng = rng_for(seed, 'eng-tal-step', tid, year)
        if year >= exp_yr:
            db.execute("UPDATE engineered_talismans SET status='expired' WHERE id=?", (tid,))
            continue
        if rng.randrange(100) < 32 and left > 0:
            left -= 1
            new_status = 'spent' if left == 0 else 'charged'
            db.execute(
                'UPDATE engineered_talismans SET charges_left=?,status=? WHERE id=?',
                (left, new_status, tid),
            )


def step(world, year):
    if not rules.get(world.db, 'talisman-engineering-enabled'):
        return
    step_talismans(world.db, year, int(world.meta('seed')))


def inspect(db, page=1):
    for tid, site, y0, y1, purp, pot, left, mx, status in page_rows(
        db,
        '''SELECT id,settlement,inscribed_year,expires_year,purpose,potency,
                  charges_left,charges_max,status
           FROM engineered_talismans ORDER BY id DESC''',
        (),
        page,
    ):
        print(
            f'Talisman #{tid} site #{site} {purp} [{status}] '
            f'| pot {pot}% chg {left}/{mx} | {y0}-{y1}'
        )
