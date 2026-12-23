"""Personal and environmental trials, retained milestones and bounded local testimony."""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society import beliefs
from mandate_sim.society.society import rng_for
from mandate_sim.world.rules import get
from mandate_sim.cultivation import conditions


SCHEMA = """
CREATE TABLE trial_judgments(
    attempt INTEGER PRIMARY KEY REFERENCES breakthrough_attempts(id), work INTEGER UNIQUE NOT NULL
        REFERENCES breakthrough_plans(work),
    kind TEXT NOT NULL, grade TEXT NOT NULL, personal INTEGER NOT NULL, environmental INTEGER NOT NULL,
    protection INTEGER NOT NULL, prior_milestone INTEGER REFERENCES breakthrough_attempts(id),
    quality_score INTEGER NOT NULL CHECK(quality_score BETWEEN 0 AND 100),
    severity INTEGER NOT NULL CHECK(severity BETWEEN 0 AND 100),
    invested_progress INTEGER NOT NULL, integrity_loss INTEGER NOT NULL, defects_delta INTEGER NOT NULL,
    threshold INTEGER NOT NULL, severity_scale INTEGER NOT NULL,
    CHECK(invested_progress>=0 AND integrity_loss>=0)
);
CREATE TABLE trial_milestones(
    attempt INTEGER PRIMARY KEY REFERENCES trial_judgments(attempt),
    person INTEGER NOT NULL REFERENCES people(id), target INTEGER NOT NULL, learned INTEGER NOT NULL,
    design TEXT NOT NULL, revision INTEGER NOT NULL, built INTEGER NOT NULL,
    practice_credit INTEGER NOT NULL CHECK(practice_credit BETWEEN 1 AND 10),
    ended INTEGER, reason TEXT, CHECK((ended IS NULL)=(reason IS NULL))
);
CREATE UNIQUE INDEX partial_realm_milestone ON trial_milestones(person,target) WHERE ended IS NULL;
CREATE TABLE trial_signals(
    attempt INTEGER NOT NULL REFERENCES trial_judgments(attempt),
    witness INTEGER NOT NULL REFERENCES people(id), clarity INTEGER NOT NULL,
    perceived INTEGER NOT NULL CHECK(perceived BETWEEN 0 AND 10),
    evidence INTEGER NOT NULL REFERENCES personal_evidence(id), PRIMARY KEY(attempt,witness)
);
CREATE INDEX observed_trials ON trial_signals(witness,attempt DESC);
"""


def bounded(value):
    """Bounded.

    Parameters: value.
    """
    return max(0, min(100, value))


@dataclass(frozen=True)
class Evaluation:
    """Evaluation data and behavior."""
    kind: str
    personal: int
    environmental: int
    protection: int
    prior: int | None
    chance: int
    roll: int
    grade: str
    quality: int
    severity: int
    loss: int
    damage: int
    defects: int
    threshold: int
    scale: int

    @property
    def advanced(self):
        """Advanced."""
        return self.roll < self.chance


def evaluate(db, order, year, seed, candidate, gate, inner, progress):
    """Evaluate.

    Parameters: db, order, year, seed, candidate, gate, inner, progress.
    """
    (pid, realm, aptitude, mind, bone, physique, qi, shortage, quality, strain, prepared, retry,
        mastery, artifact, tonic, dao, channels) = candidate
    integrity, control, defects, aim, condition, pollution, stability, continuity = db.execute("""
        SELECT f.integrity,f.control,f.defects,b.intended,coalesce(s.condition,100),
            coalesce(s.pollution,0),w.stability,coalesce(a.continuity,100)
        FROM foundation_structures f JOIN breakthrough_plans b ON b.person=f.person
        LEFT JOIN field_sources s ON s.site=? LEFT JOIN inner_worlds w ON w.person=f.person
        LEFT JOIN assimilation a ON a.person=f.person WHERE b.work=?""", (order.site, order.id)).fetchone()
    prior = db.execute("""SELECT
        m.attempt,
        m.practice_credit
    FROM trial_milestones m
        JOIN foundation_structures f ON f.person=m.person AND f.design=m.design
            AND f.revision=m.revision AND f.built=m.built
        WHERE m.person=? AND m.target=? AND m.ended IS NULL""", (pid, realm + 1)).fetchone()
    if stability is not None and realm >= 3:
        kind = 'spatial boundary'
        focus = stability
    elif inner or continuity < 75:
        kind = 'soul coherence'
        focus = continuity
    elif dao >= 45:
        kind = 'Dao resonance'
        focus = dao
    else:
        kind = 'elemental balance'
        focus = (integrity + control) // 2
    # An external aid can reduce field stress but cannot supply personal understanding.
    personal = bounded((2 * mind + control + mastery + focus) // 5 - inner - (strain or 0) // 4 +
                       int(aim == 'refined') * 6 + (prior[1] if prior else 0))
    environmental = bounded((qi + condition + integrity) // 3 - pollution // 3 - gate.load)
    protection = min(18, artifact // 6 + int(tonic) * 4 + max(0, channels) // 2)
    chance = max(5, min(95, 17 + personal // 2 + min(35, environmental // 3 + protection) +
                        (quality or 0) // 8 - min(65, 13 * (realm - 2)) - gate.instability))
    roll = rng_for(seed, 'tribulation', pid, realm, year).randrange(100)
    threshold = get(db, 'trial-perfection')
    scale = get(db, 'trial-severity')
    spread = rng_for(seed, 'trial quality', pid, realm, year).randint(-10, 10)
    score = bounded((personal + control + integrity + environmental) // 4 + spread +
                    int(aim == 'refined') * 7 - defects // 4 - conditions.penalty(db, pid, 'tonic haze'))
    severity = damage = 0
    loss = progress
    if roll < chance:
        if score >= threshold and integrity >= 85 and defects <= 5 and personal >= 70:
            grade = 'perfect'
            change = -min(defects, 4)
        elif score < 45:
            grade = 'flawed'
            change = min(100 - defects, 6)
            damage = 5
        else:
            grade = 'successful'
            change = 0
    else:
        severity = bounded((roll - chance + gate.instability + max(0, 50 - personal) // 2 +
                            rng_for(seed, 'trial severity', pid, realm, year).randrange(21)) * scale // 100)
        if severity <= 20 and personal >= 45:
            grade = 'partial'
        elif severity >= 75:
            grade = 'fracture'
        elif severity >= 50:
            grade = 'deviation'
        else:
            grade = 'setback'
        loss = min(progress, 10 + severity // 2)
        damage = min(integrity, 3 + severity // 5)
        change = min(100 - defects, 1 + severity // 10)
    return Evaluation(kind, personal, environmental, protection, prior[0] if prior else None,
                      chance, roll, grade, score, severity, loss, damage, change, threshold, scale)


def settle(db, order, year, attempt, event, result):
    """Settle.

    Parameters: db, order, year, attempt, event, result.
    """
    actor = order.actor
    target = order.context['target']
    db.execute("""INSERT INTO trial_judgments VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
               (attempt, order.id, result.kind, result.grade, result.personal, result.environmental,
                result.protection, result.prior, result.quality, result.severity, result.loss,
                result.damage, result.defects, result.threshold, result.scale))
    db.execute("""UPDATE foundation_structures SET integrity=max(0,integrity-?),
        defects=max(0,min(100,defects+?)),control=min(100,control+?),
        phase=CASE WHEN integrity-?<35 OR ?='fracture' THEN 'damaged' ELSE phase END,
        remaining=CASE WHEN integrity-?<35 OR ?='fracture' THEN max(2,remaining) ELSE remaining END
        WHERE person=?""", (result.damage, result.defects, 2 if result.grade == 'perfect' else 0,
                            result.damage, result.grade, result.damage, result.grade, actor))
    if result.advanced or result.grade in ('partial', 'fracture'):
        db.execute("""UPDATE trial_milestones SET ended=?,reason=?
            WHERE person=? AND target=? AND ended IS NULL""",
                   (year, 'completed' if result.advanced else result.grade, actor, target))
    if result.grade == 'partial':
        db.execute("""INSERT INTO trial_milestones(attempt,person,target,learned,design,
            revision,built,practice_credit) SELECT ?,person,target,?,design,revision,built,?
            FROM breakthrough_plans WHERE work=?""", (attempt, year, min(10, 2 + result.personal // 12), order.id))
    if result.grade == 'fracture':
        conditions.change(db, actor, year, 'overload scar', result.severity // 2,
                          'trial', attempt, 'fractured during transformation')
    if result.grade == 'deviation':
        from mandate_sim.cultivation import inner_life

        inner_life.trigger(db, year, actor, 'disrupted circulation', result.severity // 3,
                           f'{result.kind} trial #{attempt}', event)
    observe(db, order, year, attempt, event, result)


def retire_superseded(db, year):
    """Retire superseded.

    Parameters: db, year.
    """
    db.execute("""UPDATE trial_milestones AS m SET ended=?,reason='structure or status changed'
        WHERE ended IS NULL AND NOT EXISTS(SELECT 1 FROM foundation_structures f
        JOIN people p ON p.id=f.person WHERE f.person=m.person AND f.design=m.design
        AND f.revision=m.revision AND f.built=m.built AND p.realm=m.target-1 AND p.death IS NULL)""",
               (year,))


def observe(db, order, year, attempt, event, result):
    """Observe.

    Parameters: db, order, year, attempt, event, result.
    """
    witnesses = db.execute("""SELECT
        s.person,
        s.clarity
    FROM spirit_senses s
        JOIN people p ON p.id=s.person WHERE p.home=? AND p.death IS NULL AND p.id<>?
          AND s.clarity>=25 AND NOT EXISTS(SELECT 1 FROM away_residents x WHERE x.person=p.id)
          AND NOT EXISTS(SELECT 1 FROM secluded_studies z WHERE z.person=p.id AND z.ended IS NULL)
        ORDER BY s.clarity DESC,s.person LIMIT 6""", (order.site, order.actor)).fetchall()
    for observer, clarity in witnesses:
        target = order.context['target']
        perceived = target if result.advanced and clarity >= 55 else target - 1
        confidence = min(90, clarity // 2 + 20)
        if beliefs.observe(db, year, observer, order.actor, 'realm signal', event, min(100, perceived * 25),
                           confidence, 'direct'):
            db.execute("""INSERT INTO trial_signals SELECT ?,?,?,?,id FROM personal_evidence
                WHERE observer=? AND event=? AND topic='realm signal'""",
                       (attempt, observer, clarity, perceived, observer, event))


def inspect(db, person, page=1):
    """Inspect.

    Parameters: db, person, page.
    """
    for row in page_rows(db, """SELECT a.id,a.year,a.target,a.chance,a.roll,t.kind,t.grade,t.personal,
        t.environmental,t.protection,t.quality_score,t.severity,t.invested_progress,t.integrity_loss,
        t.defects_delta,t.prior_milestone,m.practice_credit,m.ended,m.reason,
        (SELECT count(*) FROM trial_signals s WHERE s.attempt=a.id)
        FROM breakthrough_attempts a LEFT JOIN trial_judgments t ON t.attempt=a.id
        LEFT JOIN trial_milestones m ON m.attempt=a.id WHERE a.person=?
        ORDER BY a.year DESC,a.id DESC""", (person,), page):
        (attempt, year, target, chance, roll, kind, grade, personal, field, aid, quality, severity, loss,
         damage, defects, prior, credit, ended, reason, witnesses) = row
        print(f'{year} | trial #{attempt} | realm {target} | roll {roll}/{chance} | {kind or "legacy"}')
        if grade is None:
            continue
        print(f'  {grade} | personal {personal} | field {field} | protection {aid} | witnesses {witnesses}')
        print(
            f'  Quality {quality} | severity {severity} | progress spent {loss} | integrity lost {damage} | defects {defects:+d}')
        if prior:
            print(f'  Applied milestone from trial #{prior}')
        if credit:
            state = 'retained' if ended is None else f'{reason} in {ended}'
            print(f'  Partial transformation | practice credit {credit} | {state}')
