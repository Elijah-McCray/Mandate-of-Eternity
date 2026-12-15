"""Optional bounded decision advice with deterministic replay and local fallback."""
import hashlib
import json

SCHEMA = """
CREATE TABLE decision_advice(
    fingerprint TEXT PRIMARY KEY, actor INTEGER NOT NULL REFERENCES people(id),
    target INTEGER NOT NULL REFERENCES people(id), year INTEGER NOT NULL,
    provider TEXT NOT NULL, adjustments TEXT NOT NULL, outcome TEXT NOT NULL
);
CREATE INDEX advice_by_actor ON decision_advice(actor,year DESC);
"""

_provider=None


def register_provider(provider):
    """Register a trusted local adapter explicitly. Its output remains untrusted data."""
    global _provider
    if provider is not None and not callable(provider):
        raise ValueError('Provider must be callable')
    _provider=provider


def validate(raw,scores):
    if not isinstance(raw,dict):
        raise ValueError('Expected action adjustments')
    result={}
    for action,value in raw.items():
        if action not in scores or type(value) not in (int,float) or not -8<=value<=8:
            raise ValueError('Invalid action adjustment')
        if scores[action]>-1000:
            result[action]=value
    return result


def advise(db,mode,actor,target,year,scores,goal):
    if mode==0:
        return
    # Only bounded action scores and a goal label are exposed to the adapter.
    context={'goal':goal,'scores':dict(sorted(scores.items()))}
    raw=json.dumps([actor,target,year,context],sort_keys=True,separators=(',',':'),allow_nan=False)
    fingerprint=hashlib.sha256(raw.encode()).hexdigest()
    prior=db.execute('SELECT adjustments FROM decision_advice WHERE fingerprint=?',(fingerprint,)).fetchone()
    if prior:
        adjustments=validate(json.loads(prior[0]),scores)
    else:
        adjustments={}
        outcome='local fallback'
        provider='none'
        if mode==2 and _provider is not None:
            provider='registered adapter'
            try:
                adjustments=validate(_provider(context),scores)
                outcome='accepted'
            except Exception:
                outcome='invalid or unavailable'
        db.execute('INSERT INTO decision_advice VALUES(?,?,?,?,?,?,?)',
                   (fingerprint,actor,target,year,provider,json.dumps(adjustments,sort_keys=True),outcome))
    for action,delta in adjustments.items():
        scores[action]=round(scores[action]+delta,3)


def inspect(db,person,page=1):
    if not 1<=page<=1000000:
        raise ValueError('Invalid page')
    rows=db.execute("""SELECT year,target,provider,adjustments,outcome FROM decision_advice
        WHERE actor=? ORDER BY year DESC,fingerprint LIMIT 16 OFFSET ?""",(person,(page-1)*15)).fetchall()
    for year,target,provider,adjustments,outcome in rows[:15]:
        print(f'{year} | target #{target} | {provider} | {outcome} | {adjustments}')
    if len(rows)>15:
        print(f'More advice records on page {page+1}.')

