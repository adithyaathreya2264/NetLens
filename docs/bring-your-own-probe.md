# Bring Your Own Probe

By default, NetLens's return-path measurement runs on a public RIPE Atlas probe it doesn't control — selected by same-ASN match, or nearest-geography fallback. Registering your own device (a Raspberry Pi, a cheap VPS, anything that can stay online) as a RIPE Atlas probe gives you a vantage point you actually own, and NetLens will prefer it over public probes whenever it's connected.

This only affects **return-path** probe selection — the forward traceroute always runs from wherever NetLens itself is deployed.

## 1. Register the device with RIPE Atlas

RIPE Atlas supports two kinds of probes:

- **Hardware probe** — a small physical USB device RIPE NCC ships you (requires an application and can take time to arrive).
- **Software probe** — runs as a Docker container or a Debian/Ubuntu package on a device you already have (a Pi, a VPS, a home server). This is the practical option for "bring your own."

To register a software probe:

1. Create (or use your existing) RIPE Atlas account at `atlas.ripe.net`.
2. Go to **My Atlas → Probes → Register a probe** and choose **Software Probe**.
3. Follow the instructions for your platform — typically either:
   - Docker: `docker run -d --name ripe-atlas --net host --restart unless-stopped -e AUTOMATIC_UPDATES=1 -v /tmp:/tmp:rw registry.atlas.ripe.net/ripe-atlas-swprobe`, or
   - Debian/Ubuntu package: `apt-get install ripe-atlas`.
4. Wait for the probe to connect — this can take a few minutes. It'll show as **Connected** under **My Atlas → Probes** once it's up.
5. Note its **probe ID** (a number, shown on its probe detail page).

Registering a probe is free; running one earns you Atlas measurement credits over time (used for making measurements — the same credits NetLens spends on one-off return-path traceroutes).

## 2. Point NetLens at it

Set the probe ID in `.env`:

```
OWN_PROBE_ID=12345
```

That's it — no restart-time validation is needed beyond a normal app restart to reload `.env`.

## What NetLens does with it

On every `/compare` request, if `OWN_PROBE_ID` is set, NetLens checks whether that probe is currently connected (`AtlasClient.fetch_probe_by_id`). If it is, it's always selected first — ranked above same-ASN and geo-fallback candidates, tagged with tier `"own_probe"` in the response. If it's disconnected or unreachable, selection falls through to the normal same-ASN → geo-fallback logic as if `OWN_PROBE_ID` weren't set — your own probe being offline never breaks a comparison, it just quietly isn't used for that request.

With `probes=N` (see the multi-vantage-point `probes` query param), your own probe fills the first slot and the remaining `N-1` are filled from the normal tiers as usual.

## Known limitation

This hasn't been verified against a live registered probe end-to-end — the project's RIPE Atlas account currently has 0 measurement credits, so no one-off measurement (from any probe, own or public) has completed a full live round-trip yet. The probe-selection logic itself (own-probe-first ranking, fallback on disconnect) is unit-tested; treat the registration steps above as best-effort until confirmed against a real connected probe.
