from pathlib import Path

from app.services.traceroute_parser import parse_traceroute_output

FIXTURES = Path(__file__).parent / "fixtures"


def load_fixture(name: str) -> str:
    return (FIXTURES / name).read_text()


def test_google_com_fixture_hop_count_and_ordering():
    hops = parse_traceroute_output(load_fixture("traceroute_google_com.txt"))
    assert [h.hop for h in hops] == list(range(1, 21))


def test_normal_hop_all_replies():
    hops = parse_traceroute_output(load_fixture("traceroute_google_com.txt"))
    hop1 = hops[0]
    assert hop1.ip == "172.28.208.1"
    assert hop1.rtt_ms == [0.495, 0.471, 0.465]


def test_full_timeout_hop_shown_as_data_not_dropped():
    hops = parse_traceroute_output(load_fixture("traceroute_google_com.txt"))
    hop3 = hops[2]
    assert hop3.hop == 3
    assert hop3.ip is None
    assert hop3.rtt_ms == [None, None, None]


def test_partial_timeout_hop_preserves_star_positions():
    hops = parse_traceroute_output(load_fixture("traceroute_google_com.txt"))
    hop11 = hops[10]
    assert hop11.hop == 11
    assert hop11.ip == "209.85.175.48"
    assert hop11.rtt_ms == [None, 51.364, None]


def test_multi_ip_hop_uses_first_ip_as_canonical_and_collects_all_rtts():
    hops = parse_traceroute_output(load_fixture("traceroute_google_com.txt"))
    hop6 = hops[5]
    assert hop6.ip == "192.168.227.99"
    assert hop6.rtt_ms == [36.281, 36.152, 36.345]

    hop7 = hops[6]
    assert hop7.ip == "192.168.174.156"
    assert hop7.rtt_ms == [34.224, 33.240, 33.887]


def test_final_hop_reaches_target_with_hostname():
    hops = parse_traceroute_output(load_fixture("traceroute_google_com.txt"))
    last = hops[-1]
    assert last.ip == "172.217.27.142"
    assert last.rtt_ms == [129.567, 129.542, 129.517]


def test_8_8_8_8_fixture_terminal_hop():
    hops = parse_traceroute_output(load_fixture("traceroute_8_8_8_8.txt"))
    assert len(hops) == 13
    last = hops[-1]
    assert last.ip == "8.8.8.8"
    assert last.rtt_ms == [56.959, 62.584, 66.251]


def test_8_8_8_8_fixture_consecutive_full_timeout_hops():
    hops = parse_traceroute_output(load_fixture("traceroute_8_8_8_8.txt"))
    for hop_num in (3, 4, 5, 8, 9, 10, 12):
        hop = next(h for h in hops if h.hop == hop_num)
        assert hop.ip is None
        assert hop.rtt_ms == [None, None, None]
