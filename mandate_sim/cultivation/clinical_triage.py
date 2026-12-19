"""Clinical triage records and remedy efficacy scoring for spiritual medicine.

Implements Section 101 of the Mandate of Eternity specification:
- Evaluates real `infirmary_cases` against available `formula_experiments`
  (`decoction`/`salve`) and `herb_gardens` stock to log diagnostic confidence
  and treatment efficacy without prescribing real-world medical procedures.
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE clinical_triage_records(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    infirmary_case INTEGER REFERENCES infirmary_cases(id),
    year INTEGER NOT NULL,
    diagnostic_confidence INTEGER NOT NULL CHECK(diagnostic_confidence BETWEEN 0 AND 100),
    remedy_purity INTEGER NOT NULL CHECK(remedy_purity BETWEEN 0 AND 100),
    efficacy_score INTEGER NOT NULL CHECK(efficacy_score BETWEEN 0 AND 100),
    triage_tier TEXT NOT NULL CHECK(triage_tier IN ('routine','priority','critical'))
);
CREATE INDEX clin_triage_by_site ON clinical_triage_records(settlement,year DESC,id DESC);
"""


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def step_triage(db, year):
    """Score active infirmary cases using local remedy purity and herb stock."""
    if not _has_table(db, 'infirmary_cases') or not _has_table(db, 'sect_infirmaries'):
        return
    cases = db.execute(
        '''SELECT c.id,i.settlement,c.severity,i.readiness
           FROM infirmary_cases c
           JOIN sect_infirmaries i ON i.id=c.infirmary
           WHERE c.admitted_year=? ORDER BY c.severity DESC,c.id LIMIT 20''',
        (year,),
    ).fetchall()
    for cid, site, sev, ready in cases:
        remedy_pur = 52
        if _has_table(db, 'formula_experiments'):
            row = db.execute(
                '''SELECT max(purity) FROM formula_experiments
                   WHERE settlement=? AND formula_kind IN ('decoction','salve')''',
                (site,),
            ).fetchone()
            if row and row[0] is not None:
                remedy_pur = row[0]
        conf = max(20, min(100, (ready * 2 + remedy_pur) // 3))
        eff = max(10, min(100, (conf + remedy_pur) // 2 - sev * 4))
        tier = 'critical' if sev >= 4 else ('priority' if sev >= 2 else 'routine')
        db.execute(
            '''INSERT INTO clinical_triage_records
               (settlement,infirmary_case,year,diagnostic_confidence,remedy_purity,
                efficacy_score,triage_tier)
               VALUES(?,?,?,?,?,?,?)''',
            (site, cid, year, conf, remedy_pur, eff, tier),
        )


def step(world, year):
    if not rules.get(world.db, 'clinical-triage-enabled'):
        return
    step_triage(world.db, year)


def inspect(db, page=1):
    for tid, site, cid, yr, conf, pur, eff, tier in page_rows(
        db,
        '''SELECT id,settlement,infirmary_case,year,diagnostic_confidence,
                  remedy_purity,efficacy_score,triage_tier
           FROM clinical_triage_records ORDER BY year DESC,efficacy_score DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Triage #{tid} site #{site} case #{cid or "-"} [{tier}] yr {yr} '
            f'| conf {conf}% pur {pur}% eff {eff}%'
        )
