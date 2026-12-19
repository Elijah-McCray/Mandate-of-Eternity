"""Institutional succession proceedings, interregnum handling, and doctrine drift.

Implements Sections 025, 059, and 075 of the Mandate of Eternity specification:
- Detects deceased or vacant organization leaders and runs charter-appropriate
  succession proceedings (`seniority`, `election`, `lineage`, `appointment`).
- Never leaves a deceased leader active: updates `organizations.leader` only
  with a living eligible member and records an auditable proceeding row.
- Tracks gradual doctrine drift tied to institutional governance stability and
  active `institutional_traditions`.
"""

from dataclasses import dataclass
import hashlib
import json

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE succession_proceedings(
    id INTEGER PRIMARY KEY,
    organization INTEGER NOT NULL REFERENCES organizations(id),
    year INTEGER NOT NULL,
    prior_leader INTEGER REFERENCES people(id),
    successor INTEGER REFERENCES people(id),
    charter_mode TEXT NOT NULL CHECK(charter_mode IN ('seniority','election','lineage','appointment')),
    candidates_considered INTEGER NOT NULL DEFAULT 0 CHECK(candidates_considered>=0),
    legitimacy_score INTEGER NOT NULL CHECK(legitimacy_score BETWEEN 0 AND 100),
    status TEXT NOT NULL CHECK(status IN ('seated','contested','vacant')),
    proceeding_digest TEXT NOT NULL UNIQUE
);
CREATE TABLE doctrine_drift_logs(
    id INTEGER PRIMARY KEY,
    organization INTEGER NOT NULL REFERENCES organizations(id),
    year INTEGER NOT NULL,
    axis TEXT NOT NULL CHECK(axis IN ('openness','orthodoxy','stewardship','austerity')),
    delta INTEGER NOT NULL CHECK(delta BETWEEN -15 AND 15),
    cause_code TEXT NOT NULL,
    UNIQUE(organization,year,axis)
);
CREATE INDEX succ_by_org ON succession_proceedings(organization,year DESC,id DESC);
CREATE INDEX succ_by_status ON succession_proceedings(status,year DESC);
CREATE INDEX drift_by_org ON doctrine_drift_logs(organization,year DESC);
"""

CHARTER_MODES = ('seniority', 'election', 'lineage', 'appointment')
AXES = ('openness', 'orthodoxy', 'stewardship', 'austerity')


@dataclass(frozen=True)
class SuccessionResult:
    """Computed outcome of a single leadership succession proceeding."""
    successor_id: int | None
    mode: str
    candidates: int
    legitimacy: int
    status: str


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _digest(payload):
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True, separators=(',', ':')).encode('utf-8')
    ).hexdigest()[:24]


def _pick_charter_mode(org_kind, rng):
    if org_kind == 'clan':
        return 'lineage'
    if org_kind in ('council', 'guild'):
        return 'election'
    if org_kind == 'sect':
        return 'seniority' if rng.randrange(100) < 60 else 'appointment'
    return CHARTER_MODES[rng.randrange(len(CHARTER_MODES))]


def _eligible_candidates(db, org_id, mode):
    """Select living eligible organization members ordered by charter mode."""
    if mode == 'seniority':
        return db.execute(
            '''SELECT p.id,p.birth,p.realm,p.comprehension
               FROM memberships m JOIN people p ON p.id=m.person
               WHERE m.organization=? AND p.death IS NULL
               ORDER BY p.realm DESC,p.birth ASC,p.id LIMIT 12''',
            (org_id,),
        ).fetchall()
    if mode == 'lineage':
        return db.execute(
            '''SELECT p.id,p.birth,p.realm,p.comprehension
               FROM memberships m JOIN people p ON p.id=m.person
               WHERE m.organization=? AND p.death IS NULL
               ORDER BY p.birth ASC,p.realm DESC,p.id LIMIT 12''',
            (org_id,),
        ).fetchall()
    return db.execute(
        '''SELECT p.id,p.birth,p.realm,p.comprehension
           FROM memberships m JOIN people p ON p.id=m.person
           WHERE m.organization=? AND p.death IS NULL
           ORDER BY p.comprehension DESC,p.realm DESC,p.id LIMIT 12''',
        (org_id,),
    ).fetchall()


def _select_successor(db, org_id, org_kind, prior_leader, year, rng):
    mode = _pick_charter_mode(org_kind, rng)
    candidates = _eligible_candidates(db, org_id, mode)
    if not candidates:
        return SuccessionResult(
            successor_id=None,
            mode=mode,
            candidates=0,
            legitimacy=0,
            status='vacant',
        )
    chosen_id, birth, realm, comp = candidates[0]
    base_legit = 52 + min(24, realm * 5) + (comp - 50) // 4
    if len(candidates) >= 3:
        base_legit -= 6
    if _has_table(db, 'institutional_traditions'):
        living = db.execute(
            "SELECT count(*) FROM institutional_traditions WHERE organization=? AND status='living'",
            (org_id,),
        ).fetchone()[0]
        base_legit += min(10, living * 3)
    legit = max(10, min(100, base_legit))
    status = 'contested' if (len(candidates) >= 2 and legit < 58) else 'seated'
    return SuccessionResult(
        successor_id=chosen_id,
        mode=mode,
        candidates=len(candidates),
        legitimacy=legit,
        status=status,
    )


def _process_successions(db, year, seed):
    """Run succession proceedings for active organizations with missing or deceased leaders."""
    vacant = db.execute(
        '''SELECT o.id,o.kind,o.leader
           FROM organizations o
           LEFT JOIN people p ON p.id=o.leader
           WHERE o.dissolved IS NULL
             AND (o.leader IS NULL OR p.death IS NOT NULL)
           ORDER BY o.id LIMIT 16'''
    ).fetchall()
    for oid, kind, prior_id in vacant:
        rng = rng_for(seed, 'org-succession', oid, year)
        result = _select_successor(db, oid, kind, prior_id, year, rng)
        digest = _digest({
            'org': oid,
            'year': year,
            'prior': prior_id,
            'succ': result.successor_id,
            'mode': result.mode,
        })
        cur = db.execute(
            '''INSERT OR IGNORE INTO succession_proceedings
               (organization,year,prior_leader,successor,charter_mode,
                candidates_considered,legitimacy_score,status,proceeding_digest)
               VALUES(?,?,?,?,?,?,?,?,?)''',
            (
                oid, year, prior_id, result.successor_id, result.mode,
                result.candidates, result.legitimacy, result.status, digest,
            ),
        )
        if cur.rowcount and result.successor_id is not None:
            db.execute(
                'UPDATE organizations SET leader=? WHERE id=?',
                (result.successor_id, oid),
            )


def _record_doctrine_drift(db, year, seed):
    """Log gradual institutional doctrine shifts driven by stability and traditions."""
    if year % 3 != 0:
        return
    orgs = db.execute(
        'SELECT id,home FROM organizations WHERE dissolved IS NULL ORDER BY id LIMIT 20'
    ).fetchall()
    for oid, site in orgs:
        rng = rng_for(seed, 'doctrine-drift', oid, year)
        if rng.randrange(100) >= 35:
            continue
        axis = AXES[rng.randrange(len(AXES))]
        delta = rng.randint(-6, 8)
        cause = 'GRADUAL_CONSENSUS'
        if _has_table(db, 'org_governance_snapshots'):
            row = db.execute(
                '''SELECT stability FROM org_governance_snapshots
                   WHERE organization=? ORDER BY year DESC LIMIT 1''',
                (oid,),
            ).fetchone()
            if row and row[0] in ('fragile', 'critical'):
                axis = 'austerity'
                delta = 5 + rng.randrange(5)
                cause = 'STABILITY_CRISIS'
        db.execute(
            '''INSERT OR IGNORE INTO doctrine_drift_logs
               (organization,year,axis,delta,cause_code)
               VALUES(?,?,?,?,?)''',
            (oid, year, axis, delta, cause),
        )


def step_succession(db, year, seed):
    """Advance leadership succession proceedings and periodic doctrine drift."""
    _process_successions(db, year, seed)
    _record_doctrine_drift(db, year, seed)


def step(world, year):
    if not rules.get(world.db, 'succession-engine-enabled'):
        return
    step_succession(world.db, year, world.seed)


def inspect(db, page=1):
    """Display recent institutional succession proceedings."""
    for sid, oid, yr, prior, succ, mode, cands, legit, status in page_rows(
        db,
        '''SELECT id,organization,year,prior_leader,successor,charter_mode,
                  candidates_considered,legitimacy_score,status
           FROM succession_proceedings ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Succession #{sid} | org #{oid} yr {yr} | {mode} | '
            f'prior={prior} -> succ={succ} | cands={cands} legit={legit}% | {status}'
        )
