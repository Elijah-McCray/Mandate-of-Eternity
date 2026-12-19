"""Divination instruments, local readings and post-hoc accuracy verification.

Implements Section 103 of the Mandate of Eternity specification:
- Craftable divination instruments (astrolabe, compass, shell, mirror, rod)
- Fallible local readings predicting weather, harvest, or hazard risk
- Post-hoc accuracy verification against actual settlement conditions
- Calibration drift reflecting instrument condition and practitioner skill
- Paginated observer inspection for instruments and verified readings
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE divination_instruments(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    kind TEXT NOT NULL CHECK(kind IN (
        'bronze_astrolabe','jade_compass','oracle_shell','cloud_mirror','geomantic_rod'
    )),
    maker INTEGER NOT NULL REFERENCES people(id),
    crafted_year INTEGER NOT NULL,
    calibration INTEGER NOT NULL CHECK(calibration BETWEEN 10 AND 100),
    readings_count INTEGER NOT NULL DEFAULT 0,
    accurate_count INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL CHECK(status IN ('active','worn'))
);
CREATE INDEX div_inst_by_site ON divination_instruments(settlement,status,id);
CREATE TABLE divination_readings(
    id INTEGER PRIMARY KEY,
    instrument INTEGER NOT NULL REFERENCES divination_instruments(id),
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    reader INTEGER NOT NULL REFERENCES people(id),
    issued_year INTEGER NOT NULL,
    target_year INTEGER NOT NULL,
    topic TEXT NOT NULL CHECK(topic IN ('harvest','shortage','hazard','qi_shift')),
    prediction TEXT NOT NULL CHECK(prediction IN ('favorable','steady','warning')),
    confidence INTEGER NOT NULL CHECK(confidence BETWEEN 15 AND 95),
    resolved_year INTEGER,
    accurate INTEGER CHECK(accurate IN (0,1))
);
CREATE INDEX div_read_by_site ON divination_readings(settlement,target_year DESC,id DESC);
"""

KINDS = ('bronze_astrolabe', 'jade_compass', 'oracle_shell', 'cloud_mirror', 'geomantic_rod')
TOPICS = ('harvest', 'shortage', 'hazard', 'qi_shift')


def craft_and_read(db, year, seed):
    """Craft instruments in scholarly towns and issue fallible annual readings."""
    sites = db.execute(
        '''SELECT
            id,
            qi,
            shortage
        FROM settlements WHERE population>=90
           ORDER BY qi DESC,id LIMIT 8'''
    ).fetchall()
    for site, _qi, _short in sites:
        rng = rng_for(seed, 'div-site', site, year)
        reader = db.execute(
            '''SELECT
                p.id,
                p.comprehension
            FROM people p
               WHERE p.home=? AND p.death IS NULL AND ?-p.birth>=20
               ORDER BY p.comprehension DESC,p.id LIMIT 1''',
            (site, year),
        ).fetchone()
        if not reader:
            continue
        rid, comp = reader
        inst = db.execute(
            '''SELECT
                id,
                calibration,
                readings_count
            FROM divination_instruments
               WHERE settlement=? AND status='active' ORDER BY calibration DESC,id LIMIT 1''',
            (site,),
        ).fetchone()
        if not inst and rng.randrange(100) < 20:
            kind = KINDS[rng.randrange(len(KINDS))]
            cal = max(30, min(85, 40 + comp // 3 + rng.randrange(-8, 12)))
            iid = db.execute(
                '''INSERT INTO divination_instruments
                (settlement,kind,maker,crafted_year,calibration,readings_count,accurate_count,status)
                VALUES(?,?,?,?,?,0,0,'active')''',
                (site, kind, rid, year, cal),
            ).lastrowid
            inst = (iid, cal, 0)
        if not inst or rng.randrange(100) >= 35:
            continue
        iid, cal, rcnt = inst
        topic = TOPICS[rng.randrange(len(TOPICS))]
        roll = rng.randrange(100)
        pred = 'favorable' if roll < 30 else ('warning' if roll >= 72 else 'steady')
        conf = max(15, min(95, (cal + comp) // 2 + rng.randrange(-10, 11)))
        db.execute(
            '''INSERT INTO divination_readings
            (instrument,settlement,reader,issued_year,target_year,topic,prediction,confidence)
            VALUES(?,?,?,?,?,?,?,?)''',
            (iid, site, rid, year, year + 1, topic, pred, conf),
        )
        db.execute(
            'UPDATE divination_instruments SET readings_count=? WHERE id=?',
            (rcnt + 1, iid),
        )


def resolve_readings(db, year):
    """Score past readings against actual settlement state and drift calibration."""
    rows = db.execute(
        '''SELECT
            r.id,
            r.instrument,
            r.settlement,
            r.topic,
            r.prediction,
            s.shortage,
            s.qi
        FROM divination_readings r JOIN settlements s ON s.id=r.settlement
           WHERE r.resolved_year IS NULL AND r.target_year<=? ORDER BY r.id''',
        (year,),
    ).fetchall()
    for rid, iid, _site, topic, pred, shortage, qi in rows:
        if topic in ('shortage', 'hazard'):
            actual = 'warning' if shortage > 0 else 'steady'
        elif topic == 'qi_shift':
            actual = 'favorable' if qi >= 60 else ('warning' if qi < 30 else 'steady')
        else:
            actual = 'warning' if shortage > 0 else 'favorable'
        accurate = int(pred == actual)
        db.execute(
            'UPDATE divination_readings SET resolved_year=?,accurate=? WHERE id=?',
            (year, accurate, rid),
        )
        delta = 2 if accurate else -2
        db.execute(
            '''UPDATE divination_instruments
               SET accurate_count=accurate_count+?,
                   calibration=max(10,min(100,calibration+?)),
                   status=CASE WHEN calibration+?<25 THEN 'worn' ELSE 'active' END
               WHERE id=?''',
            (accurate, delta, delta, iid),
        )


def step(world, year):
    """Step.

    Parameters: world, year.
    """
    if not rules.get(world.db, 'divination-enabled'):
        return
    resolve_readings(world.db, year)
    craft_and_read(world.db, year, int(world.meta('seed')))


def inspect(db, site=None, page=1):
    """Inspect.

    Parameters: db, site, page.
    """
    if site is not None:
        sql = '''SELECT id,kind,calibration,readings_count,accurate_count,status,crafted_year
                 FROM divination_instruments WHERE settlement=? ORDER BY id DESC'''
        args = (site,)
    else:
        sql = '''SELECT id,kind,calibration,readings_count,accurate_count,status,crafted_year
                 FROM divination_instruments ORDER BY id DESC'''
        args = ()
    for iid, kind, cal, rcnt, acc, status, yr in page_rows(db, sql, args, page):
        print(
            f'#{iid} {kind} [{status}] | cal {cal}% | {acc}/{rcnt} accurate | crafted yr {yr}'
        )
