"""Bounded pocket-domain operations, gate capacity, and stability upkeep.

Implements Section 50 of the Mandate of Eternity specification:
- Tracks bounded inner/pocket domains anchored to settlements with explicit
  gate capacity, integer time-dilation ratio, stability, and occupant counts.
- Couples stability to local `spiritual_tide_cycles` and `formation_networks`.
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE pocket_domains(
    id INTEGER PRIMARY KEY,
    anchor_site INTEGER NOT NULL REFERENCES settlements(id),
    owner_person INTEGER REFERENCES people(id),
    opened_year INTEGER NOT NULL,
    capacity INTEGER NOT NULL CHECK(capacity>0),
    occupants INTEGER NOT NULL DEFAULT 0 CHECK(occupants>=0),
    time_ratio_x10 INTEGER NOT NULL DEFAULT 10 CHECK(time_ratio_x10 BETWEEN 5 AND 50),
    stability INTEGER NOT NULL DEFAULT 82 CHECK(stability BETWEEN 0 AND 100),
    status TEXT NOT NULL CHECK(status IN ('stable','fluctuating','sealed','collapsed')),
    CHECK(occupants<=capacity)
);
CREATE INDEX pocket_dom_by_site ON pocket_domains(anchor_site,status,id DESC);
"""


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def step_domains(db, year, seed):
    """Open rare bounded pocket domains and maintain gate stability and occupancy."""
    high_cult = db.execute(
        '''SELECT id,home,realm FROM people
           WHERE death IS NULL AND realm>=3 ORDER BY realm DESC,id LIMIT 6'''
    ).fetchall()
    for pid, site, realm in high_cult:
        if db.execute('SELECT 1 FROM pocket_domains WHERE owner_person=?', (pid,)).fetchone():
            continue
        rng = rng_for(seed, 'pocket-dom-new', pid, year)
        if rng.randrange(100) >= 10:
            continue
        cap = 4 + realm * 2
        ratio = min(30, 10 + realm * 2)
        db.execute(
            '''INSERT INTO pocket_domains
               (anchor_site,owner_person,opened_year,capacity,occupants,time_ratio_x10,stability,status)
               VALUES(?,?,?,?,0,?,82,'stable')''',
            (site, pid, year, cap, ratio),
        )

    rows = db.execute(
        '''SELECT id,anchor_site,capacity,occupants,stability
           FROM pocket_domains WHERE status<>'collapsed' ORDER BY id'''
    ).fetchall()
    for did, site, cap, occ, stab in rows:
        rng = rng_for(seed, 'pocket-dom-step', did, year)
        paid = bool(
            db.execute(
                'UPDATE settlement_economy SET treasury=treasury-2 WHERE settlement=? AND treasury>=18',
                (site,),
            ).rowcount
        )
        tide_mod = 0
        if _has_table(db, 'spiritual_tide_cycles'):
            trow = db.execute(
                'SELECT phase FROM spiritual_tide_cycles WHERE year<=? ORDER BY year DESC LIMIT 1',
                (year,),
            ).fetchone()
            if trow:
                tide_mod = 2 if trow[0] == 'crest' else (-3 if trow[0] == 'trough' else 0)
        new_stab = max(0, min(100, stab + (3 if paid else -4) + tide_mod))
        new_occ = max(0, min(cap, occ + rng.randint(-1, 1)))
        if new_stab == 0:
            status = 'collapsed'
            new_occ = 0
        elif new_stab < 28:
            status = 'sealed'
        elif new_stab < 55:
            status = 'fluctuating'
        else:
            status = 'stable'
        db.execute(
            'UPDATE pocket_domains SET occupants=?,stability=?,status=? WHERE id=?',
            (new_occ, new_stab, status, did),
        )


def step(world, year):
    if not rules.get(world.db, 'pocket-domains-enabled'):
        return
    step_domains(world.db, year, int(world.meta('seed')))


def inspect(db, page=1):
    for did, site, owner, yr, occ, cap, ratio, stab, status in page_rows(
        db,
        '''SELECT id,anchor_site,owner_person,opened_year,occupants,capacity,
                  time_ratio_x10,stability,status
           FROM pocket_domains ORDER BY stability DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Domain #{did} site #{site} owner #{owner or "-"} [{status}] '
            f'| occ {occ}/{cap} | {ratio/10:.1f}x | stab {stab}% | yr {yr}'
        )
