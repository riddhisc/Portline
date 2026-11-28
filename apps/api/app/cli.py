"""Small admin CLI (no API change).

    python -m app.cli webhook-key --client fortline --generate
    python -m app.cli webhook-key --client fortline --key <value>
    python -m app.cli webhook-url --client fortline --url http://host:8002/api/integrations/portline/events

The webhook key is what Portline presents (X-Api-Key) when it delivers events to the client's
webhook. It must equal the key the receiver expects (Fortline: PORTLINE_INBOUND_API_KEY).
"""

import argparse
import sys

from sqlalchemy import select

from app.db.session import get_session_factory
from app.models.core import ApiClient
from app.services.security_hmac import generate_webhook_api_key


def _client(db, name: str) -> ApiClient:  # type: ignore[no-untyped-def]
    client = db.scalar(select(ApiClient).where(ApiClient.name == name))
    if client is None:
        print(f"No API client named '{name}'.", file=sys.stderr)
        raise SystemExit(2)
    return client  # type: ignore[no-any-return]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    sub = parser.add_subparsers(dest="cmd", required=True)

    wk = sub.add_parser("webhook-key", help="set or generate the key sent to the client's webhook")
    wk.add_argument("--client", required=True)
    group = wk.add_mutually_exclusive_group(required=True)
    group.add_argument("--key")
    group.add_argument("--generate", action="store_true")

    wu = sub.add_parser("webhook-url", help="set the client's webhook URL")
    wu.add_argument("--client", required=True)
    wu.add_argument("--url", required=True)

    args = parser.parse_args(argv)
    db = get_session_factory()()
    try:
        client = _client(db, args.client)
        if args.cmd == "webhook-key":
            key = args.key.strip() if args.key else generate_webhook_api_key()
            if len(key) < 16:
                print("Key must be at least 16 characters.", file=sys.stderr)
                return 2
            client.webhook_api_key = key
            db.commit()
            print(f"webhook_api_key for '{client.name}' set. Value (shown once): {key}")
        else:
            client.webhook_url = args.url.strip()
            db.commit()
            print(f"webhook_url for '{client.name}' set to {client.webhook_url}")
        return 0
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())
