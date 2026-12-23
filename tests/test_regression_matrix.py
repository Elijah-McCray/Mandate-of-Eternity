"""Fast in-memory regression checks for schema, scheduling and accounting."""
import unittest
import sqlite3
import tempfile
from contextlib import closing, redirect_stdout, redirect_stderr
from io import StringIO
from pathlib import Path
from unittest.mock import patch

from mandate import World, DOMAINS, interactive, main
from mandate_sim.runtime import scheduler
from mandate_sim.economy import labor_capacity
from mandate_sim.cultivation import beast_bonds, energy


class RegressionMatrix(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.world = World(':memory:')
        cls.world.initialize(100, 42, 'cultivation')

    @classmethod
    def tearDownClass(cls):
        cls.world.close()

    def setUp(self):
        self.db = self.world.db
        self.db.execute('SAVEPOINT regression')

    def tearDown(self):
        self.db.execute('ROLLBACK TO regression')
        self.db.execute('RELEASE regression')

    def test_foreign_keys(self):
        self.assertEqual(self.db.execute('PRAGMA foreign_keys').fetchone()[0], 1)
        self.assertEqual(self.db.execute('PRAGMA foreign_key_check').fetchall(), [])

    def test_distinct_tribunal_and_artifact_history_schemas(self):
        expected = {
            'tribunal_rulings': {'bench', 'docket', 'fine'},
            'institutional_tribunal_rulings': {'settlement', 'dispute_kind', 'restitution'},
            'artifact_appraisals': {'artifact', 'claimed_quality', 'verified'},
            'artifact_provenance_appraisals': {'settlement', 'flaw_count', 'verdict'},
            'economic_labor_periods': {'year', 'person', 'available_days'},
        }
        for table, columns in expected.items():
            with self.subTest(table=table):
                self.assertTrue(columns <= {r[1] for r in self.db.execute(f'PRAGMA table_info({table})')})
        for index, table in (
            ('ruin_expeditions_by_site_yr', 'ruin_expeditions'),
            ('clinic_audit_logs_by_site_yr', 'clinic_audit_logs'),
            ('succession_audit_logs_by_site_yr', 'succession_audit_logs'),
            ('workshop_safety_audits_by_site_yr', 'workshop_safety_audits'),
        ):
            self.assertEqual(self.db.execute(
                'SELECT tbl_name FROM sqlite_master WHERE type=? AND name=?',
                ('index', index)).fetchone(), (table,))

    def test_cuisine_reads_actual_granary_key(self):
        from mandate_sim.economy.cuisine_batches import _ingredient_state
        self.db.execute(
            "INSERT INTO granary_reserves(settlement,capacity,stock_units,status,updated_year) "
            "VALUES(1,100,0,'empty',0)")
        self.assertEqual(_ingredient_state(self.db, 1, True, True), 'scarce')

    def test_audit_available_before_first_year(self):
        from mandate_sim.tools import audit
        self.assertFalse([f for f in audit.run(self.db, True) if f.name not in audit.TRANSIENT])

    def test_registry_commands_unique(self):
        self.assertTrue(DOMAINS.queries)
        for name, query in DOMAINS.queries.items():
            with self.subTest(command=name):
                self.assertEqual(name, query.command)
                self.assertTrue(callable(query.display))
                self.assertEqual(query.usage.count('[PAGE]'), int(query.paginated))

    def test_registered_observer_queries_execute_read_only(self):
        for name, query in DOMAINS.queries.items():
            variants = [[] if query.global_query else ['1']]
            if query.paginated:
                variants.append(['2'] if query.global_query else ['1', '2'])
            if not query.global_query:
                variants.append(['9223372036854775807'])
            for args in variants:
                with self.subTest(command=name, args=args):
                    with redirect_stdout(StringIO()):
                        self.assertTrue(DOMAINS.dispatch(self.db, name, args))
                    self.assertEqual(self.db.execute('PRAGMA query_only').fetchone()[0], 0)

    def test_cli_recovers_from_out_of_range_identity(self):
        output = StringIO()
        with patch('builtins.input', side_effect=['person 99999999999999999999999999',
                                                  'stats', 'quit']), redirect_stdout(output):
            interactive(self.world)
        self.assertIn('Invalid command:', output.getvalue())
        self.assertGreaterEqual(output.getvalue().count('Living:'), 2)

    def test_scheduler_deduplication(self):
        first = scheduler.schedule(self.db, due_tick=50, kind='regression',
                                   dedupe_key='regression:1')
        second = scheduler.schedule(
            self.db, due_tick=70, kind='regression', dedupe_key='regression:1')
        self.assertEqual(first, second)
        self.assertEqual(self.db.execute('SELECT due_tick FROM scheduled_events WHERE id=?',
                                         (first,)).fetchone()[0], 50)

    def test_scheduler_rejects_invalid_ticks(self):
        for tick in (-1, -100):
            with self.subTest(tick=tick), self.assertRaises(ValueError):
                scheduler.schedule(self.db, due_tick=tick, kind='regression')

    def test_scheduler_rejects_empty_kind(self):
        for kind in ('', ' '):
            with self.subTest(kind=kind), self.assertRaises(ValueError):
                scheduler.schedule(self.db, due_tick=10, kind=kind)

    def test_capacity_is_idempotent(self):
        a = labor_capacity.whole_capacity(self.db, 1, 'person', 1, 'regression', 200)
        b = labor_capacity.whole_capacity(self.db, 1, 'person', 1, 'regression', 200)
        self.assertEqual(a, b)

    def test_capacity_carries_fraction(self):
        a = labor_capacity.whole_capacity(self.db, 1, 'person', 1, 'regression', 200)
        b = labor_capacity.whole_capacity(self.db, 2, 'person', 1, 'regression', 200)
        self.assertEqual(a + b, 1)

    def test_capacity_rejects_negative(self):
        with self.assertRaises(ValueError):
            labor_capacity.whole_capacity(self.db, 1, 'person', 1, 'regression', -1)

    def test_energy_rejects_invalid_spend(self):
        for amount in (-1, 1.5, '2'):
            with self.subTest(amount=amount), self.assertRaises(ValueError):
                energy.spend(self.db, 1, 1, 'regression', amount)

    def test_energy_zero_spend(self):
        self.assertEqual(energy.spend(self.db, 1, 1, 'regression', 0), 0)

    def test_missing_beast_guidance(self):
        self.assertEqual(beast_bonds.assistance(self.db, 1, 99999, 1, []), 0)


def column_test(table, columns):
    def test(self):
        if table.startswith('economic_labor_'):
            labor_capacity.capture(self.db, 1)
        actual = {row[1] for row in self.db.execute(f'PRAGMA table_info("{table}")')}
        self.assertTrue(actual, f'Missing table {table}')
        self.assertTrue(set(columns) <= actual, f'{table}: missing {set(columns) - actual}')
    return test


# Contracts relied upon by annual phases, observer queries and save migrations.
CONTRACTS = {
    'people': 'id birth death home realm progress',
    'settlements': 'id food shortage population',
    'spirit_beasts': 'id species settlement passed vitality',
    'beast_bonds': 'id beast handler trust resonance ended_year status',
    'beast_bond_years': 'bond year feed_paid handler_bonus beast_bonus',
    'expedition_beast_guides': 'expedition beast handler year bonus',
    'beast_discipline_guidance': 'expedition beast skill bonus',
    'public_assessments': 'tournament person year examiner actual active claimed perceived published confidence appraisal event',
    'habitat_conditions': 'settlement year pollution pollution_known condition_model',
    'irrigation_networks': 'settlement capacity silt condition status',
    'scheduled_events': 'id due_tick state kind payload',
    'research_experiments': 'id site discipline subject protocol created',
    'economic_labor_periods': 'year person available_days reserved_days',
    'economic_labor_claims': 'year person activity days paid',
    'knowledge_provenance': 'person technique source_type',
    'sect_vault_access_evidence': 'access age loyalty membership_since',
    'artisan_apprenticeships': 'apprentice master settlement status',
    'illness_episodes': 'id resolved outcome',
    'qi_channels': 'person channel reserve injury',
    'beast_material_movements': 'settlement material action units',
    'history_archive_members': 'archive event',
    'research_experiment_projects': 'experiment project',
}

for table, columns in CONTRACTS.items():
    setattr(RegressionMatrix, 'test_contract_' + table, column_test(table, columns.split()))


def capacity_boundary(numerator):
    def test(self):
        units = labor_capacity.whole_capacity(self.db, 1, 'person', 1, 'boundary', numerator)
        self.assertEqual(units, numerator // 365)
        carry = self.db.execute("""SELECT remainder FROM economic_capacity_history
            WHERE year=1 AND owner_type='person' AND owner=1 AND activity='boundary'""").fetchone()[0]
        self.assertEqual(carry, numerator % 365)
    return test


def scheduler_tick(tick):
    def test(self):
        event = scheduler.schedule(self.db, due_tick=tick, kind='regression-boundary')
        row = self.db.execute(
            'SELECT due_tick,state FROM scheduled_events WHERE id=?', (event,)).fetchone()
        self.assertEqual(row, (tick, 'pending'))
    return test


for numerator in (0, 1, 2, 30, 90, 180, 200, 364, 365, 366, 400, 729, 730, 731, 1000, 3650):
    setattr(RegressionMatrix, f'test_capacity_boundary_{numerator}', capacity_boundary(numerator))

for tick in (0, 1, 2, 30, 100, 364, 365, 366, 730, 1000, 10000, 1000000):
    setattr(RegressionMatrix, f'test_scheduler_tick_{tick}', scheduler_tick(tick))


class WorldRegression(unittest.TestCase):
    def test_unsupported_version_does_not_attempt_feature_migration(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'future.db'
            with closing(sqlite3.connect(path)) as db:
                db.execute('CREATE TABLE meta(key TEXT PRIMARY KEY,value TEXT NOT NULL)')
                db.execute("INSERT INTO meta VALUES('version','999')")
                db.commit()
            with patch('mandate.research.upgrade_experiment_disciplines') as upgrade:
                with self.assertRaisesRegex(ValueError, 'Unsupported save version'):
                    World(path)
                upgrade.assert_not_called()

    def test_cli_refuses_unrelated_sqlite_file_before_writable_open(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'unrelated.db'
            with closing(sqlite3.connect(path)) as db:
                db.execute('CREATE TABLE unrelated(value TEXT)')
                db.execute("INSERT INTO unrelated VALUES('untouched')")
                db.commit()
            before = path.read_bytes()
            error_output = StringIO()
            with patch('sys.argv', ['mandate.py', str(path), '--batch']), redirect_stderr(error_output):
                with self.assertRaises(SystemExit) as result:
                    main()
            self.assertEqual(result.exception.code, 2)
            self.assertIn('no Mandate metadata', error_output.getvalue())
            self.assertEqual(path.read_bytes(), before)

    def test_deterministic_short_run(self):
        results = []
        for _ in range(2):
            with closing(World(':memory:')) as world:
                world.initialize(150, 123, 'cultivation')
                for _ in range(4):
                    world.step()
                self.assertEqual(world.year, 4)
                self.assertEqual(world.db.execute('PRAGMA foreign_key_check').fetchall(), [])
                results.append(world.db.execute('SELECT * FROM people ORDER BY id').fetchall())
        self.assertEqual(*results)

    def test_dawn_has_no_initial_cultivators(self):
        with closing(World(':memory:')) as world:
            world.initialize(80, 7, 'dawn')
            world.step()
            self.assertEqual(world.db.execute(
                'SELECT count(*) FROM people WHERE realm>0').fetchone()[0], 0)


if __name__ == '__main__':
    unittest.main()
