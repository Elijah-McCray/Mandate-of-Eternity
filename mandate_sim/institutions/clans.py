"""Clan branches, stewardship, and mutual aid across related households."""

from mandate_sim.world.civilization import record


SCHEMA = """
CREATE TABLE clan_treasuries(
    clan INTEGER PRIMARY KEY REFERENCES organizations(id),
    balance INTEGER NOT NULL DEFAULT 0 CHECK(balance>=0), last_year INTEGER NOT NULL
);
CREATE TABLE clan_branches(
    id INTEGER PRIMARY KEY, clan INTEGER NOT NULL REFERENCES organizations(id),
    home INTEGER NOT NULL REFERENCES settlements(id), founder INTEGER NOT NULL REFERENCES people(id),
    steward INTEGER REFERENCES people(id), founded INTEGER NOT NULL, dissolved INTEGER
);
CREATE UNIQUE INDEX active_clan_branch ON clan_branches(clan,home) WHERE dissolved IS NULL;
CREATE INDEX branches_by_clan ON clan_branches(clan,founded);
CREATE TABLE clan_aid(
    clan INTEGER NOT NULL REFERENCES organizations(id), household INTEGER NOT NULL REFERENCES households(id),
    year INTEGER NOT NULL, amount INTEGER NOT NULL CHECK(amount>0),
    PRIMARY KEY(clan,household,year)
);
CREATE TABLE clan_dues(
    clan INTEGER NOT NULL REFERENCES organizations(id), household INTEGER NOT NULL REFERENCES households(id),
    year INTEGER NOT NULL, amount INTEGER NOT NULL CHECK(amount>0),
    PRIMARY KEY(clan,household,year)
);
CREATE TABLE clan_accounts(
    clan INTEGER NOT NULL REFERENCES organizations(id), year INTEGER NOT NULL,
    balance INTEGER NOT NULL CHECK(balance>=0), dues INTEGER NOT NULL, aid INTEGER NOT NULL,
    PRIMARY KEY(clan,year)
);
"""


def register(db, year):
    """Register.

    Parameters: db, year.
    """
    db.execute('''INSERT OR IGNORE INTO clan_treasuries(clan,last_year)
        SELECT id,? FROM organizations WHERE kind='clan' AND dissolved IS NULL''', (year,))


def eligible_steward(db, clan, home, year):
    """Eligible steward.

    Parameters: db, clan, home, year.
    """
    return db.execute('''SELECT p.id FROM memberships m JOIN people p ON p.id=m.person
        WHERE m.organization=? AND p.home=? AND p.death IS NULL AND ?-p.birth>=20
        ORDER BY p.loyalty DESC,p.ambition DESC,m.joined,p.id LIMIT 1''', (clan, home, year)).fetchone()


def update_branches(db, year):
    """Update branches.

    Parameters: db, year.
    """
    rows = db.execute('''SELECT
        b.id,
        b.clan,
        b.home,
        b.steward
    FROM clan_branches b
        LEFT JOIN people p ON p.id=b.steward JOIN organizations o ON o.id=b.clan
        WHERE b.dissolved IS NULL AND (b.steward IS NULL OR p.death IS NOT NULL OR p.home<>b.home
            OR o.dissolved IS NOT NULL) ORDER BY b.id''').fetchall()
    for branch, clan, home, old in rows:
        steward = eligible_steward(db, clan, home, year)
        if steward:
            db.execute('UPDATE clan_branches SET steward=? WHERE id=?', (steward[0], branch))
            record(db, year, 'clan_branch_succession',
                   steward[0], f'Became steward of clan branch #{branch}')
        else:
            db.execute('UPDATE clan_branches SET dissolved=?,steward=NULL WHERE id=?', (year, branch))
            record(db, year, 'clan_branch_closed', old,
                   f'Clan branch #{branch} closed in settlement #{home}')


def open_branches(db, year):
    """Open branches.

    Parameters: db, year.
    """
    for clan, home, members in db.execute('''SELECT m.organization,p.home,count(*) FROM memberships m
        JOIN people p ON p.id=m.person JOIN organizations o ON o.id=m.organization
        WHERE m.kind='clan' AND o.dissolved IS NULL AND p.home<>o.home AND p.death IS NULL
          AND NOT EXISTS (SELECT 1 FROM clan_branches b WHERE b.clan=o.id AND b.home=p.home AND b.dissolved IS NULL)
        GROUP BY m.organization,p.home HAVING count(*)>=4 ORDER BY m.organization,p.home''').fetchall():
        steward = eligible_steward(db, clan, home, year)
        if steward is None:
            continue
        branch = db.execute('''INSERT INTO clan_branches(clan,home,founder,steward,founded)
            VALUES(?,?,?,?,?)''', (clan, home, steward[0], steward[0], year)).lastrowid
        record(db, year, 'clan_branch_founded', steward[0],
               f'Established branch #{branch} of clan #{clan} in settlement #{home} with {members} members')


def activity_roster(db):
    """Activity roster.

    Parameters: db.
    """
    db.execute('''CREATE TEMP TABLE IF NOT EXISTS clan_household_roster(
        household INTEGER PRIMARY KEY, clan INTEGER, home INTEGER, residents INTEGER, children INTEGER
    )''')
    db.execute('DELETE FROM clan_household_roster')
    db.execute('''INSERT INTO clan_household_roster
        SELECT h.id,coalesce(f.organization,p.organization),h.home,count(m.person),sum(m.role='child')
        FROM households h JOIN household_members m ON m.household=h.id AND m.departed IS NULL
        LEFT JOIN memberships f ON f.person=h.founder AND f.kind='clan'
        LEFT JOIN memberships p ON p.person=h.partner AND p.kind='clan'
        JOIN organizations o ON o.id=coalesce(f.organization,p.organization)
        WHERE h.dissolved IS NULL AND o.dissolved IS NULL GROUP BY h.id''')


def collect_dues(db, year):
    """Collect dues.

    Parameters: db, year.
    """
    db.execute('''INSERT INTO clan_dues
        SELECT r.clan,h.id,?,min(4,h.savings/20) FROM clan_household_roster r
        JOIN households h ON h.id=r.household JOIN settlements s ON s.id=r.home
        WHERE h.savings>=20 AND s.shortage=0 ORDER BY h.id''', (year,))
    db.execute('''UPDATE households SET savings=savings-p.amount FROM clan_dues p
        WHERE p.year=? AND p.household=households.id''', (year,))
    db.execute('''WITH totals AS (
        SELECT clan,sum(amount) amount FROM clan_dues WHERE year=? GROUP BY clan
    ) UPDATE clan_treasuries SET balance=balance+t.amount FROM totals t WHERE clan_treasuries.clan=t.clan''',
               (year,))


def distribute_aid(db, year):
    """Distribute aid.

    Parameters: db, year.
    """
    hardship = db.execute('''SELECT
        r.clan,
        h.id,
        h.steward,
        r.children,
        r.residents,
        h.savings,
        s.shortage
    FROM clan_household_roster r JOIN households h ON h.id=r.household JOIN settlements s ON s.id=r.home
        JOIN clan_treasuries t ON t.clan=r.clan
        WHERE h.savings<=4 AND r.children>0 AND t.balance>0
          AND (s.shortage>0 OR ((h.id+?)%3=0 AND (r.residents-r.children)<2))
        ORDER BY r.clan,(s.shortage>0) DESC,r.children DESC,h.savings,h.id''', (year,)).fetchall()
    balances = dict(db.execute('SELECT clan,balance FROM clan_treasuries'))
    for clan, hid, steward, children, residents, savings, shortage in hardship:
        available = balances[clan]
        requested = min(8, children + 2 + int(shortage > 0))
        amount = min(available, requested)
        if amount <= 0:
            continue
        balances[clan] -= amount
        db.execute('INSERT INTO clan_aid VALUES(?,?,?,?)', (clan, hid, year, amount))
        db.execute('UPDATE households SET savings=savings+? WHERE id=?', (amount, hid))
        db.execute('UPDATE clan_treasuries SET balance=balance-? WHERE clan=?', (amount, clan))
        if amount >= 5:
            record(db, year, 'clan_aid', steward,
                   f'Clan #{clan} gave {amount} coins to household #{hid}')


def close_accounts(db, year):
    """Close accounts.

    Parameters: db, year.
    """
    dormant = db.execute('''SELECT
        t.clan,
        o.home,
        t.balance
    FROM clan_treasuries t
        JOIN organizations o ON o.id=t.clan WHERE o.dissolved IS NOT NULL AND t.balance>0''').fetchall()
    for clan, home, balance in dormant:
        db.execute('UPDATE settlement_economy SET treasury=treasury+? WHERE settlement=?', (balance, home))
        db.execute('UPDATE clan_treasuries SET balance=0 WHERE clan=?', (clan,))
        record(db, year, 'clan_treasury_closed', None,
               f'Clan #{clan} gave {balance} coins to settlement #{home}')
    db.execute('''INSERT INTO clan_accounts
        WITH income AS (SELECT clan,sum(amount) dues FROM clan_dues WHERE year=? GROUP BY clan),
             outflow AS (SELECT clan,sum(amount) aid FROM clan_aid WHERE year=? GROUP BY clan)
        SELECT t.clan,?,t.balance,coalesce(i.dues,0),coalesce(a.aid,0)
        FROM clan_treasuries t JOIN organizations o ON o.id=t.clan
        LEFT JOIN income i ON i.clan=t.clan LEFT JOIN outflow a ON a.clan=t.clan
        WHERE o.dissolved IS NULL OR o.dissolved=?''', (year, year, year, year))
    db.execute('UPDATE clan_treasuries SET last_year=? WHERE clan IN (SELECT clan FROM clan_accounts WHERE year=?)',
               (year, year))


def step(db, year):
    """Step.

    Parameters: db, year.
    """
    register(db, year)
    update_branches(db, year)
    open_branches(db, year)
    activity_roster(db)
    collect_dues(db, year)
    distribute_aid(db, year)
    close_accounts(db, year)


def inspect(db, oid):
    """Inspect.

    Parameters: db, oid.
    """
    row = db.execute('SELECT balance,last_year FROM clan_treasuries WHERE clan=?',
                     (oid,)).fetchone()
    if row is None:
        print('No clan treasury for that organization.')
        return
    print(f'Clan #{oid} | treasury {row[0]:,} coins | last account year {row[1]}')
    for branch, home, steward, founded, dissolved in db.execute('''SELECT
        id,
        home,
        steward,
        founded,
        dissolved
    FROM clan_branches WHERE clan=? ORDER BY founded DESC,id DESC LIMIT 30''', (oid,)):
        print(f'  Branch #{branch} | settlement #{home} | founded {founded} ' +
              (f'| closed {dissolved}' if dissolved is not None else f'| steward #{steward}'))
    for year, balance, dues, aid in db.execute('''SELECT
        year,
        balance,
        dues,
        aid
    FROM clan_accounts
        WHERE clan=? ORDER BY year DESC LIMIT 12''', (oid,)):
        print(f'  Year {year} | balance {balance:,} | dues {dues:,} | aid {aid:,}')
