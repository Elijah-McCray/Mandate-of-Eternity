"""Artifact lifecycle, wear/repair engineering, and provenance chain ledger.

Implements Sections 022 and 056 of the Mandate of Eternity specification:
- Tracks forged spiritual artifacts through minting, bonding, wear, fracture
  risk, funded repair cycles, custody transfers, and relic retirement.
- Seeds high-grade artifacts from completed `craft_orders` where present.
- Records immutable SHA-256 lineage digests and lifecycle event histories.
"""

import hashlib
import json

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE tracked_artifacts(
    id INTEGER PRIMARY KEY,
    origin_site INTEGER NOT NULL REFERENCES settlements(id),
    current_site INTEGER NOT NULL REFERENCES settlements(id),
    holder_person INTEGER REFERENCES people(id),
    kind TEXT NOT NULL CHECK(kind IN ('blade','mirror','cauldron','bell','seal','lantern')),
    grade INTEGER NOT NULL CHECK(grade BETWEEN 10 AND 100),
    integrity INTEGER NOT NULL DEFAULT 95 CHECK(integrity BETWEEN 0 AND 100),
    attunement INTEGER NOT NULL DEFAULT 20 CHECK(attunement BETWEEN 0 AND 100),
    forged_year INTEGER NOT NULL,
    repairs_total INTEGER NOT NULL DEFAULT 0,
    provenance_digest TEXT NOT NULL,
    status TEXT NOT NULL CHECK(status IN ('intact','worn','cracked','relic','destroyed'))
);
CREATE TABLE artifact_lifecycle_events(
    id INTEGER PRIMARY KEY,
    artifact INTEGER NOT NULL REFERENCES tracked_artifacts(id),
    year INTEGER NOT NULL,
    event_kind TEXT NOT NULL CHECK(event_kind IN ('forged','attuned','worn','repaired','transferred','retired')),
    note TEXT NOT NULL
);
CREATE INDEX tracked_art_by_site ON tracked_artifacts(current_site,status,id DESC);
CREATE INDEX art_events_by_art ON artifact_lifecycle_events(artifact,year DESC,id DESC);
"""

KINDS = ('blade', 'mirror', 'cauldron', 'bell', 'seal', 'lantern')


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _forge_digest(site, kind, grade, year):
    return hashlib.sha256(
        json.dumps({'site': site, 'kind': kind, 'grade': grade, 'year': year},
                   sort_keys=True, separators=(',', ':')).encode('utf-8')
    ).hexdigest()[:24]


def step_artifacts(db, year, seed):
    """Mint artifacts from strong craft orders/sites and advance wear, attunement, and repair."""
    minted = 0
    if _has_table(db, 'craft_orders'):
        orders = db.execute(
            '''SELECT id,settlement,quality_score FROM craft_orders
               WHERE completed_year=? AND grade IN ('master','fine')
               ORDER BY quality_score DESC LIMIT 4''',
            (year,),
        ).fetchall()
        for oid, site, score in orders:
            rng = rng_for(seed, 'tracked-art-new', oid, year)
            kind = KINDS[rng.randrange(len(KINDS))]
            grade = max(40, min(100, score or 70))
            holder = db.execute(
                'SELECT id FROM people WHERE home=? AND death IS NULL ORDER BY realm DESC,id LIMIT 1',
                (site,),
            ).fetchone()
            digest = _forge_digest(site, kind, grade, year)
            cur = db.execute(
                '''INSERT INTO tracked_artifacts
                   (origin_site,current_site,holder_person,kind,grade,integrity,attunement,
                    forged_year,provenance_digest,status)
                   VALUES(?,?,?,?,?,96,20,?,?,'intact')''',
                (site, site, holder[0] if holder else None, kind, grade, year, digest),
            )
            db.execute(
                '''INSERT INTO artifact_lifecycle_events(artifact,year,event_kind,note)
                   VALUES(?,?,'forged',?)''',
                (cur.lastrowid, year, f'Forged from craft order #{oid} at grade Q{grade}.'),
            )
            minted += 1

    if minted == 0:
        sites = db.execute('SELECT id FROM settlements WHERE population>=75 ORDER BY qi DESC,id LIMIT 6').fetchall()
        for (site,) in sites:
            rng = rng_for(seed, 'tracked-art-site', site, year)
            if rng.randrange(100) >= 14:
                continue
            kind = KINDS[rng.randrange(len(KINDS))]
            grade = 50 + rng.randrange(36)
            digest = _forge_digest(site, kind, grade, year)
            cur = db.execute(
                '''INSERT INTO tracked_artifacts
                   (origin_site,current_site,holder_person,kind,grade,integrity,attunement,
                    forged_year,provenance_digest,status)
                   VALUES(?,?,NULL,?,?,92,15,?,?,'intact')''',
                (site, site, kind, grade, year, digest),
            )
            db.execute(
                '''INSERT INTO artifact_lifecycle_events(artifact,year,event_kind,note)
                   VALUES(?,?,'forged',?)''',
                (cur.lastrowid, year, f'Commissioned at settlement #{site}.'),
            )

    rows = db.execute(
        '''SELECT id,current_site,holder_person,grade,integrity,attunement,repairs_total
           FROM tracked_artifacts WHERE status NOT IN ('destroyed','relic') ORDER BY id LIMIT 60'''
    ).fetchall()
    for aid, site, holder, grade, integ, attune, repairs in rows:
        rng = rng_for(seed, 'tracked-art-step', aid, year)
        if holder is not None:
            alive = db.execute('SELECT 1 FROM people WHERE id=? AND death IS NULL', (holder,)).fetchone()
            if not alive:
                rep = db.execute(
                    'SELECT id FROM people WHERE home=? AND death IS NULL ORDER BY realm DESC,id LIMIT 1',
                    (site,),
                ).fetchone()
                holder = rep[0] if rep else None
                db.execute(
                    '''INSERT INTO artifact_lifecycle_events(artifact,year,event_kind,note)
                       VALUES(?,?,'transferred',?)''',
                    (aid, year, f'Custody reassigned to person #{holder or "-"}.'),
                )

        new_integ = max(0, integ - (2 + rng.randrange(4)))
        new_attune = min(100, attune + (4 if holder is not None else 0))

        if new_integ < 45 and db.execute(
            'UPDATE settlement_economy SET treasury=treasury-2 WHERE settlement=? AND treasury>=16',
            (site,),
        ).rowcount:
            new_integ = min(100, new_integ + 28)
            repairs += 1
            db.execute(
                '''INSERT INTO artifact_lifecycle_events(artifact,year,event_kind,note)
                   VALUES(?,?,'repaired',?)''',
                (aid, year, f'Restored integrity to {new_integ}% (repair #{repairs}).'),
            )

        if new_integ == 0:
            status = 'destroyed'
            db.execute(
                '''INSERT INTO artifact_lifecycle_events(artifact,year,event_kind,note)
                   VALUES(?,?,'retired','Artifact integrity collapsed.')''',
                (aid, year),
            )
        elif new_attune >= 92 and grade >= 75:
            status = 'relic'
            db.execute(
                '''INSERT INTO artifact_lifecycle_events(artifact,year,event_kind,note)
                   VALUES(?,?,'retired','Elevated to venerated relic status.')''',
                (aid, year),
            )
        elif new_integ < 30:
            status = 'cracked'
        elif new_integ < 60:
            status = 'worn'
        else:
            status = 'intact'

        db.execute(
            '''UPDATE tracked_artifacts
               SET holder_person=?,integrity=?,attunement=?,repairs_total=?,status=?
               WHERE id=?''',
            (holder, new_integ, new_attune, repairs, status, aid),
        )


def settlement_defense_bonus(db, settlement):
    """Return defense bonus from intact/relic tracked artifacts at a settlement."""
    if not _has_table(db, 'tracked_artifacts'):
        return 0
    row = db.execute(
        '''SELECT count(*),coalesce(sum(CASE WHEN status='relic' THEN 1 ELSE 0 END),0)
           FROM tracked_artifacts
           WHERE current_site=? AND status IN ('intact','relic')''',
        (settlement,),
    ).fetchone()
    if not row or not row[0]:
        return 0
    return min(15, row[0] * 3 + (row[1] or 0) * 4)


def step(world, year):
    if not rules.get(world.db, 'artifact-lifecycle-enabled'):
        return
    step_artifacts(world.db, year, int(world.meta('seed')))


def inspect(db, page=1):
    for aid, site, holder, kind, grade, integ, attune, repairs, status in page_rows(
        db,
        '''SELECT id,current_site,holder_person,kind,grade,integrity,attunement,repairs_total,status
           FROM tracked_artifacts ORDER BY grade DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Artifact #{aid} {kind} Q{grade} [{status}] | site #{site} holder #{holder or "-"} '
            f'| integ {integ}% attune {attune}% | {repairs} repairs'
        )
