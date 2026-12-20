"""Observer menu regression checks using disposable in-memory worlds only."""

from contextlib import redirect_stdout
from io import StringIO
import unittest
from unittest.mock import patch

from mandate import DOMAINS, REALMS, World, interactive_explorer
from mandate_sim.tools.explorer import Catalog, Explorer, read_only


class ExplorerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.world = World(':memory:')
        cls.world.initialize(100, 42, 'cultivation', 40)

    @classmethod
    def tearDownClass(cls):
        cls.world.close()

    def setUp(self):
        self.db = self.world.db
        # The fixture is rolled back after each check; no real save is touched.
        self.db.execute('SAVEPOINT explorer_test')
        self.person, self.name = self.db.execute('SELECT id,name FROM people WHERE realm=1 ORDER BY id LIMIT 1').fetchone()
        self.org = self.db.execute('''INSERT INTO organizations(kind,name,home,founder,leader,founded,house)
            VALUES('sect','Explorer Test Sect',1,?,?,0,'ExplorerTest')''', (self.person,self.person)).lastrowid
        self.db.execute('INSERT INTO memberships(person,organization,kind,joined) VALUES(?,?,?,0)',
                        (self.person,self.org,'sect'))
        self.catalog = Catalog(self.db)

    def tearDown(self):
        self.db.execute('ROLLBACK TO explorer_test')
        self.db.execute('RELEASE explorer_test')

    def test_all_installed_tables_and_views_can_be_read(self):
        self.assertGreater(len(self.catalog.objects), 1000)
        before = self.db.total_changes
        with read_only(self.db):
            for table in self.catalog.objects:
                with self.subTest(table=table):
                    self.assertLessEqual(len(self.catalog.page(table)), 21)
        self.assertEqual(self.db.total_changes, before)
        self.assertEqual(self.db.execute('PRAGMA query_only').fetchone()[0], 0)

    def test_realm_membership_scope_and_link_navigation(self):
        before = self.db.total_changes
        rows = self.catalog.page('people', filters=(('realm','=',1),('death','is',None)), member_of=self.org)
        self.assertEqual([row['id'] for row in rows], [self.person])
        self.assertTrue(any(rel.target == 'people' and ('leader','id') in rel.pairs
                            for rel in self.catalog.outbound['organizations']))
        self.assertTrue(any(rel.source == 'organizations' for rel in self.catalog.inbound['people']))
        self.assertTrue(self.catalog.related_exists('memberships', (('organization', '=', self.org),)))
        self.assertFalse(self.catalog.related_exists('memberships', (('organization', '=', 999999),)))
        self.assertEqual(self.db.total_changes, before)

    def test_search_sort_and_pagination(self):
        first = self.catalog.page('people', sort='id')
        second = self.catalog.page('people', sort='id', page=2)
        self.assertEqual(first[20]['id'], second[0]['id'])
        self.assertEqual(self.catalog.page('organizations', search=('name','Explorer Test'))[0]['id'], self.org)
        with self.assertRaises(ValueError):
            self.catalog.page('people', sort='id; DROP TABLE people')

    def mock_menu(self, inputs):
        output = StringIO()
        before = self.db.total_changes
        with patch('builtins.input', side_effect=inputs), redirect_stdout(output):
            interactive_explorer(self.world)
        self.assertEqual(self.db.total_changes, before)
        return output.getvalue()

    def test_world_to_realm_to_actual_person(self):
        output = self.mock_menu(['3','1','2','1','1','q'])
        self.assertIn('Population by conventional realm', output)
        self.assertIn('Qi Refining', output)
        self.assertIn(self.name, output)
        self.assertIn('Detailed domain inspectors', output)

    def test_sect_directory_to_member_profile(self):
        output = self.mock_menu(['4','1','1','1','3','1','q'])
        self.assertIn('Explorer Test Sect', output)
        self.assertIn('Living members: 1', output)
        self.assertIn(self.name, output)
        self.assertIn('Complete person inspection', output)

    def test_universal_name_search(self):
        output = self.mock_menu(['11','Explorer Test Sect','1','1','q'])
        self.assertIn('Search results by record type', output)
        self.assertIn('Explorer Test Sect', output)
        self.assertIn('Living members: 1', output)

    def test_person_has_registered_inspectors(self):
        explorer = Explorer(self.world, DOMAINS, REALMS, lambda world: None)
        row = self.catalog.page('people', filters=(('id','=',self.person),))[0]
        labels = [label for label, _ in explorer.query_items(table='people', row=row)]
        self.assertIn('foundation PERSON', labels)
        self.assertGreater(len(labels), 40)

    def test_comparison_and_bookmarks_do_not_change_world(self):
        explorer = Explorer(self.world, DOMAINS, REALMS, lambda world: None)
        row = self.catalog.page('people', filters=(('id','=',self.person),))[0]
        before = self.db.total_changes
        output = StringIO()
        with redirect_stdout(output), patch('builtins.input', side_effect=[str(self.person), '1', 'b']):
            explorer.bookmark('people', row)
            explorer.compare_records('people')
        self.assertIn(('people',self.person), explorer.bookmarks)
        self.assertIn('Comparison', output.getvalue())
        self.assertEqual(self.db.total_changes, before)

    def test_explicit_menu_time_advancement(self):
        world = World(':memory:')
        try:
            world.initialize(50, 42, 'cultivation')
            with patch('builtins.input', side_effect=['15','1','q']), redirect_stdout(StringIO()):
                interactive_explorer(world)
            self.assertEqual(world.year, 1)
        finally:
            world.close()


if __name__ == '__main__':
    unittest.main()
