"""Persistent farm plots, crop rotation, tenant households, and soil recovery."""

from dataclasses import dataclass

from mandate_sim.world.civilization import record
from mandate_sim.economy import dryland_farming
from mandate_sim.society.society import rng_for


SCHEMA = """
CREATE TABLE farm_plots(
    id INTEGER PRIMARY KEY, settlement INTEGER NOT NULL REFERENCES settlements(id),
    area INTEGER NOT NULL CHECK(area>0), soil INTEGER NOT NULL CHECK(soil BETWEEN 0 AND 100),
    crop TEXT, rotation INTEGER NOT NULL DEFAULT 0, registered INTEGER NOT NULL
);
CREATE INDEX farm_plots_by_town ON farm_plots(settlement,id);
CREATE TABLE land_leases(
    plot INTEGER NOT NULL REFERENCES farm_plots(id), household INTEGER NOT NULL REFERENCES households(id),
    started INTEGER NOT NULL, expires INTEGER NOT NULL, ended INTEGER,
    PRIMARY KEY(plot,started)
);
CREATE UNIQUE INDEX current_plot_lease ON land_leases(plot) WHERE ended IS NULL;
CREATE UNIQUE INDEX current_tenant_lease ON land_leases(household) WHERE ended IS NULL;
CREATE TABLE farm_harvests(
    plot INTEGER NOT NULL REFERENCES farm_plots(id), year INTEGER NOT NULL,
    crop TEXT NOT NULL, soil INTEGER NOT NULL, estimated_food INTEGER NOT NULL,
    PRIMARY KEY(plot,year)
);
CREATE TABLE farm_yields(
    settlement INTEGER NOT NULL REFERENCES settlements(id), year INTEGER NOT NULL,
    efficiency INTEGER NOT NULL, rested INTEGER NOT NULL, diversity INTEGER NOT NULL,
    estimated_food INTEGER NOT NULL, PRIMARY KEY(settlement,year)
);
"""


@dataclass(frozen=True)
class Crop:
    name: str
    moisture: int
    temperature: int
    yield_percent: int
    soil_cost: int
    nitrogen: int = 0


CROPS=(
    Crop('millet',43,64,114,9),
    Crop('rice',75,59,127,13),
    Crop('barley',48,38,108,7),
    Crop('field beans',57,54,83,2,10),
    Crop('tubers',63,49,100,6),
    Crop('fallow',54,52,0,0,21),
)


def register(world, year):
    db=world.db
    seed=int(world.meta('seed'))
    for sid,capacity,fertility in db.execute('''SELECT s.id,e.base_capacity,s.fertility FROM settlements s
        JOIN settlement_economy e ON e.settlement=s.id
        WHERE NOT EXISTS (SELECT 1 FROM farm_plots f WHERE f.settlement=s.id) ORDER BY s.id''').fetchall():
        parcels=max(3,min(24,3+capacity//450))
        area=max(1,capacity//parcels)
        rng=rng_for(seed,'land-survey',sid)
        for _ in range(parcels):
            soil=max(24,min(95,42+fertility//4+rng.randrange(-12,13)))
            db.execute('INSERT INTO farm_plots(settlement,area,soil,registered) VALUES(?,?,?,?)',
                       (sid,area,soil,year))


def lease(db, year):
    db.execute('''UPDATE land_leases SET ended=? WHERE ended IS NULL AND (
        expires<=? OR EXISTS (SELECT 1 FROM households h JOIN farm_plots p ON p.id=land_leases.plot
         WHERE h.id=land_leases.household AND (h.dissolved IS NOT NULL OR h.home<>p.settlement)))''',(year,year))
    for sid,pop in db.execute('SELECT id,population FROM settlements WHERE population>0 ORDER BY id').fetchall():
        parcels=db.execute('''SELECT p.id FROM farm_plots p WHERE p.settlement=?
            AND NOT EXISTS (SELECT 1 FROM land_leases l WHERE l.plot=p.id AND l.ended IS NULL)
            ORDER BY p.soil DESC,p.id''',(sid,)).fetchall()
        if not parcels:
            continue
        tenants=db.execute('''SELECT h.id FROM households h
            JOIN household_members m ON m.household=h.id AND m.role='partner' AND m.departed IS NULL
            JOIN professions f ON f.person=m.person
            WHERE h.home=? AND h.dissolved IS NULL AND f.profession='farmer'
              AND NOT EXISTS (SELECT 1 FROM land_leases l WHERE l.household=h.id AND l.ended IS NULL)
            GROUP BY h.id ORDER BY max(f.qualified) DESC,h.savings DESC,h.id LIMIT ?''',
            (sid,len(parcels))).fetchall()
        db.executemany('INSERT INTO land_leases VALUES(?,?,?,?,NULL)',
                       ((pid,hid,year,year+5) for (pid,),(hid,) in zip(parcels,tenants)))


def choose(moisture, temperature, soil, old, rotation, irrigation, rng, dryland_bonus=0):
    ranked=[]
    for crop in CROPS:
        if crop.name=='fallow':
            score=116+rotation*5-soil
        else:
            score=crop.yield_percent-abs(moisture+irrigation//2-crop.moisture)//2
            score-=abs(temperature-crop.temperature)//2
            score+=(soil-55)//2-crop.soil_cost*max(0,(60-soil))//42
            if crop.name==old:
                score-=12+rotation*9
            score+=crop.nitrogen*max(0,70-soil)//20
            if crop.name in dryland_farming.DRY_CROPS:
                score+=dryland_bonus
        ranked.append((score+rng.randint(-7,7),crop))
    return max(ranked,key=lambda row: row[0])[1]


def cultivate(world, year):
    db=world.db
    seed=int(world.meta('seed'))
    totals={}
    reserves=dryland_farming.allocations(db,year)
    plots=db.execute('''SELECT p.id,p.settlement,p.area,p.soil,p.crop,p.rotation,
        t.moisture,t.temperature,t.soil,coalesce(w.irrigation,0),l.household
        FROM farm_plots p JOIN town_climate t ON t.settlement=p.settlement
        LEFT JOIN water_years w ON w.settlement=p.settlement AND w.year=?
        LEFT JOIN land_leases l ON l.plot=p.id AND l.ended IS NULL
        ORDER BY p.settlement,p.id''',(year,)).fetchall()
    for pid,sid,area,soil,old,rotation,moisture,temperature,ambient,irrigation,tenant in plots:
        rng=rng_for(seed,'plot',pid,year)
        reserve=reserves.get(pid)
        seed,bonus=reserve if reserve else (0,0)
        crop=choose(moisture,temperature,soil,old,rotation,irrigation,rng,bonus)
        stress=(abs(moisture-crop.moisture)+abs(temperature-crop.temperature))//5
        harvest=area*max(0,crop.yield_percent-stress+(soil-60)//3+(2 if tenant else 0))//100
        if crop.yield_percent==0:
            harvest=0
        if seed and crop.name in dryland_farming.DRY_CROPS:
            gain=area*bonus//100
            harvest+=gain
            dryland_farming.planted(db,year,pid,sid,seed,crop.name,gain)
        soil=max(0,min(100,soil+(ambient-soil)//8-crop.soil_cost+crop.nitrogen))
        duration=(rotation+1 if crop.name==old else 1) if crop.yield_percent else 0
        db.execute('UPDATE farm_plots SET soil=?,crop=?,rotation=? WHERE id=?',(soil,crop.name,duration,pid))
        db.execute('INSERT INTO farm_harvests VALUES(?,?,?,?,?)',(pid,year,crop.name,soil,harvest))
        summary=totals.setdefault(sid,[0,0,0,set()])
        summary[0]+=area
        summary[1]+=harvest
        if crop.yield_percent:
            summary[3].add(crop.name)
        else:
            summary[2]+=area
    for sid,(area,output,rested,kinds) in totals.items():
        # Use a limited modifier to preserve the baseline settlement model.
        efficiency=max(-15,min(14,(output-area)*60//max(1,area)+len(kinds)*2))
        db.execute('INSERT INTO farm_yields VALUES(?,?,?,?,?,?)',(sid,year,efficiency,rested,len(kinds),output))
        if rested>=max(12,area//4):
            record(db,year,'soil_rest',None,f'Settlement #{sid} rested {rested} farm units to recover soil')
    dryland_farming.finish(db,year)


def step(world, year):
    register(world,year)
    lease(world.db,year)
    cultivate(world,year)


def inspect(db, sid):
    for plot,area,soil,crop,tenant in db.execute('''SELECT p.id,p.area,p.soil,p.crop,l.household
        FROM farm_plots p LEFT JOIN land_leases l ON l.plot=p.id AND l.ended IS NULL
        WHERE p.settlement=? ORDER BY p.id''',(sid,)):
        print(f'Plot #{plot} | area {area:,} | soil {soil}/100 | {crop or "unplanted"}'
              + (f' | leased to household #{tenant}' if tenant else ''))
    for year,efficiency,rested,kinds,output in db.execute('''SELECT year,efficiency,rested,diversity,estimated_food
        FROM farm_yields WHERE settlement=? ORDER BY year DESC LIMIT 12''',(sid,)):
        print(f'Year {year} | crop efficiency {efficiency:+}% | rested area {rested:,} '
              f'| {kinds} crops | expected output {output:,}')
