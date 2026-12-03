"""Let one Google account read the /admin metrics dashboard.

The Firestore rules (firestore.rules) let a signed-in user read the metrics
only if their Firebase Auth token carries `admin: true`. That flag is set
here, once, by someone with a key that may manage the project's users, so
no email address has to be written into the rules or the repository.

    python3 scripts/metrics/grant_admin.py you@example.com --key path/to/key.json
    python3 scripts/metrics/grant_admin.py you@example.com --key … --revoke

The account must have signed in at /admin once first (that creates it).
Sign out and in again afterwards: a token picks up the flag when renewed.
"""

from __future__ import annotations

import argparse
import json
import sys

from google.auth.transport.requests import AuthorizedSession
from google.oauth2 import service_account

PROJECT = "hallowed-gains-website"
API = f"https://identitytoolkit.googleapis.com/v1/projects/{PROJECT}"


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="Grant or revoke the /admin dashboard's admin flag.")
    parser.add_argument("email")
    parser.add_argument("--key", required=True, help="a service account key that may manage Firebase Auth users")
    parser.add_argument("--revoke", action="store_true")
    args = parser.parse_args(argv)

    creds = service_account.Credentials.from_service_account_file(
        args.key, scopes=["https://www.googleapis.com/auth/cloud-platform"])
    http = AuthorizedSession(creds)

    found = http.post(f"{API}/accounts:lookup", json={"email": [args.email]}, timeout=30)
    found.raise_for_status()
    users = found.json().get("users") or []
    if not users:
        print(f"No user {args.email} yet: sign in at /admin once, then run this again.", file=sys.stderr)
        return 1
    user = users[0]
    claims = json.loads(user.get("customAttributes") or "{}")
    if args.revoke:
        claims.pop("admin", None)
    else:
        claims["admin"] = True
    updated = http.post(f"{API}/accounts:update",
                        json={"localId": user["localId"], "customAttributes": json.dumps(claims)}, timeout=30)
    updated.raise_for_status()
    print(f"{'Revoked' if args.revoke else 'Granted'} admin for {args.email}. Sign out and in again at /admin.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
