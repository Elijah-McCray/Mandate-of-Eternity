"""Bounded combinations of learned arts, repeatability and independent transmission."""

from dataclasses import asdict, dataclass
from hashlib import sha256
from itertools import combinations
import json

from mandate_sim.cultivation import technique_forms
from mandate_sim.cultivation.cultivation import compatible, learn
from mandate_sim.runtime import scheduler, tasks
from mandate_sim.society.society import rng_for
from mandate_sim.world.civilization import record


SCHEMA = """
CREATE TABLE composite_trials(
    work INTEGER PRIMARY KEY REFERENCES work_orders(id),
    researcher INTEGER NOT NULL REFERENCES people(id),
    signature TEXT NOT NULL,
    mode TEXT NOT NULL CHECK(mode IN ('sequence','parallel')),
    purpose TEXT NOT NULL,
    cost INTEGER NOT NULL CHECK(cost>0),
    strain INTEGER NOT NULL CHECK(strain>=0),
    reliability INTEGER NOT NULL CHECK(reliability BETWEEN 0 AND 100),
    roll INTEGER CHECK(roll BETWEEN 0 AND 99),
    effect INTEGER,
    resolved INTEGER
);
CREATE INDEX composite_evidence ON composite_trials(researcher,signature,resolved);
CREATE TABLE trial_components(
    work INTEGER NOT NULL REFERENCES composite_trials(work),
    ordinal INTEGER NOT NULL CHECK(ordinal BETWEEN 1 AND 4),
    technique INTEGER NOT NULL REFERENCES techniques(id),
    learned INTEGER NOT NULL,
    mastery INTEGER NOT NULL,
    source INTEGER REFERENCES people(id),
    snapshot TEXT NOT NULL,
    PRIMARY KEY(work,ordinal),
    UNIQUE(work,technique)
);
CREATE INDEX component_uses ON trial_components(technique,work);
CREATE TABLE composite_research(
    researcher INTEGER NOT NULL REFERENCES people(id),
    signature TEXT NOT NULL,
    prototype INTEGER NOT NULL REFERENCES composite_trials(work),
    successes INTEGER NOT NULL,
    last_success INTEGER NOT NULL,
    codified INTEGER UNIQUE REFERENCES techniques(id),
    PRIMARY KEY(researcher,signature)
);
CREATE TABLE composite_lineage(
    technique INTEGER NOT NULL REFERENCES techniques(id),
    ordinal INTEGER NOT NULL,
    precursor INTEGER NOT NULL REFERENCES techniques(id),
    snapshot TEXT NOT NULL,
    PRIMARY KEY(technique,ordinal),
    CHECK(precursor<technique)
);
CREATE INDEX composite_children ON composite_lineage(precursor,technique);
"""


@dataclass(frozen=True)
class Form:
    """Form data and behavior."""
    technique: int
    affinity: int
    power: int
    difficulty: int
    breathing: str
    circulation: str
    concentration: str
    coherence: int
    efficiency: int
    strain: int
    recorded: int

    def snapshot(self):
        """Snapshot."""
        return json.dumps(asdict(self), sort_keys=True, separators=(',', ':'))


@dataclass(frozen=True)
class Access:
    """Access data and behavior."""
    form: Form
    learned: int
    mastery: int
    source: int | None


@dataclass(frozen=True)
class Proposal:
    """Proposal data and behavior."""
    mode: str
    parts: tuple
    purpose: str
    cost: int
    strain: int
    years: int
    reliability: int
    benefit: int

    @property
    def signature(self):
        """Signature."""
        contents = [self.mode, self.purpose, *(part.form.snapshot() for part in self.parts)]
        return sha256(json.dumps(contents).encode()).hexdigest()


def library(db, person, limit=6):
    """Library.

    Parameters: db, person, limit.
    """
    rows = db.execute("""SELECT
        t.id,
        t.affinity,
        t.power,
        t.difficulty,
        f.breathing,
        f.circulation,
        f.concentration,
        f.coherence,
        f.efficiency,
        f.strain,
        f.recorded,
        k.learned,
        k.mastery,
        k.source,
        p.root,
        p.physique
    FROM knowledge k JOIN people p ON p.id=k.person
        JOIN techniques t ON t.id=k.technique JOIN technique_forms f ON f.technique=t.id
        WHERE k.person=? AND k.mastery>=35 AND t.lost_year IS NULL
        ORDER BY k.mastery DESC,t.id LIMIT ?
    """, (person, limit))
    for row in rows:
        form = Form(*row[:11])
        if not compatible(row[14], row[15], form.affinity):
            continue
        if row[12] < form.difficulty // 2 + 15:
            continue
        yield Access(form, *row[11:14])


def linked(first, second):
    """Linked.

    Parameters: first, second.
    """
    outlet = technique_forms.PARTS[first.circulation]
    inlet = technique_forms.PARTS[second.breathing]
    return bool(set(outlet.affinity).intersection(inlet.affinity))


def compile_design(parts, mode, control, realm, strain):
    """Compile design.

    Parameters: parts, mode, control, realm, strain.
    """
    if mode not in ('sequence', 'parallel') or not 2 <= len(parts) <= 4:
        return None
    forms = [item.form for item in parts]
    if len({f.technique for f in forms}) != len(forms):
        return None
    if min(item.mastery for item in parts) < 35 or len(parts) > realm + 1:
        return None
    if mode == 'parallel':
        if control < 55 or len({f.circulation for f in forms}) != len(forms):
            return None
        if len({f.breathing for f in forms}) > 2:
            return None
        links = list(combinations(forms, 2))
    else:
        links = list(zip(forms, forms[1:]))
    if not all(linked(a, b) for a, b in links):
        return None
    unique_focus = len({f.concentration for f in forms})
    cost = sum(2 + (100 - f.efficiency) // 18 for f in forms)
    load = max(f.strain for f in forms) // 6 + 2 * len(forms)
    if mode == 'parallel':
        load += 4 * (len(forms) - 1)
        cost += 2
    if strain + load > 80 or cost > 35:
        return None
    if any(f.affinity == 3 for f in forms) and unique_focus > 1:
        purpose = 'restore channels'
    elif mode == 'sequence' and unique_focus == 1:
        purpose = 'settle strain'
    else:
        purpose = 'refine control'
    coherence = min(f.coherence for f in forms)
    mastery = min(part.mastery for part in parts)
    reliability = max(8, min(96, 30 + mastery // 3 + control // 4 + coherence // 4 - load))
    benefit = min(18, 3 + coherence // 18 + mastery // 20 + unique_focus)
    return Proposal(mode, tuple(parts), purpose, cost, load,
                    1 if mode == 'parallel' else len(forms), reliability, benefit)


def proposals(known, control, realm, strain):
    """Proposals.

    Parameters: known, control, realm, strain.
    """
    for count in range(2, min(4, realm + 1, len(known)) + 1):
        for group in combinations(known, count):
            for ordered, mode in ((group, 'sequence'), (group[::-1], 'sequence'), (group, 'parallel')):
                proposal = compile_design(ordered, mode, control, realm, strain)
                if proposal:
                    yield proposal


def rank(proposal, injury, strain, control, ambition, familiar):
    """Rank.

    Parameters: proposal, injury, strain, control, ambition, familiar.
    """
    if proposal.purpose == 'restore channels':
        useful = min(injury, proposal.benefit)
    elif proposal.purpose == 'settle strain':
        useful = min(strain, proposal.benefit * 2)
    else:
        useful = min(100 - control, proposal.benefit // 3)
    continuity = 45 if proposal.signature in familiar else 0
    return (useful * 3 + proposal.reliability + continuity + ambition // 10 -
            proposal.cost - proposal.strain - proposal.years * 3)


def begin_trial(db, year, person, home, proposal):
    """Begin trial.

    Parameters: db, year, person, home, proposal.
    """
    work = tasks.start(
        db, actor=person, site=home, slot='inner practice', activity='combine arts',
        now=scheduler.year_tick(year), duration=proposal.years * scheduler.DAYS_PER_YEAR,
        context={'signature': proposal.signature, 'benefit': proposal.benefit},
        qi=proposal.cost, capacity=6, motive=f'{proposal.mode} to {proposal.purpose}',
    )
    if work is None:
        return
    db.execute("""
        INSERT INTO composite_trials(work,researcher,signature,mode,purpose,cost,strain,reliability)
        VALUES(?,?,?,?,?,?,?,?)
    """, (work, person, proposal.signature, proposal.mode, proposal.purpose,
          proposal.cost, proposal.strain, proposal.reliability))
    db.executemany("""
        INSERT INTO trial_components VALUES(?,?,?,?,?,?,?)
    """, ((work, i, part.form.technique, part.learned, part.mastery,
           part.source, part.form.snapshot()) for i, part in enumerate(proposal.parts, 1)))


def components(db, work):
    """Components.

    Parameters: db, work.
    """
    return [Form(**json.loads(snapshot)) for snapshot, in db.execute("""
        SELECT snapshot FROM trial_components WHERE work=? ORDER BY ordinal
    """, (work,))]


def still_known(db, person, forms):
    """Still known.

    Parameters: db, person, forms.
    """
    for form in forms:
        row = db.execute("""SELECT
            p.root,
            p.physique,
            k.mastery
        FROM knowledge k JOIN people p ON p.id=k.person
            JOIN techniques t ON t.id=k.technique
            WHERE k.person=? AND k.technique=? AND t.lost_year IS NULL
        """, (person, form.technique)).fetchone()
        if not row or row[2] < max(35, form.difficulty // 2 + 15) or not compatible(*row[:2], form.affinity):
            return False
    return len(forms) >= 2


def effect(db, person, purpose, benefit):
    """Effect.

    Parameters: db, person, purpose, benefit.
    """
    if purpose == 'restore channels':
        row = db.execute("""SELECT
            channel,
            injury
        FROM qi_channels WHERE person=? AND injury>0
            ORDER BY injury DESC,channel LIMIT 1
        """, (person,)).fetchone()
        if not row:
            return 0
        gain = min(row[1], benefit)
        db.execute("""
            UPDATE qi_channels SET injury=injury-? WHERE person=? AND channel=?
        """, (gain, person, row[0]))
        return gain
    if purpose == 'settle strain':
        strain = db.execute('SELECT strain FROM cultivation_foundations WHERE person=?',
                            (person,)).fetchone()[0]
        gain = min(strain, 2 * benefit)
        db.execute('UPDATE cultivation_foundations SET strain=strain-? WHERE person=?',
                   (gain, person))
        return gain
    control = db.execute('SELECT control FROM foundation_structures WHERE person=?',
                         (person,)).fetchone()[0]
    gain = min(100 - control, benefit // 3)
    db.execute('UPDATE foundation_structures SET control=control+? WHERE person=?', (gain, person))
    return gain


def resolve(db, order):
    """Resolve.

    Parameters: db, order.
    """
    person = order.actor
    year = order.due // scheduler.DAYS_PER_YEAR
    row = db.execute("""SELECT
        t.signature,
        t.purpose,
        t.strain,
        t.reliability,
        c.strain
    FROM composite_trials t JOIN cultivation_foundations c ON c.person=t.researcher
        WHERE t.work=? AND t.researcher=? AND t.resolved IS NULL
    """, (order.id, person)).fetchone()
    if not row or row[0] != order.context['signature']:
        raise ValueError('Mismatched composite trial')
    signature, purpose, load, chance, current = row
    if not still_known(db, person, components(db, order.id)) or current + load > 90:
        return tasks.Outcome('lost access or insufficient strain margin', 'interrupted', 25)
    if db.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='discovered_principles'"
    ).fetchone():
        principles = db.execute(
            'SELECT count(*) FROM discovered_principles WHERE site=? AND confidence>=50',
            (order.site,),
        ).fetchone()[0]
        if principles:
            chance = min(95, chance + min(8, principles * 2))
    seed = int(db.execute("SELECT value FROM meta WHERE key='seed'").fetchone()[0])
    roll = rng_for(seed, 'composite', person, order.started, signature).randrange(100)
    success = roll < chance
    db.execute("""
        UPDATE cultivation_foundations SET strain=min(100,strain+?) WHERE person=?
    """, (load // 3 if success else load, person))
    gain = effect(db, person, purpose, order.context['benefit']) if success else 0
    db.execute("""
        UPDATE composite_trials SET roll=?,effect=?,resolved=? WHERE work=?
    """, (roll, gain, year, order.id))
    if not success:
        return tasks.Outcome(f'flow disrupted at roll {roll}/{chance}, strain +{load}', 'failed')
    if gain:
        db.execute("""
            INSERT INTO composite_research VALUES(?,?,?,1,?,NULL)
            ON CONFLICT(researcher,signature) DO UPDATE SET
                successes=successes+1,last_success=excluded.last_success
        """, (person, signature, order.id, year))
    return tasks.Outcome(f'{purpose} by {gain}, roll {roll}/{chance}')


def codify(db, order):
    """Codify.

    Parameters: db, order.
    """
    person = order.actor
    year = order.due // scheduler.DAYS_PER_YEAR
    signature = order.context['signature']
    row = db.execute("""SELECT
        r.prototype,
        t.mode,
        t.purpose
    FROM composite_research r
        JOIN composite_trials t ON t.work=r.prototype
        WHERE r.researcher=? AND r.signature=? AND r.successes>=2 AND r.codified IS NULL
    """, (person, signature)).fetchone()
    if not row:
        return tasks.Outcome('no reproducible unpublished design', 'interrupted', 0)
    prototype, mode, purpose = row
    forms = components(db, prototype)
    if not still_known(db, person, forms):
        return tasks.Outcome('lost constituent knowledge', 'interrupted', 25)
    affinities = {f.affinity for f in forms if f.affinity}
    affinity = forms[0].affinity if len(affinities) > 1 else next(iter(affinities), 0)
    power = min(55, sum(f.power for f in forms) // len(forms) + len(forms))
    difficulty = min(68, max(f.difficulty for f in forms) + 3 * len(forms))
    name = {'restore channels': 'Returning Stream', 'settle strain': 'Quiet Pavilion',
            'refine control': 'Measured Breath'}[purpose]
    name += ' Weave' if mode == 'parallel' else ' Cycle'
    technique = db.execute("""
        INSERT INTO techniques(name,founder,parent,year,affinity,power,difficulty)
        VALUES(?,?,?,?,?,?,?)
    """, (name, person, forms[0].technique, year, affinity, power, difficulty)).lastrowid
    parts = (forms[0].breathing, forms[1].circulation, forms[-1].concentration)
    scores = technique_forms.scores([technique_forms.PARTS[n] for n in parts],
                                    affinity, power, difficulty)
    db.execute('INSERT INTO technique_forms VALUES(?,?,?,?,?,?,?,?)',
               (technique, *parts, *scores, year))
    db.executemany('INSERT INTO composite_lineage VALUES(?,?,?,?)',
                   ((technique, i, f.technique, f.snapshot()) for i, f in enumerate(forms, 1)))
    db.execute("""
        UPDATE composite_research SET codified=? WHERE researcher=? AND signature=?
    """, (technique, person, signature))
    learn(db, year, person, technique, mastery=42,
          source_type='composite trial', source_id=prototype)
    record(db, year, 'technique_invented', person,
           f'Codified {name} #{technique} from {len(forms)} methods after repeated practice')
    return tasks.Outcome(f'codified technique #{technique}')


def plan(world, year):
    """Plan.

    Parameters: world, year.
    """
    db = world.db
    people = db.execute("""
        SELECT p.id,p.home,p.realm,p.ambition,f.control,c.strain,
            (SELECT max(injury) FROM qi_channels WHERE person=p.id),
            (SELECT sum(reserve) FROM qi_channels WHERE person=p.id AND injury<15)
        FROM people p JOIN foundation_structures f ON f.person=p.id
        JOIN cultivation_foundations c ON c.person=p.id
        WHERE p.death IS NULL AND p.comprehension>=45 AND f.phase='established'
            AND c.prepared IS NULL AND c.strain<=65 AND (p.id+?)%3=0
            AND EXISTS(SELECT 1 FROM qi_channels WHERE person=p.id AND reserve>0)
            AND NOT EXISTS(SELECT 1 FROM work_orders WHERE actor=p.id AND status='active')
            AND NOT EXISTS(SELECT 1 FROM cultivation_regimens WHERE person=p.id AND ended IS NULL)
        ORDER BY (p.id*347+?*7919)%65537,p.id
    """, (year, year)).fetchall()
    for person, home, realm, ambition, control, strain, injury, stock in people:
        if not stock:
            continue
        known = list(library(db, person))
        if len(known) < 2:
            continue
        research = db.execute("""SELECT
            signature,
            successes,
            codified,
            prototype
        FROM composite_research
            WHERE researcher=? ORDER BY successes DESC,last_success DESC,signature
        """, (person,)).fetchall()
        finished = {r[0] for r in research if r[2] is not None}
        familiar = {r[0] for r in research if r[2] is None}
        ready = next((sig for sig, n, written, work in research
                      if n >= 2 and not written and still_known(db, person, components(db, work))), None)
        if ready and stock >= 4:
            tasks.start(db, actor=person, site=home, slot='inner practice', activity='codify art',
                        now=scheduler.year_tick(year), duration=2 * scheduler.DAYS_PER_YEAR,
                        context={'signature': ready}, qi=4, capacity=6,
                        motive='preserve a reproducible composite as an independent method')
            continue
        options = (p for p in proposals(known, control, realm, strain)
                   if p.cost <= stock and p.signature not in finished)
        best = max(options, key=lambda p: rank(p, injury, strain, control, ambition, familiar),
                   default=None)
        if best:
            begin_trial(db, year, person, home, best)


def inspect(db, person, page=1):
    """Inspect.

    Parameters: db, person, page.
    """
    if not 1 <= page <= 1000000:
        raise ValueError('Invalid page')
    rows = db.execute("""SELECT
        t.work,
        t.mode,
        t.purpose,
        t.cost,
        t.strain,
        t.reliability,
        t.roll,
        t.effect,
        w.status,
        r.successes,
        r.codified
    FROM composite_trials t JOIN work_orders w ON w.id=t.work
        LEFT JOIN composite_research r ON r.researcher=t.researcher AND r.signature=t.signature
        WHERE t.researcher=? ORDER BY t.work DESC LIMIT 12 OFFSET ?
    """, (person, (page - 1) * 12)).fetchall()
    if not rows:
        print('No composite trials on this page.')
    for work, mode, purpose, cost, load, chance, roll, gain, state, count, art in rows:
        print(f'Work #{work} | {mode} | {purpose} | {state} | qi {cost}, strain budget {load}')
        if roll is not None:
            print(f'  Roll {roll}/{chance} | effect {gain} | demonstrated {count or 0} times')
        if art:
            print(f'  Codified as technique #{art}')
        for i, method, learned, mastery, source in db.execute("""SELECT
            ordinal,
            technique,
            learned,
            mastery,
            source
        FROM trial_components
            WHERE work=? ORDER BY ordinal
        """, (work,)):
            print(f'  {i}. #{method} learned {learned}, mastery {mastery}' +
                  (f' from #{source}' if source else ''))
