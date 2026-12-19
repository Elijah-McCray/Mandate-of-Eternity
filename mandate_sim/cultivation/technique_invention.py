"""Open-ended technique invention and manuscript recombination engine.

Implements Section 047 of the Mandate of Eternity specification:
- Recombines intake, circulation, and concentration motifs from existing
  compiled `technique_manifests` into novel candidate drafts.
- Scores each draft for novelty (SHA-256 fingerprint distinctness), coherence,
  expected meridian strain, and peer-review status.
- Links drafts back to parent manifests for full intellectual lineage.
"""

import hashlib
import json

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE technique_drafts(
    id INTEGER PRIMARY KEY,
    inventor INTEGER REFERENCES people(id),
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    parent_manifest INTEGER REFERENCES technique_manifests(id),
    created_year INTEGER NOT NULL,
    intake_form TEXT NOT NULL,
    circulation_form TEXT NOT NULL,
    focus_form TEXT NOT NULL,
    novelty INTEGER NOT NULL CHECK(novelty BETWEEN 0 AND 100),
    coherence INTEGER NOT NULL CHECK(coherence BETWEEN 0 AND 100),
    strain_est INTEGER NOT NULL CHECK(strain_est BETWEEN 0 AND 100),
    draft_digest TEXT NOT NULL UNIQUE,
    status TEXT NOT NULL CHECK(status IN ('draft','reviewed','adopted','discarded'))
);
CREATE INDEX tech_drafts_by_status ON technique_drafts(status,created_year DESC,id DESC);
"""

INTAKES = ('still_breath', 'tidal_pull', 'ember_draw', 'cloud_sip', 'deep_root')
CIRCULATIONS = ('gentle_loop', 'cyclic_wheel', 'spiral_channel', 'layered_tide', 'direct_arc')
FOCUSES = ('anchored_mind', 'focused_lens', 'mirror_pool', 'void_gate', 'star_axis')


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def step_invention(db, year, seed):
    """Synthesize new technique drafts from senior researchers and review pending ones."""
    scholars = db.execute(
        '''SELECT id,home,realm FROM people
           WHERE death IS NULL AND realm>=2 ORDER BY realm DESC,id LIMIT 8'''
    ).fetchall()
    for pid, site, realm in scholars:
        rng = rng_for(seed, 'tech-invent', pid, year)
        if rng.randrange(100) >= 18:
            continue
        parent_id = None
        if _has_table(db, 'technique_manifests'):
            row = db.execute(
                'SELECT id FROM technique_manifests ORDER BY stability_score DESC,id DESC LIMIT 1'
            ).fetchone()
            parent_id = row[0] if row else None
        intake = INTAKES[rng.randrange(len(INTAKES))]
        circ = CIRCULATIONS[rng.randrange(len(CIRCULATIONS))]
        focus = FOCUSES[rng.randrange(len(FOCUSES))]
        digest = hashlib.sha256(
            json.dumps({'i': intake, 'c': circ, 'f': focus, 'site': site},
                       sort_keys=True, separators=(',', ':')).encode('utf-8')
        ).hexdigest()[:24]
        novelty = max(15, min(100, 40 + rng.randrange(48) + realm * 2))
        coherence = max(20, min(100, 46 + rng.randrange(36) + (6 if parent_id else 0)))
        strain = max(10, min(100, 58 - coherence // 3 + rng.randrange(20)))
        db.execute(
            '''INSERT OR IGNORE INTO technique_drafts
               (inventor,settlement,parent_manifest,created_year,intake_form,
                circulation_form,focus_form,novelty,coherence,strain_est,draft_digest,status)
               VALUES(?,?,?,?,?,?,?,?,?,?,?,'draft')''',
            (pid, site, parent_id, year, intake, circ, focus, novelty, coherence, strain, digest),
        )

    pending = db.execute(
        '''SELECT id,coherence,strain_est,novelty FROM technique_drafts
           WHERE status IN ('draft','reviewed') ORDER BY id LIMIT 20'''
    ).fetchall()
    for did, coh, strain, nov in pending:
        rng = rng_for(seed, 'tech-review', did, year)
        if rng.randrange(100) >= 35:
            continue
        if coh >= 68 and strain <= 48 and nov >= 50:
            new_status = 'adopted'
        elif coh < 42 or strain >= 72:
            new_status = 'discarded'
        else:
            new_status = 'reviewed'
        db.execute('UPDATE technique_drafts SET status=? WHERE id=?', (new_status, did))


def step(world, year):
    if not rules.get(world.db, 'technique-invention-enabled'):
        return
    step_invention(world.db, year, int(world.meta('seed')))


def inspect(db, page=1):
    for did, inv, site, yr, i_f, c_f, f_f, nov, coh, strain, status in page_rows(
        db,
        '''SELECT id,inventor,settlement,created_year,intake_form,circulation_form,
                  focus_form,novelty,coherence,strain_est,status
           FROM technique_drafts ORDER BY created_year DESC,coherence DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Draft #{did} inv #{inv or "-"} site #{site} [{status}] yr {yr} '
            f'| {i_f}+{c_f}+{f_f} | nov {nov}% coh {coh}% strain {strain}%'
        )
