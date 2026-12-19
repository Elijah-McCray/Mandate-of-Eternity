"""Guild quality charters, fee-funded guarantee pools and defect claims.

Implements Sections 027, 058 and 077 of the Mandate of Eternity specification:
- Chartered quality-guarantee seals operated by local guilds
- Annual dues collected into reserve pools to backstop defective goods
- Compensation claims settled atomically with reserve balance tracking
- Reputation/trust drift reflecting how reliably a guild honors guarantees
- Paginated observer queries for charters and claim history
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules
from mandate_sim.world.civilization import record


SCHEMA = """
CREATE TABLE guild_charters(
    id INTEGER PRIMARY KEY,
    guild INTEGER NOT NULL UNIQUE REFERENCES guilds(id),
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    profession TEXT NOT NULL,
    issued_year INTEGER NOT NULL,
    expires_year INTEGER NOT NULL,
    dues_rate INTEGER NOT NULL CHECK(dues_rate BETWEEN 1 AND 10),
    guarantee_reserve INTEGER NOT NULL DEFAULT 0 CHECK(guarantee_reserve>=0),
    trust_rating INTEGER NOT NULL DEFAULT 60 CHECK(trust_rating BETWEEN 0 AND 100),
    status TEXT NOT NULL CHECK(status IN ('active','suspended','revoked'))
);
CREATE INDEX charters_by_site ON guild_charters(settlement,status,id);
CREATE TABLE charter_claims(
    id INTEGER PRIMARY KEY,
    charter INTEGER NOT NULL REFERENCES guild_charters(id),
    year INTEGER NOT NULL,
    claim_amount INTEGER NOT NULL CHECK(claim_amount>0),
    paid_amount INTEGER NOT NULL CHECK(paid_amount>=0 AND paid_amount<=claim_amount),
    outcome TEXT NOT NULL CHECK(outcome IN ('paid_full','paid_partial','unfunded')),
    note TEXT NOT NULL
);
CREATE INDEX charter_claims_by_id ON charter_claims(charter,year DESC,id DESC);
"""


def _table_exists(db, name):
    """Table exists.

    Parameters: db, name.
    """
    return db.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
    ).fetchone() is not None


def issue_charters(db, year):
    """Issue quality charters to established guilds without one."""
    if not _table_exists(db, 'guilds'):
        return 0
    rows = db.execute(
        '''SELECT
            id,
            settlement,
            profession
        FROM guilds
           WHERE closed IS NULL
             AND NOT EXISTS (SELECT 1 FROM guild_charters c WHERE c.guild=guilds.id)
           ORDER BY id LIMIT 10'''
    ).fetchall()
    issued = 0
    for gid, site, prof in rows:
        cid = db.execute(
            '''INSERT INTO guild_charters
            (guild,settlement,profession,issued_year,expires_year,dues_rate,guarantee_reserve,trust_rating,status)
            VALUES(?,?,?,?,?,2,10,60,'active')''',
            (gid, site, prof, year, year + 12),
        ).lastrowid
        record(db, year, 'guild_charter_issued', None,
               f'Issued quality charter #{cid} for {prof} guild #{gid} at settlement #{site}')
        issued += 1
    return issued


def settle_charters(db, year, seed):
    """Collect dues, settle occasional defect claims, and update charter trust/status."""
    rows = db.execute(
        '''SELECT
            c.id,
            c.guild,
            c.settlement,
            c.profession,
            c.expires_year,
            c.dues_rate,
            c.guarantee_reserve,
            c.trust_rating,
            g.closed
        FROM guild_charters c JOIN guilds g ON g.id=c.guild
           WHERE c.status IN ('active','suspended') ORDER BY c.id'''
    ).fetchall()
    for cid, gid, site, prof, exp_yr, dues, reserve, trust, g_closed in rows:
        if g_closed is not None:
            db.execute("UPDATE guild_charters SET status='revoked' WHERE id=?", (cid,))
            continue
        if db.execute(
            'UPDATE settlement_economy SET treasury=treasury-? WHERE settlement=? AND treasury>=?',
            (dues, site, dues + 15),
        ).rowcount:
            reserve += dues
        rng = rng_for(seed, 'charter-claim', cid, year)
        if rng.randrange(100) < 22:
            claim = 3 + rng.randrange(8)
            paid = min(reserve, claim)
            reserve -= paid
            if paid == claim:
                outcome = 'paid_full'
                trust = min(100, trust + 3)
            elif paid > 0:
                outcome = 'paid_partial'
                trust = max(0, trust - 4)
            else:
                outcome = 'unfunded'
                trust = max(0, trust - 10)
            db.execute(
                '''INSERT INTO charter_claims(charter,year,claim_amount,paid_amount,outcome,note)
                   VALUES(?,?,?,?,?,?)''',
                (cid, year, claim, paid, outcome, f'{prof} quality guarantee claim settled'),
            )
            if paid:
                db.execute(
                    'UPDATE settlement_economy SET treasury=treasury+? WHERE settlement=?',
                    (paid, site),
                )
        else:
            trust = min(100, trust + 1)
        new_status = 'suspended' if trust < 25 else 'active'
        new_exp = year + 12 if year >= exp_yr and new_status == 'active' else exp_yr
        db.execute(
            '''UPDATE guild_charters SET guarantee_reserve=?,trust_rating=?,status=?,expires_year=?
               WHERE id=?''',
            (reserve, trust, new_status, new_exp, cid),
        )


def step(world, year):
    """Step.

    Parameters: world, year.
    """
    if not rules.get(world.db, 'guild-charters-enabled'):
        return
    seed = int(world.meta('seed'))
    issue_charters(world.db, year)
    settle_charters(world.db, year, seed)


def inspect(db, site=None, page=1):
    """Inspect.

    Parameters: db, site, page.
    """
    if site is not None:
        sql = '''SELECT id,guild,settlement,profession,guarantee_reserve,trust_rating,status,expires_year
                 FROM guild_charters WHERE settlement=? ORDER BY id DESC'''
        args = (site,)
    else:
        sql = '''SELECT id,guild,settlement,profession,guarantee_reserve,trust_rating,status,expires_year
                 FROM guild_charters ORDER BY id DESC'''
        args = ()
    for cid, gid, s_id, prof, res, trust, status, exp_yr in page_rows(db, sql, args, page):
        print(
            f'Charter #{cid} guild #{gid} ({prof}) site #{s_id} [{status}] '
            f'| reserve {res} | trust {trust}% | exp yr {exp_yr}'
        )
