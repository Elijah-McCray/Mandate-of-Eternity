"""Follow-up care for recovered patients at local clinics."""
SCHEMA = """
CREATE TABLE clinical_followups(
    episode INTEGER PRIMARY KEY REFERENCES illness_episodes(id),
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    healer INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    protected_until INTEGER NOT NULL CHECK(protected_until>year)
);
CREATE INDEX followup_recurrence ON clinical_followups(protected_until,episode);
"""


def step(db,year):
    from mandate_sim.economy import labor_capacity
    towns=db.execute('''SELECT m.settlement,m.doses FROM medicine_stock m JOIN councils c
        ON c.settlement=m.settlement WHERE m.doses>0 AND c.policy='clinics' ORDER BY m.settlement''').fetchall()
    for site,doses in towns:
        staff=db.execute('''SELECT p.id FROM people p JOIN professions f ON f.person=p.id
            WHERE p.home=? AND p.death IS NULL AND f.profession='healer'
              AND NOT EXISTS(SELECT 1 FROM away_residents a WHERE a.person=p.id)
              AND NOT EXISTS(SELECT 1 FROM illness_episodes i WHERE i.person=p.id AND i.resolved IS NULL)
            ORDER BY f.qualified DESC,p.comprehension DESC,p.id LIMIT 8''',(site,)).fetchall()
        slots=labor_capacity.service_slots(db,year,(row[0] for row in staff),'medical service',8)
        if not slots:
            continue
        patients=db.execute('''SELECT e.id,e.resolved FROM illness_episodes e JOIN people p ON p.id=e.person
            JOIN treatments t ON t.episode=e.id WHERE p.home=? AND p.death IS NULL
              AND e.outcome='recovered' AND e.resolved=? AND NOT EXISTS(
                SELECT 1 FROM clinical_followups f WHERE f.episode=e.id)
              AND NOT EXISTS(SELECT 1 FROM away_residents a WHERE a.person=p.id)
            ORDER BY p.realm,e.id LIMIT ?''',(site,year-1,min(doses,len(slots)))).fetchall()
        for index,(episode,resolved) in enumerate(patients):
            db.execute('INSERT INTO clinical_followups VALUES(?,?,?,?,?)',
                       (episode,site,slots[index],year,resolved+12))
            labor_capacity.record_service(db,year,slots[index],'medical service','followup',episode)
        if patients:
            db.execute('UPDATE medicine_stock SET doses=doses-? WHERE settlement=?',(len(patients),site))


def inspect(db,person,page=1):
    if not 1<=page<=1000000:
        raise ValueError('Invalid page')
    rows=db.execute('''SELECT f.year,f.healer,f.settlement,e.illness,f.protected_until
        FROM clinical_followups f JOIN illness_episodes e ON e.id=f.episode WHERE e.person=?
        ORDER BY f.year DESC,e.id DESC LIMIT 16 OFFSET ?''',(person,(page-1)*15)).fetchall()
    for year,healer,site,illness,until in rows[:15]:
        print(f'{year} | {illness} follow-up by #{healer} at #{site} | protection through {until}')
    if len(rows)>15:
        print(f'More follow-ups on page {page+1}.')

