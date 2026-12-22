# NetLens

Compares a forward traceroute against a return-side traceroute (via one or more RIPE Atlas probes near the target) for one or more targets, and reports where the two paths share a route and where they diverge. See [netlens-v1-spec.md](netlens-v1-spec.md) for the full spec.

## Setup

The app shells out to the Linux `traceroute` binary (`app/services/traceroute_parser.py`), so it must run on Linux — WSL or Docker on Windows, not native Windows Python (`tracert`'s output format differs and is not supported).

**On Windows, every command below must run inside a WSL/Linux shell, not PowerShell or cmd.** Open a WSL terminal first (in VS Code: pick "Ubuntu (WSL)" from the terminal dropdown, or run `wsl` in any Windows terminal to drop into one), then `cd` to the project via its Linux mount path — `/mnt/e/Personal_Projects/NetLens`, not `E:\Personal_Projects\NetLens`. Running `.venv-wsl/bin/uvicorn` (a Linux binary) directly from PowerShell won't execute it — Windows will try to "open" the file with whatever's registered for that file type (e.g. VS Code) instead of running it.

```
python3 -m venv .venv-wsl      # inside WSL/Linux
./.venv-wsl/bin/pip install -r requirements.txt
sudo apt-get install -y traceroute
cp .env.example .env           # then fill in RIPE_ATLAS_API_KEY
```

## Run

Inside the WSL shell (see Setup above):

```
cd /mnt/e/Personal_Projects/NetLens
./.venv-wsl/bin/uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

From PowerShell without opening a WSL terminal first, you can instead run:

```powershell
wsl -e bash -c "cd /mnt/e/Personal_Projects/NetLens && ./.venv-wsl/bin/uvicorn app.main:app --reload --host 127.0.0.1 --port 8000"
```

If you're running the server inside WSL and need to reach it from a Windows-side browser or tool, bind to `--host 0.0.0.0` and connect via the WSL guest's IP (`wsl hostname -I`) rather than `127.0.0.1` — WSL2's localhost-forwarding can hold onto a stale mapping after a restart and silently 404 routes that exist on the current process.

Open `http://127.0.0.1:8000/` for the UI, or call the API directly.

## API

- `GET /health` → `{"status": "ok"}`
- `GET /compare?target=<hostname-or-ip>&probes=<1-5>` → the forward/return path comparison for one target. `probes` (optional, default `1`, capped at `5`) requests that many RIPE Atlas vantage points in one measurement; the response's `return_paths` array has one entry per probe that returned a result (each with its own `hops`/`alignment`), while the legacy singular `return_path`/`alignment`/`summary` fields always mirror the best (first) entry, so `probes=1` callers see the same shape as the original v1 response. See [netlens-v1-spec.md](netlens-v1-spec.md) for the base response shape.
- `GET /compare/batch?targets=<comma-separated, up to 5>&probes=<1-5>` → compares each target concurrently (a thread pool, not async — `run_compare` blocks on subprocess/HTTP I/O, not CPU) and returns `{"results": [{"target", "result", "error"}, ...]}` in the same order as the input; one target failing (`result: null, error: {...}`) never aborts the others. More than 5 targets or zero targets returns 400. Deliberately capped, stateless, and unauthenticated — not a dashboard, no scheduling, no persistence beyond the request.

## Project structure

```
app/
  main.py                     FastAPI app, mounts routers + serves the frontend at "/"
  config.py                   env-based settings (pydantic-settings)
  schemas.py                  Pydantic response models
  routers/
    health.py                 GET /health
    compare.py                GET /compare, GET /compare/batch
  services/
    traceroute_parser.py      shells out to Linux traceroute, parses output -> Hop
    asn_lookup.py              IP -> ASN via RIPEstat, cached
    geolocation.py             target geolocation (RIPEstat) + haversine distance
    probe_selection.py         pure logic: own-probe / same-ASN / geo-fallback tiers
    atlas_client.py            RIPE Atlas API: probe search, measurement submit/poll
    alignment_engine.py        pure, zero-dependency: ASN-based path alignment + summary
    compare_service.py         orchestrates one target end-to-end (used by both endpoints)
    batch_compare_service.py   runs compare_service per target concurrently
    server_ip.py               this server's public IP (for the return-path target)
  static/index.html            single-page frontend, no build step, no framework
  tests/                       pytest suite (mirrors services/routers above)

contrib/reverse-traceroute-align/   standalone extraction of alignment_engine.py
                                     (see docs/upstream-proposal.md)
docs/
  bring-your-own-probe.md      runbook for registering your own RIPE Atlas probe
  upstream-proposal.md         draft proposal for contributing the alignment engine to RIPE

spikes/atlas_latency_spike.py  one-off script to measure real Atlas turnaround/credit cost
```

## Testing

```
./.venv/Scripts/python.exe -m pytest app/tests/          # Windows native venv is fine — no traceroute execution in tests
```

The standalone `contrib/` package has its own test suite, run independently to prove it has zero dependency on the rest of the app:

```
cd contrib/reverse-traceroute-align
python -m pytest tests/          # use "python -m pytest", not the bare "pytest" command —
                                  # the console-script entry point doesn't add cwd to sys.path,
                                  # so it won't find the reverse_traceroute_align package
```

Unit tests (parser fixtures, ASN lookup, probe selection, alignment engine, mocked `/compare`/`/compare/batch` integration) don't need Linux — only live traceroute execution does, so the full suite runs fine from a native Windows `.venv`.