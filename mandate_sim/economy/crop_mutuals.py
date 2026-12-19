"""Seasonal crop-loss mutuals funded by tenant contributions."""

from mandate_sim.world.civilization import record

SCHEMA = """
CREATE TABLE crop_mutuals(
    settlement INTEGER PRIMARY KEY REFERENCES settlements(id), opened INTEGER NOT NULL,
    reserve INTEGER NOT NULL DEFAULT 0 CHECK(reserve>=0)
);
CREATE TABLE crop_policies(
    id INTEGER PRIMARY KEY, settlement INTEGER NOT NULL REFERENCES crop_mutuals(settlement),
    plot INTEGER NOT NULL REFERENCES farm_plots(id), household INTEGER NOT NULL REFERENCES households(id),
    season INTEGER NOT NULL, premium INTEGER NOT NULL CHECK(premium>0),
    covered INTEGER NOT NULL CHECK(covered>0), claim INTEGER CHECK(claim>=0),
    paid INTEGER CHECK(paid>=0 AND paid<=claim), settled INTEGER,
    UNIQUE(plot,season), CHECK((settled IS NULL)=(claim IS NULL)),
    CHECK((settled IS NULL)=(paid IS NULL))
);
CREATE INDEX crop_policy_due ON crop_policies(season,settlement) WHERE settled IS NULL;
CREATE TABLE crop_mutual_accounts(
    settlement INTEGER NOT NULL REFERENCES crop_mutuals(settlement), year INTEGER NOT NULL,
    opening INTEGER NOT NULL CHECK(opening>=0), premiums INTEGER NOT NULL CHECK(premiums>=0),
    payouts INTEGER NOT NULL CHECK(payouts>=0), closing INTEGER NOT NULL CHECK(closing>=0),
    PRIMARY KEY(settlement,year), CHECK(opening+premiums=payouts+closing)
);
"""


def settle(db, year):
    """Settle.

    Parameters: db, year.
    """
    pools = db.execute('SELECT settlement,reserve FROM crop_mutuals ORDER BY settlement').fetchall()
    for town, reserve in pools:
        policies = db.execute('''SELECT
            p.id,
            p.household,
            p.covered,
            h.estimated_food
        FROM crop_policies p LEFT JOIN farm_harvests h ON h.plot=p.plot AND h.year=p.season
            WHERE p.settlement=? AND p.season<=? AND p.settled IS NULL ORDER BY p.id''', (town, year)).fetchall()
        claims = []
        for identity, household, covered, harvest in policies:
            if harvest is None:
                claim = 0
            else:
                claim = max(0, (covered - harvest) // 10)
            claims.append((identity, household, claim))
        total = sum(claim for _, _, claim in claims)
        budget = min(reserve, total)
        allocations = [claim * budget // total if total else 0 for _, _, claim in claims]
        remainder = budget - sum(allocations)
        if total:
            order = sorted(range(len(claims)),
                           key=lambda i: (-(claims[i][2] * budget % total), claims[i][0]))
            for i in order[:remainder]:
                allocations[i] += 1
        for (identity, household, claim), paid in zip(claims, allocations):
            if paid:
                h = db.execute('SELECT dissolved,home FROM households WHERE id=?',
                               (household,)).fetchone()
                if h[0] is None:
                    db.execute('UPDATE households SET savings=savings+? WHERE id=?',
                               (paid, household))
                else:
                    db.execute(
                        'UPDATE settlement_economy SET treasury=treasury+? WHERE settlement=?', (paid, town))
                record(db, year, 'crop_mutual_payout', None,
                       f'Policy #{identity} paid {paid} coins')
            db.execute('UPDATE crop_policies SET claim=?,paid=?,settled=? WHERE id=?',
                       (claim, paid, year, identity))
        db.execute('UPDATE crop_mutuals SET reserve=reserve-? WHERE settlement=?', (budget, town))
        if total > budget and db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='news_notices'"
        ).fetchone():
            from mandate_sim.society import news
            news.add_notice(db, year, town, 'hazard',
                            f'Crop mutual shortfall in settlement #{town}: {budget}/{total} coins covered',
                            lifetime=4)


def enroll(db, year):
    """Enroll.

    Parameters: db, year.
    """
    rows = db.execute('''SELECT
        p.settlement,
        p.id,
        p.area,
        l.household,
        h.savings
    FROM farm_plots p JOIN land_leases l ON l.plot=p.id AND l.ended IS NULL
        JOIN households h ON h.id=l.household WHERE h.dissolved IS NULL AND h.home=p.settlement
        AND NOT EXISTS(SELECT 1 FROM crop_policies c WHERE c.plot=p.id AND c.season=?)
        ORDER BY p.settlement,p.id''', (year + 1,)).fetchall()
    for town, plot, area, household, savings in rows:
        premium = max(1, min(8, area // 35 + 1))
        if savings < premium * 3:
            continue
        if not db.execute('UPDATE households SET savings=savings-? WHERE id=? AND savings>=?',
                          (premium, household, premium)).rowcount:
            continue
        db.execute('INSERT OR IGNORE INTO crop_mutuals(settlement,opened) VALUES(?,?)', (town, year))
        db.execute('UPDATE crop_mutuals SET reserve=reserve+? WHERE settlement=?', (premium, town))
        db.execute('''INSERT INTO crop_policies(settlement,plot,household,season,premium,covered)
            VALUES(?,?,?,?,?,?)''', (town, plot, household, year + 1, premium, max(1, area * 70 // 100)))


def step(db, year):
    """Step.

    Parameters: db, year.
    """
    opening = dict(db.execute('SELECT settlement,reserve FROM crop_mutuals'))
    settle(db, year)
    enroll(db, year)
    for town, closing in db.execute('SELECT settlement,reserve FROM crop_mutuals ORDER BY settlement').fetchall():
        premiums = db.execute('''SELECT coalesce(sum(premium),0) FROM crop_policies
            WHERE settlement=? AND season=?''', (town, year + 1)).fetchone()[0]
        payouts = db.execute('''SELECT coalesce(sum(paid),0) FROM crop_policies
            WHERE settlement=? AND settled=?''', (town, year)).fetchone()[0]
        db.execute('INSERT INTO crop_mutual_accounts VALUES(?,?,?,?,?,?)',
                   (town, year, opening.get(town, 0), premiums, payouts, closing))


def inspect(db, town, page=1):
    """Inspect.

    Parameters: db, town, page.
    """
    if not 1 <= page <= 1000000:
        raise ValueError('Invalid page')
    pool = db.execute('SELECT reserve FROM crop_mutuals WHERE settlement=?', (town,)).fetchone()
    if not pool:
        print('No crop mutual in this settlement.')
        return
    print(f'Crop mutual reserve: {pool[0]} coins')
    for identity, plot, household, season, premium, claim, paid in db.execute('''SELECT
        id,
        plot,
        household,
        season,
        premium,
        claim,
        paid
    FROM crop_policies WHERE settlement=? ORDER BY season DESC,id DESC
        LIMIT 15 OFFSET ?''', (town, (page - 1) * 15)):
        print(f'Policy #{identity} | plot #{plot} | household #{household} | season {season} '
              f'| premium {premium} | claim {claim if claim is not None else "pending"} | paid {paid or 0}')
