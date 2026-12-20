"""Medicinal herb gardens and terraced plots supplying clinics, alchemy, and infirmaries.

Implements Sections 022, 054, and 095 of the Mandate of Eternity specification:
- Settlement herb gardens cultivating distinct medicinal varieties
- Soil fertility, irrigation synergy, blight risk, and annual harvest yields
- Revenue contribution and supply helper query for downstream care/alchemy modules
- Paginated observer inspection for herb gardens
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.economy import material_provenance
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE herb_gardens(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    variety TEXT NOT NULL CHECK(variety IN ('ginseng','spirit_lotus','frost_mint','iron_root','cloud_moss','scarlet_fungus')),
    planted_year INTEGER NOT NULL,
    plots INTEGER NOT NULL CHECK(plots>0),
    fertility INTEGER NOT NULL DEFAULT 72 CHECK(fertility BETWEEN 0 AND 100),
    harvests_total INTEGER NOT NULL DEFAULT 0,
    blight_events INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL CHECK(status IN ('thriving','active','fallow','lost'))
);
CREATE INDEX herb_gardens_by_site ON herb_gardens(settlement,status,id DESC);
"""

VARIETIES = (
    'ginseng',
    'spirit_lotus',
    'frost_mint',
    'iron_root',
    'cloud_moss',
    'scarlet_fungus',
)


def _has_table(db, name):
    """Has table.

    Parameters: db, name.
    """
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _irrigation_bonus(db, settlement):
    """Irrigation bonus.

    Parameters: db, settlement.
    """
    if not _has_table(db, 'irrigation_networks'):
        return 0
    row = db.execute(
        '''SELECT coalesce(max(max(0,condition-silt)),0) FROM irrigation_networks
           WHERE settlement=? AND status='active' ''',
        (settlement,),
    ).fetchone()
    eff = row[0] if row else 0
    return 4 if eff >= 65 else (2 if eff >= 35 else 0)


def site_supply(db, settlement):
    """Return total active herb garden plot capacity for a settlement."""
    if not _has_table(db, 'herb_gardens'):
        return 0
    row = db.execute(
        '''SELECT coalesce(sum(plots),0) FROM herb_gardens
           WHERE settlement=? AND status IN ('thriving','active')''',
        (settlement,),
    ).fetchone()
    return row[0] if row else 0


def step_gardens(db, year, seed):
    """Establish new herb gardens and advance seasonal cultivation and harvests."""
    sites = db.execute(
        '''SELECT
            s.id,
            s.qi,
            e.treasury
        FROM settlements s
           JOIN settlement_economy e ON e.settlement=s.id
           WHERE s.population>=60 AND e.treasury>=20
             AND (SELECT count(*) FROM herb_gardens g
                  WHERE g.settlement=s.id AND g.status<>'lost')<2
           ORDER BY s.qi DESC,s.id'''
    ).fetchall()
    for site, qi, _treas in sites:
        rng = rng_for(seed, 'herb-garden-new', site, year)
        if rng.randrange(100) >= 20:
            continue
        variety = VARIETIES[rng.randrange(len(VARIETIES))]
        if db.execute(
            'UPDATE settlement_economy SET treasury=treasury-8 WHERE settlement=? AND treasury>=20',
            (site,),
        ).rowcount:
            db.execute(
                '''INSERT INTO herb_gardens(settlement,variety,planted_year,plots,fertility,status)
                   VALUES(?,?,?,?,?,'active')''',
                (site, variety, year, 2 + min(4, qi // 25), min(95, 62 + qi // 3)),
            )

    rows = db.execute(
        '''SELECT
            id,
            settlement,
            plots,
            fertility,
            harvests_total,
            blight_events,
            status
        FROM herb_gardens WHERE status IN ('thriving','active','fallow') ORDER BY id'''
    ).fetchall()
    for gid, site, plots, fert, harvests, blights, status in rows:
        if material_provenance.output_recorded(db,'herb_gardens',gid,year):
            continue
        rng = rng_for(seed, 'herb-garden-step', gid, year)
        irr = _irrigation_bonus(db, site)
        blight_chance = 12 if irr == 0 else 6
        hit_blight = rng.randrange(100) < blight_chance

        if status == 'fallow':
            new_fert = min(100, fert + 10 + irr)
            new_status = 'active' if new_fert >= 55 else 'fallow'
            db.execute(
                'UPDATE herb_gardens SET fertility=?,status=? WHERE id=?',
                (new_fert, new_status, gid),
            )
            material_provenance.record_output(db,'herb_gardens',gid,site,year,'herb',new_fert,0,detail='Fallow soil recovery')
            continue

        output=0
        if hit_blight:
            blights += 1
            new_fert = max(0, fert - (12 + rng.randrange(8)))
            new_status = 'lost' if new_fert == 0 else ('fallow' if new_fert < 30 else 'active')
        else:
            paid = bool(
                db.execute(
                    'UPDATE settlement_economy SET treasury=treasury-1 WHERE settlement=? AND treasury>=12',
                    (site,),
                ).rowcount
            )
            new_fert = max(0, min(100, fert + irr + (2 if paid else -4)))
            if new_fert >= 35:
                harvests += 1
                yield_val = 1 + int(plots >= 4) + int(new_fert >= 75)
                # Physical bundles come from harvested plots, not a separate
                # roll in the provenance subsystem. Terraces and drought
                # modify this very harvest rather than creating a second one.
                output=max(1,plots*new_fert//25)
                terrace=db.execute('SELECT status FROM qi_crop_terraces WHERE settlement=?',(site,)).fetchone()
                if terrace and terrace[0]=='lush':
                    output+=4
                elif terrace and terrace[0]=='depleted':
                    output=max(1,output-3)
                drought=db.execute('SELECT max(severity) FROM drought_logs WHERE settlement=? AND year>=? AND year<=?',
                                   (site,year-1,year)).fetchone()[0]
                if drought:
                    output=max(1,output-drought)
                db.execute(
                    'UPDATE settlement_economy SET treasury=treasury+? WHERE settlement=?',
                    (yield_val, site),
                )
            new_status = (
                'lost'
                if new_fert == 0
                else ('fallow' if new_fert < 30 else ('thriving' if new_fert >= 75 else 'active'))
            )
        db.execute(
            '''UPDATE herb_gardens SET fertility=?,harvests_total=?,blight_events=?,status=?
               WHERE id=?''',
            (new_fert, harvests, blights, new_status, gid),
        )
        material_provenance.record_output(db,'herb_gardens',gid,site,year,'herb',new_fert,output,
            detail='Harvested herb bundles' if output else ('Blighted crop' if hit_blight else 'Insufficient fertility'))


def step(world, year):
    """Step.

    Parameters: world, year.
    """
    if not rules.get(world.db, 'herb-gardens-enabled'):
        return
    step_gardens(world.db, year, int(world.meta('seed')))


def inspect(db, page=1):
    """Inspect.

    Parameters: db, page.
    """
    for gid, site, var, yr, plots, fert, harv, blight, status in page_rows(
        db,
        '''SELECT id,settlement,variety,planted_year,plots,fertility,harvests_total,blight_events,status
           FROM herb_gardens ORDER BY harvests_total DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Garden #{gid} site #{site} {var} [{status}] | {plots} plots | fert {fert}% '
            f'| {harv} harvests, {blight} blights | planted {yr}'
        )
