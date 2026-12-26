from app.services.probe_selection import ProbeCandidate, select_probe, select_probes


def test_prefers_connected_same_asn_probe():
    same_asn = [
        ProbeCandidate(probe_id=1, is_connected=True, asn_v4=15169),
        ProbeCandidate(probe_id=2, is_connected=True, asn_v4=15169),
    ]
    geo = [ProbeCandidate(probe_id=99, is_connected=True, country_code="US", distance_km=5)]

    result = select_probe(same_asn, geo)
    assert result.probe_id == 1
    assert result.tier == "same_asn"


def test_skips_disconnected_same_asn_probe_and_falls_back_to_geo():
    same_asn = [ProbeCandidate(probe_id=1, is_connected=False, asn_v4=15169)]
    geo = [ProbeCandidate(probe_id=42, is_connected=True, country_code="US", distance_km=12.5)]

    result = select_probe(same_asn, geo)
    assert result.probe_id == 42
    assert result.tier == "geo_fallback"


def test_falls_back_to_geo_when_no_same_asn_candidates():
    result = select_probe([], [ProbeCandidate(probe_id=7, is_connected=True, distance_km=100)])
    assert result.probe_id == 7
    assert result.tier == "geo_fallback"


def test_geo_fallback_picks_nearest_connected_probe():
    geo = [
        ProbeCandidate(probe_id=1, is_connected=True, distance_km=300),
        ProbeCandidate(probe_id=2, is_connected=True, distance_km=50),
        ProbeCandidate(probe_id=3, is_connected=False, distance_km=1),
    ]
    result = select_probe([], geo)
    assert result.probe_id == 2
    assert result.tier == "geo_fallback"


def test_returns_none_when_no_connected_candidates_anywhere():
    same_asn = [ProbeCandidate(probe_id=1, is_connected=False)]
    geo = [ProbeCandidate(probe_id=2, is_connected=False)]
    assert select_probe(same_asn, geo) is None


def test_returns_none_when_both_lists_empty():
    assert select_probe([], []) is None


def test_geo_candidate_missing_distance_sorts_last():
    geo = [
        ProbeCandidate(probe_id=1, is_connected=True, distance_km=None),
        ProbeCandidate(probe_id=2, is_connected=True, distance_km=10),
    ]
    result = select_probe([], geo)
    assert result.probe_id == 2


def test_select_probes_fills_from_same_asn_first():
    same_asn = [
        ProbeCandidate(probe_id=1, is_connected=True),
        ProbeCandidate(probe_id=2, is_connected=True),
        ProbeCandidate(probe_id=3, is_connected=True),
    ]
    geo = [ProbeCandidate(probe_id=99, is_connected=True, distance_km=5)]

    result = select_probes(same_asn, geo, count=2)
    assert [s.probe_id for s in result] == [1, 2]
    assert all(s.tier == "same_asn" for s in result)


def test_select_probes_spills_into_geo_when_same_asn_insufficient():
    same_asn = [ProbeCandidate(probe_id=1, is_connected=True)]
    geo = [
        ProbeCandidate(probe_id=10, is_connected=True, distance_km=50),
        ProbeCandidate(probe_id=11, is_connected=True, distance_km=5),
    ]

    result = select_probes(same_asn, geo, count=3)
    assert [s.probe_id for s in result] == [1, 11, 10]
    assert [s.tier for s in result] == ["same_asn", "geo_fallback", "geo_fallback"]


def test_select_probes_respects_distance_ordering_within_geo_tier():
    geo = [
        ProbeCandidate(probe_id=1, is_connected=True, distance_km=300),
        ProbeCandidate(probe_id=2, is_connected=True, distance_km=50),
        ProbeCandidate(probe_id=3, is_connected=True, distance_km=100),
    ]
    result = select_probes([], geo, count=2)
    assert [s.probe_id for s in result] == [2, 3]


def test_select_probes_returns_fewer_than_count_when_candidates_scarce():
    same_asn = [ProbeCandidate(probe_id=1, is_connected=True)]
    geo = [ProbeCandidate(probe_id=2, is_connected=True, distance_km=5)]

    result = select_probes(same_asn, geo, count=5)
    assert [s.probe_id for s in result] == [1, 2]


def test_select_probes_returns_empty_when_both_lists_empty():
    assert select_probes([], [], count=3) == []


def test_select_probes_skips_disconnected_candidates():
    same_asn = [
        ProbeCandidate(probe_id=1, is_connected=True),
        ProbeCandidate(probe_id=2, is_connected=False),
    ]
    geo = [
        ProbeCandidate(probe_id=3, is_connected=False, distance_km=1),
        ProbeCandidate(probe_id=4, is_connected=True, distance_km=10),
    ]
    result = select_probes(same_asn, geo, count=3)
    assert [s.probe_id for s in result] == [1, 4]


def test_select_probes_default_count_matches_select_probe():
    same_asn = [ProbeCandidate(probe_id=1, is_connected=True)]
    geo = [ProbeCandidate(probe_id=2, is_connected=True, distance_km=5)]

    single = select_probe(same_asn, geo)
    multi = select_probes(same_asn, geo)
    assert len(multi) == 1
    assert multi[0] == single


def test_select_probes_own_probe_ranks_above_same_asn():
    own = ProbeCandidate(probe_id=999, is_connected=True)
    same_asn = [ProbeCandidate(probe_id=1, is_connected=True)]
    geo = [ProbeCandidate(probe_id=2, is_connected=True, distance_km=5)]

    result = select_probes(same_asn, geo, count=3, own_probe=own)
    assert [s.probe_id for s in result] == [999, 1, 2]
    assert result[0].tier == "own_probe"


def test_select_probes_disconnected_own_probe_is_skipped():
    own = ProbeCandidate(probe_id=999, is_connected=False)
    same_asn = [ProbeCandidate(probe_id=1, is_connected=True)]

    result = select_probes(same_asn, [], count=1, own_probe=own)
    assert [s.probe_id for s in result] == [1]
    assert result[0].tier == "same_asn"


def test_select_probes_own_probe_none_behaves_like_default():
    same_asn = [ProbeCandidate(probe_id=1, is_connected=True)]
    result = select_probes(same_asn, [], count=1, own_probe=None)
    assert [s.probe_id for s in result] == [1]


def test_select_probes_own_probe_deduped_if_also_in_same_asn_list():
    own = ProbeCandidate(probe_id=1, is_connected=True)
    same_asn = [ProbeCandidate(probe_id=1, is_connected=True), ProbeCandidate(probe_id=2, is_connected=True)]

    result = select_probes(same_asn, [], count=2, own_probe=own)
    assert [s.probe_id for s in result] == [1, 2]
    assert result[0].tier == "own_probe"


def test_select_probes_own_probe_alone_fills_count_one():
    own = ProbeCandidate(probe_id=999, is_connected=True)
    result = select_probes([], [], count=1, own_probe=own)
    assert [s.probe_id for s in result] == [999]
