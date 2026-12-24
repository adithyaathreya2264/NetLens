import ipaddress

import httpx

RIPESTAT_NETWORK_INFO_URL = "https://stat.ripe.net/data/network-info/data.json"


def is_routable(ip: str) -> bool:
    try:
        addr = ipaddress.ip_address(ip)
    except ValueError:
        return False
    return addr.is_global


class AsnLookupService:
    def __init__(self, client: httpx.Client | None = None):
        self._client = client or httpx.Client(timeout=10.0)
        self._cache: dict[str, str | None] = {}

    def lookup(self, ip: str | None) -> str | None:
        if ip is None:
            return None
        if ip in self._cache:
            return self._cache[ip]

        if not is_routable(ip):
            self._cache[ip] = None
            return None

        asn = self._fetch_asn(ip)
        self._cache[ip] = asn
        return asn

    def lookup_many(self, ips: list[str | None]) -> dict[str, str | None]:
        return {ip: self.lookup(ip) for ip in ips if ip is not None}

    def _fetch_asn(self, ip: str) -> str | None:
        try:
            resp = self._client.get(RIPESTAT_NETWORK_INFO_URL, params={"resource": ip})
            resp.raise_for_status()
        except httpx.HTTPError:
            return None

        asns = resp.json().get("data", {}).get("asns") or []
        if not asns:
            return None
        return f"AS{asns[0]}"
