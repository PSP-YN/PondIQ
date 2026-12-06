#!/usr/bin/env python3
"""Interactively create PondIQ's first farm administrator on a hosted API."""

from __future__ import annotations

import argparse
import getpass
import json
import os
import sys
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


def ask(label: str) -> str:
    while True:
        value = input(f"{label}: ").strip()
        if value:
            return value
        print("This field is required.")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Create the first PondIQ farm administrator through the one-time bootstrap API"
    )
    parser.add_argument(
        "--api-url",
        required=True,
        help="Hosted API origin, for example https://pondiq-api.onrender.com",
    )
    args = parser.parse_args()

    api_origin = args.api_url.strip().rstrip("/")
    if not api_origin.startswith("https://"):
        parser.error("--api-url must use HTTPS")

    bootstrap_token = os.environ.get("PONDIQ_BOOTSTRAP_TOKEN", "")
    if not bootstrap_token:
        parser.error("Set PONDIQ_BOOTSTRAP_TOKEN in this terminal before running this command")

    print("PondIQ first-farm setup")
    print("This creates the first administrator. Demo accounts are not created.")
    payload = {
        "farm_name": ask("Farm / hatchery name"),
        "location": ask("Location"),
        "district": ask("District"),
        "hatchery_type": ask("Hatchery type"),
        "username": ask("Administrator username"),
        "display_name": ask("Administrator display name"),
    }
    password = getpass.getpass("Administrator password (12+ characters): ")
    confirmation = getpass.getpass("Confirm administrator password: ")
    if password != confirmation:
        parser.error("Passwords do not match")
    payload["password"] = password

    request = Request(
        api_origin + "/api/bootstrap",
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "X-Bootstrap-Token": bootstrap_token,
        },
        method="POST",
    )
    try:
        with urlopen(request, timeout=120) as response:
            result = json.loads(response.read().decode("utf-8"))
    except HTTPError as exc:
        try:
            detail = json.loads(exc.read().decode("utf-8")).get("error", "Request rejected")
        except (ValueError, AttributeError):
            detail = "Request rejected"
        print(f"Bootstrap failed ({exc.code}): {detail}", file=sys.stderr)
        return 1
    except URLError as exc:
        print(f"Could not reach the PondIQ API: {exc.reason}", file=sys.stderr)
        return 1
    except TimeoutError:
        print("PondIQ API request timed out.", file=sys.stderr)
        return 1

    print("Initial administrator created.")
    print(f"Farm ID: {result['farm_id']}")
    print(f"User ID: {result['user_id']}")
    print("Remove PONDIQ_BOOTSTRAP_TOKEN from the hosting dashboard now.")
    print("Sign in through the PondIQ Operations App using the credentials you just created.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
