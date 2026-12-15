"""Defined, read-only counters derived from retained authoritative records."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Metric:
    label: str
    unit: str
    basis: str
    sql: str


PERSON = (
    Metric('Biological children','people','distinct recorded children, living or deceased',
           'SELECT count(*) FROM people WHERE mother=?1 OR father=?1'),
    Metric('Biological descendants','people','unique reachable people, excluding the subject',
           """WITH RECURSIVE descendants(id) AS (
               SELECT id FROM people WHERE mother=?1 OR father=?1
               UNION SELECT p.id FROM people p JOIN descendants d ON p.mother=d.id OR p.father=d.id
           ) SELECT count(*) FROM descendants WHERE id<>?1"""),
    Metric('Living descendants','people','unique reachable living people, excluding the subject',
           """WITH RECURSIVE descendants(id) AS (
               SELECT id FROM people WHERE mother=?1 OR father=?1
               UNION SELECT p.id FROM people p JOIN descendants d ON p.mother=d.id OR p.father=d.id
           ) SELECT count(*) FROM descendants d JOIN people p ON p.id=d.id
             WHERE d.id<>?1 AND p.death IS NULL"""),
    Metric('Techniques founded','techniques','recorded founder identities',
           'SELECT count(*) FROM techniques WHERE founder=?1'),
    Metric('Techniques known','techniques','retained knowledge records, any mastery',
           'SELECT count(*) FROM knowledge WHERE person=?1'),
    Metric('Research evidence','records','distinct evidence rows authored',
           'SELECT count(*) FROM research_evidence WHERE person=?1'),
    Metric('Completed research','projects','distinct completed projects led or contributed to',
           """SELECT count(DISTINCT r.id) FROM research_projects r JOIN research_members m ON m.project=r.id
              WHERE m.person=?1 AND r.state='completed'"""),
    Metric('Qualified apprentices','people','distinct students with qualified apprenticeship records',
           "SELECT count(DISTINCT student) FROM apprenticeships WHERE mentor=?1 AND result='qualified'"),
    Metric('Delivered production','orders','production orders delivered by the operator',
           "SELECT count(*) FROM production_orders WHERE operator=?1 AND outcome='delivered'"),
    Metric('Teaching awards','awards','curriculum awards earned by the person',
           'SELECT count(*) FROM curriculum_awards WHERE person=?1'),
)

ORGANIZATION = (
    Metric('Recorded current members','people','living people with a current membership',
           """SELECT count(DISTINCT m.person) FROM memberships m JOIN people p ON p.id=m.person
              WHERE m.organization=?1 AND p.death IS NULL"""),
    Metric('Manuscripts','records','manuscripts held by the organization, including expired records',
           'SELECT count(*) FROM manuscripts WHERE organization=?1'),
    Metric('Curriculum versions','versions','all retained versions, including retired versions',
           'SELECT count(*) FROM curricula WHERE sect=?1'),
    Metric('Active curricula','curricula','versions without a retirement year',
           'SELECT count(*) FROM curricula WHERE sect=?1 AND retired IS NULL'),
    Metric('Curriculum awards','awards','awards across all retained organization curricula',
           'SELECT count(*) FROM curriculum_awards a JOIN curricula c ON c.id=a.curriculum WHERE c.sect=?1'),
    Metric('Open facilities','facilities','open civic facilities in the organization home, not owned assets',
           """SELECT count(*) FROM civic_facilities f JOIN organizations o ON o.home=f.settlement
              WHERE o.id=?1 AND f.closed IS NULL"""),
)

TECHNIQUE = (
    Metric('Recorded learners','people','distinct knowledge holders, living or deceased',
           'SELECT count(DISTINCT person) FROM knowledge WHERE technique=?1'),
    Metric('Living learners','people','distinct living knowledge holders',
           """SELECT count(DISTINCT k.person) FROM knowledge k JOIN people p ON p.id=k.person
              WHERE k.technique=?1 AND p.death IS NULL"""),
    Metric('Direct derivatives','techniques','immediate children of this technique',
           'SELECT count(*) FROM techniques WHERE parent=?1'),
    Metric('All derivatives','techniques','unique reachable descendants, excluding the source',
           """WITH RECURSIVE derivatives(id) AS (
               SELECT id FROM techniques WHERE parent=?1
               UNION SELECT t.id FROM techniques t JOIN derivatives d ON t.parent=d.id
           ) SELECT count(*) FROM derivatives WHERE id<>?1"""),
    Metric('Manuscripts','records','retained manuscript records for this technique',
           'SELECT count(*) FROM manuscripts WHERE technique=?1'),
)

SCOPES = {
    'person':('people',PERSON),
    'organization':('organizations',ORGANIZATION),
    'technique':('techniques',TECHNIQUE),
}


def inspect(db, scope, identity):
    table,definitions=SCOPES[scope]
    if not db.execute(f'SELECT 1 FROM {table} WHERE id=?',(identity,)).fetchone():
        print(f'No {scope} #{identity} recorded.')
        return
    print(f'{scope.title()} #{identity} | current retained records')
    for metric in definitions:
        value=db.execute(metric.sql,(identity,)).fetchone()[0]
        print(f'  {metric.label}: {value:,} {metric.unit} | {metric.basis}')
