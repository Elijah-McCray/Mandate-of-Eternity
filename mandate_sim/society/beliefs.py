"""Distinguish witnessed events, delivered reports and individual assessments."""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.world.civilization import record


SCHEMA = """
CREATE TABLE testimony(
    id INTEGER PRIMARY KEY,
    topic TEXT NOT NULL,
    subject INTEGER NOT NULL REFERENCES people(id),
    event INTEGER NOT NULL REFERENCES events(id),
    speaker INTEGER NOT NULL REFERENCES people(id),
    prior INTEGER REFERENCES testimony(id),
    year INTEGER NOT NULL,
    claim INTEGER NOT NULL CHECK(claim BETWEEN -100 AND 100),
    confidence INTEGER NOT NULL CHECK(confidence BETWEEN 1 AND 100),
    depth INTEGER NOT NULL CHECK(depth BETWEEN 0 AND 4),
    UNIQUE(speaker,event,topic)
);
CREATE TABLE personal_evidence(
    id INTEGER PRIMARY KEY,
    observer INTEGER NOT NULL REFERENCES people(id),
    topic TEXT NOT NULL,
    subject INTEGER NOT NULL REFERENCES people(id),
    event INTEGER NOT NULL REFERENCES events(id),
    statement INTEGER REFERENCES testimony(id),
    notice INTEGER REFERENCES news_notices(id),
    learned INTEGER NOT NULL,
    channel TEXT NOT NULL,
    claim INTEGER NOT NULL CHECK(claim BETWEEN -100 AND 100),
    confidence INTEGER NOT NULL CHECK(confidence BETWEEN 1 AND 100),
    UNIQUE(observer,event,topic)
);
CREATE INDEX evidence_by_subject ON personal_evidence(observer,subject,topic,learned DESC);
CREATE INDEX evidence_by_date ON personal_evidence(learned,observer);
CREATE TABLE personal_judgments(
    observer INTEGER NOT NULL REFERENCES people(id),
    subject INTEGER NOT NULL REFERENCES people(id),
    topic TEXT NOT NULL,
    estimate INTEGER NOT NULL CHECK(estimate BETWEEN -100 AND 100),
    certainty INTEGER NOT NULL CHECK(certainty BETWEEN 0 AND 100),
    updated INTEGER NOT NULL,
    evidence INTEGER NOT NULL REFERENCES personal_evidence(id),
    PRIMARY KEY(observer,subject,topic)
);
CREATE INDEX judgments_by_observer ON personal_judgments(observer,topic,updated);
CREATE TABLE social_forecasts(
    actor INTEGER NOT NULL REFERENCES people(id),
    target INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    expected INTEGER NOT NULL,
    actual INTEGER NOT NULL,
    reason TEXT NOT NULL,
    PRIMARY KEY(actor,target,year)
);
CREATE TABLE personal_calibration(
    person INTEGER PRIMARY KEY REFERENCES people(id),
    encounters INTEGER NOT NULL,
    accumulated_error INTEGER NOT NULL,
    bias INTEGER NOT NULL
);
"""


def observe(db, year, observer, subject, topic, event, claim, confidence,
            channel, statement=None, notice=None):
    """Observe.

    Parameters: db, year, observer, subject, topic, event, claim, confidence, channel, statement, notice.
    """
    if observer == subject or confidence < 1:
        return False
    inserted = db.execute("""
        INSERT OR IGNORE INTO personal_evidence(observer,topic,subject,event,statement,
            notice,learned,channel,claim,confidence) VALUES(?,?,?,?,?,?,?,?,?,?)
    """, (observer, topic, subject, event, statement, notice, year, channel, claim, confidence))
    if not inserted.rowcount:
        return False
    prior = db.execute("""SELECT
        estimate,
        certainty,
        updated
    FROM personal_judgments
        WHERE observer=? AND subject=? AND topic=?
    """, (observer, subject, topic)).fetchone()
    old, weight, changed = prior or (0, 0, year)
    weight = max(0, weight - max(0, year - changed) * 2)
    if channel == 'direct':
        weight //= 2
    estimate = round((old * weight + claim * confidence) / (weight + confidence))
    conflict = abs(old - claim) // 5 if weight else 0
    certainty = max(1, min(100, max(weight, confidence) + min(weight, confidence) // 4 - conflict))
    db.execute("""
        INSERT INTO personal_judgments VALUES(?,?,?,?,?,?,?)
        ON CONFLICT(observer,subject,topic) DO UPDATE SET
            estimate=excluded.estimate,certainty=excluded.certainty,
            updated=excluded.updated,evidence=excluded.evidence
    """, (observer, subject, topic, estimate, certainty, year, inserted.lastrowid))
    return True


def direct(db, year, actor, target, event, action):
    """Direct.

    Parameters: db, year, actor, target, event, action.
    """
    claims = {'make_agreement': 30, 'betray': -85, 'reconcile': 50}
    if action not in claims or not event:
        return
    observe(db, year, target, actor, 'reliability', event, claims[action], 100, 'direct')
    if action == 'make_agreement':
        observe(db, year, actor, target, 'reliability', event, 30, 100, 'direct')


def reputation(db, observer, subject, year):
    """Reputation.

    Parameters: db, observer, subject, year.
    """
    row = db.execute("""SELECT
        estimate,
        certainty,
        updated,
        evidence
    FROM personal_judgments
        WHERE observer=? AND subject=? AND topic='reliability'
    """, (observer, subject)).fetchone()
    if not row:
        return 0, None
    estimate, certainty, learned, evidence = row
    weight = max(0, certainty - 2 * (year - learned))
    return round(estimate * weight / 600), evidence if weight else None


def adjust(db, scores, factors, observer, subject, year):
    """Adjust.

    Parameters: db, scores, factors, observer, subject, year.
    """
    delta, source = reputation(db, observer, subject, year)
    if source:
        factors['reliability_evidence'] = source
        factors['reliability_adjustment'] = delta
        for action in ('cooperate', 'make_agreement'):
            if scores[action] > -1000:
                scores[action] += delta
        scores['avoid'] -= delta // 2
    row = db.execute("""SELECT
        encounters,
        accumulated_error,
        bias
    FROM personal_calibration WHERE person=?
    """, (observer,)).fetchone()
    if row and row[0] >= 3:
        count, error, bias = row
        correction = max(-6, min(6, round(bias / count / 6)))
        factors['agreement_calibration'] = correction
        factors['mean_prediction_error'] = error // count
        if scores['make_agreement'] > -1000:
            scores['make_agreement'] += correction


def forecast(db, actor, target, year, trust, response, factors):
    """Forecast.

    Parameters: db, actor, target, year, trust, response, factors.
    """
    from mandate_sim.society import theory_mind
    prediction = theory_mind.predict(db, actor, target, year, trust)
    expected, _, evidence, _ = prediction
    actual = 100 if response else 0
    reason = f'trust {trust}' + (f', evidence #{evidence}' if evidence else '')
    if not db.execute('INSERT OR IGNORE INTO social_forecasts VALUES(?,?,?,?,?,?)',
                      (actor, target, year, expected, actual, reason)).rowcount:
        return
    theory_mind.record(db, actor, target, year, prediction, response)
    factors['expected_acceptance'] = expected
    db.execute("""
        INSERT INTO personal_calibration VALUES(?,1,?,?)
        ON CONFLICT(person) DO UPDATE SET encounters=encounters+1,
            accumulated_error=accumulated_error+excluded.accumulated_error,
            bias=bias+excluded.bias
    """, (actor, abs(actual - expected), actual - expected))


def publish_deaths(db, year):
    """Publish deaths.

    Parameters: db, year.
    """
    from mandate_sim.society.news import add_notice
    rows = db.execute("""SELECT
        e.id,
        p.id,
        p.name,
        p.home
    FROM events e JOIN people p ON p.id=e.person
        WHERE e.year=? AND e.kind='death' AND p.death=? AND p.home IS NOT NULL
            AND EXISTS(SELECT 1 FROM relationships r JOIN people a ON a.id=r.actor
                WHERE r.target=p.id AND r.affection>=65 AND a.death IS NULL AND a.home<>p.home)
        ORDER BY e.id
    """, (year, year)).fetchall()
    for event, person, name, site in rows:
        add_notice(db, year, site, 'obituary', f'Death of {name} (#{person})',
                   event=event, lifetime=9)


def delivered(db, year):
    """Delivered.

    Parameters: db, year.
    """
    from mandate_sim.cultivation.inner_life import trigger
    rows = db.execute("""SELECT
        t.notice,
        n.event,
        e.person,
        r.actor,
        t.confidence,
        p.realm,
        t.received
    FROM town_news t JOIN news_notices n ON n.id=t.notice
        JOIN events e ON e.id=n.event JOIN relationships r ON r.target=e.person
        JOIN people p ON p.id=r.actor
        WHERE n.subject='obituary' AND n.origin<>t.settlement AND t.settlement=p.home
            AND n.expires>=? AND t.received<=? AND p.death IS NULL AND r.affection>=65
            AND NOT EXISTS(SELECT 1 FROM away_residents WHERE person=p.id)
            AND NOT EXISTS(SELECT 1 FROM secluded_studies WHERE person=p.id AND ended IS NULL)
            AND NOT EXISTS(SELECT 1 FROM personal_evidence x
                WHERE x.event=e.id AND x.observer=p.id AND x.topic='death')
        ORDER BY t.received,t.notice,r.actor
    """, (year, year)).fetchall()
    for notice, event, lost, person, confidence, realm, arrived in rows:
        hear_report(db, year, notice, event, lost, person, confidence, realm, arrived)
    asc_rows = db.execute("""SELECT
        t.notice,
        n.event,
        e.person,
        r.actor,
        t.confidence,
        t.received
    FROM town_news t JOIN news_notices n ON n.id=t.notice
        JOIN events e ON e.id=n.event JOIN relationships r ON r.target=e.person
        JOIN people p ON p.id=r.actor
        WHERE n.subject='ascension' AND n.origin<>t.settlement AND t.settlement=p.home
            AND n.expires>=? AND t.received<=? AND p.death IS NULL AND r.affection>=50
            AND NOT EXISTS(SELECT 1 FROM away_residents WHERE person=p.id)
            AND NOT EXISTS(SELECT 1 FROM secluded_studies WHERE person=p.id AND ended IS NULL)
            AND NOT EXISTS(SELECT 1 FROM personal_evidence x
                WHERE x.event=e.id AND x.observer=p.id AND x.topic='ascension')
        ORDER BY t.received,t.notice,r.actor
    """, (year, year)).fetchall()
    for notice, event, departed, person, confidence, arrived in asc_rows:
        conf = max(1, confidence - (year - arrived) * 3)
        observe(db, year, person, departed, 'ascension', event, 100, conf, 'courier', notice=notice)


def hear_report(db, year, notice, event, lost, person, confidence, realm, arrived):
    """Hear report.

    Parameters: db, year, notice, event, lost, person, confidence, realm, arrived.
    """
    from mandate_sim.cultivation.inner_life import trigger

    confidence = max(1, confidence - (year - arrived) * 3)
    if observe(db, year, person, lost, 'death', event, 100, confidence, 'courier', notice=notice):
        record(db, year, 'death_report_received', person,
               f'Notice #{notice} reports the death of #{lost}, confidence {confidence}')
        if realm and confidence >= 55 and not db.execute("""
            SELECT 1 FROM heart_changes c JOIN heart_trials h ON h.id=c.episode
            WHERE h.person=? AND c.event=?
        """, (person, event)).fetchone():
            trigger(db, year, person, 'grief', 10 + confidence // 8,
                    f'distant loss reported in notice #{notice}', event, lost)
        return True
    return False


def share(world, year):
    """Share.

    Parameters: world, year.
    """
    from mandate_sim.society.society import rng_for
    db = world.db
    seed = int(world.meta('seed'))
    rows = db.execute("""
        SELECT x.observer,x.subject,x.event,x.claim,x.confidence,x.statement,
            coalesce(t.depth,0),p.loyalty,p.comprehension
        FROM personal_evidence x JOIN people p ON p.id=x.observer
        LEFT JOIN testimony t ON t.id=x.statement
        WHERE x.learned=?-1 AND x.topic='reliability' AND x.confidence>=40
            AND p.death IS NULL AND coalesce(t.depth,0)<4
            AND NOT EXISTS(SELECT 1 FROM away_residents WHERE person=p.id)
            AND NOT EXISTS(SELECT 1 FROM secluded_studies WHERE person=p.id AND ended IS NULL)
        ORDER BY x.observer,x.confidence DESC,x.id
    """, (year,)).fetchall()
    spoken = set()
    for speaker, subject, event, claim, confidence, prior, depth, loyalty, mind in rows:
        if speaker in spoken:
            continue
        listener = db.execute("""SELECT
            r.target,
            b.trust,
            b.resentment
        FROM relationships r
            JOIN relationships b ON b.actor=r.target AND b.target=r.actor
            JOIN people a ON a.id=r.actor JOIN people p ON p.id=r.target
            WHERE r.actor=? AND r.target<>? AND p.death IS NULL AND p.home=a.home
                AND r.trust>=45 AND b.trust>=30
                AND NOT EXISTS(SELECT 1 FROM personal_evidence x
                    WHERE x.observer=r.target AND x.event=? AND x.topic='reliability')
                AND NOT EXISTS(SELECT 1 FROM away_residents WHERE person=p.id)
                AND NOT EXISTS(SELECT 1 FROM secluded_studies WHERE person=p.id AND ended IS NULL)
            ORDER BY r.affection+r.trust DESC,r.target LIMIT 1
        """, (speaker, subject, event)).fetchone()
        if not listener:
            continue
        recipient, trust, resentment = listener
        rng = rng_for(seed, 'retell', speaker, event, recipient, year)
        noise = 4 + (100 - mind) // 6 + depth * 3
        distortion = rng.randint(-noise, noise)
        if loyalty < 30 and rng.randrange(100) < 20:
            distortion += -25 if claim < 0 else 15
        reported = min(100, max(-100, claim + distortion))
        certainty = max(1, min(confidence - 1, confidence *
                        (70 + trust // 3) // 100 - resentment // 4 - 3))
        statement = db.execute("""
            INSERT INTO testimony(topic,subject,event,speaker,prior,year,claim,confidence,depth)
            VALUES('reliability',?,?,?,?,?,?,?,?)
        """, (subject, event, speaker, prior, year, reported, certainty, depth + 1)).lastrowid
        observe(db, year, recipient, subject, 'reliability', event, reported, certainty,
                'conversation', statement=statement)
        spoken.add(speaker)


def inspect(db, person, page):
    """Inspect.

    Parameters: db, person, page.
    """
    row = db.execute('SELECT encounters,accumulated_error,bias FROM personal_calibration WHERE person=?',
                     (person,)).fetchone()
    if row:
        print(
            f'Agreement forecasts {row[0]} | mean error {row[1]/row[0]:.1f} | bias {row[2]/row[0]:.1f}')
    for identity, topic, subject, year, channel, claim, confidence, event, statement, notice in page_rows(db, """
        SELECT id,topic,subject,learned,channel,claim,confidence,event,statement,notice
        FROM personal_evidence WHERE observer=? ORDER BY learned DESC,id DESC
    """, (person,), page):
        print(f'#{identity} {year} {topic} about #{subject} | {channel} | claim {claim}, confidence {confidence}')
        print(f'  Observer provenance: event #{event}' + (f', notice #{notice}' if notice else ''))
        for _ in range(4):
            if not statement:
                break
            speaker, value, confidence, statement = db.execute("""SELECT
                speaker,
                claim,
                confidence,
                prior
            FROM testimony WHERE id=?
            """, (statement,)).fetchone()
            print(f'  #{speaker} reported {value} with confidence {confidence}')
