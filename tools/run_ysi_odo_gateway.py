#!/usr/bin/env python3
"""Run the read-only YSI ODO RTU serial gateway prototype."""
import argparse
import sys
from pathlib import Path

# Executing a file under tools/ puts that directory, not the repository root, on sys.path.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backend.sensors.ysi_gateway import run_from_environment


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--loop", action="store_true", help="poll continuously at the configured interval")
    args = parser.parse_args()
    return run_from_environment(once=not args.loop)


if __name__ == "__main__":
    raise SystemExit(main())
