import unittest
from contextlib import closing

from mandate_sim.population import households
from mandate import World


class HouseholdTests(unittest.TestCase):
    def test_succession_and_estate_are_applied_once(self):
        with closing(World(':memory:')) as world:
            world.initialize(30, 42, 'mortals')
            db = world.db
            with db:
                db.execute('UPDATE people SET mother=1,father=2 WHERE id IN (3,4)')
                hid = db.execute('''INSERT INTO households(home,founder,partner,steward,founded,savings)
                    VALUES(1,1,2,1,0,15)''').lastrowid
                db.executemany('INSERT INTO household_members VALUES(?,?,?,0,NULL)',
                               ((hid, pid, 'partner') for pid in (1, 2)))
                db.execute('UPDATE people SET death=1 WHERE id=1')
                households.update_membership(db, 1)
                self.assertEqual(db.execute(
                    'SELECT steward,savings FROM households').fetchone(), (2, 15))
                db.execute('UPDATE people SET death=2 WHERE id=2')
                households.update_membership(db, 2)
                households.update_membership(db, 2)
                self.assertEqual(db.execute(
                    'SELECT dissolved,savings FROM households').fetchone(), (2, 0))
                self.assertEqual(db.execute('SELECT count(*),sum(amount) FROM household_estates').fetchone(),
                                 (2, 15))
                self.assertEqual(db.execute(
                    'SELECT sum(amount) FROM personal_savings').fetchone(), (15,))

    def test_recorded_siblings_and_first_cousins_cannot_pair(self):
        independent = (1, None, None, None, None, None, None)
        mother = (2, 9, 10, 30, 31, 40, 41)
        half_sibling = (3, 9, 11, 30, 31, 42, 43)
        cousin = (4, 12, 13, 30, 31, 44, 45)
        self.assertFalse(households.close_kin(independent, mother))
        self.assertTrue(households.close_kin(mother, half_sibling))
        self.assertTrue(households.close_kin(mother, cousin))


if __name__ == '__main__':
    unittest.main()
