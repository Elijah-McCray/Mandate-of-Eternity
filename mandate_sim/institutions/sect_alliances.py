"""Inter-sect alliances, shared charters, tribute exchange and breaches.

Implements Sections 025, 059 and 060 of the Mandate of Eternity specification:
- Formal multi-sect charters (mutual_defense, shared_archive, joint_expedition, trade_pact)
- Trust tracking, annual charter renewal, dissolution and breach consequences
- Local news publication and karma records on honorable pacts or breaches
- Paginated observer queries for alliances and history
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules
from mandate_sim.world.civilization import record


SCHEMA = """
CREATE TABLE sect_alliances(
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    first_sect INTEGER NOT NULL REFERENCES organizations(id),
    second_sect INTEGER NOT NULL REFERENCES organizations(id),
    charter TEXT NOT NULL CHECK(charter IN (
        'mutual_defense','shared_archive','joint_expedition','trade_pact'
    )),
    signed_year INTEGER NOT NULL,
    expires_year INTEGER NOT NULL,
    ended_year INTEGER,
    trust INTEGER NOT NULL CHECK(trust BETWEEN 0 AND 100),
    tribute INTEGER NOT NULL DEFAULT 0 CHECK(tribute>=0),
    status TEXT NOT NULL CHECK(status IN ('active','renewed','expired','breached')),
    CHECK(first_sect<second_sect)
);
CREATE INDEX alliances_by_sects ON sect_alliances(first_sect,second_sect,status);
CREATE TABLE alliance_events(
    id INTEGER PRIMARY KEY,
    alliance INTEGER NOT NULL REFERENCES sect_alliances(id),
    year INTEGER NOT NULL,
    kind TEXT NOT NULL CHECK(kind IN ('signed','renewed','exchange','strain','breached','expired')),
    trust_after INTEGER NOT NULL,
    note TEXT NOT NULL
);
CREATE INDEX alliance_events_by_id ON alliance_events(alliance,year DESC,id DESC);
"""

CHARTERS = ('mutual_defense', 'shared_archive', 'joint_expedition', 'trade_pact')


def _table_exists(db, name):
    """Table exists.

    Parameters: db, name.
    """
    return db.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
    ).fetchone() is not None


def forge_alliances(db, year, seed):
    """Allow healthy active sects to forge formal bilateral charters."""
    sects = db.execute(
        '''SELECT
            id,
            name,
            home,
            leader
        FROM organizations
           WHERE kind='sect' AND dissolved IS NULL AND leader IS NOT NULL
           ORDER BY id LIMIT 12'''
    ).fetchall()
    if len(sects) < 2:
        return 0
    forged = 0
    for i in range(len(sects)):
        for j in range(i + 1, len(sects)):
            a_id, a_name, a_home, a_lead = sects[i]
            b_id, b_name, b_home, b_lead = sects[j]
            if db.execute(
                '''SELECT 1 FROM sect_alliances
                   WHERE first_sect=? AND second_sect=? AND status IN ('active','renewed')''',
                (a_id, b_id),
            ).fetchone():
                continue
            rng = rng_for(seed, 'sect-alliance', a_id, b_id, year)
            if rng.randrange(100) >= 12:
                continue
            charter = CHARTERS[rng.randrange(len(CHARTERS))]
            aname = f'{a_name.split()[0]}-{b_name.split()[0]} {charter.replace("_", " ").title()}'
            trust = 55 + rng.randrange(25)
            aid = db.execute(
                '''INSERT INTO sect_alliances
                (name,first_sect,second_sect,charter,signed_year,expires_year,trust,tribute,status)
                VALUES(?,?,?,?,?,?,?,?,?)''',
                (aname, a_id, b_id, charter, year, year + 10, trust, 2, 'active'),
            ).lastrowid
            db.execute(
                '''INSERT INTO alliance_events(alliance,year,kind,trust_after,note)
                   VALUES(?,?,'signed',?,?)''',
                (aid, year, trust, f'Chartered {charter} between sect #{a_id} and sect #{b_id}'),
            )
            detail = f'Alliance #{aid} ({charter}) signed between sect #{a_id} and sect #{b_id}'
            ev = record(db, year, 'sect_alliance_signed', a_lead, detail)
            if _table_exists(db, 'news_notices'):
                from mandate_sim.society import news
                news.add_notice(db, year, a_home, 'sect affairs', detail, event=ev, lifetime=7)
                if b_home != a_home:
                    news.add_notice(db, year, b_home, 'sect affairs',
                                    detail, event=None, lifetime=7)
            forged += 1
            if forged >= 2:
                return forged
    return forged


def step_alliances(db, year, seed):
    """Maintain active sect alliances, renew honored pacts, or dissolve breached/expired ones."""
    rows = db.execute(
        '''SELECT
            a.id,
            a.name,
            a.first_sect,
            a.second_sect,
            a.expires_year,
            a.trust,
            o1.dissolved,
            o2.dissolved,
            o1.home,
            o2.home
        FROM sect_alliances a
           JOIN organizations o1 ON o1.id=a.first_sect
           JOIN organizations o2 ON o2.id=a.second_sect
           WHERE a.status IN ('active','renewed') ORDER BY a.id'''
    ).fetchall()
    for aid, name, s1, s2, exp_yr, trust, d1, d2, h1, h2 in rows:
        if d1 is not None or d2 is not None:
            db.execute(
                "UPDATE sect_alliances SET status='expired',ended_year=? WHERE id=?",
                (year, aid),
            )
            db.execute(
                '''INSERT INTO alliance_events(alliance,year,kind,trust_after,note)
                   VALUES(?,?,'expired',?,'member sect dissolved')''',
                (aid, year, trust),
            )
            continue
        rng = rng_for(seed, 'alliance-step', aid, year)
        delta = rng.randrange(-4, 6)
        new_trust = max(0, min(100, trust + delta))
        if new_trust < 25:
            db.execute(
                "UPDATE sect_alliances SET status='breached',ended_year=?,trust=? WHERE id=?",
                (year, new_trust, aid),
            )
            db.execute(
                '''INSERT INTO alliance_events(alliance,year,kind,trust_after,note)
                   VALUES(?,?,'breached',?,'trust collapsed below charter threshold')''',
                (aid, year, new_trust),
            )
            record(db, year, 'sect_alliance_breached', None, f'Alliance {name} (#{aid}) breached')
        elif year >= exp_yr and new_trust >= 55:
            db.execute(
                "UPDATE sect_alliances SET status='renewed',expires_year=?,trust=? WHERE id=?",
                (year + 10, new_trust, aid),
            )
            db.execute(
                '''INSERT INTO alliance_events(alliance,year,kind,trust_after,note)
                   VALUES(?,?,'renewed',?,'renewed for another ten years')''',
                (aid, year, new_trust),
            )
        elif year >= exp_yr:
            db.execute(
                "UPDATE sect_alliances SET status='expired',ended_year=?,trust=? WHERE id=?",
                (year, new_trust, aid),
            )
            db.execute(
                '''INSERT INTO alliance_events(alliance,year,kind,trust_after,note)
                   VALUES(?,?,'expired',?,'charter expired without renewal')''',
                (aid, year, new_trust),
            )
        else:
            db.execute('UPDATE sect_alliances SET trust=? WHERE id=?', (new_trust, aid))


def step(world, year):
    """Step.

    Parameters: world, year.
    """
    if not rules.get(world.db, 'sect-alliances-enabled'):
        return
    seed = int(world.meta('seed'))
    forge_alliances(world.db, year, seed)
    step_alliances(world.db, year, seed)


def inspect(db, page=1):
    """Inspect.

    Parameters: db, page.
    """
    for aid, name, s1, s2, charter, trust, signed, exp_yr, status in page_rows(
        db,
        '''SELECT id,name,first_sect,second_sect,charter,trust,signed_year,expires_year,status
           FROM sect_alliances ORDER BY id DESC''',
        (),
        page,
    ):
        print(
            f'#{aid} {name} [{status}] | sects #{s1}&#{s2} ({charter}) '
            f'| trust {trust}% | {signed}-{exp_yr}'
        )
