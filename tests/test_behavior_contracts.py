"""Fast behavioral checks of real simulation accounting and scheduling APIs."""
import unittest

from mandate import World
from mandate_sim.cultivation import energy, beast_bonds
from mandate_sim.economy import labor_capacity
from mandate_sim.runtime import scheduler


class BehaviorContracts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.world = World(':memory:')
        cls.world.initialize(40, 42, 'cultivation')

    @classmethod
    def tearDownClass(cls):
        cls.world.close()

    def setUp(self):
        self.db = self.world.db
        self.db.execute('SAVEPOINT behavior')

    def tearDown(self):
        self.db.execute('ROLLBACK TO behavior')
        self.db.execute('RELEASE behavior')

    def channel(self, name, reserve, injury=0):
        self.db.execute('''INSERT OR REPLACE INTO qi_channels
            (person,channel,opened,depth,reserve,injury,reviewed) VALUES(1,?,0,1,?,?,0)''',
                        (name, reserve, injury))

    def reserve(self, name):
        return self.db.execute('SELECT reserve FROM qi_channels WHERE person=1 AND channel=?',
                               (name,)).fetchone()[0]

    def test_spend_conserves_energy(self):
        self.channel('test-a', 20)
        self.channel('test-b', 10)
        # Use a fresh person with no other channels in this fixture.
        before = self.db.execute(
            'SELECT sum(reserve) FROM qi_channels WHERE person=1').fetchone()[0]
        paid = energy.spend(self.db, 1, 1, 'conservation-test', 15)
        after = self.db.execute('SELECT sum(reserve) FROM qi_channels WHERE person=1').fetchone()[0]
        recorded = self.db.execute("""SELECT sum(units) FROM channel_expenditure
            WHERE person=1 AND year=1 AND purpose='conservation-test'""").fetchone()[0]
        self.assertEqual(before - after, paid)
        self.assertEqual(paid, 15)
        self.assertEqual(recorded, paid)

    def test_failed_withdrawal_preserves_stock(self):
        self.channel('test-a', 10)
        self.assertFalse(energy.withdraw(self.db, 1, 'test-a', 11))
        self.assertEqual(self.reserve('test-a'), 10)

    def test_injury_blocks_healthy_withdrawal(self):
        self.channel('test-a', 20, 15)
        self.assertFalse(energy.withdraw(self.db, 1, 'test-a', 1, healthy=True))
        self.assertEqual(self.reserve('test-a'), 20)

    def test_floor_protects_reserves(self):
        self.channel('test-a', 10)
        self.assertFalse(energy.withdraw(self.db, 1, 'test-a', 6, floor=5))
        self.assertTrue(energy.withdraw(self.db, 1, 'test-a', 5, floor=5))
        self.assertEqual(self.reserve('test-a'), 5)

    def test_invalid_withdrawal(self):
        for amount in (-1, 0.5, '3'):
            with self.subTest(amount=amount), self.assertRaises(ValueError):
                energy.withdraw(self.db, 1, 'test-a', amount)

    def test_missing_channel_deposit(self):
        self.assertFalse(energy.deposit(self.db, 1, 'missing-test-channel', 1))

    def test_scheduler_cancel_is_idempotent(self):
        event = scheduler.schedule(self.db, due_tick=12, kind='test-cancel')
        self.assertTrue(scheduler.cancel(self.db, event))
        self.assertFalse(scheduler.cancel(self.db, event))
        self.assertEqual(self.db.execute('SELECT state FROM scheduled_events WHERE id=?',
                                         (event,)).fetchone()[0], 'cancelled')

    def test_cancel_subject_respects_kind(self):
        one = scheduler.schedule(self.db, due_tick=12, kind='test-a',
                                 subject_type='test', subject_id=1)
        two = scheduler.schedule(self.db, due_tick=13, kind='test-b',
                                 subject_type='test', subject_id=1)
        self.assertEqual(scheduler.cancel_subject(self.db, 'test', 1, kind='test-a'), 1)
        states = dict(self.db.execute(
            'SELECT id,state FROM scheduled_events WHERE id IN (?,?)', (one, two)))
        self.assertEqual(states[one], 'cancelled')
        self.assertEqual(states[two], 'pending')

    def test_cancelled_dedupe_key_can_be_reused(self):
        event = scheduler.schedule(self.db, due_tick=12, kind='test', dedupe_key='test-reuse')
        scheduler.cancel(self.db, event)
        replacement = scheduler.schedule(self.db, due_tick=15, kind='test', dedupe_key='test-reuse')
        self.assertNotEqual(event, replacement)

    def test_capacity_rejects_backdating(self):
        labor_capacity.whole_capacity(self.db, 5, 'person', 1, 'test-backdate', 365)
        with self.assertRaises(ValueError):
            labor_capacity.whole_capacity(self.db, 4, 'person', 1, 'test-backdate', 365)

    def test_empty_guidance_does_not_create_records(self):
        before = self.db.execute('SELECT count(*) FROM expedition_beast_guides').fetchone()[0]
        self.assertEqual(beast_bonds.assistance(self.db, 1, 999999, 1, []), 0)
        self.assertEqual(self.db.execute(
            'SELECT count(*) FROM expedition_beast_guides').fetchone()[0], before)


def withdrawal_case(stock, requested, floor, injury):
    def test(self):
        self.channel('boundary', stock, injury)
        expected = injury < 15 and stock >= requested + floor
        actual = energy.withdraw(self.db, 1, 'boundary', requested, floor, healthy=True)
        self.assertEqual(actual, expected)
        self.assertEqual(self.reserve('boundary'), stock - requested if expected else stock)
    return test


for stock in (0, 1, 10, 50, 100):
    for requested in (0, 1, 9, 10, 51, 101):
        for floor in (0, 5):
            for injury in (0, 14, 15):
                name = f'test_withdraw_{stock}_{requested}_{floor}_{injury}'
                setattr(BehaviorContracts, name, withdrawal_case(stock, requested, floor, injury))


if __name__ == '__main__':
    unittest.main()
