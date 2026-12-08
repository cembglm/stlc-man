"""CLI for IFARLAB's restricted submit and mutant SSH commands."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from services.ifarlab_transport import IFARLabTransport  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", required=True)
    parser.add_argument("--user", required=True)
    parser.add_argument("--port", type=int, default=22)
    parser.add_argument("--identity", type=Path, required=True)
    parser.add_argument("--known-hosts", type=Path, required=True)
    subparsers = parser.add_subparsers(dest="operation", required=True)
    submit = subparsers.add_parser("submit")
    submit.add_argument("code", type=Path)
    submit.add_argument("manifest", type=Path)
    mutant = subparsers.add_parser("mutant")
    mutant.add_argument("request", type=Path)
    args = parser.parse_args()

    transport = IFARLabTransport(
        host=args.host,
        user=args.user,
        port=args.port,
        identity_file=args.identity,
        known_hosts_file=args.known_hosts,
    )
    if args.operation == "submit":
        result = transport.send_submission(args.code, args.manifest)
    else:
        result = transport.send_mutant_request(args.request)
    if result.stdout:
        sys.stdout.buffer.write(result.stdout)
    if result.stderr:
        sys.stderr.buffer.write(result.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
