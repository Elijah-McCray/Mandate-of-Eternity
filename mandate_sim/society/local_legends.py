"""Local legends, folklore transmission, drift, and prestige effects.

Implements Sections 034, 062, and 084 of the Mandate of Eternity specification:
- Named legends tied to settlements, motifs, and optional historical figures
- Annual retelling increasing renown while gradually drifting accuracy
- Fading and revival cycles for older tales
- Paginated observer inspection for local legends
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE local_legends(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    subject_person INTEGER REFERENCES people(id),
    emerged_year INTEGER NOT NULL,
    motif TEXT NOT NULL CHECK(motif IN ('founder','river_spirit','broken_blade','hidden_peak','lantern_oath','autumn_bell')),
    renown INTEGER NOT NULL DEFAULT 30 CHECK(renown BETWEEN 0 AND 100),
    fidelity INTEGER NOT NULL DEFAULT 90 CHECK(fidelity BETWEEN 0 AND 100),
    retellings INTEGER NOT NULL DEFAULT 1,
    status TEXT NOT NULL CHECK(status IN ('living','mythic','fading','forgotten'))
);
CREATE INDEX local_legends_by_site ON local_legends(settlement,status,id DESC);
"""

MOTIFS = ('founder', 'river_spirit', 'broken_blade', 'hidden_peak', 'lantern_oath', 'autumn_bell')


def step_legends(db, year, seed):
    """Birth new local legends and advance retelling, drift, and fading cycles."""
    sites = db.execute('SELECT id FROM settlements ORDER BY id LIMIT 16').fetchall()
    for (site,) in sites:
        rng = rng_for(seed, 'legend-new', site, year)
        if rng.randrange(100) >= 8:
            continue
        active = db.execute(
            "SELECT count(*) FROM local_legends WHERE settlement=? AND status<>'forgotten'",
            (site,),
        ).fetchone()[0]
        if active >= 4:
            continue
        person = db.execute(
            'SELECT id FROM people WHERE home=? ORDER BY realm DESC,birth ASC,id LIMIT 1',
            (site,),
        ).fetchone()
        motif = MOTIFS[rng.randrange(len(MOTIFS))]
        db.execute(
            '''INSERT INTO local_legends
               (settlement,subject_person,emerged_year,motif,renown,fidelity,retellings,status)
               VALUES(?,?,?,?,30,90,1,'living')''',
            (site, person[0] if person else None, year, motif),
        )

    rows = db.execute(
        '''SELECT
            id,
            renown,
            fidelity,
            retellings,
            status
        FROM local_legends WHERE status<>'forgotten' ORDER BY id'''
    ).fetchall()
    for lid, renown, fid, retell, status in rows:
        rng = rng_for(seed, 'legend-step', lid, year)
        if rng.randrange(100) < 42:
            retell += 1
            renown = min(100, renown + 2 + rng.randrange(4))
            fid = max(0, fid - rng.randrange(3))
        else:
            renown = max(0, renown - 2)
            fid = max(0, fid - 1)
        if renown == 0:
            new_status = 'forgotten'
        elif renown < 20:
            new_status = 'fading'
        elif fid < 45 and renown >= 60:
            new_status = 'mythic'
        else:
            new_status = 'living'
        db.execute(
            '''UPDATE local_legends
               SET renown=?,fidelity=?,retellings=?,status=?
               WHERE id=?''',
            (renown, fid, retell, new_status, lid),
        )


def step(world, year):
    """Step.

    Parameters: world, year.
    """
    if not rules.get(world.db, 'local-legends-enabled'):
        return
    step_legends(world.db, year, int(world.meta('seed')))


def inspect(db, page=1):
    """Inspect.

    Parameters: db, page.
    """
    for lid, site, pid, yr, motif, ren, fid, ret, status in page_rows(
        db,
        '''SELECT id,settlement,subject_person,emerged_year,motif,renown,fidelity,retellings,status
           FROM local_legends ORDER BY renown DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Legend #{lid} site #{site} subj #{pid or "-"} {motif} [{status}] '
            f'| renown {ren}% fidelity {fid}% | {ret} retellings | yr {yr}'
        )
