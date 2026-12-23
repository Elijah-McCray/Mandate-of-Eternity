"""Site-bound spiritual residue traces, decay half-lives, and study yields.

Implements Section 92 of the Mandate of Eternity specification:
- Records lingering spiritual residues produced by real events (collapsed
  `formation_networks`, resonant `sword_graves`, high-brilliance
  `star_shower_records`).
- Applies deterministic annual intensity decay and allows local practitioners
  to study potent residues before they dissipate.
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE site_spiritual_residues(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    origin_kind TEXT NOT NULL CHECK(origin_kind IN ('formation_collapse','sword_intent','star_fall','breakthrough_echo')),
    formed_year INTEGER NOT NULL,
    intensity INTEGER NOT NULL CHECK(intensity BETWEEN 0 AND 100),
    purity INTEGER NOT NULL CHECK(purity BETWEEN 0 AND 100),
    studies_total INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL CHECK(status IN ('potent','fading','dissipated'))
);
CREATE INDEX site_res_by_site ON site_spiritual_residues(settlement,status,intensity DESC);
"""


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def step_residues(db, year, seed):
    """Spawn spiritual residues from real site events and decay active traces."""
    sites = db.execute('SELECT id FROM settlements ORDER BY id LIMIT 18').fetchall()
    for (site,) in sites:
        if _has_table(db, 'star_shower_records'):
            row = db.execute(
                'SELECT max(brilliance) FROM star_shower_records WHERE settlement=? AND year=?',
                (site, year),
            ).fetchone()
            if row and row[0] is not None and row[0] >= 4:
                db.execute(
                    '''INSERT INTO site_spiritual_residues
                       (settlement,origin_kind,formed_year,intensity,purity,status)
                       VALUES(?, 'star_fall', ?, ?, 80, 'potent')''',
                    (site, year, min(100, row[0] * 18)),
                )
        if _has_table(db, 'formation_networks'):
            row = db.execute(
                "SELECT count(*) FROM formation_networks WHERE settlement=? AND status='collapsed'",
                (site,),
            ).fetchone()
            if row and row[0] > 0:
                existing = db.execute(
                    '''SELECT 1 FROM site_spiritual_residues
                       WHERE settlement=? AND origin_kind='formation_collapse'
                         AND status<>'dissipated' LIMIT 1''',
                    (site,),
                ).fetchone()
                if not existing:
                    db.execute(
                        '''INSERT INTO site_spiritual_residues
                           (settlement,origin_kind,formed_year,intensity,purity,status)
                           VALUES(?, 'formation_collapse', ?, 68, 42, 'potent')''',
                        (site, year),
                    )

    rows = db.execute(
        '''SELECT id,settlement,intensity,purity,studies_total
           FROM site_spiritual_residues WHERE status<>'dissipated' ORDER BY id'''
    ).fetchall()
    for rid, site, inten, pur, studies in rows:
        rng = rng_for(seed, 'site-res-step', rid, year)
        new_inten = max(0, inten - (4 + rng.randrange(5)))
        if new_inten >= 40 and rng.randrange(100) < 35:
            studies += 1
            if pur >= 60:
                learner = db.execute(
                    '''SELECT id FROM people WHERE home=? AND death IS NULL AND realm>=1 AND realm<10
                       ORDER BY realm ASC,id LIMIT 1''',
                    (site,),
                ).fetchone()
                if learner:
                    db.execute(
                        'UPDATE people SET progress=progress+1 WHERE id=? AND realm<10',
                        (learner[0],),
                    )
        status = 'dissipated' if new_inten == 0 else ('fading' if new_inten < 35 else 'potent')
        db.execute(
            '''UPDATE site_spiritual_residues
               SET intensity=?,studies_total=?,status=? WHERE id=?''',
            (new_inten, studies, status, rid),
        )


def step(world, year):
    if not rules.get(world.db, 'spiritual-residues-enabled'):
        return
    step_residues(world.db, year, int(world.meta('seed')))


def inspect(db, page=1):
    for rid, site, orig, yr, inten, pur, stud, status in page_rows(
        db,
        '''SELECT id,settlement,origin_kind,formed_year,intensity,purity,studies_total,status
           FROM site_spiritual_residues ORDER BY intensity DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Residue #{rid} site #{site} {orig} [{status}] | int {inten}% pur {pur}% '
            f'| {stud} studies | yr {yr}'
        )
