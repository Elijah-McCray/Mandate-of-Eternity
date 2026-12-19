"""Physiological consequences of already-recorded canonical tonic use."""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE pill_consumption_logs(
    id INTEGER PRIMARY KEY,
    batch INTEGER NOT NULL REFERENCES alchemy_batches(id),
    consumer INTEGER NOT NULL REFERENCES people(id),
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    year INTEGER NOT NULL,
    strain_delta INTEGER NOT NULL,
    toxicity_snapshot INTEGER NOT NULL CHECK(toxicity_snapshot BETWEEN 0 AND 100),
    effect_note TEXT NOT NULL,
    UNIQUE(batch,consumer,year)
);
CREATE INDEX pcl_by_consumer ON pill_consumption_logs(consumer,year DESC,id DESC);
"""


def _has_table(db, name):
    return bool(db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)).fetchone())


def step(world, year):
    """Apply one side effect per ordinary alchemy distribution, never spend twice."""
    if not rules.get(world.db, 'pill-consumption-enabled') or not _has_table(world.db, 'alchemy_batch_profiles'):
        return
    rows = world.db.execute(
        '''SELECT c.batch,c.person,b.settlement,p.pill_kind,p.purity_pct,p.toxicity_pct
           FROM tonic_consumption c JOIN alchemy_batches b ON b.id=c.batch
           JOIN alchemy_batch_profiles p ON p.batch=b.id
           WHERE c.year=? AND NOT EXISTS(
             SELECT 1 FROM pill_consumption_logs l
             WHERE l.batch=c.batch AND l.consumer=c.person AND l.year=c.year
           ) ORDER BY c.batch,c.person''', (year,)
    ).fetchall()
    has_strain = _has_table(world.db, 'meridian_strain_records')
    for batch, person, site, kind, purity, toxicity in rows:
        delta = -max(2, purity // 10) if kind in ('detox', 'meridian_calm') else max(0, toxicity // 7 - purity // 35)
        note = (f'{kind} cleared meridian residue.' if delta < 0 else
                f'{kind} dose carried {toxicity}% toxicity and changed strain {delta:+d}.')
        if has_strain and delta:
            world.db.execute(
                '''UPDATE meridian_strain_records
                   SET strain_load=max(0,min(100,strain_load+?)),updated_year=? WHERE person=?''',
                (delta, year, person),
            )
        world.db.execute(
            '''INSERT INTO pill_consumption_logs
               (batch,consumer,settlement,year,strain_delta,toxicity_snapshot,effect_note)
               VALUES(?,?,?,?,?,?,?)''',
            (batch, person, site, year, delta, toxicity, note),
        )


def inspect(db, page=1):
    for lid, batch, person, site, year, delta, toxicity, note in page_rows(
        db, '''SELECT id,batch,consumer,settlement,year,strain_delta,toxicity_snapshot,effect_note
                FROM pill_consumption_logs ORDER BY year DESC,id DESC''', (), page,
    ):
        print(f'Dose #{lid} | batch #{batch} -> person #{person} at #{site} yr {year} | '
              f'toxicity {toxicity}% strain {delta:+d} | {note}')
