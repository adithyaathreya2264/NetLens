import ast
import sys
from pathlib import Path

from app.services.alignment_engine import AlignedHop, align_paths, generate_summary


def test_alignment_engine_has_zero_non_stdlib_imports():
    """Guardrail: the alignment engine must stay decoupled from Atlas/traceroute/FastAPI
    code so it can be extracted and reused standalone (see contrib/reverse-traceroute-align/)."""
    source = (Path(__file__).parent.parent / "services" / "alignment_engine.py").read_text()
    tree = ast.parse(source)
    imported_modules = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported_modules.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported_modules.add(node.module.split(".")[0])

    non_stdlib = imported_modules - sys.stdlib_module_names
    assert not non_stdlib, f"alignment_engine.py must only import stdlib modules, found: {non_stdlib}"


def hop(n, ip, asn, rtt=1.0):
    return AlignedHop(hop=n, ip=ip, asn=asn, rtt_ms=[rtt])


def test_no_shared_asn_returns_empty_alignment():
    forward = [hop(1, "10.0.0.1", "AS1"), hop(2, "10.0.0.2", "AS2")]
    return_path = [hop(1, "10.0.1.1", "AS3"), hop(2, "10.0.1.2", "AS4")]

    result = align_paths(forward, return_path)
    assert result.shared_asns == []
    assert result.divergence_point is None
    assert "no common ASN" in generate_summary(result)


def test_single_shared_asn_with_divergence_on_both_sides():
    forward = [
        hop(1, "1.1.1.1", "AS100"),
        hop(2, "1.1.1.2", "AS200"),
        hop(3, "1.1.1.3", "AS300"),
    ]
    return_path = [
        hop(1, "2.2.2.1", "AS400"),
        hop(2, "2.2.2.2", "AS200"),
        hop(3, "2.2.2.3", "AS500"),
    ]

    result = align_paths(forward, return_path)
    assert result.shared_asns == ["AS200"]
    dp = result.divergence_point
    assert dp.after_asn == "AS200"
    assert dp.forward_exits_via == "AS300"
    assert dp.return_exits_via == "AS500"

    summary = generate_summary(result)
    assert summary == (
        "Forward and return traffic both cross AS200, then diverge — "
        "forward exits via AS300, return path (as seen near the destination) exits via AS500."
    )


def test_multiple_shared_asns_picks_last_forward_occurrence_as_anchor():
    forward = [
        hop(1, "1.1.1.1", "AS100"),
        hop(2, "1.1.1.2", "AS200"),
        hop(3, "1.1.1.3", "AS300"),
        hop(4, "1.1.1.4", "AS400"),
    ]
    return_path = [
        hop(1, "2.2.2.1", "AS500"),
        hop(2, "2.2.2.2", "AS300"),
        hop(3, "2.2.2.3", "AS100"),
        hop(4, "2.2.2.4", "AS600"),
    ]

    result = align_paths(forward, return_path)
    # AS100 and AS300 are shared; AS300 occurs later in forward's hop order -> anchor
    assert set(result.shared_asns) == {"AS100", "AS300"}
    dp = result.divergence_point
    assert dp.after_asn == "AS300"
    assert dp.forward_exits_via == "AS400"
    assert dp.return_exits_via == "AS100"


def test_full_overlap_same_sequence():
    forward = [hop(1, "1.1.1.1", "AS1"), hop(2, "1.1.1.2", "AS2"), hop(3, "1.1.1.3", "AS3")]
    return_path = [hop(1, "1.1.1.1", "AS1"), hop(2, "1.1.1.2", "AS2"), hop(3, "1.1.1.3", "AS3")]

    result = align_paths(forward, return_path)
    assert set(result.shared_asns) == {"AS1", "AS2", "AS3"}
    dp = result.divergence_point
    assert dp.after_asn == "AS3"
    assert dp.forward_exits_via is None
    assert dp.return_exits_via is None
    assert "neither path shows further route" in generate_summary(result)


def test_missing_asn_data_on_some_hops_is_skipped_not_crashing():
    forward = [
        hop(1, "1.1.1.1", None),
        hop(2, "1.1.1.2", "AS1"),
        hop(3, None, None),
        hop(4, "1.1.1.4", "AS2"),
    ]
    return_path = [
        hop(1, "2.2.2.1", None),
        hop(2, None, None),
        hop(3, "2.2.2.3", "AS1"),
        hop(4, "2.2.2.4", "AS9"),
    ]

    result = align_paths(forward, return_path)
    assert result.shared_asns == ["AS1"]
    dp = result.divergence_point
    assert dp.after_asn == "AS1"
    assert dp.forward_exits_via == "AS2"
    assert dp.return_exits_via == "AS9"


def test_forward_ends_exactly_at_anchor_return_continues():
    forward = [hop(1, "1.1.1.1", "AS1"), hop(2, "1.1.1.2", "AS2")]
    return_path = [hop(1, "2.2.2.1", "AS2"), hop(2, "2.2.2.2", "AS3")]

    result = align_paths(forward, return_path)
    dp = result.divergence_point
    assert dp.after_asn == "AS2"
    assert dp.forward_exits_via is None
    assert dp.return_exits_via == "AS3"
    summary = generate_summary(result)
    assert "forward path ends there" in summary


def test_return_ends_exactly_at_anchor_forward_continues():
    forward = [hop(1, "1.1.1.1", "AS1"), hop(2, "1.1.1.2", "AS2")]
    return_path = [hop(1, "2.2.2.1", "AS3"), hop(2, "2.2.2.2", "AS2")]

    result = align_paths(forward, return_path)
    dp = result.divergence_point
    assert dp.after_asn == "AS2"
    assert dp.forward_exits_via is None
    assert dp.return_exits_via is None

    # forward has no hop after its own anchor occurrence either, both end there
    forward2 = [hop(1, "1.1.1.1", "AS1"), hop(2, "1.1.1.2", "AS2"), hop(3, "1.1.1.3", "AS9")]
    result2 = align_paths(forward2, return_path)
    dp2 = result2.divergence_point
    assert dp2.after_asn == "AS2"
    assert dp2.forward_exits_via == "AS9"
    assert dp2.return_exits_via is None
    summary2 = generate_summary(result2)
    assert "return path (as seen near the destination) ends there" in summary2


def test_repeated_anchor_asn_across_consecutive_hops_is_skipped_when_finding_exit():
    forward = [
        hop(1, "1.1.1.1", "AS1"),
        hop(2, "1.1.1.2", "AS1"),
        hop(3, "1.1.1.3", "AS2"),
    ]
    return_path = [hop(1, "2.2.2.1", "AS1"), hop(2, "2.2.2.2", "AS5")]

    result = align_paths(forward, return_path)
    dp = result.divergence_point
    assert dp.after_asn == "AS1"
    assert dp.forward_exits_via == "AS2"
    assert dp.return_exits_via == "AS5"
