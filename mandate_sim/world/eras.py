"""World eras inferred from sustained demographic and institutional changes."""

from dataclasses import dataclass

from mandate_sim.world.civilization import record


SCHEMA = """
CREATE TABLE world_eras(
    id INTEGER PRIMARY KEY, title TEXT NOT NULL, pattern TEXT NOT NULL,
    began INTEGER NOT NULL UNIQUE, ended INTEGER, first_population INTEGER NOT NULL,
    final_population INTEGER, catalyst TEXT NOT NULL
);
CREATE UNIQUE INDEX one_current_era ON world_eras((1)) WHERE ended IS NULL;
CREATE TABLE era_indicators(
    year INTEGER PRIMARY KEY, population INTEGER NOT NULL, cultivators INTEGER NOT NULL,
    settlements INTEGER NOT NULL, active_leagues INTEGER NOT NULL, knowledge INTEGER NOT NULL,
    residents_under_shortage INTEGER NOT NULL, institutions INTEGER NOT NULL,
    suspected_pattern TEXT NOT NULL
);
CREATE TABLE era_milestones(
    era INTEGER NOT NULL REFERENCES world_eras(id), kind TEXT NOT NULL, year INTEGER NOT NULL,
    value INTEGER NOT NULL, PRIMARY KEY(era,kind)
);
"""


@dataclass(frozen=True)
class Season:
    title: str
    catalyst: str
    duration: int


SEASONS={
    'founding':Season('Age of Foundations','The earliest recorded settlements and inhabitants',5),
    'scarcity':Season('Years of Want','Persistent shortfalls across several settlements',4),
    'expansion':Season('Age of Carpentered Roads','New settlements and regional institutions spread',6),
    'cultivation':Season('Era of Brilliant Meridians','Cultivation and named techniques became common',7),
    'exchange':Season('Age of Common Markets','Regional leagues and established workshops connected towns',6),
    'renewal':Season('Era of Renewal','The world emerged from sustained scarcity',5),
    'steady':Season('Years of the Hearth','Communities settled into a sustained pace of life',8),
}


def baseline(db, year):
    population=db.execute('SELECT population FROM yearly WHERE year=?',(year,)).fetchone()[0]
    db.execute('''INSERT INTO world_eras(title,pattern,began,first_population,catalyst)
        VALUES(?,?,?,?,?)''',(SEASONS['founding'].title,'founding',year,population,SEASONS['founding'].catalyst))


def signals(db, year):
    population,cultivators=db.execute('SELECT population,cultivators FROM yearly WHERE year=?',(year,)).fetchone()
    settlements,shortage=db.execute('''SELECT count(*),coalesce(sum(CASE WHEN shortage>0 THEN population ELSE 0 END),0)
        FROM settlements''').fetchone()
    leagues=db.execute('SELECT count(*) FROM federations WHERE dissolved IS NULL').fetchone()[0]
    knowledge=db.execute('SELECT count(*) FROM techniques WHERE lost_year IS NULL').fetchone()[0]
    institutions=db.execute('SELECT count(*) FROM organizations WHERE dissolved IS NULL').fetchone()[0]
    return population,cultivators,settlements,leagues,knowledge,shortage,institutions


def pattern(db, year, current, current_counts):
    population,cultivators,settlements,leagues,knowledge,shortage,institutions=current_counts
    old=db.execute('SELECT settlements FROM era_indicators WHERE year<=? ORDER BY year DESC LIMIT 1',
                   (year-10,)).fetchone()
    if population and shortage*100>=population*29:
        return 'scarcity'
    if current=='scarcity':
        return 'renewal'
    if leagues and settlements>=3:
        return 'exchange'
    if old and settlements>=old[0]+max(1,old[0]//8) and institutions>=2:
        return 'expansion'
    if population and cultivators*100>=population*12 and knowledge>=4:
        return 'cultivation'
    if year<18:
        return 'founding'
    return 'steady'


def transition(db, year, era, old, candidate, population):
    required=SEASONS[candidate].duration
    window=db.execute('''SELECT suspected_pattern FROM era_indicators WHERE year>=? AND year<=?
        ORDER BY year''',(year-required+1,year)).fetchall()
    if len(window)!=required or any(state!=candidate for (state,) in window):
        return era
    event=SEASONS[candidate]
    db.execute('UPDATE world_eras SET ended=?,final_population=? WHERE id=?',(year,population,era))
    next_era=db.execute('''INSERT INTO world_eras(title,pattern,began,first_population,catalyst)
        VALUES(?,?,?,?,?)''',(event.title,candidate,year,population,event.catalyst)).lastrowid
    record(db,year,'era_began',None,f'{event.title} began after {SEASONS[old].title}: {event.catalyst}')
    return next_era


def milestones(db, year, era, counts):
    population,cultivators,towns,leagues,knowledge,_,institutions=counts
    thresholds=(
        ('hundred thousand living',population,100000),
        ('million living',population,1000000),
        ('ten settlements',towns,10),('one hundred settlements',towns,100),
        ('first regional league',leagues,1),('thousand cultivators',cultivators,1000),
        ('one dozen known methods',knowledge,12),('fifty active institutions',institutions,50),
    )
    for kind,value,threshold in thresholds:
        if value>=threshold:
            db.execute('INSERT OR IGNORE INTO era_milestones VALUES(?,?,?,?)',(era,kind,year,value))


def step(db, year):
    era,old=db.execute('SELECT id,pattern FROM world_eras WHERE ended IS NULL').fetchone()
    counts=signals(db,year)
    candidate=pattern(db,year,old,counts)
    db.execute('INSERT INTO era_indicators VALUES(?,?,?,?,?,?,?,?,?)',(year,*counts,candidate))
    if candidate!=old:
        era=transition(db,year,era,old,candidate,counts[0])
    milestones(db,year,era,counts)


def inspect(db, identity=None):
    for eid,title,began,ended,before,after,catalyst in db.execute('''SELECT id,title,began,ended,first_population,
        final_population,catalyst FROM world_eras WHERE (? IS NULL OR id=?)
        ORDER BY began DESC LIMIT 25''',(identity,identity)):
        print(f'Era #{eid} {title} | year {began}' + (f' to {ended}' if ended is not None else ' to present'))
        print(f'  {catalyst} | living at opening {before:,}' +
              (f' | at transition {after:,}' if after is not None else ''))
        for year,kind,value in db.execute('SELECT year,kind,value FROM era_milestones WHERE era=? ORDER BY year,kind',(eid,)):
            print(f'  Year {year} | {kind} | observed {value:,}')
