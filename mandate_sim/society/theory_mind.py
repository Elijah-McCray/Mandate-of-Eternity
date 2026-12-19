"""Subjective predictions from the observer's own evidence and past errors."""

SCHEMA = """
CREATE TABLE perspective_predictions(
    actor INTEGER NOT NULL REFERENCES people(id), target INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL, action TEXT NOT NULL CHECK(action='agreement'),
    probability INTEGER NOT NULL CHECK(probability BETWEEN 5 AND 95),
    confidence INTEGER NOT NULL CHECK(confidence BETWEEN 0 AND 100),
    evidence INTEGER REFERENCES personal_evidence(id), prior_error INTEGER NOT NULL,
    observed INTEGER NOT NULL CHECK(observed IN (0,100)),
    PRIMARY KEY(actor,target,year,action), CHECK(actor<>target)
);
CREATE INDEX perspective_history ON perspective_predictions(actor,target,year DESC);
"""


def predict(db, actor, target, year, trust):
    """Predict.

    Parameters: db, actor, target, year, trust.
    """
    row = db.execute("""SELECT
        estimate,
        certainty,
        updated,
        evidence
    FROM personal_judgments
        WHERE observer=? AND subject=? AND topic='reliability'""", (actor, target)).fetchone()
    estimate, certainty, updated, evidence = row if row else (0, 0, year, None)
    confidence = max(0, certainty - max(0, year - updated) * 2)
    prior = db.execute("""SELECT coalesce(sum(observed-probability),0),count(*) FROM perspective_predictions
        WHERE actor=? AND target=? AND action='agreement' AND year<? AND year>=?""",
                       (actor, target, year, year - 8)).fetchone()
    bias = round(prior[0] / (prior[1] + 3))
    correction = max(-8, min(8, bias))
    probability = max(5, min(95, round(trust + estimate * confidence / 600) + correction))
    return probability, confidence, evidence, correction


def record(db, actor, target, year, prediction, accepted):
    """Record.

    Parameters: db, actor, target, year, prediction, accepted.
    """
    probability, confidence, evidence, correction = prediction
    db.execute("""INSERT OR IGNORE INTO perspective_predictions
        VALUES(?,?,?,'agreement',?,?,?,?,?)""",
               (actor, target, year, probability, confidence, evidence, correction, 100 if accepted else 0))


def adjust(db, scores, factors, actor, target, year):
    """Adjust.

    Parameters: db, scores, factors, actor, target, year.
    """
    probability, confidence, evidence, correction = predict(db, actor, target, year, 50)
    if not confidence and not correction:
        return
    influence = max(-4, min(4, round((probability - 50) * max(25, confidence) / 1000)))
    factors['perspective_probability'] = probability
    factors['perspective_confidence'] = confidence
    factors['perspective_evidence'] = evidence
    if scores['make_agreement'] > -1000:
        scores['make_agreement'] += influence


def inspect(db, actor, page=1):
    """Inspect.

    Parameters: db, actor, page.
    """
    if not 1 <= page <= 1000000:
        raise ValueError('Invalid page')
    for target, year, probability, confidence, evidence, observed in db.execute("""SELECT
        target,
        year,
        probability,
        confidence,
        evidence,
        observed
    FROM perspective_predictions WHERE actor=?
        ORDER BY year DESC,target LIMIT 15 OFFSET ?""", (actor, (page - 1) * 15)):
        print(f'{year} | target #{target} | agreement estimate {probability}% | confidence {confidence}'
              f' | evidence {evidence or "-"} | observed {observed}%')
