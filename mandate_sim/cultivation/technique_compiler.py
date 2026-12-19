"""Executable technique blueprint compiler and static meridian-load validator.

Implements Sections 015 and 087 of the Mandate of Eternity specification:
- Compiles composed technique forms (breathing, circulation, concentration) into
  structured, inspectable execution manifests with deterministic SHA-256 hashes
- Evaluates stage-to-stage compatibility, meridian stress curves, qi-reserve
  headroom, and structural risk diagnostics without modifying existing techniques
- Tracks compiler versions, recompile history on refined forms, and paginated views
"""

from dataclasses import dataclass
import hashlib
import json

from mandate_sim.runtime.registry import page_rows
from mandate_sim.world import rules


COMPILER_VERSION = '1.0'

SCHEMA = """
CREATE TABLE technique_manifests(
    id INTEGER PRIMARY KEY,
    technique INTEGER NOT NULL REFERENCES techniques(id),
    compiler_version TEXT NOT NULL,
    compiled_year INTEGER NOT NULL,
    digest TEXT NOT NULL,
    qi_budget INTEGER NOT NULL CHECK(qi_budget>=0),
    meridian_load INTEGER NOT NULL CHECK(meridian_load BETWEEN 0 AND 100),
    stability_score INTEGER NOT NULL CHECK(stability_score BETWEEN 0 AND 100),
    risk_grade TEXT NOT NULL CHECK(risk_grade IN ('safe','moderate','demanding','hazardous')),
    manifest_json TEXT NOT NULL,
    UNIQUE(technique,digest)
);
CREATE TABLE technique_compile_diagnostics(
    id INTEGER PRIMARY KEY,
    manifest INTEGER NOT NULL REFERENCES technique_manifests(id),
    severity TEXT NOT NULL CHECK(severity IN ('info','warning','error')),
    code TEXT NOT NULL,
    detail TEXT NOT NULL
);
CREATE INDEX tech_manifests_by_tech ON technique_manifests(technique,compiled_year DESC,id DESC);
CREATE INDEX tech_diag_by_manifest ON technique_compile_diagnostics(manifest,severity);
"""


@dataclass(frozen=True)
class Diagnostic:
    """Diagnostic data and behavior."""
    severity: str
    code: str
    detail: str


@dataclass(frozen=True)
class CompiledManifest:
    """Compiled manifest data and behavior."""
    digest: str
    qi_budget: int
    meridian_load: int
    stability_score: int
    risk_grade: str
    payload: dict
    diagnostics: tuple


_PHASE_COST = {
    'tidal': 12, 'deep': 15, 'still': 9, 'ember': 16, 'cloud': 11,
    'cyclic': 13, 'spiral': 15, 'direct': 18, 'layered': 14, 'gentle': 8,
    'focused': 12, 'anchored': 10, 'void': 17, 'mirror': 14, 'star': 16,
}

_SYNERGY_PAIRS = {
    ('still', 'gentle'): 8,
    ('tidal', 'cyclic'): 9,
    ('deep', 'anchored'): 8,
    ('ember', 'direct'): -6,
    ('cloud', 'layered'): 7,
    ('still', 'void'): 6,
    ('ember', 'spiral'): 5,
    ('focused', 'anchored'): 6,
}


def _has_table(db, name):
    """Has table.

    Parameters: db, name.
    """
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _token_cost(label, fallback=12):
    """Token cost.

    Parameters: label, fallback.
    """
    text = (label or '').lower()
    for key, cost in _PHASE_COST.items():
        if key in text:
            return cost
    return fallback + (len(text) % 5)


def _pair_bonus(first, second):
    """Pair bonus.

    Parameters: first, second.
    """
    a = (first or '').lower()
    b = (second or '').lower()
    score = 0
    for (ka, kb), delta in _SYNERGY_PAIRS.items():
        if ka in a and kb in b:
            score += delta
    return score


def compile_form(technique_id, breathing, circulation, concentration, coherence, efficiency, strain):
    """Compile one technique_forms tuple into a deterministic execution manifest."""
    b_cost = _token_cost(breathing, 11)
    c_cost = _token_cost(circulation, 13)
    f_cost = _token_cost(concentration, 12)
    syn_bc = _pair_bonus(breathing, circulation)
    syn_cf = _pair_bonus(circulation, concentration)
    syn_total = syn_bc + syn_cf

    qi_budget = max(10, b_cost + c_cost + f_cost - max(0, (efficiency - 50) // 4))
    raw_load = (b_cost + c_cost * 2 + f_cost) + (strain // 2) - (coherence // 4) - syn_total
    meridian_load = max(0, min(100, raw_load))
    stability = max(0, min(100, coherence + (efficiency // 5) - (strain // 3) + syn_total))

    diagnostics = []
    if syn_bc > 0:
        diagnostics.append(
            Diagnostic('info', 'SYNERGY_BREATH_CIRC',
                       f'Breathing and circulation align (+{syn_bc}).')
        )
    elif syn_bc < 0:
        diagnostics.append(
            Diagnostic('warning', 'CLASH_BREATH_CIRC',
                       f'Breathing and circulation clash ({syn_bc}).')
        )
    if syn_cf > 0:
        diagnostics.append(
            Diagnostic('info', 'SYNERGY_CIRC_FOCUS',
                       f'Circulation and concentration align (+{syn_cf}).')
        )
    elif syn_cf < 0:
        diagnostics.append(
            Diagnostic('warning', 'CLASH_CIRC_FOCUS',
                       f'Circulation and concentration clash ({syn_cf}).')
        )
    if strain >= 65:
        diagnostics.append(
            Diagnostic('warning', 'HIGH_FORM_STRAIN',
                       f'Base form strain is elevated ({strain}/100).')
        )
    if coherence < 40:
        diagnostics.append(
            Diagnostic('error', 'LOW_COHERENCE',
                       f'Coherence {coherence}/100 is below safe threshold.')
        )
    if meridian_load >= 80:
        diagnostics.append(
            Diagnostic('error', 'OVERLOAD_RISK',
                       f'Projected meridian load {meridian_load}/100 risks injury.')
        )
    elif meridian_load >= 60:
        diagnostics.append(
            Diagnostic('warning', 'MODERATE_LOAD',
                       f'Projected meridian load {meridian_load}/100 requires pacing.')
        )
    if efficiency < 35:
        diagnostics.append(
            Diagnostic('warning', 'LOW_EFFICIENCY',
                       f'Efficiency {efficiency}/100 increases qi waste.')
        )

    if any(d.severity == 'error' for d in diagnostics) or meridian_load >= 80:
        risk_grade = 'hazardous'
    elif meridian_load >= 60 or strain >= 60:
        risk_grade = 'demanding'
    elif meridian_load >= 38 or stability < 65:
        risk_grade = 'moderate'
    else:
        risk_grade = 'safe'

    payload = {
        'compiler': COMPILER_VERSION,
        'technique': technique_id,
        'stages': [
            {'stage': 'intake', 'form': breathing, 'qi_cost': b_cost},
            {'stage': 'circulation', 'form': circulation, 'qi_cost': c_cost},
            {'stage': 'concentration', 'form': concentration, 'qi_cost': f_cost},
        ],
        'metrics': {
            'coherence': coherence,
            'efficiency': efficiency,
            'strain': strain,
            'synergy': syn_total,
            'qi_budget': qi_budget,
            'meridian_load': meridian_load,
            'stability_score': stability,
        },
        'risk_grade': risk_grade,
    }
    encoded = json.dumps(payload, sort_keys=True, separators=(',', ':'))
    digest = hashlib.sha256(encoded.encode('utf-8')).hexdigest()[:24]
    return CompiledManifest(
        digest=digest,
        qi_budget=qi_budget,
        meridian_load=meridian_load,
        stability_score=stability,
        risk_grade=risk_grade,
        payload=payload,
        diagnostics=tuple(diagnostics),
    )


def step_compile(db, year):
    """Compile any newly created or refined technique_forms entries."""
    if not _has_table(db, 'technique_forms'):
        return
    rows = db.execute(
        '''SELECT
            technique,
            breathing,
            circulation,
            concentration,
            coherence,
            efficiency,
            strain
        FROM technique_forms ORDER BY technique LIMIT 40'''
    ).fetchall()
    for tid, breathing, circ, conc, coh, eff, strain in rows:
        compiled = compile_form(tid, breathing, circ, conc, coh, eff, strain)
        exists = db.execute(
            'SELECT 1 FROM technique_manifests WHERE technique=? AND digest=?',
            (tid, compiled.digest),
        ).fetchone()
        if exists:
            continue
        cur = db.execute(
            '''INSERT INTO technique_manifests
               (technique,compiler_version,compiled_year,digest,qi_budget,
                meridian_load,stability_score,risk_grade,manifest_json)
               VALUES(?,?,?,?,?,?,?,?,?)''',
            (
                tid,
                COMPILER_VERSION,
                year,
                compiled.digest,
                compiled.qi_budget,
                compiled.meridian_load,
                compiled.stability_score,
                compiled.risk_grade,
                json.dumps(compiled.payload, sort_keys=True, separators=(',', ':')),
            ),
        )
        mid = cur.lastrowid
        for diag in compiled.diagnostics:
            db.execute(
                '''INSERT INTO technique_compile_diagnostics(manifest,severity,code,detail)
                   VALUES(?,?,?,?)''',
                (mid, diag.severity, diag.code, diag.detail),
            )


def step(world, year):
    """Step.

    Parameters: world, year.
    """
    if not rules.get(world.db, 'technique-compiler-enabled'):
        return
    step_compile(world.db, year)


def inspect(db, technique=None, page=1):
    """Inspect.

    Parameters: db, technique, page.
    """
    if technique is not None:
        sql = '''SELECT id,technique,compiled_year,digest,qi_budget,meridian_load,
                        stability_score,risk_grade
                 FROM technique_manifests WHERE technique=?
                 ORDER BY compiled_year DESC,id DESC'''
        args = (technique,)
    else:
        sql = '''SELECT id,technique,compiled_year,digest,qi_budget,meridian_load,
                        stability_score,risk_grade
                 FROM technique_manifests ORDER BY compiled_year DESC,id DESC'''
        args = ()
    for mid, tid, yr, digest, budget, load, stab, risk in page_rows(db, sql, args, page):
        diags = db.execute(
            'SELECT count(*) FROM technique_compile_diagnostics WHERE manifest=?',
            (mid,),
        ).fetchone()[0]
        print(
            f'Manifest #{mid} tech #{tid} [{risk}] yr {yr} | digest {digest[:10]} '
            f'| qi {budget} load {load}% stab {stab}% | {diags} notes'
        )
