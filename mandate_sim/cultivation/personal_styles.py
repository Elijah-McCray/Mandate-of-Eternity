"""Personal martial and cultivation styles, adaptations and intellectual genealogy."""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world.civilization import record

SCHEMA = """
CREATE TABLE personal_styles(
    id INTEGER PRIMARY KEY,
    founder INTEGER NOT NULL REFERENCES people(id),
    base_technique INTEGER NOT NULL REFERENCES techniques(id),
    style_name TEXT NOT NULL,
    specialization TEXT NOT NULL CHECK(specialization IN (
        'precision','conservation','resilience','teaching','comprehension','flow'
    )),
    formed_year INTEGER NOT NULL,
    formalized_year INTEGER,
    formalized_by INTEGER REFERENCES people(id),
    coherence INTEGER NOT NULL CHECK(coherence BETWEEN 1 AND 100),
    efficiency_shift INTEGER NOT NULL CHECK(efficiency_shift BETWEEN -10 AND 15),
    strain_shift INTEGER NOT NULL CHECK(strain_shift BETWEEN -10 AND 10),
    parent_style INTEGER REFERENCES personal_styles(id),
    status TEXT NOT NULL CHECK(status IN ('emerging','established','formalized','dormant'))
);
CREATE UNIQUE INDEX founder_base_style ON personal_styles(founder,base_technique);
CREATE INDEX styles_by_parent ON personal_styles(parent_style,formed_year);
CREATE TABLE style_practitioners(
    style INTEGER NOT NULL REFERENCES personal_styles(id),
    person INTEGER NOT NULL REFERENCES people(id),
    learned_year INTEGER NOT NULL,
    source_person INTEGER REFERENCES people(id),
    proficiency INTEGER NOT NULL CHECK(proficiency BETWEEN 0 AND 100),
    last_practiced INTEGER NOT NULL,
    PRIMARY KEY(style,person)
);
CREATE INDEX styles_by_person ON style_practitioners(person,proficiency DESC,style);
CREATE TABLE style_adaptations(
    id INTEGER PRIMARY KEY,
    style INTEGER NOT NULL REFERENCES personal_styles(id),
    person INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    trigger_kind TEXT NOT NULL CHECK(trigger_kind IN ('practice','teaching','encounter','formalization')),
    delta_coherence INTEGER NOT NULL,
    note TEXT NOT NULL
);
CREATE INDEX adaptations_by_style ON style_adaptations(style,year DESC,id DESC);
"""

SPECIALIZATIONS = ('precision', 'conservation', 'resilience', 'teaching', 'comprehension', 'flow')
STYLE_EPITHETS = {
    'precision': 'Measured',
    'conservation': 'Sparing',
    'resilience': 'Enduring',
    'teaching': 'Lucid',
    'comprehension': 'Reflective',
    'flow': 'Unbroken',
}


def _choose_specialization(strength, comp, loyalty, ambition):
    """Choose specialization.

    Parameters: strength, comp, loyalty, ambition.
    """
    scores = {
        'precision': comp + strength // 2,
        'conservation': loyalty + comp // 2,
        'resilience': strength + loyalty // 2,
        'teaching': loyalty + comp,
        'comprehension': comp * 2 - ambition // 3,
        'flow': ambition + strength // 2,
    }
    return max(scores, key=lambda k: (scores[k], k))


def step(w, year):
    """Step.

    Parameters: w, year.
    """
    db = w.db
    seed = int(w.meta('seed'))
    # 1. Emerging personal styles from high-mastery living practitioners
    candidates = db.execute(
        '''SELECT
            k.person,
            k.technique,
            k.mastery,
            t.name,
            p.name,
            p.strength,
            p.comprehension,
            p.loyalty,
            p.ambition
        FROM knowledge k
        JOIN people p ON p.id=k.person
        JOIN techniques t ON t.id=k.technique
        WHERE p.death IS NULL AND k.mastery>=65
        AND EXISTS (SELECT 1 FROM ordinary_practice op
            WHERE op.person=k.person AND op.technique=k.technique
              AND op.year=? AND op.outcome='practiced' AND op.days>=7)
        AND NOT EXISTS (SELECT 1 FROM personal_styles s WHERE s.founder=k.person AND s.base_technique=k.technique)
        ORDER BY k.mastery DESC,k.person LIMIT 16''', (year,)
    ).fetchall()
    for pid, tid, mastery, tname, pname, strength, comp, loy, amb in candidates:
        rng = rng_for(seed, 'personal-style', pid, year)
        if rng.randrange(100) >= 12 + (mastery - 65) // 3:
            continue
        spec = _choose_specialization(strength, comp, loy, amb)
        surname = pname.split(' ')[0]
        style_name = f"{surname} {STYLE_EPITHETS[spec]} {tname}"
        # Check if founder learned a parent style on the same base technique
        parent = db.execute(
            '''SELECT sp.style FROM style_practitioners sp
            JOIN personal_styles ps ON ps.id=sp.style
            WHERE sp.person=? AND ps.base_technique=? AND ps.formed_year<?
            ORDER BY sp.proficiency DESC,sp.style LIMIT 1''',
            (pid, tid, year),
        ).fetchone()
        eff_shift = 4 if spec in ('conservation', 'flow', 'precision') else 2
        strain_shift = -3 if spec in ('conservation',
                                      'resilience') else (-1 if spec == 'flow' else 0)
        coherence = min(90, 35 + mastery // 2)
        sid = db.execute(
            '''INSERT INTO personal_styles
            (founder,base_technique,style_name,specialization,formed_year,formalized_year,
             formalized_by,coherence,efficiency_shift,strain_shift,parent_style,status)
            VALUES(?,?,?,?,?,NULL,NULL,?,?,?,?,?)''',
            (pid, tid, style_name, spec, year, coherence, eff_shift, strain_shift,
             parent[0] if parent else None, 'emerging'),
        ).lastrowid
        db.execute(
            'INSERT INTO style_practitioners VALUES(?,?,?,?,?,?)',
            (sid, pid, year, None, min(100, mastery // 2 + 15), year),
        )
        db.execute(
            '''INSERT INTO style_adaptations(style,person,year,trigger_kind,delta_coherence,note)
            VALUES(?,?,?,?,?,?)''',
            (sid, pid, year, 'practice', coherence,
             f'emerged from {mastery} mastery in technique #{tid}'),
        )
        record(db, year, 'personal_style_formed', pid, f'developed {style_name} ({spec})')

    # 2. Advance established/formalized status & transmit to active disciples who know the base technique
    active = db.execute(
        '''SELECT
            sp.style,
            sp.person,
            sp.proficiency,
            ps.base_technique,
            ps.coherence,
            ps.status,
            ps.style_name
        FROM style_practitioners sp
        JOIN personal_styles ps ON ps.id=sp.style
        JOIN people p ON p.id=sp.person
        WHERE p.death IS NULL AND sp.last_practiced<?
          AND EXISTS (SELECT 1 FROM ordinary_practice op
              WHERE op.person=sp.person AND op.year=?
                AND op.technique=ps.base_technique
                AND op.outcome='practiced' AND op.days>=7)
        ORDER BY sp.style,sp.person LIMIT 40''',
        (year, year),
    ).fetchall()
    for sid, pid, prof, tid, coh, status, sname in active:
        rng = rng_for(seed, 'style-advance', sid * 31 + pid, year)
        gain = 2 + rng.randrange(4)
        new_prof = min(100, prof + gain)
        db.execute(
            'UPDATE style_practitioners SET proficiency=?,last_practiced=? WHERE style=? AND person=?',
            (new_prof, year, sid, pid),
        )
        if status == 'emerging' and new_prof >= 65:
            new_coh = min(100, coh + 8)
            db.execute(
                "UPDATE personal_styles SET status='established',coherence=? WHERE id=?",
                (new_coh, sid),
            )
            db.execute(
                '''INSERT INTO style_adaptations(style,person,year,trigger_kind,delta_coherence,note)
                VALUES(?,?,?,?,?,?)''',
                (sid, pid, year, 'practice', new_coh - coh, 'stabilized personal style through repeated practice'),
            )
        elif status == 'established' and new_prof >= 85:
            new_coh = min(100, coh + 6)
            db.execute(
                "UPDATE personal_styles SET status='formalized',formalized_year=?,formalized_by=?,coherence=? WHERE id=?",
                (year, pid, new_coh, sid),
            )
            db.execute(
                '''INSERT INTO style_adaptations(style,person,year,trigger_kind,delta_coherence,note)
                VALUES(?,?,?,?,?,?)''',
                (sid, pid, year, 'formalization', new_coh - coh, f'formalized {sname} as a teachable variant'),
            )
            record(db, year, 'personal_style_formalized', pid, f'formalized {sname}')

        # Transmit to a living student who learned the base technique from this practitioner
        if new_prof >= 60:
            student = db.execute(
                '''SELECT k.person FROM knowledge k JOIN people p ON p.id=k.person
                WHERE k.source=? AND k.technique=? AND p.death IS NULL AND k.mastery>=30
                AND k.person<>?
                AND EXISTS (SELECT 1 FROM ordinary_practice op
                    WHERE op.person=k.person AND op.technique=k.technique
                      AND op.year=? AND op.outcome='practiced' AND op.days>=7
                      AND EXISTS (SELECT 1 FROM ordinary_practice teacher
                          WHERE teacher.person=? AND teacher.year=?
                            AND teacher.technique=? AND teacher.outcome='practiced'
                            AND teacher.days>=7 AND teacher.site=op.site))
                AND NOT EXISTS (SELECT 1 FROM style_practitioners sp WHERE sp.style=? AND sp.person=k.person)
                ORDER BY k.mastery DESC,k.person LIMIT 1''',
                (pid, tid, pid, year, pid, year, tid, sid),
            ).fetchone()
            if student and rng.randrange(100) < 35:
                db.execute(
                    'INSERT OR IGNORE INTO style_practitioners VALUES(?,?,?,?,?,?)',
                    (sid, student[0], year, pid, 20, year),
                )
                db.execute(
                    '''INSERT INTO style_adaptations(style,person,year,trigger_kind,delta_coherence,note)
                    VALUES(?,?,?,?,?,?)''',
                    (sid, student[0], year, 'teaching', 0, f'transmitted from person #{pid}'),
                )
                record(db, year, 'personal_style_taught', pid,
                       f'taught {sname} to person #{student[0]}')

    # 3. Mark styles with no living practitioners as dormant
    # A dormant lineage can resume when a surviving practitioner returns to practice.
    db.execute(
        '''UPDATE personal_styles SET status=CASE
            WHEN formalized_year IS NOT NULL THEN 'formalized'
            WHEN coherence>=75 THEN 'established' ELSE 'emerging' END
        WHERE status='dormant' AND EXISTS (
            SELECT 1 FROM style_practitioners sp JOIN people p ON p.id=sp.person
            WHERE sp.style=personal_styles.id AND p.death IS NULL
              AND sp.last_practiced=?
        )''', (year,)
    )
    db.execute(
        '''UPDATE personal_styles SET status='dormant'
        WHERE status<>'dormant' AND NOT EXISTS (
            SELECT 1 FROM style_practitioners sp JOIN people p ON p.id=sp.person
            WHERE sp.style=personal_styles.id AND p.death IS NULL
        )'''
    )


def style_bonus(db, person, technique):
    """Return proficiency-scaled (efficiency_shift, strain_shift) for a practitioner's best style."""
    if not db.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='style_practitioners'"
    ).fetchone():
        return 0, 0
    row = db.execute(
        '''SELECT
            ps.efficiency_shift,
            ps.strain_shift,
            sp.proficiency,
            ps.coherence
        FROM style_practitioners sp
        JOIN personal_styles ps ON ps.id=sp.style
        WHERE sp.person=? AND ps.base_technique=? AND ps.status<>'dormant'
        ORDER BY sp.proficiency DESC, ps.coherence DESC, ps.id LIMIT 1''',
        (person, technique),
    ).fetchone()
    if not row:
        return 0, 0
    eff, strain, prof, coherence = row
    # A poorly stabilized style cannot deliver its full nominal modification.
    scale = max(0, min(100, prof)) * max(0, min(100, coherence)) // 100
    # Truncate toward zero so a weak negative strain shift does not become a full point.
    def scaled(value):
        return (1 if value >= 0 else -1) * (abs(value) * scale // 100)

    return scaled(eff), scaled(strain)


def encounter_profile(db, person, technique):
    """Return the active style's bounded encounter contribution and identity."""
    if not db.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='style_practitioners'"
    ).fetchone():
        return None
    row = db.execute(
        '''SELECT ps.id,ps.specialization,ps.efficiency_shift,ps.strain_shift,
                  sp.proficiency,ps.coherence
           FROM style_practitioners sp JOIN personal_styles ps ON ps.id=sp.style
           WHERE sp.person=? AND ps.base_technique=? AND ps.status<>'dormant'
           ORDER BY sp.proficiency DESC,ps.coherence DESC,ps.id LIMIT 1''',
        (person, technique),
    ).fetchone()
    if not row:
        return None
    sid, specialization, efficiency, strain, proficiency, coherence = row
    scale = max(0, min(100, proficiency)) * max(0, min(100, coherence)) // 100
    score = efficiency * scale // 100
    # Lower strain helps an encounter, but less than direct technique efficiency.
    score += max(0, -strain) * scale // 200
    return sid, specialization, score, max(0, -strain) * scale // 100


def record_encounter_adaptation(db, year, person, technique, outcome, role):
    """Let a settled style learn from an actual encounter once per year."""
    if technique is None:
        return
    profile = encounter_profile(db, person, technique)
    if profile is None:
        return
    sid, specialization, _score, _relief = profile
    winning_outcome = 'initiator_prevailed' if role == 'initiator' else 'respondent_prevailed'
    delta = 2 if outcome == winning_outcome else (1 if outcome in ('draw', 'negotiated') else 0)
    if specialization in ('comprehension', 'flow') and delta:
        delta += 1
    if not delta:
        return
    old = db.execute('SELECT coherence FROM personal_styles WHERE id=?', (sid,)).fetchone()
    if not old:
        return
    new = min(100, old[0] + delta)
    actual = new - old[0]
    if not actual:
        return
    db.execute('UPDATE personal_styles SET coherence=? WHERE id=?', (new, sid))
    db.execute(
        '''INSERT INTO style_adaptations(style,person,year,trigger_kind,delta_coherence,note)
           VALUES(?,?,?,?,?,?)''',
        (sid, person, year, 'encounter', actual,
         f'{role} {outcome.replace("_", " ")} refined {specialization} application'),
    )


def inspect(db, person, page=1):
    """Inspect.

    Parameters: db, person, page.
    """
    for sid, name, spec, st, coh, eff, strn, prof, yr, src, parent in page_rows(
        db,
        '''SELECT ps.id,ps.style_name,ps.specialization,ps.status,ps.coherence,
        ps.efficiency_shift,ps.strain_shift,sp.proficiency,sp.learned_year,sp.source_person,ps.parent_style
        FROM style_practitioners sp
        JOIN personal_styles ps ON ps.id=sp.style
        WHERE sp.person=? ORDER BY sp.proficiency DESC,ps.id''',
        (person,),
        page,
    ):
        src_note = f'from #{src}' if src else 'original'
        p_note = f' | parent style #{parent}' if parent else ''
        print(f'  Style #{sid} {name} [{st}] ({spec}) | prof {prof}% | coh {coh} '
              f'| eff {eff:+d} strain {strn:+d} | {src_note} yr {yr}{p_note}')


def inspect_lineage(db, style_id, page=1):
    """Inspect lineage.

    Parameters: db, style_id, page.
    """
    row = db.execute(
        '''SELECT
            id,
            style_name,
            founder,
            base_technique,
            specialization,
            formed_year,
            formalized_year,
            status,
            coherence,
            parent_style
        FROM personal_styles WHERE id=?''',
        (style_id,),
    ).fetchone()
    if not row:
        print(f'No personal style #{style_id}.')
        return
    sid, name, founder, tid, spec, fyr, formyr, st, coh, parent = row
    print(f'Style #{sid}: {name} [{st}] | founder #{founder} | base technique #{tid} | '
          f'spec {spec} | formed {fyr} | formalized {formyr or "no"} | coherence {coh}')
    if parent:
        print(f'  Parent style: #{parent}')
    children = db.execute(
        'SELECT id,style_name,founder,formed_year FROM personal_styles WHERE parent_style=? ORDER BY formed_year,id',
        (style_id,),
    ).fetchall()
    if children:
        print('  Derived styles: ' +
              ', '.join(f'#{c[0]} {c[1]} (by #{c[2]}, yr {c[3]})' for c in children[:10]))
    for yr, pid, kind, dc, note in page_rows(
        db,
        '''SELECT year,person,trigger_kind,delta_coherence,note
        FROM style_adaptations WHERE style=? ORDER BY year DESC,id DESC''',
        (style_id,),
        page,
    ):
        print(f'  Year {yr} person #{pid} [{kind}] ({dc:+d} coh): {note}')
