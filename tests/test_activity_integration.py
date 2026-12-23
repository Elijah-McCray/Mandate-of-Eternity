"""Integration regressions for geographic coverage, evidence and legal cash."""
import unittest
from unittest.mock import patch

from mandate import World
from mandate_sim.cultivation import foundation_audits, pill_audits, sect_relic_audits, breakthrough_pipeline
from mandate_sim.economy import cuisine_batches, person_cash
from mandate_sim.institutions import law_enforcement, tribunal_records, tribunal_rulings
from mandate_sim.tools import audit


class FixedRoll:
    def __init__(self, value=0):
        self.value=value

    def randrange(self, n):
        return self.value % n


class ActivityIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.world=World(':memory:')
        cls.world.initialize(100,42,'cultivation',40)

    @classmethod
    def tearDownClass(cls):
        cls.world.close()

    def setUp(self):
        self.db=self.world.db
        self.db.execute('SAVEPOINT activity_test')

    def tearDown(self):
        self.db.execute('ROLLBACK TO activity_test')
        self.db.execute('RELEASE activity_test')

    def adults(self, count=2):
        return [r[0] for r in self.db.execute(
            'SELECT id FROM people WHERE death IS NULL AND birth<=-18 ORDER BY id LIMIT ?', (count,))]

    def add_site(self,n):
        return self.db.execute("""INSERT INTO settlements(name,x,y,terrain,fertility,qi,capacity,food,population)
            VALUES(?,?,?,'grassland',50,50,100,100,0)""",(f'Test Site {n}',1000+n,2000+n)).lastrowid

    def add_sect(self,pid):
        org=self.db.execute("""INSERT INTO organizations(kind,name,home,founder,leader,founded,house)
            VALUES('sect','Test Sect',1,?,?,0,'Test')""",(pid,pid)).lastrowid
        self.db.execute("INSERT INTO memberships(person,organization,kind,joined) VALUES(?,?,'sect',0)",(pid,org))
        return org

    def test_late_settlement_and_adult_actor(self):
        site=0
        for n in range(12):
            site=self.add_site(n)
        self.assertGreater(site,12)
        child,adult=self.adults()
        self.db.execute('UPDATE people SET home=?,birth=-4 WHERE id=?',(site,child))
        self.db.execute('UPDATE people SET home=? WHERE id=?',(site,adult))
        with patch.object(cuisine_batches,'rng_for',return_value=FixedRoll()):
            cuisine_batches._step_cuisine(self.db,1,42)
        self.assertEqual(self.db.execute('SELECT cook FROM cuisine_batches WHERE settlement=?',(site,)).fetchone(),(adult,))
        self.assertEqual(cuisine_batches._ingredient_state(self.db,site,True,True),'normal')

    def test_sect_audit_requires_actual_member(self):
        pid=self.adults(1)[0]
        with patch.object(sect_relic_audits,'rng_for',return_value=FixedRoll()):
            sect_relic_audits._step_relics(self.db,1,42)
            self.assertEqual(self.db.execute('SELECT count(*) FROM relic_audit_logs').fetchone()[0],0)
            self.add_sect(pid)
            sect_relic_audits._step_relics(self.db,1,42)
        self.assertEqual(self.db.execute('SELECT custodian FROM relic_audit_logs').fetchone(),(pid,))

    def test_foundation_observes_personal_state(self):
        pid,other=self.adults()
        self.db.execute('INSERT INTO cultivation_foundations(person,quality,strain) VALUES(?,95,80)',(pid,))
        with patch.object(foundation_audits,'rng_for',return_value=FixedRoll()):
            foundation_audits._step_foundation_audits(self.db,1,42)
        self.assertEqual(self.db.execute('SELECT cultivator,stability_pct,status FROM foundation_audit_logs').fetchone(),
                         (pid,20,'fractured'))
        local=breakthrough_pipeline._personal_audit_evidence(self.db,pid,1)
        self.assertTrue(any(f.code=='FOUNDATION_AUDIT_EVIDENCE' and f.impact==0 for f in local))
        self.assertFalse(breakthrough_pipeline._personal_audit_evidence(self.db,other,1))
        self.assertFalse(breakthrough_pipeline._personal_audit_evidence(self.db,pid,10))

    def test_pill_inspection_links_real_unexpired_stock(self):
        pid=self.adults(1)[0]
        org=self.add_sect(pid)
        batch=self.db.execute("""INSERT INTO alchemy_batches(sect,settlement,brewer,formula,made,expires,quality,produced,remaining)
            VALUES(?,1,?,'test',0,5,90,4,4)""",(org,pid)).lastrowid
        self.db.execute("""INSERT INTO alchemy_batch_profiles(batch,pill_kind,purity_pct,toxicity_pct,grade,assessed_year,assessment_basis)
            VALUES(?,'qi_gathering',80,10,'masterwork',0,'recorded')""",(batch,))
        with patch.object(pill_audits,'rng_for',return_value=FixedRoll()):
            pill_audits._step_pill_audits(self.db,1,42)
            pill_audits._step_pill_audits(self.db,1,42)
        self.assertEqual(self.db.execute('SELECT batch,potency_pct,verdict FROM pill_audit_logs').fetchall(),
                         [(batch,80,'pure')])
        self.assertEqual(self.db.execute('SELECT remaining FROM alchemy_batches WHERE id=?',(batch,)).fetchone(),(4,))

    def test_real_fine_receipt_conserves_currency_and_is_not_double_counted(self):
        judge,offender=self.adults()
        bench=self.db.execute("""INSERT INTO tribunal_benches(settlement,opened_year,magistrate,trust,status)
            VALUES(1,0,?,68,'active')""",(judge,)).lastrowid
        offense=self.db.execute("""INSERT INTO offense_records(settlement,offender,offense_kind,occurred_year,severity,fine_due,status)
            VALUES(1,?,'contract_breach',0,2,6,'warrant')""",(offender,)).lastrowid
        self.assertTrue(person_cash.credit(self.db,offender,10))
        cash=person_cash.balance(self.db,offender)
        treasury=self.db.execute('SELECT treasury FROM settlement_economy WHERE settlement=1').fetchone()[0]
        law_enforcement._process_enforcement(self.db,1,42)
        self.assertEqual(person_cash.balance(self.db,offender),cash-6)
        self.assertEqual(self.db.execute('SELECT treasury FROM settlement_economy WHERE settlement=1').fetchone()[0],treasury+6)
        self.assertEqual(self.db.execute('SELECT fine_paid,status FROM offense_records WHERE id=?',(offense,)).fetchone(),(6,'settled'))
        receipt=self.db.execute('SELECT enforcement_action FROM tribunal_fine_receipts').fetchone()[0]
        self.assertFalse(tribunal_records.record_collection(self.db,receipt))
        self.assertEqual(self.db.execute('SELECT fines_collected FROM tribunal_benches WHERE id=?',(bench,)).fetchone(),(6,))
        self.assertFalse([f for f in audit.run(self.db) if f.name=='tribunal receipt linkage'])

    def test_verdict_references_only_local_actual_offense(self):
        judge,offender,remote=self.adults(3)
        other=self.add_site(99)
        self.db.execute('UPDATE people SET home=? WHERE id=?',(other,remote))
        self.db.execute("""INSERT INTO tribunal_benches(settlement,opened_year,magistrate,trust,status)
            VALUES(1,0,?,68,'active')""",(judge,))
        self.db.execute("""INSERT INTO offense_records(settlement,offender,offense_kind,occurred_year,severity,fine_due,status)
            VALUES(?,?,'contract_breach',0,2,6,'warrant')""",(other,remote))
        local=self.db.execute("""INSERT INTO offense_records(settlement,offender,offense_kind,occurred_year,severity,fine_due,status)
            VALUES(1,?,'contract_breach',0,2,6,'warrant')""",(offender,)).lastrowid
        with patch.object(tribunal_rulings,'rng_for',return_value=FixedRoll()):
            tribunal_rulings._step_rulings(self.db,1,42)
        self.assertEqual(self.db.execute('SELECT settlement,offense_id,offense_link_verified FROM institutional_tribunal_rulings').fetchone(),
                         (1,local,1))

    def test_assessment_no_arbitrary_24_person_cap(self):
        people=self.adults(30)
        self.db.executemany('UPDATE people SET realm=1,progress=180 WHERE id=?',((p,) for p in people))
        breakthrough_pipeline.step_pipeline(self.db,1)
        self.assertEqual(self.db.execute('SELECT count(*) FROM breakthrough_assessments WHERE year=1').fetchone()[0],30)
        before=self.db.total_changes
        breakthrough_pipeline.step_pipeline(self.db,1)
        self.assertEqual(self.db.total_changes,before)

if __name__=='__main__':
    unittest.main()
