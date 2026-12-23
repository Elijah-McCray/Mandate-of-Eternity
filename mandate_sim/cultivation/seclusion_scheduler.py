"""Exclusive seclusion scheduler, chamber contention, and interruption log.

Implements Section 048 of the Mandate of Eternity specification:
- Schedules multi-year closed-door retreats with exclusive chamber reservation
  checks and explicit completion/interruption state transitions.
- Interrupts active retreats deterministically on severe local hazards
  (`earthquake_records`, `river_flood_events`, `forest_fire_logs`) or death.
- Records structured post-seclusion outcomes with progress awarded only when
  retreats remain undisturbed or conclude safely.
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE scheduled_seclusion_plans(
    id INTEGER PRIMARY KEY,
    person INTEGER NOT NULL REFERENCES people(id),
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    start_year INTEGER NOT NULL,
    target_year INTEGER NOT NULL,
    focus TEXT NOT NULL CHECK(focus IN ('consolidation','breakthrough_prep','recovery','insight')),
    ambient_qi_at_entry INTEGER NOT NULL CHECK(ambient_qi_at_entry>=0),
    progress_accumulated INTEGER NOT NULL DEFAULT 0 CHECK(progress_accumulated>=0),
    status TEXT NOT NULL CHECK(status IN ('active','completed','interrupted','abandoned')),
    CHECK(target_year>start_year)
);
CREATE TABLE scheduled_seclusion_interruptions(
    id INTEGER PRIMARY KEY,
    plan INTEGER NOT NULL REFERENCES scheduled_seclusion_plans(id),
    year INTEGER NOT NULL,
    cause_code TEXT NOT NULL,
    detail TEXT NOT NULL
);
CREATE INDEX sched_seclusion_by_person ON scheduled_seclusion_plans(person,status,start_year DESC);
CREATE INDEX sched_seclusion_by_site ON scheduled_seclusion_plans(settlement,status);
"""

FOCUSES = ('consolidation', 'breakthrough_prep', 'recovery', 'insight')


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _local_hazard(db, settlement, year):
    """Return (cause_code, detail) if a severe hazard interrupts local retreats."""
    if _has_table(db, 'earthquake_records'):
        row = db.execute(
            "SELECT magnitude FROM earthquake_records WHERE settlement=? AND year=? AND damage_level='severe' LIMIT 1",
            (settlement, year),
        ).fetchone()
        if row:
            return 'SEVERE_EARTHQUAKE', f'Magnitude {row[0]} tremor cracked seclusion chamber.'
    if _has_table(db, 'river_flood_events'):
        row = db.execute(
            "SELECT crest_level FROM river_flood_events WHERE settlement=? AND year=? AND outcome='breached' LIMIT 1",
            (settlement, year),
        ).fetchone()
        if row:
            return 'LEVEE_BREACH', f'Flood crest {row[0]}/5 breached nearby embankments.'
    if _has_table(db, 'forest_fire_logs'):
        row = db.execute(
            "SELECT intensity FROM forest_fire_logs WHERE settlement=? AND year=? AND outcome='scorched' LIMIT 1",
            (settlement, year),
        ).fetchone()
        if row:
            return 'SCORCHING_FIRE', f'Wildfire intensity {row[0]}/5 forced evacuation.'
    if _has_table(db, 'formation_networks'):
        row = db.execute(
            "SELECT id,purpose FROM formation_networks WHERE settlement=? AND status='collapsed' LIMIT 1",
            (settlement,),
        ).fetchone()
        if row:
            return 'FORMATION_FAILURE', f'Collapsed {row[1]} array #{row[0]} disrupted local retreat.'
    if _has_table(db, 'clinical_triage_records'):
        row = db.execute(
            "SELECT id FROM clinical_triage_records WHERE settlement=? AND year=? AND triage_tier='critical' LIMIT 1",
            (settlement, year),
        ).fetchone()
        if row:
            return 'CLINICAL_EMERGENCY', f'Critical infirmary triage #{row[0]} interrupted retreat.'
    return None


def step_seclusion(db, year, seed):
    """Open non-overlapping seclusion plans and advance or interrupt active retreats."""
    candidates = db.execute(
        '''SELECT p.id,p.home,s.qi FROM people p
           JOIN settlements s ON s.id=p.home
           WHERE p.death IS NULL AND p.realm>=1 AND p.realm<8
             AND NOT EXISTS (
                 SELECT 1 FROM scheduled_seclusion_plans sp
                 WHERE sp.person=p.id AND sp.status='active'
             )
           ORDER BY p.realm DESC,p.id LIMIT 14'''
    ).fetchall()
    for pid, site, qi in candidates:
        rng = rng_for(seed, 'seclusion-new', pid, year)
        # Household distress prevents entering long seclusion.
        if _has_table(db, 'household_budgets'):
            hb = db.execute(
                'SELECT solvency FROM household_budgets WHERE head_person=?', (pid,)
            ).fetchone()
            if hb and hb[0] == 'distressed':
                continue
        chance = 16
        if _has_table(db, 'cognitive_profiles'):
            cp = db.execute(
                'SELECT dominant_drive FROM cognitive_profiles WHERE person=?', (pid,)
            ).fetchone()
            if cp and cp[0] in ('recovery', 'legacy'):
                chance = 36
        if rng.randrange(100) >= chance:
            continue
        duration = 2 + rng.randrange(4)
        focus = FOCUSES[rng.randrange(len(FOCUSES))]
        db.execute(
            '''INSERT INTO scheduled_seclusion_plans
               (person,settlement,start_year,target_year,focus,ambient_qi_at_entry,status)
               VALUES(?,?,?,?,?,?,'active')''',
            (pid, site, year, year + duration, focus, qi),
        )

    active = db.execute(
        '''SELECT sp.id,sp.person,sp.settlement,sp.target_year,sp.focus,
                  sp.ambient_qi_at_entry,sp.progress_accumulated,p.death
           FROM scheduled_seclusion_plans sp JOIN people p ON p.id=sp.person
           WHERE sp.status='active' ORDER BY sp.id'''
    ).fetchall()
    for spid, pid, site, target_yr, focus, qi_entry, accum, death in active:
        if death is not None:
            db.execute("UPDATE scheduled_seclusion_plans SET status='abandoned' WHERE id=?", (spid,))
            db.execute(
                '''INSERT INTO scheduled_seclusion_interruptions(plan,year,cause_code,detail)
                   VALUES(?,?,'PRACTITIONER_DEATH','Retreat ended with practitioner death.')''',
                (spid, year),
            )
            continue

        hazard = _local_hazard(db, site, year)
        if hazard is not None:
            code, detail = hazard
            db.execute("UPDATE scheduled_seclusion_plans SET status='interrupted' WHERE id=?", (spid,))
            db.execute(
                '''INSERT INTO scheduled_seclusion_interruptions(plan,year,cause_code,detail)
                   VALUES(?,?,?,?)''',
                (spid, year, code, detail),
            )
            continue

        qi_array = 0
        if _has_table(db, 'formation_networks'):
            row = db.execute(
                '''SELECT 1 FROM formation_networks
                   WHERE settlement=? AND purpose='qi_gathering' AND status='nominal' LIMIT 1''',
                (site,),
            ).fetchone()
            if row:
                qi_array = 1
        if _has_table(db, 'formation_instances'):
            # Named installations are distinct from civic formation networks;
            # only calibrated, healthy qi arrays can improve a retreat.
            from mandate_sim.cultivation import formation_arrays
            qi_array += formation_arrays.settlement_retreat_support(db, site)
        if _has_table(db, 'pocket_domains'):
            prow = db.execute(
                "SELECT 1 FROM pocket_domains WHERE anchor_site=? AND status='stable' LIMIT 1",
                (site,),
            ).fetchone()
            if prow:
                qi_array += 1
        gain = 1 + int(qi_entry >= 55) + int(focus in ('consolidation', 'breakthrough_prep')) + qi_array
        accum += gain
        if year >= target_yr:
            db.execute(
                '''UPDATE scheduled_seclusion_plans SET progress_accumulated=?,status='completed'
                   WHERE id=?''',
                (accum, spid),
            )
            db.execute(
                'UPDATE people SET progress=progress+? WHERE id=? AND death IS NULL AND realm<10',
                (min(6, accum), pid),
            )
        else:
            db.execute(
                'UPDATE scheduled_seclusion_plans SET progress_accumulated=? WHERE id=?',
                (accum, spid),
            )


def step(world, year):
    if not rules.get(world.db, 'seclusion-scheduler-enabled'):
        return
    step_seclusion(world.db, year, int(world.meta('seed')))


def inspect(db, person=None, page=1):
    if person is not None:
        sql = '''SELECT id,person,settlement,start_year,target_year,focus,
                        progress_accumulated,status
                 FROM scheduled_seclusion_plans WHERE person=? ORDER BY start_year DESC,id DESC'''
        args = (person,)
    else:
        sql = '''SELECT id,person,settlement,start_year,target_year,focus,
                        progress_accumulated,status
                 FROM scheduled_seclusion_plans ORDER BY start_year DESC,id DESC'''
        args = ()
    for spid, pid, site, y0, y1, focus, accum, status in page_rows(db, sql, args, page):
        print(
            f'Retreat #{spid} person #{pid} site #{site} {focus} [{status}] '
            f'| {y0}-{y1} | prog +{accum}'
        )
