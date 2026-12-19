"""Local public notices, couriers, and rumor confidence across settlements."""

import re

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
    arrived INTEGER, headline TEXT NOT NULL, mutation TEXT NOT NULL,
    source_version INTEGER REFERENCES rumor_versions(id), PRIMARY KEY(notice,recipient)
);
CREATE INDEX news_couriers_due ON news_couriers(due,notice,recipient) WHERE arrived IS NULL;
"""


RUMOR_SCHEMA = '''
CREATE TABLE rumor_versions(
    id INTEGER PRIMARY KEY,
    notice INTEGER NOT NULL REFERENCES news_notices(id),
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    parent INTEGER REFERENCES rumor_versions(id),
    source_settlement INTEGER REFERENCES settlements(id),
    headline TEXT NOT NULL,
    mutation TEXT NOT NULL,
    confidence INTEGER NOT NULL CHECK(confidence BETWEEN 0 AND 100),
    received INTEGER NOT NULL,
    current INTEGER NOT NULL CHECK(current IN (0,1))
);
CREATE UNIQUE INDEX one_current_rumor_version ON rumor_versions(notice,settlement) WHERE current=1;
CREATE INDEX rumor_lineage ON rumor_versions(notice,id);
'''


EVENT_SUBJECTS = {
    'council_election': 'government',
    'sect_promotion': 'sect affairs',
    'technique_rediscovered': 'cultivation',
    'upper_visitor_arrived': 'upper realm',
    'upper_visitor_departed': 'upper realm',
    'artifact_forged': 'craft',
    'alternative_path_founded': 'cultivation',
    'formation_built': 'craft',
    'clan_branch_founded': 'clan affairs',
    'civic_facility_opened': 'public works',
    'ascension_departure': 'ascension',
    'frontier_realm_discovered': 'cultivation',
    'curriculum_revision': 'education',
    'local_technique_lesson_completed': 'education',
    'personal_style_formalized': 'cultivation',
    'auction_settled': 'economy',
    'spiritual_encounter': 'sect affairs',
    'foundation_design_published': 'cultivation',
    'habitat_restored': 'public works',
    'observatory_founded': 'public works',
    'cultural_work_composed': 'culture',
    'public_folio_copied': 'education',
    'showcase_placement': 'cultivation',
    'guild_founded': 'economy',
    'inner_world_founded': 'cultivation',
    'organization_dissolved': 'sect affairs',
    'federation_founded': 'government',
    'federation_dissolved': 'government',
    'clan_branch_closed': 'clan affairs',
}


def install_rumor_lineage(db):
    """Install rumor lineage.

    Parameters: db.
    """
    columns = {row[1] for row in db.execute('PRAGMA table_info(news_couriers)')}
    for name, definition in (('headline', 'TEXT'), ('mutation', 'TEXT'), ('source_version', 'INTEGER')):
        if name not in columns:
            db.execute(f'ALTER TABLE news_couriers ADD COLUMN {name} {definition}')
    for notice, sender, recipient in db.execute('''SELECT
        c.notice,
        c.sender,
        c.recipient
    FROM news_couriers c
        WHERE c.headline IS NULL OR c.mutation IS NULL''').fetchall():
        headline = db.execute('SELECT headline FROM news_notices WHERE id=?', (notice,)).fetchone()
        if headline:
            db.execute('''UPDATE news_couriers SET headline=?,mutation='legacy message without a captured retelling'
                WHERE notice=? AND recipient=?''', (headline[0], notice, recipient))
    for notice, origin, headline, published, settlement, confidence, received, hops, sender in db.execute('''SELECT
        n.id,
        n.origin,
        n.headline,
        n.published,
        t.settlement,
        t.confidence,
        t.received,
        t.hops,
        t.sender
    FROM town_news t JOIN news_notices n ON n.id=t.notice
        WHERE NOT EXISTS(SELECT 1 FROM rumor_versions v WHERE v.notice=t.notice
            AND v.settlement=t.settlement AND v.current=1)
        ORDER BY t.received,t.notice,t.settlement''').fetchall():
        source = None
        if sender is not None:
            source = db.execute('''SELECT id FROM rumor_versions WHERE notice=? AND settlement=? AND current=1''',
                                (notice, sender)).fetchone()
        db.execute('''INSERT INTO rumor_versions(notice,settlement,parent,source_settlement,headline,
            mutation,confidence,received,current) VALUES(?,?,?,?,?,?,?,?,1)''',
                   (notice, settlement, source[0] if source else None, sender,
                    headline, 'legacy reconstruction', confidence, received))


def add_notice(db, year, home, subject, headline, event=None, witness=None, lifetime=6):
    """Add notice.

    Parameters: db, year, home, subject, headline, event, witness, lifetime.
    """
    if event is not None:
        prior = db.execute('SELECT id FROM news_notices WHERE event=?', (event,)).fetchone()
        if prior:
            return prior[0]
    nid = db.execute('''INSERT INTO news_notices(origin,event,subject,headline,published,expires,witness)
        VALUES(?,?,?,?,?,?,?)''', (home, event, subject, headline, year, year + lifetime, witness)).lastrowid
    db.execute('INSERT INTO town_news VALUES(?,?,?,100,0,NULL)', (home, nid, year))
    db.execute('''INSERT INTO rumor_versions(notice,settlement,headline,mutation,confidence,received,current)
        VALUES(?,?,?,'origin',100,?,1)''', (nid, home, headline, year))
    return nid


def publish(db, year):
    """Publish.

    Parameters: db, year.
    """
    kinds = tuple(EVENT_SUBJECTS)
    events = db.execute(f'''SELECT p.home,e.id,e.kind,e.detail,e.person FROM events e JOIN people p ON p.id=e.person
        WHERE e.kind IN ({",".join("?" for _ in kinds)}) AND e.year=? AND p.home IS NOT NULL
        ORDER BY e.id''', (*kinds, year)).fetchall()
    posted = set()
    for home, event, kind, headline, pid in events:
        category = EVENT_SUBJECTS[kind]
        key = (home, category)
        if key in posted:
            continue
        add_notice(db, year, home, category, headline, event, pid)
        posted.add(key)
    for sid, kind, intensity in db.execute('''SELECT
        settlement,
        kind,
        intensity
    FROM disasters
        WHERE began=? AND intensity>=34 ORDER BY id''', (year,)).fetchall():
        add_notice(db, year, sid, 'hazard',
                   f'{kind.capitalize()} reported in settlement #{sid}', lifetime=4)
    for child, parent, residents in db.execute('''SELECT
        settlement,
        parent,
        residents
    FROM settlement_foundings
        WHERE year=? ORDER BY settlement''', (year,)).fetchall():
        add_notice(db, year, parent, 'frontier',
                   f'{residents} settlers established settlement #{child}', lifetime=8)


def routes(db, year):
    """Routes.

    Parameters: db, year.
    """
    result = {}
    pairs = db.execute('''SELECT r.first,r.second,r.trust,r.pact_since,coalesce(a.condition,0),
            coalesce(b.condition,0),coalesce(road.condition,50)
        FROM regional_relations r LEFT JOIN civic_facilities a ON a.settlement=r.first
            AND a.building='Waystation' AND a.closed IS NULL
        LEFT JOIN civic_facilities b ON b.settlement=r.second
            AND b.building='Waystation' AND b.closed IS NULL
        LEFT JOIN roads road ON road.first=r.first AND road.second=r.second
        WHERE (r.trust>=34 OR r.pact_since IS NOT NULL) AND coalesce(road.blocked_until,0)<?
        ORDER BY r.first,r.second''', (year,)).fetchall()
    for first, second, trust, pact, shelter_a, shelter_b, road in pairs:
        delay = 1 if pact is not None or max(shelter_a, shelter_b) >= 40 else 2
        if road < 26:
            delay += 1
        loss = max(5, 22 - trust // 8 - (5 if pact is not None else 0))
        result.setdefault(first, []).append((second, delay, loss))
        result.setdefault(second, []).append((first, delay, loss))
    return result


def mutate_headline(headline, seed, notice, sender, recipient, hops):
    """Mutate headline.

    Parameters: headline, seed, notice, sender, recipient, hops.
    """
    rng = rng_for(seed, 'rumor-mutation', notice, sender, recipient, hops)
    choices = (('opened', 'was said to open'), ('began', 'may have begun'),
               ('arrived', 'was said to arrive'), ('founded', 'reportedly founded'),
               ('recovered', 'claimed to recover'), ('built', 'was said to build'),
               ('departed', 'may have left'))
    start = rng.randrange(len(choices) + 2)
    if start < len(choices):
        original, replacement = choices[start]
        match = re.search(r'\b' + re.escape(original) + r'\b', headline, re.IGNORECASE)
        if match:
            changed = headline[:match.start()] + replacement + headline[match.end():]
            return changed, f'wording shifted: {original} to {replacement}'
    if start == len(choices):
        return 'A rumor says: ' + headline, 'uncertainty added in retelling'
    return headline + ' (details disputed)', 'details marked uncertain'


def dispatch(world, year):
    """Dispatch.

    Parameters: world, year.
    """
    db = world.db
    seed = int(world.meta('seed'))
    corridors = routes(db, year)
    if not corridors:
        return
    active = db.execute('''SELECT
        r.settlement,
        r.notice,
        r.confidence,
        r.hops,
        n.expires
    FROM town_news r JOIN news_notices n ON n.id=r.notice
        WHERE n.expires>? AND r.received>=?-2 AND r.hops<4 AND r.confidence>=45
        ORDER BY r.confidence DESC,n.published DESC,n.id,r.settlement''', (year, year)).fetchall()
    informed = {(sid, nid) for sid, nid in db.execute('''SELECT
        r.settlement,
        r.notice
    FROM town_news r
        JOIN news_notices n ON n.id=r.notice WHERE n.expires>?''', (year,))}
    dispatch_limit = {}
    for origin, nid, confidence, hops, expires in active:
        count = dispatch_limit.get(origin, 0)
        if count >= 5:
            continue
        for recipient, delay, loss in corridors.get(origin, ()):
            if year + delay > expires or (recipient, nid) in informed:
                continue
            uncertainty = rng_for(seed, 'rumor', nid, origin, recipient).randrange(0, 8)
            certainty = max(0, confidence - loss - uncertainty)
            if certainty < 35:
                continue
            source = db.execute('''SELECT
                id,
                headline
            FROM rumor_versions
                WHERE notice=? AND settlement=? AND current=1''', (nid, origin)).fetchone()
            source_version, source_headline = (source if source else (None,
                                                                      db.execute('SELECT headline FROM news_notices WHERE id=?', (nid,)).fetchone()[0]))
            headline, mutation = mutate_headline(
                source_headline, seed, nid, origin, recipient, hops + 1)
            sent = db.execute('''INSERT OR IGNORE INTO news_couriers
                (notice,sender,recipient,departed,due,confidence,hops,arrived,headline,mutation,source_version)
                VALUES(?,?,?,?,?,?,?,NULL,?,?,?)''',
                              (nid, origin, recipient, year, year + delay, certainty, hops + 1, headline, mutation, source_version)).rowcount
            if sent:
                count += 1
                if count == 5:
                    break
        dispatch_limit[origin] = count


def receive(db, year):
    """Receive.

    Parameters: db, year.
    """
    arrivals = db.execute('''SELECT
        c.notice,
        c.sender,
        c.recipient,
        c.confidence,
        c.hops,
        n.expires,
        c.headline,
        c.mutation,
        c.source_version
    FROM news_couriers c JOIN news_notices n ON n.id=c.notice
        WHERE c.arrived IS NULL AND c.due<=? ORDER BY c.due,c.notice,c.recipient''', (year,)).fetchall()
    for nid, sender, recipient, confidence, hops, expires, headline, mutation, parent in arrivals:
        db.execute('UPDATE news_couriers SET arrived=? WHERE notice=? AND recipient=?',
                   (year, nid, recipient))
        if expires < year:
            continue
        changed = db.execute('''INSERT INTO town_news VALUES(?,?,?,?,?,?) ON CONFLICT(settlement,notice)
            DO UPDATE SET confidence=excluded.confidence,hops=excluded.hops,sender=excluded.sender,
                received=excluded.received
            WHERE excluded.confidence>town_news.confidence''',
                             (recipient, nid, year, confidence, hops, sender)).rowcount
        if changed:
            db.execute('UPDATE rumor_versions SET current=0 WHERE notice=? AND settlement=? AND current=1',
                       (nid, recipient))
            db.execute('''INSERT INTO rumor_versions(notice,settlement,parent,source_settlement,headline,
                mutation,confidence,received,current) VALUES(?,?,?,?,?,?,?,?,1)''',
                       (nid, recipient, parent, sender, headline or db.execute(
                           'SELECT headline FROM news_notices WHERE id=?', (nid,)).fetchone()[0],
                           mutation or 'legacy message', confidence, year))


def concern(db, sid, year):
    """Concern.

    Parameters: db, sid, year.
    """
    return db.execute('''SELECT 1 FROM town_news t JOIN news_notices n ON n.id=t.notice
        WHERE t.settlement=? AND n.subject='hazard' AND n.origin<>? AND n.expires>=?
        AND t.confidence>=65 ORDER BY t.received DESC LIMIT 1''', (sid, sid, year)).fetchone() is not None


def local_loss_awareness(db, sid, year, *, min_confidence=40):
    """Return unexpired loss notices actually received by settlement `sid`."""
    return db.execute('''SELECT
        n.id,
        n.subject,
        n.headline,
        n.origin,
        t.received,
        t.confidence,
        t.hops
    FROM town_news t JOIN news_notices n ON n.id=t.notice
        WHERE t.settlement=? AND n.expires>=? AND t.confidence>=?
          AND (n.subject IN ('lost knowledge','infrastructure loss','hazard')
               OR (n.subject='public works' AND (n.headline LIKE '%fail%' OR n.headline LIKE '%collaps%' OR n.headline LIKE '%lost%' OR n.headline LIKE '%damag%' OR n.headline LIKE '%clos%'))
               OR n.headline LIKE '%lost%' OR n.headline LIKE '%failed%' OR n.headline LIKE '%collapsed%')
        ORDER BY t.received DESC,n.id DESC LIMIT 20''', (sid, year, min_confidence)).fetchall()


def opportunity_leads(db, sid, year, *, min_confidence=40):
    """Return unexpired exploration/discovery leads actually received by settlement `sid`."""
    return db.execute('''SELECT
        n.id,
        n.subject,
        n.headline,
        n.origin,
        t.received,
        t.confidence,
        t.hops
    FROM town_news t JOIN news_notices n ON n.id=t.notice
        WHERE t.settlement=? AND n.expires>=? AND t.confidence>=?
          AND n.subject IN ('discovery','exploration','lost knowledge','cultivation','upper realm','ascension')
        ORDER BY t.confidence DESC,t.received DESC,n.id DESC LIMIT 20''', (sid, year, min_confidence)).fetchall()


def step(world, year):
    """Step.

    Parameters: world, year.
    """
    publish(world.db, year)
    dispatch(world, year)


def inspect(db, sid, year, page=1):
    """Inspect.

    Parameters: db, sid, year, page.
    """
    if page < 1 or page > 1000000:
        raise ValueError('Invalid page')
    rows = db.execute('''SELECT
        n.id,
        n.subject,
        n.headline,
        n.origin,
        n.event,
        t.received,
        t.confidence,
        t.hops,
        n.expires,
        v.headline,
        v.mutation,
        v.parent,
        v.source_settlement
    FROM town_news t JOIN news_notices n ON n.id=t.notice
        LEFT JOIN rumor_versions v ON v.notice=t.notice AND v.settlement=t.settlement AND v.current=1
        WHERE t.settlement=? ORDER BY t.received DESC,n.id DESC LIMIT 31 OFFSET ?''',
                      (sid, (page - 1) * 30)).fetchall()
    if not rows:
        print('No public notices on this page.')
    for nid, subject, original, source, event, received, confidence, hops, expires, retold, mutation, parent, parent_town in rows[:30]:
        status = 'current' if expires >= year else 'archived'
        print(f'#{nid} {subject} | {retold or original} | from #{source} | received {received} '
              f'| confidence {confidence}/100 | hops {hops} | expires {expires} | {status}' +
              (f' | event #{event}' if event is not None else ''))
        if mutation and mutation != 'origin':
            print(f'  Retelling: {mutation}' +
                  (f' | source version #{parent} from town #{parent_town}' if parent else ''))
    if len(rows) > 30:
        print(f'More public notices on page {page+1}.')


def inspect_losses(db, sid, year=None):
    """Inspect losses.

    Parameters: db, sid, year.
    """
    if year is None:
        year = int(db.execute("SELECT value FROM meta WHERE key='year'").fetchone()[0])
    rows = local_loss_awareness(db, sid, year)
    if not rows:
        print(f'No active delivered loss notices for settlement #{sid}.')
        return
    for nid, subject, headline, origin, received, conf, hops in rows:
        print(f'#{nid} {subject} | {headline} | origin #{origin} | received {received} '
              f'| conf {conf}% | hops {hops}')


def inspect_leads(db, sid, year=None):
    """Inspect leads.

    Parameters: db, sid, year.
    """
    if year is None:
        year = int(db.execute("SELECT value FROM meta WHERE key='year'").fetchone()[0])
    rows = opportunity_leads(db, sid, year)
    if not rows:
        print(f'No active delivered opportunity leads for settlement #{sid}.')
        return
    for nid, subject, headline, origin, received, conf, hops in rows:
        print(f'#{nid} {subject} | {headline} | origin #{origin} | received {received} '
              f'| conf {conf}% | hops {hops}')
