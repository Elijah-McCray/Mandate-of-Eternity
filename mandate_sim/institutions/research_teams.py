"""Staged institutional research projects with hypotheses, funding, teams, and outcomes.

Implements Sections 016, 047, and 069 of the Mandate of Eternity specification:
- Models formal `research_team_projects` with explicit hypothesis text, target
  domain, allocated funding debited from `settlement_economy.treasury`, stage
  progression (`proposed` -> `experimenting` -> `validated` / `abandoned`),
  and team membership (`research_project_members`).
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE research_team_projects(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    lead_researcher INTEGER NOT NULL REFERENCES people(id),
    domain TEXT NOT NULL CHECK(domain IN ('alchemy','formation','talisman','medicine','artifact','scripture')),
    hypothesis TEXT NOT NULL,
    started_year INTEGER NOT NULL,
    funding_allocated INTEGER NOT NULL CHECK(funding_allocated>=0),
    progress_pct INTEGER NOT NULL DEFAULT 0 CHECK(progress_pct BETWEEN 0 AND 100),
    stage TEXT NOT NULL CHECK(stage IN ('proposed','experimenting','validated','abandoned'))
);
CREATE TABLE research_project_members(
    project INTEGER NOT NULL REFERENCES research_team_projects(id),
    member INTEGER NOT NULL REFERENCES people(id),
    role TEXT NOT NULL CHECK(role IN ('lead','assistant','scribe')),
    PRIMARY KEY(project,member)
);
CREATE INDEX rp_by_site_stage ON research_team_projects(settlement,stage,id DESC);
CREATE INDEX rpm_by_member ON research_project_members(member);
"""

DOMAINS = ('alchemy', 'formation', 'talisman', 'medicine', 'artifact', 'scripture')
HYPOTHESES = {
    'alchemy': 'Lower furnace volatility with layered silverleaf quenching.',
    'formation': 'Stabilize boundary arrays using paired anchor nodes.',
    'talisman': 'Reduce qi bleed on talisman ink via dual-pass curing.',
    'medicine': 'Ease meridian blockages through staged warm-herb infusion.',
    'artifact': 'Extend vessel seal life by tempering jade core seams.',
    'scripture': 'Reconcile archaic glyph variants across temple copies.',
}


@dataclass(frozen=True)
class ProjectStepSummary:
    """Compact outcome summary for one annual research-project pass."""
    validated: int
    abandoned: int


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _open_projects(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id LIMIT 12').fetchall()
    has_se = _has_table(db, 'settlement_economy')
    for (site_id,) in sites:
        active = db.execute(
            "SELECT count(*) FROM research_team_projects WHERE settlement=? AND stage IN ('proposed','experimenting')",
            (site_id,),
        ).fetchone()[0]
        if active >= 2:
            continue
        rng = rng_for(seed, 'research-open', site_id, year)
        if rng.randrange(100) >= 25:
            continue
        lead = db.execute(
            '''SELECT id FROM people WHERE home=? AND death IS NULL AND realm>=1
               ORDER BY comprehension DESC,id LIMIT 1''',
            (site_id,),
        ).fetchone()
        if not lead:
            continue
        fund = 5 + rng.randrange(8)
        if has_se:
            paid = db.execute(
                'UPDATE settlement_economy SET treasury=treasury-? WHERE settlement=? AND treasury>=?',
                (fund, site_id, fund + 6),
            ).rowcount
            if not paid:
                continue
        domain = DOMAINS[rng.randrange(len(DOMAINS))]
        cur = db.execute(
            '''INSERT INTO research_team_projects
               (settlement,lead_researcher,domain,hypothesis,started_year,funding_allocated,progress_pct,stage)
               VALUES(?,?,?,?,?,?,0,'proposed')''',
            (site_id, lead[0], domain, HYPOTHESES[domain], year, fund),
        )
        pid = cur.lastrowid
        db.execute(
            '''INSERT OR IGNORE INTO research_project_members(project,member,role)
               VALUES(?,?,'lead')''',
            (pid, lead[0]),
        )


def _advance_projects(db, year, seed):
    rows = db.execute(
        '''SELECT rp.id,rp.lead_researcher,rp.started_year,rp.progress_pct,rp.stage,p.death
           FROM research_team_projects rp
           JOIN people p ON p.id=rp.lead_researcher
           WHERE rp.stage IN ('proposed','experimenting')
           ORDER BY rp.id LIMIT 32'''
    ).fetchall()
    validated = 0
    abandoned = 0
    for proj_id, lead_id, start_y, prog, stage, death in rows:
        if death is not None or year - start_y >= 12:
            db.execute(
                "UPDATE research_team_projects SET stage='abandoned' WHERE id=?",
                (proj_id,),
            )
            abandoned += 1
            continue
        rng = rng_for(seed, 'research-step', proj_id, year)
        gain = 16 + rng.randrange(18)
        new_prog = min(100, prog + gain)
        if new_prog >= 100:
            db.execute(
                "UPDATE research_team_projects SET progress_pct=100,stage='validated' WHERE id=?",
                (proj_id,),
            )
            validated += 1
        else:
            new_stage = 'experimenting' if new_prog >= 20 else 'proposed'
            db.execute(
                'UPDATE research_team_projects SET progress_pct=?,stage=? WHERE id=?',
                (new_prog, new_stage, proj_id),
            )
    return ProjectStepSummary(validated, abandoned)


def step(world, year):
    if not rules.get(world.db, 'research-teams-enabled'):
        return
    _advance_projects(world.db, year, world.seed)
    _open_projects(world.db, year, world.seed)


def inspect(db, page=1):
    """Display active, validated, and abandoned institutional research projects."""
    for pid, site_id, lead_id, domain, start_y, fund, prog, stage in page_rows(
        db,
        '''SELECT id,settlement,lead_researcher,domain,started_year,funding_allocated,progress_pct,stage
           FROM research_team_projects ORDER BY stage IN ('proposed','experimenting') DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Project #{pid} | site #{site_id} lead #{lead_id} | {domain} | '
            f'yr {start_y} | fund {fund} | {prog}% | {stage}'
        )
