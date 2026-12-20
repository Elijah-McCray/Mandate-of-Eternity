"""Settlement clinic admissions linking patient strain, physician care, and fees.

Implements Sections 010, 053, and 101 of the Mandate of Eternity specification:
- Admits cultivators whose `meridian_strain_records.strain_load` exceeds safe
  thresholds into local `strain_clinic_admissions`.
- Debits treatment fees strictly from `household_budgets.savings` when
  available and lowers meridian strain upon successful treatment.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE strain_clinic_admissions(
    id INTEGER PRIMARY KEY,
    patient INTEGER NOT NULL REFERENCES people(id),
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    admitted_year INTEGER NOT NULL,
    fee_paid INTEGER NOT NULL DEFAULT 0 CHECK(fee_paid>=0),
    strain_before INTEGER NOT NULL CHECK(strain_before BETWEEN 0 AND 100),
    strain_after INTEGER NOT NULL CHECK(strain_after BETWEEN 0 AND 100),
    outcome TEXT NOT NULL CHECK(outcome IN ('recovered','stabilized','deferred_funds'))
);
CREATE INDEX ca_by_site_yr ON strain_clinic_admissions(settlement,admitted_year DESC,id DESC);
CREATE INDEX ca_by_patient ON strain_clinic_admissions(patient,admitted_year DESC);
"""


@dataclass(frozen=True)
class TreatmentResult:
    """Compact summary of a patient clinic admission."""
    strain_after: int
    outcome: str


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _step_clinics(db, year):
    if not _has_table(db, 'meridian_strain_records'):
        return
    patients = db.execute(
        '''SELECT p.id,p.home,m.strain_load
           FROM meridian_strain_records m
           JOIN people p ON p.id=m.person
           WHERE p.death IS NULL AND m.strain_load>=40
           ORDER BY m.strain_load DESC,p.id LIMIT 12'''
    ).fetchall()
    has_hb = _has_table(db, 'household_budgets')
    has_se = _has_table(db, 'settlement_economy')
    fee = 2
    for pid, site_id, before in patients:
        paid = 0
        if has_hb:
            if db.execute(
                'UPDATE household_budgets SET savings=savings-? WHERE head_person=? AND savings>=?',
                (fee, pid, fee),
            ).rowcount:
                paid = fee
                if has_se:
                    db.execute(
                        'UPDATE settlement_economy SET treasury=treasury+? WHERE settlement=?',
                        (fee, site_id),
                    )
        if has_hb and paid == 0:
            after = before
            outcome = 'deferred_funds'
        else:
            drop = 18 if paid >= fee else 10
            after = max(0, before - drop)
            outcome = 'recovered' if after < 28 else 'stabilized'
            db.execute(
                '''UPDATE meridian_strain_records
                   SET strain_load=?,updated_year=? WHERE person=?''',
                (after, year, pid),
            )
        db.execute(
            '''INSERT INTO strain_clinic_admissions
               (patient,settlement,admitted_year,fee_paid,strain_before,strain_after,outcome)
               VALUES(?,?,?,?,?,?,?)''',
            (pid, site_id, year, paid, before, after, outcome),
        )


def step(world, year):
    if not rules.get(world.db, 'clinic-patients-enabled'):
        return
    _step_clinics(world.db, year)


def inspect(db, page=1):
    """Display settlement clinic admissions and treatment outcomes."""
    for aid, pid, site_id, yr, fee, bef, aft, outcome in page_rows(
        db,
        '''SELECT id,patient,settlement,admitted_year,fee_paid,strain_before,strain_after,outcome
           FROM strain_clinic_admissions ORDER BY admitted_year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Clinic #{aid} | patient #{pid} (site #{site_id}) yr {yr} | '
            f'fee {fee} | strain {bef}->{aft} | {outcome}'
        )
