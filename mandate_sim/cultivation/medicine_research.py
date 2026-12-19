"""Spiritual medicine condition research, clinical protocols and efficacy trials.

Implements Section 101 of the Mandate of Eternity specification:
- Cataloged spiritual/mortal conditions with standardized treatment protocols
- Clinical trial logs measuring efficacy and adverse-effect rates
- Protocol revisions driven by accumulated trial evidence
- Paginated observer inspection for protocols and clinical trials
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules
from mandate_sim.world.civilization import record


SCHEMA = """
CREATE TABLE clinical_protocols(
    id INTEGER PRIMARY KEY,
    condition_name TEXT NOT NULL,
    revision INTEGER NOT NULL DEFAULT 1 CHECK(revision>=1),
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    author INTEGER NOT NULL REFERENCES people(id),
    published_year INTEGER NOT NULL,
    efficacy_rating INTEGER NOT NULL CHECK(efficacy_rating BETWEEN 10 AND 100),
    adverse_rate INTEGER NOT NULL CHECK(adverse_rate BETWEEN 0 AND 50),
    trials_count INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL CHECK(status IN ('active','superseded')),
    UNIQUE(condition_name,revision,settlement)
);
CREATE INDEX clinical_proto_by_site ON clinical_protocols(settlement,status,id DESC);
CREATE TABLE clinical_trial_logs(
    id INTEGER PRIMARY KEY,
    protocol INTEGER NOT NULL REFERENCES clinical_protocols(id),
    year INTEGER NOT NULL,
    healer INTEGER NOT NULL REFERENCES people(id),
    sample_size INTEGER NOT NULL CHECK(sample_size>=1),
    recovered INTEGER NOT NULL CHECK(recovered>=0 AND recovered<=sample_size),
    adverse INTEGER NOT NULL CHECK(adverse>=0 AND adverse<=sample_size),
    conclusion TEXT NOT NULL CHECK(conclusion IN ('promising','inconclusive','revise'))
);
CREATE INDEX clinical_trials_by_proto ON clinical_trial_logs(protocol,year DESC,id DESC);
"""

CONDITIONS = (
    'meridian_chill',
    'qi_congestion',
    'fever_damp',
    'sleep_drift',
    'pulse_tremor',
    'ash_cough',
)


def develop_protocols(db, year, seed):
    """Run annual clinical protocol authoring, trials, and evidence-based revisions."""
    sites = db.execute(
        '''SELECT id FROM settlements WHERE population>=90
           ORDER BY population DESC,id LIMIT 8'''
    ).fetchall()
    updated = 0
    for (site,) in sites:
        rng = rng_for(seed, 'clin-proto', site, year)
        if rng.randrange(100) >= 26:
            continue
        healer = db.execute(
            '''SELECT
                p.id,
                p.comprehension
            FROM people p JOIN professions f ON f.person=p.id
               WHERE p.home=? AND p.death IS NULL AND f.profession='healer'
               ORDER BY p.comprehension DESC,p.id LIMIT 1''',
            (site,),
        ).fetchone()
        if not healer:
            continue
        hid, comp = healer
        existing = db.execute(
            '''SELECT
                id,
                condition_name,
                revision,
                efficacy_rating,
                adverse_rate,
                trials_count
            FROM clinical_protocols WHERE settlement=? AND status='active'
               ORDER BY id DESC LIMIT 1''',
            (site,),
        ).fetchone()
        if not existing:
            cname = CONDITIONS[rng.randrange(len(CONDITIONS))]
            eff = max(25, min(75, 35 + comp // 4 + rng.randrange(-5, 10)))
            adv = max(4, min(30, 18 - comp // 12))
            pid = db.execute(
                '''INSERT INTO clinical_protocols
                (condition_name,revision,settlement,author,published_year,efficacy_rating,adverse_rate,trials_count,status)
                VALUES(?,1,?,?,?,?,?,0,'active')''',
                (cname, site, hid, year, eff, adv),
            ).lastrowid
            record(db, year, 'clinical_protocol_published', hid,
                   f'Published protocol #{pid} for {cname} at settlement #{site}')
            updated += 1
            continue
        pid, cname, rev, eff, adv, t_cnt = existing
        sample = 3 + rng.randrange(5)
        rec = sum(1 for _ in range(sample) if rng.randrange(100) < eff)
        bad = sum(1 for _ in range(sample) if rng.randrange(100) < adv)
        if rec * 100 >= sample * 65 and bad == 0:
            conclusion = 'promising'
        elif bad * 100 >= sample * 30:
            conclusion = 'revise'
        else:
            conclusion = 'inconclusive'
        db.execute(
            '''INSERT INTO clinical_trial_logs
               (protocol,year,healer,sample_size,recovered,adverse,conclusion)
               VALUES(?,?,?,?,?,?,?)''',
            (pid, year, hid, sample, rec, bad, conclusion),
        )
        new_eff = min(100, eff + (3 if conclusion == 'promising' else 0))
        new_adv = max(0, adv - (1 if conclusion == 'promising' else 0))
        db.execute(
            'UPDATE clinical_protocols SET trials_count=?,efficacy_rating=?,adverse_rate=? WHERE id=?',
            (t_cnt + 1, new_eff, new_adv, pid),
        )
        if conclusion == 'revise' and rev < 6:
            db.execute("UPDATE clinical_protocols SET status='superseded' WHERE id=?", (pid,))
            db.execute(
                '''INSERT OR IGNORE INTO clinical_protocols
                (condition_name,revision,settlement,author,published_year,efficacy_rating,adverse_rate,trials_count,status)
                VALUES(?,?,?,?,?,?,?,0,'active')''',
                (cname, rev + 1, site, hid, year, min(100, eff + 4), max(0, adv - 3)),
            )
        updated += 1
    return updated


def step(world, year):
    """Step.

    Parameters: world, year.
    """
    if not rules.get(world.db, 'medicine-research-enabled'):
        return
    develop_protocols(world.db, year, int(world.meta('seed')))


def inspect(db, site=None, page=1):
    """Inspect.

    Parameters: db, site, page.
    """
    if site is not None:
        sql = '''SELECT id,condition_name,revision,efficacy_rating,adverse_rate,trials_count,status,published_year
                 FROM clinical_protocols WHERE settlement=? ORDER BY id DESC'''
        args = (site,)
    else:
        sql = '''SELECT id,condition_name,revision,efficacy_rating,adverse_rate,trials_count,status,published_year
                 FROM clinical_protocols ORDER BY id DESC'''
        args = ()
    for pid, cname, rev, eff, adv, t_cnt, status, yr in page_rows(db, sql, args, page):
        print(
            f'#{pid} {cname} v{rev} [{status}] | eff {eff}% adv {adv}% '
            f'| {t_cnt} trials | yr {yr}'
        )
