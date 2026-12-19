"""Multi-member survey expeditions, provisions tracking, and map versioning.

Implements Sections 008, 024, 052, 057, and 079 of the Mandate of Eternity specification:
- Dispatches bounded expedition parties with explicit provisions and leader
  assignment grounded in open `convergence_leads` or unmapped regions.
- Records observed map versions (`expedition_map_entries`) strictly separate
  from omniscient world truth; expeditions can return empty or turn back under
  flood/drought hazards.
"""

from dataclasses import dataclass
import hashlib
import json

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE expedition_party_logs(
    id INTEGER PRIMARY KEY,
    origin_site INTEGER NOT NULL REFERENCES settlements(id),
    target_site INTEGER NOT NULL REFERENCES settlements(id),
    leader INTEGER REFERENCES people(id),
    party_size INTEGER NOT NULL CHECK(party_size BETWEEN 1 AND 24),
    provisions_spent INTEGER NOT NULL DEFAULT 0 CHECK(provisions_spent>=0),
    departed_year INTEGER NOT NULL,
    returned_year INTEGER,
    outcome TEXT NOT NULL CHECK(outcome IN ('en_route','mapped','empty_survey','turned_back')),
    party_digest TEXT NOT NULL UNIQUE
);
CREATE TABLE expedition_map_entries(
    id INTEGER PRIMARY KEY,
    expedition INTEGER NOT NULL REFERENCES expedition_party_logs(id),
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    recorded_year INTEGER NOT NULL,
    coverage_pct INTEGER NOT NULL CHECK(coverage_pct BETWEEN 0 AND 100),
    confidence_pct INTEGER NOT NULL CHECK(confidence_pct BETWEEN 0 AND 100),
    note TEXT NOT NULL
);
CREATE INDEX exp_party_by_status ON expedition_party_logs(outcome,departed_year DESC);
CREATE INDEX exp_map_by_site ON expedition_map_entries(settlement,recorded_year DESC);
"""


@dataclass(frozen=True)
class SurveyOutcome:
    """Result of resolving one survey expedition leg."""
    outcome: str
    coverage: int
    confidence: int
    note: str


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


def _pick_target(db, origin, sites, rng):
    if _has_table(db, 'convergence_leads'):
        row = db.execute(
            "SELECT settlement FROM convergence_leads WHERE status='open' ORDER BY confidence DESC,id LIMIT 1"
        ).fetchone()
        if row and row[0] != origin:
            return row[0]
    others = [s for s in sites if s != origin]
    return others[rng.randrange(len(others))] if others else origin


def _hazard_blocks(db, site, year):
    if _has_table(db, 'river_flood_events'):
        row = db.execute(
            "SELECT 1 FROM river_flood_events WHERE settlement=? AND year=? AND outcome='breached' LIMIT 1",
            (site, year),
        ).fetchone()
        if row:
            return 'levee breach blocked crossing'
    if _has_table(db, 'drought_logs'):
        row = db.execute(
            'SELECT severity FROM drought_logs WHERE settlement=? AND year=? AND severity>=4 LIMIT 1',
            (site, year),
        ).fetchone()
        if row:
            return f'severe drought ({row[0]}/5) exhausted water'
    return None


def _dispatch_parties(db, year, seed):
    sites = [r[0] for r in db.execute('SELECT id FROM settlements ORDER BY id LIMIT 12').fetchall()]
    if len(sites) < 2:
        return
    for origin in sites:
        rng = rng_for(seed, 'exp-dispatch', origin, year)
        if rng.randrange(100) >= 22:
            continue
        leader_row = db.execute(
            '''SELECT id FROM people
               WHERE death IS NULL AND home=? AND (?-birth)>=20
               ORDER BY comprehension DESC,realm DESC,id LIMIT 1''',
            (origin, year),
        ).fetchone()
        leader = leader_row[0] if leader_row else None
        party_size = 2 + rng.randrange(6)
        prov = party_size * 2
        if not db.execute(
            'UPDATE settlement_economy SET treasury=treasury-? WHERE settlement=? AND treasury>=?',
            (prov, origin, prov + 8),
        ).rowcount:
            continue
        target = _pick_target(db, origin, sites, rng)
        digest = _digest({'orig': origin, 'tgt': target, 'y': year, 'ldr': leader})
        db.execute(
            '''INSERT OR IGNORE INTO expedition_party_logs
               (origin_site,target_site,leader,party_size,provisions_spent,
                departed_year,outcome,party_digest)
               VALUES(?,?,?,?,?,?,'en_route',?)''',
            (origin, target, leader, party_size, prov, year, digest),
        )


def _resolve_parties(db, year, seed):
    rows = db.execute(
        '''SELECT id,origin_site,target_site,leader,party_size
           FROM expedition_party_logs
           WHERE outcome='en_route' AND departed_year<?
           ORDER BY departed_year,id LIMIT 20''',
        (year,),
    ).fetchall()
    for eid, origin, target, leader, size in rows:
        rng = rng_for(seed, 'exp-resolve', eid, year)
        hazard = _hazard_blocks(db, target, year)
        if hazard:
            res = SurveyOutcome('turned_back', 0, 20, f'Turned back: {hazard}.')
        elif rng.randrange(100) < 62:
            cov = min(100, 30 + size * 8 + rng.randrange(20))
            conf = min(95, 40 + rng.randrange(40))
            res = SurveyOutcome('mapped', cov, conf, f'Surveyed site #{target} ({cov}% coverage).')
        else:
            res = SurveyOutcome('empty_survey', 15, 35, f'Returned from site #{target} with no new finds.')

        db.execute(
            'UPDATE expedition_party_logs SET outcome=?,returned_year=? WHERE id=?',
            (res.outcome, year, eid),
        )
        db.execute(
            '''INSERT INTO expedition_map_entries
               (expedition,settlement,recorded_year,coverage_pct,confidence_pct,note)
               VALUES(?,?,?,?,?,?)''',
            (eid, target, year, res.coverage, res.confidence, res.note),
        )


def step_expeditions(db, year, seed):
    """Dispatch new survey parties and resolve returning expeditions."""
    _dispatch_parties(db, year, seed)
    _resolve_parties(db, year, seed)


def step(world, year):
    if not rules.get(world.db, 'expedition-parties-enabled'):
        return
    step_expeditions(world.db, year, world.seed)


def inspect(db, page=1):
    """Display recent survey expedition parties and mapping outcomes."""
    for eid, orig, tgt, ldr, size, prov, dep, ret, out in page_rows(
        db,
        '''SELECT id,origin_site,target_site,leader,party_size,provisions_spent,
                  departed_year,returned_year,outcome
           FROM expedition_party_logs ORDER BY departed_year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Expedition #{eid} | #{orig}->#{tgt} | leader={ldr} size={size} '
            f'prov={prov} | yr {dep}->{ret} | {out}'
        )
