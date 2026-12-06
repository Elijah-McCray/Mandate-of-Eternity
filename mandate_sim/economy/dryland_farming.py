"""Reserve dryland seed before the rains and allocate it to the most exposed plots."""

from mandate_sim.world.civilization import record


SCHEMA = """
CREATE TABLE dryland_reserves(
    settlement INTEGER NOT NULL REFERENCES settlements(id), year INTEGER NOT NULL,
    priority INTEGER NOT NULL CHECK(priority>=0), grain INTEGER NOT NULL CHECK(grain>0),
    funds INTEGER NOT NULL CHECK(funds>0), released INTEGER NOT NULL DEFAULT 0 CHECK(released>=0),
    returned INTEGER NOT NULL DEFAULT 0 CHECK(returned>=0),
    PRIMARY KEY(settlement,year), CHECK(released+returned<=grain)
);
CREATE TABLE dryland_plantings(
    plot INTEGER NOT NULL REFERENCES farm_plots(id), year INTEGER NOT NULL,
    settlement INTEGER NOT NULL, seed INTEGER NOT NULL CHECK(seed>0),
    crop TEXT NOT NULL, additional_food INTEGER NOT NULL CHECK(additional_food>=0),
    PRIMARY KEY(plot,year), FOREIGN KEY(settlement,year) REFERENCES dryland_reserves(settlement,year)
);
CREATE INDEX dryland_by_town ON dryland_plantings(settlement,year);
"""


DRY_CROPS=frozenset({'millet','barley'})


def prepare(db, year):
    candidates=db.execute('''SELECT s.id,s.population,s.food,e.treasury,h.score
        FROM settlements s JOIN settlement_economy e ON e.settlement=s.id
        JOIN hazard_survey_findings h ON h.settlement=s.id AND h.kind='drought'
          AND h.year=(SELECT max(v.year) FROM hazard_surveys v WHERE v.settlement=s.id AND v.year BETWEEN ?-4 AND ?-1)
        WHERE s.shortage=0 AND s.population>=100 AND h.score>=32
        ORDER BY s.id''',(year,year)).fetchall()
    for sid,population,food,funds,score in candidates:
        grain=min(24,score//6,max(0,food-population)//5,max(0,funds-10)*2)
        if grain<4:
            continue
        cost=(grain+1)//2
        db.execute('UPDATE settlements SET food=food-? WHERE id=?',(grain,sid))
        db.execute('UPDATE settlement_economy SET treasury=treasury-? WHERE settlement=?',(cost,sid))
        db.execute('INSERT INTO dryland_reserves(settlement,year,priority,grain,funds) VALUES(?,?,?,?,?)',
                   (sid,year,score,grain,cost))


def allocations(db, year):
    candidates=db.execute('''SELECT f.id,f.settlement,f.area,r.grain,w.moisture,coalesce(i.irrigation,0)
        FROM dryland_reserves r JOIN farm_plots f ON f.settlement=r.settlement
        JOIN town_climate w ON w.settlement=r.settlement
        LEFT JOIN water_years i ON i.settlement=r.settlement AND i.year=r.year
        WHERE r.year=? AND w.moisture+coalesce(i.irrigation,0)/2<44
        ORDER BY f.settlement,f.soil,f.area DESC,f.id''',(year,))
    used={}
    plots={}
    for plot,sid,area,grain,moisture,irrigation in candidates:
        available=grain-used.get(sid,0)
        seed=max(1,(area+79)//80)
        if seed<=available:
            used[sid]=used.get(sid,0)+seed
            plots[plot]=(seed,min(10,3+(44-moisture-irrigation//2)//3))
    return plots


def planted(db, year, plot, sid, seed, crop, additional_food):
    db.execute('INSERT INTO dryland_plantings VALUES(?,?,?,?,?,?)',
               (plot,year,sid,seed,crop,additional_food))


def finish(db, year):
    reserves=db.execute('''SELECT r.settlement,r.grain,coalesce(sum(p.seed),0),
        coalesce(sum(p.additional_food),0) FROM dryland_reserves r
        LEFT JOIN dryland_plantings p ON p.settlement=r.settlement AND p.year=r.year
        WHERE r.year=? GROUP BY r.settlement ORDER BY r.settlement''',(year,)).fetchall()
    for sid,grain,released,gain in reserves:
        returned=grain-released
        db.execute('UPDATE settlements SET food=food+? WHERE id=?',(returned,sid))
        db.execute('UPDATE dryland_reserves SET released=?,returned=? WHERE settlement=? AND year=?',
                   (released,returned,sid,year))
        if released:
            record(db,year,'dryland_seed_used',None,
                   f'Settlement #{sid} planted {released} reserve seed and protected {gain} estimated food')


def inspect(db, sid):
    for year,risk,grain,funds,released,returned,gain in db.execute('''SELECT r.year,r.priority,r.grain,
        r.funds,r.released,r.returned,coalesce(sum(p.additional_food),0) FROM dryland_reserves r
        LEFT JOIN dryland_plantings p ON p.settlement=r.settlement AND p.year=r.year
        WHERE r.settlement=? GROUP BY r.year ORDER BY r.year DESC LIMIT 20''',(sid,)):
        print(f'Year {year} | drought risk {risk} | {funds} funds | reserved {grain} seed'
              f' | planted {released}, returned {returned} | estimated food protected {gain}')
