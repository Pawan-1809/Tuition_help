"""Return geocoder-backed choices for the registration and profile forms."""
import hashlib
import math
import requests

from django.conf import settings
from django.core import signing
from django.core.cache import cache
from django.http import JsonResponse
from django.views.decorators.http import require_GET

from .postal import postal_areas

USER_AGENT = 'TuitionConnect/1.0 (findtutor.support@gmail.com)'


def coordinates(lat, lon):
    try:
        lat, lon = float(lat), float(lon)
    except (ValueError, TypeError):
        return None
    if math.isfinite(lat) and math.isfinite(lon) and abs(lat) <= 90 and abs(lon) <= 180:
        return lat, lon


def _make_place(label, lat, lon, seen):
    clean = ' '.join(str(label).split())[:500]
    if not clean or clean in seen:
        return None
    seen.add(clean)
    place = {'label': clean, 'lat': float(lat), 'lon': float(lon)}
    return {'label': clean, 'token': signing.dumps(place, salt='tuition.place', compress=True)}


def _online_lookup(query, point, geoapify):
    params = {'lang': 'en', 'limit': 1 if point else 10}
    if geoapify:
        base_url = 'https://api.geoapify.com/v1/geocode'
        path = 'reverse' if point else 'autocomplete'
        params['apiKey'] = settings.GEOAPIFY_API_KEY
        if not point:
            params.update(text=query, filter='countrycode:in')
    else:
        base_url = settings.PHOTON_BASE_URL.rstrip('/')
        path = 'reverse' if point else 'api'
        if not point:
            params.update(q=query, countrycode='IN')
    if point:
        params.update(lat=point[0], lon=point[1])

    response = requests.get(f'{base_url}/{path}', params=params, timeout=3, headers={'User-Agent': USER_AGENT})
    response.raise_for_status()
    places, seen = [], set()
    for feature in response.json().get('features', []):
        props = feature.get('properties', {})
        position = feature.get('geometry', {}).get('coordinates') or []
        if len(position) < 2 or not coordinates(position[1], position[0]):
            continue
        street = ' '.join(str(props[k]) for k in ('housenumber', 'street') if props.get(k))
        parts = [props.get('name'), street, *(props.get(k) for k in
                 ('locality', 'suburb', 'district', 'city', 'county', 'state', 'postcode', 'country'))]
        label = props.get('formatted') or ', '.join(dict.fromkeys(str(part) for part in parts if part))
        # A reverse lookup supplies a label for the device's position, not a replacement point.
        item = _make_place(label, *(point or (position[1], position[0])), seen)
        if item:
            places.append(item)
    return places


def lookup(query, point):
    postal = [] if point else [
        _make_place(label, lat, lon, set()) for label, lat, lon in postal_areas(query)
    ]
    if postal and query.isdigit():
        return postal
    providers = [True, False] if settings.GEOAPIFY_API_KEY else [False]
    online = []
    for geoapify in providers:
        try:
            online = _online_lookup(query, point, geoapify)
        except (requests.RequestException, ValueError, KeyError, TypeError):
            continue
        if online:
            break
    if point:
        pin = _make_place(f'GPS pin ({point[0]:.5f}, {point[1]:.5f})', *point, set())
        return (online[:1] + [pin]) if online else [pin]
    return (online[:8] + postal)[:12]


@require_GET
def place_search(request):
    query = request.GET.get('q', '').strip()
    point = coordinates(request.GET.get('lat'), request.GET.get('lon'))
    if not point and not 2 <= len(query) <= 160:
        return JsonResponse({'results': []})
    point = tuple(round(n, 5) for n in point) if point else None
    cache_key = 'places:v3:' + hashlib.sha256(str(point or query.casefold()).encode()).hexdigest()
    results = cache.get(cache_key)
    if results is None:
        client_key = 'place-rate:' + request.META.get('REMOTE_ADDR', 'unknown')
        cache.add(client_key, 0, timeout=60)
        if cache.incr(client_key) > 60:
            return JsonResponse({'error': 'Please wait a minute before searching again.'}, status=429)
        results = lookup(query, point)
        cache.set(cache_key, results, timeout=3600 if results else 30)
    return JsonResponse({'results': results})
