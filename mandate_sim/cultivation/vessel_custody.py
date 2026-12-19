"""Energy vessel custody, Qi charge separation, ambient leakage, and empty-shell retention.

Implements Sections 043 and 080 of the Mandate of Eternity specification:
- Separates physical vessel mass/value from stored Qi charge so emptied spirit
  stones and flasks remain tracked as physical inventory rather than vanishing.
- Applies deterministic annual leakage proportional to seal quality and records
  explicit recharge, drain, leak, and empty-shell transition events.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE energy_vessels(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    vessel_kind TEXT NOT NULL CHECK(vessel_kind IN ('spirit_stone','jade_flask','qi_battery','array_core')),
    physical_weight_g INTEGER NOT NULL CHECK(physical_weight_g>0),
    seal_quality INTEGER NOT NULL CHECK(seal_quality BETWEEN 1 AND 100),
    max_charge INTEGER NOT NULL CHECK(max_charge>0),
    current_charge INTEGER NOT NULL CHECK(current_charge>=0 AND current_charge<=max_charge),
    status TEXT NOT NULL CHECK(status IN ('charged','partial','empty','cracked')),
    created_year INTEGER NOT NULL
);
CREATE TABLE vessel_charge_logs(
    id INTEGER PRIMARY KEY,
    vessel INTEGER NOT NULL REFERENCES energy_vessels(id),
    year INTEGER NOT NULL,
    delta_charge INTEGER NOT NULL,
    charge_after INTEGER NOT NULL CHECK(charge_after>=0),
    reason_code TEXT NOT NULL CHECK(reason_code IN ('INITIAL_FILL','AMBIENT_LEAK','RECHARGE','DRAIN','CRACKED_VENT')),
    detail TEXT NOT NULL
);
CREATE INDEX ev_by_site_status ON energy_vessels(settlement,status,id);
CREATE INDEX vcl_by_vessel ON vessel_charge_logs(vessel,year DESC,id DESC);
"""

VESSEL_SPECS = (
    ('spirit_stone', 120, 60),
    ('jade_flask', 450, 140),
    ('qi_battery', 900, 260),
    ('array_core', 2400, 500),
)


@dataclass(frozen=True)
class ChargeStep:
    """Result of applying one annual leakage or recharge cycle to a vessel."""
    charge_after: int
    status_after: str
    reason: str
    delta: int


def _status_for(charge, max_charge, cracked=False):
    if cracked:
        return 'cracked'
    if charge <= 0:
        return 'empty'
    if charge >= max_charge:
        return 'charged'
    return 'partial'


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _seed_vessels(db, year, seed):
    """Ensure active settlements maintain a small tracked stock of energy vessels."""
    sites = db.execute(
        'SELECT id FROM settlements ORDER BY id LIMIT 16'
    ).fetchall()
    for (site_id,) in sites:
        count = db.execute(
            'SELECT count(*) FROM energy_vessels WHERE settlement=?', (site_id,)
        ).fetchone()[0]
        if count >= 2:
            continue
        rng = rng_for(seed, 'vessel-seed', site_id, year)
        kind, weight, cap = VESSEL_SPECS[rng.randrange(len(VESSEL_SPECS))]
        seal = 45 + rng.randrange(50)
        fill = max(10, (cap * (55 + rng.randrange(46))) // 100)
        fill = min(cap, fill)
        status = _status_for(fill, cap)
        cur = db.execute(
            '''INSERT INTO energy_vessels
               (settlement,vessel_kind,physical_weight_g,seal_quality,max_charge,current_charge,status,created_year)
               VALUES(?,?,?,?,?,?,?,?)''',
            (site_id, kind, weight, seal, cap, fill, status, year),
        )
        db.execute(
            '''INSERT INTO vessel_charge_logs(vessel,year,delta_charge,charge_after,reason_code,detail)
               VALUES(?,?,?,?,'INITIAL_FILL',?)''',
            (cur.lastrowid, year, fill, fill, f'Cataloged {kind} ({weight}g) with seal {seal}/100.'),
        )


def _step_vessel_charges(db, year, seed):
    """Apply ambient leakage or modest settlement recharge while keeping empty shells."""
    rows = db.execute(
        '''SELECT id,settlement,seal_quality,max_charge,current_charge,status
           FROM energy_vessels WHERE status<>'cracked' ORDER BY id LIMIT 48'''
    ).fetchall()
    for vid, site_id, seal, max_cap, cur_q, cur_status in rows:
        rng = rng_for(seed, 'vessel-step', vid, year)
        leak = max(1, ((105 - seal) * max_cap) // 1800)
        if cur_q <= 0:
            can_recharge = False
            if _has_table(db, 'settlement_economy'):
                can_recharge = bool(
                    db.execute(
                        'SELECT 1 FROM settlement_economy WHERE settlement=? AND treasury>=12',
                        (site_id,),
                    ).fetchone()
                )
            if can_recharge and rng.randrange(100) < 35:
                gain = min(max_cap, max(12, max_cap // 3))
                nxt = ChargeStep(gain, _status_for(gain, max_cap), 'RECHARGE', gain)
                db.execute(
                    'UPDATE energy_vessels SET current_charge=?,status=? WHERE id=?',
                    (nxt.charge_after, nxt.status_after, vid),
                )
                db.execute(
                    '''INSERT INTO vessel_charge_logs(vessel,year,delta_charge,charge_after,reason_code,detail)
                       VALUES(?,?,?,?,?,?)''',
                    (vid, year, nxt.delta, nxt.charge_after, nxt.reason, 'Recharged empty shell from site reserves.'),
                )
            continue

        cracked = seal < 30 and rng.randrange(100) < 8
        if cracked:
            nxt = ChargeStep(0, 'cracked', 'CRACKED_VENT', -cur_q)
            detail = 'Seal failed; stored Qi vented while physical casing remained.'
        else:
            after = max(0, cur_q - leak)
            nxt = ChargeStep(after, _status_for(after, max_cap), 'AMBIENT_LEAK', after - cur_q)
            detail = 'Empty shell retained in custody.' if after == 0 else f'Ambient leakage ({leak} Qi).'
        db.execute(
            'UPDATE energy_vessels SET current_charge=?,status=? WHERE id=?',
            (nxt.charge_after, nxt.status_after, vid),
        )
        db.execute(
            '''INSERT INTO vessel_charge_logs(vessel,year,delta_charge,charge_after,reason_code,detail)
               VALUES(?,?,?,?,?,?)''',
            (vid, year, nxt.delta, nxt.charge_after, nxt.reason, detail),
        )


def step(world, year):
    if not rules.get(world.db, 'vessel-custody-enabled'):
        return
    _seed_vessels(world.db, year, world.seed)
    _step_vessel_charges(world.db, year, world.seed)


def inspect(db, page=1):
    """Display tracked energy vessels and charge separation status."""
    for vid, site_id, kind, wt, seal, cur_q, max_q, status in page_rows(
        db,
        '''SELECT id,settlement,vessel_kind,physical_weight_g,seal_quality,current_charge,max_charge,status
           FROM energy_vessels ORDER BY status='empty' DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Vessel #{vid} | site #{site_id} | {kind} ({wt}g, seal {seal}) | '
            f'{cur_q}/{max_q} Qi | {status}'
        )
