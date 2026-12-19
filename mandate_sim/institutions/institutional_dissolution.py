"""Institutional dissolution settlement cascading cleanly across charters, treaties, and schisms.

Implements Sections 025, 059, and 075 of the Mandate of Eternity specification:
- Detects organizations that have been formally dissolved (`organizations.dissolved IS NOT NULL`).
- Settles and archives dependent governance records (`institution_charters`,
  `branch_schisms`, `treaty_instruments`) in one idempotent ledger entry
  (`dissolution_settlements`) without deleting prior history.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE dissolution_settlements(
    id INTEGER PRIMARY KEY,
    organization INTEGER NOT NULL UNIQUE REFERENCES organizations(id),
    dissolved_year INTEGER NOT NULL,
    settled_year INTEGER NOT NULL,
    charters_archived INTEGER NOT NULL DEFAULT 0 CHECK(charters_archived>=0),
    schisms_closed INTEGER NOT NULL DEFAULT 0 CHECK(schisms_closed>=0),
    treaties_expired INTEGER NOT NULL DEFAULT 0 CHECK(treaties_expired>=0),
    note TEXT NOT NULL
);
CREATE INDEX ds_by_year ON dissolution_settlements(settled_year DESC,id DESC);
"""


@dataclass(frozen=True)
class DissolutionCounts:
    """Compact summary of downstream governance records settled upon dissolution."""
    charters: int
    schisms: int
    treaties: int


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _settle_dissolved(db, year):
    orgs = db.execute(
        '''SELECT id,dissolved FROM organizations
           WHERE dissolved IS NOT NULL
             AND NOT EXISTS (
                 SELECT 1 FROM dissolution_settlements ds WHERE ds.organization=organizations.id
             )
           ORDER BY dissolved,id LIMIT 24'''
    ).fetchall()
    has_charters = _has_table(db, 'institution_charters')
    has_schisms = _has_table(db, 'branch_schisms')
    has_treaties = _has_table(db, 'treaty_instruments')
    for org_id, dis_y in orgs:
        c_cnt = 0
        s_cnt = 0
        t_cnt = 0
        if has_charters:
            c_cnt = db.execute(
                "UPDATE institution_charters SET status='dissolved' WHERE organization=? AND status<>'dissolved'",
                (org_id,),
            ).rowcount
        if has_schisms:
            s_cnt = db.execute(
                "UPDATE branch_schisms SET status='separated' WHERE parent_org=? AND status='open'",
                (org_id,),
            ).rowcount
        if has_treaties:
            t_cnt = db.execute(
                '''UPDATE treaty_instruments SET status='expired'
                   WHERE (first_org=? OR second_org=?) AND status='active' ''',
                (org_id, org_id),
            ).rowcount
        db.execute(
            '''INSERT OR IGNORE INTO dissolution_settlements
               (organization,dissolved_year,settled_year,charters_archived,schisms_closed,treaties_expired,note)
               VALUES(?,?,?,?,?,?,?)''',
            (
                org_id,
                dis_y,
                year,
                c_cnt,
                s_cnt,
                t_cnt,
                f'Archived {c_cnt} charter(s), closed {s_cnt} schism(s), expired {t_cnt} treaty(ies).',
            ),
        )


def step(world, year):
    if not rules.get(world.db, 'institutional-dissolution-enabled'):
        return
    _settle_dissolved(world.db, year)


def inspect(db, page=1):
    """Display institutional dissolution settlement records."""
    for sid, org_id, dy, sy, c_cnt, s_cnt, t_cnt, note in page_rows(
        db,
        '''SELECT id,organization,dissolved_year,settled_year,charters_archived,schisms_closed,treaties_expired,note
           FROM dissolution_settlements ORDER BY settled_year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Dissolution #{sid} | org #{org_id} (dissolved yr {dy}, settled yr {sy}) | '
            f'charters {c_cnt} schisms {s_cnt} treaties {t_cnt}'
        )
