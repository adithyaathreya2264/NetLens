import httpx
import pytest

from app.services.asn_lookup import AsnLookupService, is_routable


def make_client(handler):
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_is_routable():
    assert is_routable("8.8.8.8") is True
    assert is_routable("172.217.27.142") is True
    assert is_routable("10.1.2.3") is False
    assert is_routable("192.168.1.1") is False
    assert is_routable("169.254.1.1") is False
    assert is_routable("100.64.0.1") is False
    assert is_routable("not-an-ip") is False


def test_lookup_returns_asn_for_routable_ip():
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.params["resource"] == "8.8.8.8"
        return httpx.Response(200, json={"data": {"asns": ["15169"], "prefix": "8.8.8.0/24"}})

    service = AsnLookupService(client=make_client(handler))
    assert service.lookup("8.8.8.8") == "AS15169"


def test_lookup_skips_network_call_for_private_ip():
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return httpx.Response(200, json={"data": {"asns": []}})

    service = AsnLookupService(client=make_client(handler))
    assert service.lookup("192.168.1.1") is None
    assert calls == []


def test_lookup_returns_none_for_none_ip():
    service = AsnLookupService(client=make_client(lambda r: httpx.Response(200, json={})))
    assert service.lookup(None) is None


def test_lookup_handles_no_asn_data_without_crashing():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"data": {"asns": []}})

    service = AsnLookupService(client=make_client(handler))
    assert service.lookup("203.0.113.1") is None


def test_lookup_handles_http_error_without_crashing():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(500)

    service = AsnLookupService(client=make_client(handler))
    assert service.lookup("203.0.113.1") is None


def test_lookup_caches_repeated_ip():
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return httpx.Response(200, json={"data": {"asns": ["15169"]}})

    service = AsnLookupService(client=make_client(handler))
    service.lookup("8.8.8.8")
    service.lookup("8.8.8.8")
    service.lookup("8.8.8.8")
    assert len(calls) == 1


def test_lookup_many_dedupes_and_skips_none():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"data": {"asns": ["15169"]}})

    service = AsnLookupService(client=make_client(handler))
    result = service.lookup_many(["8.8.8.8", None, "8.8.8.8"])
    assert result == {"8.8.8.8": "AS15169"}
