import httpx

from app.config import settings

_cached_ip: str | None = None


def get_server_public_ip() -> str:
    global _cached_ip
    if settings.server_public_ip:
        return settings.server_public_ip
    if _cached_ip is None:
        resp = httpx.get("https://api.ipify.org", timeout=10.0)
        resp.raise_for_status()
        _cached_ip = resp.text.strip()
    return _cached_ip
