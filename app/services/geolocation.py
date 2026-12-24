import math

import httpx

RIPESTAT_GEOLOC_URL = "https://stat.ripe.net/data/maxmind-geo-lite/data.json"
_EARTH_RADIUS_KM = 6371.0


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    return 2 * _EARTH_RADIUS_KM * math.asin(math.sqrt(a))


def lookup_geolocation(ip: str, client: httpx.Client | None = None) -> tuple[float, float] | None:
    owns_client = client is None
    client = client or httpx.Client(timeout=10.0)
    try:
        resp = client.get(RIPESTAT_GEOLOC_URL, params={"resource": ip})
        resp.raise_for_status()
        locations = resp.json().get("data", {}).get("located_resources", [])
        if not locations:
            return None
        loc = locations[0].get("locations", [])
        if not loc:
            return None
        lat, lon = loc[0].get("latitude"), loc[0].get("longitude")
        if lat is None or lon is None:
            return None
        return (lat, lon)
    except httpx.HTTPError:
        return None
    finally:
        if owns_client:
            client.close()
