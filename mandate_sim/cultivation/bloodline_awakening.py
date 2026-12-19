"""Dormant bloodline traits, generational inheritance attenuation, and trigger awakening.

Implements Sections 014, 041, and 049 of the Mandate of Eternity specification:
- Tracks explicit `bloodline_expressions` per living cultivator rather than
  hardcoding flat immortal-heir bonuses.
- Supports dormant traits that awaken only when age, realm, or strain trigger
  thresholds are satisfied, and models bounded generational purity decay.
- Feeds `breakthrough_pipeline.py` with a small bounded awakening factor.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE bloodline_expressions(
    id INTEGER PRIMARY KEY,
    person INTEGER NOT NULL UNIQUE REFERENCES people(id),
    lineage_tag TEXT NOT NULL CHECK(lineage_tag IN ('vermilion','azure','ironbone','jade_marrow','mist_spirit')),
    generation INTEGER NOT NULL CHECK(generation>=1),
    purity_pct INTEGER NOT NULL CHECK(purity_pct BETWEEN 5 AND 100),
    trigger_kind TEXT NOT NULL CHECK(trigger_kind IN ('realm_gate','age_gate','strain_shock')),
    status TEXT NOT NULL CHECK(status IN ('dormant','awakened','faded')),
    awakened_year INTEGER
);
CREATE TABLE bloodline_events(
    id INTEGER PRIMARY KEY,
    expression INTEGER NOT NULL REFERENCES bloodline_expressions(id),
    year INTEGER NOT NULL,
    event_code TEXT NOT NULL CHECK(event_code IN ('INHERITED','AWAKENED','FADED')),
    purity_after INTEGER NOT NULL CHECK(purity_after BETWEEN 0 AND 100),
    detail TEXT NOT NULL
);
CREATE INDEX be_by_status_purity ON bloodline_expressions(status,purity_pct DESC);
CREATE INDEX bl_ev_by_expr ON bloodline_events(expression,year DESC,id DESC);
"""

LINEAGES = ('vermilion', 'azure', 'ironbone', 'jade_marrow', 'mist_spirit')
TRIGGERS = ('realm_gate', 'age_gate', 'strain_shock')


@dataclass(frozen=True)
class BloodlineBonus:
    """Bounded breakthrough readiness modifier from an awakened bloodline."""
    purity: int
    bonus: int


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _seed_expressions(db, year, seed):
    candidates = db.execute(
        '''SELECT p.id,p.realm FROM people p
           WHERE p.death IS NULL
             AND NOT EXISTS (
                 SELECT 1 FROM bloodline_expressions b WHERE b.person=p.id
             )
           ORDER BY p.realm DESC,p.id LIMIT 24'''
    ).fetchall()
    for pid, realm in candidates:
        rng = rng_for(seed, 'bloodline-seed', pid, year)
        if rng.randrange(100) >= 28:
            continue
        lineage = LINEAGES[rng.randrange(len(LINEAGES))]
        trigger = TRIGGERS[rng.randrange(len(TRIGGERS))]
        gen = 1 + rng.randrange(4)
        base_purity = max(12, 85 - (gen - 1) * 18 + rng.randrange(16))
        purity = min(100, base_purity)
        cur = db.execute(
            '''INSERT OR IGNORE INTO bloodline_expressions
               (person,lineage_tag,generation,purity_pct,trigger_kind,status,awakened_year)
               VALUES(?,?,?,?,?,'dormant',NULL)''',
            (pid, lineage, gen, purity, trigger),
        )
        if cur.rowcount:
            db.execute(
                '''INSERT INTO bloodline_events(expression,year,event_code,purity_after,detail)
                   VALUES(?,?,'INHERITED',?,?)''',
                (cur.lastrowid, year, purity, f'Dormant {lineage} bloodline (gen {gen}, trigger {trigger}).'),
            )


def _evaluate_awakenings(db, year):
    rows = db.execute(
        '''SELECT b.id,b.person,b.lineage_tag,b.purity_pct,b.trigger_kind,b.status,
                  p.realm,p.birth,p.death
           FROM bloodline_expressions b
           JOIN people p ON p.id=b.person
           WHERE b.status='dormant'
           ORDER BY b.id LIMIT 48'''
    ).fetchall()
    has_strain = _has_table(db, 'meridian_strain_records')
    for bid, pid, lineage, purity, trigger, status, realm, birth, death in rows:
        if death is not None:
            continue
        age = max(0, year - birth)
        awaken = False
        reason = ''
        if trigger == 'realm_gate' and realm >= 3:
            awaken = True
            reason = f'Reached realm {realm}.'
        elif trigger == 'age_gate' and age >= 28:
            awaken = True
            reason = f'Matured to age {age}.'
        elif trigger == 'strain_shock' and has_strain:
            srow = db.execute(
                'SELECT strain_load FROM meridian_strain_records WHERE person=?', (pid,)
            ).fetchone()
            if srow and srow[0] >= 45:
                awaken = True
                reason = f'Awakened under meridian strain {srow[0]}/100.'
        if awaken:
            new_status = 'awakened' if purity >= 20 else 'faded'
            ev_code = 'AWAKENED' if new_status == 'awakened' else 'FADED'
            db.execute(
                '''UPDATE bloodline_expressions SET status=?,awakened_year=? WHERE id=?''',
                (new_status, year, bid),
            )
            db.execute(
                '''INSERT INTO bloodline_events(expression,year,event_code,purity_after,detail)
                   VALUES(?,?,?,?,?)''',
                (bid, year, ev_code, purity, f'{lineage}: {reason}'),
            )


def step(world, year):
    if not rules.get(world.db, 'bloodline-awakening-enabled'):
        return
    _evaluate_awakenings(world.db, year)
    _seed_expressions(world.db, year, world.seed)


def inspect(db, page=1):
    """Display dormant, awakened, and faded bloodline expressions."""
    for bid, pid, lineage, gen, purity, trigger, status, ay in page_rows(
        db,
        '''SELECT id,person,lineage_tag,generation,purity_pct,trigger_kind,status,awakened_year
           FROM bloodline_expressions ORDER BY status='awakened' DESC,purity_pct DESC,id DESC''',
        (),
        page,
    ):
        yr_lbl = str(ay) if ay is not None else '-'
        print(
            f'Bloodline #{bid} | person #{pid} | {lineage} gen {gen} ({purity}%) | '
            f'trigger {trigger} | {status} (yr {yr_lbl})'
        )
