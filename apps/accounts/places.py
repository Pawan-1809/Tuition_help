"""Return geocoder-backed choices for the registration and profile forms."""
import hashlib
import math
import requests

from django.conf import settings
from django.core import signing
from django.core.cache import cache
from django.http import JsonResponse
from django.views.decorators.http import require_GET


def coordinates(lat, lon):
    try:
        lat, lon = float(lat), float(lon)
    except (ValueError, TypeError):
        return None
    if math.isfinite(lat) and math.isfinite(lon) and abs(lat) <= 90 and abs(lon) <= 180:
        return lat, lon


def lookup(query, point):
    if settings.GEOAPIFY_API_KEY:
        params = {'apiKey': settings.GEOAPIFY_API_KEY, 'lang': 'en', 'limit': 1 if point else 5}
        if point:
            params.update(lat=point[0], lon=point[1])
        else:
            params.update(text=query, bias='countrycode:in')
        url = 'https://api.geoapify.com/v1/geocode/' + ('reverse' if point else 'autocomplete')
    else:
        params = {'lang': 'en', 'limit': 1 if point else 5}
        if point:
            params.update(lat=point[0], lon=point[1])
        else:
            params.update(q=query, lat=22.6, lon=79, zoom=4)
        url = settings.PHOTON_BASE_URL + ('/reverse' if point else '/api')
    response = requests.get(url, params=params, timeout=6, headers={'User-Agent': 'TuitionConnect/1.0 (tutor directory)'})
    response.raise_for_status()
    places = []
    seen = set()
    for feature in response.json().get('features', []):
        props = feature['properties']
        lon, lat = feature['geometry']['coordinates'][:2]
        if not coordinates(lat, lon):
            continue
        street = ' '.join(str(props[key]) for key in ('housenumber', 'street') if props.get(key))
        parts = [props.get('name'), street, *(props.get(key) for key in ('district', 'city', 'state', 'postcode', 'country'))]
        label = props.get('formatted') or ', '.join(dict.fromkeys(str(part) for part in parts if part))
        if label and label not in seen:
            seen.add(label)
            place = {'label': label[:500], 'lat': lat, 'lon': lon}
            places.append({'label': place['label'], 'token': signing.dumps(place, salt='tuition.place', compress=True)})
    return places


@require_GET
def place_search(request):
    query = request.GET.get('q', '').strip()
    point = coordinates(request.GET.get('lat'), request.GET.get('lon'))
    if not point and not 3 <= len(query) <= 160:
        return JsonResponse({'results': []})
    # Share repeated searches and coarsen GPS to roughly street-level precision.
    point = tuple(round(n, 3) for n in point) if point else None
    cache_key = 'places:' + hashlib.sha256(str(point or query.casefold()).encode()).hexdigest()
    results = cache.get(cache_key)
    if results is None:
        client_key = 'place-rate:' + str(request.META.get('REMOTE_ADDR'))
        cache.add(client_key, 0, timeout=60)
        if cache.incr(client_key) > 60:
            return JsonResponse({'error': 'Please wait a minute before searching again.'}, status=429)
        try:
            results = lookup(query, point)
        except (requests.RequestException, ValueError, KeyError, TypeError):
            return JsonResponse({'error': 'Address service is busy. Please try again.'}, status=503)
        cache.set(cache_key, results, timeout=3600)
    return JsonResponse({'results': results})
