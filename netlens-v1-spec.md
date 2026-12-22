# NetLens v1 — Product & Build Spec

## Problem

Traceroute is the standard internet diagnostic tool, but it has a well-documented, fundamental blind spot: it only reveals the *forward* path from source to destination. It cannot see the return path, because ICMP replies may travel back over an entirely different route (asymmetric routing). This isn't a minor gap — it's cited as traceroute's fundamental limitation in networking research (Katz-Bassett et al., "Reverse Traceroute," NSDI 2010), and it's the direct cause of real, hard-to-diagnose problems: stateful firewalls dropping legitimate traffic, broken NAT, and connection issues that look fine on a forward trace but aren't.

**Competitive check performed before scoping this:** every mainstream traceroute tool (PingPlotter, VisualRoute, TraceMapper, ProbeOps, Kentik, Datadog) is forward-path-only. RIPE Atlas — the most relevant public measurement platform — ships four purpose-built visualization tools (Khipu, Path Divergence, Path Analysis, TraceMON), and none of them compare a forward path against an inferred return path for a single source-destination pair:

| RIPE Atlas tool | What it compares |
|---|---|
| Khipu | many probes → one target (topology) |
| Path Divergence | one probe → many targets (where paths split by destination) |
| Path Analysis | one path → itself over time (routing/RTT change detection) |
| **NetLens (this project)** | **one path, forward vs. return, at one point in time** |

This is the gap. It's narrow, it's real, and nothing found in this search covers it directly.

## v1 Scope

A single-page tool. User enters a target (IP or hostname). The tool returns:

1. **Forward path** — traceroute from our server to the target (hop list: IP, resolved ASN, RTT samples, `*` for non-replies shown as data, not hidden).
2. **Return-side path** — a traceroute launched from a RIPE Atlas probe near the target, aimed back at our server's IP. This approximates the reverse path (it is not literally the same packets' path — the spec and UI must say so).
3. **Probe selection** — prefer a probe in the same ASN as the target; fall back to nearest-geography if none exists in that ASN, and *label which fallback tier was used* in the output so the user knows the confidence level.
4. **Alignment** — align the two hop sequences by shared ASN (not hostname — DNS reverse lookups are unreliable/slow, and not raw hop-index — hop counts differ for structural reasons even on "the same" route). Find common ASNs present in both sequences as anchor points; report what lies between anchors on each side.
5. **Output** — one plain-language sentence describing where the two paths share a route and where they diverge, e.g.: *"Forward and return traffic both cross AS15169, then diverge — forward exits via AS X, return path (as seen near the destination) exits via AS Y."* No fault attribution, no "this is broken" framing — divergence is a fact, not a diagnosis.

**Explicitly out of scope for v1:** accounts, scheduling/history (RIPE's own Path Analysis already does this better — link out to it rather than rebuild), multi-target dashboards, anomaly ML, any BGP-monitoring layer (RIPEstat already does this).

## API Shape (v1)

```
GET /compare?target=<ip-or-hostname>

Response:
{
  "target": "...",
  "resolved_ip": "...",
  "forward_path": [ { "hop": 1, "ip": "...", "asn": "...", "rtt_ms": [..] }, ... ],
  "return_path": {
    "probe_id": ...,
    "probe_selection_tier": "same_asn" | "geo_fallback",
    "hops": [ ... same shape ... ]
  },
  "alignment": {
    "shared_asns": ["AS...", "AS..."],
    "divergence_point": { "after_asn": "...", "forward_exits_via": "...", "return_exits_via": "..." }
  },
  "summary": "one plain-language sentence, as above"
}
```

This endpoint is the actual reusable artifact — decouple the alignment logic from the RIPE Atlas fetch so it can run against any two traceroute outputs later, from any source.

## Growth Path (after v1 works)

1. **Multiple vantage points** — request 3–5 probes near the target instead of one nearest probe; show the spread of plausible return paths rather than a single (possibly noisy) one. Small change to probe-selection code only.
2. **Bring your own probe** — register a personal device (Pi / cheap VPS) as a RIPE Atlas probe to get a vantage point you actually control, rather than only ever reading public probes.
3. **Upstream contribution** — once the alignment engine is solid, propose it as a contribution to RIPE's own tooling (`ripe-atlas-community-contrib` or similar) rather than only maintaining a separate clone. This is the stronger open-source/GSoC story: extending existing infrastructure, not duplicating it.
4. **Small multi-target comparison** — only after the above, and only if there's real demand: let a user compare divergence across a handful of targets they care about. Resist growing this into a general dashboard — that space is already crowded (see competitive table above).

**Deliberately not building:** time-series anomaly detection (RIPE's Path Analysis already does this well), a BGP monitoring layer, ML-based anomaly detection on sparse samples, or a general "network monitoring platform" with billing/tenancy.

## Open items to verify during build (not yet confirmed)

- **Exact wall-clock turnaround** for a one-off RIPE Atlas traceroute measurement (credits and endpoints are confirmed; actual latency from request to usable result was not — test this early, since it determines whether v1 can be synchronous or needs a "check back shortly" UX).
- **Credit cost in practice** — one-off measurements cost roughly 2x a periodic measurement per result, and cost scales with probe count/packet count; needs a real test call to pin down an actual number for a 1-probe, 3-packet traceroute.
- **Rate limits** — up to 25 one-off measurements of the same type against the same target can run concurrently; irrelevant at v1's scale but worth knowing before any scheduling feature (v2+).
