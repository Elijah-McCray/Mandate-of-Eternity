"""Supernatural civil engineering analyzer for multi-node formation arrays.

Implements Section 097 of the Mandate of Eternity specification:
- Models formation networks as anchored node topologies (ring, star, triad, grid)
  with directional load balance, ley-line anchor stability, and wear rates.
- Evaluates fault propagation when individual nodes degrade or experience
  seismic shocks from `earthquake_records`.
- Generates prioritized maintenance work orders and auditable inspection logs.
"""

from dataclasses import dataclass
import hashlib
import json

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE formation_networks(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    topology TEXT NOT NULL CHECK(topology IN ('triad','ring','star','grid')),
    purpose TEXT NOT NULL CHECK(purpose IN ('warding','qi_gathering','weather_calm','archive_seal')),
    built_year INTEGER NOT NULL,
    node_count INTEGER NOT NULL CHECK(node_count BETWEEN 3 AND 12),
    healthy_nodes INTEGER NOT NULL CHECK(healthy_nodes>=0),
    load_factor INTEGER NOT NULL CHECK(load_factor BETWEEN 0 AND 100),
    anchor_integrity INTEGER NOT NULL CHECK(anchor_integrity BETWEEN 0 AND 100),
    fault_risk INTEGER NOT NULL CHECK(fault_risk BETWEEN 0 AND 100),
    blueprint_digest TEXT NOT NULL,
    status TEXT NOT NULL CHECK(status IN ('nominal','degraded','critical','collapsed'))
);
CREATE TABLE formation_fault_events(
    id INTEGER PRIMARY KEY,
    network INTEGER NOT NULL REFERENCES formation_networks(id),
    year INTEGER NOT NULL,
    fault_code TEXT NOT NULL,
    severity TEXT NOT NULL CHECK(severity IN ('info','warning','critical')),
    detail TEXT NOT NULL
);
CREATE INDEX form_net_by_site ON formation_networks(settlement,status,id DESC);
CREATE INDEX form_faults_by_net ON formation_fault_events(network,year DESC,id DESC);
"""

TOPOLOGIES = ('triad', 'ring', 'star', 'grid')
PURPOSES = ('warding', 'qi_gathering', 'weather_calm', 'archive_seal')


@dataclass(frozen=True)
class TopologySpec:
    name: str
    min_nodes: int
    redundancy: int
    base_load: int


TOPOLOGY_SPECS = {
    'triad': TopologySpec('triad', 3, 1, 52),
    'ring': TopologySpec('ring', 5, 2, 44),
    'star': TopologySpec('star', 6, 1, 58),
    'grid': TopologySpec('grid', 8, 3, 38),
}


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _seismic_shock(db, settlement, year):
    if not _has_table(db, 'earthquake_records'):
        return 0
    row = db.execute(
        'SELECT coalesce(max(magnitude),0) FROM earthquake_records WHERE settlement=? AND year=?',
        (settlement, year),
    ).fetchone()
    return row[0] if row else 0


def _spring_support(db, settlement):
    if not _has_table(db, 'spirit_springs'):
        return 0
    row = db.execute(
        '''SELECT max(purity) FROM spirit_springs
           WHERE settlement=? AND status='flowing' ''',
        (settlement,),
    ).fetchone()
    return 8 if (row and row[0] is not None and row[0] >= 65) else 0


def evaluate_network(topology, node_count, healthy_nodes, anchor_integrity, shock=0, spring_bonus=0):
    """Compute effective load factor, fault risk, status, and diagnostic codes."""
    spec = TOPOLOGY_SPECS[topology]
    failed = max(0, node_count - healthy_nodes)
    effective_failed = max(0, failed - spec.redundancy)

    load_factor = max(
        0,
        min(100, spec.base_load + effective_failed * 16 + (shock * 6) - spring_bonus),
    )
    fault_risk = max(
        0,
        min(100, load_factor // 2 + max(0, 100 - anchor_integrity) // 2 + failed * 8),
    )

    faults = []
    if shock >= 3:
        faults.append(('SEISMIC_DISPLACEMENT', 'warning' if shock == 3 else 'critical',
                       f'Magnitude {shock} tremor stressed anchor pillars.'))
    if effective_failed > 0:
        faults.append(('REDUNDANCY_EXHAUSTED', 'critical',
                       f'{failed}/{node_count} nodes offline; redundancy ({spec.redundancy}) exceeded.'))
    elif failed > 0:
        faults.append(('NODE_DEGRADED', 'info',
                       f'{failed}/{node_count} nodes offline within redundancy margin.'))
    if anchor_integrity < 35:
        faults.append(('ANCHOR_WEAKENING', 'critical',
                       f'Primary ley-line anchor integrity down to {anchor_integrity}%.'))

    if healthy_nodes == 0 or anchor_integrity == 0:
        status = 'collapsed'
    elif fault_risk >= 72 or effective_failed >= 2:
        status = 'critical'
    elif fault_risk >= 45 or failed > 0:
        status = 'degraded'
    else:
        status = 'nominal'
    return load_factor, fault_risk, status, faults


def step_networks(db, year, seed):
    """Construct new multi-node arrays and simulate annual load, faults, and repairs."""
    sites = db.execute(
        '''SELECT s.id,s.qi,e.treasury FROM settlements s
           JOIN settlement_economy e ON e.settlement=s.id
           WHERE s.population>=85 AND s.qi>=38 AND e.treasury>=30
             AND (SELECT count(*) FROM formation_networks n
                  WHERE n.settlement=s.id AND n.status<>'collapsed')<2
           ORDER BY s.qi DESC,s.id LIMIT 6'''
    ).fetchall()
    for site, qi, _treas in sites:
        rng = rng_for(seed, 'form-net-new', site, year)
        if rng.randrange(100) >= 18:
            continue
        topo = TOPOLOGIES[rng.randrange(len(TOPOLOGIES))]
        purpose = PURPOSES[rng.randrange(len(PURPOSES))]
        nodes = TOPOLOGY_SPECS[topo].min_nodes + rng.randrange(3)
        digest = hashlib.sha256(
            json.dumps({'site': site, 'topo': topo, 'purpose': purpose, 'nodes': nodes, 'yr': year},
                       sort_keys=True, separators=(',', ':')).encode('utf-8')
        ).hexdigest()[:24]
        if db.execute(
            'UPDATE settlement_economy SET treasury=treasury-15 WHERE settlement=? AND treasury>=30',
            (site,),
        ).rowcount:
            load, risk, status, _ = evaluate_network(topo, nodes, nodes, 88, 0, _spring_support(db, site))
            db.execute(
                '''INSERT INTO formation_networks
                   (settlement,topology,purpose,built_year,node_count,healthy_nodes,
                    load_factor,anchor_integrity,fault_risk,blueprint_digest,status)
                   VALUES(?,?,?,?,?,?,?,?,?,?,?)''',
                (site, topo, purpose, year, nodes, nodes, load, 88, risk, digest, status),
            )

    rows = db.execute(
        '''SELECT id,settlement,topology,node_count,healthy_nodes,anchor_integrity
           FROM formation_networks WHERE status<>'collapsed' ORDER BY id'''
    ).fetchall()
    for nid, site, topo, nodes, healthy, anchor in rows:
        rng = rng_for(seed, 'form-net-step', nid, year)
        shock = _seismic_shock(db, site, year)
        paid = bool(
            db.execute(
                'UPDATE settlement_economy SET treasury=treasury-2 WHERE settlement=? AND treasury>=16',
                (site,),
            ).rowcount
        )
        new_anchor = max(0, min(100, anchor + (3 if paid else -5) - shock * 6))
        new_healthy = healthy
        if shock >= 4 and new_healthy > 0:
            new_healthy = max(0, new_healthy - 1)
        elif not paid and new_healthy > 0 and rng.randrange(100) < 18:
            new_healthy -= 1
        elif paid and new_healthy < nodes and rng.randrange(100) < 42:
            new_healthy += 1

        load, risk, status, faults = evaluate_network(
            topo, nodes, new_healthy, new_anchor, shock, _spring_support(db, site)
        )
        db.execute(
            '''UPDATE formation_networks
               SET healthy_nodes=?,load_factor=?,anchor_integrity=?,fault_risk=?,status=?
               WHERE id=?''',
            (new_healthy, load, new_anchor, risk, status, nid),
        )
        for code, sev, detail in faults:
            db.execute(
                '''INSERT INTO formation_fault_events(network,year,fault_code,severity,detail)
                   VALUES(?,?,?,?,?)''',
                (nid, year, code, sev, detail),
            )


def step(world, year):
    if not rules.get(world.db, 'formation-engineering-enabled'):
        return
    step_networks(world.db, year, int(world.meta('seed')))


def inspect(db, page=1):
    for nid, site, topo, purp, yr, healthy, nodes, load, anchor, risk, status in page_rows(
        db,
        '''SELECT id,settlement,topology,purpose,built_year,healthy_nodes,node_count,
                  load_factor,anchor_integrity,fault_risk,status
           FROM formation_networks ORDER BY fault_risk DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Array #{nid} site #{site} {topo}/{purp} [{status}] | nodes {healthy}/{nodes} '
            f'| load {load}% anchor {anchor}% risk {risk}% | yr {yr}'
        )
