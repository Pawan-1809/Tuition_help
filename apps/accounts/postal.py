"""Offline Indian postal areas from the bundled GeoNames postal extract (CC BY 4.0)."""
from collections import defaultdict
from functools import lru_cache
from pathlib import Path
from zipfile import ZipFile


@lru_cache(maxsize=1)
def _index():
    by_pin, by_name = defaultdict(list), defaultdict(list)
    archive = Path(__file__).with_name('data') / 'geonames-IN.zip'
    with ZipFile(archive) as dataset, dataset.open('IN.txt') as rows:
        for row in rows:
            _, pin, name, _ = row.split(b'\t', 3)
            by_pin[pin].append(row)
            by_name[name.lower()[:2]].append(row)
    return by_pin, by_name


def postal_areas(query, limit=12):
    terms = query.lower().replace(',', ' ').split()
    if not terms or len(terms[0]) < 2:
        return []
    by_pin, by_name = _index()
    pin = next((word for word in terms if len(word) == 6 and word.isdigit()), None)
    rows = by_pin.get(pin.encode(), ()) if pin else by_name.get(terms[0].encode()[:2], ())
    matches = []
    phrase = ' '.join(terms)
    for row in rows:
        _, code, name, state, _, district, _, town, _, lat, lon, accuracy = row.decode().strip().split('\t')
        area = ', '.join(dict.fromkeys(part for part in (name, town, district, state, code) if part))
        normalized = area.casefold()
        if not all(term in normalized for term in terms):
            continue
        # Prefer the most specific name and the best available coordinate precision.
        priority = (name.casefold() != phrase, -int(accuracy), name)
        matches.append((priority, area, lat, lon))
    matches.sort()
    return [(f'{area} (postal area)', lat, lon) for _, area, lat, lon in matches[:limit]]
