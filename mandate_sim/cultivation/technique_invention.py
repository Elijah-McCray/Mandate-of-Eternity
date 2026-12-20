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
CREATE TABLE technique_draft_adoptions(
    draft INTEGER PRIMARY KEY REFERENCES technique_drafts(id),
    technique INTEGER NOT NULL UNIQUE REFERENCES techniques(id),
    adopted_year INTEGER NOT NULL,
    parent_technique INTEGER REFERENCES techniques(id),
    adoption_note TEXT NOT NULL
);
CREATE INDEX draft_adoptions_by_technique ON technique_draft_adoptions(technique);
"""

INTAKES = ('still_breath', 'tidal_pull', 'ember_draw', 'cloud_sip', 'deep_root')
CIRCULATIONS = ('gentle_loop', 'cyclic_wheel', 'spiral_channel', 'layered_tide', 'direct_arc')
FOCUSES = ('anchored_mind', 'focused_lens', 'mirror_pool', 'void_gate', 'star_axis')


def _adopt(db, year, draft):
    """Turn a reviewed design into a usable technique with durable provenance.

    Drafts deliberately retain their experimental identity.  The adoption row is
    the bridge to the ordinary technique/knowledge/form pipeline, so later
    practice, compilation, copying, and revisions work without treating a
    speculative draft as if it had always been a published technique.
    """
    did, inventor, site, parent_manifest, intake, circulation, focus, novelty, coherence, strain = draft
    if db.execute('SELECT 1 FROM technique_draft_adoptions WHERE draft=?', (did,)).fetchone():
        return None
    parent = None
    if parent_manifest is not None:
        row = db.execute('SELECT technique FROM technique_manifests WHERE id=?', (parent_manifest,)).fetchone()
        parent = row[0] if row else None
    root = db.execute('SELECT root FROM people WHERE id=?', (inventor,)).fetchone()
    affinity = root[0] if root and root[0] and novelty >= 55 else 0
    power = max(2, min(55, 4 + novelty // 9 + coherence // 18 - strain // 30))
    difficulty = max(8, min(70, 12 + strain // 2 + power // 2 - coherence // 8))
    title = f'{intake.replace("_", " ").title()} {focus.replace("_", " ").title()} Art'
    technique = db.execute(
        '''INSERT INTO techniques(name,founder,parent,year,affinity,power,difficulty)
           VALUES(?,?,?,?,?,?,?)''',
        (title, inventor, parent, year, affinity, power, difficulty),
    ).lastrowid
    # Use the canonical form builder: drafts describe research motifs while the
    # form record describes the executable body mechanics used by practice.
    from mandate_sim.cultivation import technique_forms, knowledge_provenance
    seed_row = db.execute("SELECT value FROM meta WHERE key='seed'").fetchone()
    technique_forms.build(db, year, int(seed_row[0]) if seed_row else 0,
                          technique, parent, affinity, power, difficulty)
    db.execute('INSERT OR IGNORE INTO knowledge VALUES(?,?,?,?,NULL,NULL)',
               (inventor, technique, year, max(28, min(62, coherence // 2))))
    # The draft-to-technique mapping below carries the specific experimental
    # source; use the established self-invention citation category so this is
    # compatible with existing provenance migrations.
    knowledge_provenance.record(db, year, inventor, technique,
                                source_type='self invention', source_id=technique)
    note = f'adopted draft #{did}: {intake}/{circulation}/{focus}'
    db.execute('''INSERT INTO technique_draft_adoptions
                   (draft,technique,adopted_year,parent_technique,adoption_note)
                   VALUES(?,?,?,?,?)''', (did, technique, year, parent, note))
    return technique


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
        '''SELECT id,inventor,settlement,parent_manifest,intake_form,circulation_form,focus_form,
                  novelty,coherence,strain_est FROM technique_drafts
           WHERE status IN ('draft','reviewed') ORDER BY id LIMIT 20'''
    ).fetchall()
    for draft in pending:
        did, inventor, _site, _parent_manifest, _intake, _circulation, _focus, nov, coh, strain = draft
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
        if new_status == 'adopted':
            technique = _adopt(db, year, draft)
            if technique is not None:
                from mandate_sim.world.civilization import record
                record(db, year, 'technique_draft_adopted', inventor,
                       f'Adopted research draft #{did} as technique #{technique}')


def step(world, year):
    if not rules.get(world.db, 'technique-invention-enabled'):
        return
    step_invention(world.db, year, int(world.meta('seed')))


def inspect(db, page=1):
    for did, inv, site, yr, i_f, c_f, f_f, nov, coh, strain, status, technique in page_rows(
        db,
        '''SELECT d.id,d.inventor,d.settlement,d.created_year,d.intake_form,d.circulation_form,
                  d.focus_form,d.novelty,d.coherence,d.strain_est,d.status,a.technique
           FROM technique_drafts d LEFT JOIN technique_draft_adoptions a ON a.draft=d.id
           ORDER BY d.created_year DESC,d.coherence DESC,d.id DESC''',
        (),
        page,
    ):
        adopted = f' | technique #{technique}' if technique is not None else ''
        print(
            f'Draft #{did} inv #{inv or "-"} site #{site} [{status}] yr {yr} '
            f'| {i_f}+{c_f}+{f_f} | nov {nov}% coh {coh}% strain {strain}%{adopted}'
        )
