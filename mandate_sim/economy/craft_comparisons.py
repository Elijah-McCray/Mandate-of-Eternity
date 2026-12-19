"""Independent documentary comparisons of ordinary craft output."""

from mandate_sim import research
from mandate_sim.economy import labor_capacity

SCHEMA = """
CREATE TABLE craft_comparisons(
    id INTEGER PRIMARY KEY, design INTEGER NOT NULL REFERENCES process_designs(id),
    first_work INTEGER NOT NULL REFERENCES production_orders(work),
    second_work INTEGER NOT NULL REFERENCES production_orders(work),
    reviewer INTEGER NOT NULL REFERENCES people(id), year INTEGER NOT NULL,
    difference INTEGER NOT NULL CHECK(difference BETWEEN 0 AND 100),
    conclusion TEXT NOT NULL CHECK(conclusion IN ('consistent','variable')),
    UNIQUE(first_work,second_work), CHECK(first_work<>second_work)
);
"""

ORDINARY = ('carpentry', 'masonry', 'recordkeeping',
            'cartography', 'textiles', 'pottery', 'calligraphy')


def step(db, year):
    """Step.

    Parameters: db, year.
    """
    rows = db.execute('''SELECT
        p.id,
        p.site,
        p.target
    FROM research_projects p JOIN process_designs d ON d.id=p.target
        WHERE p.kind='process' AND p.state='open' AND p.deadline>=? AND d.process IN (
          'wooden stool','writing desk','building tile','woven blanket','account ledger','regional map',
          'vessel','ink','wrap','embroidered sash','ceremonial robe') ORDER BY p.id''', (year,)).fetchall()
    for project, town, design in rows:
        works = db.execute('''SELECT
            work,
            operator,
            quality,
            settled
        FROM production_orders WHERE design=? AND site=?
            AND outcome='delivered' AND settled<=? AND settled>=? ORDER BY settled,work''',
                           (design, town, year, year - 8)).fetchall()
        if len(works) < 2:
            continue
        for second_index, (second, operator, quality, _) in enumerate(works[1:], 1):
            first = next((w for w in works[:second_index] if w[1] != operator), None)
            if not first:
                continue
            if db.execute('SELECT 1 FROM craft_comparisons WHERE first_work=? AND second_work=?',
                          (first[0], second)).fetchone():
                continue
            reviewers = db.execute('''SELECT
                p.id,
                p.comprehension
            FROM people p JOIN professions f ON f.person=p.id
                WHERE p.home=? AND p.death IS NULL AND p.id NOT IN (?,?) AND f.profession IN ('scribe','artisan')
                  AND ?-p.birth>=18 AND NOT EXISTS(SELECT 1 FROM away_residents a WHERE a.person=p.id)
                ORDER BY p.comprehension DESC,p.id''', (town, first[1], operator, year)).fetchall()
            available = labor_capacity.service_slots(db, year, [row[0] for row in reviewers],
                                                     'research analysis', 8)
            if not available:
                continue
            person = available[0]
            mind = next(row[1] for row in reviewers if row[0] == person)
            research.join(db, project, person, year, 'contributor',
                          'independent review of craft records')
            difference = abs(first[2] - quality)
            conclusion = 'consistent' if difference <= 15 else 'variable'
            report = db.execute('''INSERT INTO craft_comparisons(design,first_work,second_work,reviewer,year,difference,
                conclusion) VALUES(?,?,?,?,?,?,?)''', (design, first[0], second, person, year, difference, conclusion)).lastrowid
            confidence = max(1, min(90, 40 + mind // 3 - difference // 2))
            if research.evidence(db, project, person, 'independent craft comparison', report, year,
                                 f'Independent operators produced lots with quality difference {difference}; {conclusion}.', confidence):
                labor_capacity.record_service(db, year, person, 'research analysis',
                                              'craft comparison', report)


def inspect(db, design, page=1):
    """Inspect.

    Parameters: db, design, page.
    """
    if not 1 <= page <= 1000000:
        raise ValueError('Invalid page')
    for identity, first, second, reviewer, year, difference, conclusion in db.execute('''SELECT
        id,
        first_work,
        second_work,
        reviewer,
        year,
        difference,
        conclusion
    FROM craft_comparisons WHERE design=? ORDER BY year DESC,id DESC
        LIMIT 15 OFFSET ?''', (design, (page - 1) * 15)):
        print(f'Comparison #{identity} | {year} | work #{first} / #{second} | reviewer #{reviewer} '
              f'| difference {difference} | {conclusion}')
