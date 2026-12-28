# Proposal: contribute the reverse-traceroute alignment engine upstream

**Status: draft, not submitted.** This document is prep for a future contribution to RIPE's own tooling — no issue or PR has been opened. It exists so the decision to actually propose it is a deliberate one, made with a concrete artifact in hand.

## Background

Traceroute's most cited limitation is that it only reveals the *forward* path from source to destination — ICMP replies can travel back over an entirely different route under asymmetric (BGP hot-potato) routing. This is the premise of Katz-Bassett et al.'s "Reverse Traceroute" (NSDI 2010): the return path matters for diagnosing stateful-firewall drops, broken NAT, and connection problems that look fine on a forward trace but aren't, and it can't be observed directly — only inferred.

RIPE Atlas already provides the raw capability to approximate a return path: run a traceroute from a probe near the destination, aimed back at the source. What's missing from RIPE's own tooling (Khipu, Path Divergence, Path Analysis, TraceMON — see the competitive survey in [netlens-v1-spec.md](../netlens-v1-spec.md)) is the comparison step: given two traceroute results, where do they actually agree, and where do they diverge?

NetLens built that comparison step. It turned out to be fully separable from everything else — no RIPE Atlas API calls, no traceroute parsing, no HTTP, nothing. It's a pure function over two lists of `{hop, ip, asn, rtt}` records.

## The algorithm

Packaged standalone at [`contrib/reverse-traceroute-align/`](../contrib/reverse-traceroute-align/):

1. Align on **ASN, not IP or raw hop index**. Router IPs vary hop-to-hop for reasons unrelated to the actual route (per-packet load balancing, interface addressing), and hop counts differ structurally even along "the same" path — DNS reverse lookups for hostname-based comparison are additionally unreliable and slow. ASN is coarser but stable: it identifies which network is actually carrying the traffic.
2. Find the ASNs common to both sequences, and pick the **anchor**: the shared ASN that occurs latest along the first (forward) sequence — the deepest point where the two paths still agree.
3. For each sequence independently, find the next distinct ASN after its own occurrence of the anchor. That's the divergence point: what each path does immediately after the last point of agreement.
4. Render a plain-language sentence — divergence is reported as an observed fact, not a diagnosis. No "this is broken" framing.

The full implementation is ~90 lines with zero non-stdlib dependencies (`dataclasses` only), enforced by a guardrail test that inspects its own imports.

## Why this might be useful to RIPE's tooling ecosystem specifically

- It's a **general two-path comparison primitive**, not NetLens-specific. Anything that produces two AS-tagged hop sequences — two Atlas measurements, an Atlas measurement plus a local traceroute, two measurements taken at different times — can be fed into it. It doesn't care where the data came from.
- It complements, rather than duplicates, RIPE's existing tools. Path Analysis already does excellent single-path-over-time change detection; Path Divergence already shows where paths to different destinations split. Neither compares a forward path against an inferred return path for one source/destination pair at one point in time — this fills that specific, narrow gap without overlapping their scope.
- It's small enough to review and maintain as a contribution rather than a dependency. No new packages to pull in, no API surface beyond `align_paths()` and `generate_summary()`.

## What a contribution would look like

Something like `ripe-atlas-community-contrib` (exact target repo to be confirmed) taking a small utility module that:

- Accepts two lists of hop records with `hop`, `ip`, `asn`, `rtt_ms` fields (already close to what Atlas's own traceroute result JSON provides, modulo ASN enrichment, which is a separate concern — e.g. RIPEstat's `network-info` endpoint, as NetLens itself uses).
- Returns a structured alignment result plus an optional human-readable summary.
- Could plug into existing Atlas result-processing pipelines as a post-processing step on two measurement results, without requiring any change to how those measurements are made.

## Open questions before actually proposing this

- Confirm the right target repo and read its contribution guidelines (not yet done).
- Pick a license (currently unset — see [`contrib/reverse-traceroute-align/LICENSE`](../contrib/reverse-traceroute-align/LICENSE)).
- Decide whether to propose the algorithm as-is, or generalize the "anchor = latest shared ASN in the first sequence" heuristic further first (it was designed for the forward/return case specifically; other use cases might want a different anchor-selection rule, e.g. earliest shared ASN, or all divergence points rather than just the last one).
- Get feedback from someone closer to RIPE Atlas tooling maintenance on whether this fills a gap they'd actually want filled, before investing in a formal PR.

None of the above is resolved by this document — it's deliberately just the case for why this might be worth proposing, plus the artifact to point at if the answer is yes.
