"""Persisted observer watches and explicit bounded advancement."""

from dataclasses import dataclass
from operator import eq, ge, gt, le, lt, ne


SCHEMA = """
CREATE TABLE observer_watches(
    id INTEGER PRIMARY KEY, metric TEXT NOT NULL, subject INTEGER NOT NULL,
    comparator TEXT NOT NULL, threshold INTEGER NOT NULL, created INTEGER NOT NULL,
    last_value INTEGER NOT NULL, matched INTEGER NOT NULL CHECK(matched IN (0,1)),
    disabled INTEGER, UNIQUE(metric,subject,comparator,threshold,created)
);
CREATE TABLE watch_signals(
    id INTEGER PRIMARY KEY, watch INTEGER NOT NULL REFERENCES observer_watches(id),
    year INTEGER NOT NULL, value INTEGER NOT NULL, UNIQUE(watch,year)
);
CREATE INDEX recent_watch_signals ON watch_signals(year DESC,id DESC);
"""

COMPARATORS={'>':gt,'>=':ge,'=':eq,'!=':ne,'<=':le,'<':lt}


@dataclass(frozen=True)
class Metric:
    description: str
    sql: str
    subject: bool = True


METRICS={
    'imprint-intensity': Metric('total remaining trace intensity at a settlement',
        """SELECT coalesce((SELECT sum(intensity) FROM terrain_imprints
            WHERE site=s.id AND faded IS NULL),0) FROM settlements s WHERE s.id=?"""),
    'qi-debt': Metric('outstanding personal borrowed qi',
        """SELECT coalesce((SELECT sum(principal-repaid) FROM spiritual_obligations
            WHERE beneficiary=p.id AND status='open'),0) FROM people p WHERE p.id=?"""),
    'failed-events': Metric('unresolved scheduler failures',
        "SELECT count(*) FROM scheduled_events WHERE state='failed'",False),
    'active-work': Metric('active work orders worldwide',
        "SELECT count(*) FROM work_orders WHERE status='active'",False),
    'foundation-integrity': Metric('personal foundation integrity',
        'SELECT integrity FROM foundation_structures WHERE person=?'),
    'foundation-defects': Metric('personal hidden structural defects',
        'SELECT defects FROM foundation_structures WHERE person=?'),
    'consolidated': Metric('person has established the current structure',
        "SELECT phase='established' FROM foundation_structures WHERE person=?"),
    'heart-severity': Metric('strongest unresolved personal heart trial',
        """SELECT coalesce((SELECT max(severity) FROM heart_trials
            WHERE person=p.id AND ended IS NULL),0) FROM people p WHERE p.id=?"""),
    'reserved-qi': Metric('personal qi committed to work',
        """SELECT coalesce((SELECT sum(quantity) FROM channel_escrow
            WHERE person=p.id AND released IS NULL),0) FROM people p WHERE p.id=?"""),
    'codified-arts': Metric('composite arts codified by a person',
        """SELECT (SELECT count(codified) FROM composite_research
            WHERE researcher=p.id) FROM people p WHERE p.id=?"""),
    'population': Metric('world living population',
        'SELECT population FROM yearly ORDER BY year DESC LIMIT 1',False),
    'cultivators': Metric('world cultivators',
        'SELECT cultivators FROM yearly ORDER BY year DESC LIMIT 1',False),
    'town-population': Metric('settlement population',
        'SELECT population FROM settlements WHERE id=?'),
    'shortage': Metric('settlement food shortage',
        'SELECT shortage FROM settlements WHERE id=?'),
    'treasury': Metric('settlement treasury',
        'SELECT treasury FROM settlement_economy WHERE settlement=?'),
    'realm': Metric('person cultivation realm',
        'SELECT realm FROM people WHERE id=?'),
    'progress': Metric('person cultivation progress',
        'SELECT progress FROM people WHERE id=?'),
    'alive': Metric('person is alive (1 or 0)',
        'SELECT death IS NULL FROM people WHERE id=?'),
    'artifact-durability': Metric('artifact durability',
        'SELECT durability FROM artifacts WHERE id=?'),
    'technique-lost': Metric('technique is lost (1 or 0)',
        'SELECT lost_year IS NOT NULL FROM techniques WHERE id=?'),
    'towns': Metric('number of settlements',
        'SELECT count(*) FROM settlements',False),
    'active-pacts': Metric('number of active cooperation pacts',
        'SELECT count(*) FROM regional_relations WHERE pact_since IS NOT NULL',False),
}


def metric_value(db, name, subject):
    descriptor=METRICS[name]
    row=db.execute(descriptor.sql,(subject,) if descriptor.subject else ()).fetchone()
    if row is None:
        raise ValueError(f'Unknown subject #{subject} for {descriptor.description}.')
    return row[0]


def create(world, args):
    if not args or args[0] not in METRICS:
        raise ValueError('Use watch metrics to list available measures.')
    name=args[0]
    descriptor=METRICS[name]
    expected=4 if descriptor.subject else 3
    if len(args)!=expected or args[-2] not in COMPARATORS:
        raise ValueError('Use watch add METRIC [ID] COMPARISON THRESHOLD.')
    subject=int(args[1]) if descriptor.subject else 0
    comparator=args[-2]
    threshold=int(args[-1])
    with world.db:
        world.db.execute('BEGIN IMMEDIATE')
        year=world.year
        value=metric_value(world.db,name,subject)
        matched=COMPARATORS[comparator](value,threshold)
        existing=world.db.execute('''SELECT id FROM observer_watches
            WHERE metric=? AND subject=? AND comparator=? AND threshold=? AND disabled IS NULL
            ORDER BY id LIMIT 1''',(name,subject,comparator,threshold)).fetchone()
        if existing:
            print(f'Watch #{existing[0]} already exists.')
            return
        row=world.db.execute('''INSERT INTO observer_watches(metric,subject,comparator,threshold,created,last_value,matched)
            VALUES(?,?,?,?,?,?,?) ON CONFLICT(metric,subject,comparator,threshold,created) DO UPDATE
            SET disabled=NULL,last_value=excluded.last_value,matched=excluded.matched RETURNING id''',
            (name,subject,comparator,threshold,year,value,matched)).fetchone()
        if matched:
            world.db.execute('INSERT OR IGNORE INTO watch_signals(watch,year,value) VALUES(?,?,?)',
                             (row[0],year,value))
        print(f'Watch #{row[0]} | current value {value:,}' + (' | already matches' if matched else ''))


def evaluate(db, year):
    watches=db.execute('''SELECT id,metric,subject,comparator,threshold,matched,last_value
        FROM observer_watches WHERE disabled IS NULL ORDER BY id''').fetchall()
    values={}
    for wid,name,subject,comparator,limit,previous,old_value in watches:
        key=(name,subject)
        if key not in values:
            values[key]=metric_value(db,*key)
        current=values[key]
        matched=COMPARATORS[comparator](current,limit)
        if current!=old_value or matched!=previous:
            db.execute('UPDATE observer_watches SET matched=?,last_value=? WHERE id=?',(matched,current,wid))
        if matched and not previous:
            db.execute('INSERT INTO watch_signals(watch,year,value) VALUES(?,?,?)',(wid,year,current))


def describe(db):
    for wid,name,subject,comparator,limit,value,matched,disabled in db.execute('''SELECT id,metric,
        subject,comparator,threshold,last_value,matched,disabled FROM observer_watches
        ORDER BY disabled IS NOT NULL,id'''):
        label=f'{name} #{subject}' if subject else name
        status='disabled' if disabled is not None else ('matched' if matched else 'waiting')
        print(f'#{wid} {label} {comparator} {limit:,} | current {value:,} | {status}')


def print_signals(db, year=None):
    for year,wid,value in db.execute('''SELECT year,watch,value FROM watch_signals
        WHERE (? IS NULL OR year=?) ORDER BY year DESC,id DESC LIMIT 30''',(year,year)):
        print(f'Year {year} | watch #{wid} matched at {value:,}')


def command(world, args):
    if not args:
        describe(world.db)
        return
    action=args[0]
    if action=='metrics':
        for name,metric in METRICS.items():
            print(f'{name}{" ID" if metric.subject else ""} | {metric.description}')
    elif action=='signals':
        print_signals(world.db)
    elif action=='add':
        create(world,args[1:])
    elif action=='disable' and len(args)==2:
        with world.db:
            updated=world.db.execute('UPDATE observer_watches SET disabled=? WHERE id=? AND disabled IS NULL',
                                     (world.year,int(args[1]))).rowcount
        print('Watch disabled.' if updated else 'No active watch with that ID.')
    else:
        raise ValueError('Use watch, watch metrics, watch signals, watch add or watch disable ID.')


def advance_until(world, watch_id, max_years):
    if not 1<=max_years<=100000:
        raise ValueError('Use a year limit between 1 and 100000.')
    row=world.db.execute('SELECT matched,disabled FROM observer_watches WHERE id=?',(watch_id,)).fetchone()
    if row is None or row[1] is not None:
        raise ValueError('Unknown or disabled watch.')
    if row[0]:
        print(f'Watch #{watch_id} already matches in year {world.year:,}.')
        return
    for _ in range(max_years):
        world.step()
        status=world.db.execute('SELECT matched,disabled FROM observer_watches WHERE id=?',(watch_id,)).fetchone()
        if status[0]:
            print(f'Watch #{watch_id} matched in year {world.year:,}.')
            return
        if status[1] is not None:
            print(f'Watch #{watch_id} was disabled in year {world.year:,}.')
            return
    print(f'Year limit reached in year {world.year:,}. Watch #{watch_id} is still waiting.')
