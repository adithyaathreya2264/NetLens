import re
import subprocess
from dataclasses import dataclass, field

_TOKEN_RE = re.compile(
    r"(?P<star>\*)"
    r"|(?P<name>[^\s()]+)\s+\((?P<ip>[\d.]+)\)"
    r"|(?P<rtt>\d+\.\d+)\s*ms"
)


@dataclass
class Hop:
    hop: int
    ip: str | None
    rtt_ms: list[float | None] = field(default_factory=list)


class TracerouteError(RuntimeError):
    pass


def run_traceroute(target: str, max_hops: int = 30, queries: int = 3, probe_timeout_s: int = 2, overall_timeout_s: float = 120.0) -> str:
    try:
        result = subprocess.run(
            ["traceroute", "-q", str(queries), "-w", str(probe_timeout_s), "-m", str(max_hops), target],
            capture_output=True,
            text=True,
            timeout=overall_timeout_s,
        )
    except FileNotFoundError as exc:
        raise TracerouteError("traceroute binary not found on this system") from exc
    except subprocess.TimeoutExpired as exc:
        raise TracerouteError(f"traceroute to {target} timed out after {overall_timeout_s}s") from exc

    if result.returncode != 0 and not result.stdout.strip():
        raise TracerouteError(f"traceroute to {target} failed: {result.stderr.strip()}")

    return result.stdout


def parse_traceroute_output(raw: str) -> list[Hop]:
    hops: list[Hop] = []
    for line in raw.splitlines():
        match = re.match(r"\s*(\d+)\s+(.*)$", line)
        if not match:
            continue  # header line or blank

        hop_num = int(match.group(1))
        rest = match.group(2)

        canonical_ip: str | None = None
        rtts: list[float | None] = []

        for token in _TOKEN_RE.finditer(rest):
            if token.group("star"):
                rtts.append(None)
            elif token.group("ip"):
                if canonical_ip is None:
                    canonical_ip = token.group("ip")
            elif token.group("rtt"):
                rtts.append(float(token.group("rtt")))

        hops.append(Hop(hop=hop_num, ip=canonical_ip, rtt_ms=rtts))

    return hops
