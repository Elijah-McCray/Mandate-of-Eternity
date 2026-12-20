"""Settlement labor, materials, trade and public works."""

from dataclasses import dataclass

from mandate_sim.world.civilization import record


SCHEMA = """
CREATE TABLE settlement_economy(
    settlement INTEGER PRIMARY KEY REFERENCES settlements(id),
    base_capacity INTEGER NOT NULL, ore INTEGER NOT NULL DEFAULT 0 CHECK(ore>=0),
    tools INTEGER NOT NULL DEFAULT 0 CHECK(tools>=0),
    infrastructure INTEGER NOT NULL DEFAULT 0 CHECK(infrastructure BETWEEN 0 AND 100),
    treasury INTEGER NOT NULL DEFAULT 0 CHECK(treasury>=0)
);
CREATE TABLE economy_years(
    settlement INTEGER NOT NULL REFERENCES settlements(id), year INTEGER NOT NULL,
    farmers INTEGER NOT NULL, miners INTEGER NOT NULL, artisans INTEGER NOT NULL,
    merchants INTEGER NOT NULL, healers INTEGER NOT NULL, scribes INTEGER NOT NULL,
    ore_mined INTEGER NOT NULL, tools_made INTEGER NOT NULL, ore INTEGER NOT NULL,
    tools INTEGER NOT NULL, infrastructure INTEGER NOT NULL, treasury INTEGER NOT NULL,
    taxes INTEGER NOT NULL,
    PRIMARY KEY(settlement,year)
);
CREATE TABLE market_trades(
    id INTEGER PRIMARY KEY, year INTEGER NOT NULL, buyer INTEGER NOT NULL REFERENCES settlements(id),
    seller INTEGER NOT NULL REFERENCES settlements(id), resource TEXT NOT NULL,
    quantity INTEGER NOT NULL CHECK(quantity>0), unit_price INTEGER NOT NULL CHECK(unit_price>0)
);
CREATE INDEX market_buyer ON market_trades(buyer,year DESC);
CREATE INDEX market_seller ON market_trades(seller,year DESC);
CREATE VIEW professions AS
    SELECT p.id AS person,
        coalesce(a.profession, CASE
            WHEN (id*127+aptitude)%100<9 THEN 'miner'
            WHEN (id*127+aptitude)%100<20 THEN 'artisan'
            WHEN (id*127+aptitude)%100<28 THEN 'merchant'
            WHEN (id*127+aptitude)%100<35 THEN 'healer'
            WHEN (id*127+aptitude)%100<40 THEN 'scribe'
            ELSE 'farmer'
        END) AS profession, a.student IS NOT NULL AS qualified
    FROM people p LEFT JOIN apprenticeships a ON a.student=p.id AND a.result='qualified';
"""

OCCUPATIONS = ('farmer', 'miner', 'artisan', 'merchant', 'healer', 'scribe')

# Explicit source records for unpartnered workers who otherwise had no way
# to earn the startup capital required by household consent. Existing family
# payroll stays in household_wage_periods; eligibility sets do not overlap.
INDIVIDUAL_WAGE_SCHEMA = """
CREATE TABLE individual_wage_periods(
    year INTEGER NOT NULL, person INTEGER NOT NULL REFERENCES people(id),
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    earned INTEGER NOT NULL CHECK(earned>=0),
    subsistence INTEGER NOT NULL CHECK(subsistence>=0),
    tax INTEGER NOT NULL CHECK(tax>=0),
    saved INTEGER NOT NULL CHECK(saved>=0),
    PRIMARY KEY(year,person), CHECK(earned=subsistence+tax+saved)
);
CREATE INDEX individual_wages_site ON individual_wage_periods(settlement,year);
"""


@dataclass
class TownEconomy:
    """Town economy data and behavior."""
    sid: int
    x: int
    y: int
    terrain: str
    base_capacity: int
    population: int
    ore: int
    tools: int
    infrastructure: int
    treasury: int
    workers: dict
    policy: str
    ore_mined: int = 0
    tools_made: int = 0

    @property
    def ore_goal(self):
        """Ore goal."""
        return self.workers.get('artisan', 0) * 3

    @property
    def tool_goal(self):
        """Tool goal."""
        return max(1, self.population // 16)

    def produce(self):
        """Produce."""
        productivity = {'highland': 6, 'forest': 4, 'grassland': 3,
                        'river valley': 3, 'wetland': 2}
        self.ore_mined = self.workers.get('miner', 0) * productivity[self.terrain]
        self.ore = min(self.base_capacity * 3, self.ore + self.ore_mined)
        artisans = self.workers.get('artisan', 0)
        self.tools_made = min(self.ore // 2, artisans * 2 + (artisans //
                              2 if self.policy == 'workshops' else 0))
        self.ore -= self.tools_made * 2
        self.tools = min(self.base_capacity, self.tools + self.tools_made)

    def develop(self):
        """Develop."""
        usable = min(self.tools, self.tool_goal)
        self.tools -= usable
        # Tools and a treasury-funded maintenance crew protect existing works.
        upkeep = max(1, self.population // 220)
        if self.infrastructure and (self.treasury < upkeep or usable < self.tool_goal // 2):
            self.infrastructure = max(0, self.infrastructure - 2)
        elif self.infrastructure:
            self.treasury -= upkeep
        cost = max(2, self.population // 90)
        material = max(1, self.population // 120)
        if self.infrastructure < 100 and self.treasury >= cost and self.tools >= material:
            self.infrastructure = min(100, self.infrastructure + 3)
            self.treasury -= cost
            self.tools -= material
        return usable


def install(db):
    """Install.

    Parameters: db.
    """
    db.execute('''INSERT INTO settlement_economy(settlement,base_capacity,treasury)
        SELECT id,capacity,population/10 FROM settlements''')


def read_towns(db, year):
    """Read towns.

    Parameters: db, year.
    """
    from mandate_sim.economy import labor_capacity

    labor_capacity.capture(db, year)
    labor = {}
    for home, profession, days in db.execute("""SELECT l.settlement,l.profession,
        sum(max(0,l.available_days-coalesce(a.days,0))) FROM economic_labor_periods l
        LEFT JOIN ordinary_practice a ON a.year=l.year AND a.person=l.person
        WHERE l.year=? GROUP BY l.settlement,l.profession""", (year,)):
        labor.setdefault(home, {})[profession] = labor_capacity.whole_capacity(
            db, year, 'settlement', home, profession, days)
    return {
        (x, y): TownEconomy(sid, x, y, terrain, base, pop, ore, tools, works, coins, labor.get(sid, {}), policy)
        for sid, x, y, terrain, base, pop, ore, tools, works, coins, policy in db.execute('''SELECT
            s.id,
            s.x,
            s.y,
            s.terrain,
            e.base_capacity,
            s.population,
            e.ore,
            e.tools,
            e.infrastructure,
            e.treasury,
            c.policy
        FROM settlements s JOIN settlement_economy e ON e.settlement=s.id
            JOIN councils c ON c.settlement=s.id ORDER BY s.id''')
    }


def trade(db, year, towns):
    """Trade.

    Parameters: db, year, towns.
    """
    pacts = {(first, second) for first, second in db.execute(
        'SELECT first,second FROM regional_relations WHERE pact_since IS NOT NULL')}
    leagues = dict(db.execute(
        'SELECT settlement,federation FROM federation_members WHERE left IS NULL'))
    open_routes = {(first, second) for first, second in db.execute(
        'SELECT first,second FROM roads WHERE blocked_until<? AND condition>=20', (year,))}
    for (x, y), buyer in towns.items():
        merchants = buyer.workers.get('merchant', 0)
        if not merchants:
            continue
        sellers = [towns[pos] for pos in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1))
                   if pos in towns and tuple(sorted((buyer.sid, towns[pos].sid))) in open_routes]
        volume = merchants * 2 if buyer.policy == 'roads' else merchants
        if buyer.sid in leagues:
            volume += merchants // 3
        trade_resource(db, year, buyer, sellers, 'ore',
                       lambda town: town.ore_goal, volume * 2, 1, pacts)
        trade_resource(db, year, buyer, sellers, 'tools',
                       lambda town: town.tool_goal, volume, 3, pacts)


def trade_resource(db, year, buyer, sellers, resource, goal, shipping_limit, price, pacts):
    """Trade resource.

    Parameters: db, year, buyer, sellers, resource, goal, shipping_limit, price, pacts.
    """
    remaining = min(shipping_limit, goal(buyer) - getattr(buyer, resource))
    if remaining <= 0:
        return

    def surplus(town):
        """Surplus.

        Parameters: town.
        """
        return getattr(town, resource) - goal(town)
    for seller in sorted(sellers, key=lambda town: (-surplus(town), town.sid)):
        if surplus(seller) <= 0:
            break
        allied = tuple(sorted((buyer.sid, seller.sid))) in pacts
        unit_price = max(1, price - int(allied))
        quantity = min(remaining, surplus(seller), buyer.treasury // unit_price)
        if quantity <= 0:
            continue
        setattr(seller, resource, getattr(seller, resource) - quantity)
        setattr(buyer, resource, getattr(buyer, resource) + quantity)
        buyer.treasury -= quantity * unit_price
        seller.treasury += quantity * unit_price
        db.execute('''INSERT INTO market_trades(year,buyer,seller,resource,quantity,unit_price)
            VALUES(?,?,?,?,?,?)''', (year, buyer.sid, seller.sid, resource, quantity, unit_price))
        if quantity >= 5:
            record(db, year, 'market_trade', None,
                   f'Settlement #{buyer.sid} bought {quantity} {resource} from settlement #{seller.sid}')
        remaining -= quantity
        if not remaining:
            break


def prepare_harvest(db, year):
    """Prepare harvest.

    Parameters: db, year.
    """
    towns = read_towns(db, year)
    for town in towns.values():
        town.produce()
    trade(db, year, towns)
    db.execute('''CREATE TEMP TABLE IF NOT EXISTS harvest_inputs(
        settlement INTEGER PRIMARY KEY, workers INTEGER, tools INTEGER, healers INTEGER
    )''')
    db.execute('DELETE FROM harvest_inputs')
    for town in towns.values():
        prior = town.infrastructure
        service_tools = town.develop()
        capacity = town.base_capacity * (400 + town.infrastructure) // 400
        db.execute('UPDATE settlements SET capacity=? WHERE id=?', (capacity, town.sid))
        db.execute('''UPDATE settlement_economy SET ore=?,tools=?,infrastructure=?,treasury=?
            WHERE settlement=?''', (town.ore, town.tools, town.infrastructure, town.treasury, town.sid))
        farmers = town.workers.get('farmer', 0)
        db.execute('INSERT INTO harvest_inputs VALUES(?,?,?,?)',
                   (town.sid, farmers, service_tools, town.workers.get('healer', 0)))
        db.execute('INSERT INTO economy_years VALUES(' + ','.join('?' * 15) + ')',
                   (town.sid, year, *(town.workers.get(role, 0) for role in OCCUPATIONS),
                    town.ore_mined, town.tools_made, town.ore, town.tools, town.infrastructure, town.treasury, 0))
        if prior // 20 < town.infrastructure // 20:
            record(db, year, 'public_works', None,
                   f'Settlement #{town.sid} improved agricultural infrastructure to {town.infrastructure}')


def wages_and_tax(db, year):
    """Wages and tax.

    Parameters: db, year.
    """
    from mandate_sim.economy import household_credit, labor_capacity

    labor_capacity.capture(db, year)
    db.execute("""CREATE TABLE IF NOT EXISTS household_wage_periods(
        year INTEGER NOT NULL, household INTEGER NOT NULL REFERENCES households(id),
        wages INTEGER NOT NULL, dependents INTEGER NOT NULL, tax INTEGER NOT NULL,
        PRIMARY KEY(year,household))""")
    db.execute("""CREATE TABLE IF NOT EXISTS household_payroll_closures(
        year INTEGER PRIMARY KEY)""")
    if db.execute('SELECT 1 FROM household_payroll_closures WHERE year=?', (year,)).fetchone():
        return

    db.execute('''CREATE TEMP TABLE IF NOT EXISTS household_accounts(
        household INTEGER PRIMARY KEY, wages INTEGER, dependents INTEGER
    )''')
    db.execute('DELETE FROM household_accounts')
    db.execute('''INSERT INTO household_accounts
        SELECT m.household,sum(CASE WHEN l.person IS NOT NULL AND NOT EXISTS (
                SELECT 1 FROM illness_episodes i WHERE i.person=p.id AND i.resolved IS NULL) THEN
            (CASE f.profession WHEN 'merchant' THEN 9 WHEN 'artisan' THEN 8 ELSE 6 END)+2*f.qualified+
            2*EXISTS (SELECT 1 FROM guild_certifications g WHERE g.person=p.id AND g.profession=f.profession)
            ELSE 0 END * max(0,coalesce(l.available_days,0)-coalesce(pr.days,0)-coalesce((
                SELECT sum(c.days) FROM economic_labor_claims c
                WHERE c.year=? AND c.person=p.id AND c.paid=1),0))) / 365,count(*)
        FROM household_members m JOIN people p ON p.id=m.person
        JOIN professions f ON f.person=p.id
        LEFT JOIN economic_labor_periods l ON l.person=p.id AND l.year=?
        LEFT JOIN ordinary_practice pr ON pr.person=l.person AND pr.year=l.year
        WHERE m.departed IS NULL AND p.death IS NULL
        GROUP BY m.household''', (year, year))
    db.execute("""INSERT INTO household_wage_periods
        SELECT ?,household,wages,dependents,wages/8 FROM household_accounts""", (year,))
    household_credit.advance(db, year)
    db.execute('''UPDATE households SET savings=max(0,savings+a.wages-a.dependents*2-a.wages/8+
            (SELECT count(*) FROM household_goods_use used WHERE used.household=households.id
             AND used.year=? AND used.product IN ('cloth','ceramics')))
        FROM household_accounts a WHERE households.id=a.household''', (year,))
    household_credit.collect(db, year)
    for sid, tax in db.execute('''SELECT h.home,sum(a.wages/8) FROM household_accounts a
            JOIN households h ON h.id=a.household GROUP BY h.home HAVING sum(a.wages/8)>0''').fetchall():
        db.execute('UPDATE settlement_economy SET treasury=treasury+? WHERE settlement=?', (tax, sid))
        db.execute('UPDATE economy_years SET taxes=? WHERE settlement=? AND year=?', (tax, sid, year))
    # Unpartnered residents can earn money using the same base labor income
    # calculation as family members. Record the source, upkeep and tax before
    # crediting only the liquid residual, never an invented second wage.
    db.execute('''WITH eligible AS (
        SELECT p.id,p.home,
          ((CASE f.profession WHEN 'merchant' THEN 9 WHEN 'artisan' THEN 8 ELSE 6 END)+2*f.qualified+
            2*EXISTS(SELECT 1 FROM guild_certifications g WHERE g.person=p.id AND g.profession=f.profession))
            *max(0,l.available_days-coalesce(pr.days,0)-coalesce((SELECT sum(c.days) FROM economic_labor_claims c
                WHERE c.year=l.year AND c.person=p.id AND c.paid=1),0))/365 AS earned
        FROM economic_labor_periods l JOIN people p ON p.id=l.person JOIN professions f ON f.person=p.id
        LEFT JOIN ordinary_practice pr ON pr.person=l.person AND pr.year=l.year
        WHERE l.year=? AND p.death IS NULL AND NOT EXISTS(SELECT 1 FROM household_members m WHERE m.person=p.id AND m.departed IS NULL)
            AND NOT EXISTS(SELECT 1 FROM illness_episodes i WHERE i.person=p.id AND i.resolved IS NULL)
    ) INSERT INTO individual_wage_periods SELECT ?,id,home,earned,min(2,earned-earned/8),earned/8,
        max(0,earned-earned/8-2) FROM eligible WHERE earned>0''',(year,year))
    db.execute('''INSERT INTO personal_savings(person,amount)
        SELECT person,saved FROM individual_wage_periods WHERE year=? AND saved>0
        ON CONFLICT(person) DO UPDATE SET amount=amount+excluded.amount''',(year,))
    for sid,tax in db.execute('''SELECT settlement,sum(tax) FROM individual_wage_periods WHERE year=?
        GROUP BY settlement HAVING sum(tax)>0''',(year,)).fetchall():
        db.execute('UPDATE settlement_economy SET treasury=treasury+? WHERE settlement=?',(tax,sid))
        db.execute('UPDATE economy_years SET taxes=taxes+? WHERE settlement=? AND year=?',(tax,sid,year))
    db.execute('INSERT INTO household_payroll_closures VALUES(?)', (year,))


def snapshot_balances(db, year):
    """Snapshot balances.

    Parameters: db, year.
    """
    db.execute('''UPDATE economy_years SET treasury=e.treasury,ore=e.ore,tools=e.tools
        FROM settlement_economy e
        WHERE economy_years.year=? AND economy_years.settlement=e.settlement''', (year,))


def inspect_person(db, pid, age):
    """Inspect person.

    Parameters: db, pid, age.
    """
    from mandate_sim.economy import labor_capacity
    profession = db.execute(
        'SELECT profession,qualified FROM professions WHERE person=?', (pid,)).fetchone()
    if profession:
        status = 'working age' if 16 <= age <= 70 else 'outside working age'
        print(f'Trade: {profession[0]} ({status})' + (' | qualified' if profession[1] else ''))
    labor_capacity.inspect_person(db, pid)


def inspect(db, sid):
    """Inspect.

    Parameters: db, sid.
    """
    row = db.execute('''SELECT
        s.name,
        e.ore,
        e.tools,
        e.infrastructure,
        e.treasury
    FROM settlement_economy e JOIN settlements s ON s.id=e.settlement
        WHERE e.settlement=?''', (sid,)).fetchone()
    if row is None:
        print('No such settlement.')
        return
    name, ore, tools, works, treasury = row
    print(f'{name} | ore {ore:,} | tools {tools:,} | infrastructure {works}/100 | treasury {treasury:,}')
    if db.execute("SELECT 1 FROM sqlite_master WHERE name='economic_labor_periods'").fetchone():
        for period, reserved, available in db.execute("""SELECT year,sum(reserved_days),sum(available_days)
                FROM economic_labor_periods WHERE settlement=? GROUP BY year
                ORDER BY year DESC LIMIT 10""", (sid,)):
            print(f'Year {period} | reserved labor days {reserved:,} | available labor days {available:,}')
    if db.execute("SELECT 1 FROM sqlite_master WHERE name='economic_labor_claims'").fetchone():
        for period, claimed, paid in db.execute('''SELECT c.year,sum(c.days),
                sum(CASE WHEN c.paid THEN c.days ELSE 0 END)
            FROM economic_labor_claims c JOIN economic_labor_periods p
              ON p.year=c.year AND p.person=c.person
            WHERE p.settlement=? GROUP BY c.year ORDER BY c.year DESC LIMIT 10''', (sid,)):
            print(f'Year {period} | annual service labor {claimed:,} days | separately paid {paid:,} days')
    for record in db.execute('''SELECT
        year,
        farmers,
        miners,
        artisans,
        merchants,
        healers,
        scribes,
        ore_mined,
        tools_made,
        taxes
    FROM economy_years
            WHERE settlement=? ORDER BY year DESC LIMIT 10''', (sid,)):
        year, *role_counts, mined, made, taxes = record
        labor = ', '.join(f'{count:,} {role}s' for role, count in zip(OCCUPATIONS, role_counts))
        print(f'Year {year} | {labor} | ore mined {mined:,} | tools made {made:,} | taxes {taxes:,}')
    for year, buyer, seller, resource, quantity, price in db.execute('''SELECT
        year,
        buyer,
        seller,
        resource,
        quantity,
        unit_price
    FROM market_trades WHERE buyer=? OR seller=?
            ORDER BY year DESC,id DESC LIMIT 12''', (sid, sid)):
        print(f'Year {year} | #{buyer} bought {quantity:,} {resource} from #{seller} for {price} each')
