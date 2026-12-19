"""Guild scholarships that help educated apprentices complete vocational training."""

from mandate_sim.world.civilization import record


SCHEMA = """
CREATE TABLE guild_training_grants(
    student INTEGER PRIMARY KEY REFERENCES apprenticeships(student),
    guild INTEGER NOT NULL REFERENCES guilds(id), awarded INTEGER NOT NULL,
    entitlement INTEGER NOT NULL CHECK(entitlement>0),
    paid INTEGER NOT NULL DEFAULT 0 CHECK(paid BETWEEN 0 AND entitlement),
    ended INTEGER, outcome TEXT CHECK(outcome IN ('qualified','interrupted','guild closed')),
    CHECK((ended IS NULL)=(outcome IS NULL))
);
CREATE INDEX guild_training_by_sponsor ON guild_training_grants(guild,awarded);
CREATE INDEX open_guild_training ON guild_training_grants(guild,student) WHERE ended IS NULL;
CREATE TABLE guild_training_payments(
    student INTEGER NOT NULL REFERENCES guild_training_grants(student), year INTEGER NOT NULL,
    amount INTEGER NOT NULL CHECK(amount>0),
    PRIMARY KEY(student,year)
);
"""


CURRICULUM = {'artisan': 'natural studies', 'merchant': 'accounts',
              'healer': 'medicine', 'scribe': 'letters'}


def nominees(db, guild, town, profession, year):
    """Nominees.

    Parameters: db, guild, town, profession, year.
    """
    return db.execute('''SELECT
        a.student,
        p.literacy,
        p.focus
    FROM apprenticeships a
        JOIN people s ON s.id=a.student JOIN academic_profiles p ON p.person=s.id
        JOIN guild_members m ON m.person=a.mentor AND m.guild=? AND m.left IS NULL
        LEFT JOIN household_members n ON n.person=a.student AND n.departed IS NULL
        LEFT JOIN households h ON h.id=n.household
        WHERE a.settlement=? AND a.profession=? AND a.started BETWEEN ?-2 AND ?
          AND a.ended IS NULL AND s.death IS NULL AND s.home=? AND p.literacy>=40
          AND NOT EXISTS (SELECT 1 FROM guild_training_grants t WHERE t.student=a.student)
        ORDER BY (p.focus=?) DESC,coalesce(h.savings,0),p.literacy DESC,a.student LIMIT 8''',
                      (guild, town, profession, year, year, town, CURRICULUM.get(profession, ''))).fetchall()


def award(db, year):
    """Award.

    Parameters: db, year.
    """
    guilds = db.execute('''SELECT
        g.id,
        g.settlement,
        g.profession
    FROM guilds g
        JOIN settlements s ON s.id=g.settlement
        WHERE g.closed IS NULL AND g.treasury>=15 AND s.shortage=0
          AND (SELECT count(*) FROM guild_training_grants q WHERE q.guild=g.id AND q.ended IS NULL)<2
          AND NOT EXISTS (SELECT 1 FROM guild_training_grants q WHERE q.guild=g.id AND q.awarded=?)
        ORDER BY g.id''', (year,)).fetchall()
    for guild, town, profession in guilds:
        chosen = nominees(db, guild, town, profession, year)
        if not chosen:
            continue
        student, literacy, focus = chosen[0]
        entitlement = 8 + 2 * (focus == CURRICULUM.get(profession)) + min(3, (literacy - 40) // 15)
        db.execute('INSERT INTO guild_training_grants(student,guild,awarded,entitlement) VALUES(?,?,?,?)',
                   (student, guild, year, entitlement))
        record(db, year, 'guild_training_grant', student,
               f'Guild #{guild} awarded up to {entitlement} for training as {profession}')


def payment(db, year, guild, student, amount):
    """Payment.

    Parameters: db, year, guild, student, amount.
    """
    if not db.execute('''UPDATE guilds SET treasury=treasury-?
        WHERE id=? AND closed IS NULL AND treasury>=?''', (amount, guild, amount + 5)).rowcount:
        return
    db.execute('''INSERT INTO personal_savings(person,amount) VALUES(?,?)
        ON CONFLICT(person) DO UPDATE SET amount=amount+excluded.amount''', (student, amount))
    db.execute('INSERT INTO guild_training_payments VALUES(?,?,?)', (student, year, amount))
    db.execute('UPDATE guild_training_grants SET paid=paid+? WHERE student=?', (amount, student))


def service(db, year):
    """Service.

    Parameters: db, year.
    """
    grants = db.execute('''SELECT q.student,q.guild,q.entitlement-q.paid,a.result,g.closed,s.shortage,p.death
        FROM guild_training_grants q JOIN apprenticeships a ON a.student=q.student
        JOIN people p ON p.id=q.student JOIN guilds g ON g.id=q.guild
        JOIN settlements s ON s.id=g.settlement WHERE q.ended IS NULL AND NOT EXISTS (
            SELECT 1 FROM guild_training_payments x WHERE x.student=q.student AND x.year=?)
        ORDER BY q.awarded,q.student''', (year,)).fetchall()
    for student, guild, remaining, result, closed, shortage, death in grants:
        outcome = result
        if death is not None:
            outcome = 'interrupted'
        elif closed is not None:
            outcome = 'guild closed'
        if remaining and outcome not in ('interrupted', 'guild closed') and not shortage:
            payment(db, year, guild, student, remaining if outcome ==
                    'qualified' else min(4, remaining))
        if outcome is not None:
            db.execute('UPDATE guild_training_grants SET ended=?,outcome=? WHERE student=?',
                       (year, outcome, student))
            record(db, year, 'guild_training_closed', student,
                   f'Guild #{guild} training grant closed: {outcome}')


def step(db, year):
    """Step.

    Parameters: db, year.
    """
    award(db, year)
    service(db, year)


def inspect(db, guild):
    """Inspect.

    Parameters: db, guild.
    """
    for student, awarded, entitlement, paid, outcome in db.execute('''SELECT
        student,
        awarded,
        entitlement,
        paid,
        outcome
    FROM guild_training_grants WHERE guild=? ORDER BY awarded DESC,student LIMIT 20''', (guild,)):
        print(
            f'Student #{student} | year {awarded} | {paid}/{entitlement} paid | {outcome or "in training"}')
