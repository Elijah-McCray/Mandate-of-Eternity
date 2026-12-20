"""Soul continuity, soul-lamp signaling, and optional reincarnation lineage links.

Implements Sections 019, 071, and 088 of the Mandate of Eternity specification:
- Separates immutable biological identity (`people.mother`/`father`) from optional
  soul-continuity relations (`soul_incarnation_links`).
- Models bounded soul lamps (`soul_lamp_bonds`) that emit strictly limited
  presence signals (`lit`, `dimmed`, `extinguished`) without exposing exact
  locations, names, or private thoughts.
- Never modifies historical deaths, estates, offices, or legal ownership on
  reincarnation; new incarnations must already exist as distinct `people` rows.
"""

from dataclasses import dataclass
import hashlib
import json

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE soul_lamp_bonds(
    id INTEGER PRIMARY KEY,
    subject INTEGER NOT NULL REFERENCES people(id),
    custodian_site INTEGER NOT NULL REFERENCES settlements(id),
    bound_year INTEGER NOT NULL,
    last_signal_year INTEGER NOT NULL,
    lamp_state TEXT NOT NULL CHECK(lamp_state IN ('lit','dimmed','extinguished','shattered')),
    signal_strength INTEGER NOT NULL DEFAULT 80 CHECK(signal_strength BETWEEN 0 AND 100),
    seal_digest TEXT NOT NULL UNIQUE,
    UNIQUE(subject,custodian_site)
);
CREATE TABLE soul_signal_logs(
    id INTEGER PRIMARY KEY,
    lamp INTEGER NOT NULL REFERENCES soul_lamp_bonds(id),
    year INTEGER NOT NULL,
    signal_code TEXT NOT NULL CHECK(signal_code IN (
        'LAMP_BOUND','STEADY_FLAME','FLAME_DIMMED','FLAME_EXTINGUISHED','SEAL_SHATTERED'
    )),
    detail TEXT NOT NULL
);
CREATE TABLE soul_incarnation_links(
    id INTEGER PRIMARY KEY,
    prior_person INTEGER NOT NULL REFERENCES people(id),
    successor_person INTEGER NOT NULL UNIQUE REFERENCES people(id),
    linked_year INTEGER NOT NULL,
    continuity_grade INTEGER NOT NULL CHECK(continuity_grade BETWEEN 1 AND 100),
    memory_access TEXT NOT NULL CHECK(memory_access IN ('none','fragmentary','sealed')),
    evidence_digest TEXT NOT NULL UNIQUE,
    CHECK(prior_person<>successor_person)
);
CREATE INDEX soul_lamp_by_site ON soul_lamp_bonds(custodian_site,lamp_state,last_signal_year DESC);
CREATE INDEX soul_sig_by_lamp ON soul_signal_logs(lamp,year DESC,id DESC);
CREATE INDEX soul_inc_by_prior ON soul_incarnation_links(prior_person,linked_year DESC);
"""


@dataclass(frozen=True)
class LampSignal:
    """Immutable bounded signal emitted by a registered soul lamp."""
    lamp_id: int
    state: str
    code: str
    strength: int
    detail: str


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


def _evaluate_lamp(db, subject, current_state, strength, death_year, year):
    """Derive a strictly limited lamp signal from authoritative life state."""
    if death_year is not None:
        return 'extinguished', 'FLAME_EXTINGUISHED', 0, (
            f'Vital flame ceased on record (year {death_year}).'
        )
    strained = False
    if _has_table(db, 'infirmary_cases'):
        row = db.execute(
            '''SELECT max(severity) FROM infirmary_cases
               WHERE person=? AND outcome IN ('admitted','chronic')''',
            (subject,),
        ).fetchone()
        if row and row[0] is not None and row[0] >= 3:
            strained = True
    if _has_table(db, 'scheduled_seclusion_plans'):
        sec = db.execute(
            "SELECT 1 FROM scheduled_seclusion_plans WHERE person=? AND status='active' LIMIT 1",
            (subject,),
        ).fetchone()
        if sec and not strained:
            return 'lit', 'STEADY_FLAME', max(55, min(95, strength + 2)), (
                'Remote flame steady during closed practice.'
            )
    if strained:
        next_str = max(12, strength - 18)
        return 'dimmed', 'FLAME_DIMMED', next_str, (
            f'Flame flickered under undisclosed strain (strength {next_str}%).'
        )
    next_str = min(100, max(45, strength + 4))
    return 'lit', 'STEADY_FLAME', next_str, (
        f'Steady flame recorded in year {year} (strength {next_str}%).'
    )


def _bind_new_lamps(db, year, seed):
    """Bind soul lamps for notable living cultivators at their home settlements."""
    candidates = db.execute(
        '''SELECT p.id,p.home,p.realm FROM people p
           WHERE p.death IS NULL AND p.realm>=2
             AND NOT EXISTS (
                 SELECT 1 FROM soul_lamp_bonds slb
                 WHERE slb.subject=p.id AND slb.custodian_site=p.home
             )
           ORDER BY p.realm DESC,p.id LIMIT 8'''
    ).fetchall()
    for pid, site, realm in candidates:
        rng = rng_for(seed, 'soul-lamp-bind', pid, year)
        if rng.randrange(100) >= 35 + realm * 5:
            continue
        seal = _digest({'subject': pid, 'site': site, 'year': year, 'kind': 'lamp'})
        cur = db.execute(
            '''INSERT OR IGNORE INTO soul_lamp_bonds
               (subject,custodian_site,bound_year,last_signal_year,lamp_state,signal_strength,seal_digest)
               VALUES(?,?,?,?,'lit',85,?)''',
            (pid, site, year, year, seal),
        )
        if cur.rowcount:
            db.execute(
                '''INSERT INTO soul_signal_logs(lamp,year,signal_code,detail)
                   VALUES(?,?,'LAMP_BOUND',?)''',
                (cur.lastrowid, year, f'Soul lamp consecrated for subject #{pid} at site #{site}.'),
            )


def _update_existing_lamps(db, year):
    """Update active soul lamps and log state transitions without revealing secrets."""
    rows = db.execute(
        '''SELECT slb.id,slb.subject,slb.lamp_state,slb.signal_strength,p.death
           FROM soul_lamp_bonds slb
           JOIN people p ON p.id=slb.subject
           WHERE slb.lamp_state IN ('lit','dimmed')
           ORDER BY slb.id LIMIT 48'''
    ).fetchall()
    for lamp_id, subject, state, strength, death_year in rows:
        new_state, code, new_str, detail = _evaluate_lamp(
            db, subject, state, strength, death_year, year
        )
        db.execute(
            '''UPDATE soul_lamp_bonds
               SET lamp_state=?,signal_strength=?,last_signal_year=?
               WHERE id=?''',
            (new_state, new_str, year, lamp_id),
        )
        if new_state != state or (year % 5 == 0):
            db.execute(
                '''INSERT INTO soul_signal_logs(lamp,year,signal_code,detail)
                   VALUES(?,?,?,?)''',
                (lamp_id, year, code, detail),
            )


def _link_reincarnations(db, year, seed):
    """Link rare optional reincarnations when explicitly enabled by world rule."""
    if not rules.get(db, 'soul-reincarnation-enabled'):
        return
    priors = db.execute(
        '''SELECT p.id,p.home,p.realm FROM people p
           WHERE p.death IS NOT NULL AND p.realm>=3 AND (?-p.death)>=3
             AND NOT EXISTS (
                 SELECT 1 FROM soul_incarnation_links sil WHERE sil.prior_person=p.id
             )
           ORDER BY p.death DESC,p.id LIMIT 4''', (year,)
    ).fetchall()
    for prior_id, site, realm in priors:
        rng = rng_for(seed, 'soul-reincarnate', prior_id, year)
        if rng.randrange(100) >= 8 + realm:
            continue
        succ = db.execute(
            '''SELECT id FROM people
               WHERE death IS NULL AND birth=? AND home=? AND id<>?
                 AND NOT EXISTS (
                     SELECT 1 FROM soul_incarnation_links sil WHERE sil.successor_person=people.id
                 )
               ORDER BY id LIMIT 1''',
            (year, site, prior_id),
        ).fetchone()
        if not succ:
            continue
        grade = max(15, min(95, 30 + realm * 7 + rng.randint(-8, 12)))
        access = 'fragmentary' if grade >= 65 else 'sealed' if grade >= 40 else 'none'
        ev = _digest({
            'prior': prior_id,
            'successor': succ[0],
            'year': year,
            'grade': grade,
        })
        db.execute(
            '''INSERT OR IGNORE INTO soul_incarnation_links
               (prior_person,successor_person,linked_year,continuity_grade,memory_access,evidence_digest)
               VALUES(?,?,?,?,?,?)''',
            (prior_id, succ[0], year, grade, access, ev),
        )


def step_soul_lineage(db, year, seed):
    """Run annual soul-lamp maintenance and optional reincarnation linking."""
    _bind_new_lamps(db, year, seed)
    _update_existing_lamps(db, year)
    _link_reincarnations(db, year, seed)


def step(world, year):
    if not rules.get(world.db, 'soul-lineage-enabled'):
        return
    step_soul_lineage(world.db, year, world.seed)


def inspect(db, page=1):
    """Display bounded soul-lamp statuses and recent incarnation counts."""
    for lid, subj, site, yr, state, strength in page_rows(
        db,
        '''SELECT id,subject,custodian_site,last_signal_year,lamp_state,signal_strength
           FROM soul_lamp_bonds ORDER BY last_signal_year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Lamp #{lid} | subject #{subj} | site #{site} | '
            f'state={state} ({strength}%) | last_signal={yr}'
        )
