"""Scripture editions, translation fidelity, and errata verification logs.

Implements Section 102 of the Mandate of Eternity specification:
- Tracks versioned scripture editions and translations linked to source drafts,
  `paper_mills` quality, `reading_circles`, and `archive_catalogs`.
- Distinguishes faithful canonical editions from corrupted or incomplete copies.
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE scripture_editions(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    parent_edition INTEGER REFERENCES scripture_editions(id),
    published_year INTEGER NOT NULL,
    edition_kind TEXT NOT NULL CHECK(edition_kind IN ('original','copy','translation','annotated')),
    fidelity INTEGER NOT NULL CHECK(fidelity BETWEEN 0 AND 100),
    errata_count INTEGER NOT NULL DEFAULT 0 CHECK(errata_count>=0),
    copies_circulated INTEGER NOT NULL DEFAULT 1 CHECK(copies_circulated>=1),
    status TEXT NOT NULL CHECK(status IN ('canonical','usable','corrupted','lost'))
);
CREATE INDEX scrip_ed_by_site ON scripture_editions(settlement,status,published_year DESC);
"""

KINDS = ('original', 'copy', 'translation', 'annotated')


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def step_editions(db, year, seed):
    """Publish new scripture editions/translations and track archival fidelity."""
    sites = db.execute(
        'SELECT id FROM settlements WHERE population>=70 ORDER BY population DESC,id LIMIT 10'
    ).fetchall()
    for (site,) in sites:
        rng = rng_for(seed, 'scrip-ed-new', site, year)
        if rng.randrange(100) >= 18:
            continue
        parent = db.execute(
            "SELECT id,fidelity FROM scripture_editions WHERE status IN ('canonical','usable') ORDER BY fidelity DESC,id DESC LIMIT 1"
        ).fetchone()
        kind = 'original' if parent is None else KINDS[1 + rng.randrange(3)]
        base_fid = 88 if parent is None else max(30, min(100, parent[1] + rng.randint(-12, 8)))
        if _has_table(db, 'paper_mills') and db.execute(
            "SELECT 1 FROM paper_mills WHERE settlement=? AND status='active' LIMIT 1", (site,)
        ).fetchone():
            base_fid = min(100, base_fid + 5)
        if _has_table(db, 'archive_catalogs') and db.execute(
            "SELECT 1 FROM archive_catalogs WHERE settlement=? AND status='curated' LIMIT 1", (site,)
        ).fetchone():
            base_fid = min(100, base_fid + 5)
        errata = max(0, (100 - base_fid) // 14)
        if base_fid >= 82 and errata <= 1:
            status = 'canonical'
        elif base_fid >= 50:
            status = 'usable'
        else:
            status = 'corrupted'
        db.execute(
            '''INSERT INTO scripture_editions
               (settlement,parent_edition,published_year,edition_kind,fidelity,
                errata_count,copies_circulated,status)
               VALUES(?,?,?,?,?,?,1,?)''',
            (site, parent[0] if parent else None, year, kind, base_fid, errata, status),
        )

    rows = db.execute(
        '''SELECT id,fidelity,copies_circulated FROM scripture_editions
           WHERE status<>'lost' ORDER BY id LIMIT 40'''
    ).fetchall()
    for eid, fid, copies in rows:
        rng = rng_for(seed, 'scrip-ed-step', eid, year)
        if rng.randrange(100) < 28:
            copies = min(50, copies + 1)
            db.execute(
                'UPDATE scripture_editions SET copies_circulated=? WHERE id=?',
                (copies, eid),
            )
        elif fid < 40 and rng.randrange(100) < 8:
            db.execute("UPDATE scripture_editions SET status='lost' WHERE id=?", (eid,))


def step(world, year):
    if not rules.get(world.db, 'scripture-editions-enabled'):
        return
    step_editions(world.db, year, int(world.meta('seed')))


def inspect(db, page=1):
    for eid, site, par, yr, kind, fid, err, copies, status in page_rows(
        db,
        '''SELECT id,settlement,parent_edition,published_year,edition_kind,
                  fidelity,errata_count,copies_circulated,status
           FROM scripture_editions ORDER BY published_year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Edition #{eid} (par #{par or "-"}) site #{site} {kind} [{status}] '
            f'| fid {fid}% err {err} | {copies} copies | yr {yr}'
        )
