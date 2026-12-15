"""Read recorded knowledge from a person or institutional custody perspective."""


def window(page):
    if not 1<=page<=1000000:
        raise ValueError('Invalid page')
    return (page-1)*15


def person(db, identity, page=1):
    offset=window(page)
    owner=db.execute('SELECT name,death FROM people WHERE id=?',(identity,)).fetchone()
    if not owner:
        print('No such person.')
        return
    print(f'Personal knowledge record | {owner[0]} #{identity}' + (' | historical' if owner[1] is not None else ''))
    rows=db.execute("""SELECT t.id,t.name,k.learned,k.mastery,coalesce(p.source_type,'unrecorded')
        FROM knowledge k JOIN techniques t ON t.id=k.technique
        LEFT JOIN knowledge_provenance p ON p.person=k.person AND p.technique=k.technique
        WHERE k.person=? ORDER BY k.learned DESC,t.id DESC LIMIT 16 OFFSET ?""",(identity,offset)).fetchall()
    for technique,name,learned,mastery,source in rows[:15]:
        print(f'  #{technique} {name} | learned {learned} | mastery {mastery} | source {source}')
    if not rows:
        print('  No retained knowledge on this page.')
    if len(rows)>15:
        print(f'More records on page {page+1}.')


def organization(db, identity, page=1):
    offset=window(page)
    owner=db.execute('SELECT name,dissolved FROM organizations WHERE id=?',(identity,)).fetchone()
    if not owner:
        print('No such organization.')
        return
    year=int(db.execute("SELECT value FROM meta WHERE key='year'").fetchone()[0])
    print(f'Institutional custody record | {owner[0]} #{identity}' + (' | historical' if owner[1] is not None else ''))
    rows=db.execute("""SELECT m.id,t.id,t.name,m.written,m.expires,'manuscript' FROM manuscripts m
        JOIN techniques t ON t.id=m.technique WHERE m.organization=?
        UNION ALL SELECT v.id,t.id,t.name,v.copied,NULL,'restricted vault' FROM sect_vault_copies v
        JOIN techniques t ON t.id=v.technique WHERE v.sect=? AND v.retired IS NULL
        ORDER BY 4 DESC,6,1 DESC LIMIT 16 OFFSET ?""",(identity,identity,offset)).fetchall()
    for vessel,technique,name,written,expires,kind in rows[:15]:
        state='expired' if expires is not None and expires<year else 'recorded'
        print(f'  {kind} #{vessel} | technique #{technique} {name} | {written} | {state}')
    if not rows:
        print('  No retained custody records on this page.')
    if len(rows)>15:
        print(f'More records on page {page+1}.')
