"""Fictional material science evaluator for alchemy formulas and talisman matrices.

Implements Sections 095 and 096 of the Mandate of Eternity specification:
- Models reagent elemental affinities, volatility, potency, and binding stability
- Evaluates multi-reagent formulations against local furnace heat control and
  herb-garden supply to yield purity, shelf-life, volatility, and defect codes
- Stores immutable experiment records and component compatibility notes
"""

from dataclasses import dataclass
import hashlib
import json

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE formula_experiments(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    year INTEGER NOT NULL,
    formula_kind TEXT NOT NULL CHECK(formula_kind IN ('pill','salve','decoction','talisman_ink')),
    primary_reagent TEXT NOT NULL,
    secondary_reagent TEXT NOT NULL,
    binder TEXT NOT NULL,
    purity INTEGER NOT NULL CHECK(purity BETWEEN 0 AND 100),
    volatility INTEGER NOT NULL CHECK(volatility BETWEEN 0 AND 100),
    shelf_life_years INTEGER NOT NULL CHECK(shelf_life_years>=1),
    grade TEXT NOT NULL CHECK(grade IN ('masterwork','refined','standard','impure','ruined')),
    digest TEXT NOT NULL,
    UNIQUE(settlement,year,digest)
);
CREATE TABLE formula_component_notes(
    id INTEGER PRIMARY KEY,
    experiment INTEGER NOT NULL REFERENCES formula_experiments(id),
    code TEXT NOT NULL,
    severity TEXT NOT NULL CHECK(severity IN ('info','warning','defect')),
    note TEXT NOT NULL
);
CREATE INDEX formula_exp_by_site ON formula_experiments(settlement,year DESC,id DESC);
CREATE INDEX formula_notes_by_exp ON formula_component_notes(experiment,severity);
"""


@dataclass(frozen=True)
class ReagentProfile:
    name: str
    element: str
    potency: int
    volatility: int
    stability: int


REAGENTS = {
    'ginseng': ReagentProfile('ginseng', 'earth', 68, 18, 76),
    'spirit_lotus': ReagentProfile('spirit_lotus', 'water', 74, 22, 72),
    'frost_mint': ReagentProfile('frost_mint', 'water', 52, 28, 68),
    'iron_root': ReagentProfile('iron_root', 'metal', 64, 15, 84),
    'cloud_moss': ReagentProfile('cloud_moss', 'wood', 56, 20, 74),
    'scarlet_fungus': ReagentProfile('scarlet_fungus', 'fire', 82, 54, 48),
}

BINDERS = {
    'spring_dew': ('water', 10, 4),
    'pine_resin': ('wood', 8, 8),
    'cinnabar_paste': ('fire', 14, -6),
    'jade_dust': ('earth', 12, 10),
}

_ELEMENT_HARMONY = {
    ('wood', 'fire'): 8,
    ('fire', 'earth'): 7,
    ('earth', 'metal'): 8,
    ('metal', 'water'): 8,
    ('water', 'wood'): 9,
    ('water', 'fire'): -14,
    ('fire', 'metal'): -9,
    ('metal', 'wood'): -10,
}

KINDS = ('pill', 'salve', 'decoction', 'talisman_ink')


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _pair_harmony(el_a, el_b):
    if el_a == el_b:
        return 4
    return _ELEMENT_HARMONY.get((el_a, el_b), _ELEMENT_HARMONY.get((el_b, el_a), 0))


def evaluate_formula(primary_name, secondary_name, binder_name, formula_kind, heat_control=60, garden_plots=0):
    """Evaluate a reagent triple deterministically into purity, volatility, and notes."""
    p = REAGENTS[primary_name]
    s = REAGENTS[secondary_name]
    b_el, b_pot, b_stab = BINDERS[binder_name]

    notes = []
    h_ps = _pair_harmony(p.element, s.element)
    h_pb = _pair_harmony(p.element, b_el)
    h_sb = _pair_harmony(s.element, b_el)
    harmony = h_ps + (h_pb + h_sb) // 2

    if h_ps >= 7:
        notes.append(('REAGENT_SYNERGY', 'info', f'{p.name} ({p.element}) reinforces {s.name} ({s.element}).'))
    elif h_ps <= -8:
        notes.append(('ELEMENT_CLASH', 'defect', f'{p.name} ({p.element}) clashes violently with {s.name} ({s.element}).'))

    if heat_control < 45 and (p.volatility + s.volatility) >= 70:
        notes.append(('HEAT_INSTABILITY', 'warning', f'Furnace heat control ({heat_control}%) struggles with volatile mix.'))

    raw_purity = (
        (p.potency + s.potency) // 2
        + b_pot // 2
        + harmony
        + (heat_control - 50) // 4
        + min(8, garden_plots)
    )
    purity = max(0, min(100, raw_purity))

    raw_vol = (p.volatility + s.volatility) // 2 - b_stab // 2 - max(0, harmony // 2) - max(0, (heat_control - 60) // 5)
    volatility = max(0, min(100, raw_vol))

    if volatility >= 68:
        notes.append(('VOLATILITY_SPIKE', 'defect', f'Volatility {volatility}% risks vessel rupture.'))
    shelf_life = max(1, (p.stability + s.stability) // 30 + max(0, b_stab // 4) - (volatility // 35))

    if purity >= 82 and volatility <= 30:
        grade = 'masterwork'
    elif purity >= 68 and volatility <= 45:
        grade = 'refined'
    elif purity >= 48 and volatility <= 65:
        grade = 'standard'
    elif purity >= 28:
        grade = 'impure'
    else:
        grade = 'ruined'

    payload = {
        'kind': formula_kind,
        'primary': primary_name,
        'secondary': secondary_name,
        'binder': binder_name,
        'purity': purity,
        'volatility': volatility,
        'shelf_life': shelf_life,
        'grade': grade,
    }
    digest = hashlib.sha256(
        json.dumps(payload, sort_keys=True, separators=(',', ':')).encode('utf-8')
    ).hexdigest()[:24]
    return purity, volatility, shelf_life, grade, digest, notes


def step_science(db, year, seed):
    """Run deterministic formula trials at settlements with active alchemy or herb infrastructure."""
    sites = db.execute(
        'SELECT id FROM settlements WHERE population>=65 ORDER BY qi DESC,id LIMIT 10'
    ).fetchall()
    reagent_names = tuple(REAGENTS.keys())
    binder_names = tuple(BINDERS.keys())

    for (site,) in sites:
        rng = rng_for(seed, 'recipe-sci', site, year)
        if rng.randrange(100) >= 35:
            continue
        heat = 58
        if _has_table(db, 'pill_furnaces'):
            frow = db.execute(
                "SELECT max(heat_control) FROM pill_furnaces WHERE settlement=? AND status='ready'",
                (site,),
            ).fetchone()
            if frow and frow[0] is not None:
                heat = frow[0]
        plots = 0
        if _has_table(db, 'herb_gardens'):
            grow = db.execute(
                '''SELECT coalesce(sum(plots),0) FROM herb_gardens
                   WHERE settlement=? AND status IN ('thriving','active')''',
                (site,),
            ).fetchone()
            plots = grow[0] if grow else 0

        primary = reagent_names[rng.randrange(len(reagent_names))]
        secondary = reagent_names[rng.randrange(len(reagent_names))]
        if secondary == primary:
            secondary = reagent_names[(reagent_names.index(primary) + 1) % len(reagent_names)]
        binder = binder_names[rng.randrange(len(binder_names))]
        kind = KINDS[rng.randrange(len(KINDS))]

        purity, vol, shelf, grade, digest, notes = evaluate_formula(
            primary, secondary, binder, kind, heat_control=heat, garden_plots=plots
        )
        cur = db.execute(
            '''INSERT OR IGNORE INTO formula_experiments
               (settlement,year,formula_kind,primary_reagent,secondary_reagent,binder,
                purity,volatility,shelf_life_years,grade,digest)
               VALUES(?,?,?,?,?,?,?,?,?,?,?)''',
            (site, year, kind, primary, secondary, binder, purity, vol, shelf, grade, digest),
        )
        if cur.rowcount:
            eid = cur.lastrowid
            for code, sev, note in notes:
                db.execute(
                    '''INSERT INTO formula_component_notes(experiment,code,severity,note)
                       VALUES(?,?,?,?)''',
                    (eid, code, sev, note),
                )


def step(world, year):
    if not rules.get(world.db, 'recipe-science-enabled'):
        return
    step_science(world.db, year, int(world.meta('seed')))


def inspect(db, page=1):
    for eid, site, yr, kind, p, s, b, pur, vol, shelf, grade in page_rows(
        db,
        '''SELECT id,settlement,year,formula_kind,primary_reagent,secondary_reagent,binder,
                  purity,volatility,shelf_life_years,grade
           FROM formula_experiments ORDER BY year DESC,purity DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Exp #{eid} site #{site} yr {yr} {kind} [{grade}] '
            f'| {p}+{s}+{b} | pur {pur}% vol {vol}% shelf {shelf}y'
        )
