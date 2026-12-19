import contextlib
import io
import tempfile
import unittest
from pathlib import Path
from mandate import World


class WorldTests(unittest.TestCase):
    def test_determinism_and_persistence(self):
        with tempfile.TemporaryDirectory() as d:
            results = []
            for n in (1, 2):
                path = Path(d) / f'{n}.db'
                w = World(path)
                w.initialize(2000, 42, 'cultivation')
                for _ in range(20):
                    w.step()
                self.assertEqual(w.db.execute('PRAGMA foreign_key_check').fetchall(), [])
                for y, p, b, dth, _, _ in w.db.execute('SELECT * FROM yearly WHERE year>0 ORDER BY year'):
                    prev = w.db.execute(
                        'SELECT population FROM yearly WHERE year=?', (y - 1,)).fetchone()[0]
                    self.assertEqual(p, prev + b - dth)
                self.assertEqual(w.db.execute(
                    'SELECT count(*) FROM people c JOIN people m ON c.mother=m.id JOIN people f ON c.father=f.id WHERE c.birth<=m.birth OR c.birth<=f.birth').fetchone()[0], 0)
                child, parent = w.db.execute(
                    'SELECT id,mother FROM people WHERE mother IS NOT NULL LIMIT 1').fetchone()
                out = io.StringIO()
                with contextlib.redirect_stdout(out):
                    w.descendants(parent, 1)
                self.assertIn(str(child), out.getvalue())
                results.append(w.db.execute('SELECT * FROM people ORDER BY id').fetchall())
                w.close()
                w = World(path)
                self.assertEqual(w.year, 20)
                w.step()
                self.assertEqual(w.year, 21)
                w.close()
            self.assertEqual(results[0], results[1])

    def test_dawn(self):
        with tempfile.TemporaryDirectory() as d:
            w = World(Path(d) / 'dawn.db')
            w.initialize(100, 4, 'dawn')
            w.step()
            self.assertEqual(w.db.execute(
                'SELECT count(*) FROM people WHERE realm>0').fetchone()[0], 0)
            w.close()


if __name__ == '__main__':
    unittest.main()
