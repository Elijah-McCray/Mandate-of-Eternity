"""Coordinate views of terrain, carrying capacity, and political affiliation."""


TERRAIN_SYMBOLS = {
    'river valley': 'R', 'grassland': 'G', 'forest': 'F', 'highland': 'H', 'wetland': 'W',
}


def geography(db):
    """Geography.

    Parameters: db.
    """
    return {
        (x, y): (sid, terrain, people, capacity, shortage, league, water)
        for sid, x, y, terrain, people, capacity, shortage, league, water in db.execute('''SELECT
            s.id,
            s.x,
            s.y,
            s.terrain,
            s.population,
            s.capacity,
            s.shortage,
            f.federation,
            c.downstream
        FROM settlements s LEFT JOIN federation_members f ON f.settlement=s.id AND f.left IS NULL
            LEFT JOIN catchments c ON c.settlement=s.id ORDER BY s.y,s.x''')
    }


def markings(mode, cell):
    """Markings.

    Parameters: mode, cell.
    """
    sid, terrain, population, capacity, shortage, league, water = cell
    if mode == 'terrain':
        return TERRAIN_SYMBOLS[terrain]
    if mode == 'league':
        return f'L{league}' if league else 'I'
    if mode == 'pressure':
        if shortage:
            return '!'
        return str(min(9, population * 9 // max(1, capacity)))
    if mode == 'water':
        return f'>{water}' if water is not None else 'B'
    return str(sid)


def print_key(mode):
    """Print key.

    Parameters: mode.
    """
    captions = {
        'terrain': 'R river valley | G grassland | F forest | H highland | W wetland',
        'league': 'L followed by league ID | I independent',
        'pressure': '0–9 population relative to capacity | ! food shortage',
        'water': 'Arrow followed by downstream settlement ID | B local basin',
        'ids': 'Settlement IDs',
    }
    print(captions[mode] + ' | . unoccupied')


def show(db, args):
    """Show.

    Parameters: db, args.
    """
    mode = args[0] if args else 'terrain'
    if mode not in ('terrain', 'league', 'pressure', 'water', 'ids') or len(args) not in (0, 1, 4):
        raise ValueError(
            'Use atlas [terrain|league|pressure|water|ids] [CENTER_X CENTER_Y RADIUS].')
    cities = geography(db)
    if not cities:
        print('No settlements recorded.')
        return
    if len(args) == 4:
        center_x, center_y, radius = map(int, args[1:])
        if not 1 <= radius <= 20:
            raise ValueError('Use a map radius between 1 and 20.')
        low_x, high_x = center_x - radius, center_x + radius
        low_y, high_y = center_y - radius, center_y + radius
    else:
        low_x = min(x for x, _ in cities)
        high_x = max(x for x, _ in cities)
        low_y = min(y for _, y in cities)
        high_y = max(y for _, y in cities)
        if high_x - low_x > 40 or high_y - low_y > 40:
            print('Map spans more than 41 cells. Supply a center coordinate and radius.')
            return
    width = 6 if mode in ('league', 'water', 'ids') else 3
    print_key(mode)
    print(' y / x ' + ''.join(str(x).rjust(width) for x in range(low_x, high_x + 1)))
    for y in range(low_y, high_y + 1):
        cells = []
        for x in range(low_x, high_x + 1):
            coordinate = (x, y)
            glyph = markings(mode, cities[coordinate]) if coordinate in cities else '.'
            cells.append(glyph.rjust(width))
        print(f'{y:>6} ' + ''.join(cells))
