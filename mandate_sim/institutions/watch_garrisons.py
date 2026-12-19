"""Local watch garrisons, patrol rosters, and road-order enforcement.

Implements Sections 028, 056, and 068 of the Mandate of Eternity specification:
- Settlement watch garrisons funded by local treasuries
- Strength, readiness, morale, annual patrol logs, and incident responses
- Degraded patrols when underfunded; disbandment if morale/readiness collapse
- Paginated observer inspection for watch garrisons and patrol logs
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE watch_garrisons(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL UNIQUE REFERENCES settlements(id),
    founded_year INTEGER NOT NULL,
    guards INTEGER NOT NULL CHECK(guards>0),
    readiness INTEGER NOT NULL DEFAULT 78 CHECK(readiness BETWEEN 0 AND 100),
    morale INTEGER NOT NULL DEFAULT 74 CHECK(morale BETWEEN 0 AND 100),
    patrols_total INTEGER NOT NULL DEFAULT 0,
    incidents_resolved INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL CHECK(status IN ('vigilant','steady','strained','disbanded'))
);
CREATE TABLE garrison_patrols(
    id INTEGER PRIMARY KEY,
    garrison INTEGER NOT NULL REFERENCES watch_garrisons(id),
    year INTEGER NOT NULL,
    route_kind TEXT NOT NULL CHECK(route_kind IN ('market_ward','outer_gate','trade_road','river_wharf')),
    incidents INTEGER NOT NULL DEFAULT 0,
    outcome TEXT NOT NULL CHECK(outcome IN ('quiet','deterred','skirmish','breached'))
);
CREATE INDEX garrison_patrols_by_post ON garrison_patrols(garrison,year DESC,id DESC);
CREATE TABLE garrison_support_uses(
    id INTEGER PRIMARY KEY,
    patrol INTEGER NOT NULL REFERENCES garrison_patrols(id),
    support_kind TEXT NOT NULL CHECK(support_kind IN ('artifact','formation','construct','talisman')),
    source_id INTEGER,
    defense_bonus INTEGER NOT NULL CHECK(defense_bonus>=0),
    note TEXT NOT NULL
);
CREATE INDEX garrison_support_by_patrol ON garrison_support_uses(patrol,id);
"""

ROUTE_KINDS = ('market_ward', 'outer_gate', 'trade_road', 'river_wharf')


def step_garrisons(db, year, seed):
    """Establish settlement watch posts and run annual patrols and upkeep."""
    sites = db.execute(
        '''SELECT
            s.id,
            s.population,
            e.treasury
        FROM settlements s
           JOIN settlement_economy e ON e.settlement=s.id
           WHERE s.population>=90 AND e.treasury>=26
             AND NOT EXISTS (SELECT 1 FROM watch_garrisons g WHERE g.settlement=s.id)
           ORDER BY s.population DESC,s.id LIMIT 6'''
    ).fetchall()
    for site, pop, _treas in sites:
        rng = rng_for(seed, 'garrison-new', site, year)
        if rng.randrange(100) >= 26:
            continue
        if db.execute(
            'UPDATE settlement_economy SET treasury=treasury-12 WHERE settlement=? AND treasury>=26',
            (site,),
        ).rowcount:
            guards = max(6, min(40, pop // 20))
            db.execute(
                '''INSERT OR IGNORE INTO watch_garrisons
                   (settlement,founded_year,guards,readiness,morale,status)
                   VALUES(?,?,?,78,74,'steady')''',
                (site, year, guards),
            )

    rows = db.execute(
        '''SELECT
            id,
            settlement,
            guards,
            readiness,
            morale,
            patrols_total,
            incidents_resolved
        FROM watch_garrisons WHERE status<>'disbanded' ORDER BY id'''
    ).fetchall()
    for gid, site, guards, ready, morale, patrols, resolved in rows:
        rng = rng_for(seed, 'garrison-step', gid, year)
        upkeep = 1 + int(guards >= 18)
        paid = bool(
            db.execute(
                'UPDATE settlement_economy SET treasury=treasury-? WHERE settlement=? AND treasury>=14',
                (upkeep, site),
            ).rowcount
        )
        new_ready = min(100, ready + 2) if paid else max(0, ready - 5)
        new_morale = min(100, morale + 1) if paid else max(0, morale - 6)

        route = ROUTE_KINDS[rng.randrange(len(ROUTE_KINDS))]
        threat = rng.randrange(100)
        incidents = 0
        if threat < 18:
            incidents = 1 + rng.randrange(2)
            from mandate_sim.economy import artifact_lifecycle
            from mandate_sim.cultivation import construct_worklogs, formation_arrays, talisman_stocks, puppets
            art_bonus = artifact_lifecycle.settlement_defense_bonus(db, site)
            array_bonus = formation_arrays.settlement_ward_support(db, site)
            construct_bonus = construct_worklogs.settlement_guard_support(db, site)
            construct_bonus += int(puppets.active_role_bonus(db, site, 'sentry'))
            talisman_bonus, talisman_id = talisman_stocks.consume_ward_charge(db, site, year)
            aux_bonus = 0
            if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='martial_schools'").fetchone():
                if db.execute("SELECT 1 FROM martial_schools WHERE settlement=? AND status IN ('active','renowned') LIMIT 1", (site,)).fetchone():
                    aux_bonus += 5
            if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='engineered_constructs'").fetchone():
                cnt = db.execute("SELECT count(*) FROM engineered_constructs WHERE settlement=? AND role='guarding' AND integrity>=40", (site,)).fetchone()[0]
                aux_bonus += min(8, cnt * 3)
            if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='engineered_talismans'").fetchone():
                tcnt = db.execute("SELECT count(*) FROM engineered_talismans WHERE settlement=? AND purpose='ward' AND status='charged'", (site,)).fetchone()[0]
                aux_bonus += min(6, tcnt * 2)
            defense = (new_ready + new_morale // 2 + min(25, guards) + art_bonus + array_bonus
                       + construct_bonus + talisman_bonus + aux_bonus)
            if defense >= 120:
                outcome = 'deterred'
                resolved += incidents
                new_morale = min(100, new_morale + 2)
            elif defense >= 75:
                outcome = 'skirmish'
                resolved += max(1, incidents - 1)
                new_ready = max(0, new_ready - 3)
            else:
                outcome = 'breached'
                new_morale = max(0, new_morale - 6)
                new_ready = max(0, new_ready - 6)
        else:
            outcome = 'quiet'

        patrols += 1
        patrol = db.execute(
            '''INSERT INTO garrison_patrols(garrison,year,route_kind,incidents,outcome)
               VALUES(?,?,?,?,?)''',
            (gid, year, route, incidents, outcome),
        )
        if incidents:
            support_rows = (
                ('artifact', None, art_bonus, 'Tracked artifact readiness.'),
                ('formation', None, array_bonus, 'Active ward-array coverage.'),
                ('construct', None, construct_bonus, 'Charged sentry construct coverage.'),
                ('talisman', talisman_id, talisman_bonus,
                 'Ward charge discharged against the incident.'),
            )
            for kind, source_id, bonus, note in support_rows:
                if bonus:
                    db.execute(
                        '''INSERT INTO garrison_support_uses
                           (patrol,support_kind,source_id,defense_bonus,note)
                           VALUES(?,?,?,?,?)''',
                        (patrol.lastrowid, kind, source_id, bonus, note),
                    )
        if new_ready == 0 or new_morale == 0:
            status = 'disbanded'
        elif new_ready < 40 or new_morale < 40:
            status = 'strained'
        elif new_ready >= 80 and new_morale >= 75:
            status = 'vigilant'
        else:
            status = 'steady'
        db.execute(
            '''UPDATE watch_garrisons
               SET readiness=?,morale=?,patrols_total=?,incidents_resolved=?,status=?
               WHERE id=?''',
            (new_ready, new_morale, patrols, resolved, status, gid),
        )


def step(world, year):
    """Step.

    Parameters: world, year.
    """
    if not rules.get(world.db, 'watch-garrisons-enabled'):
        return
    step_garrisons(world.db, year, int(world.meta('seed')))


def inspect(db, page=1):
    """Inspect.

    Parameters: db, page.
    """
    for gid, site, yr, guards, ready, morale, patrols, resolved, status in page_rows(
        db,
        '''SELECT id,settlement,founded_year,guards,readiness,morale,patrols_total,incidents_resolved,status
           FROM watch_garrisons ORDER BY patrols_total DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Garrison #{gid} site #{site} [{status}] | {guards} guards | ready {ready}% morale {morale}% '
            f'| {patrols} patrols, {resolved} resolved | founded {yr}'
        )
