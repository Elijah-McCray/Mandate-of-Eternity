"""Pay civic construction crews from the funded project budget."""

SCHEMA = """
CREATE TABLE project_labor_budgets(
    project INTEGER PRIMARY KEY REFERENCES civic_projects(id), allocated INTEGER NOT NULL CHECK(allocated>=0),
    paid INTEGER NOT NULL DEFAULT 0 CHECK(paid BETWEEN 0 AND allocated),
    refunded INTEGER NOT NULL DEFAULT 0 CHECK(refunded>=0 AND paid+refunded<=allocated)
);
CREATE TABLE project_wages(
    project INTEGER NOT NULL REFERENCES project_labor_budgets(project), year INTEGER NOT NULL,
    person INTEGER NOT NULL REFERENCES people(id), household INTEGER REFERENCES households(id),
    amount INTEGER NOT NULL CHECK(amount>0), PRIMARY KEY(project,year,person)
);
CREATE INDEX wages_by_worker ON project_wages(person,year DESC);
"""


def fund(db, project, funds):
    db.execute('INSERT OR IGNORE INTO project_labor_budgets(project,allocated) VALUES(?,?)',
               (project,funds//2))


def pay(db, year):
    projects=db.execute('''SELECT id,settlement,started,due,funds FROM civic_projects
        WHERE state='building' AND started<? ORDER BY id''',(year,)).fetchall()
    for project,town,started,due,funds in projects:
        fund(db,project,funds)
        budget,paid=db.execute('SELECT allocated,paid FROM project_labor_budgets WHERE project=?',
                             (project,)).fetchone()
        if db.execute('SELECT 1 FROM project_wages WHERE project=? AND year=? LIMIT 1',
                      (project,year)).fetchone():
            continue
        available=budget-paid
        if not available:
            continue
        installment=min(available,max(1,(available+max(1,due-year+1)-1)//max(1,due-year+1)))
        workers=db.execute('''SELECT p.id,m.household,f.qualified FROM people p JOIN professions f ON f.person=p.id
            LEFT JOIN household_members m ON m.person=p.id AND m.departed IS NULL
            WHERE p.home=? AND p.death IS NULL AND ?-p.birth BETWEEN 18 AND 65
              AND f.profession IN ('artisan','miner','farmer')
              AND NOT EXISTS(SELECT 1 FROM away_residents a WHERE a.person=p.id)
              AND NOT EXISTS(SELECT 1 FROM illness_episodes i WHERE i.person=p.id AND i.resolved IS NULL)
              AND NOT EXISTS(SELECT 1 FROM project_wages w WHERE w.person=p.id AND w.year=?)
            ORDER BY f.qualified DESC,CASE f.profession WHEN 'artisan' THEN 0 WHEN 'miner' THEN 1 ELSE 2 END,
              (p.id+?)%100003,p.id LIMIT 8''',(town,year,year,year)).fetchall()
        for person,household,qualified in workers:
            if installment<=0:
                break
            amount=min(installment,2+qualified)
            if household is not None:
                db.execute('UPDATE households SET savings=savings+? WHERE id=? AND dissolved IS NULL',
                           (amount,household))
            else:
                db.execute('''INSERT INTO personal_savings VALUES(?,?) ON CONFLICT(person)
                    DO UPDATE SET amount=personal_savings.amount+excluded.amount''',(person,amount))
            db.execute('INSERT INTO project_wages VALUES(?,?,?,?,?)',(project,year,person,household,amount))
            db.execute('UPDATE project_labor_budgets SET paid=paid+? WHERE project=?',(amount,project))
            installment-=amount


def close(db, project, town, funds):
    fund(db,project,funds)
    allocated,paid,refunded=db.execute('SELECT allocated,paid,refunded FROM project_labor_budgets WHERE project=?',
                                      (project,)).fetchone()
    balance=allocated-paid-refunded
    if balance:
        db.execute('UPDATE settlement_economy SET treasury=treasury+? WHERE settlement=?',(balance,town))
        db.execute('UPDATE project_labor_budgets SET refunded=refunded+? WHERE project=?',(balance,project))


def inspect(db, project, page=1):
    if not 1<=page<=1000000:
        raise ValueError('Invalid page')
    budget=db.execute('SELECT allocated,paid,refunded FROM project_labor_budgets WHERE project=?',
                      (project,)).fetchone()
    if not budget:
        print('No labor budget recorded.')
        return
    print(f'Labor budget {budget[0]} | paid {budget[1]} | refunded {budget[2]}')
    for year,person,household,amount in db.execute('''SELECT year,person,household,amount FROM project_wages
        WHERE project=? ORDER BY year DESC,person LIMIT 15 OFFSET ?''',(project,(page-1)*15)):
        print(f'{year} | worker #{person} | household {household or "-"} | {amount} coins')
