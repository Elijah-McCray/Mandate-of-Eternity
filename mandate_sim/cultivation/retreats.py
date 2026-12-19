"""Supply, access and actual elapsed practice inside Dao seclusion."""

from mandate_sim.cultivation import ambient, conditions
from mandate_sim.runtime import reservations, scheduler
from mandate_sim.runtime.registry import page_rows
from mandate_sim.world.rules import get


SCHEMA = """
CREATE TABLE seclusion_plans(
    study INTEGER PRIMARY KEY REFERENCES secluded_studies(id),
    goal TEXT NOT NULL, technique INTEGER REFERENCES techniques(id),
    sponsor INTEGER REFERENCES organizations(id), booked INTEGER NOT NULL, max_end INTEGER NOT NULL,
    food INTEGER NOT NULL CHECK(food>0), used INTEGER NOT NULL DEFAULT 0,
    returned INTEGER NOT NULL DEFAULT 0, last_tick INTEGER NOT NULL,
    stopped INTEGER, reason TEXT, CHECK(used>=0 AND returned>=0 AND used+returned<=food),
    CHECK((stopped IS NULL)=(reason IS NULL)), CHECK(stopped IS NULL OR food=used+returned)
);
CREATE TABLE seclusion_periods(
    study INTEGER NOT NULL REFERENCES seclusion_plans(study), year INTEGER NOT NULL,
    from_tick INTEGER NOT NULL, to_tick INTEGER NOT NULL, field_version INTEGER NOT NULL,
    food INTEGER NOT NULL, requested INTEGER NOT NULL, received INTEGER NOT NULL,
    result TEXT NOT NULL, benefit INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY(study,year), CHECK(to_tick>from_tick), CHECK(received BETWEEN 0 AND requested)
);
CREATE TABLE seclusion_mail(
    study INTEGER NOT NULL REFERENCES secluded_studies(id), notice INTEGER NOT NULL REFERENCES news_notices(id),
    filed INTEGER NOT NULL, confidence INTEGER NOT NULL, expires INTEGER NOT NULL,
    closed INTEGER, disposition TEXT, PRIMARY KEY(study,notice),
    CHECK((closed IS NULL)=(disposition IS NULL))
);
"""


def vacancy(db, site, year):
    """Vacancy.

    Parameters: db, site, year.
    """
    row = db.execute("""SELECT f.condition,f.pollution,(SELECT count(*) FROM secluded_studies s
        WHERE s.settlement=f.site AND s.ended IS NULL) FROM field_sources f WHERE f.site=?""",
                     (site,)).fetchone()
    if not row or row[0] < 30 or row[1] >= 55:
        return 0
    return max(0, get(db, 'seclusion-places') * row[0] // 100 - row[2])


def book(db, study, person, home, year, duration, food, realm):
    """Book.

    Parameters: db, study, person, home, year, duration, food, realm.
    """
    method = db.execute("""SELECT
        k.technique,
        k.mastery
    FROM knowledge k JOIN techniques t ON t.id=k.technique
        JOIN people p ON p.id=k.person WHERE k.person=? AND k.mastery>=15
          AND (t.affinity IN (0,p.root) OR p.physique>0)
        ORDER BY k.mastery DESC,k.technique LIMIT 1""", (person,)).fetchone()
    sponsor = db.execute("""SELECT o.id FROM memberships m JOIN organizations o ON o.id=m.organization
        WHERE m.person=? AND o.kind='sect' AND o.home=? AND o.dissolved IS NULL ORDER BY o.id LIMIT 1""",
                         (person, home)).fetchone()
    if conditions.penalty(db, person, 'tonic haze') or conditions.penalty(db, person, 'discordant echo'):
        goal = 'purity'
    elif method and method[1] < 60:
        goal = 'mastery'
    elif realm >= 3 and sponsor and method:
        goal = 'sustained contemplation'
    else:
        goal = 'Dao insight'
    now = scheduler.year_tick(year)
    db.execute("""INSERT INTO seclusion_plans(study,goal,technique,sponsor,booked,max_end,food,last_tick)
        VALUES(?,?,?,?,?,?,?,?)""", (study, goal, method[0] if method else None,
                                     sponsor[0] if sponsor else None, now, year + duration + min(2, realm), food, now))


def supply(db, year):
    """Supply.

    Parameters: db, year.
    """
    tick = scheduler.year_tick(year)
    rows = db.execute("""SELECT d.id,d.person,d.settlement,d.finish,d.remaining,a.goal,a.technique,
        a.sponsor,a.max_end,a.food-a.used,a.last_tick,p.root,p.home,p.death,f.version,
        f.condition,f.pollution,s.shortage FROM secluded_studies d JOIN seclusion_plans a ON a.study=d.id
        JOIN people p ON p.id=d.person JOIN field_sources f ON f.site=d.settlement
        JOIN settlements s ON s.id=d.settlement WHERE d.ended IS NULL AND a.stopped IS NULL
        AND a.last_tick<? ORDER BY d.began,d.id""", (tick,)).fetchall()
    for row in rows:
        (study, person, site, finish, left, goal, method, sponsor, deadline, food, last, root, home,
         death, version, health, taint, shortage) = row
        reason = None
        if death is not None or home != site:
            reason = 'participant lost'
        elif food < 1:
            reason = 'provisions exhausted'
        elif shortage or health < 30 or taint >= 55:
            reason = 'site unsafe'
        elif db.execute("""SELECT 1 FROM illness_episodes WHERE person=? AND resolved IS NULL
                UNION ALL SELECT 1 FROM away_residents WHERE person=?""", (person, person)).fetchone():
            reason = 'personal interruption'
        elif method and not db.execute('SELECT 1 FROM knowledge WHERE person=? AND technique=?',
                                       (person, method)).fetchone():
            reason = 'method unavailable'
        elif sponsor and not db.execute("""SELECT 1 FROM organizations o JOIN memberships m
                ON m.organization=o.id WHERE o.id=? AND o.dissolved IS NULL AND m.person=? AND o.home=?""",
                                        (sponsor, person, site)).fetchone():
            reason = 'sponsor access ended'
        requested = 3 if goal == 'sustained contemplation' else 2
        received = 0
        spent = 0
        if not reason:
            received = ambient.draw(db, year, site, person, root, 'seclusion', str(study), requested,
                                    minimum=requested)
            spent = 1
            if received < requested:
                if finish < deadline and food > left and reservations.revise(
                        db, person, 'inner practice', 'seclusion', study, tick,
                        scheduler.year_tick(finish + 1), 'waiting for site qi'):
                    db.execute('UPDATE secluded_studies SET finish=finish+1 WHERE id=?', (study,))
                    reason = 'resting'
                else:
                    reason = 'insufficient site qi'
        db.execute("""INSERT INTO seclusion_periods(study,year,from_tick,to_tick,field_version,
            food,requested,received,result) VALUES(?,?,?,?,?,?,?,?,?)""",
                   (study, year, last, tick, version, spent, requested, received, reason or 'supplied'))
        db.execute('UPDATE seclusion_plans SET used=used+?,last_tick=? WHERE study=?',
                   (spent, tick, study))


def apply(db, study, person, year):
    """Apply.

    Parameters: db, study, person, year.
    """
    row = db.execute("""SELECT
        a.goal,
        a.technique,
        p.result
    FROM seclusion_plans a
        LEFT JOIN seclusion_periods p ON p.study=a.study AND p.year=? WHERE a.study=?""",
                     (year, study)).fetchone()
    if not row:
        return 'legacy commitment'
    goal, method, result = row
    if result != 'supplied':
        return result or 'missing supply period'
    benefit = 0
    if goal == 'purity':
        for family in ('tonic haze', 'discordant echo'):
            before = db.execute("""SELECT burden FROM spiritual_conditions
                WHERE person=? AND family=? AND ended IS NULL""", (person, family)).fetchone()
            if before:
                conditions.change(db, person, year, family, -6, 'seclusion',
                                  study, 'purifying contemplation')
                benefit += min(6, before[0])
    elif goal in ('mastery', 'sustained contemplation') and method:
        prior = db.execute('SELECT mastery FROM knowledge WHERE person=? AND technique=?',
                           (person, method)).fetchone()
        if not prior:
            return 'method lost during seclusion'
        benefit = min(100 - prior[0], 3 if goal == 'mastery' else 1)
        db.execute('UPDATE knowledge SET mastery=mastery+? WHERE person=? AND technique=?',
                   (benefit, person, method))
    db.execute('UPDATE seclusion_periods SET benefit=? WHERE study=? AND year=?',
               (benefit, study, year))
    return result


def file_notices(db, year):
    """File notices.

    Parameters: db, year.
    """
    db.execute("""INSERT OR IGNORE INTO seclusion_mail(study,notice,filed,confidence,expires)
        SELECT d.id,n.id,?,t.confidence,n.expires FROM secluded_studies d
        JOIN town_news t ON t.settlement=d.settlement JOIN news_notices n ON n.id=t.notice
        JOIN events e ON e.id=n.event JOIN relationships r ON r.target=e.person AND r.actor=d.person
        WHERE d.ended IS NULL AND n.subject='obituary' AND r.affection>=65 AND t.received=?
          AND n.expires>=? AND NOT EXISTS(SELECT 1 FROM personal_evidence b
              WHERE b.event=e.id AND b.observer=d.person AND b.topic='death')""", (year, year, year))
    db.execute("""UPDATE seclusion_mail SET closed=?,disposition='expired'
        WHERE closed IS NULL AND expires<?""", (year, year))


def close(db, study, person, year, reason):
    """Close.

    Parameters: db, study, person, year, reason.
    """
    from mandate_sim.society import beliefs

    row = db.execute("""SELECT d.settlement,a.food-a.used FROM seclusion_plans a
        JOIN secluded_studies d ON d.id=a.study WHERE a.study=? AND a.stopped IS NULL""",
                     (study,)).fetchone()
    if row:
        site, surplus = row
        db.execute('UPDATE settlements SET food=food+? WHERE id=?', (surplus, site))
        db.execute('UPDATE seclusion_plans SET returned=?,stopped=?,reason=? WHERE study=?',
                   (surplus, scheduler.year_tick(year), reason, study))
    mail = db.execute("""SELECT m.notice,n.event,e.person,m.filed,m.confidence,p.realm,p.death,
        p.home=d.settlement,m.expires FROM seclusion_mail m JOIN news_notices n ON n.id=m.notice
        JOIN events e ON e.id=n.event JOIN secluded_studies d ON d.id=m.study
        JOIN people p ON p.id=d.person WHERE m.study=? AND m.closed IS NULL ORDER BY m.notice""",
                      (study,)).fetchall()
    for notice, event, lost, arrived, confidence, realm, death, present, expires in mail:
        state = 'expired' if expires < year else 'uncollected'
        if death is None and present and expires >= year and not db.execute(
                'SELECT 1 FROM away_residents WHERE person=?', (person,)).fetchone():
            learned = beliefs.hear_report(db, year, notice, event, lost,
                                          person, confidence, realm, arrived)
            state = 'read' if learned else 'already known'
        db.execute('UPDATE seclusion_mail SET closed=?,disposition=? WHERE study=? AND notice=?',
                   (year, state, study, notice))


def inspect(db, person, page=1):
    """Inspect.

    Parameters: db, person, page.
    """
    for row in page_rows(db, """SELECT d.id,d.settlement,d.way,d.began,d.finish,d.outcome,
        a.goal,a.technique,a.sponsor,a.food,a.used,a.returned,a.reason,a.last_tick,a.max_end
        FROM secluded_studies d LEFT JOIN seclusion_plans a ON a.study=d.id WHERE d.person=?
        ORDER BY d.began DESC,d.id DESC""", (person,), page):
        study, site, way, start, finish, outcome, goal, method, sponsor, food, used, refund, reason, tick, deadline = row
        print(f'Study #{study} | site #{site} | {way} | {start}-{finish} | {outcome or "in progress"}')
        if goal:
            print(f'  {goal} | method {method or "-"} | sponsor {sponsor or "-"} | latest end {deadline}')
            print(
                f'  Food {food} | consumed {used} | returned {refund} | tick {tick} | {reason or "active"}')
        for state, total in db.execute("""SELECT coalesce(disposition,'held'),count(*)
                FROM seclusion_mail WHERE study=? GROUP BY disposition ORDER BY disposition""", (study,)):
            print(f'  Filed notices | {state} {total}')


def periods(db, study, page=1):
    """Periods.

    Parameters: db, study, page.
    """
    for row in page_rows(db, """SELECT year,from_tick,to_tick,field_version,food,requested,received,
        result,benefit FROM seclusion_periods WHERE study=? ORDER BY year DESC""", (study,), page):
        year, start, finish, version, food, asked, granted, result, benefit = row
        print(f'{year} | ticks {start}-{finish} | field v{version} | food {food} | qi {granted}/{asked}')
        print(f'  {result} | goal benefit {benefit}')
