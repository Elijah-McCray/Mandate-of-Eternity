"""Finite-capacity workshop bays and serialized production job queues.

Implements Sections 021, 077, and 094 of the Mandate of Eternity specification:
- Models physical `workshop_bays` with explicit occupancy slots (`open`/`busy`/`maintenance`).
- Enforces serialized `workshop_queue_jobs` transitions (`queued` -> `running` ->
  `completed` / `cancelled`) so bays never execute unbounded parallel work.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE workshop_bays(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    bay_kind TEXT NOT NULL CHECK(bay_kind IN ('alchemy_kiln','anvil_bay','scribe_table','array_bench')),
    status TEXT NOT NULL CHECK(status IN ('open','busy','maintenance'))
);
CREATE TABLE workshop_queue_jobs(
    id INTEGER PRIMARY KEY,
    bay INTEGER NOT NULL REFERENCES workshop_bays(id),
    worker INTEGER NOT NULL REFERENCES people(id),
    queued_year INTEGER NOT NULL,
    started_year INTEGER,
    finished_year INTEGER,
    duration_years INTEGER NOT NULL CHECK(duration_years BETWEEN 1 AND 4),
    status TEXT NOT NULL CHECK(status IN ('queued','running','completed','cancelled'))
);
CREATE UNIQUE INDEX one_running_job_per_bay ON workshop_queue_jobs(bay) WHERE status='running';
CREATE INDEX wqj_by_bay_status ON workshop_queue_jobs(bay,status,queued_year,id);
"""

BAYS = ('alchemy_kiln', 'anvil_bay', 'scribe_table', 'array_bench')


@dataclass(frozen=True)
class QueueAdvance:
    """Compact summary of one annual workshop-queue scheduling pass."""
    started: int
    completed: int
    cancelled: int


def _seed_bays(db, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id LIMIT 12').fetchall()
    for (site_id,) in sites:
        cnt = db.execute(
            'SELECT count(*) FROM workshop_bays WHERE settlement=?', (site_id,)
        ).fetchone()[0]
        if cnt >= 2:
            continue
        rng = rng_for(seed, 'wbay-seed', site_id)
        for idx in range(2 - cnt):
            kind = BAYS[(rng.randrange(len(BAYS)) + idx) % len(BAYS)]
            db.execute(
                "INSERT INTO workshop_bays(settlement,bay_kind,status) VALUES(?,?,'open')",
                (site_id, kind),
            )


def _advance_queue(db, year):
    running = db.execute(
        '''SELECT j.id,j.bay,j.started_year,j.duration_years,p.death
           FROM workshop_queue_jobs j
           JOIN people p ON p.id=j.worker
           WHERE j.status='running' ORDER BY j.id LIMIT 32'''
    ).fetchall()
    completed = 0
    cancelled = 0
    for jid, bay_id, sy, dur, death in running:
        if death is not None:
            db.execute(
                "UPDATE workshop_queue_jobs SET status='cancelled',finished_year=? WHERE id=?",
                (year, jid),
            )
            db.execute("UPDATE workshop_bays SET status='open' WHERE id=?", (bay_id,))
            cancelled += 1
        elif sy is not None and year - sy >= dur:
            db.execute(
                "UPDATE workshop_queue_jobs SET status='completed',finished_year=? WHERE id=?",
                (year, jid),
            )
            db.execute("UPDATE workshop_bays SET status='open' WHERE id=?", (bay_id,))
            completed += 1
    started = 0
    open_bays = db.execute(
        "SELECT id FROM workshop_bays WHERE status='open' ORDER BY id LIMIT 24"
    ).fetchall()
    for (bay_id,) in open_bays:
        nxt = db.execute(
            '''SELECT id FROM workshop_queue_jobs
               WHERE bay=? AND status='queued' ORDER BY queued_year,id LIMIT 1''',
            (bay_id,),
        ).fetchone()
        if nxt:
            db.execute(
                "UPDATE workshop_queue_jobs SET status='running',started_year=? WHERE id=?",
                (year, nxt[0]),
            )
            db.execute("UPDATE workshop_bays SET status='busy' WHERE id=?", (bay_id,))
            started += 1
    return QueueAdvance(started, completed, cancelled)


def _enqueue_jobs(db, year, seed):
    bays = db.execute('SELECT id,settlement FROM workshop_bays ORDER BY id LIMIT 24').fetchall()
    for bay_id, site_id in bays:
        rng = rng_for(seed, 'wqueue-add', bay_id, year)
        if rng.randrange(100) >= 30:
            continue
        q_cnt = db.execute(
            "SELECT count(*) FROM workshop_queue_jobs WHERE bay=? AND status='queued'",
            (bay_id,),
        ).fetchone()[0]
        if q_cnt >= 3:
            continue
        worker = db.execute(
            'SELECT id FROM people WHERE home=? AND death IS NULL ORDER BY id DESC LIMIT 1',
            (site_id,),
        ).fetchone()
        if not worker:
            continue
        dur = 1 + rng.randrange(3)
        db.execute(
            '''INSERT INTO workshop_queue_jobs(bay,worker,queued_year,duration_years,status)
               VALUES(?,?,?,?,'queued')''',
            (bay_id, worker[0], year, dur),
        )


def step(world, year):
    if not rules.get(world.db, 'workshop-queues-enabled'):
        return
    _seed_bays(world.db, world.seed)
    _advance_queue(world.db, year)
    _enqueue_jobs(world.db, year, world.seed)


def inspect(db, page=1):
    """Display workshop queue jobs, bay kinds, and scheduling status."""
    for jid, bay_id, kind, site_id, wid, qy, dur, status in page_rows(
        db,
        '''SELECT j.id,j.bay,b.bay_kind,b.settlement,j.worker,j.queued_year,j.duration_years,j.status
           FROM workshop_queue_jobs j
           JOIN workshop_bays b ON b.id=j.bay
           ORDER BY j.status='running' DESC,j.status='queued' DESC,j.id DESC''',
        (),
        page,
    ):
        print(
            f'Job #{jid} | bay #{bay_id} ({kind}, site #{site_id}) | '
            f'worker #{wid} | q yr {qy} ({dur}y) | {status}'
        )
