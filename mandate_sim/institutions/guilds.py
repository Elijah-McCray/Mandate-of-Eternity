"""Professional guilds, certifications, and member-funded workshop grants."""

from mandate_sim.world.civilization import record
from mandate_sim.institutions import credential_recognition


SCHEMA = """
CREATE TABLE guilds(
    id INTEGER PRIMARY KEY, settlement INTEGER NOT NULL REFERENCES settlements(id), profession TEXT NOT NULL,
    founder INTEGER NOT NULL REFERENCES people(id), leader INTEGER NOT NULL REFERENCES people(id),
    formed INTEGER NOT NULL, closed INTEGER, treasury INTEGER NOT NULL DEFAULT 0 CHECK(treasury>=0)
);
CREATE UNIQUE INDEX local_trade_guild ON guilds(settlement,profession) WHERE closed IS NULL;
CREATE TABLE guild_members(
    guild INTEGER NOT NULL REFERENCES guilds(id), person INTEGER NOT NULL REFERENCES people(id),
    joined INTEGER NOT NULL, left INTEGER, standing INTEGER NOT NULL CHECK(standing BETWEEN 0 AND 100),
    PRIMARY KEY(guild,person,joined)
);
CREATE UNIQUE INDEX working_guild_member ON guild_members(person) WHERE left IS NULL;
CREATE INDEX guild_working_members ON guild_members(guild,person) WHERE left IS NULL;
CREATE TABLE guild_certifications(
    guild INTEGER NOT NULL REFERENCES guilds(id), person INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL, merit INTEGER NOT NULL CHECK(merit BETWEEN 0 AND 100),
    profession TEXT NOT NULL, PRIMARY KEY(guild,person)
);
CREATE INDEX certifications_by_person ON guild_certifications(person,year);
CREATE TABLE guild_grants(
    guild INTEGER NOT NULL REFERENCES guilds(id), shop INTEGER NOT NULL REFERENCES artisan_shops(id),
    year INTEGER NOT NULL, coins INTEGER NOT NULL CHECK(coins>0), capacity INTEGER NOT NULL CHECK(capacity>0),
    PRIMARY KEY(guild,shop,year)
);
"""


def found(db, year):
    """Found.

    Parameters: db, year.
    """
    for sid, population, policy in db.execute('''SELECT
        s.id,
        s.population,
        c.policy
    FROM settlements s JOIN councils c ON c.settlement=s.id
        WHERE s.population>=100 AND s.shortage=0 AND (s.id+?)%4=0 ORDER BY s.id''', (year,)).fetchall():
        possible = db.execute('''SELECT f.profession,count(*) FROM people p JOIN professions f ON f.person=p.id
            WHERE p.home=? AND p.death IS NULL AND ?-p.birth BETWEEN 24 AND 67 AND f.qualified=1
              AND f.profession IN ('artisan','merchant','healer','scribe')
              AND NOT EXISTS (SELECT 1 FROM guilds g WHERE g.settlement=p.home
                  AND g.profession=f.profession AND g.closed IS NULL)
            GROUP BY f.profession HAVING count(*)>=3 ORDER BY count(*) DESC,f.profession''', (sid, year)).fetchall()
        if not possible:
            continue
        preferred = {'workshops': 'artisan', 'roads': 'merchant',
                     'clinics': 'healer', 'granaries': 'scribe'}[policy]
        profession = max(possible, key=lambda row: (
            row[1] + (3 if row[0] == preferred else 0), row[0]))[0]
        selected = select_members(db, sid, profession, year, 1)
        if not selected:
            continue
        pid, aptitude = selected[0]
        identity = db.execute('''INSERT INTO guilds(settlement,profession,founder,leader,formed)
            VALUES(?,?,?,?,?)''', (sid, profession, pid, pid, year)).lastrowid
        db.execute('INSERT INTO guild_members VALUES(?,?,?,NULL,?)',
                   (identity, pid, year, aptitude))
        record(db, year, 'guild_founded', pid,
               f'Founded {profession} guild #{identity} in settlement #{sid}')


def select_members(db, sid, profession, year, limit):
    """Select members.

    Parameters: db, sid, profession, year, limit.
    """
    return db.execute('''SELECT p.id,min(100,40+f.qualified*12+p.loyalty/4+p.comprehension/7)
        FROM people p JOIN professions f ON f.person=p.id WHERE p.home=? AND p.death IS NULL
          AND ?-p.birth BETWEEN 22 AND 68 AND f.profession=? AND f.qualified=1
          AND NOT EXISTS (SELECT 1 FROM guild_members m WHERE m.person=p.id AND m.left IS NULL)
          AND NOT EXISTS (SELECT 1 FROM guild_credential_reviews q WHERE q.person=p.id AND q.settled IS NULL)
        ORDER BY p.loyalty+p.comprehension DESC,p.id LIMIT ?''', (sid, year, profession, limit)).fetchall()


def cleanup(db, year):
    """Cleanup.

    Parameters: db, year.
    """
    db.execute('''UPDATE guild_members SET left=? WHERE left IS NULL AND EXISTS (
        SELECT 1 FROM people p JOIN guilds g ON g.id=guild_members.guild
        WHERE p.id=guild_members.person AND (p.death IS NOT NULL OR p.home<>g.settlement OR ?-p.birth>75)
    )''', (year, year))
    for identity, sid, leader, treasury in db.execute('''SELECT
        g.id,
        g.settlement,
        g.leader,
        g.treasury
    FROM guilds g WHERE g.closed IS NULL AND NOT EXISTS (
            SELECT 1 FROM guild_members m WHERE m.guild=g.id AND m.person=g.leader AND m.left IS NULL)
        ORDER BY g.id''').fetchall():
        heir = db.execute('''SELECT person FROM guild_members WHERE guild=? AND left IS NULL
            ORDER BY standing DESC,joined,person LIMIT 1''', (identity,)).fetchone()
        if heir:
            db.execute('UPDATE guilds SET leader=? WHERE id=?', (heir[0], identity))
            record(db, year, 'guild_succession', heir[0], f'Took charge of guild #{identity}')
        else:
            db.execute('UPDATE guilds SET closed=?,treasury=0 WHERE id=?', (year, identity))
            db.execute(
                'UPDATE settlement_economy SET treasury=treasury+? WHERE settlement=?', (treasury, sid))
            record(db, year, 'guild_closed', leader, f'Guild #{identity} closed')


def recruit(db, year):
    """Recruit.

    Parameters: db, year.
    """
    for identity, home, profession in db.execute('SELECT id,settlement,profession FROM guilds WHERE closed IS NULL ORDER BY id').fetchall():
        if (identity + year) % 2:
            continue
        new = select_members(db, home, profession, year, 4)
        db.executemany('INSERT INTO guild_members VALUES(?,?,?,NULL,?)',
                       ((identity, pid, year, standing) for pid, standing in new))


def credentials(db, year):
    """Credentials.

    Parameters: db, year.
    """
    db.execute('''UPDATE guild_members AS m SET standing=min(100,standing+CASE WHEN
        EXISTS (SELECT 1 FROM artisan_shops s WHERE s.owner=m.person AND s.closed IS NULL)
        OR EXISTS (SELECT 1 FROM schools k WHERE k.head=m.person AND k.closed IS NULL)
        THEN 4 ELSE 2 END) WHERE m.left IS NULL AND m.joined<?''', (year,))
    decisions = db.execute('''INSERT OR IGNORE INTO guild_certifications
        SELECT m.guild,m.person,?,m.standing,g.profession FROM guild_members m
        JOIN guilds g ON g.id=m.guild WHERE m.left IS NULL AND m.joined<=? AND m.standing>=74
        RETURNING guild,person,profession''', (year, year - 3)).fetchall()
    for guild, pid, profession in decisions:
        record(db, year, 'guild_certified', pid, f'Certified as {profession} by guild #{guild}')


def capital(db, year):
    """Capital.

    Parameters: db, year.
    """
    for guild, sid, profession, treasury in db.execute('''SELECT
        id,
        settlement,
        profession,
        treasury
    FROM guilds
        WHERE closed IS NULL ORDER BY id''').fetchall():
        member_count = db.execute('SELECT count(*) FROM guild_members WHERE guild=? AND left IS NULL',
                                  (guild,)).fetchone()[0]
        contribution = min(7, member_count // 3)
        paid = db.execute('''UPDATE settlement_economy SET treasury=treasury-?
            WHERE settlement=? AND treasury>=?''', (contribution, sid, contribution)).rowcount
        if paid:
            treasury += contribution
            db.execute('UPDATE guilds SET treasury=treasury+? WHERE id=?', (contribution, guild))
        if profession != 'artisan' or treasury < 17 or (year + guild) % 3:
            continue
        shop = db.execute('''SELECT
            s.id,
            s.owner
        FROM artisan_shops s JOIN guild_members m ON m.person=s.owner
            WHERE s.settlement=? AND s.closed IS NULL AND m.guild=? AND m.left IS NULL AND s.capacity<9
              AND NOT EXISTS (SELECT 1 FROM guild_grants r WHERE r.shop=s.id AND r.year>?)
            ORDER BY s.capacity,s.id LIMIT 1''', (sid, guild, year - 6)).fetchone()
        if shop:
            db.execute('UPDATE guilds SET treasury=treasury-15 WHERE id=?', (guild,))
            db.execute('UPDATE artisan_shops SET capacity=capacity+1 WHERE id=?', (shop[0],))
            db.execute('INSERT INTO guild_grants VALUES(?,?,?,15,1)', (guild, shop[0], year))
            record(db, year, 'guild_grant',
                   shop[1], f'Guild #{guild} funded an expansion of workshop #{shop[0]}')


def step(db, year):
    """Step.

    Parameters: db, year.
    """
    cleanup(db, year)
    found(db, year)
    credential_recognition.step(db, year)
    recruit(db, year)
    credentials(db, year)
    capital(db, year)


def inspect(db, sid):
    """Inspect.

    Parameters: db, sid.
    """
    for identity, trade, leader, formed, balance, closed, members in db.execute('''SELECT g.id,g.profession,g.leader,
        g.formed,g.treasury,g.closed,(SELECT count(*) FROM guild_members m WHERE m.guild=g.id AND m.left IS NULL)
        FROM guilds g WHERE g.settlement=? ORDER BY g.formed DESC,g.id DESC LIMIT 24''', (sid,)):
        print(f'Guild #{identity} {trade} | led by #{leader} | formed {formed} | {members} members | funds {balance}' +
              (f' | closed {closed}' if closed is not None else ''))
