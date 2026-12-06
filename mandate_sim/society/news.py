"""Local public notices, couriers, and rumor confidence across settlements."""

from mandate_sim.society.society import rng_for


SCHEMA = """
CREATE TABLE news_notices(
    id INTEGER PRIMARY KEY, origin INTEGER NOT NULL REFERENCES settlements(id),
    event INTEGER REFERENCES events(id), subject TEXT NOT NULL, headline TEXT NOT NULL,
    published INTEGER NOT NULL, expires INTEGER NOT NULL,
    witness INTEGER REFERENCES people(id)
);
CREATE UNIQUE INDEX news_source_event ON news_notices(event) WHERE event IS NOT NULL;
CREATE TABLE town_news(
    settlement INTEGER NOT NULL REFERENCES settlements(id), notice INTEGER NOT NULL REFERENCES news_notices(id),
    received INTEGER NOT NULL, confidence INTEGER NOT NULL CHECK(confidence BETWEEN 0 AND 100),
    hops INTEGER NOT NULL CHECK(hops>=0), sender INTEGER REFERENCES settlements(id),
    PRIMARY KEY(settlement,notice)
);
CREATE INDEX town_news_dates ON town_news(settlement,received DESC,notice);
CREATE TABLE news_couriers(
    notice INTEGER NOT NULL REFERENCES news_notices(id), sender INTEGER NOT NULL REFERENCES settlements(id),
    recipient INTEGER NOT NULL REFERENCES settlements(id), departed INTEGER NOT NULL, due INTEGER NOT NULL,
    confidence INTEGER NOT NULL CHECK(confidence BETWEEN 0 AND 100), hops INTEGER NOT NULL CHECK(hops>0),
    arrived INTEGER, PRIMARY KEY(notice,recipient)
);
CREATE INDEX news_couriers_due ON news_couriers(due,notice,recipient) WHERE arrived IS NULL;
"""


EVENT_SUBJECTS={
    'council_election':'government',
    'sect_promotion':'sect affairs',
    'technique_rediscovered':'cultivation',
    'upper_visitor_arrived':'upper realm',
    'upper_visitor_departed':'upper realm',
    'artifact_forged':'craft',
    'alternative_path_founded':'cultivation',
    'formation_built':'craft',
    'clan_branch_founded':'clan affairs',
    'civic_facility_opened':'public works',
}


def add_notice(db, year, home, subject, headline, event=None, witness=None, lifetime=6):
    if event is not None:
        prior=db.execute('SELECT id FROM news_notices WHERE event=?',(event,)).fetchone()
        if prior:
            return prior[0]
    nid=db.execute('''INSERT INTO news_notices(origin,event,subject,headline,published,expires,witness)
        VALUES(?,?,?,?,?,?,?)''',(home,event,subject,headline,year,year+lifetime,witness)).lastrowid
    db.execute('INSERT INTO town_news VALUES(?,?,?,100,0,NULL)',(home,nid,year))
    return nid


def publish(db, year):
    kinds=tuple(EVENT_SUBJECTS)
    events=db.execute(f'''SELECT p.home,e.id,e.kind,e.detail,e.person FROM events e JOIN people p ON p.id=e.person
        WHERE e.kind IN ({",".join("?" for _ in kinds)}) AND e.year=? AND p.home IS NOT NULL
        ORDER BY e.id''',(*kinds,year)).fetchall()
    posted=set()
    for home,event,kind,headline,pid in events:
        category=EVENT_SUBJECTS[kind]
        key=(home,category)
        if key in posted:
            continue
        add_notice(db,year,home,category,headline,event,pid)
        posted.add(key)
    for sid,kind,intensity in db.execute('''SELECT settlement,kind,intensity FROM disasters
        WHERE began=? AND intensity>=34 ORDER BY id''',(year,)).fetchall():
        add_notice(db,year,sid,'hazard',f'{kind.capitalize()} reported in settlement #{sid}',lifetime=4)
    for child,parent,residents in db.execute('''SELECT settlement,parent,residents FROM settlement_foundings
        WHERE year=? ORDER BY settlement''',(year,)).fetchall():
        add_notice(db,year,parent,'frontier',f'{residents} settlers established settlement #{child}',lifetime=8)


def routes(db, year):
    result={}
    pairs=db.execute('''SELECT r.first,r.second,r.trust,r.pact_since,coalesce(a.condition,0),
            coalesce(b.condition,0),coalesce(road.condition,50)
        FROM regional_relations r LEFT JOIN civic_facilities a ON a.settlement=r.first
            AND a.building='Waystation' AND a.closed IS NULL
        LEFT JOIN civic_facilities b ON b.settlement=r.second
            AND b.building='Waystation' AND b.closed IS NULL
        LEFT JOIN roads road ON road.first=r.first AND road.second=r.second
        WHERE (r.trust>=34 OR r.pact_since IS NOT NULL) AND coalesce(road.blocked_until,0)<?
        ORDER BY r.first,r.second''',(year,)).fetchall()
    for first,second,trust,pact,shelter_a,shelter_b,road in pairs:
        delay=1 if pact is not None or max(shelter_a,shelter_b)>=40 else 2
        if road<26:
            delay+=1
        loss=max(5,22-trust//8-(5 if pact is not None else 0))
        result.setdefault(first,[]).append((second,delay,loss))
        result.setdefault(second,[]).append((first,delay,loss))
    return result


def dispatch(world, year):
    db=world.db
    seed=int(world.meta('seed'))
    corridors=routes(db,year)
    if not corridors:
        return
    active=db.execute('''SELECT r.settlement,r.notice,r.confidence,r.hops,n.expires
        FROM town_news r JOIN news_notices n ON n.id=r.notice
        WHERE n.expires>? AND r.received>=?-2 AND r.hops<4 AND r.confidence>=45
        ORDER BY r.confidence DESC,n.published DESC,n.id,r.settlement''',(year,year)).fetchall()
    informed={(sid,nid) for sid,nid in db.execute('''SELECT r.settlement,r.notice FROM town_news r
        JOIN news_notices n ON n.id=r.notice WHERE n.expires>?''',(year,))}
    dispatch_limit={}
    for origin,nid,confidence,hops,expires in active:
        count=dispatch_limit.get(origin,0)
        if count>=5:
            continue
        for recipient,delay,loss in corridors.get(origin,()):
            if year+delay>expires or (recipient,nid) in informed:
                continue
            uncertainty=rng_for(seed,'rumor',nid,origin,recipient).randrange(0,8)
            certainty=max(0,confidence-loss-uncertainty)
            if certainty<35:
                continue
            sent=db.execute('''INSERT OR IGNORE INTO news_couriers VALUES(?,?,?,?,?,?,?,NULL)''',
                (nid,origin,recipient,year,year+delay,certainty,hops+1)).rowcount
            if sent:
                count+=1
                if count==5:
                    break
        dispatch_limit[origin]=count


def receive(db, year):
    for nid,sender,recipient,confidence,hops,expires in db.execute('''SELECT c.notice,c.sender,c.recipient,
        c.confidence,c.hops,n.expires FROM news_couriers c JOIN news_notices n ON n.id=c.notice
        WHERE c.arrived IS NULL AND c.due<=? ORDER BY c.due,c.notice,c.recipient''',(year,)).fetchall():
        db.execute('UPDATE news_couriers SET arrived=? WHERE notice=? AND recipient=?',(year,nid,recipient))
        if expires<year:
            continue
        db.execute('''INSERT INTO town_news VALUES(?,?,?,?,?,?) ON CONFLICT(settlement,notice)
            DO UPDATE SET confidence=excluded.confidence,hops=excluded.hops,sender=excluded.sender
            WHERE excluded.confidence>town_news.confidence''',(recipient,nid,year,confidence,hops,sender))


def concern(db, sid, year):
    return db.execute('''SELECT 1 FROM town_news t JOIN news_notices n ON n.id=t.notice
        WHERE t.settlement=? AND n.subject='hazard' AND n.origin<>? AND n.expires>=?
        AND t.confidence>=65 ORDER BY t.received DESC LIMIT 1''',(sid,sid,year)).fetchone() is not None


def step(world, year):
    publish(world.db,year)
    dispatch(world,year)


def inspect(db, sid, year, page=1):
    rows=db.execute('''SELECT n.id,n.subject,n.headline,n.origin,t.received,t.confidence,t.hops,n.expires
        FROM town_news t JOIN news_notices n ON n.id=t.notice WHERE t.settlement=?
        ORDER BY t.received DESC,n.id DESC LIMIT 30 OFFSET ?''',(sid,(page-1)*30)).fetchall()
    if not rows:
        print('No public notices recorded.')
    for nid,subject,headline,source,received,confidence,hops,expires in rows:
        status='current' if expires>=year else 'archived'
        print(f'#{nid} {subject} | {headline} | from #{source} | received {received} '
              f'| confidence {confidence}/100 | hops {hops} | {status}')
