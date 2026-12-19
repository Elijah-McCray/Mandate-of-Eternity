"""Voluntary guild agreements for locally recognized process designs."""

from mandate_sim.world.civilization import record
from mandate_sim.economy import labor_capacity

SCHEMA = """
CREATE TABLE design_rights(
    design INTEGER PRIMARY KEY REFERENCES process_designs(id), author INTEGER NOT NULL REFERENCES people(id),
    guild INTEGER NOT NULL REFERENCES guilds(id), opened INTEGER NOT NULL, expires INTEGER NOT NULL,
    fee INTEGER NOT NULL CHECK(fee>0)
);
CREATE TABLE design_recognitions(
    design INTEGER NOT NULL REFERENCES design_rights(design), guild INTEGER NOT NULL REFERENCES guilds(id),
    agreed INTEGER NOT NULL, PRIMARY KEY(design,guild)
);
CREATE TABLE design_licenses(
    design INTEGER NOT NULL, guild INTEGER NOT NULL, began INTEGER NOT NULL, expires INTEGER NOT NULL,
    fee INTEGER NOT NULL CHECK(fee>0), recipient INTEGER REFERENCES people(id),
    PRIMARY KEY(design,guild,began), FOREIGN KEY(design,guild) REFERENCES design_recognitions(design,guild),
    CHECK(expires>began)
);
"""

AUTHORIZATION_SCHEMA = """
CREATE TABLE production_authorizations(
    work INTEGER PRIMARY KEY REFERENCES production_orders(work), design INTEGER NOT NULL REFERENCES process_designs(id),
    operator INTEGER NOT NULL REFERENCES people(id), guild INTEGER REFERENCES guilds(id),
    license_begin INTEGER, granted INTEGER NOT NULL,
    basis TEXT NOT NULL CHECK(basis IN ('unrestricted','owner guild','licensed')),
    CHECK((basis='licensed')=(license_begin IS NOT NULL)),
    FOREIGN KEY(design,guild,license_begin) REFERENCES design_licenses(design,guild,began)
);
"""


def register(db, year):
    """Register.

    Parameters: db, year.
    """
    rows = db.execute('''SELECT
        d.id,
        d.designer,
        g.id
    FROM process_designs d
        JOIN guild_members m ON m.person=d.designer AND m.left IS NULL
        JOIN guilds g ON g.id=m.guild AND g.closed IS NULL JOIN people p ON p.id=d.designer
        WHERE d.revision>1 AND d.year<=? AND p.death IS NULL AND p.loyalty>=45
        AND NOT EXISTS(SELECT 1 FROM design_rights r WHERE r.design=d.id) ORDER BY d.id''', (year,)).fetchall()
    for design, author, guild in rows:
        db.execute('INSERT INTO design_rights VALUES(?,?,?,?,?,?)',
                   (design, author, guild, year, year + 12, 4))
        record(db, year, 'design_rights_registered', author,
               f'Guild #{guild} registered terms for design #{design}')


def negotiate(db, year):
    """Negotiate.

    Parameters: db, year.
    """
    rows = db.execute('''SELECT
        r.design,
        r.author,
        r.guild,
        r.fee,
        a.settlement,
        a.profession,
        b.id,
        b.settlement,
        b.treasury,
        b.leader,
        k.trust
    FROM design_rights r JOIN guilds a ON a.id=r.guild
        JOIN guilds b ON b.profession=a.profession AND b.id<>a.id AND b.closed IS NULL
        JOIN regional_relations k ON k.first=min(a.settlement,b.settlement)
          AND k.second=max(a.settlement,b.settlement) AND k.pact_since IS NOT NULL
        WHERE r.expires>? AND a.closed IS NULL ORDER BY r.design,b.id''', (year,)).fetchall()
    for design, author, owner, fee, origin, trade, guild, town, funds, leader, trust in rows:
        if trust < 60:
            continue
        if not labor_capacity.service_slots(db, year, [leader], 'guild administration', 8):
            continue
        db.execute('INSERT OR IGNORE INTO design_recognitions VALUES(?,?,?)', (design, guild, year))
        if db.execute('''SELECT 1 FROM design_licenses WHERE design=? AND guild=? AND expires>?''',
                      (design, guild, year)).fetchone():
            continue
        if not db.execute('UPDATE guilds SET treasury=treasury-? WHERE id=? AND treasury>=?',
                          (fee, guild, fee)).rowcount:
            continue
        alive = db.execute('SELECT death FROM people WHERE id=?', (author,)).fetchone()
        recipient = author if alive and alive[0] is None else None
        if recipient:
            db.execute('''INSERT INTO personal_savings VALUES(?,?) ON CONFLICT(person)
                DO UPDATE SET amount=personal_savings.amount+excluded.amount''', (recipient, fee))
        else:
            db.execute('UPDATE guilds SET treasury=treasury+? WHERE id=?', (fee, owner))
        db.execute('INSERT INTO design_licenses VALUES(?,?,?,?,?,?)',
                   (design, guild, year, year + 5, fee, recipient))
        labor_capacity.record_service(db, year, leader, 'guild administration',
                                      'design license', design * 100000 + guild)
        record(db, year, 'design_licensed', recipient,
               f'Guild #{guild} licensed design #{design} for {fee} coins')


def permits(db, design, person, year):
    """Permits.

    Parameters: db, design, person, year.
    """
    row = db.execute('''SELECT m.guild FROM guild_members m JOIN design_recognitions r ON r.guild=m.guild
        JOIN design_rights d ON d.design=r.design WHERE m.person=? AND m.left IS NULL
        AND r.design=? AND d.expires>?''', (person, design, year)).fetchone()
    if not row:
        return True
    return db.execute('''SELECT 1 FROM design_licenses WHERE design=? AND guild=? AND expires>?''',
                      (design, row[0], year)).fetchone() is not None


def authorize(db, work, design, person, year):
    """Authorize.

    Parameters: db, work, design, person, year.
    """
    guild = db.execute("""SELECT m.guild FROM guild_members m JOIN guilds g ON g.id=m.guild
        WHERE m.person=? AND m.left IS NULL AND g.closed IS NULL ORDER BY m.guild LIMIT 1""",
                       (person,)).fetchone()
    guild = guild[0] if guild else None
    rights = db.execute('SELECT guild FROM design_rights WHERE design=? AND expires>?',
                        (design, year)).fetchone()
    basis = 'unrestricted'
    license_begin = None
    if rights and guild == rights[0]:
        basis = 'owner guild'
    elif rights and guild is not None and db.execute("""SELECT 1 FROM design_recognitions
        WHERE design=? AND guild=?""", (design, guild)).fetchone():
        license = db.execute("""SELECT began FROM design_licenses WHERE design=? AND guild=?
            AND began<=? AND expires>? ORDER BY began DESC LIMIT 1""", (design, guild, year, year)).fetchone()
        if not license:
            raise ValueError('No valid license for this commission')
        license_begin = license[0]
        basis = 'licensed'
    db.execute('INSERT INTO production_authorizations VALUES(?,?,?,?,?,?,?)',
               (work, design, person, guild, license_begin, year, basis))


def inspect_work(db, work):
    """Inspect work.

    Parameters: db, work.
    """
    row = db.execute("""SELECT
        design,
        operator,
        guild,
        license_begin,
        granted,
        basis
    FROM production_authorizations WHERE work=?""", (work,)).fetchone()
    if not row:
        print('No authorization snapshot recorded for this work.')
        return
    print(f'Work #{work} | design #{row[0]} | operator #{row[1]} | guild {row[2]}'
          f' | {row[5]} since {row[4]}' + (f' | license {row[3]}' if row[3] is not None else ''))


def step(db, year):
    """Step.

    Parameters: db, year.
    """
    register(db, year)
    negotiate(db, year)


def inspect(db, design, page=1):
    """Inspect.

    Parameters: db, design, page.
    """
    if not 1 <= page <= 1000000:
        raise ValueError('Invalid page')
    row = db.execute(
        'SELECT author,guild,opened,expires,fee FROM design_rights WHERE design=?', (design,)).fetchone()
    if not row:
        print('No registered rights for this design.')
        return
    print(
        f'Design #{design} | author #{row[0]} | guild #{row[1]} | {row[2]} to {row[3]} | fee {row[4]}')
    for guild, began, expires, fee, recipient in db.execute('''SELECT
        guild,
        began,
        expires,
        fee,
        recipient
    FROM design_licenses WHERE design=? ORDER BY began DESC,guild LIMIT 15 OFFSET ?''', (design, (page - 1) * 15)):
        print(f'Guild #{guild} | {began} to {expires} | {fee} coins | recipient {recipient or "guild"}')
