"""Share reconstruction materials between towns with a usable road and mutual obligations."""

from dataclasses import dataclass

from mandate_sim.world.civilization import record
from mandate_sim.economy.workshops import adjust


SCHEMA = """
CREATE TABLE recovery_shipments(
    id INTEGER PRIMARY KEY, disaster INTEGER NOT NULL REFERENCES reconstruction_sites(disaster),
    donor INTEGER NOT NULL REFERENCES settlements(id), recipient INTEGER NOT NULL REFERENCES settlements(id),
    year INTEGER NOT NULL, wood INTEGER NOT NULL CHECK(wood>=0), tools INTEGER NOT NULL CHECK(tools>=0),
    relation TEXT NOT NULL CHECK(relation IN ('pact','federation')),
    CHECK(donor<>recipient), CHECK(wood+tools>0), UNIQUE(donor,year), UNIQUE(recipient,year)
);
CREATE INDEX shipments_by_disaster ON recovery_shipments(disaster,year);
CREATE INDEX shipments_received ON recovery_shipments(recipient,year DESC);
"""


@dataclass(frozen=True)
class Supplies:
    """Supplies data and behavior."""
    wood: int
    tools: int

    def missing(self, supplied):
        """Missing.

        Parameters: supplied.
        """
        return Supplies(max(0, self.wood - supplied.wood), max(0, self.tools - supplied.tools))

    def for_repairs(self, material):
        """For repairs.

        Parameters: material.
        """
        return min(self.wood // material.wood, self.tools // material.tools)


@dataclass(frozen=True)
class Offer:
    """Offer data and behavior."""
    donor: int
    relation: str
    road: int
    supplies: Supplies


def offers(db, year, sid):
    """Offers.

    Parameters: db, year, sid.
    """
    rows = db.execute('''WITH neighbors AS (
        SELECT r.first,r.second,CASE WHEN r.first=? THEN r.second ELSE r.first END donor,r.condition
        FROM roads r WHERE (r.first=? OR r.second=?) AND r.opened<=? AND r.blocked_until<? AND r.condition>=40
    ), partners AS (
        SELECT n.donor,n.condition,rr.trust,
               EXISTS (SELECT 1 FROM federation_members a JOIN federation_members b USING(federation)
                JOIN federations f ON f.id=a.federation WHERE a.settlement=? AND b.settlement=n.donor
                  AND a.left IS NULL AND b.left IS NULL AND f.dissolved IS NULL
                  AND f.mandate IN ('works','relief')) federal
        FROM neighbors n LEFT JOIN regional_relations rr ON rr.first=n.first AND rr.second=n.second
            AND rr.pact_since IS NOT NULL AND rr.trust>=54
    )
    SELECT p.donor,p.condition,p.federal,s.population,e.tools,w.units
    FROM partners p JOIN settlements s ON s.id=p.donor
    JOIN settlement_economy e ON e.settlement=p.donor
    JOIN craft_stock w ON w.settlement=p.donor AND w.product='wood'
    WHERE (p.federal OR p.trust IS NOT NULL) AND s.population>=80 AND s.shortage=0
      AND NOT EXISTS (SELECT 1 FROM disasters d WHERE d.settlement=p.donor AND d.resolved IS NULL)
      AND NOT EXISTS (SELECT 1 FROM recovery_shipments a WHERE a.donor=p.donor AND a.year=?)
    ORDER BY p.donor''', (sid, sid, sid, year, year, sid, year))
    for donor, road, federal, pop, tools, wood in rows:
        yield Offer(donor, 'federation' if federal else 'pact', road,
                    Supplies(max(0, wood - max(7, pop // 80)), max(0, tools - max(4, pop // 140))))


def choose(db, year, sid, target, material, current):
    """Choose.

    Parameters: db, year, sid, target, material, current.
    """
    baseline = min(target, current.for_repairs(material))
    best = None
    best_rank = None
    for offer in offers(db, year, sid):
        maximum = Supplies(current.wood + offer.supplies.wood, current.tools + offer.supplies.tools)
        reachable = min(target, maximum.for_repairs(material))
        for repairs in range(reachable, baseline, -1):
            share = Supplies(repairs * material.wood, repairs * material.tools).missing(current)
            # Tools are bulkier than wood bundles on a rough road.
            if share.wood + share.tools * 2 > offer.road // 5:
                continue
            rank = (repairs, offer.relation == 'federation', offer.road, -offer.donor)
            if best_rank is None or rank > best_rank:
                best = (offer, share)
                best_rank = rank
            break
    return best


def deliver(db, year, disaster, sid, offer, share):
    """Deliver.

    Parameters: db, year, disaster, sid, offer, share.
    """
    if share.wood:
        if not adjust(db, offer.donor, 'wood', -share.wood):
            raise RuntimeError(f'Unavailable recovery wood at settlement #{offer.donor}')
        db.execute('''INSERT INTO craft_stock(settlement,product,units) VALUES(?,'wood',?)
            ON CONFLICT(settlement,product) DO UPDATE SET units=units+excluded.units''', (sid, share.wood))
    if share.tools:
        db.executemany('UPDATE settlement_economy SET tools=tools+? WHERE settlement=?',
                       ((-share.tools, offer.donor), (share.tools, sid)))
    db.execute('''INSERT INTO recovery_shipments(disaster,donor,recipient,year,wood,tools,relation)
        VALUES(?,?,?,?,?,?,?)''', (disaster, offer.donor, sid, year, share.wood, share.tools, offer.relation))
    record(db, year, 'reconstruction_aid', None,
           f'Settlement #{offer.donor} gave #{sid} {share.wood} wood and {share.tools} tools for disaster #{disaster}')


def request(db, year, disaster, sid, target, material, wood, tools):
    """Request.

    Parameters: db, year, disaster, sid, target, material, wood, tools.
    """
    current = Supplies(wood, tools)
    if current.for_repairs(material) >= target or db.execute(
            'SELECT 1 FROM recovery_shipments WHERE recipient=? AND year=?', (sid, year)).fetchone():
        return current
    selected = choose(db, year, sid, target, material, current)
    if selected is None:
        return current
    offer, share = selected
    deliver(db, year, disaster, sid, offer, share)
    return Supplies(wood + share.wood, tools + share.tools)


def inspect(db, sid):
    """Inspect.

    Parameters: db, sid.
    """
    for year, disaster, donor, recipient, wood, tools, relation in db.execute('''SELECT
        year,
        disaster,
        donor,
        recipient,
        wood,
        tools,
        relation
    FROM recovery_shipments
        WHERE donor=? OR recipient=? ORDER BY year DESC,id DESC LIMIT 20''', (sid, sid)):
        print(f'Year {year} | #{donor} to #{recipient} | {wood} wood and {tools} tools'
              f' | {relation} aid for disaster #{disaster}')
