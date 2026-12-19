import contextlib
import io
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from mandate import SCHEMA, World
from mandate_sim.society import society


class SocietyTests(unittest.TestCase):
    def test_betrayal_requires_agreement_and_loyalty_matters(self):
        t = {k: 0 for k in society.traits(42, 1, 100, 0)}
        t['ambition'] = 100
        without, _ = society.evaluate(t, 'seek_status', 40, 20, 30, 0, 100)
        self.assertEqual(without['betray'], -1000)
        with_agreement, _ = society.evaluate(t, 'seek_status', 40, 20, 30, 1, 100)
        self.assertEqual(max(with_agreement, key=with_agreement.get), 'betray')
        t.update(loyalty=100, honesty=100, honor=100, kindness=100)
        loyal, _ = society.evaluate(t, 'seek_status', 40, 20, 30, 1, 100)
        self.assertNotEqual(max(loyal, key=loyal.get), 'betray')

    def test_emergence_and_traceability(self):
        with tempfile.TemporaryDirectory() as d:
            w = World(Path(d) / 'world.db')
            w.initialize(20000, 42, 'cultivation')
            for _ in range(8):
                w.step()
            self.assertEqual(w.db.execute('PRAGMA foreign_key_check').fetchall(), [])
            count = w.db.execute('SELECT sum(betrayals) FROM social_yearly').fetchone()[0]
            self.assertGreater(count, 0)
            events = w.db.execute(
                "SELECT d.actor,d.target,d.event,d.scores,d.factors FROM decisions d JOIN events e ON e.id=d.event WHERE e.kind='betrayal'").fetchall()
            self.assertEqual(len(events), count)
            for actor, target, event, scores, factors in events:
                self.assertNotEqual(actor, target)
                self.assertTrue(json.loads(factors)['commitment'])
                self.assertEqual(max(json.loads(scores), key=json.loads(scores).get), 'betray')
            actor, target, eid, *_ = events[0]
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                w.history(target)
                w.event(eid)
            self.assertIn('betrayal', out.getvalue())
            self.assertIn(f'#{actor}', out.getvalue())
            self.assertEqual(w.db.execute(
                'SELECT count(*) FROM relationships WHERE actor=target OR trust NOT BETWEEN 0 AND 100 OR resentment NOT BETWEEN 0 AND 100').fetchone()[0], 0)
            # Agreements can only be created with recorded consent.
            for (factors,) in w.db.execute("SELECT factors FROM decisions WHERE action='make_agreement'"):
                self.assertTrue(json.loads(factors)['target_consent'])
            w.close()

    def test_social_replay_and_full_logging(self):
        with tempfile.TemporaryDirectory() as d:
            states = []
            for i in range(2):
                w = World(Path(d) / f'{i}.db')
                w.initialize(3000, 73, 'cultivation')
                with w.db:
                    w.db.execute("UPDATE meta SET value='1' WHERE key='full_logging'")
                for _ in range(5):
                    w.step()
                if i == 1:
                    w.close()
                    w = World(Path(d) / f'{i}.db')
                for _ in range(5):
                    w.step()
                total = w.db.execute('SELECT sum(decisions) FROM social_yearly').fetchone()[0]
                self.assertEqual(w.db.execute(
                    'SELECT count(*) FROM decisions').fetchone()[0], total)
                states.append([w.db.execute(f'SELECT * FROM {table} ORDER BY rowid').fetchall()
                              for table in ('npc_state', 'relationships', 'decisions', 'social_yearly')])
                w.close()
            self.assertEqual(states[0], states[1])

    def test_upgrade_preserves_people(self):
        with tempfile.TemporaryDirectory() as d:
            for version in ('1', '2'):
                with self.subTest(version=version):
                    path = Path(d) / f'v{version}.db'
                    db = sqlite3.connect(path)
                    db.executescript(SCHEMA)
                    original = (1, 'Lin Tian', 1, -20, None, 80, None,
                                None, 1, 45, 55, 62, 53, 61, 0, 0, 0, 0)
                    with db:
                        db.executemany('INSERT INTO meta VALUES(?,?)',
                                       [('version', version), ('year', '0'), ('seed', '42'), ('preset', 'mortals')])
                        db.execute('INSERT INTO people VALUES(' +
                                   ','.join('?' * 18) + ')', original)
                        db.execute('INSERT INTO yearly VALUES(0,1,0,0,0,0)')
                    if version == '2':
                        society.install(db)
                        with db:
                            db.execute("INSERT INTO npc_state VALUES(1,'study',77,5,0)")
                    db.close()
                    with contextlib.closing(World(path)) as w:
                        self.assertEqual(w.meta('version'), '4')
                        self.assertEqual(w.db.execute(
                            'SELECT * FROM people').fetchone()[:-1], original)
                        if version == '2':
                            self.assertEqual(w.db.execute(
                                'SELECT reputation FROM npc_state').fetchone(), (77,))
                        w.step()
                        self.assertEqual(w.year, 1)
                        self.assertFalse(w.db.execute('PRAGMA foreign_key_check').fetchall())
