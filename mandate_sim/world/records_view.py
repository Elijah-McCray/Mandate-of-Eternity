"""Read recorded knowledge from a person or institutional custody perspective."""


def window(page):
    """Window.

    Parameters: page.
    """
    if not 1 <= page <= 1000000:
        raise ValueError('Invalid page')
    return (page - 1) * 15


def person(db, identity, page=1):
    """Person.

    Parameters: db, identity, page.
    """
    offset = window(page)
    owner = db.execute('SELECT name,death FROM people WHERE id=?', (identity,)).fetchone()
    if not owner:
        print('No such person.')
        return
    print(f'Personal knowledge record | {owner[0]} #{identity}' +
          (' | historical' if owner[1] is not None else ''))
    rows = db.execute("""SELECT t.id,t.name,k.learned,k.mastery,coalesce(p.source_type,'unrecorded')
        FROM knowledge k JOIN techniques t ON t.id=k.technique
        LEFT JOIN knowledge_provenance p ON p.person=k.person AND p.technique=k.technique
        WHERE k.person=? ORDER BY k.learned DESC,t.id DESC LIMIT 16 OFFSET ?""", (identity, offset)).fetchall()
    for technique, name, learned, mastery, source in rows[:15]:
        print(f'  #{technique} {name} | learned {learned} | mastery {mastery} | source {source}')
    if not rows:
        print('  No retained knowledge on this page.')
    if len(rows) > 15:
        print(f'More records on page {page+1}.')
    if page == 1 and db.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='style_practitioners'"
    ).fetchone():
        styles = db.execute("""SELECT
            ps.id,
            ps.style_name,
            ps.status,
            sp.proficiency
        FROM style_practitioners sp JOIN personal_styles ps ON ps.id=sp.style
            WHERE sp.person=? ORDER BY sp.proficiency DESC,ps.id LIMIT 5""", (identity,)).fetchall()
        for sid, sname, status, prof in styles:
            print(f'  style #{sid} {sname} [{status}] | proficiency {prof}%')


def organization(db, identity, page=1):
    """Organization.

    Parameters: db, identity, page.
    """
    offset = window(page)
    owner = db.execute('SELECT name,dissolved FROM organizations WHERE id=?',
                       (identity,)).fetchone()
    if not owner:
        print('No such organization.')
        return
    year = int(db.execute("SELECT value FROM meta WHERE key='year'").fetchone()[0])
    print(f'Institutional custody record | {owner[0]} #{identity}' +
          (' | historical' if owner[1] is not None else ''))
    rows = db.execute("""SELECT m.id,t.id,t.name,m.written,m.expires,'manuscript' FROM manuscripts m
        JOIN techniques t ON t.id=m.technique WHERE m.organization=?
        UNION ALL SELECT v.id,t.id,t.name,v.copied,NULL,'restricted vault' FROM sect_vault_copies v
        JOIN techniques t ON t.id=v.technique WHERE v.sect=? AND v.retired IS NULL
        ORDER BY 4 DESC,6,1 DESC LIMIT 16 OFFSET ?""", (identity, identity, offset)).fetchall()
    for vessel, technique, name, written, expires, kind in rows[:15]:
        state = 'expired' if expires is not None and expires < year else 'recorded'
        print(f'  {kind} #{vessel} | technique #{technique} {name} | {written} | {state}')
    if not rows:
        print('  No retained custody records on this page.')
    if len(rows) > 15:
        print(f'More records on page {page+1}.')


def settlement(db, identity, page=1):
    """Show public records and locally received knowledge at a settlement (non-authoritative)."""
    offset = window(page)
    site = db.execute('SELECT name FROM settlements WHERE id=?', (identity,)).fetchone()
    if not site:
        print('No such settlement.')
        return
    year = int(db.execute("SELECT value FROM meta WHERE key='year'").fetchone()[0])
    print(
        f'Public local record | {site[0]} #{identity} | year {year} (excludes hidden world state)')
    parts = []
    if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='town_news'").fetchone():
        parts.append(("""SELECT 'news',n.id,n.subject,t.received,t.confidence,n.headline
            FROM town_news t JOIN news_notices n ON n.id=t.notice
            WHERE t.settlement=? AND n.expires>=?""", (identity, year)))
    if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='discovered_principles'").fetchone():
        parts.append(("""SELECT 'principle',id,'law observation',discovered_year,confidence,local_name
            FROM discovered_principles WHERE site=?""", (identity,)))
    if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='regional_realm_names'").fetchone():
        parts.append(("""SELECT 'realm alias',realm_rank,'cultivation',coined_year,100,local_alias
            FROM regional_realm_names WHERE site=?""", (identity,)))
    if not parts:
        print('  No public record tables available in this save.')
        return
    sql = ' UNION ALL '.join(q for q, _ in parts) + ' ORDER BY 4 DESC,1,2 DESC LIMIT 16 OFFSET ?'
    params = tuple(p for _, ps in parts for p in ps) + (offset,)
    rows = db.execute(sql, params).fetchall()
    for kind, rec_id, label, rec_year, conf, summary in rows[:15]:
        print(f'  {kind} #{rec_id} | {label} | yr {rec_year} | conf {conf}% | {summary}')
    if not rows:
        print('  No public records on this page.')
    if len(rows) > 15:
        print(f'More records on page {page+1}.')
